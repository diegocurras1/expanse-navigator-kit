import copy
import datetime as dt

import pytest


def _a(v, t="assumption"):
    return {"value": v, "source": "test", "date": "2026-11-22", "type": t}


def _anch(y1, y5=None, y10=None, y15=None):
    y5 = y1 if y5 is None else y5
    y10 = y5 if y10 is None else y10
    y15 = y10 if y15 is None else y15
    return {"y1": y1, "y5": y5, "y10": y10, "y15": y15, "source": "test", "date": "2026-11-22", "type": "assumption"}


BASE = {
    "ticker": "TEST",
    "name": "Test Co",
    "as_of": "2026-11-22",
    "reporting_currency": "USD",
    "sleeve": "core",
    "variant": "standard",
    "sbc_treatment": "cash",
    "market": {
        "price": _a(100.0, "reported"),
        "trading_currency": "USD",
        "fx_trading_to_reporting": _a(1.0, "reported"),
        "shares_diluted": _a(10.0, "reported"),
        "net_debt": _a(0.0, "reported"),
    },
    "base_year": {"label": "FY0", "revenue": _a(1000.0, "reported"), "peak_ebit_margin": _a(0.25, "reported")},
    "wacc": {"base": _a(0.09)},
    "drivers": {
        "organic_growth": _anch(0.10),
        "ebit_margin": _anch(0.20),
        "da_pct_rev": _anch(0.05),
        "maint_capex_pct_rev": _anch(0.04),
        "growth_capex_pct_rev": _anch(0.02),
        "nwc_pct_delta_rev": _anch(0.10),
        "sbc_pct_rev": _anch(0.02),
        "cash_tax_rate": _anch(0.25),
    },
    "terminal": {"growth": _a(0.025), "ronic": _a(0.15)},
    "exit": {"metric": "ebit", "premiums": [], "discounts": []},
    "scenarios": {"base": {"probability": 1.0, "narrative": "base"}},
    "risks": [],
    "monte_carlo": {"n": 400, "seed": 1},
    "confidence": {"rating": "medium", "rationale": "test"},
}


@pytest.fixture
def base_dict():
    return copy.deepcopy(BASE)


@pytest.fixture
def anch():
    return _anch


@pytest.fixture
def inp():
    return _a


@pytest.fixture
def today():
    return dt.date(2026, 11, 22)
