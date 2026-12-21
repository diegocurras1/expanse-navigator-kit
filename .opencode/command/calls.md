---
description: Call delta for researched holdings - fetch the last 4 earnings calls, write the call digest, measure what contradicts the model. Usage /calls T [T...]
agent: cio
model: ica-claude/claude-sonnet-5-5
---

Call delta (not a re-DD) for: **$ARGUMENTS**. the user 2026-12-21: holdings first, watchlist next; his models change only when he asks.

For each ticker T:
1. `uv run expanse transcripts T` (deterministic, free). If fewer than 4 calls are found, list the missing quarters as a data
   request and continue with what exists.
2. One `analyst` subagent per company, **all launched in ONE message**, cap **15 tool calls**. Brief: "Call delta for T. Read
   `companies/T/sources/pack.md` → Calls (line ranges and topic pointers), `research.md`, `unified.yaml` (overrides and contrast)
   and `standard_expanse.yaml`/`sheet_dcf.yaml` only for the inputs you test. Read call slices from the pointers, never whole
   calls. Append to `research.md` a dated `## Call digest (4 quarters to <latest>)` (≤ 500 words, the six fixed headings, every
   point with file:line) and end it with `key=value` lines (unified override keys) only where the calls contradict a current
   model input. Do not edit any other file. Return the key=value lines and one line per proposed monitor threshold."
3. CIO: measure all returned lines in **ONE** `uv run expanse ustress T "..." "..."` call. Items ≥ 0.5pt 5y (or a clear sheet
   error) become `contrast:` with `proposed: true` (≤ 5 per name, CIO view); smaller ones `proposed: false` (measured only).
   Never write `overrides:` unless the user asks.
4. Management targets that are testable become `monitors.yaml` indicators (source = the call, file:line).
5. `uv run expanse unified T` only if contrast changed; one dated line in `thesis.md` ("call delta: …, CIO view x → y").
6. Reply: per name one line (calls used, digest headline, proposals with measured pts, missing quarters). Then `/wrapup`.
