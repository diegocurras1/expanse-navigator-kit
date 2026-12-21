---
description: Quarterly earnings check vs thesis-break thresholds, rerun, change log, act/no-act. Usage /earnings TICKER Qx-YYYY
agent: cio
---

Run an earnings review for **$1**, period **$2**.

0. `uv run expanse transcripts $1` (picks up the new call from notes folder or Motley Fool; the monitor reads only that one
   against the `## Call digest`).
1. Run the `monitor` subagent on $1 for $2. It uses `your notes folder (settings.yaml: local_notes_dir)/$1 $2` (the folder name may use spaces, e.g. `EXMP Q3 2026`), the investor-relations materials, and EDGAR and price data.
2. If the monitor proposes changes to judgement-based assumptions, review them. Run the `modeler` subagent only for the ones you accept. For unified models, judgement inputs are your: propose changes to the user (or as `contrast:`), do not override them without a ruling.
3. Re-rank: `uv run expanse rank`.
4. Reply:
   - thesis status;
   - signals hit;
   - expected-return change, split into facts, price and assumptions;
   - action or no action under the decision rules.
   Add a dated entry to `thesis.md`, and to `portfolio/journal.md` if an action is proposed.
   **Verdict card (2026-12-21):** write or update `companies/T/verdict.yaml` (`uv run expanse verdict T --draft` for a draft): status, a one-line action, ≤3 lines on the business, ≤3 why-own / ≤3 why-not-yet lines, what the price implies, the next gate (event + date). Plain words for any reader; sizing or funding only in `private_note` (never shown in the Navigator). The decision number is not typed: the dashboard reads it from the runs. `uv run expanse verdict T` must show no `!` lines.
