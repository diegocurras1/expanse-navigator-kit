"""Variant valuation paths that do not fit the operating-company projection.

- holdco_nav: market-NAV model (Acme-type). Investee dividends counted once (inside
  stake total return). Returns flow from holdco dividends + exit at NAV × (1 − discount).
- private_preipo: uses the standard projection for the revenue-scenario cross-check; this module
  adds last-round / vehicle premium reporting.
"""
from __future__ import annotations

import numpy as np

from .dcf import HORIZONS, Cases, H, interp, irr_vec, merge_anchor, price_reporting
from .schema import Assumptions


def holdco_nav_cases(a: Assumptions, scenario: str = "base", n: int = 1,
                     ret_shock: np.ndarray | None = None, disc_shock: np.ndarray | None = None) -> tuple[dict, Cases]:
    h = a.holdco_nav
    ov = a.scenarios[scenario].overrides
    ret = interp(merge_anchor(h.stake_total_return, ov.get("stake_total_return")))
    cost = interp(merge_anchor(h.holdco_cost_pct_nav, ov.get("holdco_cost_pct_nav")))
    pay = interp(merge_anchor(h.payout_pct_nav, ov.get("payout_pct_nav")))
    ret = np.broadcast_to(ret, (n, H)) + (0 if ret_shock is None else ret_shock[:, None])

    gross = sum(s.value.value * (1 - s.haircut) for s in h.stakes)
    nd = a.market.net_debt.value
    shares = a.market.shares_diluted.value
    nav0 = gross - nd
    nav0_ps = nav0 / shares
    price = price_reporting(a)
    cur_disc = 1 - price / nav0_ps

    # NAV per share path: grows with stake total return on gross assets, less costs and payout
    # (leverage effect: return applies to gross; net debt held constant per share).
    gross_ps = np.empty((n, H))
    div_ps = np.empty((n, H))
    g_prev = np.full(n, gross / shares)
    ndps = nd / shares
    for t in range(H):
        nav_prev = g_prev - ndps
        div = nav_prev * pay[t]
        g_new = g_prev * (1 + ret[:, t]) - nav_prev * cost[t] - div
        gross_ps[:, t] = g_new
        div_ps[:, t] = div
        g_prev = g_new
    nav_ps = gross_ps - ndps

    r = a.wacc.total()
    disc = {
        "strict": np.full(n, h.strict_exit_discount.value),
        "central": np.full(n, h.central_exit_discount.value) + (0 if disc_shock is None else disc_shock),
        "upper": np.full(n, cur_disc),
    }
    exits, mults, irrs, cfs = ({k: {} for k in disc} for _ in range(4))
    for N in HORIZONS:
        for k, d in disc.items():
            ex = nav_ps[:, N - 1] * (1 - d)
            exits[k][N] = ex
            mults[k][N] = 1 - d  # price / NAV
            cf = np.concatenate([np.full((n, 1), -price), div_ps[:, :N]], axis=1)
            cf[:, N] += ex
            cfs[k][N] = cf
            irrs[k][N] = irr_vec(cf)
    t5 = np.arange(1, 6)
    value_today = {
        k: (div_ps[:, :5] / (1 + r) ** t5).sum(axis=1) + exits[k][5] / (1 + r) ** 5 for k in disc
    }
    cases = Cases(value_today, exits, mults, irrs, {N: mults["strict"][N] for N in HORIZONS},
                  np.full(n, 1 - cur_disc), cfs)
    proj = dict(nav_ps=nav_ps, div_ps=div_ps, nav0_ps=nav0_ps, current_discount=cur_disc,
                gross_assets=gross, revenue=nav_ps * shares, fcf_ps=div_ps)
    return proj, cases


def private_preipo_report(a: Assumptions) -> dict:
    pp = a.private_preipo
    price = price_reporting(a)
    implied_equity = price * a.market.shares_diluted.value
    out = {
        "last_round_valuation": pp.last_round_valuation.value,
        "last_round_date": str(pp.last_round_date),
        "entry_equity_value": implied_equity,
        "premium_to_last_round": implied_equity / pp.last_round_valuation.value - 1,
        "audited_financials": pp.audited_financials,
    }
    if pp.vehicle_nav_per_unit is not None:
        out["vehicle_premium_to_nav"] = a.market.price.value / pp.vehicle_nav_per_unit.value - 1
    return out
