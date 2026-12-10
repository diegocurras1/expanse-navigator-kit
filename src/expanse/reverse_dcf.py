"""Reverse DCF: what the price implies.

Solves for a scale factor k on the organic-growth anchors (all years) such that:
  1. strict DCF value per share == current price          ("price-implied")
  2. central-case 5y IRR (local) == hurdle                  ("growth needed for hurdle")
Reports the implied Y1–5 revenue CAGR and Y10 revenue for each.
"""
from __future__ import annotations

import copy

import numpy as np
from scipy.optimize import brentq

from . import dcf
from .dcf import price_reporting


def _with_scale(a, k: float):
    b = copy.deepcopy(a)
    og = b.drivers.organic_growth
    for y in ("y1", "y5", "y10", "y15", "y20", "y30"):
        if getattr(og, y, None) is not None:
            setattr(og, y, getattr(og, y) * k)
    return b


def _strict_v0(a) -> float:
    dr = dcf.resolve_drivers(a, "base")
    p = dcf.project(a, dr)
    return float(dcf.value_cases(a, dr, p).value_today["strict"][0])


def _central_irr(a, N=5) -> float:
    dr = dcf.resolve_drivers(a, "base")
    p = dcf.project(a, dr)
    return float(dcf.value_cases(a, dr, p).irr["central"][N][0])


def _summary(a, k):
    b = _with_scale(a, k)
    dr = dcf.resolve_drivers(b, "base")
    p = dcf.project(b, dr)
    rev = p["revenue"][0]
    rev0 = a.base_year.revenue.value
    return {
        "scale_on_organic_growth": k,
        "organic_growth_anchors": [round(v, 4) for v in b.drivers.organic_growth.as_list()],
        "revenue_cagr_y1_5": float((rev[4] / rev0) ** (1 / 5) - 1),
        "revenue_y5": float(rev[4]), "revenue_y10": float(rev[9]),
    }


def reverse_dcf(a, hurdle: float = 0.15) -> dict:
    if a.variant == "holdco_nav":
        return {"note": "reverse DCF not applicable to holdco_nav; see implied discount to NAV"}
    price = price_reporting(a)
    out = {"price_reporting_ccy": price, "base_case": _summary(a, 1.0)}

    def solve(f, lo=0.0, hi=3.0):
        def g(k):
            v = f(k)
            return v if np.isfinite(v) else -1.0
        try:
            return brentq(g, lo, hi, xtol=1e-6, maxiter=200)
        except ValueError:
            return None

    k1 = solve(lambda k: _strict_v0(_with_scale(a, k)) - price)
    out["price_implied_strict"] = _summary(a, k1) if k1 is not None else "no solution in range"
    k2 = solve(lambda k: _central_irr(_with_scale(a, k)) - hurdle)
    out[f"needed_for_{int(hurdle*100)}pct_central"] = _summary(a, k2) if k2 is not None else "no solution in range"
    return out
