import numpy as np
import pytest
from pydantic import ValidationError

from expanse import dcf
from expanse.scenarios import run_valuation
from expanse.schema import Assumptions


def _run(d):
    a = Assumptions.model_validate(d)
    dr = dcf.resolve_drivers(a, "base")
    p = dcf.project(a, dr)
    return a, dr, p, dcf.value_cases(a, dr, p)


def test_owner_fcf_hand_check(base_dict):
    _, _, p, _ = _run(base_dict)
    rev1 = 1000 * 1.10
    ebit = rev1 * 0.20
    nopat = ebit * 0.75
    fcf = nopat + rev1 * 0.05 - rev1 * 0.04 - rev1 * 0.02 - 0.10 * (rev1 - 1000)
    assert p["owner_fcf"][0, 0] == pytest.approx(fcf)
    # SBC cash treatment: SBC stays expensed (in EBIT), not added back; shares flat
    assert p["shares"][0, -1] == pytest.approx(10.0)
    # harvest adds back growth capex
    assert p["harvest_fcf"][0, 0] == pytest.approx(fcf + rev1 * 0.02)


def test_sbc_dilution_mode_counts_once(base_dict, anch):
    d = base_dict
    cash_fcf = _run(d)[2]["owner_fcf"][0, 0]
    d["sbc_treatment"] = "dilution"
    d["drivers"]["sbc_dilution_rate"] = anch(0.01)
    _, _, p, _ = _run(d)
    assert p["owner_fcf"][0, 0] == pytest.approx(cash_fcf + 1100 * 0.02)  # SBC added back to cash flow
    assert p["shares"][0, 0] == pytest.approx(10.1)                        # ...but shares dilute


def test_sbc_cannot_vanish_or_double(base_dict, anch):
    d = base_dict
    d["sbc_treatment"] = "dilution"
    with pytest.raises(ValidationError, match="sbc_dilution_rate"):
        Assumptions.model_validate(d)
    d["sbc_treatment"] = "cash"
    d["drivers"]["sbc_dilution_rate"] = anch(0.01)
    with pytest.raises(ValidationError, match="counted twice"):
        Assumptions.model_validate(d)


def test_acquisitions_must_be_deducted(base_dict, anch, inp):
    d = base_dict
    d["drivers"]["acquired_growth"] = anch(0.05)
    with pytest.raises(ValidationError, match="acquisitions must be deducted"):
        Assumptions.model_validate(d)
    d["drivers"]["acquisitions_ev_sales"] = inp(1.5)
    _, _, p, _ = _run(d)
    assert p["acquisitions"][0, 0] == pytest.approx(1000 * 0.05 * 1.5)
    assert p["harvest_fcf"][0, 0] - p["owner_fcf"][0, 0] == pytest.approx(1000 * 0.05 * 1.5 + p["growth_capex"][0, 0])


def test_double_count_rejected(base_dict, inp):
    d = base_dict
    d["risks"] = [{"name": "geo", "channel": "discount_rate", "description": "x"}]
    d["wacc"]["adders"] = [{"name": "geo", "value": 0.01, "risk": "geo", "rationale": "x"}]
    Assumptions.model_validate(d)  # one channel: OK
    d["exit"]["discounts"] = [{"name": "geo disc", "value": 0.1, "risk": "geo"}]
    with pytest.raises(ValidationError, match="DOUBLE-COUNT"):
        Assumptions.model_validate(d)


def test_peak_margin_guard(base_dict, anch):
    d = base_dict
    d["drivers"]["ebit_margin"] = anch(0.20, 0.25, 0.28, 0.30)
    with pytest.raises(ValidationError, match="peak margins are not capitalised"):
        Assumptions.model_validate(d)
    d["terminal"]["margin_justification"] = "structural mix shift to software, evidenced by X"
    Assumptions.model_validate(d)


def test_probabilities_and_multibagger(base_dict):
    d = base_dict
    d["scenarios"]["bear"] = {"probability": 0.2, "narrative": "bear"}
    with pytest.raises(ValidationError, match="sum to"):
        Assumptions.model_validate(d)
    d["scenarios"]["base"]["probability"] = 0.8
    d["sleeve"] = "speculative"
    with pytest.raises(ValidationError, match="multibagger"):
        Assumptions.model_validate(d)


def test_strict_dcf_matches_closed_form(base_dict, anch):
    """Constant growth = terminal growth, RONIC-consistent reinvestment -> Gordon growth."""
    d = base_dict
    g = 0.025
    d["drivers"].update(
        organic_growth=anch(g), da_pct_rev=anch(0.0), maint_capex_pct_rev=anch(0.0),
        nwc_pct_delta_rev=anch(0.0), growth_capex_pct_rev=anch(0.0), sbc_pct_rev=anch(0.0),
    )
    # make reinvestment = g/RONIC of NOPAT via growth capex: NOPAT margin = 0.15; g/RONIC = 1/6
    d["drivers"]["growth_capex_pct_rev"] = anch(0.15 * g / 0.15)
    a, _, p, cases = _run(d)
    fcf1 = p["owner_fcf"][0, 0]
    closed = fcf1 / (0.09 - g) / 10
    assert cases.value_today["strict"][0] == pytest.approx(closed, rel=1e-6)


def test_irr_vec():
    cf = np.array([[-100, 10, 10, 10, 10, 110.0]])
    assert dcf.irr_vec(cf)[0] == pytest.approx(0.10, abs=1e-6)


def test_central_equals_strict_when_no_premium(base_dict, today):
    d = base_dict
    d["exit"]["history_weight"] = 0.0          # pure DCF exit
    a = Assumptions.model_validate(d)
    r = run_valuation(a, today=today, mc=False)
    b = r.scenarios["base"]
    assert b["central"]["exit_ps_y5"] == pytest.approx(b["strict"]["exit_ps_y5"], rel=1e-9)
    assert b["central"]["cagr_5y_local"] == pytest.approx(b["strict"]["cagr_5y_local"], abs=1e-6)


def test_premium_raises_central_and_fades(base_dict, today):
    d = base_dict
    d["exit"]["premiums"] = [{"name": "moat", "value": 0.2, "evidence": "x"}]
    d["exit"]["premium_retention_y10"] = 0.5
    d["exit"]["history_weight"] = 0.0
    a = Assumptions.model_validate(d)
    r = run_valuation(a, today=today, mc=False)
    b = r.scenarios["base"]
    # premium fades linearly to retention at Y10: Y5 keeps 75% of it, Y10 keeps 50%
    assert b["central"]["multiple_y5"] == pytest.approx(b["justified_multiple"]["y5"] * (1 + 0.2 * 0.75))
    assert b["central"]["multiple_y10"] == pytest.approx(b["justified_multiple"]["y10"] * 1.1)


def test_market_anchor_blend(base_dict, today):
    d = base_dict
    r = run_valuation(Assumptions.model_validate(d), today=today, mc=False).scenarios["base"]
    j, cm = r["justified_multiple"]["y5"], r["current_multiple"]
    assert r["central"]["multiple_y5"] == pytest.approx(0.5 * j + 0.5 * cm)          # default: 50/50 with today's multiple
    d["exit"]["economics_deteriorating"] = True
    r2 = run_valuation(Assumptions.model_validate(d), today=today, mc=False).scenarios["base"]
    assert r2["central"]["multiple_y5"] == pytest.approx(0.75 * j + 0.25 * cm)
    d["exit"]["economics_deteriorating"] = False
    d["history"] = {"reliable": False}
    r3 = run_valuation(Assumptions.model_validate(d), today=today, mc=False).scenarios["base"]
    assert r3["central"]["multiple_y5"] == pytest.approx(j)                             # unreliable → pure DCF
    assert r3["strict"]["cagr_5y_local"] == pytest.approx(r["strict"]["cagr_5y_local"])   # floor unchanged


def test_fx_conversion(base_dict, today):
    d = base_dict
    d["fx"] = {"drift_trading_vs_eur": -0.02, "rationale": "test"}
    r = run_valuation(Assumptions.model_validate(d), today=today, mc=False)
    c = r.scenarios["base"]["central"]
    assert c["cagr_5y_eur"] == pytest.approx((1 + c["cagr_5y_local"]) * 0.98 - 1)


def test_monte_carlo_reproducible(base_dict, today):
    a = Assumptions.model_validate(base_dict)
    r1 = run_valuation(a, today=today)
    r2 = run_valuation(a, today=today)
    assert r1.monte_carlo["p_gt_hurdle_5y"] == r2.monte_carlo["p_gt_hurdle_5y"]
    assert 0 <= r1.monte_carlo["p_gt_hurdle_5y"] <= 1


def test_embedded_lending_deducts_book_equity(base_dict, anch, inp):
    d = base_dict
    plain = _run(d)[2]["owner_fcf"][0, 0]
    d["variant"] = "embedded_lending"
    d["embedded_lending"] = {"credit_book_0": inp(500.0), "credit_book_growth": anch(0.20), "equity_ratio": inp(0.25)}
    _, _, p, _ = _run(d)
    assert p["owner_fcf"][0, 0] == pytest.approx(plain - 0.25 * 500 * 0.20)


def test_private_preipo_confidence_capped(base_dict, inp):
    d = base_dict
    d["variant"] = "private_preipo"
    d["sleeve"] = "speculative"
    d["scenarios"] = {"base": {"probability": 0.9, "narrative": "b"}, "multibagger": {"probability": 0.1, "narrative": "x"}}
    d["private_preipo"] = {"last_round_valuation": inp(1000.0), "last_round_date": "2026-06-01"}
    with pytest.raises(ValidationError, match="confidence must be 'low'"):
        Assumptions.model_validate(d)
    d["confidence"]["rating"] = "low"
    Assumptions.model_validate(d)


def test_holdco_nav_counts_dividends_once(base_dict, anch, inp, today):
    d = base_dict
    d.pop("drivers"); d.pop("terminal")
    d["variant"] = "holdco_nav"
    d["holdco_nav"] = {
        "stakes": [{"name": "A", "value": inp(1000.0)}],
        "holdco_cost_pct_nav": anch(0.0), "stake_total_return": anch(0.10), "payout_pct_nav": anch(0.0),
        "strict_exit_discount": inp(0.0), "central_exit_discount": inp(0.0),
    }
    a = Assumptions.model_validate(d)  # price 100 × 10 sh = 1000 = NAV
    r = run_valuation(a, today=today, mc=False)
    assert r.scenarios["base"]["central"]["cagr_5y_local"] == pytest.approx(0.10, abs=1e-6)


def test_scenario_specific_acquisition_price(base_dict, anch, inp, today):
    d = base_dict
    d["variant"] = "serial_acquirer"
    d["drivers"]["acquired_growth"] = anch(0.05)
    d["drivers"]["acquisitions_ev_sales"] = inp(1.5)
    d["scenarios"] = {"base": {"probability": 0.5, "narrative": "b"},
                      "bear": {"probability": 0.5, "narrative": "pricier deals", "acquisitions_ev_sales": 2.5}}
    a = Assumptions.model_validate(d)
    pb = dcf.project(a, dcf.resolve_drivers(a, "base"))
    pr = dcf.project(a, dcf.resolve_drivers(a, "bear"))
    assert pr["acquisitions"][0, 0] == pytest.approx(pb["acquisitions"][0, 0] / 1.5 * 2.5)
    d["scenarios"]["base"]["acquisitions_ev_sales"] = 2.0
    with pytest.raises(ValidationError, match="base scenario"):
        Assumptions.model_validate(d)


def test_tail_event(base_dict, today):
    d = base_dict
    d["risks"] = [{"name": "taiwan", "channel": "probability", "description": "x"}]
    d["scenarios"] = {"base": {"probability": 0.9, "narrative": "b"},
                      "tail": {"probability": 0.1, "narrative": "blockade",
                               "tail_event": {"year": 3, "value_loss": 0.8, "rationale": "x"},
                               "risks_applied": [{"risk": "taiwan", "channel": "probability"}]}}
    a = Assumptions.model_validate(d)
    r = run_valuation(a, today=today, mc=False)
    assert r.scenarios["tail"]["central"]["value_today"] < 0.5 * r.scenarios["base"]["central"]["value_today"]
    # tail risk can't also be a WACC adder
    d["wacc"]["adders"] = [{"name": "tw", "value": 0.01, "risk": "taiwan", "rationale": "x"}]
    with pytest.raises(ValidationError, match="DOUBLE-COUNT"):
        Assumptions.model_validate(d)


def test_fx_drift_new_name(base_dict, today):
    d = base_dict
    d["fx"] = {"drift_reporting_vs_eur": 0.01, "rationale": "x"}
    r = run_valuation(Assumptions.model_validate(d), today=today, mc=False)
    c = r.scenarios["base"]["central"]
    assert c["cagr_5y_eur"] == pytest.approx((1 + c["cagr_5y_local"]) * 1.01 - 1)
