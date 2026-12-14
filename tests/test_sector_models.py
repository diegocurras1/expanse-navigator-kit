import numpy as np
import pytest

from expanse import bank as BK
from expanse import holdco as HC
from expanse.sector_common import CASES, apply_overrides


def _bank():
    cases = {c: {"customer_growth": {1: 0.10, 30: 0.02}, "book_per_customer_growth": {1: 0.05, 30: 0.02},
                 "deposits_per_customer_growth": {1: 0.04, 30: 0.02}, "rate": {1: 0.12, 30: 0.09},
                 "cost_of_risk": {1: 0.12, 30: 0.10}, "margin_cap": {1: 0.40}} for c in CASES}
    cases["Conservative"]["cost_of_risk"] = {1: 0.16, 30: 0.13}
    return {"params": {"revenue_0": 1000.0, "pretax_margin_0": 0.2, "customers_0": 10.0, "book_0": 2000.0, "deposits_0": 2500.0,
                       "yield_0": 0.35, "yield_beta": 0.5, "rate_0": 0.12, "float_capture": 0.9, "fee_per_customer_0": 10.0,
                       "funding_ratio": 0.9, "cost_of_risk_0": 0.12, "cost_to_serve_0": 8.0, "fixed_costs_0": 50.0,
                       "equity_ratio": 0.25, "tax": 0.34, "capex_pct": 0.02, "da_pct": 0.01, "anchor_to_reported": False},
            "cases": cases}


def test_bank_mechanics_and_channels():
    b = _bank()
    cal = BK.calibration(b)
    # year-0 identity: revenue = interest income + float + fees; pretax = revenue - funding - losses - opex
    assert cal["revenue"] == pytest.approx(cal["interest_income"] + cal["float_income"] + cal["fees"])
    assert cal["pretax"] == pytest.approx(cal["revenue"] - cal["funding"] - cal["credit_losses"] - cal["opex"])
    base, cons = BK.project(b, "Base"), BK.project(b, "Conservative")
    # credit risk sits only in cost of risk: same revenue path, lower margin
    assert np.allclose(base["revenue"], cons["revenue"])
    assert (cons["margin"] < base["margin"]).all()
    # required equity = equity ratio x book growth, retained
    assert base["required_equity_increase"][0] == pytest.approx(0.25 * (base["book"][0] - 2000.0))
    # margin cap: pretax never above cap x revenue
    assert (base["margin"] <= 0.40 + 1e-12).all()
    # year-0 average stocks (optional): year-0 flows on the average, year-1 growth then shows the full book growth
    b2 = {**b, "params": {**b["params"], "book_avg_0": 1800.0, "deposits_avg_0": 2300.0, "anchor_to_reported": True}}
    b1 = {**b, "params": {**b["params"], "anchor_to_reported": True}}
    assert BK.calibration(b2)["interest_income"] == pytest.approx(1800.0 * 0.35)
    assert BK.project(b2, "Base")["growth"][0] > BK.project(b1, "Base")["growth"][0]
    d = BK.to_standard("T", b, 2026, {"value": 0.115}, {"shares": 1.0}, 0.025)
    assert len(d["growth_paths"]["Base"]) == 30 and set(d["nwc_paths"]) == set(CASES)


def test_bank_overrides_and_rate():
    b = _bank()
    hi = apply_overrides(b, [{"key": "bank.cases.all.rate", "value": {1: 0.16, 30: 0.12}}], "bank", CASES)
    p0, p1 = BK.project(b, "Base"), BK.project(hi, "Base")
    assert (p1["float_income"] > p0["float_income"]).all() and (p1["funding"] > p0["funding"]).all()
    e2 = apply_overrides(b, [{"key": "bank.equity_ratio", "value": 0.30}], "bank", CASES)
    assert BK.project(e2, "Base")["required_equity_increase"][0] > p0["required_equity_increase"][0]


def _holdco():
    return {"params": {"revenue_0": 100.0, "tax": 0.0},
            "central": {"cost_0": 2.0, "cost_growth": 0.03},
            "segments": [
                {"name": "listed", "kind": "earnings", "earnings_0": 60.0, "roe": 0.25,
                 "cases": {c: {"growth": {1: 0.08, 30: 0.04}} for c in CASES}},
                {"name": "insurer", "kind": "insurance", "assets_0": 1000.0, "capital_ratio": 0.08, "spread": 0.03,
                 "cases": {c: {"asset_growth": {1: 0.10, 30: 0.04}} for c in CASES}},
                {"name": "carry", "kind": "cashflow", "cases": {"all": {"cash": {1: 5.0, 10: 8.0, 30: 4.0}}}}]}


def test_holdco_segments():
    b = _holdco()
    p = HC.project(b, "Base")
    s = p["segments"]
    # listed: reinvestment = earnings x next-year growth / roe
    assert s["listed"]["reinvestment"][0] == pytest.approx(s["listed"]["earnings"][0] * s["listed"]["growth"][1] / 0.25)
    # insurer: earnings = average assets x spread; required capital = capital ratio x asset growth
    a = np.asarray(s["insurer"]["assets"])
    assert s["insurer"]["earnings"][0] == pytest.approx((1000.0 + a[0]) / 2 * 0.03)
    assert s["insurer"]["reinvestment"][0] == pytest.approx(0.08 * (a[0] - 1000.0))
    assert p["earnings"][0] == pytest.approx(sum(x["earnings"][0] for x in s.values()))
    assert p["margin"][0] == pytest.approx((p["earnings"][0] - 2.0 * 1.03) / p["earnings"][0])
    d = HC.to_standard("T", b, 2026, {"value": 0.09}, {"shares": 1.0}, 0.025)
    assert d["paths"]["capex_pct"][0] == 0.0 and len(d["nwc_paths"]["Base"]) == 30
    ov = apply_overrides(b, [{"key": "holdco.segments.listed.cases.all.growth", "value": {1: 0.12, 30: 0.05}}], "holdco", CASES)
    assert HC.project(ov, "Base")["segments"]["listed"]["growth"][0] == pytest.approx(0.12)


def _broker(split: bool):
    from expanse import broker as BR
    cases = {c: {"rate": {1: 0.04, 30: 0.03}, "account_growth": {1: 0.20, 30: 0.02},
                 "equity_per_account_growth": {1: -0.03, 30: 0.0}, "commission_per_account_growth": {1: -0.05, 30: 0.0},
                 "margin_cap": {1: 0.80}} for c in CASES}
    P = {"revenue_0": 1000.0, "iea_0": 30000.0, "spread_0": 0.02, "rate_0": 0.04, "rate_beta": 0.2, "spread_floor": 0.009,
         "surplus_cash": 1000.0, "surplus_yield_gap": 0.0025, "commissions_0": 300.0, "fees_0": 50.0,
         "fees_per_account_growth": 0.0, "other_0": 25.0, "execution_share_of_commissions": 0.2, "opex_0": 150.0,
         "opex_growth_floor": 0.03, "opex_growth_per_account_growth": 0.35, "required_capital_pct_assets": 0.04,
         "assets_to_iea": 1.0, "tax": 0.22, "capex_pct": 0.01, "da_pct": 0.01, "pretax_margin_0": 0.79}
    if split:
        P.update({"margin_loans_0": 10000.0, "credits_0": 20000.0, "nii_0": 600.0, "margin_loan_spread": 0.008,
                  "credits_unpaid_share": 0.2, "client_cash_spread": 0.005, "capital_float_0": 2000.0,
                  "required_capital_pct_margin_loans": 0.10})
    return BR, {"params": P, "cases": cases}


def test_broker_legacy_unchanged_and_calibration():
    BR, b = _broker(False)
    p = BR.project(b, "Base")
    # legacy formula (backward compatible): NII = IEA x spread - surplus interest
    iea1 = 30000.0 * 1.2 * 0.97
    assert p["nii"][0] == pytest.approx(iea1 * 0.02 - 1000.0 * (0.04 - 0.0025))
    cal = BR.calibration(b)
    assert cal["revenue"] == pytest.approx(cal["nii"] + 300 + 50 + 25)
    assert cal["pretax"] == pytest.approx(cal["revenue"] - 60 - 150)
    assert "calibration" in BR.to_standard("T", b, 2026, {"value": 0.1}, {"shares": 1.0}, 0.025)


def test_broker_split_balances():
    BR, b = _broker(True)
    cal = BR.calibration(b)
    assert cal["nii"] == pytest.approx(600.0)
    assert cal["nii_margin_loans"] == pytest.approx(80.0) and cal["nii_capital_float"] == pytest.approx(80.0)
    p = BR.project(b, "Base")
    assert p["nii"][0] == pytest.approx(p["nii_margin_loans"][0] + p["nii_credits"][0] + p["nii_capital_float"][0]
                                        + p["nii_other"][0])
    # required capital only on margin-loan growth
    assert p["required_capital_increase"][0] == pytest.approx(0.10 * (p["margin_loans"][0] - 10000.0))
    # rate beta sits in the unpaid credits + capital float; margin-loan NII does not move with rates
    hi = apply_overrides(b, [{"key": "broker.cases.all.rate", "value": {1: 0.05, 30: 0.04}}], "broker", CASES)
    ph = BR.project(hi, "Base")
    assert np.allclose(ph["nii_margin_loans"], p["nii_margin_loans"])
    d_cc = ph["nii_credits"][0] - p["nii_credits"][0]
    assert d_cc == pytest.approx(p["credits"][0] * 0.2 * 0.01)
