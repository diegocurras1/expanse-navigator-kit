---
description: Work through the "Open fixes" in portfolio/state.md (Muse findings, bugs, labels). Usage /fixes
agent: cio
---

Read `portfolio/state.md` → "Open fixes". For each item:
- **bug / label**: fix it (engine, export, text), rerun the affected names, measure the effect (value / 5y before → after),
  and add a test when it is a code bug.
- **judgement**: measure it with `ustress` and ask the user in the session. If he says apply, apply it (AGENTS.md "Changing
  your model"); otherwise write it as a `proposed: true` contrast item (CIO view) only if it is ≥ 0.5pt 5y.
- Mark each item done in `state.md` with the date and a one-line result. Items that cannot be fixed go to "Blocked" with the reason.

Run `uv run expanse check` and `uv run pytest -q`. Reply with one table (item · type · fix · measured effect). Finish with `/wrapup`.
