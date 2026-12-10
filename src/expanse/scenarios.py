"""Scenario aggregation, Monte Carlo P(>hurdle), and model-confidence caps."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import numpy as np

from . import dcf
from .dcf import HORIZONS, irr_vec, price_reporting, to_eur
from .schema import Assumptions
from .variants import holdco_nav_cases, private_preipo_report

CASES = ("strict", "central", "upper")


def _det(a: Assumptions, scenario: str):
    if a.variant == "holdco_nav":
        proj, cases = holdco_nav_cases(a, scenario)
        return proj, cases, None
    dr = dcf.resolve_drivers(a, scenario)
    proj = dcf.project(a, dr)
    te = a.scenarios[scenario].tail_event
    if te is not None:
        proj = dcf.apply_tail(proj, te.year, te.value_loss)
    cases = dcf.value_cases(a, dr, proj)
    return proj, cases, dr


def _f(x) -> float:
    v = float(np.asarray(x).reshape(-1)[0])
    return v if np.isfinite(v) else float("nan")


@dataclass
class ValuationResult:
    scenarios: dict
    weighted: dict
    monte_carlo: dict
    confidence: dict
    market: dict
    flags: list
    projections: dict      # scenario -> projection arrays (1-D lists) for reporting / Excel
    variant_report: dict


def run_valuation(a: Assumptions, hurdle: float = 0.15, today: dt.date | None = None, mc: bool = True) -> ValuationResult:
    today = today or dt.date.today()
    drift = a.fx.drift()
    price = price_reporting(a)
    flags: list[str] = []
    scen_out, projections = {}, {}
    det = {}
    for name, sc in a.scenarios.items():
        proj, cases, dr = _det(a, name)
        det[name] = (proj, cases)
        row = {"probability": sc.probability, "narrative": sc.narrative}
        for c in CASES:
            row[c] = {
                "value_today": _f(cases.value_today[c]),
                **{f"exit_ps_y{N}": _f(cases.exit_ps[c][N]) for N in HORIZONS},
                **{f"multiple_y{N}": _f(cases.multiple[c][N]) for N in HORIZONS},
                **{f"cagr_{N}y_local": _f(cases.irr[c][N]) for N in HORIZONS},
                **{f"cagr_{N}y_eur": _f(to_eur(cases.irr[c][N], drift)) for N in HORIZONS},
                **{f"wealth_multiple_{N}y": _f(1 + cases.irr[c][N]) ** N for N in HORIZONS},
            }
        row["justified_multiple"] = {f"y{N}": _f(cases.justified[N]) for N in HORIZONS}
        row["current_multiple"] = _f(cases.current_multiple)
        if dr is not None:
            row["central_net_premium"] = dr.premium
        scen_out[name] = row
        projections[name] = {k: np.asarray(v).reshape(-1).tolist() for k, v in proj.items()
                             if np.ndim(v) >= 1 and np.asarray(v).size in (dcf.H, 1)}

    # probability-weighted path (expected per-share flows) -> IRR
    weighted = {}
    probs = {k: s.probability for k, s in a.scenarios.items()}
    for c in CASES:
        weighted[c] = {}
        weighted[c]["value_today"] = sum(probs[k] * scen_out[k][c]["value_today"] for k in probs)
        for N in HORIZONS:
            cf = sum(probs[k] * det[k][1].cashflows[c][N] for k in probs)
            irr = _f(irr_vec(cf))
            weighted[c][f"cagr_{N}y_local"] = irr
            weighted[c][f"cagr_{N}y_eur"] = _f(to_eur(irr, drift))
            weighted[c][f"exit_ps_y{N}"] = sum(probs[k] * scen_out[k][c][f"exit_ps_y{N}"] for k in probs)
        weighted[c]["upside_to_value"] = weighted[c]["value_today"] / price - 1

    # history sanity bound on central multiple
    hr = a.history.multiple_range
    if hr and a.variant != "holdco_nav":
        m5 = scen_out["base"]["central"]["multiple_y5"]
        if np.isfinite(m5) and m5 < 0.7 * hr[0]:
            flags.append(f"REVIEW central Y5 exit multiple {m5:.1f}x is >30% below the historical range {hr[0]}–{hr[1]}x: "
                         "show evidence of deteriorating economics (falling incremental returns, slower reinvestment, "
                         "weaker moat), or revisit premiums / fade / RONIC (conventions.md). "
                         + (f"Modeler's explanation: {a.exit.outside_range_explanation}" if a.exit.outside_range_explanation else ""))
        elif np.isfinite(m5) and not (hr[0] <= m5 <= hr[1]):
            msg = f"central Y5 exit multiple {m5:.1f}x outside historical range {hr[0]}–{hr[1]}x"
            if a.exit.outside_range_explanation:
                flags.append(f"INFO {msg} (explained: {a.exit.outside_range_explanation})")
            else:
                flags.append(f"WARN {msg}; add exit.outside_range_explanation")

    # scenario symmetry: bull and bear should sit at similar distances from base unless explained
    sc = r_sc = scen_out
    if "bear" in sc and "bull" in sc:
        b0 = sc["base"]["central"]["cagr_5y_local"]
        dn = b0 - sc["bear"]["central"]["cagr_5y_local"]
        up = sc["bull"]["central"]["cagr_5y_local"] - b0
        pb, pu = a.scenarios["bear"].probability, a.scenarios["bull"].probability
        skew = (pu * up - pb * dn)
        if np.isfinite(skew) and skew < -0.02 and not getattr(a.confidence, "rationale", "").lower().count("skew"):
            flags.append(f"INFO downside-skewed scenarios: bull +{up:.1%} × {pu:.0%} vs bear −{dn:.1%} × {pb:.0%} "
                         "(probability-weighted skew {:.1%}). Conventions default 25/50/25 with symmetric spreads; "
                         "explain the skew in confidence.rationale (include the word 'skew') if intended.".format(skew))

    mc_out = monte_carlo(a, hurdle) if mc else {}

    # confidence caps
    rating = a.confidence.rating
    caps = []
    order = {"low": 0, "medium": 1, "high": 2}
    if a.variant == "private_preipo" and not (a.private_preipo and a.private_preipo.audited_financials):
        caps.append(("low", "private company without audited financials"))
    if mc_out and mc_out.get("central_5y_eur_p90") is not None:
        spread = mc_out["central_5y_eur_p90"] - mc_out["central_5y_eur_p10"]
        if spread > 0.25:
            caps.append(("medium", f"wide Monte Carlo dispersion (P10–P90 spread {spread:.0%})"))
    pdate = a.market.price.date
    pdate = pdate if isinstance(pdate, dt.date) else dt.date.fromisoformat(str(pdate))
    age = (today - pdate).days
    if age > 7:
        flags.append(f"WARN price is {age} days old ({pdate}); refresh with `expanse price {a.ticker}`")
    final = rating
    for lvl, why in caps:
        if order[lvl] < order[final]:
            final = lvl
    confidence = {"analyst": rating, "final": final, "rationale": a.confidence.rationale,
                  "caps": [f"{l}: {w}" for l, w in caps]}

    vr = private_preipo_report(a) if a.variant == "private_preipo" else {}
    if a.variant == "holdco_nav":
        p0 = det["base"][0]
        vr = {"nav_ps_today": float(p0["nav0_ps"]), "current_discount": float(p0["current_discount"])}

    # long-run implied return: flat discount rate at which the probability-weighted STRICT value (30-year forecast +
    # terminal value, no exit multiple) equals today's price (same definition as the unified model's long-run return)
    lr = None
    if a.variant != "holdco_nav":
        try:
            import copy as _c

            from scipy.optimize import brentq

            def v_at(rate):
                b = _c.deepcopy(a)
                b.wacc.base.value = rate - sum(x.value for x in b.wacc.adders)
                return sum(sc_.probability * float(dcf.value_cases(b, dr_, pr_).value_today["strict"][0])
                           for sc_, dr_, pr_ in ((a.scenarios[k], *_dr_pr(b, k)) for k in a.scenarios)) - price
            lo = max(sc_.terminal_growth or a.terminal.growth.value for sc_ in a.scenarios.values()) + 0.004
            if v_at(lo) > 0 > v_at(0.6):
                lr = brentq(v_at, lo, 0.6, xtol=1e-5)
        except Exception:  # noqa: BLE001
            lr = None
    long_run = {"irr_long_run_local": _f(lr) if lr is not None else None,
                "irr_long_run_eur": _f(to_eur(lr, drift)) if lr is not None else None}
    market = {"price": a.market.price.value, "currency": a.market.trading_currency,
              "price_reporting_ccy": price, "price_date": str(pdate),
              "shares_diluted_m": a.market.shares_diluted.value,
              "net_debt_m": dcf.total_net_debt(a), "wacc": a.wacc.total(),
              "market_cap_m": price * a.market.shares_diluted.value, **long_run}
    return ValuationResult(scen_out, weighted, mc_out, confidence, market, flags, projections, vr)


def _dr_pr(a: Assumptions, name: str):
    dr = dcf.resolve_drivers(a, name)
    pr = dcf.project(a, dr)
    te = a.scenarios[name].tail_event
    if te is not None:
        pr = dcf.apply_tail(pr, te.year, te.value_loss)
    return dr, pr


def monte_carlo(a: Assumptions, hurdle: float = 0.15) -> dict:
    mcp = a.monte_carlo
    rng = np.random.default_rng(mcp.seed)
    names = list(a.scenarios)
    probs = np.array([a.scenarios[k].probability for k in names])
    pick = rng.choice(len(names), size=mcp.n, p=probs)
    drift = a.fx.drift()
    res5 = np.full(mcp.n, np.nan)
    res10 = np.full(mcp.n, np.nan)
    for i, name in enumerate(names):
        idx = np.where(pick == i)[0]
        k = idx.size
        if k == 0:
            continue
        mshock = np.exp(rng.normal(0, mcp.multiple_sd, k) - mcp.multiple_sd ** 2 / 2)
        if a.variant == "holdco_nav":
            _, cases = holdco_nav_cases(a, name, n=k, ret_shock=rng.normal(0, mcp.growth_sd, k),
                                        disc_shock=rng.normal(0, mcp.multiple_sd / 3, k))
        else:
            dr = dcf.resolve_drivers(a, name)
            dr.organic_growth = dr.organic_growth[None, :] + rng.normal(0, mcp.growth_sd, (k, 1))
            dr.ebit_margin = dr.ebit_margin[None, :] + rng.normal(0, mcp.margin_sd, (k, 1))
            proj = dcf.project(a, dr, n=k)
            te = a.scenarios[name].tail_event
            if te is not None:
                proj = dcf.apply_tail(proj, te.year, te.value_loss)
            cases = dcf.value_cases(a, dr, proj, mult_shock=mshock)
        res5[idx] = to_eur(cases.irr["central"][5], drift)
        res10[idx] = to_eur(cases.irr["central"][10], drift)
    ok5 = res5[np.isfinite(res5)]
    ok10 = res10[np.isfinite(res10)]
    q = lambda arr, p: float(np.percentile(arr, p)) if arr.size else None  # noqa: E731
    return {
        "n": int(mcp.n), "seed": mcp.seed, "hurdle": hurdle,
        "p_gt_hurdle_5y": float((ok5 > hurdle).mean()) if ok5.size else None,
        "p_gt_hurdle_10y": float((ok10 > hurdle).mean()) if ok10.size else None,
        "p_loss_5y": float((ok5 < 0).mean()) if ok5.size else None,
        "central_5y_eur_p10": q(ok5, 10), "central_5y_eur_p50": q(ok5, 50), "central_5y_eur_p90": q(ok5, 90),
        "central_10y_eur_p50": q(ok10, 50),
        "invalid_draws": int((~np.isfinite(res5)).sum()),
    }
