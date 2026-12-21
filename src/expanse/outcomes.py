"""Speculative outcome tree (the user 2026-12-07) - decision model for the speculative sleeve.

Per name (companies/<T>/outcomes.yaml), four discrete 10-year outcomes: multibagger / success / muddle / failure.
Each outcome: probability, year-10 revenue (CAGR or level), year-10 owner-earnings margin (FCF or net margin,
SBC as a cost), exit multiple on those earnings, annual dilution, optional year-10 net cash, evidence.

   equity_10 = revenue_10 x margin_10 x multiple + net_cash_10        (or equity_value_y10 directly)
   value_ps_10 = equity_10 / (shares x (1+dilution)^10) x fx_to_price
   payoff = value_ps_10 / price  ;  outcome CAGR = payoff^(1/10) - 1 (+ fx drift for EUR)

Outputs (engine only; never estimated in prose):
   prob-weighted 10y CAGR  = (sum p x payoff)^(1/10) - 1       (mean of the payoffs - the right number for a basket)
   median-outcome CAGR, multibagger payoff multiple, P(loss > 50%) over 10y,
   price-implied multibagger probability = multibagger probability (others rescaled pro rata) that makes the
   prob-weighted return equal the 15% hurdle (and 0%, i.e. what the price needs just to break even).

Extensions (2026-12-14, all optional; a tree without them runs exactly as before):
   segments:     per outcome, a list of business lines [{name, revenue_y10, margin_y10 | margin_build, exit_multiple?}];
                 equity_10 = sum(rev_i x margin_i x multiple_i) + net_cash_10 (EXMP: AI rental vs owned infrastructure).
   margin_build: per outcome or segment, owner margin = (1 - sum(costs as % revenue)) x (1 - tax_rate) - reinvestment_pct
                 (ANT: compute cost share explicit). Stored next to the resulting margin in the run.
   options:      top-level add-ons independent of the four branches [{name, probability, value_y10: {outcome: equity}}]
                 (ACME: FIND). Branch payoff = core payoff + P(option) x option payoff; the run reports each branch with and
                 without the option, what the option alone is worth, and P(loss) / median over the joint states.

The unified DCF and your sheet stay visible for these names as "reference, not decision".
"""
from __future__ import annotations

import datetime as dt
import json

import yaml

from .io import company_dir, root
from .legacy import upgrade as _legacy_upgrade

OUTCOMES = ["multibagger", "success", "muddle", "failure"]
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
        if o.get("segments"):
            for sg in o["segments"]:
                nm_ = sg.get("name", "?")
                if sg.get("revenue_y10") is None:
                    errs.append(f"{k}/{nm_}: segment needs revenue_y10")
                if sg.get("margin_y10") is None and not sg.get("margin_build"):
                    errs.append(f"{k}/{nm_}: segment needs margin_y10 or margin_build")
                if sg.get("exit_multiple") is None and o.get("exit_multiple") is None:
                    errs.append(f"{k}/{nm_}: segment needs exit_multiple (or one on the outcome)")
        elif o.get("equity_value_y10") is None and ((o.get("margin_y10") is None and not o.get("margin_build")) or o.get("exit_multiple") is None
                                                    or (o.get("revenue_cagr") is None and o.get("revenue_y10") is None)):
            errs.append(f"{k}: needs revenue_cagr|revenue_y10 + margin_y10|margin_build + exit_multiple, segments, or equity_value_y10")
    for op in d.get("options") or []:
        nm_ = op.get("name", "?")
        pr = _v(op.get("probability"))
        if pr is None or not 0 <= float(pr) <= 1:
            errs.append(f"option {nm_}: probability in [0, 1] required")
        vb = op.get("value_y10") or {}
        if not isinstance(vb, dict) or not all(kk in OUTCOMES for kk in vb):
            errs.append(f"option {nm_}: value_y10 must map outcome -> year-10 equity value (missing outcomes = 0)")
        if not op.get("evidence"):
            errs.append(f"option {nm_}: evidence list required")
    st = d.get("start") or {}
    for f in ("price", "shares", "revenue"):
        if _v(st.get(f)) is None:
            errs.append(f"start.{f} required")
        elif isinstance(st.get(f), dict) and not st[f].get("source"):
            errs.append(f"start.{f} needs a source")
    if errs:
        raise OutcomeError("; ".join(errs))
    pb = float(_v(oc["multibagger"]["probability"]))
    just = d.get("multibagger_probability_justification")
    if pb > 0.30 and not just:
        flags.append(f"multibagger probability {pb:.0%} > 30% without multibagger_probability_justification")
    elif not (0.10 - 1e-9 <= pb <= 0.15 + 1e-9) and not just:
        flags.append(f"multibagger probability {pb:.0%} outside the 10-15% starting range: write multibagger_probability_justification "
                     "(evidence, and for a higher weight the trend and potential that support it)")
    if float(_v(oc["failure"]["probability"])) < 0.10:
        flags.append("failure probability < 10%: speculative names should carry a real failure branch")
    for k in OUTCOMES:
        m = _v(oc[k].get("margin_y10"))
        if m is None and oc[k].get("margin_build"):
            m = _margin_from_build(oc[k]["margin_build"])
        for sg in oc[k].get("segments") or []:
            ms = _v(sg.get("margin_y10")) if sg.get("margin_y10") is not None else (_margin_from_build(sg["margin_build"]) if sg.get("margin_build") else None)
            if ms is not None and ms > 0.45:
                flags.append(f"{k}/{sg.get('name')}: year-10 segment owner margin {ms:.0%} > 45% - needs peer evidence")
            xs = _v(sg.get("exit_multiple"))
            if xs is not None and xs > 35:
                flags.append(f"{k}/{sg.get('name')}: segment exit multiple {xs}x > 35x - a 10-year-out multiple should be mature")
        if m is not None and m > 0.45:
            flags.append(f"{k}: year-10 owner-earnings margin {m:.0%} > 45% - needs peer evidence")
        x = _v(oc[k].get("exit_multiple"))
        if x is not None and x > 35:
            flags.append(f"{k}: exit multiple {x}x on year-10 earnings > 35x - a 10-year-out multiple should be mature")
    return flags


def _margin_from_build(b: dict) -> float:
    """owner margin = (1 - sum(costs % revenue)) x (1 - tax_rate) - reinvestment_pct."""
    costs = sum(float(_v(c)) for c in (b.get("costs") or {}).values())
    return (1 - costs) * (1 - float(_v(b.get("tax_rate")) or 0)) - float(_v(b.get("reinvestment_pct")) or 0)


def _margin(o: dict) -> float:
    return float(_v(o["margin_y10"])) if o.get("margin_y10") is not None else _margin_from_build(o["margin_build"])


def _equity10(o: dict, st: dict) -> tuple[float, float | None]:
    return _equity10_detail(o, st)[:2]


def _equity10_detail(o: dict, st: dict) -> tuple[float, float | None, dict]:
    """equity_10, revenue_10 and the detail (effective margin, multiple, segments)."""
    nc = _v(o.get("net_cash_y10"))
    nc = float(nc) if nc is not None else float(_v(st.get("net_cash")) or 0)
    if o.get("equity_value_y10") is not None:
        return float(_v(o["equity_value_y10"])), None, {"net_cash_y10": None}
    if o.get("segments"):
        segs, rev10, ev = [], 0.0, 0.0
        for sg in o["segments"]:
            r_ = float(_v(sg["revenue_y10"]))
            m_ = _margin(sg)
            x_ = float(_v(sg.get("exit_multiple") if sg.get("exit_multiple") is not None else o["exit_multiple"]))
            segs.append({"name": sg.get("name"), "revenue_y10": r_, "margin_y10": m_, "exit_multiple": x_, "value_y10": r_ * m_ * x_,
                         "margin_build": sg.get("margin_build")})
            rev10 += r_
            ev += r_ * m_ * x_
        earn = sum(g["revenue_y10"] * g["margin_y10"] for g in segs)
        m_eff = earn / rev10 if rev10 else None
        return ev + nc, rev10, {"segments": segs, "margin_y10": m_eff, "exit_multiple": (ev / earn) if earn else None, "net_cash_y10": nc}
    rev0 = float(_v(st["revenue"]))
    rev10 = float(_v(o["revenue_y10"])) if o.get("revenue_y10") is not None else rev0 * (1 + float(_v(o["revenue_cagr"]))) ** HORIZON
    m = _margin(o)
    x = float(_v(o["exit_multiple"]))
    det = {"margin_y10": m, "exit_multiple": x, "net_cash_y10": nc}
    if o.get("margin_build"):
        det["margin_build"] = o["margin_build"]
    return rev10 * m * x + nc, rev10, det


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
    opts = [{"name": op.get("name"), "probability": float(_v(op["probability"])),
             "value_y10": {kk: float(_v(vv) or 0) for kk, vv in (op.get("value_y10") or {}).items()},
             "description": op.get("description"), "evidence": op.get("evidence")} for op in d.get("options") or []]
    for k in OUTCOMES:
        o = d["outcomes"][k]
        eq, rev10, det = _equity10_detail(o, st)
        dil = float(_v(o.get("dilution_pa")) if o.get("dilution_pa") is not None else default_dil)
        sh10 = shares0 * (1 + dil) ** HORIZON
        core = max(0.0, eq) / sh10 * fx / price
        # options: independent add-ons; payoff per option if it works in this branch
        opay = [op["value_y10"].get(k, 0.0) / sh10 * fx / price for op in opts]
        payoff = core + sum(op["probability"] * x for op, x in zip(opts, opay))
        vps = payoff * price
        rows[k] = {"probability": float(_v(o["probability"])), "revenue_y10": rev10, "equity_y10": eq, "shares_y10": sh10,
                   "value_ps_y10": vps, "payoff": payoff,
                   "cagr_10y": (payoff ** (1 / HORIZON) - 1) if payoff > 0 else -1.0,
                   "cagr_10y_eur": ((payoff ** (1 / HORIZON)) * (1 + drift) - 1) if payoff > 0 else -1.0,
                   "margin_y10": det.get("margin_y10"), "exit_multiple": det.get("exit_multiple"), "net_cash_y10": det.get("net_cash_y10"),
                   "dilution_pa": dil}
        if det.get("segments"):
            rows[k]["segments"] = det["segments"]
        if det.get("margin_build"):
            rows[k]["margin_build"] = det["margin_build"]
        if opts:
            rows[k]["payoff_core"] = core
            rows[k]["payoff_if_options_work"] = core + sum(opay)
            rows[k]["option_payoffs"] = {op["name"]: x for op, x in zip(opts, opay)}
    ep = sum(r["probability"] * r["payoff"] for r in rows.values())
    # joint states (branch x each option works / fails) for P(loss), P(-50%) and the median
    import itertools as _it
    states = []
    for k in OUTCOMES:
        if not opts:
            states.append((rows[k]["probability"], rows[k]["payoff"], k))
            continue
        for combo in _it.product([0, 1], repeat=len(opts)):
            p_ = rows[k]["probability"]
            pay_ = rows[k]["payoff_core"]
            for op, on, x in zip(opts, combo, rows[k]["option_payoffs"].values()):
                p_ *= op["probability"] if on else 1 - op["probability"]
                pay_ += x if on else 0.0
            states.append((p_, pay_, k))
    def cagr(x):
        return (x ** (1 / HORIZON)) * (1 + drift) - 1 if x > 0 else -1.0
    # median outcome
    acc, med, med_pay = 0.0, None, None
    for p_, pay_, k in sorted(states, key=lambda z: z[1]):
        acc += p_
        if acc >= 0.5 and med is None:
            med, med_pay = k, pay_
    p_half = sum(p_ for p_, pay_, _ in states if pay_ < 0.5)
    p_loss = sum(p_ for p_, pay_, _ in states if pay_ < 1.0)

    def implied(target_cagr):
        """multibagger probability (other branches rescaled pro rata) giving the target prob-weighted EUR CAGR."""
        need = ((1 + target_cagr) / (1 + drift)) ** HORIZON
        pb = rows["multibagger"]["probability"]
        rest = [k for k in OUTCOMES if k != "multibagger"]
        prest = sum(rows[k]["probability"] for k in rest)
        er = sum(rows[k]["probability"] * rows[k]["payoff"] for k in rest) / prest if prest else 0
        b = rows["multibagger"]["payoff"]
        if b <= er:
            return None
        x = (need - er) / (b - er)
        return max(0.0, min(1.0, x)) if 0 <= x <= 1 else (0.0 if x < 0 else None)
    # --- speculative lens (2026-12-10): what the price needs vs what the company delivers, asymmetry, progress
    def growth_needed(target_cagr):
        """10y revenue CAGR the price needs at the SUCCESS branch's margin, multiple, dilution and net cash."""
        rev0 = float(_v(st["revenue"]))
        sr = rows["success"]
        if sr["margin_y10"] is None or sr["exit_multiple"] is None or not sr["margin_y10"] * sr["exit_multiple"]:
            return None
        sh10 = sr["shares_y10"]
        nc = sr["net_cash_y10"] or 0.0
        tgt_ps = price * (((1 + target_cagr) / (1 + drift)) ** HORIZON)
        tgt_ps -= (sr["payoff"] - sr.get("payoff_core", sr["payoff"])) * price     # expected option value is already paid for
        rev10 = (tgt_ps * sh10 / fx - nc) / (sr["margin_y10"] * sr["exit_multiple"])
        return (rev10 / rev0) ** (1 / HORIZON) - 1 if rev10 > 0 and rev0 > 0 else None
    seen = must = 0
    for k in ("multibagger", "success"):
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
    succ_cagr = (rows["success"]["revenue_y10"] / float(_v(st["revenue"]))) ** (1 / HORIZON) - 1 if rows["success"]["revenue_y10"] else None
    fail = rows["failure"]["payoff"]
    lens = {"growth_now": float(gnow) if gnow is not None else None,
            "growth_needed_hurdle": growth_needed(HURDLE), "growth_needed_breakeven": growth_needed(0.0),
            "growth_success_case": succ_cagr, "success_margin_y10": rows["success"]["margin_y10"], "success_multiple": rows["success"]["exit_multiple"],
            "upside_x": rows["multibagger"]["payoff"], "downside_loss": 1 - fail,
            "asymmetry": (rows["multibagger"]["payoff"] - 1) / max(1 - fail, 1e-9) if fail < 1 else None,
            "evidence_seen": seen, "evidence_must": must,
            # progress only when the tree uses the "Seen:" / "Must be true:" convention for both kinds of evidence
            "progress": seen / (seen + must) if seen and must else None}
    res_lens = lens
    res = {"ticker": t, "as_of": str(dt.date.today()), "model": "outcome_tree", "horizon_years": HORIZON,
           "lens": res_lens,
           "price": price, "currency": d.get("price_currency"), "outcomes": rows,
           "expected_payoff": ep, "cagr_10y_eur": cagr(ep), "median_outcome": med,
           "median_cagr_10y_eur": cagr(med_pay) if med_pay is not None else None, "median_payoff": med_pay,
           "multibagger_payoff": rows["multibagger"]["payoff"], "p_loss_gt_50": p_half, "p_loss": p_loss,
           "implied_multibagger_p_for_hurdle": implied(HURDLE), "implied_multibagger_p_for_breakeven": implied(0.0),
           "multibagger_probability": rows["multibagger"]["probability"],
           "evidence_score": _v(d.get("evidence_score")), "thesis_health": d.get("thesis_health"),
           "flags": flags, "inputs": d}
    if opts:
        res["options"] = [{"name": op["name"], "probability": op["probability"], "description": op["description"],
                           "expected_payoff_contribution": sum(rows[k]["probability"] * op["probability"] * rows[k]["option_payoffs"][op["name"]] for k in OUTCOMES),
                           "payoff_if_works_by_outcome": {k: rows[k]["option_payoffs"][op["name"]] for k in OUTCOMES}} for op in opts]
        res["expected_payoff_core"] = sum(rows[k]["probability"] * rows[k]["payoff_core"] for k in OUTCOMES)
        res["expected_payoff_if_options_work"] = sum(rows[k]["probability"] * rows[k]["payoff_if_options_work"] for k in OUTCOMES)
        res["cagr_10y_eur_core"] = cagr(res["expected_payoff_core"])
    prev = latest(t)
    res["thesis_prev"] = (prev or {}).get("thesis_health")
    res["multibagger_p_prev"] = (prev or {}).get("multibagger_probability")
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


def latest(t: str, kind: str | None = None) -> dict | None:
    """Latest speculative-sleeve run. The playbook model (speculative.yaml, runs/<date>_speculative) wins over the
    older four-branch tree when it exists; kind='tree' or 'playbook' forces one."""
    rd = company_dir(t) / "runs"
    if not rd.exists():
        return None
    if kind != "tree" and ((company_dir(t) / "speculative.yaml").exists() or kind == "playbook"):
        from .playbook import latest as _pl
        x = _pl(t)
        if x or kind == "playbook":
            return x
    ds = sorted(p for p in rd.iterdir() if "_outcomes" in p.name and (p / "results.json").exists())
    return _legacy_upgrade(json.loads((ds[-1] / "results.json").read_text())) if ds else None


def report_md(r: dict) -> str:
    L = [f"# {r['ticker']} — speculative outcome tree ({r['as_of']})", "",
         f"Price {r['price']:,.2f} {r.get('currency') or ''}. Horizon {r['horizon_years']} years. Decision model for the speculative sleeve; "
         "the unified DCF is reference only.", "",
         "| Outcome | P | Revenue y10 | Equity y10 | Value/share y10 | Payoff | 10y CAGR (EUR) |", "|---|---|---|---|---|---|---|"]
    for k in OUTCOMES:
        o = r["outcomes"][k]
        rv = f"{o['revenue_y10']:,.0f}" if o["revenue_y10"] is not None else "—"
        L.append(f"| {k} | {o['probability']:.0%} | {rv} | {o['equity_y10']:,.0f} | {o['value_ps_y10']:,.2f} | {o['payoff']:.2f}x | {o['cagr_10y_eur']:.1%} |")
    ib = r["implied_multibagger_p_for_hurdle"]
    L += ["", f"- **Probability-weighted 10y return (EUR): {r['cagr_10y_eur']:.1%}** (expected payoff {r['expected_payoff']:.2f}x)",
          f"- Median outcome: {r['median_outcome']} ({r['median_cagr_10y_eur']:.1%}/yr)",
          f"- Multibagger payoff: {r['multibagger_payoff']:.1f}x at P = {r['multibagger_probability']:.0%}",
          f"- P(loss > 50% over 10y): {r['p_loss_gt_50']:.0%} · P(any loss): {r['p_loss']:.0%}",
          f"- Multibagger probability the price needs for 15%/yr: {('%.0f%%' % (ib * 100)) if ib is not None else 'not reachable'}; "
          f"for break-even: {('%.0f%%' % (r['implied_multibagger_p_for_breakeven'] * 100)) if r['implied_multibagger_p_for_breakeven'] is not None else 'n/a'}",
          ""]
    z = r.get("lens") or {}
    if z:
        f = lambda x: f"{x:.0%}" if x is not None else "n/a"  # noqa: E731
        L += ["## Speculative lens (how to read this name)",
              f"- **Growth the price needs**: {f(z.get('growth_needed_breakeven'))}/yr revenue for 10 years to break even, "
              f"{f(z.get('growth_needed_hurdle'))}/yr for 15%/yr (at the success case's {f(z.get('success_margin_y10'))} owner margin and "
              f"{z.get('success_multiple', 0):.0f}x exit). **Delivered now**: {f(z.get('growth_now'))}. Success case assumes {f(z.get('growth_success_case'))}.",
              f"- **Asymmetry**: multibagger {z.get('upside_x', 0):.1f}x today's price vs failure −{f(z.get('downside_loss'))}"
              + (f" (gain/loss ratio {z['asymmetry']:.1f})" if z.get("asymmetry") is not None else ""),
              f"- **Must-be-true progress**: {z.get('evidence_seen', 0)} items already seen vs {z.get('evidence_must', 0)} still to prove ({f(z.get('progress'))})",
              ""]
    seg = [(k, r["outcomes"][k]) for k in OUTCOMES if r["outcomes"][k].get("segments") or r["outcomes"][k].get("margin_build")]
    if seg:
        L += ["## Segments and margin build", "", "| Outcome | Line | Revenue y10 | Owner margin | Multiple | Value y10 |", "|---|---|---|---|---|---|"]
        for k, o in seg:
            for sg in o.get("segments") or []:
                L.append(f"| {k} | {sg['name']} | {sg['revenue_y10']:,.0f} | {sg['margin_y10']:.1%} | {sg['exit_multiple']:.0f}x | {sg['value_y10']:,.0f} |")
            if o.get("margin_build"):
                mb = o["margin_build"]
                L.append(f"| {k} | margin build | costs " + ", ".join(f"{c} {_v(v):.0%}" for c, v in (mb.get('costs') or {}).items())
                         + f"; tax {_v(mb.get('tax_rate')) or 0:.0%}; reinvestment {_v(mb.get('reinvestment_pct')) or 0:.0%} | {o['margin_y10']:.1%} | | |")
        L.append("")
    if r.get("options"):
        L += ["## Options (independent add-ons)", "",
              f"Expected payoff without options {r['expected_payoff_core']:.2f}x ({r['cagr_10y_eur_core']:.1%}/yr); with options {r['expected_payoff']:.2f}x; "
              f"if every option works {r['expected_payoff_if_options_work']:.2f}x.", ""]
        for op in r["options"]:
            L.append(f"- **{op['name']}** (P {op['probability']:.0%}): adds {op['expected_payoff_contribution']:.2f}x expected; if it works: "
                     + ", ".join(f"{k} +{v:.2f}x" for k, v in op["payoff_if_works_by_outcome"].items()))
        L.append("")
    if r["flags"]:
        L += ["Flags:"] + [f"- {f}" for f in r["flags"]] + [""]
    for k in OUTCOMES:
        o = r["inputs"]["outcomes"][k]
        L += [f"## {k}", str(o.get("description") or "")] + [f"- {e}" for e in (o.get("evidence") or [])] + [""]
    return "\n".join(L)


# ------------------------------------------------------------------ sleeve (basket) view

def sleeve(weights: dict[str, float] | None = None) -> dict:
    """Speculative basket: prob-weighted return, P(basket >= 15%) by enumerating outcome combinations,
    multibaggers needed, ranking on evidence / thesis health / payoff."""
    import itertools
    from .holdings_io import load
    h = load(drift=True)
    opt = [r for r in h["positions"] if r.get("sleeve") == "speculative"]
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
    # enumerate all scenario combinations (4 or 5 per name, n <= 6)
    p_hit = 0.0
    p_half = 0.0
    by_multibaggers: dict[int, float] = {}
    hit_by_multibaggers: dict[int, float] = {}
    keysets = [list(n["res"]["outcomes"]) for n in have]
    for combo in itertools.product(*keysets):
        p, pay, nb = 1.0, 0.0, 0
        for n, k in zip(have, combo):
            o = n["res"]["outcomes"][k]
            p *= o["probability"]
            pay += n["weight"] / tot * o["payoff"]
            nb += (k == "multibagger" and n["res"].get("has_multibagger", True))
        by_multibaggers[nb] = by_multibaggers.get(nb, 0) + p
        if pay >= need:
            p_hit += p
            hit_by_multibaggers[nb] = hit_by_multibaggers.get(nb, 0) + p
        if pay < 0.5:
            p_half += p
    out["p_basket_ge_hurdle"] = p_hit
    out["p_basket_loss_gt_50"] = p_half
    out["p_multibaggers"] = dict(sorted(by_multibaggers.items()))
    out["p_hurdle_given_multibaggers"] = {k: hit_by_multibaggers.get(k, 0) / v for k, v in sorted(by_multibaggers.items()) if v}
    # minimal number of multibaggers that clears the hurdle (others at their median outcome)
    meds = {n["ticker"]: n["res"]["outcomes"][n["res"]["median_outcome"]]["payoff"] for n in have}
    best = sorted(have, key=lambda n: -n["weight"] * n["res"]["multibagger_payoff"])
    out["multibaggers_needed"] = None
    for m in range(len(have) + 1):
        pay = sum(n["weight"] / tot * (n["res"]["multibagger_payoff"] if i < m else meds[n["ticker"]]) for i, n in enumerate(best))
        if pay >= need:
            out["multibaggers_needed"] = m
            out["multibaggers_needed_names"] = [n["ticker"] for n in best[:m]]
            break
    # playbook add test (b): first on asymmetry = highest evidence expected multiple, then lowest P(loss)
    pb_names = [n for n in have if n["res"].get("model") == "playbook_v1"]
    if pb_names:
        asym = sorted(pb_names, key=lambda n: (-n["res"]["expected_payoff"], n["res"]["p_loss"], n["ticker"]))
        out["asymmetry_order"] = [n["ticker"] for n in asym]
        for i, n in enumerate(asym):
            a = n["res"]["add_test"]
            a["b_first_on_asymmetry"] = i == 0
            n["add_ok"] = bool(a["a_evidence_gt_1x"] and a["c_milestones_met"] and i == 0)
        out["no_adds"] = asym[-1]["ticker"]          # never add to the lowest evidence expected multiple
        out["add_candidates"] = [n["ticker"] for n in pb_names if n.get("add_ok")]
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
