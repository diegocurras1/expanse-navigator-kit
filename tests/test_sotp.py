import numpy as np
import pytest

from expanse.equity_models import EquityModel
from expanse.sotp import SumModel
from test_equity_models import _eq, _u


def _std_model():
    from expanse.unified import Model
    N = 30
    d = {"layout": "standard", "horizon": N, "base": {"year": 2026, "revenue": 1000.0},
         "growth_cases": {"periods": [[1, 30]], **{c: [0.05] for c in
                          ["Highly Conservative", "Conservative", "Base", "Optimistic", "Highly Optimistic"]}},
         "margin_y1": 0.10, "margin_cases": {c: 0.10 for c in
                                            ["Highly Conservative", "Conservative", "Base", "Optimistic", "Highly Optimistic"]},
         "paths": {"tax": [0.25] * N, "capex_pct": [0.03] * N, "da_pct": [0.03] * N, "nwc_pct": [0.01] * N,
                   "growth_delta": [0.0] * N, "margin_delta": [0.0] * N},
         "terminal_growth": 0.025, "wacc": {"rf": 0.04, "beta": 1.0, "market_return": 0.10, "cost_of_debt": 0.04, "tax": 0.25},
         "selected": {"growth": "Base", "margin": "Base"}}
    u = _u()
    u = {**u, "roll_forward": {"base_year": 2026, "base_revenue": {"value": 1000.0}},
         "facts": {**u["facts"], "debt": {"value": 200.0}, "cash": {"value": 0.0}}}
    return Model(d, u, "expanse"), u


def test_sum_of_two_parts_is_exact():
    std, u = _std_model()
    eq = EquityModel(_eq(), {**u, "facts": {**u["facts"], "debt": {"value": 0.0}, "cash": {"value": 0.0}}}, "bank")
    sm = SumModel([("commerce", std), ("credit", eq)], u)
    z = np.array([0.0, 1.0])
    r = sm.value(z, z)
    a, b = std.value(z, z), eq.value(z, z)
    assert r["value_ps"] == pytest.approx(a["value_ps"] + b["value_ps"], rel=1e-12)
    # each part at its own rate: operating at its WACC, credit at the cost of equity
    assert std.W1 != eq.W1 and eq.W1 == pytest.approx(0.10)
    # flows: per-share flows add up, the price is paid once
    cf = sm.flows(r, 5, 10.0)
    cfa, cfb = std.flows(a, 5, 0.0), eq.flows(b, 5, 0.0)
    assert cf[:, 0] == pytest.approx(-10.0)
    assert cf[:, 1:] == pytest.approx((cfa + cfb)[:, 1:])
    # long-run implied return: flat rate at which the sum equals the price
    v = float(r["value_ps"][0])
    irr = sm.implied_irr(0.0, 0.0, price=v * 0.8)
    assert float(sm.value(np.array([0.0]), np.array([0.0]), wacc=irr)["value_ps"][0]) == pytest.approx(v * 0.8, rel=1e-6)
    # debt sits only in the operating part
    assert sm.debt == pytest.approx(200.0)
