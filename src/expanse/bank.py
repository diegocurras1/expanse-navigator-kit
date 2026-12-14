"""Digital-bank model (2026-12-14, You: "ACME is a digital bank; my model and the CIO view need to fit it").

A bank is not "last year's revenue x growth x margin". Its revenue and costs come from customers, the credit book, deposits
and the policy rate, and its growth needs equity:

  customers_t      = customers_{t-1} x (1 + customer growth)
  book_t           = customers_t x credit book per customer        (book per customer grows with its own path)
  deposits_t       = customers_t x deposits per customer
  rate_t           = policy rate (case path; local rates, e.g. Selic / TIIE blend)
  interest income  = average book x credit yield,   credit yield = yield_0 + yield_beta x (rate - rate_0) + yield drift
  float income     = (deposits + equity + non-interest funding - book) x rate x float_capture   (liquidity not lent out earns
                     ~the policy rate; non-interest funding = noninterest_funding_to_book x book, e.g. payables to card networks)
  fees and other   = customers x fee revenue per customer
  revenue          = interest income + float income + fees               (IFRS revenue, gross of funding cost)
  funding cost     = average deposits x rate x funding_ratio (+ drift)   (e.g. 87% of CDI)
  credit losses    = average book x cost of risk (case path)
  operating costs  = customers x cost to serve + fixed costs (growing with inflation)
  pretax           = revenue - funding - credit losses - operating costs; above the case margin cap it is competed away
  required equity  = equity_ratio x book; its growth is retained, not distributable (the ΔNWC row of the standard structure)

Credit risk sits in ONE channel: cost of risk (per case). Rate risk sits in the rate path only (it moves float income, funding
cost and the credit yield together). Each of the five cases has its own drivers. The result is written in your standard
structure (per-case growth, margin and required-capital paths), so the unified engine, the CIO view (bank.* overrides),
scenarios, Monte Carlo and the workbook work unchanged.

Inputs: companies/<T>/bank.yaml. Overrides: bank.params.<p>=value or bank.cases.<Case|all>.<driver>={year: value}.
`calibration()` reports the model's year-0 revenue and pretax margin against the reported base so the inputs can be checked.
"""
from __future__ import annotations

import numpy as np

from .io import company_dir, load_yaml
from .sector_common import CASES, apply_overrides as _apply, path as _path, shocked as _shocked, v as _v

DRIVERS = ["customer_growth", "book_per_customer_growth", "deposits_per_customer_growth", "rate", "cost_of_risk",
           "fee_per_customer_growth", "cost_to_serve_growth", "margin_cap", "yield_drift", "funding_drift"]


def load(t: str) -> dict:
    p = company_dir(t) / "bank.yaml"
    if not p.exists():
        raise FileNotFoundError(f"{p} missing")
    return load_yaml(p)


def apply_overrides(b: dict, ovs: list[dict]) -> dict:
    return _apply(b, ovs, "bank", CASES)


def _year0(P: dict) -> dict:
    # book_0 / deposits_0 are CLOSING stocks (they open year 1, whose flows use (opening + closing) / 2). Year-0 flows use the
    # year-0 AVERAGE stocks when given (book_avg_0 / deposits_avg_0); otherwise the closing stock (fast growers then show
    # only half of year-1 book growth in year-1 revenue). 2026-12-14, ACME build.
    book, dep = P.get("book_avg_0", P["book_0"]), P.get("deposits_avg_0", P["deposits_0"])
    eq = P["equity_ratio"] * book + P.get("surplus_equity_0", 0.0)
    ii = book * P["yield_0"]
    nif = P.get("noninterest_funding_to_book", 0.0) * book   # e.g. payables to card networks (interest-free card float)
    fl = max(dep + eq + nif - book, 0.0) * P["rate_0"] * P["float_capture"]
    fees = P["customers_0"] * P["fee_per_customer_0"]
    rev = ii + fl + fees
    fund = dep * P["rate_0"] * P["funding_ratio"]
    loss = book * P["cost_of_risk_0"]
    opex = P["customers_0"] * P["cost_to_serve_0"] + P["fixed_costs_0"]
    pre = rev - fund - loss - opex
    return {"interest_income": ii, "float_income": fl, "fees": fees, "revenue": rev, "funding": fund, "credit_losses": loss,
            "opex": opex, "pretax": pre, "pretax_margin": pre / rev if rev else None}


def calibration(b: dict) -> dict:
    P = {k: _v(v) for k, v in b["params"].items()}
    y0 = _year0(P)
    tgt_r, tgt_m = P.get("revenue_0"), P.get("pretax_margin_0")
    return {**y0, "target_revenue": tgt_r, "target_pretax_margin": tgt_m,
            "revenue_gap": (y0["revenue"] / tgt_r - 1) if tgt_r else None,
            "margin_gap": (y0["pretax_margin"] - tgt_m) if tgt_m is not None and y0["pretax_margin"] is not None else None}


def project(b: dict, case: str, N: int = 30) -> dict:
    P = {k: _v(v) for k, v in b["params"].items()}
    c = b["cases"][case]
    gcu = _shocked(c, "customer_growth", N)
    gbk = _path(c["book_per_customer_growth"], N)
    gdp = _path(c["deposits_per_customer_growth"], N)
    rate = _shocked(c, "rate", N)
    cor = _shocked(c, "cost_of_risk", N)
    gfee = _path(c.get("fee_per_customer_growth") or {1: 0.0}, N)
    gcts = _path(c.get("cost_to_serve_growth") or {1: P.get("cost_to_serve_growth", 0.0)}, N)
    ydr = _path(c.get("yield_drift") or {1: 0.0}, N)
    fdr = _path(c.get("funding_drift") or {1: 0.0}, N)
    cust = P["customers_0"] * np.cumprod(1 + gcu)
    bpc = (P["book_0"] / P["customers_0"]) * np.cumprod(1 + gbk)
    dpc = (P["deposits_0"] / P["customers_0"]) * np.cumprod(1 + gdp)
    book, dep = cust * bpc, cust * dpc
    book_prev = np.concatenate([[P["book_0"]], book[:-1]])
    dep_prev = np.concatenate([[P["deposits_0"]], dep[:-1]])
    book_avg, dep_avg = (book + book_prev) / 2, (dep + dep_prev) / 2
    eq = P["equity_ratio"] * book + P.get("surplus_equity_0", 0.0)
    yld = np.maximum(P["yield_0"] + P["yield_beta"] * (rate - P["rate_0"]) + ydr, P.get("yield_floor", 0.0))
    ii = book_avg * yld
    nif = P.get("noninterest_funding_to_book", 0.0) * book_avg
    fl = np.maximum(dep_avg + eq + nif - book_avg, 0.0) * rate * P["float_capture"]
    fees = cust * P["fee_per_customer_0"] * np.cumprod(1 + gfee)
    rev = ii + fl + fees
    fund = dep_avg * rate * np.maximum(P["funding_ratio"] + fdr, 0.0)
    loss = book_avg * cor
    cts = P["cost_to_serve_0"] * np.cumprod(1 + gcts)
    fcg = b["params"].get("fixed_cost_growth", 0.04)   # scalar or {year: value} path (2026-12-14, ACME)
    fixed = P["fixed_costs_0"] * np.cumprod(1 + (_path(fcg, N) if isinstance(fcg, dict) and "value" not in fcg else np.full(N, float(_v(fcg)))))
    opex = cust * cts + fixed
    pretax = rev - fund - loss - opex
    cap = _path(c["margin_cap"], N) if c.get("margin_cap") else None
    given = np.zeros(N)
    if cap is not None:
        given = np.maximum(pretax - cap * rev, 0.0)
        pretax = pretax - given
    rev0 = P["revenue_0"]
    # rescale to the reported base so the model's level matches the facts (the drivers set the shape, the facts the level)
    k = rev0 / _year0(P)["revenue"] if P.get("anchor_to_reported", True) and _year0(P)["revenue"] else 1.0
    rev_s = rev * k
    growth = rev_s / np.concatenate([[rev0], rev_s[:-1]]) - 1
    margin = pretax / rev
    req = P["equity_ratio"] * (book - book_prev) * k
    return {"customers": cust, "book": book, "deposits": dep, "rate": rate, "credit_yield": yld, "interest_income": ii,
            "float_income": fl, "fees": fees, "revenue": rev_s, "funding": fund, "credit_losses": loss, "cost_of_risk": cor,
            "opex": opex, "pretax": pretax, "passed_to_clients": given, "growth": growth, "margin": margin,
            "required_equity_increase": req, "required_capital_pct_rev": req / rev_s, "equity": eq}


def to_standard(t: str, b: dict, base_year: int, wacc: dict, balance: dict, tgr: float, N: int = 30) -> dict:
    P = {k: _v(v) for k, v in b["params"].items()}
    pr = {c: project(b, c, N) for c in CASES}
    base = pr["Base"]
    tax = _path(b["params"]["tax"], N) if isinstance(b["params"].get("tax"), dict) and "value" not in b["params"]["tax"] \
        else np.full(N, float(P["tax"]))
    cx = b["params"]["capex_pct"]   # scalar or {year: value} path (2026-12-14: ACME capex fades with growth)
    capex = _path(cx, N) if isinstance(cx, dict) and "value" not in cx else np.full(N, float(P["capex_pct"]))
    return {
        "layout": "standard", "tab": "digital-bank model (bank.yaml: customers, credit book and deposits per customer, policy "
                                     "rate, credit yield, float, funding cost, cost of risk, cost to serve, required equity)",
        "horizon": N, "first_year": base_year + 1, "base": {"year": base_year, "revenue": P["revenue_0"]},
        "selected": {"growth": "Base", "margin": "Base"},
        "growth_cases": {"periods": [[i, i] for i in range(1, N + 1)], **{c: list(map(float, pr[c]["growth"])) for c in CASES}},
        "margin_cases": {c: float(pr[c]["margin"][-1]) for c in CASES},
        "growth_paths": {c: list(map(float, pr[c]["growth"])) for c in CASES},
        "margin_paths": {c: list(map(float, pr[c]["margin"])) for c in CASES},
        "nwc_paths": {c: list(map(float, pr[c]["required_capital_pct_rev"])) for c in CASES},
        "margin_y1": float(base["margin"][0]),
        "paths": {"growth_delta": [0.0] * N, "margin_delta": [0.0] * N, "tax": list(map(float, tax)),
                  "capex_pct": list(map(float, capex)), "da_pct": [float(P["da_pct"])] * N,
                  "nwc_pct": list(map(float, base["required_capital_pct_rev"]))},
        "terminal_growth": tgr, "wacc": wacc, "balance": balance, "sheet": {"value_ps": None}, "flags": [],
        "history": b.get("history") or {}, "sector_detail": {c: {k: list(map(float, v)) for k, v in pr[c].items()} for c in CASES},
        "calibration": calibration(b),
    }


# ------------------------------------------------------------------ distributable-earnings valuation (2026-12-14, v2)
# Muse/You note: a bank is valued on equity cash flow, not firm FCF. The projection above stays (customers, book,
# deposits, rate, yield, float, funding, cost of risk, cost to serve); the valuation layer is:
#   net income_t      = pretax_t x (1 - tax_t) - SBC_t                      (SBC charged once, here)
#   required equity_t = CET1 target x RWA_t + management buffer;  RWA_t = rwa_density x book_t (+ op-risk share of revenue)
#   distributable_t   = net income_t - (required equity_t - required equity_{t-1})
#   book_t            = book_{t-1} + net income_t - distributable_t            (clean surplus: book = required equity path)
#   terminal          = book_N x (ROE_T - g) / (ke - g), ROE_T per case (normalised, competition fades ROE)
# The margin cap is NOT used here: competition enters as a fade of the credit yield / fee per customer (case drivers)
# and the terminal ROE; credit stress therefore shows in value through cost of risk.

def _equity_case(b: dict, case: str, N: int) -> dict:
    P = {k: _v(v) for k, v in b["params"].items()}
    V = b.get("valuation") or {}
    bb = {**b, "cases": {**b["cases"], case: {k: x for k, x in b["cases"][case].items() if k != "margin_cap"}}}
    pr = project(bb, case, N)
    rev = pr["revenue"]
    k = rev[0] / (pr["interest_income"][0] + pr["float_income"][0] + pr["fees"][0])      # anchor scale (facts level)
    pretax = pr["pretax"] * k
    taxp = b["params"].get("tax")
    tax = _path(taxp, N) if isinstance(taxp, dict) and "value" not in taxp else np.full(N, float(_v(taxp)))
    sbc = _path(V.get("sbc_pct_revenue", 0.0), N) * rev
    ni = pretax * (1 - tax) - sbc * (1 - tax)
    book_gross = pr["book"] * k
    rwa = _path(V.get("rwa_density", 0.85), N) * book_gross + _path(V.get("op_risk_rwa_pct_revenue", 0.0), N) * rev
    cet1 = _path((V.get("cet1_target_cases") or {}).get(case, V.get("cet1_target", 0.13)), N)
    buf = float(_v(V.get("buffer_over_required", 0.0)))
    req = cet1 * rwa * (1 + buf)
    eq0 = float(_v(V["equity_0"]))
    req0 = float(_v(V.get("required_equity_0", eq0)))
    req_prev = np.concatenate([[req0], req[:-1]])
    dist = ni - (req - req_prev)
    book = req
    roe_t = (V.get("terminal_roe_cases") or {}).get(case, V.get("terminal_roe", 0.2))
    rows = {"customers": pr["customers"], "credit_book": book_gross, "deposits": pr["deposits"] * k, "policy_rate": pr["rate"],
            "credit_yield": pr["credit_yield"], "revenue": rev, "funding_cost": pr["funding"] * k, "credit_losses": pr["credit_losses"] * k,
            "cost_of_risk": pr["cost_of_risk"], "operating_costs": pr["opex"] * k, "pretax": pretax, "tax_rate": tax, "sbc": sbc,
            "net_income": ni, "rwa": rwa, "cet1_target": cet1, "required_equity": req,
            "roe": ni / np.where(req_prev > 0, req_prev, np.nan), "efficiency_ratio": (pr["opex"] * k + sbc) / rev}
    return {"earnings": ni, "retained": req - req_prev, "book": book, "roe_terminal": float(_v(roe_t)), "rows": rows,
            "excess_equity_0": eq0 - req0}


def build_equity(t: str, b: dict, u: dict, se: dict, N: int = 30) -> dict:
    V = b.get("valuation") or {}
    cases = {c: _equity_case(b, c, N) for c in CASES}
    w = {**se["wacc"], **(V.get("cost_of_equity") or {})}
    return {"method": "bank_distributable", "horizon": N, "base": {"year": int(u["roll_forward"]["base_year"])},
            "cases": cases, "book_0": float(_v(V.get("required_equity_0", V["equity_0"]))),
            "cost_of_equity": w, "terminal_growth": float(_v(V.get("terminal_growth", b["params"].get("terminal_growth", 0.025)))),
            "structural_discount": float(_v(V.get("structural_discount", 0.0))), "sheet": {"value_ps": None}, "flags": [],
            "calibration": calibration(b), "tab": "digital bank: distributable earnings (net income − CET1 equity for RWA growth) "
                                                  "at the cost of equity; terminal on normalised ROE; residual-income check",
            "excess_equity_0": cases["Base"]["excess_equity_0"]}
