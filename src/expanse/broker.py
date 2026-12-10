"""Broker model (2026-12-10, You: "EXMP cannot be valued like GOOGL or ACME").

A broker's revenue is not "last year's revenue x growth". It is driven by the client franchise and by interest rates:

  accounts_t        = accounts_{t-1} x (1 + account growth)
  balances_t (IEA)  = interest-earning assets, grow with accounts x client equity per account
  NII_t             = IEA_t x spread(rate_t) - interest on the surplus capital counted as cash (not counted twice)
                      spread(r) = spread_0 + rate_beta x (r - r_0) + competition drift, floored
  commissions_t     = commissions_{t-1} x (1 + account growth) x (1 + commission per account growth)
  fees, other_t     = grow with accounts (fees) and balances (other interest-like income)
  costs_t           = execution & clearing (share of commissions) + other operating costs growing with the franchise
  margin cap        = per case: pretax margin above it is competed away (extra cost), never capitalised
  pretax_t          = revenue - costs            (no corporate debt: pretax = EBIT; client interest is an operating cost)
  required capital  = k x total assets; growth in it is retained, not distributable (ΔNWC row in the standard structure)

Each of the five cases has its own rate path, account growth, equity-per-account growth, commission-per-account growth and
spread drift. The result is written in your standard structure (per-case growth path, margin path and required-capital
path), so the unified engine (scenarios 25/50/25, Monte Carlo, 5y / 10y / long-run returns, workbook) works unchanged.

Inputs: companies/<T>/broker.yaml. Overrides: broker.<param>=value or broker.cases.<Case>.<driver>={year: value}.
"""
from __future__ import annotations

import copy

import numpy as np

from .io import company_dir, load_yaml

CASES = ["Highly Conservative", "Conservative", "Base", "Optimistic", "Highly Optimistic"]


def _v(x):
    return x["value"] if isinstance(x, dict) else x


def _path(anchors: dict, N: int) -> np.ndarray:
    ys = sorted(int(y) for y in anchors)
    vals = [float(anchors[y] if y in anchors else anchors[str(y)]) for y in ys]
    return np.interp(np.arange(1, N + 1), ys, vals)


def load(t: str) -> dict:
    p = company_dir(t) / "broker.yaml"
    if not p.exists():
        raise FileNotFoundError(f"{p} missing")
    return load_yaml(p)


def apply_broker_overrides(b: dict, ovs: list[dict]) -> dict:
    b = copy.deepcopy(b)
    for o in ovs or []:
        parts = o["key"].split(".")[1:]
        if parts[0] == "cases":
            case, drv = parts[1], parts[2]
            if case == "all":
                for c in CASES:
                    b["cases"][c][drv] = o["value"]
            else:
                b["cases"][case][drv] = o["value"]
        else:
            tgt = b["params"]
            tgt[parts[0]] = {**tgt[parts[0]], "value": o["value"]} if isinstance(tgt.get(parts[0]), dict) else o["value"]
    return b


def project(b: dict, case: str, N: int = 30) -> dict:
    P = {k: _v(v) for k, v in b["params"].items()}
    c = b["cases"][case]
    r = _path(c["rate"], N)
    ga = _path(c["account_growth"], N)
    ge = _path(c["equity_per_account_growth"], N)
    gc = _path(c["commission_per_account_growth"], N)
    drift = _path(c.get("spread_drift") or {1: 0.0}, N)
    ieag = (1 + ga) * (1 + ge) - 1
    iea = P["iea_0"] * np.cumprod(1 + ieag)
    spread = np.maximum(P["spread_0"] + P["rate_beta"] * (r - P["rate_0"]) + drift, P["spread_floor"])
    surplus_int = P["surplus_cash"] * np.maximum(r - P["surplus_yield_gap"], 0.0)
    nii = iea * spread - surplus_int
    comm = P["commissions_0"] * np.cumprod((1 + ga) * (1 + gc))
    fees = P["fees_0"] * np.cumprod((1 + ga) * (1 + P["fees_per_account_growth"]))
    other = P["other_0"] * np.cumprod(1 + ieag)
    rev = nii + comm + fees + other
    exe = P["execution_share_of_commissions"] * comm
    opex = P["opex_0"] * np.cumprod(1 + P["opex_growth_floor"] + P["opex_growth_per_account_growth"] * ga)
    pretax = rev - exe - opex
    # competition: pretax margin above the case cap is competed away (client pricing, marketing, compliance), modelled as
    # extra cost so revenue keeps following the drivers and pretax = cap x revenue. Keeps the framework rule: the peak
    # margin is not capitalised. (Cutting revenue instead would tie profit growth to cost growth: a double penalty.)
    cap = _path(c["margin_cap"], N) if c.get("margin_cap") else None
    given = np.zeros(N)
    if cap is not None:
        given = np.maximum(pretax - cap * rev, 0.0)
        pretax = pretax - given
    rev0 = P["revenue_0"]
    growth = rev / np.concatenate([[rev0], rev[:-1]]) - 1
    margin = pretax / rev
    iea_prev = np.concatenate([[P["iea_0"]], iea[:-1]])
    dcap = P["required_capital_pct_assets"] * P["assets_to_iea"] * (iea - iea_prev)
    return {"rate": r, "account_growth": ga, "iea": iea, "iea_growth": ieag, "spread": spread, "nii": nii,
            "commissions": comm, "fees": fees, "other": other, "revenue": rev, "execution": exe, "opex": opex,
            "pretax": pretax, "passed_to_clients": given, "growth": growth, "margin": margin, "required_capital_increase": dcap,
            "required_capital_pct_rev": dcap / rev}


def to_standard(t: str, b: dict, base_year: int, wacc: dict, balance: dict, tgr: float, N: int = 30) -> dict:
    P = {k: _v(v) for k, v in b["params"].items()}
    pr = {c: project(b, c, N) for c in CASES}
    base = pr["Base"]
    d = {
        "layout": "standard", "tab": "broker model (broker.yaml: accounts, balances x rate spread, commissions, costs, "
                                     "required capital)", "horizon": N,
        "first_year": base_year + 1, "base": {"year": base_year, "revenue": P["revenue_0"]},
        "selected": {"growth": "Base", "margin": "Base"},
        "growth_cases": {"periods": [[i, i] for i in range(1, N + 1)], **{c: list(map(float, pr[c]["growth"])) for c in CASES}},
        "margin_cases": {c: float(pr[c]["margin"][-1]) for c in CASES},
        "growth_paths": {c: list(map(float, pr[c]["growth"])) for c in CASES},
        "margin_paths": {c: list(map(float, pr[c]["margin"])) for c in CASES},
        "nwc_paths": {c: list(map(float, pr[c]["required_capital_pct_rev"])) for c in CASES},
        "margin_y1": float(base["margin"][0]),
        "paths": {"growth_delta": [0.0] * N, "margin_delta": [0.0] * N, "tax": [float(P["tax"])] * N,
                  "capex_pct": [float(P["capex_pct"])] * N, "da_pct": [float(P["da_pct"])] * N,
                  "nwc_pct": list(map(float, base["required_capital_pct_rev"]))},
        "terminal_growth": tgr, "wacc": wacc, "balance": balance, "sheet": {"value_ps": None}, "flags": [],
        "history": b.get("history") or {}, "broker": {c: {k: list(map(float, v)) for k, v in pr[c].items()} for c in CASES},
    }
    return d
