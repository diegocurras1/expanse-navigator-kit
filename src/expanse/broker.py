"""Broker model (2026-12-10, You: "ACME cannot be valued like GOOGL or ACME").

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

2026-12-14 extensions (You: "ACME can have its own characteristics"); all optional, old broker.yaml files run unchanged:
  * split balances (params margin_loans_0 + credits_0 + nii_0): NII = margin loans x margin spread over the policy rate
    (rate-insensitive) + client credits x [unpaid share x rate + paid share x min(rate, client_cash_spread)] (the paid share
    earns the fixed 0.50% spread, the unpaid share earns the full rate: this is where the rate beta sits) + own capital
    (ex the surplus counted as cash, capital_float_0) x rate + other NII
    (securities lending, sweeps, own-capital float; residual of nii_0, grows with balances). Case drivers
    margin_loans_per_account_growth / credits_per_account_growth (default: equity_per_account_growth); spread_drift applies
    to margin loans + credits. Required capital = required_capital_pct_margin_loans x Δ margin loans (Rule 15c3-1:
    requirement ~2% of debit items) + required_capital_pct_credits x Δ credits.
  * surplus_in_spread: false (coarse mode) removes the surplus-cash interest from the base spread instead of subtracting a
    fixed amount, so interest on a surplus that is already counted as cash does not grow with balances.
  * calibration(): the drivers' year-0 revenue and pretax margin vs revenue_0 / pretax_margin_0.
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
        elif parts[0] == "valuation":      # broker.valuation.<key>[.<sub>] (equity model: terminal ROE, growth, SBC)
            tgt = b.setdefault("valuation", {})
            for p in parts[1:-1]:
                tgt = tgt.setdefault(p, {})
            tgt[parts[-1]] = {**tgt[parts[-1]], "value": o["value"]} if isinstance(tgt.get(parts[-1]), dict) else o["value"]
        else:
            tgt = b["params"]
            tgt[parts[0]] = {**tgt[parts[0]], "value": o["value"]} if isinstance(tgt.get(parts[0]), dict) else o["value"]
    return b


def _split(P: dict) -> bool:
    return P.get("margin_loans_0") is not None and P.get("credits_0") is not None


def _cc_spread(P: dict, r):
    u = P["credits_unpaid_share"]
    return u * r + (1 - u) * np.minimum(r, P.get("client_cash_spread", 0.005))


def _surplus_int(P: dict, r):
    return P.get("surplus_cash", 0.0) * np.maximum(r - P.get("surplus_yield_gap", 0.0), 0.0)


def _nii_parts0(P: dict) -> dict:
    """Year-0 NII (ex the surplus counted as cash) by pool."""
    r0 = P["rate_0"]
    if _split(P):
        ml = P["margin_loans_0"] * P["margin_loan_spread"]
        cc = P["credits_0"] * float(_cc_spread(P, r0))
        cf = P.get("capital_float_0", 0.0) * r0
        return {"nii_margin_loans": ml, "nii_credits": cc, "nii_capital_float": cf, "nii_other": P["nii_0"] - ml - cc - cf,
                "nii": P["nii_0"]}
    nii = P["iea_0"] * P["spread_0"] - float(_surplus_int(P, r0))
    return {"nii": nii}


def _year0(P: dict) -> dict:
    n = _nii_parts0(P)
    comm, fees, other = P["commissions_0"], P["fees_0"], P["other_0"]
    rev = n["nii"] + comm + fees + other
    exe = P["execution_share_of_commissions"] * comm
    pre = rev - exe - P["opex_0"]
    return {**n, "commissions": comm, "fees": fees, "other": other, "revenue": rev, "execution": exe, "opex": P["opex_0"],
            "pretax": pre, "pretax_margin": pre / rev if rev else None}


def calibration(b: dict) -> dict:
    """Year-0 revenue and pretax margin implied by the drivers vs the reported base (revenue_0, pretax_margin_0)."""
    P = {k: _v(v) for k, v in b["params"].items()}
    y0 = _year0(P)
    tr, tm = P.get("revenue_0"), P.get("pretax_margin_0")
    return {**y0, "target_revenue": tr, "target_pretax_margin": tm,
            "revenue_gap": (y0["revenue"] / tr - 1) if tr else None,
            "margin_gap": (y0["pretax_margin"] - tm) if tm is not None and y0["pretax_margin"] is not None else None}


def project(b: dict, case: str, N: int = 30) -> dict:
    P = {k: _v(v) for k, v in b["params"].items()}
    c = b["cases"][case]
    r = _path(c["rate"], N)
    if c.get("rate_shock"):
        from .sector_common import shocked as _sh
        r = _sh(c, "rate", N)
    ga = _path(c["account_growth"], N)
    if c.get("account_growth_shock"):
        from .sector_common import shocked as _sh
        ga = _sh(c, "account_growth", N)
    ge = _path(c["equity_per_account_growth"], N)
    gc = _path(c["commission_per_account_growth"], N)
    drift = _path(c.get("spread_drift") or {1: 0.0}, N)
    extra = {}
    if _split(P):
        gml = _path(c.get("margin_loans_per_account_growth") or c["equity_per_account_growth"], N)
        gcc = _path(c.get("credits_per_account_growth") or c["equity_per_account_growth"], N)
        ml = P["margin_loans_0"] * np.cumprod((1 + ga) * (1 + gml))
        cc = P["credits_0"] * np.cumprod((1 + ga) * (1 + gcc))
        bal0 = P["margin_loans_0"] + P["credits_0"]
        iea = ml + cc
        ieag = iea / np.concatenate([[bal0], iea[:-1]]) - 1
        n0 = _nii_parts0(P)
        nii_ml = ml * (P["margin_loan_spread"] + drift)
        nii_cc = cc * (_cc_spread(P, r) + drift)
        nii_o = n0["nii_other"] * iea / bal0
        nii_cf = P.get("capital_float_0", 0.0) * iea / bal0 * r      # own (non-surplus) capital invested at the policy rate
        nii = nii_ml + nii_cc + nii_cf + nii_o
        spread = nii / iea
        ml_prev = np.concatenate([[P["margin_loans_0"]], ml[:-1]])
        cc_prev = np.concatenate([[P["credits_0"]], cc[:-1]])
        extra = {"margin_loans": ml, "credits": cc, "nii_margin_loans": nii_ml, "nii_credits": nii_cc, "nii_capital_float": nii_cf,
                 "nii_other": nii_o}
    else:
        ieag = (1 + ga) * (1 + ge) - 1
        iea = P["iea_0"] * np.cumprod(1 + ieag)
        if P.get("surplus_in_spread", True):
            spread = np.maximum(P["spread_0"] + P["rate_beta"] * (r - P["rate_0"]) + drift, P["spread_floor"])
            nii = iea * spread - _surplus_int(P, r)
        else:   # surplus interest out of the base spread: it does not scale with balances
            s0 = P["spread_0"] - float(_surplus_int(P, P["rate_0"])) / P["iea_0"]
            spread = np.maximum(s0 + P["rate_beta"] * (r - P["rate_0"]) + drift, P["spread_floor"])
            nii = iea * spread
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
    if cap is not None and c.get("margin_cap_shock"):
        from .sector_common import shocked as _sh
        cap = _sh(c, "margin_cap", N)
    given = np.zeros(N)
    if cap is not None:
        given = np.maximum(pretax - cap * rev, 0.0)
        pretax = pretax - given
    rev0 = P["revenue_0"]
    growth = rev / np.concatenate([[rev0], rev[:-1]]) - 1
    margin = pretax / rev
    if _split(P):
        dcap = (P["required_capital_pct_margin_loans"] * (ml - ml_prev)
                + P.get("required_capital_pct_credits", 0.0) * (cc - cc_prev))
    else:
        iea_prev = np.concatenate([[P["iea_0"]], iea[:-1]])
        dcap = P["required_capital_pct_assets"] * P["assets_to_iea"] * (iea - iea_prev)
    return {**extra, "rate": r, "account_growth": ga, "iea": iea, "iea_growth": ieag, "spread": spread, "nii": nii,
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
        "calibration": calibration(b),
    }
    return d


# ------------------------------------------------------------------ owner-earnings valuation (2026-12-14, v2)
# Muse/You note: a broker is valued on owner earnings at the cost of equity:
#   net income_t   = pretax_t x (1 - tax) - SBC_t x (1 - tax)    (SBC charged once here; set sbc_in_opex: true if opex has it)
#   owner_t        = net income_t - regulatory capital consumed by balance growth_t (required_capital_increase)
#   value          = sum owner_t / (1+ke)^t + terminal + ALL excess capital above the target buffer today (cash fact)
#   terminal       = E_N x (1+g) x (1 - g / ROE_T) / (ke - g): growth beyond N needs retained capital at the incremental ROE
# The margin cap stays per case (competition on client pricing, the broker's real constraint); rate risk only in the rate path.

def build_equity(t: str, b: dict, u: dict, se: dict, N: int = 30) -> dict:
    V = b.get("valuation") or {}
    P = {k: _v(v) for k, v in b["params"].items()}
    cases = {}
    for c in CASES:
        pr = project(b, c, N)
        rev = pr["revenue"]
        sbc = 0.0 if V.get("sbc_in_opex", True) else _path(V.get("sbc_pct_revenue", 0.0), N) * rev
        tax = float(P["tax"])
        ni = pr["pretax"] * (1 - tax) - sbc * (1 - tax)
        rows = {"policy_rate": pr["rate"], "accounts_growth": pr["account_growth"], "interest_earning_assets": pr["iea"],
                "net_interest_income": pr["nii"], "commissions": pr["commissions"], "revenue": rev, "pretax": pr["pretax"],
                "pretax_margin": pr["margin"], "net_income": ni, "capital_retained": pr["required_capital_increase"]}
        for k in ("margin_loans", "credits"):
            if k in pr:
                rows[k] = pr[k]
        cases[c] = {"earnings": ni, "retained": pr["required_capital_increase"], "book": None,
                    "roe_terminal": float(_v((V.get("terminal_roe_cases") or {}).get(c, V.get("terminal_roe", 0.4)))), "rows": rows}
    w = {**se["wacc"], **(V.get("cost_of_equity") or {})}
    return {"method": "broker_owner_earnings", "horizon": N, "base": {"year": int(u["roll_forward"]["base_year"])},
            "cases": cases, "cost_of_equity": w,
            "terminal_growth": float(_v(V.get("terminal_growth", b["params"].get("terminal_growth", 0.025)))),
            "sheet": {"value_ps": None}, "flags": [], "calibration": calibration(b),
            "tab": "broker: owner earnings (net income − regulatory capital for balance growth) at the cost of equity; excess capital as value"}
