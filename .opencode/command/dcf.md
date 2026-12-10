---
description: Build or refresh the DCF model only (unified DCF on your structure, plus the Expanse engine cross-check). Usage /dcf TICKER [what changed]
agent: cio
---

Model-only task for **$1**. Context: $ARGUMENTS

1. `uv run expanse gsheet $1` (picks up your latest sheet; reproduction must be exact).
2. If the user has a tab for $1, run the `modeler` subagent on the **unified** workflow (`frameworks/dcf.md` §0): refresh the facts
   and roll-forward in `companies/$1/unified.yaml` (create it with `uv run expanse unified-init $1`), keep your judgement
   inputs, update `contrast:`, then `uv run expanse unified $1` and `uv run expanse changelog $1`.
3. If there is no tab, or as the cross-check, run the Expanse engine: `validate`, `run`, `reverse`.

Report:
- unified value / upside, long-run implied return, 5y EUR return, P(>15%), confidence;
- the bridge from your sheet and the contrast table (impact of each Expanse disagreement);
- the flags and the change log;
- the path to `model.xlsx` (live formulas in your layout).
