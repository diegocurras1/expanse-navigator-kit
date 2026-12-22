"""Shared UI copy: what every action does (used by the Guide page and by the in-section action bars), a glossary,
and the section action-bar renderer. One source of truth so the guide and the buttons never disagree."""
from __future__ import annotations

import html

# action -> label, where it lives, duration, what it does, what it writes, when to use it, CLI equivalent
ACTIONS = {
    "refresh_all": {
        "label": "Refresh prices & models", "where": "Portfolio · Freshness & calendar", "time": "≈3–5 min (all names)",
        "does": "Downloads today's price for every holding and watchlist name, writes it into each model's price fact, reruns your "
                "unified DCF and the speculative outcome trees, drifts your weights with prices since your last snapshot, then updates "
                "performance, the earnings calendar and the stress page.",
        "writes": "price facts in unified.yaml / assumptions.yaml / outcomes.yaml, new dated runs, research/calendar.json, portfolio/stress.json. "
                  "Price moves larger than 40% are NOT written (split / unit check) and are reported in the job log.",
        "when": "Before a quarterly review, before looking at returns after a big market move, or when Freshness shows prices older than a week.",
        "cli": "uv run expanse refresh --all"},
    "perf": {
        "label": "Update performance", "where": "Performance", "time": "≈15 s",
        "does": "Re-downloads about 13 months of daily prices, drifts your weights with prices since your last snapshot, and recomputes the "
                "1M / 3M / YTD / 1Y return (chained across your holdings snapshots) vs the S&P 500 and Nasdaq-100 in EUR.",
        "writes": "portfolio/perf.json, portfolio/drift.json (and the daily price cache in research/prices/).",
        "when": "When you want current performance numbers. It does not change any model.",
        "cli": "uv run expanse perf --force"},
    "gsheet_all": {
        "label": "Re-read your sheets", "where": "Freshness & calendar", "time": "≈1 min",
        "does": "Reads your two Google-Drive DCF workbooks again (read-only) and checks each tab reproduces exactly, then reruns the unified models that use them.",
        "writes": "companies/<T>/sheet_dcf.yaml (parsed copy of your tab; never your sheet).",
        "when": "After you change growth, margin, WACC or any other input in your Google sheets.",
        "cli": "uv run expanse gsheet --all --rerun"},
    "calendar": {
        "label": "Update earnings calendar", "where": "Freshness & calendar", "time": "≈20 s",
        "does": "Fetches the next results date for every name from Yahoo Finance (third-party, verify on IR pages).",
        "writes": "research/calendar.json.", "when": "Weekly in results season; also done by Refresh prices & models.",
        "cli": "uv run expanse calendar --force"},
    "stress": {
        "label": "Recompute stress", "where": "Stress", "time": "≈5 s",
        "does": "Reruns six portfolio scenarios in memory (AI capex pause, USD −10%, recession + de-rating, LatAm shock, rates +1 pt, AI disruption).",
        "writes": "portfolio/stress.json only. Models are not changed.", "when": "After model changes or a price refresh (Refresh prices & models already does it).",
        "cli": "uv run expanse pstress"},
    "outcomes_all": {
        "label": "Rerun outcome trees", "where": "Speculative", "time": "≈5 s",
        "does": "Recomputes the multibagger / success / muddle / failure trees for the speculative names from companies/<T>/outcomes.yaml.",
        "writes": "new dated runs/<date>_outcomes.", "when": "After editing an outcomes.yaml (probabilities, margins, multiples).",
        "cli": "uv run expanse outcomes TICKER [TICKER …]"},
    "backup": {
        "label": "Back up to GitHub now", "where": "Freshness & calendar", "time": "≈10 s",
        "does": "Commits anything not yet saved and pushes everything to your private GitHub repository (settings.yaml: github_repo).",
        "writes": "a commit 'Auto backup <date>' if there were unsaved changes; nothing is overwritten on GitHub (no force-push).",
        "when": "Rarely needed: it also runs by itself at login, every 6 hours and at 22:30, and after every commit. Use it before switching the Mac off.",
        "cli": "uv run expanse backup --now"},
    "corner": {
        "label": "Build this month's draft", "where": "Portfolio Corner", "time": "≈20 s",
        "does": "Writes the Portfolio Corner draft for the current month (holdings in your groups, trades, watchlist, metrics, performance, model changes) and chart images.",
        "writes": "portfolio/corner/<month>/ (corner.md, charts/*.png, metrics.json).", "when": "End of month, before writing the Substack post.",
        "cli": "uv run expanse corner 2026-12"},
    "news": {
        "label": "Refresh news", "where": "News", "time": "≈30 s",
        "does": "Collects the latest SEC filings, company press releases and headlines for every name, ranks them High / Medium / noise and hides the noise.",
        "writes": "research/news.json (cache, once a day).", "when": "Any time; Refresh prices & models also does it.",
        "cli": "uv run expanse news --force"},
    "news_some": {
        "label": "Refresh news for chosen names", "where": "News (Refresh selected) · company page (Update ▾, ⟳ in Latest news)", "time": "≈1–2 s per name",
        "does": "Same collection and ranking as Refresh news, but only for the names you pick; everyone else's items are kept.",
        "writes": "research/news.json (only those names' items).", "when": "After hearing about something on a specific name.",
        "cli": "uv run expanse news --tickers __EX_T__ __EX_T2__"},
    "agent_news": {
        "label": "Explain this news", "where": "News · company page", "time": "≈3–6 min (agent)",
        "does": "An agent reads the item and writes a short dated note in the company's research: what happened, what it means for the thesis, which tests it touches.",
        "writes": "a dated section in companies/<T>/research.md (and a monitor reading if applicable); never changes a model.",
        "when": "For a High item you want interpreted before the next earnings review.",
        "cli": "opencode run --agent cio \"News check for TICKER: <headline>\""},
    "rebuild": {
        "label": "Rebuild pages", "where": "Guide · Freshness & calendar", "time": "≈5 s",
        "does": "Regenerates the dashboard pages from the files on disk. Every job already does this when it finishes.",
        "writes": "the ui/ folder only.", "when": "Only if you edited YAML files by hand and want to see the result.",
        "cli": "uv run expanse ui"},
    # per company
    "refresh": {
        "label": "Refresh price + model", "where": "Company page · Update", "time": "≈10 s",
        "does": "Today's price into this name's facts, then reruns its unified DCF (and outcome tree for speculative names).",
        "writes": "price facts + a new dated run for this name.", "when": "Any time you want this name's numbers at today's price.",
        "cli": "uv run expanse refresh TICKER"},
    "engine_run": {
        "label": "… and rerun the Expanse engine", "where": "Company page · Update", "time": "≈30 s",
        "does": "Same as Refresh price + model, plus the independent Expanse engine cross-check.",
        "writes": "as above + an engine run.", "when": "When you want the third view (engine) current as well.",
        "cli": "uv run expanse refresh TICKER --engine"},
    "agent_earnings": {
        "label": "Earnings review", "where": "Company page · Research jobs", "time": "≈10–25 min (agent)",
        "does": "The monitor agent reads the new quarter (your local notes folder from settings.yaml, filings, IR material), fills the thesis monitors, "
                "updates facts, reruns the models and writes the five-category change log and an act / no-act note.",
        "writes": "monitors.yaml, facts, unified.yaml facts, runs, changelog.md, thesis.md entry, journal proposal.",
        "when": "After each quarterly report — the only time the decision rules allow acting.",
        "cli": "opencode run --agent cio \"/earnings TICKER Q3-2026\""},
    "agent_dcf": {
        "label": "DCF-only refresh", "where": "Company page · Research jobs", "time": "≈5–15 min (agent)",
        "does": "Re-reads your sheet, refreshes facts and roll-forward and reruns the unified DCF and engine; no new research.",
        "writes": "unified.yaml facts, runs, contrast impacts.", "when": "After you change your sheet or when facts are stale.",
        "cli": "opencode run --agent cio \"/dcf TICKER\""},
    "agent_rerun": {
        "label": "Re-model on current rules", "where": "Company page · Research jobs", "time": "≈15–30 min (agent)",
        "does": "Keeps the research but rebuilds the models, proposals and rulings on the current conventions.",
        "writes": "models, contrast/proposals, rulings, runs.", "when": "After the framework changes, or a model looks inconsistent.",
        "cli": "opencode run --agent cio \"/rerun TICKER\""},
    "agent_dd": {
        "label": "Full due diligence", "where": "Company page · Research jobs", "time": "≈30–60 min (agents)",
        "does": "Analyst research, quality score, red team and bull case, models, rulings and a report.",
        "writes": "research.md, quality.yaml, redteam.md, bullcase.md, models, rulings, report, thesis, monitors.",
        "when": "New idea, or a holding whose thesis needs rebuilding.",
        "cli": "opencode run --agent cio \"/dd TICKER\""},
    "agent_fit": {
        "label": "Fit memo", "where": "Company page (watchlist names) · Research jobs", "time": "≈10 min (agent)",
        "does": "A qualitative memo: would this name improve the portfolio vs the lowest-ranked holdings; size and funding source.",
        "writes": "companies/<T>/fit_memo.md.", "when": "Before adding a watchlist name.",
        "cli": "opencode run --agent cio \"Write a fit memo for TICKER\""},
}

GLOSSARY = [
    ("Decision blend (the decision number)", "your model 40% + CIO view 40% + engine 20% for each name (80/20 for financials with one fitted "
     "model), a view's weight halved when its confidence is low. The ranking, verdicts, buy price, next euro and switch rule use it. "
     "Speculative names are decided by their scenario model instead."),
    ("the user unified (your model)", "Your own DCF from your Google sheet, rolled to today's facts (price, shares, debt, cash, actual 2026 base). "
     "Your judgement inputs are kept. 40% of the decision blend."),
    ("CIO view", "Your model with all of the CIO's proposed changes applied together. '=' means there are no proposals, so it equals your model "
     "(and its 40% goes to your model). 40% of the decision blend."),
    ("Your model — what is updated", "Facts only: price, diluted shares, debt, cash, other claims (minorities, earn-outs), FX, WACC weights at "
     "today's market values, the actual 2026 base year, and the starting margin (latest reported, on your sheet's definition, one-offs removed). "
     "Your growth and margin cases, year-30 targets, capex / D&A / working-capital paths and WACC inputs stay yours unless an override with a "
     "reason and ruling is listed."),
    ("CIO view — how it is built", "Your model with every proposed change applied together (red team, bull case and rulings). Alternatives to the "
     "same issue are not stacked, so nothing is counted twice."),
    ("Engine", "The independent Expanse model: 30 explicit years (anchors at years 1, 5, 10, 15; years 16–30 fade growth to the terminal rate "
     "with reinvestment at the terminal return on capital), then a terminal value. Its 5y / 10y returns use an exit that blends the DCF value "
     "with today's market multiple; its long-run return uses the pure DCF. The independent cross-check: 20% of the decision blend."),
    ("5y return", "Expected annual return over the next 5 years in EUR, buying at today's price, probability-weighted over the "
     "Conservative / Base / Optimistic cases (25 / 50 / 25)."),
    ("Long-run return (LR)", "The annual return the whole cash-flow stream earns at today's price (the discount rate at which value = price)."),
    ("Hurdle", "15% a year over 5 years: the bar for adding money."),
    ("Value / upside", "What the model says one share is worth today, and how far that is above (or below) the price."),
    ("Buy below (15%)", "The price at which the decision blend would return 15% a year over 5 years (each view also shows its own)."),
    ("P(>15%)", "Share of Monte-Carlo simulations (varying the case positions) in which the 5y return beats 15%."),
    ("Q (quality)", "Quality score 0–100 from the 9-factor framework (growth runway, durability, moat, margins & FCF, economic spread, "
     "dependencies, capital allocation, governance, balance sheet)."),
    ("Confidence", "How much the model can be trusted (data quality, how much value is far in the future, unobservable drivers)."),
    ("Sleeve", "Core, satellite or speculative. The engine suggests one from quality and balance-sheet rules; your label always wins."),
    ("Near core", "A satellite close to core (Q ≥ 70 with high growth or speculative): initial size reference up to 7%."),
    ("Speculative playbook", "Decision model for speculative names: five scenarios valued in 2036 (severe bear, bear, base, optimistic, "
     "multibagger; 'multibagger' only when it pays at least 3x), weighted three ways: evidence, conviction (tied to dated milestones) "
     "and a fixed reference line. Gives the expected multiple, the chance of loss and the revenue the price needs."),
    ("Outcome tree", "The older four-outcome model (multibagger, success, muddle, failure), kept for names without a playbook file."),
    ("Proposal", "A change the CIO thinks your inputs need, backed by evidence. Your input stays until you accept it."),
    ("Contrast", "Expanse evidence that differs from your input, measured but not applied and not proposed."),
    ("Monitor", "A pre-written thesis-break test (e.g. 'EBIT margin below 6.5% for two quarters'). BREAK = the test is due and failed; "
     "early warning = an interim reading past the line before the test date."),
    ("Snapshot vs drifted weight", "Snapshot = the weights you last entered (holdings.yaml, dated). Drifted = what prices alone did to them since; "
     "used for every calculation until your next snapshot."),
    ("Switch rule", "Replace a holding only if the expected-return gap is ≥ 3 pts a year AND one of its thesis-break monitors has hit."),
]


def esc(x) -> str:
    return html.escape("" if x is None else str(x))


def action_bar(items: list[tuple], title: str | None = None, pre: str = "") -> str:
    from . import ui as _ui
    if getattr(_ui, "READER", False):
        return ""
    """items: (action, js_extra or '', label override or None). Shows buttons + one-line explanation when served; when
    opened as a file, explains how to enable buttons and gives the copy-ready command."""
    btns, cmds = [], []
    for it in items:
        a, extra, lab = (list(it) + [None, None])[:3]
        d = ACTIONS[a]
        lab = lab or d["label"]
        js = f"act('{a}'{(',' + extra) if extra else ''})"
        btns.append(f"<div class='abtn'><button onclick=\"{js}\" title=\"{esc(d['does'])}\">{esc(lab)}</button>"
                    f"<span class='small mut abd'>{esc(d['does'].split('. ')[0].rstrip('.'))}. ({esc(d['time'])}) "
                    f"<a href='{pre}guide.html#a-{a}' class='small'>more</a></span></div>")
        cmds.append(d["cli"])
    head = f"<div class='abar-h'>{esc(title)}</div>" if title else ""
    return (f"<div class='abar'>{head}<div class='srvonly'>{''.join(btns)}</div>"
            f"<div class='nosrv small mut'>Buttons are off: the dashboard server is not running (<code>uv run expanse ui --install-service</code> keeps it always on). "
            f"Terminal: {' · '.join('<code>' + esc(c) + '</code>' for c in cmds)}</div></div>")


def help_text(s: str) -> str:
    return f"<p class='help'>{s}</p>"


# ------------------------------------------------------------------ the three valuation views (2026-12-22)

def _blend_w() -> dict:
    try:
        from .blend import rule
        return rule()
    except Exception:  # noqa: BLE001
        return {"weights": {"owner": 0.4, "cio": 0.4, "engine": 0.2}, "single": {"decision": 0.8, "engine": 0.2}, "low_factor": 0.5, "pctl_line": 0.9}


def views_rows(owner: str = "your") -> list[tuple[str, str, str, str, str]]:
    """(view, what it is, how it is built, good at / weak at, weight) — one source for every page. owner: 'your' or 'You''"""
    R = _blend_w()
    W, S = R["weights"], R["single"]
    you = "your" if owner == "your" else "You'"
    return [
        ("your model" if owner != "your" else "Your model (You)",
         f"{you.capitalize()} own DCF from the Google sheet, rolled to today's facts (price, shares, debt, cash, latest base year).",
         f"{you.capitalize()} structure: 30 years of growth × margin (40 years of reinvestment × return for serial acquirers), "
         "Conservative / Base / Optimistic cases weighted 25 / 50 / 25. Judgement inputs are kept unless a dated ruling changes them.",
         "Good at: knowledge of the business and its runway. Weak at: it can lean optimistic on growth and margins.",
         f"{W['owner']:.0%}"),
        ("CIO view",
         f"{you.capitalize()} model with every proposal from the red team, the bull case and the evidence applied together.",
         "Same structure and cases; only the inputs the evidence disputes change (e.g. a starting margin, a growth path, capex). "
         "Alternatives for the same issue are not stacked. With no proposals it equals the model and its weight moves there.",
         "Good at: correcting inputs the evidence disagrees with. Weak at: only as good as the proposals; read-only until accepted.",
         f"{W['cio']:.0%}"),
        ("Engine",
         "An independent Expanse DCF built from filings, with its own rules.",
         "30 explicit years then a terminal value, calibrated discount-rate bands by currency, stock pay always a cost; its 5-year "
         "exit blends the DCF value with today's market multiple.",
         "Good at: mechanical, consistent across names, independent of both other views. Weak at: generic; knows less about the business.",
         f"{W['engine']:.0%}"),
    ]


def views_blend_line(owner: str = "your") -> str:
    R = _blend_w()
    S = R["single"]
    return (f"<b>How they combine:</b> the decision number is the blend of the three for each name. Financials with one fitted model "
            f"(bank, broker, holding company) use {S['decision']:.0%} that model / {S['engine']:.0%} engine. A view's weight is "
            f"{'halved' if abs(R['low_factor'] - 0.5) < 1e-9 else 'multiplied by ' + str(R['low_factor'])} when its confidence is low, "
            f"and a view whose Base case needs revenue growth above the {R['pctl_line']:.0%} percentile of what peers achieved counts one "
            "confidence level lower. A view is removed only with a written, dated ruling. <b>The blend decides</b> the ranking, the verdict "
            "(Review under 10%, Add at or below the buy price), the buy price (the price at which the blend returns 15% a year), the next "
            "euro and the switch rule. All three views stay visible, so disagreement is never hidden. Speculative names are decided by their "
            "scenario model, not by any DCF.")


def views_box(owner: str = "your", open_: bool = False, example: str | None = None, pre: str = "", title: str = "What the three views are") -> str:
    rows = "".join(f"<tr><td><b>{esc(v)}</b></td><td class='small'>{esc(a)}</td><td class='small'>{esc(b)}</td><td class='small'>{esc(c)}</td>"
                   f"<td class='n'><b>{esc(w)}</b></td></tr>" for v, a, b, c, w in views_rows(owner))
    long = ("<details class='adv'><summary>Why they disagree, and an example</summary><div class='small'>"
            "<p>Every company page splits the gap between the engine and your model into three parts: the <b>discount rate</b> (the engine "
            "uses calibrated bands, the sheet its own WACC), the <b>exit method</b> (the engine's 5-year exit blends in today's market multiple; "
            "the sheet converges to its own DCF value) and the <b>business forecast</b> (growth, margins, reinvestment). Only the last is a real "
            "disagreement about the company; the other two are method. Where the engine uses a different method altogether (holding company "
            "NAV, bank, broker, lending, store roll-out) the spread is method against method and is labelled so.</p>"
            + (f"<p>{example}</p>" if example else "")
            + f"<p>Full rules: <a href='{pre}framework.html#4-valuation-three-views-of-the-same-company'>Investing framework §4</a>.</p></div></details>")
    head = ("<thead><tr><th>View</th><th>What it is</th><th>How it is built</th><th>Good at / weak at</th><th class='n'>Weight</th></tr></thead>")
    return (f"<details class='adv views-box'{' open' if open_ else ''}><summary><b>{esc(title)}</b> <span class='small mut'>· You 40 / CIO 40 / Engine 20</span></summary>"
            f"<div class='tw'><table>{head}<tbody>{rows}</tbody></table></div><p class='small'>{views_blend_line(owner)}</p>{long}</details>")


def views_example() -> str | None:
    """Worked example from the live runs (EXMP if present, else the name with the widest like-for-like spread)."""
    try:
        from . import ui
        from .blend import blend
        for t in ("EXMP", "EXMP"):
            u, e, _, _ = ui.latest_runs(t)
            if not u:
                continue
            B = blend(t, u, e)
            vs = B.get("views") or {}
            if B.get("r5") is None or "owner" not in vs:
                continue
            parts = ", ".join(f"{ {'owner': 'You', 'cio': 'CIO view', 'engine': 'engine'}.get(k, k)} {vs[k]['r5'] * 100:.1f}% ({B['weights'][k] * 100:.0f}%)"
                              for k in ("owner", "cio", "engine") if k in B["weights"])
            notes = ("; " + "; ".join(B.get("notes") or [])) if B.get("notes") else ""
            lift = ""
            if "cio" in vs and "owner" in vs:
                d = (B["r5"] - vs["cio"]["r5"]) * 100
                lift = (f" Each view moves the decision number only in proportion to its weight: here your {vs['owner']['r5'] * 100:.1f}% "
                        f"lifts the blend {d:+.1f} pts against the CIO view alone, which is why the open items on that view matter.")
            return (f"<b>Example, {t}</b> (latest run): {parts} → blend <b>{B['r5'] * 100:.1f}%</b> a year over 5 years{esc(notes)}.{lift}")
    except Exception:  # noqa: BLE001
        return None
    return None
