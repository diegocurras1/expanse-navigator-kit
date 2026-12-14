"""Holding-company model in your 30-year structure (2026-12-14, You: BN and EXMP need a model of their own, not only
the market-NAV engine). Each holding company is built from its OWN segments, each with the economics of what it owns:

  kind: earnings   - a stake whose look-through owner earnings (attributable to the holdco) grow at the case growth path;
                     the growth needs reinvestment = earnings x next-year growth / return on retained capital (roe), retained
                     inside the investee (not distributable). Asset-light businesses have a high roe (little retention).
                     Listed stakes (Acme, ABB, BAM...), unlisted subsidiaries (Patricia Industries), fund managers (EQT).
  kind: insurance  - an insurer / annuity book: assets grow at the case path; owner earnings = assets x net spread (after
                     tax); required equity = capital_ratio x assets, its growth is retained (BN Wealth Solutions).
  kind: cashflow   - an explicit cash path per case with no reinvestment (realised carried interest, asset sales, run-offs).

  central costs    - holdco costs (absolute, growing), charged once.
  tax              - holdco-level tax on the look-through earnings (0 when investee earnings are already after tax and the
                     holdco is tax-exempt on dividends and gains, as for a Swedish investment company).

Rendered in the standard structure: revenue_t = total look-through owner earnings; margin_t = (earnings - central costs) /
earnings; ΔNWC row = reinvestment and required capital / earnings. Corporate debt, preferreds and cash stay in the equity
bridge (facts), so no interest is charged in the flows (no double count). Five cases, each segment with its own drivers.
The market-NAV engine (holdco_nav) stays as the independent cross-check.

Inputs: companies/<T>/holdco.yaml. Overrides: holdco.segments.<name>.cases.<Case|all>.<driver>={year: value},
holdco.segments.<name>.<param>=value, holdco.central.<param>=value, holdco.params.<p>=value.
"""
from __future__ import annotations

import numpy as np

from .io import company_dir, load_yaml
from .sector_common import CASES, apply_overrides as _apply, path as _path, v as _v


def load(t: str) -> dict:
    p = company_dir(t) / "holdco.yaml"
    if not p.exists():
        raise FileNotFoundError(f"{p} missing")
    return load_yaml(p)


def apply_overrides(b: dict, ovs: list[dict]) -> dict:
    return _apply(b, ovs, "holdco", CASES)


def _segment(s: dict, case: str, N: int) -> dict:
    kind = s.get("kind", "earnings")
    c = (s.get("cases") or {}).get(case) or (s.get("cases") or {}).get("all") or {}
    if kind == "earnings":
        g = _path(c["growth"], N)
        e = float(_v(s["earnings_0"])) * np.cumprod(1 + g)
        roe = _path(c.get("roe", s.get("roe", 1.0)), N)
        g_next = np.concatenate([g[1:], g[-1:]])
        reinv = e * np.clip(g_next / np.maximum(roe, 1e-6), 0.0, 1.0)
        return {"earnings": e, "reinvestment": reinv, "growth": g}
    if kind == "insurance":
        a0 = float(_v(s["assets_0"]))
        ga = _path(c["asset_growth"], N)
        a = a0 * np.cumprod(1 + ga)
        a_prev = np.concatenate([[a0], a[:-1]])
        spread = _path(c.get("spread", s.get("spread")), N)
        e = (a + a_prev) / 2 * spread
        cr = _path(c.get("capital_ratio", s.get("capital_ratio")), N)
        cr0 = float(_v(s.get("capital_ratio_0", cr[0])))
        cap = cr * a
        req = np.maximum(cap - np.concatenate([[cr0 * a0], cap[:-1]]), 0.0)
        return {"earnings": e, "reinvestment": req, "growth": ga, "assets": a}
    if kind == "cashflow":
        cf = _path(c["cash"], N)
        return {"earnings": cf, "reinvestment": np.zeros(N), "growth": np.zeros(N)}
    raise ValueError(f"unknown segment kind {kind!r}")


def project(b: dict, case: str, N: int = 30) -> dict:
    P = {k: _v(x) for k, x in (b.get("params") or {}).items()}
    segs = {s["name"]: _segment(s, case, N) for s in b["segments"]}
    earn = sum(x["earnings"] for x in segs.values())
    reinv = sum(x["reinvestment"] for x in segs.values())
    cen = b.get("central") or {}
    cc = float(_v(cen.get("cost_0", 0.0))) * np.cumprod(1 + _path(cen.get("cost_growth", 0.03), N))
    if P.get("revenue_0") is None:
        raise ValueError("holdco.yaml params.revenue_0 (year-0 look-through owner earnings, same definition as the segments) is required")
    rev0 = float(P["revenue_0"])
    growth = earn / np.concatenate([[rev0], earn[:-1]]) - 1
    margin = (earn - cc) / earn
    return {"earnings": earn, "central_costs": cc, "reinvestment": reinv, "growth": growth, "margin": margin,
            "reinvestment_pct": reinv / earn, "segments": {k: {kk: list(map(float, vv)) for kk, vv in x.items()} for k, x in segs.items()},
            "revenue_0": rev0}


def to_standard(t: str, b: dict, base_year: int, wacc: dict, balance: dict, tgr: float, N: int = 30) -> dict:
    P = {k: _v(x) for k, x in (b.get("params") or {}).items()}
    pr = {c: project(b, c, N) for c in CASES}
    base = pr["Base"]
    return {
        "layout": "standard", "tab": "holding-company model (holdco.yaml: look-through owner earnings by segment, "
                                     "reinvestment at each segment's return, insurance capital, realised cash, central costs)",
        "horizon": N, "first_year": base_year + 1, "base": {"year": base_year, "revenue": base["revenue_0"]},
        "selected": {"growth": "Base", "margin": "Base"},
        "growth_cases": {"periods": [[i, i] for i in range(1, N + 1)], **{c: list(map(float, pr[c]["growth"])) for c in CASES}},
        "margin_cases": {c: float(pr[c]["margin"][-1]) for c in CASES},
        "growth_paths": {c: list(map(float, pr[c]["growth"])) for c in CASES},
        "margin_paths": {c: list(map(float, pr[c]["margin"])) for c in CASES},
        "nwc_paths": {c: list(map(float, pr[c]["reinvestment_pct"])) for c in CASES},
        "margin_y1": float(base["margin"][0]),
        "paths": {"growth_delta": [0.0] * N, "margin_delta": [0.0] * N, "tax": [float(P.get("tax", 0.0))] * N,
                  "capex_pct": [0.0] * N, "da_pct": [0.0] * N, "nwc_pct": list(map(float, base["reinvestment_pct"]))},
        "terminal_growth": tgr, "wacc": wacc, "balance": balance, "sheet": {"value_ps": None}, "flags": [],
        "history": b.get("history") or {},
        "sector_detail": {c: {k: (list(map(float, v)) if isinstance(v, np.ndarray) else v) for k, v in pr[c].items() if k != "revenue_0"} for c in CASES},
    }
