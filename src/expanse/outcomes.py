"""Optionality outcome tree (the user 2026-12-07) - decision model for the optionality sleeve.

Per name (companies/<T>/outcomes.yaml), four discrete 10-year outcomes: breakout / success / muddle / failure.
Each outcome: probability, year-10 revenue (CAGR or level), year-10 owner-earnings margin (FCF or net margin,
SBC as a cost), exit multiple on those earnings, annual dilution, optional year-10 net cash, evidence.

   equity_10 = revenue_10 x margin_10 x multiple + net_cash_10        (or equity_value_y10 directly)
   value_ps_10 = equity_10 / (shares x (1+dilution)^10) x fx_to_price
   payoff = value_ps_10 / price  ;  outcome CAGR = payoff^(1/10) - 1 (+ fx drift for EUR)

Outputs (engine only; never estimated in prose):
   prob-weighted 10y CAGR  = (sum p x payoff)^(1/10) - 1       (mean of the payoffs - the right number for a basket)
   median-outcome CAGR, breakout payoff multiple, P(loss > 50%) over 10y,
   price-implied breakout probability = breakout probability (others rescaled pro rata) that makes the
   prob-weighted return equal the 15% hurdle (and 0%, i.e. what the price needs just to break even).

The unified DCF and your sheet stay visible for these names as "reference, not decision".
"""
from __future__ import annotations

import datetime as dt
import json

import yaml

from .io import company_dir, root

OUTCOMES = ["breakout", "success", "muddle", "failure"]
HORIZON = 10
HURDLE = 0.15


class OutcomeError(ValueError):
    pass


def load(t: str) -> dict | None:
    p = company_dir(t) / "outcomes.yaml"
    return yaml.safe_load(p.read_text()) if p.exists() else None


def _v(x):
    return x.get("value") if isinstance(x, dict) else x


def validate(d: dict) -> list[str]:
    """Hard errors -> OutcomeError; returns soft flags."""
    errs, flags = [], []
    oc = d.get("outcomes") or {}
    missing = [k for k in OUTCOMES if k not in oc]
    if missing:
        errs.append(f"missing outcomes: {missing}")
    ps = [float(_v(oc[k].get("probability")) or 0) for k in OUTCOMES if k in oc]
    if abs(sum(ps) - 1) > 1e-6:
        errs.append(f"probabilities sum to {sum(ps):.3f}, not 1")
    for k in OUTCOMES:
        o = oc.get(k) or {}
        if not o.get("evidence"):
            errs.append(f"{k}: evidence list required (what has to be true + what we have seen so far)")
        if o.get("equity_value_y10") is None and (o.get("margin_y10") is None or o.get("exit_multiple") is None
                                                  or (o.get("revenue_cagr") is None and o.get("revenue_y10") is None)):
            errs.append(f"{k}: needs revenue_cagr|revenue_y10 + margin_y10 + exit_multiple, or equity_value_y10")
    st = d.get("start") or {}
    for f in ("price", "shares", "revenue"):
        if _v(st.get(f)) is None:
            errs.append(f"start.{f} required")
        elif isinstance(st.get(f), dict) and not st[f].get("source"):
            errs.append(f"start.{f} needs a source")
    if errs:
        raise OutcomeError("; ".join(errs))
    pb = float(_v(oc["breakout"]["probability"]))
    if pb > 0.30 and not d.get("breakout_probability_justification"):
        flags.append(f"breakout probability {pb:.0%} > 30% without breakout_probability_justification")
    if float(_v(oc["failure"]["probability"])) < 0.10:
        flags.append("failure probability < 10%: optionality names should carry a real failure branch")
    for k in OUTCOMES:
        m = _v(oc[k].get("margin_y10"))
        if m is not None and m > 0.45:
            flags.append(f"{k}: year-10 owner-earnings margin {m:.0%} > 45% - needs peer evidence")
        x = _v(oc[k].get("exit_multiple"))
        if x is not None and x > 35:
            flags.append(f"{k}: exit multiple {x}x on year-10 earnings > 35x - a 10-year-out multiple should be mature")
    return flags


def _equity10(o: dict, st: dict) -> tuple[float, float | None]:
    if o.get("equity_value_y10") is not None:
        return float(_v(o["equity_value_y10"])), None
    rev0 = float(_v(st["revenue"]))
    rev10 = float(_v(o["revenue_y10"])) if o.get("revenue_y10") is not None else rev0 * (1 + float(_v(o["revenue_cagr"]))) ** HORIZON
    nc = _v(o.get("net_cash_y10"))
    nc = float(nc) if nc is not None else float(_v(st.get("net_cash")) or 0)
    return rev10 * float(_v(o["margin_y10"])) * float(_v(o["exit_multiple"])) + nc, rev10


def run(t: str, d: dict | None = None, write: bool = True) -> dict:
    d = d or load(t)
    if d is None:
        raise OutcomeError(f"{t}: no outcomes.yaml (copy companies/_TEMPLATE/outcomes.yaml)")
    flags = validate(d)
    st = d["start"]
    price = float(_v(st["price"]))
    shares0 = float(_v(st["shares"]))
    fx = float(_v(st.get("reporting_to_price")) or 1.0)
    drift = float(_v(d.get("fx_drift_vs_eur")) or 0.0)
    default_dil = float(_v(d.get("dilution_pa")) or 0.0)
    rows = {}
    for k in OUTCOMES:
        o = d["outcomes"][k]
        eq, rev10 = _equity10(o, st)
        dil = float(_v(o.get("dilution_pa")) if o.get("dilution_pa") is not None else default_dil)
        sh10 = shares0 * (1 + dil) ** HORIZON
        vps = max(0.0, eq) / sh10 * fx
        payoff = vps / price
        rows[k] = {"probability": float(_v(o["probability"])), "revenue_y10": rev10, "equity_y10": eq, "shares_y10": sh10,
                   "value_ps_y10": vps, "payoff": payoff,
                   "cagr_10y": (payoff ** (1 / HORIZON) - 1) if payoff > 0 else -1.0,
                   "cagr_10y_eur": ((payoff ** (1 / HORIZON)) * (1 + drift) - 1) if payoff > 0 else -1.0}
    ep = sum(r["probability"] * r["payoff"] for r in rows.values())
    def cagr(x):
        return (x ** (1 / HORIZON)) * (1 + drift) - 1 if x > 0 else -1.0
    # median outcome
    acc, med = 0.0, None
    for k in sorted(OUTCOMES, key=lambda k: rows[k]["payoff"]):
        acc += rows[k]["probability"]
        if acc >= 0.5 and med is None:
            med = k
    p_half = sum(r["probability"] for r in rows.values() if r["payoff"] < 0.5)
    p_loss = sum(r["probability"] for r in rows.values() if r["payoff"] < 1.0)

    def implied(target_cagr):
        """breakout probability (other branches rescaled pro rata) giving the target prob-weighted EUR CAGR."""
        need = ((1 + target_cagr) / (1 + drift)) ** HORIZON
        pb = rows["breakout"]["probability"]
        rest = [k for k in OUTCOMES if k != "breakout"]
        prest = sum(rows[k]["probability"] for k in rest)
        er = sum(rows[k]["probability"] * rows[k]["payoff"] for k in rest) / prest if prest else 0
        b = rows["breakout"]["payoff"]
        if b <= er:
            return None
        x = (need - er) / (b - er)
        return max(0.0, min(1.0, x)) if 0 <= x <= 1 else (0.0 if x < 0 else None)
    # --- optionality lens (2026-12-10): what the price needs vs what the company delivers, asymmetry, progress
    def growth_needed(target_cagr):
        """10y revenue CAGR the price needs at the SUCCESS branch's margin, multiple, dilution and net cash."""
        o = d["outcomes"]["success"]
        rev0 = float(_v(st["revenue"]))
        dil = float(_v(o.get("dilution_pa")) if o.get("dilution_pa") is not None else default_dil)
        sh10 = shares0 * (1 + dil) ** HORIZON
        nc = _v(o.get("net_cash_y10"))
        nc = float(nc) if nc is not None else float(_v(st.get("net_cash")) or 0)
        tgt_ps = price * (((1 + target_cagr) / (1 + drift)) ** HORIZON)
        rev10 = (tgt_ps * sh10 / fx - nc) / (float(_v(o["margin_y10"])) * float(_v(o["exit_multiple"])))
        return (rev10 / rev0) ** (1 / HORIZON) - 1 if rev10 > 0 and rev0 > 0 else None
    seen = must = 0
    for k in ("breakout", "success"):
        for e in d["outcomes"][k].get("evidence") or []:
            el = str(e).lower()
            seen += el.startswith("seen")
            must += el.startswith("must be true")
    gnow = _v(d.get("growth_now"))
    if gnow is None:
        try:
            fy = yaml.safe_load((company_dir(t) / "facts.yaml").read_text()) or {}
            gnow = _v(((fy.get("facts") or {}).get("organic_growth_hist")))
        except Exception:  # noqa: BLE001
            gnow = None
    sc = d["outcomes"]["success"]
    succ_cagr = (rows["success"]["revenue_y10"] / float(_v(st["revenue"]))) ** (1 / HORIZON) - 1 if rows["success"]["revenue_y10"] else None
    fail = rows["failure"]["payoff"]
    lens = {"growth_now": float(gnow) if gnow is not None else None,
            "growth_needed_hurdle": growth_needed(HURDLE), "growth_needed_breakeven": growth_needed(0.0),
            "growth_success_case": succ_cagr, "success_margin_y10": float(_v(sc["margin_y10"])), "success_multiple": float(_v(sc["exit_multiple"])),
            "upside_x": rows["breakout"]["payoff"], "downside_loss": 1 - fail,
            "asymmetry": (rows["breakout"]["payoff"] - 1) / max(1 - fail, 1e-9) if fail < 1 else None,
            "evidence_seen": seen, "evidence_must": must,
            # progress only when the tree uses the "Seen:" / "Must be true:" convention for both kinds of evidence
            "progress": seen / (seen + must) if seen and must else None}
    res_lens = lens
    res = {"ticker": t, "as_of": str(dt.date.today()), "model": "outcome_tree", "horizon_years": HORIZON,
           "lens": res_lens,
           "price": price, "currency": d.get("price_currency"), "outcomes": rows,
           "expected_payoff": ep, "cagr_10y_eur": cagr(ep), "median_outcome": med,
           "median_cagr_10y_eur": rows[med]["cagr_10y_eur"] if med else None,
           "breakout_payoff": rows["breakout"]["payoff"], "p_loss_gt_50": p_half, "p_loss": p_loss,
           "implied_breakout_p_for_hurdle": implied(HURDLE), "implied_breakout_p_for_breakeven": implied(0.0),
           "breakout_probability": rows["breakout"]["probability"],
           "evidence_score": _v(d.get("evidence_score")), "thesis_health": d.get("thesis_health"),
           "flags": flags, "inputs": d}
    prev = latest(t)
    res["thesis_prev"] = (prev or {}).get("thesis_health")
    res["breakout_p_prev"] = (prev or {}).get("breakout_probability")
    if write:
        rd = company_dir(t) / "runs" / f"{dt.date.today()}_outcomes"
        i = 2
        while rd.exists():
            rd = company_dir(t) / "runs" / f"{dt.date.today()}_outcomes_{i}"
            i += 1
        rd.mkdir(parents=True)
        (rd / "results.json").write_text(json.dumps(res, indent=2, default=str))
        (rd / "report.md").write_text(__import__('expanse.alias', fromlist=['display']).display(report_md(res)))
        res["run_dir"] = str(rd)
    return res


def latest(t: str) -> dict | None:
    rd = company_dir(t) / "runs"
    if not rd.exists():
        return None
    ds = sorted(p for p in rd.iterdir() if "_outcomes" in p.name and (p / "results.json").exists())
    return json.loads((ds[-1] / "results.json").read_text()) if ds else None


def report_md(r: dict) -> str:
    L = [f"# {r['ticker']} — optionality outcome tree ({r['as_of']})", "",
         f"Price {r['price']:,.2f} {r.get('currency') or ''}. Horizon {r['horizon_years']} years. Decision model for the optionality sleeve; "
         "the unified DCF is reference only.", "",
         "| Outcome | P | Revenue y10 | Equity y10 | Value/share y10 | Payoff | 10y CAGR (EUR) |", "|---|---|---|---|---|---|---|"]
    for k in OUTCOMES:
        o = r["outcomes"][k]
        rv = f"{o['revenue_y10']:,.0f}" if o["revenue_y10"] is not None else "—"
        L.append(f"| {k} | {o['probability']:.0%} | {rv} | {o['equity_y10']:,.0f} | {o['value_ps_y10']:,.2f} | {o['payoff']:.2f}x | {o['cagr_10y_eur']:.1%} |")
    ib = r["implied_breakout_p_for_hurdle"]
    L += ["", f"- **Probability-weighted 10y return (EUR): {r['cagr_10y_eur']:.1%}** (expected payoff {r['expected_payoff']:.2f}x)",
          f"- Median outcome: {r['median_outcome']} ({r['median_cagr_10y_eur']:.1%}/yr)",
          f"- Breakout payoff: {r['breakout_payoff']:.1f}x at P = {r['breakout_probability']:.0%}",
          f"- P(loss > 50% over 10y): {r['p_loss_gt_50']:.0%} · P(any loss): {r['p_loss']:.0%}",
          f"- Breakout probability the price needs for 15%/yr: {('%.0f%%' % (ib * 100)) if ib is not None else 'not reachable'}; "
          f"for break-even: {('%.0f%%' % (r['implied_breakout_p_for_breakeven'] * 100)) if r['implied_breakout_p_for_breakeven'] is not None else 'n/a'}",
          ""]
    z = r.get("lens") or {}
    if z:
        f = lambda x: f"{x:.0%}" if x is not None else "n/a"  # noqa: E731
        L += ["## Optionality lens (how to read this name)",
              f"- **Growth the price needs**: {f(z.get('growth_needed_breakeven'))}/yr revenue for 10 years to break even, "
              f"{f(z.get('growth_needed_hurdle'))}/yr for 15%/yr (at the success case's {f(z.get('success_margin_y10'))} owner margin and "
              f"{z.get('success_multiple', 0):.0f}x exit). **Delivered now**: {f(z.get('growth_now'))}. Success case assumes {f(z.get('growth_success_case'))}.",
              f"- **Asymmetry**: breakout {z.get('upside_x', 0):.1f}x today's price vs failure −{f(z.get('downside_loss'))}"
              + (f" (gain/loss ratio {z['asymmetry']:.1f})" if z.get("asymmetry") is not None else ""),
              f"- **Must-be-true progress**: {z.get('evidence_seen', 0)} items already seen vs {z.get('evidence_must', 0)} still to prove ({f(z.get('progress'))})",
              ""]
    if r["flags"]:
        L += ["Flags:"] + [f"- {f}" for f in r["flags"]] + [""]
    for k in OUTCOMES:
        o = r["inputs"]["outcomes"][k]
        L += [f"## {k}", str(o.get("description") or "")] + [f"- {e}" for e in (o.get("evidence") or [])] + [""]
    return "\n".join(L)


# ------------------------------------------------------------------ sleeve (basket) view

def sleeve(weights: dict[str, float] | None = None) -> dict:
    """Optionality basket: prob-weighted return, P(basket >= 15%) by enumerating outcome combinations,
    breakouts needed, ranking on evidence / thesis health / payoff."""
    import itertools
    from .holdings_io import load
    h = load(drift=True)
    opt = [r for r in h["positions"] if r.get("sleeve") == "optionality"]
    weights = weights or {r["ticker"]: float(r["weight"]) for r in opt}
    names = []
    for r in opt:
        x = latest(r["ticker"])
        names.append({"ticker": r["ticker"], "name": r.get("name"), "weight": weights.get(r["ticker"], 0), "res": x})
    have = [n for n in names if n["res"]]
    tot = sum(n["weight"] for n in have) or 1
    out = {"names": names, "covered_weight": sum(n["weight"] for n in have), "total_weight": sum(n["weight"] for n in names)}
    if not have:
        return out
    ep = sum(n["weight"] / tot * n["res"]["expected_payoff"] for n in have)
    drift = 0.0
    out["expected_payoff"] = ep
    out["cagr_10y_eur"] = ep ** (1 / HORIZON) - 1 + drift
    need = (1 + HURDLE) ** HORIZON
    # enumerate 4^n combinations (n <= 6)
    p_hit = 0.0
    p_half = 0.0
    by_breakouts: dict[int, float] = {}
    hit_by_breakouts: dict[int, float] = {}
    for combo in itertools.product(OUTCOMES, repeat=len(have)):
        p, pay, nb = 1.0, 0.0, 0
        for n, k in zip(have, combo):
            o = n["res"]["outcomes"][k]
            p *= o["probability"]
            pay += n["weight"] / tot * o["payoff"]
            nb += k == "breakout"
        by_breakouts[nb] = by_breakouts.get(nb, 0) + p
        if pay >= need:
            p_hit += p
            hit_by_breakouts[nb] = hit_by_breakouts.get(nb, 0) + p
        if pay < 0.5:
            p_half += p
    out["p_basket_ge_hurdle"] = p_hit
    out["p_basket_loss_gt_50"] = p_half
    out["p_breakouts"] = dict(sorted(by_breakouts.items()))
    out["p_hurdle_given_breakouts"] = {k: hit_by_breakouts.get(k, 0) / v for k, v in sorted(by_breakouts.items()) if v}
    # minimal number of breakouts that clears the hurdle (others at their median outcome)
    meds = {n["ticker"]: n["res"]["outcomes"][n["res"]["median_outcome"]]["payoff"] for n in have}
    best = sorted(have, key=lambda n: -n["weight"] * n["res"]["breakout_payoff"])
    out["breakouts_needed"] = None
    for m in range(len(have) + 1):
        pay = sum(n["weight"] / tot * (n["res"]["breakout_payoff"] if i < m else meds[n["ticker"]]) for i, n in enumerate(best))
        if pay >= need:
            out["breakouts_needed"] = m
            out["breakouts_needed_names"] = [n["ticker"] for n in best[:m]]
            break
    # ranking: evidence (1-5) 40%, thesis health 30%, payoff attractiveness 30% (prob-weighted CAGR vs hurdle)
    hs = {"intact": 1.0, "watch": 0.6, "strained": 0.3, "broken": 0.0}
    for n in have:
        r = n["res"]
        ev = (r.get("evidence_score") or 2.5) / 5
        th = hs.get((r.get("thesis_health") or "watch").lower(), 0.6)
        pay = max(0.0, min(1.0, (r["cagr_10y_eur"] + 0.05) / 0.30))
        n["rank_score"] = round(100 * (0.4 * ev + 0.3 * th + 0.3 * pay), 1)
    order = sorted(have, key=lambda n: (-n["rank_score"], n["ticker"]))
    for i, n in enumerate(order, 1):
        n["rank"] = i
    out["ranking"] = [n["ticker"] for n in order]
    return out
