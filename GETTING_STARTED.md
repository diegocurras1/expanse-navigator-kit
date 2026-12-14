# Getting started with the Expanse Navigator starter kit

About 30 minutes for the first install, then about an hour and a few dollars of AI usage for your first full company.
Everything runs **on your own computer** with **your own** AI subscription. Nothing is sent to the author.

> **Not investment advice.** The kit is a research tool. The demo company (Alphabet) uses illustrative inputs built
> from public filings for teaching; it is not the author's model and not a recommendation.

---

## 1. What you get

| Part | What it does |
|---|---|
| **Engine** (`src/expanse`, Python) | Quality score (9 factors), your 30-year DCF (standard or serial-acquirer), an independent engine model, scenarios 25/50/25, Monte Carlo, reverse DCF, 5y / 10y / long-run returns, buy-below prices, Excel workbooks with live formulas, a scenario playbook for speculative names (five 2036 scenarios, evidence / conviction / reference weights), a watchlist quick screen, portfolio exposures, rankings |
| **Dashboard** (`uv run expanse ui`) | Local web pages: holdings, watchlist, quality matrix, DCF models year by year, speculative sleeve, monitors, news, performance |
| **AI agents** (`.opencode/`) | CIO (you talk to it), analyst, red team, bull advocate, modeler, monitor; commands `/dd`, `/dcf`, `/earnings`, `/review`, `/switch`, `/portfolio`, `/rerun` |
| **Frameworks** (`frameworks/`) | The rules the engine and agents follow. Read `frameworks/investing_framework.md` first |
| **Templates** | `profile.yaml` (your rules), `settings.yaml` (your contact, folders), `portfolio/holdings.yaml`, `companies/_TEMPLATE/` |
| **Demo** | `companies/GOOGL`: research inputs, quality, model, thesis tests, ready to run |

## 2. Install (macOS, Linux or Windows with WSL)

1. **Tools**
   - [uv](https://docs.astral.sh/uv/) (Python manager): macOS `brew install uv`, or `curl -LsSf https://astral.sh/uv/install.sh | sh`.
   - git and (optional) [GitHub CLI](https://cli.github.com) `gh`.
   - [OpenCode](https://opencode.ai) for the AI agents: `brew install opencode` or see the website.
2. **Get the kit:** on GitHub press **Use this template → Create a new repository** (make it **private**: it will hold
   your portfolio), then `git clone <your repo>` and `cd` into it.
3. **Install and test the engine**
   ```
   uv sync
   uv run pytest -q            # all tests should pass
   ```
4. **Your settings:** open `settings.yaml` and set `sec_user_agent` to your own name and e-mail (the SEC requires a
   contact on every request). Optionally set `local_notes_dir` to a folder with your notes per company.
5. **Your rules:** edit `profile.yaml` (base currency, return target, sleeves, sizing, tax notes).
6. **First dashboard (the demo):**
   ```
   uv run expanse run GOOGL         # independent engine model
   uv run expanse unified GOOGL     # your-structure 30-year DCF + CIO view
   uv run expanse quality GOOGL
   uv run expanse ui                # then open ui/index.html
   ```
   Keep it always on with live buttons: `uv run expanse ui --serve` and open http://127.0.0.1:8765.
   (`--install-service` makes it start at login on macOS.)

## 3. Connect the AI agents

1. Start OpenCode **inside the kit folder** (`opencode`). It loads `AGENTS.md`, the agents, skills and commands.
2. Connect a model provider in OpenCode (`/connect`; most major model providers work). Agents follow the rules in
   `AGENTS.md`; valuations always come from the engine, never from the model's head.
3. Check: `opencode debug agents` lists cio, analyst, modeler, red-team, bull-advocate, monitor.

## 4. Your first company

```
/dd ACME                      # replace ACME with a ticker; add notes after it if you like
```
What happens (about 45–75 minutes per company, run in parallel for several):
1. The engine registers the name, downloads the latest SEC filings and 10 years of fundamentals.
2. The analyst writes the research and the quality score; the red team and bull advocate write independent cases.
3. The modeler builds the inputs (every number with a source), runs the engine and your-structure DCF.
4. Red team and bull advocate audit the model from both sides; the CIO rules on each point.
5. You get a report with the value, returns, buy-below price, thesis tests and a verdict. Nothing changes your
   portfolio until you decide.

Then:
- After each quarterly report: `/earnings ACME Q4-2026` (drop the letter / transcript in your notes folder first).
- Quarterly: `/review` (rankings, exposures, who gets the next euro).
- Model only: `/dcf ACME use 9% WACC` · Should I switch? `/switch HOLDING CANDIDATE`.

**Non-US companies** (no SEC filings): export 10 years of statements from TIKR / Koyfin / Fiscal.ai and run
`uv run expanse fundamentals ACME --export file.csv --provider tikr --currency SEK`, or drop screenshots into
`companies/ACME/screenshots/` and run `uv run expanse screenshot ACME --provider fiscal --currency SEK` (macOS OCR:
build it once with `swiftc -O tools/ocr.swift -o tools/ocr`).

**Your own spreadsheet DCF:** the engine can read Google-Sheets DCF tabs in the standard or serial layout
(`uv run expanse gsheet`, configured in `research/gsheet/config.yaml`; see `src/expanse/gsheet.py` for the layout). Without
a sheet, the modeler builds the inputs in the same structure (`standard_expanse.yaml`) and labels them Expanse-built.

## 5. Your portfolio

- Edit `portfolio/holdings.yaml` (weights as fractions; `sleeve: core | satellite | speculative`), or use the dashboard
  page **Edit holdings** (paste a list like `ACME 6%` or a broker screenshot).
- Record every decision in `portfolio/journal.md` with the probabilities you believed at the time.
- `uv run expanse portfolio` / `uv run expanse rank` for exposures, flags and forced rankings.

## 6. Costs and time

| Item | Typical |
|---|---|
| Engine, dashboard, data (SEC, Yahoo) | free |
| AI usage per full `/dd` | roughly a few US$ with a frontier model (depends on provider and model; agents stay within ~25 tool calls per phase) |
| `/earnings` per company | a fraction of a `/dd` |

## 7. Known issues and tips

- **SEC 403 / blocked:** set your real contact in `settings.yaml` → `sec_user_agent`.
- **Non-US prices:** add the Yahoo symbol, e.g. `uv run expanse new ACME --symbol ACME.ST`.
- **Agents not visible:** restart OpenCode inside the kit folder after editing `.opencode/` or `opencode.json`.
- **Images:** the agents cannot read images directly; use `expanse ocr` / `expanse screenshot` (macOS) or provide CSV.
- **Excel downloads in the dashboard** need `expanse ui --serve` (browsers block local file links).
- Keep your repository **private** once it contains your portfolio and research.

## 8. Updating the kit

New versions are announced on the Navigator page. To update: add the kit repo as a remote once
(`git remote add kit <kit url>`), then `git fetch kit && git merge kit/main`. Your `companies/`, `portfolio/`,
`profile.yaml` and `settings.yaml` are yours: if a merge touches them, keep your version.

---
Licence: personal use only, no redistribution (`LICENSE.md`). Questions: the Expanse Navigator page on Substack.
