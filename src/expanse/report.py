"""Markdown report of an engine run (the numeric backbone the CIO writes the analysis around)."""
from __future__ import annotations

import math


def pct(x, d=1):
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x*100:.{d}f}%"


def num(x, d=1):
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:,.{d}f}"


def render(a, r, qscore=None, rank=None, reverse=None, quality=None) -> str:
    L = []
    w = r.weighted
    mc = r.monte_carlo or {}
    L.append(f"# {a.name} ({a.ticker}) — engine output, {a.as_of}")
    L.append(f"Variant `{a.variant}` · sleeve `{a.sleeve}` · SBC as `{a.sbc_treatment}` · exit metric `{a.exit.metric}` · "
             f"WACC {pct(r.market['wacc'])} · price {num(r.market['price'], 2)} {r.market['currency']} ({r.market['price_date']})")
    L.append("")
    L.append("## Headline")
    L.append("| Metric | Value |\n|---|---|")
    L.append(f"| Central 5y CAGR (EUR, prob-weighted) | **{pct(w['central']['cagr_5y_eur'])}** |")
    L.append(f"| Central 10y CAGR (EUR) | {pct(w['central']['cagr_10y_eur'])} |")
    L.append(f"| Pure DCF 5y CAGR (EUR; strict case, no blend with today's multiple) | **{pct(w['strict']['cagr_5y_eur'])}** |")
    L.append(f"| Upper 5y CAGR (EUR; today's multiple holds) | {pct(w['upper']['cagr_5y_eur'])} |")
    L.append(f"| P(>15%) 5y / 10y | **{pct(mc.get('p_gt_hurdle_5y'), 0)}** / {pct(mc.get('p_gt_hurdle_10y'), 0)} |")
    L.append(f"| P(loss) 5y | {pct(mc.get('p_loss_5y'), 0)} |")
    L.append(f"| MC central 5y P10 / P50 / P90 | {pct(mc.get('central_5y_eur_p10'))} / {pct(mc.get('central_5y_eur_p50'))} / {pct(mc.get('central_5y_eur_p90'))} |")
    L.append(f"| Value/share today: strict / central / upper | {num(w['strict']['value_today'])} / {num(w['central']['value_today'])} / {num(w['upper']['value_today'])} ({a.reporting_currency}) |")
    L.append(f"| Model confidence | **{r.confidence['final']}** (analyst: {r.confidence['analyst']}{'; caps: ' + '; '.join(r.confidence['caps']) if r.confidence['caps'] else ''}) |")
    if qscore is not None:
        L.append(f"| Quality score Q | **{num(qscore)}** / 100 |")
    if rank is not None:
        L.append(f"| Ranking score | **{num(rank, 2)}** |")
    L.append("")
    L.append("## Scenarios × cases")
    L.append("| Scenario | p | Case | Value today | Exit/sh Y5 | Multiple Y5 | 5y CAGR EUR | 10y CAGR EUR |\n|---|---|---|---|---|---|---|---|")
    for name, s in r.scenarios.items():
        for c in ("strict", "central", "upper"):
            x = s[c]
            L.append(f"| {name} | {pct(s['probability'], 0)} | {c} | {num(x['value_today'])} | {num(x['exit_ps_y5'])} | "
                     f"{num(x['multiple_y5'])}x | {pct(x['cagr_5y_eur'])} | {pct(x['cagr_10y_eur'])} |")
    b = r.scenarios["base"]
    L.append("")
    if a.variant == "holdco_nav":
        L.append(f"Base: exit at NAV × (1 − discount); current price/NAV {num(b['current_multiple'], 2)}")
    else:
        L.append(f"Base: justified multiple Y5 {num(b['justified_multiple']['y5'])}x, Y10 {num(b['justified_multiple']['y10'])}x · "
             f"current multiple {num(b['current_multiple'])}x · central net premium {pct(b.get('central_net_premium', 0))}")
    if a.fx.drift():
        L.append(f"FX: reporting currency {a.reporting_currency} assumed to move {pct(a.fx.drift())}/yr vs EUR ({a.fx.rationale})")
    if a.variant != "holdco_nav":
        L.append("")
        L.append("## Base-case operating path (exact-year values)")
        p = r.projections["base"]
        L.append(f"| Line ({a.reporting_currency} m) | Y1 | Y5 | Y10 | Y15 |\n|---|---|---|---|---|")
        rows = [("Revenue", "revenue", num), ("Growth", "growth", pct), ("EBIT margin", "ebit_margin", pct),
                ("NOPAT", "nopat", num), ("D&A", "da", num), ("Maint. capex", "maint_capex", num),
                ("Growth capex", "growth_capex", num), ("Acquisitions", "acquisitions", num), ("ΔNWC", "d_nwc", num),
                ("Variant reinvestment", "variant_reinvestment", num), ("Owner FCF", "owner_fcf", num),
                ("Harvest FCF", "harvest_fcf", num), ("Shares (m)", "shares", num), ("Owner FCF/share", "fcf_ps", lambda v: num(v, 2))]
        if "credit_book" in p:
            rows.insert(10, ("Credit book", "credit_book", num))
        for lab, k, f in rows:
            v = p[k]
            L.append(f"| {lab} | " + " | ".join(f(v[i]) for i in (0, 4, 9, 14)) + " |")
    if r.variant_report:
        L.append("")
        L.append("## Variant report")
        for k, v in r.variant_report.items():
            L.append(f"- {k}: {v}")
    if reverse:
        L.append("")
        L.append("## Reverse DCF (what the price implies)")
        for k in ("price_implied_strict", next((k for k in reverse if k.startswith("needed_for")), None)):
            if k and isinstance(reverse.get(k), dict):
                v = reverse[k]
                L.append(f"- **{k}**: organic-growth scale ×{v['scale_on_organic_growth']:.2f} → Y1–5 revenue CAGR "
                         f"{pct(v['revenue_cagr_y1_5'])}, Y10 revenue {num(v['revenue_y10'], 0)}")
            elif k:
                L.append(f"- {k}: {reverse.get(k)}")
        L.append(f"- base case: Y1–5 revenue CAGR {pct(reverse['base_case']['revenue_cagr_y1_5'])}")
        if reverse.get("base_rates"):
            from .baserates import render as _br
            L.append("")
            L += _br(reverse["base_rates"])
    if quality is not None:
        L.append("")
        L.append("## Quality factors")
        L.append(f"Moat: *{quality.moat_sentence}* (trend: {quality.moat_trend})\n")
        L.append("| Factor | Score |\n|---|---|")
        for f, s in quality.factors.items():
            L.append(f"| {f} | {s.score} |")
    if r.flags:
        L.append("")
        L.append("## Flags")
        L += [f"- {f}" for f in r.flags]
    L.append("")
    L.append("## Risk channels (each risk modelled once)")
    for rk in a.risks:
        L.append(f"- **{rk.name}** → `{rk.channel}`: {rk.description}")
    return "\n".join(L) + "\n"
