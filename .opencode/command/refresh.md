---
description: Refresh one or more names with new facts (filing, price), one combined red/bull check per name. Usage /refresh T1 [T2 ...]
agent: cio
---

Refresh **$ARGUMENTS**. Start by reading `portfolio/state.md`; do not rebuild context from old runs.

For each ticker, **one at a time**:
1. Facts: `uv run expanse sources T` (EDGAR / price / pack). Non-US: use the files in `your notes folder (settings.yaml: local_notes_dir)/T …` or ask the user for an export.
2. `modeler` subagent (≤ 40 steps): update `facts` / `roll_forward` in `unified.yaml` with the new numbers (never your
   judgement inputs), `uv run expanse unified T`, `uv run expanse run T` if the engine model exists.
3. One combined check (`red-team` subagent, ≤ 30 steps, asked to cover both the bear and the bull side): does a new fact hit a monitor
   threshold, or make a `contrast` item stale? Proposals are measured in one `ustress` call and written as `proposed: true`.
4. Dated line in `thesis.md`: change log (new facts / price / corrections / changed / unchanged), 5y, verdict.
   **Verdict card (2026-12-21):** write or update `companies/T/verdict.yaml` (`uv run expanse verdict T --draft` for a draft): status, a one-line action, ≤3 lines on the business, ≤3 why-own / ≤3 why-not-yet lines, what the price implies, the next gate (event + date). Plain words for any reader; sizing or funding only in `private_note` (never shown in the Navigator). The decision number is not typed: the dashboard reads it from the runs. `uv run expanse verdict T` must show no `!` lines.

Then `uv run expanse rank`. Reply with one table (ticker · value · 5y · change and why · action) and the open items.
Add new open items to `portfolio/state.md`. Finish with `/wrapup`.
