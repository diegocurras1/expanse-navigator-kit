---
description: Re-model existing companies on the current conventions (keep research). Usage /rerun TICKER [TICKER...]
agent: cio
model: ica-claude/claude-sonnet-5-5
---
For each ticker in $ARGUMENTS:
0. If the user has a tab for T: `uv run expanse gsheet T`, refresh facts and roll-forward in `unified.yaml`, then `uv run expanse unified T`
   and `uv run expanse changelog T`. Contrast items are refreshed by the reviewers in step 3 (using `expanse ustress`). The steps
   below keep the Expanse engine cross-check current.
1. Back up `companies/T/assumptions.yaml` to `companies/T/sources/assumptions_pre_<date>.yaml`.
2. `modeler` subagent: update the judgement fields of the existing model to the current `frameworks/conventions.md` and `calibration.md`:
   - WACC bands;
   - premiums with evidence;
   - retention;
   - RONIC;
   - terminal g;
   - track-record fades;
   - the REVIEW flag.
   It keeps the facts and prior rulings unless the conventions say otherwise, then runs `run`.
3. In parallel: `bull-advocate` phase 2 (appended to `bullcase.md`) and `red-team` phase 2b (appended to `redteam.md`), both measured with `expanse stress`.
4. CIO writes `rulings.yaml` (R*/B*) and runs `uv run expanse apply T`, then refreshes `thesis.md` (dated entry) and `monitors.yaml` if needed.
5. `uv run expanse rank` and a summary table (old vs new central return) in `portfolio/reviews/<date>_rerun.md`.
