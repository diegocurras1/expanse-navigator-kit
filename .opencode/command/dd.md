---
description: Full due diligence on one or more companies (analyst, red team, modeler, rulings, generated report). Usage /dd TICKER [TICKER...] [notes]
agent: cio
---

Run a full Expanse Navigator due diligence on: **$ARGUMENTS**
(Each ticker-like word is a company; anything else is context from the user.)

Use `uv run expanse status <T...>` at any point to see which steps are done. Resume from the first missing step and never redo finished work.

## 0. Speed plan (pinned bottlenecks, 2026-12-04)
- **One agent per company per role, all launched in ONE message** (analysts ∥ red-team phase 1 ∥ bull phase 1;
  then modelers ∥; then red-team phase 2 ∥ bull phase 2). Never give one agent several companies: it serialises them.
- **Run `uv run expanse sources T` first**: it reflows filings and writes `sources/pack.md`. Every brief tells the agent
  to start there and read filing sections by line range.
- **Refreshes (company already researched):** analyst writes only a dated delta (≤ 600 words); phase 1 of red/bull is
  skipped unless the thesis changed; phase 2 audits only what changed plus the proposed items.
- **Phase 2 cap:** ≤ 400 words + one table; all proposals measured in ONE `expanse ustress` call per company.
- **Phase 1 does not measure** (2026-12-14): for a NEW company the model does not exist yet, so red team / bull advocate phase 1
  write proposals as `key=value` lines only and never try `expanse stress/reverse/ustress` (it fails on the blank template and
  wastes calls). Measuring is phase 2.
- **Non-US filers:** fetch the latest interim report / results exhibits with `expanse fetch T <url> --name ...` before research
  (EDGAR 6-K exhibits, annual-report PDFs); then `expanse pack T` so the topic map covers them. If multi-year history is
  missing, ask the user for screenshots (Fiscal.ai / Koyfin / stockanalysis.com) at the START, not after research.
- CIO rulings are written while nothing else is pending; reruns are in-memory (`ustress`) until the final `unified`.

## 1. Setup and facts (deterministic; you run these)
0. **Holding or watchlist?** If T is not in `portfolio/holdings.yaml`, ask the user whether it is held today (and its weight).
   Held → add to `positions` with weight; otherwise `expanse new` registers it under `watchlist`.
For each ticker T:
1. `uv run expanse new T --sleeve <core|satellite|speculative|watchlist> [--symbol <yfinance symbol>] [--name "..."]`. This registers T in `holdings.yaml` and checks the price feed.
2. `uv run expanse sources T`. It extracts your local notes folder and deep-dive files, fetches the latest SEC filings, and writes `sources/manifest.json`.
   Then `uv run expanse transcripts T`: the latest call + the 3 before it (notes folder first, then Motley Fool) and an
   investor/capital-markets day of the last 24 months; `pack.md` gets a "Calls" section. Missing calls go into the data
   requests at the START (the user drops them from Quartr into `your notes folder (settings.yaml: local_notes_dir)/T Qx YYYY/` with "transcript" or "CC" in the name).
3. Fundamentals:
   - US and IFRS SEC filers: `uv run expanse fundamentals T`.
   - Not in SEC, or SEC data is stale: the user puts Fiscal.ai/TIKR screenshots in `companies/T/screenshots/`
     (sub-folders are fine). Run `uv run expanse screenshot T --provider fiscal --currency XXX`. It imports only
     new files, aligns columns, cross-checks, and writes a QA file and the fundamentals. If the folder is empty,
     ask the user for the checklist in `companies/_TEMPLATE/screenshots/README.md`.
   - If the summary or QA shows GAPS or STALE, list them as data requests for the user, naming the specific screens.

## 2. Research and bear case (parallel subagents)
- `analyst` (one per ticker). Brief it with:
  - the ticker, sleeve and weight;
  - `sources/manifest.json` and the `fundamentals_*.json` file. **Cite fundamentals fields. Never re-type them.**
  - the research focus for this business model and any the user context.
  It writes `research.md` (≤ 2,500 words, ending with data requests; includes the ≤ 500-word `## Call digest`), `quality.yaml` and **`facts.yaml`**
  (verified facts that `expanse draft` uses automatically). It downloads documents with `uv run expanse fetch T <url>`.
- `red-team` (one per ticker). Give it **only** the ticker and the file paths. It writes phase 1 (bear thesis, falsification table, bull rebuttal) to `redteam.md`.
- `bull-advocate` (one per ticker), in parallel with the red team. Give it **only** the ticker and the file paths. It writes phase 1 (bull thesis, track-record test, bear rebuttal) to `bullcase.md`.

## 3. Model
Decision model = **unified DCF in your structure** (`frameworks/dcf.md` §0). First check whether the user has a tab:
`uv run expanse gsheet T --no-write` (add the tab name to `research/gsheet/config.yaml → tabmap` if it differs from T).

**Always first: the Expanse engine** (evidence for `contrast:` and for any Expanse-built inputs):
1. `uv run expanse draft T --variant <variant> --sleeve <sleeve> --name "..." --force`. Facts come from `facts.yaml`
   (or fundamentals), convention defaults are applied, and judgement fields are left as TODO.
2. `modeler` fills **only** the TODO fields and reviews the REVIEW notes. `validate`, `run --dry` until clean, then `run`.

**A. the user has a tab:**
1. `uv run expanse gsheet T` → `sheet_dcf.yaml` (reproduction must be exact; a non-reproducing tab stops the model).
2. `uv run expanse unified-init T`. The `modeler` fills facts (same definitions as your sheet; the user's value kept in `user:`),
   roll-forward (base year = current FY, 9M + Q4E with `replace_by`; growth runs from the actual base), main/cross-check,
   `other_claims` and `contrast`.
3. Sanity review of your inputs (the user's standing instruction, 2026-12-02): stale numbers or sheet mistakes are corrected as
   facts; a judgement input that clearly contradicts the evidence (e.g. terminal margin far above any history, SBC dropping
   out of costs) becomes an `overrides:` entry with evidence and `ruling:`, and is reported to the user. Otherwise your input stands.
4. `uv run expanse unified T`.

**B. No tab (option B, approved 2026-12-02): Expanse-built inputs in your structure**, marked `main_source: expanse`:
1. Standard companies: the `modeler` writes `companies/T/standard_expanse.yaml` (template in `_TEMPLATE/`) from the
   research and the engine model: 5 growth cases by period, margin year 1 and 5 terminal cases (not above peak without
   evidence), tax/capex/D&A/ΔNWC, your CAPM conventions (rf 4%, market 10%, beta per company), TGR 2–2.5%.
2. Serial acquirers: also (or instead) `serial_expanse.yaml` per the `serial-acquirer` skill; ACME family = serial main,
   others = standard main + serial cross-check 30%.
3. `uv run expanse unified-init T` (detects no tab, sets `main_source: expanse`), fill facts/roll-forward/claims, then
   `uv run expanse unified T`. Report says "your sheet: none". When the user later adds a tab, `expanse gsheet T` and
   `unified-init T --force` switch the main model to your inputs.

## 4. Audit and rulings
1. In parallel:
   - `red-team` phase 2: audits the model for optimism;
   - `bull-advocate` phase 2: audits it for excessive conservatism.
   Both measure every proposal with `uv run expanse stress T "path=value,..."`.
2. You (CIO) write `companies/T/rulings.yaml` (format in `src/expanse/automation.py`). Use ids R* for red-team points and
   B* for bull points. Each point gets accepted / partly / rejected, the edits, and a reason. **Judge both sides by the same
   evidence standard. Your rulings should not systematically favour one direction.** If most rulings cut the return,
   check whether you are being too conservative.
3. `uv run expanse apply T`. It measures each proposal, edits the YAML (comments preserved), logs the change, reruns, writes the change log and `rulings_<date>.md`.
4. For the unified model: reviewers measure proposals with `uv run expanse ustress T "key=value;..."` and propose `contrast:` items.
   You rule on them with the same evidence standard for both sides. An accepted point becomes an `overrides:` entry (with
   `ruling:`) in `unified.yaml`; otherwise it stays as contrast. Default when unsure: your input (or, with no tab, the
   Expanse-built input), and the change is kept as a `contrast:` item with `proposed: true` (CIO view; at most 5 per name, each ≥ 0.5pt 5y). the user adopts one by asking in a session (AGENTS.md "Changing your model"). Rerun `uv run expanse unified T`. List every override in the reply to the user.

## 5. Outputs
1. `uv run expanse monitors T`. It turns the red-team falsification table into `monitors.yaml`. Review the parsed thresholds.
2. `uv run expanse rank` and `uv run expanse portfolio`.
3. `uv run expanse report T1 T2 ... --title "..."`. This writes the generated report in `portfolio/reviews/`. Fill in the ✍️ sections: verdict, debate, fit.
4. Add a dated entry to each `thesis.md`. Then `uv run expanse journal T --action "<Hold / Add below X / ...>"` and fill in the ✍️ line.
   **Verdict card (2026-12-21):** write or update `companies/T/verdict.yaml` (`uv run expanse verdict T --draft` for a draft): status, a one-line action, ≤3 lines on the business, ≤3 why-own / ≤3 why-not-yet lines, what the price implies, the next gate (event + date). Plain words for any reader; sizing or funding only in `private_note` (never shown in the Navigator). The decision number is not typed: the dashboard reads it from the runs. `uv run expanse verdict T` must show no `!` lines.
5. `uv run expanse ui` (the dashboard rebuilds automatically after engine commands). Commit.

## 6. Reply to the user
Verdict first: Q, unified value / upside, long-run implied return, 5y EUR return, P(>15%), confidence, fit, action and size, buy zone, and the three-way comparison (your sheet or "none" / Expanse engine / unified). Then **every override of your inputs (what, why, value impact)**, the key debate points, data requests, and the paths to the report and `model.xlsx`.
