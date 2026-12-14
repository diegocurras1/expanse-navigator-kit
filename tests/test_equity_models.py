import copy

import numpy as np
import pytest

from expanse.equity_models import CASES, EquityModel, NavModel


def _u():
    return {"roll_forward": {"base_year": 2026},
            "facts": {"price": {"value": 10.0}, "shares": {"value": 100.0}, "debt": {"value": 0.0}, "cash": {"value": 50.0},
                      "other_claims": {"value": 0.0}, "reporting_to_price": {"value": 1.0}},
            "currency": {"price": "USD", "fx_drift_vs_eur": 0.0}}


def _eq(book=True):
    N = 30
    cases = {}
    for i, c in enumerate(CASES):
        g = 0.05 + 0.01 * (i - 2)
        b0 = 500.0
        B = b0 * (1 + g) ** np.arange(1, N + 1)
        Bp = np.concatenate([[b0], B[:-1]])
        E = 0.18 * Bp
        R = B - Bp
        cases[c] = {"earnings": E, "retained": R, "book": B if book else None, "roe_terminal": 0.18}
    return {"method": "bank_distributable", "horizon": N, "cases": cases, "book_0": 500.0,
            "cost_of_equity": {"rf": 0.04, "beta": 1.0, "market_return": 0.10}, "terminal_growth": 0.03}


def test_equity_model_ri_equals_distributable_and_cost_of_equity():
    m = EquityModel(_eq(), _u(), "bank")
    assert m.W1 == pytest.approx(0.10)                        # CAPM cost of equity, no WACC, no debt
    r = m.value(np.array([0.0]))
    assert r["residual_income_value"][0] == pytest.approx(r["ev"][0], rel=1e-9)   # clean surplus
    # value = flows + cash (excess capital) / shares
    assert r["value_ps"][0] == pytest.approx((r["ev"][0] + 50.0) / 100.0)
    # P/B identity: steady state ROE 18%, g = 3%? flows grow at 5% for 30y then 3%: value above Gordon at 3%
    gordon = 500 * (0.18 - 0.03) / (0.10 - 0.03)
    assert r["ev"][0] > gordon


def test_equity_model_flows_and_discount():
    d = _eq()
    d["structural_discount"] = 0.10
    m = EquityModel(d, _u(), "holdco")
    r = m.value(np.array([0.0]))
    m0 = EquityModel(_eq(), _u(), "holdco")
    r0 = m0.value(np.array([0.0]))
    assert r["ev"][0] == pytest.approx(0.9 * r0["ev"][0])
    cf = m.flows(r, 5, 10.0)
    assert cf.shape == (1, 6) and cf[0, 0] == -10.0
    # if price = value, the 5y return equals the cost of equity
    from expanse.dcf import irr_vec
    v = float(r["value_ps"][0])
    cf = m.flows(r, 5, v)
    # cash in value_ps is not in the flows -> remove it for the identity
    m2 = EquityModel(d, {**_u(), "facts": {**_u()["facts"], "cash": {"value": 0.0}}}, "holdco")
    r2 = m2.value(np.array([0.0]))
    assert float(irr_vec(m2.flows(r2, 5, float(r2["value_ps"][0])))[0]) == pytest.approx(0.10, abs=1e-6)


def test_nav_model_returns():
    N = 30
    cases = {c: {"nav_ps": 100 * 1.07 ** np.arange(1, N + 1), "div_ps": np.full(N, 2.0), "exit_discount": 0.10} for c in CASES}
    d = {"method": "holdco_nav_compounding", "horizon": N, "cases": cases, "nav_0": 100.0, "value_discount": 0.05,
         "cost_of_equity": {"rf": 0.03, "beta": 0.9, "market_return": 0.09}}
    u = _u()
    u["facts"]["price"] = {"value": 95.0}
    m = NavModel(d, u, "holdco")
    r = m.value(np.array([0.0]))
    assert r["value_ps"][0] == pytest.approx(95.0)              # NAV x (1 - value discount)
    cf = m.flows(r, 5, 95.0)
    assert cf[0, -1] == pytest.approx(2.0 + 100 * 1.07 ** 5 * 0.9)
    lr = m.implied_irr()
    assert 0.05 < lr < 0.12


def test_financial_stress_mapping():
    from expanse.extras import _financial_stress

    class M:
        W1 = 0.115
    u = {"main_source": "bank"}
    o = _financial_stress(u, M(), ["wacc.value=+0.01", "shift.growth=first:-0.06"])
    keys = [x["key"] for x in o]
    assert "wacc.value" in keys and "bank.cases.all.rate_shock" in keys and "bank.cases.all.cost_of_risk_shock" in keys
    assert next(x for x in o if x["key"] == "wacc.value")["value"] == pytest.approx(0.125)
