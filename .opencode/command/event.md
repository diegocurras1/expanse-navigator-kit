---
description: Event check between earnings - news, bill, ruling, deal or guidance change that may affect one or more names. Research the event once, map it per name, measure, no trades. Usage /event "<what happened>" T1 [T2 ...] [url or file ...]
agent: cio
---

Event check (not a refresh, not a re-DD): **$ARGUMENTS**. Start by reading `portfolio/state.md`. Rules: act only at earnings or
quarterly reviews (AGENTS.md); an event can **flag** a decision only if it hits a pre-written thesis-break line. your models change
only when he asks ("apply"). Budget: ~20 tool calls for one name, ~+5 per extra name.

1. **Reuse first.** If `research/events/` already has a file for this story, update it (new dated section) instead of starting over.
   Check the news cache for the names: `research/news.json` (from `uv run expanse news --tickers T…`) for the headline and date.
2. **Event brief: ONE `analyst` subagent for the whole event (all names), cap 12 tool calls.** Brief:
   "Event brief: <event>. Names: <T…>. Sources in this order: primary documents (bill text / committee record / regulator or court
   document / the company's own 8-K, 6-K, RNS or IR release), then reputable press; never invent figures or quotes, tag anything
   unconfirmed **[unverified]**, give exact dates. Read for each name only: `companies/T/research.md` (exposure sections, call digest),
   `companies/T/unified.yaml` (overrides, contrast) and `companies/T/monitors.yaml`. Write `research/events/<YYYY-MM-DD>_<slug>.md`
   (≤ 300 words + one table): what it is and its stage; what must happen next and when; probability it takes effect as described
   (with reasons); exposure per name with the number (e.g. China % of sales, affected revenue, fine size) and source. For each
   name return ONE modelling channel as an override key from the table below (always a space after each colon), the size if it
   happens, and whether any line in monitors.yaml is touched. A lost slice of revenue is a LEVEL loss (`years: k`), not a
   permanent growth cut: say which and why. Edit no other file."
3. **Measure (CIO).** One name: `uv run expanse ustress T "<case>"`. Two or more **holdings**: one
   `uv run expanse estress "T1:<case>" "T2:<case>" --prob <p>` call (per-name effect + portfolio 5y effect, full and
   probability-weighted). Watchlist-only events: per-name `ustress` only.
4. **Decide what to write.**
   - Hits a thesis-break line in `monitors.yaml` → flag for the user in `state.md` → Pending decisions (measured gap, next review date).
     Escalate to `/refresh T` only if the event is a new fact (a filing, a completed deal), not a proposal.
   - No break, |effect if it happens| ≥ 0.5pt 5y → `contrast:` item, `proposed: true`, name "event: …", evidence = the event file +
     probability; plus a monitor for the next milestone (e.g. "bill passes committee by <date>", test `period: event`).
   - Smaller → measured only (`proposed: false`) or just the event file; no rerun.
   - Never write `overrides:` unless the user asks. ≤ 5 proposals per name still applies.
5. `uv run expanse unified T` only if contrast changed. One dated line in `thesis.md` ("event: <slug> — p, effect if it happens,
   action: none / proposal / flagged") and one journal line with the stated probability.
6. Reply: one line per name (exposure · effect if it happens · probability · action) + portfolio line when measured, then a light
   close: `uv run pytest -q tests/test_transcripts.py` is not needed; run `uv run expanse check`, commit + push, `uv run expanse ui`.
   Run the full `/wrapup` (Navigator, online copy, Muse, kit) only if a contrast item, monitor or thesis changed.

**Default channel per event type** (use the first that fits; one channel per name, never two for the same risk):

| Event | Channel (override key) |
|---|---|
| Export controls, tariffs, sanctions | A one-off LEVEL loss (revenue that goes away and does not come back) = `stress.growth={add: <-x>, ramp: 1, years: <k>}` with x·k ≈ lost share of revenue (e.g. 6.5% lost over 3 years: add −0.022, years 3). A permanently slower growth rate only if the market itself shrinks: `stress.growth={add: <-x>, ramp: <n>}` (no `years`). `stress.margin` if costs or a high-margin line move |
| Regulation / court ruling / licence | `case.growth_cases.Conservative` or scenario weights; `fact.other_claims=+<fine>` for a fine or settlement |
| M&A (buyer or target) | `fact.cash` / `fact.debt` / `fact.shares` + growth or margin path; serial acquirers: deal price (`setpath.capex_pct`) |
| CEO / CFO / founder change | monitor only, unless the capital-allocation thesis depends on the person |
| Profit warning / pre-announced guidance | `roll.margin_y1`, `roll.base_revenue` (year-1 starting values); wait for the report for the rest |
| Equity issue / buyback / spin-off | `fact.shares`, `fact.cash`; spin-off = value distributed |
| Competitor / customer / supplier news | read-across: monitor first; `stress.growth` only when quantified |
| Macro (rates, FX, commodity) | `wacc.value=+x` or FX drift, portfolio-wide via `estress` |
