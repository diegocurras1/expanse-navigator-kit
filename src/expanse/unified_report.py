"""Markdown report for a unified run."""
from __future__ import annotations

from .report import num, pct


def render_unified(t: str, R: dict, res: dict) -> str:
    u, main = R["u"], R["main"]
    w = res["weighted"]["central"]
    m = res["market"]
    mc = res["monte_carlo"] or {}
    ccy = m["currency"]
    L = [f"# {t} — unified DCF ({res['run_date']})", ""]
    cross = ""
    if len(R["models"]) > 1:
        x, wx = R["models"][1]
        cross = f" + cross-check **{x.layout}** ({'the user' if x.source == 'user' else 'Expanse-built'}) at {wx:.0%}"
    ms = R["sheet"].get("main_source", "user")
    who = "your" if ms == "user" else ({"broker": "**Expanse-built broker model** rendered in your",
                                             "bank": "**Expanse-built digital-bank model** rendered in your",
                                             "holdco": "**Expanse-built holding-company model** rendered in your"}.get(ms, "**Expanse-built** inputs in your"))
    EQ = main.layout in ("equity", "nav")
    if EQ:
        from .equity_models import METHOD_LABEL
        L.append(f"Decision model (one model, Expanse-built): **{METHOD_LABEL.get(main.method, main.method)}**. Base year {main.base_year}; "
                 f"year 1 = {main.base_year + 1}. Cost of equity {pct(m['wacc'], 2)} (CAPM: rf + beta × (market − rf); no WACC: "
                 f"funding is operating for this business), terminal growth {pct(m['terminal_growth'], 2)}. Price {num(m['price'], 2)} {ccy} ({m['price_date']}).")
    else:
        L.append(f"Main model: {who} **{main.layout}** structure ({R['sheet']['tab']}){cross}. Base year {main.base_year}; "
                 f"year 1 = {main.base_year + 1}. WACC {pct(m['wacc'], 2)} (your CAPM at today's market value), "
                 f"terminal growth {pct(m['terminal_growth'], 2)}. Price {num(m['price'], 2)} {ccy} ({m['price_date']}).")
    cio = R.get("cio_view") or {}
    e0 = R.get("engine") or {}
    L += ["", "## Views (decide on the first)" if EQ else "## Three views (decide on these)",
          "| View | Value/share | Upside | 5y EUR | Long-run implied (EUR) | Price for 15% 5y |", "|---|---|---|---|---|---|",
          f"| **{'Decision model' if EQ else 'the user' + chr(39) + 's unified'}** ({'formula fitted to the business' if EQ else 'your inputs + fact fixes + overrides'}) | **{num(w['value_today'], 2)}** | {pct(w['upside_to_value'])} | "
          f"**{pct(w['cagr_5y_eur'])}** | **{pct(res['irr_long_run_eur'])}** | {num(res['buyzone'].get('price_for_15pct'))} |"]
    if EQ:
        pass
    elif cio and "error" not in cio:
        L.append(f"| **CIO view** (+ all proposed changes) | **{num(cio['value_today'], 2)}** | {pct(cio['upside'])} | "
                 f"**{pct(cio['cagr_5y_eur'])}** | **{pct(cio['irr_long_run_eur'])}** | {num(cio.get('price_for_15pct'))} |")
    else:
        L.append("| CIO view | = your unified (no proposed changes) | | | | |")
    if e0:
        L.append(f"| Expanse engine, central ({e0.get('run')}; {e0.get('variant') or 'engine'}; DCF + today's-multiple exit) | {num(e0.get('value_today'), 2)} | {pct(e0.get('upside'))} | "
                 f"{pct(e0.get('central_5y_eur'))} | {pct(e0.get('irr_long_run_eur'))} | — |")
        if e0.get("pure_dcf_value") is not None:
            pv = e0["pure_dcf_value"]
            L.append(f"| Expanse engine, pure DCF (no market-multiple anchor; own WACC {pct(e0.get('wacc'), 2)}) | {num(pv, 2)} | "
                     f"{pct(pv / m['price'] - 1)} | {pct(e0.get('pure_dcf_5y_eur'))} | {pct(e0.get('irr_long_run_eur'))} | — |")
    G = (e0 or {}).get("gap") or {}
    if G and "error" not in G:
        from .unified import gap_steps
        L += ["", "## Engine vs unified: where the gap comes from",
              "Each step is a full engine rerun; the last step is the disagreement about the business itself "
              "(growth, margins, reinvestment, scenarios and model structure).", "",
              "| Step | Value/share | 5y EUR | Change (value / 5y) |", "|---|---|---|---|"]
        for s in gap_steps(G, w["value_today"], w["cagr_5y_eur"]):
            ch = "" if s["delta_value_pct"] is None else f"{pct(s['delta_value_pct'])} / {s['delta_5y_pts']:+.1f} pts ({s['source']})"
            L.append(f"| {s['step']} | {num(s['value_ps'], 2)} | {pct(s['cagr_5y_eur'])} | {ch} |")
        if G.get("note"):
            L.append(f"\n_{G['note']}._")
    elif G.get("error"):
        L += ["", f"_engine gap decomposition unavailable: {G['error']}_"]
    BR = res.get("base_rates")
    if BR:
        from .baserates import render as _br
        L += [""] + _br(BR, "Base rates: how often similar companies grew this fast (outside view)")
    X = res.get("equity") or {}
    if X:
        L += ["", "## Method cross-checks"]
        for k, lab in (("pe_year1", "P/E on year-1 net income (owner / distributable earnings before retention)"), ("price_to_book", "Price / book (required equity)"),
                       ("roe_year1", "ROE year 1"), ("roe_implied_by_price", "Steady-state ROE the price implies (P/B = (ROE − g)/(ke − g))"),
                       ("residual_income_value", "Residual-income value (must equal the distributable value)"),
                       ("structural_discount", "Structural (holdco) discount applied"), ("nav_0_ps", "NAV per share today"),
                       ("current_discount", "Discount to NAV today"), ("value_discount", "Discount assumed in value today"),
                       ("nav_growth_5y", "NAV per share growth, 5y (Base)"), ("dividend_yield_y1", "Dividend yield year 1 (Base)"),
                       ("exit_discount_base", "Exit discount (Base)")):
            if X.get(k) is not None:
                v = X[k]
                L.append(f"- {lab}: **{pct(v) if k not in ('pe_year1', 'price_to_book', 'nav_0_ps', 'residual_income_value') else num(v, 2)}**")
        if X.get("roe_path_base"):
            rp = X["roe_path_base"]
            L.append("- ROE path, Base case (forecast years 1 / 5 / 10 / 20 / 30): " + " / ".join(f"{y}: {pct(x)}" for y, x in rp.items()))
        B = X.get("band") or {}
        if B:
            L += ["", "## Assumption band (inside the one decision model)", "| Variant | Value/share | 5y EUR |", "|---|---|---|"]
            lab = {"conservative": "Conservative case", "optimistic": "Optimistic case", "cost_of_equity_plus_1pt": "Cost of equity +1 pt",
                   "no_de_rating": "No de-rating (exit at today's discount)", "no_structural_discount": "No structural discount (cost of equity only)",
                   "beta_1_with_discount": "Beta 1.0 with the structural discount", "assumed_discount_0pct": "Assumed discount 0% (value at NAV)",
                   "assumed_discount_15pct": "Assumed discount 15%"}
            for k, x in B.items():
                if isinstance(x, dict) and "value_ps" in x:
                    L.append(f"| {lab.get(k, k)} | {num(x['value_ps'], 2)} | {pct(x['cagr_5y_eur'])} |")
            if B.get("value_note"):
                L.append(f"\n_{B['value_note']}._")
            if B.get("de_rating_note"):
                L.append(f"\n_{B['de_rating_note']}._")
            if B.get("capital_schedule"):
                cs = B["capital_schedule"]
                L.append("\n**Capital schedule (Base, years 1-5):** net income " + " / ".join(num(x) for x in cs["net_income_y1_5"])
                         + "; capital retained " + " / ".join(num(x) for x in cs["capital_retained_y1_5"])
                         + f"; excess capital counted today {num(cs['excess_capital_today'])}. {cs['note']}.")
    if cio and cio.get("items"):
        L.append("")
        L.append("CIO view applies: " + "; ".join(cio["items"]) + ".")
    # expected returns per view and scenario (value per share, 5y / 10y / long-run per year)
    try:
        from . import dcf_tables as DT
        D_ = DT.unified_tables(t)
        L += ["", "## Expected value and returns per view (EUR, per year)",
              "5y / 10y = yearly return if the price reaches the model value by then (FCF per share received meanwhile). "
              "Long-run = yearly return holding forever if the company delivers exactly the model's cash flows "
              "(the discount rate at which value = today's price).", "",
              "| View | Case | Weight | Value/share | Upside | 5y / yr | 10y / yr | Long-run / yr |", "|---|---|---|---|---|---|---|---|"]
        names = {"user": "your unified", "cio": "CIO view", "engine": "Expanse engine"}
        for k, v in D_["views"].items():
            rr = v.get("returns") or {}
            for r in rr.get("rows") or []:
                b = "**" if r["case"].startswith("Weighted") else ""
                L.append(f"| {names.get(k, k)} | {b}{r['case']}{b} | {pct(r['probability'], 0)} | {b}{num(r['value_ps'], 2)}{b} | {pct(r['upside'])} | "
                         f"{b}{pct(r['cagr_5y_eur'])}{b} | {pct(r['cagr_10y_eur'])} | {pct(r['long_run_eur']) if r['long_run_eur'] is not None else 'n/a'} |")
        if "cio" not in D_["views"] and D_["views"]["user"].get("cio_note"):
            L.append("")
            L.append(D_["views"]["user"]["cio_note"] + ".")
    except Exception as ex:  # noqa: BLE001
        L += ["", f"_returns table unavailable: {ex}_"]
    L += ["", "## Headline", "| Metric | Value |", "|---|---|",
          f"| Value per share (Conservative/Base/Optimistic 25/50/25) | **{num(w['value_today'], 2)} {ccy}** |",
          f"| Upside to value | **{pct(w['upside_to_value'])}** |",
          f"| Long-run implied return at today's price (EUR) | **{pct(res['irr_long_run_eur'])}** |",
          f"| 5y return, EUR (price converges to model value rolled forward) | **{pct(w['cagr_5y_eur'])}** |",
          f"| 10y return, EUR | {pct(w['cagr_10y_eur'])} |",
          f"| P(5y > 15%) / P(loss 5y) | **{pct(mc.get('p_gt_hurdle_5y'), 0)}** / {pct(mc.get('p_loss_5y'), 0)} |",
          f"| MC 5y P10 / P50 / P90 | {pct(mc.get('central_5y_eur_p10'))} / {pct(mc.get('central_5y_eur_p50'))} / {pct(mc.get('central_5y_eur_p90'))} |",
          f"| MC value P10 / P50 / P90 | {num(mc.get('value_p10'))} / {num(mc.get('value_p50'))} / {num(mc.get('value_p90'))} |",
          f"| Price for 15% / 12% 5y | {num(res['buyzone'].get('price_for_15pct'))} / {num(res['buyzone'].get('price_for_12pct'))} {ccy} |"]
    if res.get("quality_score") is not None:
        L.append(f"| Quality Q / ranking score | {num(res['quality_score'])} / {num(res.get('ranking_score'), 2)} |")
    L += ["", "## Three-way comparison", "| | Value/share | Price used | Upside | 5y EUR | WACC |", "|---|---|---|---|---|---|"]
    s = R["sheet"]
    if s.get("value_ps") is None:
        L.append("| your sheet | none (no tab) | | | | |")
    else:
        L.append(f"| your sheet as built | {num(s['value_ps'], 2)} | {num(s['price'], 2)} | {pct(s.get('upside'))} | n/a (no return in sheet) | {pct(s.get('wacc'), 2)} |")
    e = R["engine"]
    if e:
        L.append(f"| Expanse engine ({e['run']}) | {num(e['value_today'], 2)} | {num(e['price'], 2)} | {pct(e.get('upside'))} | {pct(e['central_5y_eur'])} | {pct(e.get('wacc'), 2)} |")
    L.append(f"| **Unified** | **{num(w['value_today'], 2)}** | {num(m['price'], 2)} | **{pct(w['upside_to_value'])}** | **{pct(w['cagr_5y_eur'])}** | {pct(m['wacc'], 2)} |")
    L += ["", "## Bridge" + ("" if EQ else ": your sheet → unified value") + " (per share)", "| Step | Value/share | vs price |", "|---|---|---|"]
    for b in res.get("bridge") or []:
        L.append(f"| {b['step']} | {num(b['value_ps'], 2)} | "
                 f"{pct(b['value_ps'] / m['price'] - 1) if b['value_ps'] is not None else '—'} |")
    L += ["", "## Scenarios", "| Scenario | p | Value/share | Upside | 5y EUR | 10y EUR | per model (value) |", "|---|---|---|---|---|---|---|"]
    for k, v in res["scenarios"].items():
        c = v["central"]
        pm = "; ".join(f"{x['model']}/{x['source']} {num(x['value_ps'])}" for x in v["per_model"])
        L.append(f"| {k} | {v['probability']:.0%} | {num(c['value_today'], 2)} | {pct(c['upside_to_value'])} | "
                 f"{pct(c['cagr_5y_eur'])} | {pct(c['cagr_10y_eur'])} | {pm} |")
    L += ["", "## Models (Base case)", "| Model | Source | Weight | Value/share | Implied long-run return | Value after year 20 | TV share |",
          "|---|---|---|---|---|---|---|"]
    for x in res["per_model"]:
        L.append(f"| {x['model']} | {x['source']} | {x['weight']:.0%} | {num(x['base_value_ps'], 2)} | {pct(x['implied_irr_base'])} | "
                 f"{pct(x['share_value_after_y20'], 0)} | {pct(x['pv_tv_share'], 0)} |")
    L += ["", "## What changed versus your sheet (facts and roll-forward only, unless listed under overrides)",
          "| Input | your sheet | Unified | Source |", "|---|---|---|---|"]
    for k, v in u["facts"].items():
        if isinstance(v, dict):
            L.append(f"| {k} | {v.get('user', '—')} | {v.get('value')} | {v.get('source')} ({v.get('date')}) |")
    rf = u["roll_forward"]
    for k, v in rf.items():
        val = v.get("value") if isinstance(v, dict) else v
        src = v.get("source") if isinstance(v, dict) else ""
        L.append(f"| roll_forward.{k} | — | {val} | {src} |")
    wd = m["wacc_detail"]
    if wd.get("sheet_wacc") is not None:
        L.append(f"| WACC | {pct(wd['sheet_wacc'], 2)} | {pct(m['wacc'], 2)} | your beta/rf/market return; equity weight at today's "
                 f"price × shares ({pct(wd.get('e_weight'), 1)} equity) |")
    if u.get("overrides"):
        L += ["", "## Overrides applied (changes to your judgement inputs)", "| Key | Value | Reason | Ruling |", "|---|---|---|---|"]
        for o in u["overrides"]:
            L.append(f"| {o['key']} | {o.get('value')} | {o.get('reason')} | {o.get('ruling', '')} |")
    if res.get("contrast"):
        L += ["", "## Contrast — Expanse evidence vs your inputs (reported, NOT applied)",
              "| Item | the user | Expanse view | Value impact | 5y EUR if applied | Evidence |", "|---|---|---|---|---|---|"]
        for c in res["contrast"]:
            if "error" in c:
                L.append(f"| {c['name']} | | | error: {c['error']} | | |")
                continue
            if c.get("accepted") or c.get("decision") == "accepted" or c.get("delta_5y_pts") is None:
                L.append(f"| {c['name']} **(accepted by the user {c.get('decided') or ''}: now an override, in the base)** | {c.get('user')} | "
                         f"{c.get('expanse')} | — | — | {c.get('evidence')} |")
                continue
            L.append(f"| {c['name']}{' **(CIO proposal)**' if c.get('proposed') else (' (rejected by the user ' + str(c.get('decided')) + ')' if c.get('decision') == 'rejected' else '')} | {c.get('user')} | {c.get('expanse')} | {pct(c['value_change'])} | "
                     f"{pct(c['cagr_5y_eur'])} ({c['delta_5y_pts']:+.1f} pts) | {c.get('evidence')} |")
        props = [c for c in res["contrast"] if c.get("proposed") and "error" not in c]
        if props:
            L += ["", "## CIO proposals (in the CIO view, not in your model; adopted only when he asks in a session)"]
            for c in props:
                L.append(f"- **{c['name']}**: {c.get('expanse')} — value {pct(c['value_change'])}, 5y {c['delta_5y_pts']:+.1f} pts.")
    L += ["", "## Sensitivities (main model, Base unless stated; value per share)"]
    for name, grid in res["sensitivities"].items():
        L.append(f"**{name}**")
        L.append("")
        first = next(iter(grid.values()))
        if isinstance(first, dict):
            cols = list(first.keys())
            L.append("| | " + " | ".join(cols) + " |")
            L.append("|---" * (len(cols) + 1) + "|")
            for rk, row in grid.items():
                L.append(f"| {rk} | " + " | ".join(num(row[c]) for c in cols) + " |")
        else:
            L.append("| | value |\n|---|---|")
            for rk, v in grid.items():
                L.append(f"| {rk} | {num(v)} |")
        L.append("")
    if res["flags"]:
        L += ["## Flags"] + [f"- {f}" for f in res["flags"]]
    L += ["", "_Return definitions: upside = value/price − 1. Long-run implied return = flat discount rate at which the "
          "scenario-weighted value equals today's price. 5y/10y = IRR of buying at today's price, receiving FCF per share, "
          "and selling at the model's value rolled forward at its own WACC (if price = value, the return equals the WACC)._"]
    return "\n".join(L) + "\n"
