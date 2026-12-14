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
        "does": "Reruns five portfolio scenarios in memory (AI capex pause, USD −10%, recession + de-rating, LatAm shock, rates +1 pt).",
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
    "decide": {
        "label": "Accept / Reject a proposal", "where": "Decisions · company page (Proposals)", "time": "≈10 s",
        "does": "Accept: the proposed change becomes an override of your input (with your ruling) and the model reruns. Reject: it stays "
                "as a comparison only. Undo returns it to a proposal.",
        "writes": "companies/<T>/decisions.yaml + a journal line; never your Google sheet.",
        "when": "When you agree (or disagree) with a CIO proposal.",
        "cli": "uv run expanse decide TICKER accepted|rejected|reset \"item name\""},
}

GLOSSARY = [
    ("the user unified (your model)", "Your own DCF from your Google sheet, rolled to today's facts (price, shares, debt, cash, actual 2026 base). "
     "Your judgement inputs are kept. This view decides the ranking."),
    ("CIO view", "Your model with all of the CIO's proposed changes applied together. '=' means there are no proposals, so it equals your model."),
    ("Your model — what is updated", "Facts only: price, diluted shares, debt, cash, other claims (minorities, earn-outs), FX, WACC weights at "
     "today's market values, the actual 2026 base year, and the starting margin (latest reported, on your sheet's definition, one-offs removed). "
     "Your growth and margin cases, year-30 targets, capex / D&A / working-capital paths and WACC inputs stay yours unless an override with a "
     "reason and ruling is listed."),
    ("CIO view — how it is built", "Your model with every proposed change applied together (red team, bull case and rulings). Alternatives to the "
     "same issue are not stacked, so nothing is counted twice."),
    ("Engine", "The independent Expanse model: 30 explicit years (anchors at years 1, 5, 10, 15; years 16–30 fade growth to the terminal rate "
     "with reinvestment at the terminal return on capital), then a terminal value. Its 5y / 10y returns use an exit that blends the DCF value "
     "with today's market multiple; its long-run return uses the pure DCF. A cross-check, not the decision."),
    ("5y return", "Expected annual return over the next 5 years in EUR, buying at today's price, probability-weighted over the "
     "Conservative / Base / Optimistic cases (25 / 50 / 25)."),
    ("Long-run return (LR)", "The annual return the whole cash-flow stream earns at today's price (the discount rate at which value = price)."),
    ("Hurdle", "15% a year over 5 years: the bar for adding money."),
    ("Value / upside", "What the model says one share is worth today, and how far that is above (or below) the price."),
    ("Buy below (15%)", "The price at which your model would return 15% a year over 5 years."),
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
