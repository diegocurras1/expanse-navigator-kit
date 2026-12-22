# Expanse Navigator — Investing Framework

*your investing framework as the system applies it, in one readable reference. Version 2026-12-14 (Optionality sleeve renamed Speculative and breakout renamed Multibagger, 2026-12-14; financial companies valued on equity cash flow with fitted formulas (bank, broker, holdco DE, NAV compounding); broker model, returns block, speculative lens).*

> **What this document is.** A plain-language summary of every rule, method and threshold the system uses.
> It does not replace the detailed rule files: each section names its source (e.g. `profile.yaml`,
> `frameworks/quality.md`). If this summary and a rule file ever disagree, the rule file wins, and fix the gap in the rule file.

**Contents**
1. [Purpose and objectives](#1-purpose-and-objectives)
2. [How decisions are weighted](#2-how-decisions-are-weighted)
3. [Business quality: the 9-factor framework](#3-business-quality-the-9-factor-framework)
4. [Valuation: three views of the same company](#4-valuation-three-views-of-the-same-company)
5. [Speculative sleeve: a different way to judge new-market creators](#5-speculative-sleeve-a-different-way-to-judge-new-market-creators)
6. [Portfolio construction](#6-portfolio-construction)
7. [When and how to act](#7-when-and-how-to-act)
8. [Research process and evidence standards](#8-research-process-and-evidence-standards)
9. [Risk management](#9-risk-management)
11. [Glossary](#11-glossary)
- [Appendix B: where each rule lives](#appendix-b-where-each-rule-lives)

---

## 1. Purpose and objectives
*Source: `profile.yaml` (investor, objectives), `AGENTS.md` (role).*

- **Who:** an individual, long-only investor (set yours in `profile.yaml`: residence, base currency, vehicles).
- **Return target:** about **15% a year or more over 5 years**, with a 10-year view as the sanity check. Benchmarks: **S&P 500** and **Nasdaq-100**, both in EUR.
- **What matters most:** long-run IRR and per-share value compounding. Sleeve sizes and exposure limits are flexible
  whenever bending them raises expected IRR without adding an uncompensated risk of permanent loss.
- **Behaviour:** the portfolio must be **holdable through drawdowns and underperformance**. A slightly lower theoretical
  return is an acceptable price for that. Avoid hype, narrative and overpaying.
- **Preferences:**
  - secular tailwinds and durable demand;
  - high returns on capital;
  - strong management and capital allocation;
  - evidence-based optionality;
  - diversification by **risk driver, geography and end market**, not just sector;
  - limited dependence on AI and on the US. These two are **measured, not capped**.
- **Role of the system:** an independent, evidence-based CIO and analyst. It keeps four judgements separate: **business
  quality, expected return, confidence and portfolio fit**. It disagrees when the evidence says so. It is research
  support, not personal financial advice. **You decides.**

## 2. How decisions are weighted
*Source: `profile.yaml` (decision_weighting, rule types), `AGENTS.md`.*

- **Primary:** the **quality framework** (§3) and the **DCF framework** (§4). They decide.
- **Supporting:** the **speculative-sleeve rules** (§5) and the **portfolio guidance** (§6–7). They shape how the
  primary judgements become positions.
- **Three types of rule:**

| Type | Meaning | Examples |
|---|---|---|
| **hard** | The system blocks or rejects the action | speculative adds only through the add test / no valuation trims in speculative; one risk = one modelling channel; evidence required for every quality score |
| **guidance** | Flagged; can be overridden with a written reason | sizing references, same-driver overlap, act only at earnings |
| **report** | Measured and shown, never limited | AI-hardware, Nordic, US, Mag-7, geography, country and currency exposure |

- **The engine does the maths.** Valuations, returns, probabilities, quality scores and rankings come only from the
  engine. Agents choose and justify the inputs, and every input carries a source, a date and a type (reported /
  adjusted / consensus / assumption / calc).

## 3. Business quality: the 9-factor framework
*Source: `frameworks/quality.md`. Rule: **quality describes the business, never the stock**; price, valuation and fit never enter it.*

Each factor is scored **1–5**, half points allowed. Every score needs **evidence**: at least one tagged item, plus one
line on why it isn't a point higher and why it isn't a point lower. A score without evidence is rejected.

| # | Factor | 5 looks like | 1 looks like |
|---|---|---|---|
| 1 | **Growth & runway** | 10+ years of reinvestment at high incremental returns; realistic SOM several times current revenue | mature or shrinking, little to reinvest |
| 2 | **Durability** | mission-critical, recurring or consumable demand; held up in 2008 / 2020; AI neutral or a tailwind | fragile, discretionary or being displaced |
| 3 | **Moat** (one sentence, plus a trend) | clear, measurable, widening advantage | none, a commodity |
| 4 | **Margins & FCF** | high and rising margins, FCF/NOPAT ≥ 90% after SBC, capital-light | losses or persistent cash burn |
| 5 | **Economic spread** | incremental returns above WACC + 15 points for 5+ years | returns below the cost of capital |
| 6 | **Dependencies** (5 = low) | no customer above 5%, diversified suppliers and geographies | existential dependency (one customer, regulator or fab) |
| 7 | **Capital allocation** | documented high returns on reinvested capital, disciplined M&A, buybacks only below value | value destruction |
| 8 | **Governance** | owner-operator, dilution ≤ 1% a year, clean accounts, succession plan | serious governance or accounting red flags |
| 9 | **Balance sheet** | net cash or net debt below 1× EBITDA, no refinancing pressure | distressed or constant capital raises |

**From factor scores to Q (0–100).** The average factor score is mapped to Q:

| Average factor score | 1 | 2 | 3 | 3.5 | 4 | 4.5 | 5 |
|---|---|---|---|---|---|---|---|
| Q | 0 | 25 | 55 | 70 | 80 | 90 | 100 |

The scale is **relative to quality compounders**: a solid all-round business scores about 70, and a proven compounder 80–88.

**Rules that keep the score fair:**
- **Investment-phase rule.** When growth capex exceeds about 1.5× maintenance capex (a ramp phase), score Margins &
  FCF on owner cash **before growth capex**, and score Economic spread on the **mature assets** plus evidence-based
  returns on the new capacity.
- **Penalise a weakness once.** A cash gap caused by expansion belongs in the DCF, not again in two quality factors.
- **Judge conversion over a full cycle** (a 3–5-year average), not on one weak year. Don't penalise working capital
  that funds organic growth when its returns are high. Acquisition spend is reinvestment, judged under Spread and
  Capital allocation, not counted as poor cash conversion.
- **Serial acquirers and Acme-type businesses.** ROIC including all goodwill understates them. Score on the best
  supported of these three, and state all three:
  - the full cohort return (first-year yield plus the organic growth that follows);
  - the return on tangible capital;
  - long-run per-share owner-earnings growth.
- **Lenders and brokers:** judge capital ratios, funding mix and deposit dependence instead of net debt / EBITDA.

## 4. Valuation: three views of the same company
*Source: `frameworks/dcf.md` §0 (unified DCF) and §1–8 (engine), `frameworks/conventions.md`, `frameworks/calibration.md`.*

Each company is valued three ways and the results are always shown side by side. **Since 2026-12-22 the decision number is
the blend of the three** (ruled 2026-12-22):

### 4.0 The decision blend
- **Weights:** your model 40% + CIO view 40% + independent engine 20%. Financials with one fitted model: 80/20. No CIO
  proposals: the CIO view equals your model, so its weight goes to You. A missing view drops out.
- **Confidence:** a view with low confidence gets half weight. A view whose Base case needs revenue growth above the 90th
  percentile of what peers of that size achieved (the outside view) counts one confidence level lower.
- **Exclusions and down-weights:** a view is removed (or, with `factor: 0.5`, given part of its weight) only with a written, dated
  ruling (`exclude_views:`), shown on the company and the table. In force: ACME engine at half weight (thin data) until the FY26 results (the user 2026-12-22).
- **Uses:** ranking (blended 5y + 0.1 × (Q − 80)), verdicts (Review under 10%, Add at or below the buy price), next euro, the
  switch rule (≥ 3-pt gap on the blend and a thesis-break signal) and the **buy price** (the price at which the blend returns 15%).
- **Why:** averaging independent forecasts beats any single one on average; the confidence rule stops a weak or stretched view
  from dominating; the views are never hidden, so disagreement stays visible.
- Speculative names are unchanged: the scenario playbook decides.

### 4.1 Your model ("unified DCF"; 40% of the blend)
- **Structure: your own Google-Sheet DCFs**, read by the system and reproduced exactly; a tab that doesn't
  reproduce is rejected.
  - **Standard (30 years):** revenue grows by your growth cases; the operating margin moves linearly from the starting
    margin to your year-30 target; NOPAT plus D&A minus capex minus working capital gives free cash flow; a Gordon
    terminal value; the WACC is built by CAPM.
  - **Serial (40 years)** for Acme-style serial acquirers: NOPAT grows by reinvestment rate × ROIC, and
    the WACC eases slightly after year 5.
- **What is updated (facts only):**
  - price, diluted shares, debt, cash, other claims (minorities at market, earn-outs, holdbacks) and FX;
  - WACC weights at today's market values;
  - the **actual base year** (2026: nine months reported plus a Q4 estimate, replaced at year-end results), so your
    growth compounds from the real base;
  - the **starting margin**, set to the latest reported margin on your sheet's own definition with one-offs removed.
    Your year-30 target and your case spread are kept.
- **What stays yours:** growth and margin cases, year-30 targets, the capex / D&A / working-capital paths, and the WACC
  inputs (risk-free rate, beta, market return).
- **Overrides vs proposals vs contrast:**
  - **Override:** a change to your input, made only for a clear sheet mistake or stale fact, with a reason and a ruling.
  - **Proposal:** a change the CIO recommends, measured and shown in the CIO view, **not applied to your model** until you ask for it in a session (then applied at once, with a journal line). At most 5 per name, each ≥ 0.5pt on the 5y.
  - **Contrast:** Expanse evidence that differs from your input, measured for information and never proposed.
- **Scenarios:** your cases weighted **25 / 50 / 25** around the case your sheet **selects** (usually Base: Conservative /
  Base / Optimistic), with growth and margin moving together; beyond the edge the end case takes the weight (EXMP selects
  Highly Conservative: HC 75 / C 25). A CIO proposal that re-anchors a path is centred on that path, so the selection is not
  counted twice (the user 2026-12-22). A Monte Carlo over case positions gives P(5y > 15%).
- **Serial acquirers:** **70% main / 30% cross-check.** The ACME family uses serial as main; the Nordic compounders,
  Acme, Acme and Acme use standard as main with serial as the cross-check. A gap above 25% between the two is flagged.
- **Names without a tab in your sheets** get a model built by Expanse in your structure, using your conventions. It is
  labelled Expanse-built until you add or review a tab.
- **Financial companies (2026-12-15): one decision model each, with a formula fitted to the business** (no "your model
  vs CIO view"; alternatives are measured contrast; every model shows its method label). Debt, deposits, client balances
  and holdings are raw material for these businesses, not financing, so they are valued on **equity cash flow at the cost of
  equity** (CAPM: rf + beta × (market − rf)), not FCF at a WACC:
  - **Bank, `bank_distributable`:** net income (after funding cost, credit losses, tax and stock pay) less the equity
    needed as risk-weighted assets grow at the CET1 target; terminal value on a normalised ROE (Gordon on equity). A
    residual-income version must give the same value; the report shows P/B against ROE and the ROE the price implies.
    Competition shows as a fade of the credit yield and fees; credit risk only in cost of risk.
  - **Broker, `broker_owner_earnings`:** fully taxed net income less the regulatory capital consumed by balance
    growth (a multiple of the requirement on margin-loan growth, 1% on client cash); all excess capital above the target
    buffer is value today (counted once: its interest is not also in net interest income).
  - **Alternatives manager + insurer, `holdco_de`:** distributable earnings by segment (fees, insurance spread less
    required capital, partnership distributions, carry over a cycle) after central costs and holdco tax, at the cost of
    equity; corporate debt and preferreds deducted at face in the bridge (their cost is not also in the flows); a
    structural discount for control, related-party flows and opacity shown as its own line. The NAV engine is the side
    cross-check, never averaged.
  - **Investment company, `holdco_nav_compounding`:** return = NAV-per-share growth (each holding's value
    grows with its earnings at a constant multiple, plus dividends received, less holding costs, interest, tax leakage and
    the dividend paid) + dividends + the change in the discount; value today = NAV × (1 − assumed discount).
  - **Cost of equity in other currencies (rule A, the user 2026-12-18):** local 10-year government yield + the same equity risk
    premium (6%) as every other name, beta unchanged. Applied as overrides on every EUR, GBP and SEK name (2026-12-18 yields: Bund 3.23%,
    gilt 4.93%, SGB 2.93%). **JPY (CIO on your delegation, 2026-12-18):** the same rule, 10y JGB (2.701% on 2026-12-17, MoF)
    + 6% ERP; first name ACME. USD names keep rf 4% / market 10%; TWD names are built in USD; MXN has its own item.
- **Value bridge:** every report walks from your sheet's value to today's value one fact at a time (FX, share count,
  debt, cash, claims), then the roll-forward, starting margin, overrides and scenario weighting.
- **Engine vs unified gap (2026-12-21):** every unified report splits the gap to the Expanse engine into the discount rate,
  the exit method (the engine's pure DCF with no blend with today's multiple is shown next to its central case) and the
  business itself. Only the last is a real disagreement about the company.
- **Base rates (outside view, 2026-12-21):** for the growth each model assumes and the growth the price implies, the share
  of similar US companies (size and trailing growth) that actually achieved it over 5 and 10 years (SEC data from 2009,
  `expanse baserates T`). Common / plausible / demanding / rare. Evidence for the debate, never an input.

### 4.2 CIO view (40% of the blend)
Your model with **every proposal applied together**. Where two proposals are alternatives for the same issue, only the
preferred one is applied, so nothing is counted twice. "=" means there are no proposals and the view equals your model;
the DCF tab then says why ("CIO audit <date>: no change proposed — …" or "every proposal decided"). Every name was
audited for the unified model on 2026-12-10; older engine-only rulings (exit premiums, history weight) do not carry over.

### 4.3 Expanse engine: the independent cross-check (20% of the blend)
- **30 explicit years:** anchors at years 1, 5, 10 and 15. Years 16–30 fade growth to the terminal rate and reinvest at
  the terminal return on capital. Terminal value from year 31.
- **Owner free cash flow:** NOPAT + D&A − maintenance capex − growth capex − acquisitions − Δworking capital −
  SBC − variant reinvestment. SBC is always a cost, never also dilution. Rule (b) (2026-12-16): recurring SBC fades to
  a mature-peer level by year 10 (~5–6% of revenue for software/hardware hybrids); one-off price-hurdle awards are
  costed only when their hurdle is near the price (`frameworks/dcf.md` §1).
- **Three cases:**
  - **strict DCF:** the floor;
  - **central:** the exit multiple blends the DCF-justified multiple 50/50 with today's market multiple, plus
    evidence-based premiums that fade over time;
  - **multiple holds:** the upper sensitivity.
- **Calibrated discount-rate bands:** USD 7.5–9.5% (8.0% average); EUR / SEK 7.0–8.5% (7.25% average); GBP 7.5–8.5%;
  CAD 7.25–8.5%. The discount rate is **never** used to express a view on a company.
- **Terminal growth** 2.0–2.5% (3.0% for proven compounders). Terminal margins above the historical peak need a written justification.
- **Business-model variants** handle special cases: credit-book lenders (EXMP), serial acquirers, Acme-type, retail
  roll-outs (ACME), brokers (ACME), holdcos (ACME) and private or pre-IPO companies (EXMP, ANT).

### 4.4 Returns and prices (every view)
Every view (your model, CIO view, engine) shows the same **returns block** in its DCF tab and report: per scenario and
weighted, value per share, upside, 5-year, 10-year and long-run return per year, and the price for 15%.

| Output | Meaning |
|---|---|
| **5-year return (EUR)** | IRR of buying at today's price, receiving the per-share cash flows, and exiting at model value in year 5; probability-weighted |
| **10-year return (EUR)** | the same with the exit in year 10 |
| **Long-run return** | the flat discount rate at which the probability-weighted value equals today's price: the yearly return from buying today, holding forever and receiving exactly the model's cash flows (no price convergence, no exit assumption) |
| **Value / upside** | probability-weighted value per share and its gap to the price |
| **Buy below (15%)** | the price at which the 5-year return equals 15% |
| **Beat 15% (P(5y > 15%))** | share of Monte Carlo draws beating the hurdle |
| **Confidence** | high / medium / low: the analyst's rating, capped by the engine (private company → low; wide dispersion → medium at most) |

**One risk, one channel.** Every named risk is applied in exactly one place: growth, margin, exit multiple, discount
rate or probability. Applying it twice is rejected.

## 5. Speculative sleeve: a different way to judge new-market creators
*Source: `profile.yaml` (sleeves.speculative), `src/expanse/outcomes.py`, your rulings 2026-12-07/08.*

- **Who:** companies whose value depends on a possible multibagger outcome in a new market. The list is your and is never auto-assigned.
- **Decision model: the outcome tree.** Four 10-year outcomes (**multibagger, success, muddle, failure**), each with its
  own revenue, margin, exit multiple, dilution, net cash and probability, and each backed by evidence. Outputs:
  - **probability-weighted 10-year return** (EUR);
  - **multibagger payoff:** a multiple of today's price;
  - **P(loss > 50%)**;
  - **the multibagger probability the price needs** for 15% a year, and for break-even.
- **Speculative lens** (2026-12-10), shown instead of the DCF columns in the holdings table, on the dashboard, the
  Speculative page and each company page:
  1. **growth the price needs vs growth delivered:** the 10-year revenue growth per year that today's price requires to
     break even and to return 15% a year (at the success case's margin, multiple and dilution), next to the latest
     reported growth. Delivery above the need means the market is not asking for a miracle;
  2. **multibagger odds, ours vs needed** (to break even);
  3. **asymmetry:** multibagger payoff (× today's price) vs the failure loss;
  4. **must-be-true progress:** conditions already seen in reported numbers vs still to prove;
  5. **thesis health** and its direction since the last run.
  These do not reward momentum: a rising price raises the growth the price needs.
- **The four futures, in plain words:** Failure ("it doesn't work", most of it is lost), Muddle ("survives, doesn't
  thrive"), Success ("works as planned") and **Multibagger** ("becomes the leader and the stock multiplies"). The
  Multibagger label always carries its payoff (e.g. "Multibagger 3.2x").
- **Probabilities come from the evidence** (You 2026-12-14). The multibagger starts at 10–15%. It may carry more
  weight when the trend and potential support it (growth accelerating, must-be-true items turning into seen items,
  thesis health improving). Anything outside 10–15% needs a written `multibagger_probability_justification`, and so
  does anything above 30%.
- **Richer branches (2026-12-14, optional):** `segments` (business lines with their own margin and multiple, e.g. a
  cyclical rental line next to a durable owned-infrastructure line), `margin_build` (costs as a share of revenue, tax
  and reinvestment, building the owner margin, e.g. compute cost for a model developer) and `options` (independent
  add-ons such as a new test awaiting a clinical readout, shown with and without). The four-branch maths is unchanged.
- **Judged as a basket:** the sleeve's return, P(basket ≥ 15%), P(basket loses > 50%), and how many multibaggers it needs.
- **Ranking within the sleeve:** evidence strength 40%, thesis health 30%, payoff 30%. The DCF is shown for reference only.
- **Playbook model (2026-12-14, `frameworks/speculative_playbook.md`, engine `src/expanse/playbook.py`).** When a name has
  `companies/<T>/speculative.yaml` it is valued on **five scenarios in 2036** (severe bear, bear, base, optimistic,
  multibagger; "Multibagger" only if it pays ≥ 3x) under **three lenses** with the same inputs:
  - **evidence** (decision lens for adds): name-specific weights that **start near the reference 10/25/40/20/5**, each
    deviation justified in one sentence; optimistic / multibagger exits up to 22x;
  - **conviction** (sizing): your believer weights, **default 10/15/30/30/15**, exits up to 30x only for outcomes still
    growing ≥ 15% in 2036; every setting above the evidence one is tied to a dated milestone and **reverts if the milestone
    is missed**;
  - **reference** 10/25/40/20/5 (sensitivity only).
  Mandatory outputs: 2031 checkpoints, price-implied 2036 revenue (break-even / 10% / 15%), the right-tail weight the price
  needs for 1.0x / 2.0x / 15%, plausibility (2036 value vs the largest company today, market share, revenue per unit),
  falsification tests for the next two quarters and 2–4 thesis-break triggers. The four-branch tree above stays for names
  without a playbook file.
- **Membership** (all five): market-creation thesis; evidence (≥ 30% growth at scale, NRR ≥ 115% or volume ≥ 25%, or a
  passed milestone); an outcome range a DCF cannot bound; exceptional leadership or platform; survivability to the next
  two milestones. **One sleeve per holding.** **Graduation** to the standard DCF: owner FCF positive four quarters, base
  case central two reviews running, about three years listed.
- **Hard rules** (they protect the right tail):
  - buy in steps (two or three tranches), ideally after 30%+ drawdowns;
  - **adds (fresh money) only if the add test passes:** (a) evidence expected multiple > 1.0x, (b) first on asymmetry in
    the sleeve, (c) milestones due so far met; never to the name with the lowest evidence expected multiple;
  - **averaging down is not automatic:** only when the thesis and milestones are intact and the add test passes
    (changed from "no averaging down", You 2026-12-14);
  - **no valuation trims** (review, not trim, if a name grows above the largest core weights);
  - **exit only on a thesis break**;
  - **never a funding source** unless the thesis has broken.
- **Sizing:** soft sleeve target ~10% (may run above while names prove themselves; then new money is selective); entries
  typically 1–2% per name, staged; no per-name cap; size follows the conviction lens. Never flagged.
- **Reporting:** the sleeve is reported **separately** from the core + satellite return; a blended figure is shown for information only.

## 6. Portfolio construction
*Source: `profile.yaml` (sizing, sleeve_rule, portfolio_guidance, exposure_reporting), `src/expanse/sleeves.py`, `portfolio.py`, `analytics.py`.*

### 6.1 Sleeves
| Sleeve | Rule-based suggestion |
|---|---|
| **Core** | Q ≥ 75, durability ≥ 3.5, balance sheet ≥ 4, no factor below 2.5, confidence not low |
| **Satellite** | not core, Q ≥ 55, proven business model |
| **Near-core satellite** | Q ≥ 70 with high growth (5-year revenue CAGR ≥ 15%) or optionality evidence |
| **Speculative** | your list (§5) |

The system **suggests**, but **your label wins**. A mismatch is shown as "rule suggests …" so it is visible, not enforced.

### 6.2 Sizing references (guidance, not limits)
| Type | Initial position | Can grow beyond it? | Alert |
|---|---|---|---|
| Core | up to 7% | yes, when it proves itself on earnings, market expectations, outlook and optionality | 10% (Q < 80) or 12% (Q ≥ 80) |
| Near-core satellite | up to 7% | yes, more carefully | 9% |
| Other satellite | about 5% | — | 6%; first in line as a funding source |
| Speculative | soft mental model | deliberate exceptions | none |

There is **no global position maximum**. A position below 1% is flagged as too small to matter. An alert prompts a
review at the next earnings or quarterly review, never an automatic trim. Next-euro money can go to a name until its
alert level.

### 6.3 Ranking and capital flows
- **Forced ranking, no ties:** score = **the blended 5-year return (in points) + 0.1 × (Q − 80)** (§4.0, since 2026-12-22). Ties are broken by
  P(>15%), then quality, then ticker. Speculative is ranked separately (§5).
- **Next euro:** the highest-ranked names that clear the 15% hurdle, have an intact thesis, and are below their sizing alert.
- **Funding order:** plain satellites first (lowest-ranked first), then near-core satellites, then core. **Never speculative.**
- **Cash is deployable.** The system names the next-euro recipient. If nothing clears the hurdle it says so, and cash is not forced into weak ideas.
- **Same-driver overlap:** avoid two names on the same economic driver unless it is marked as deliberate.

### 6.4 Exposures (reported, never capped)
AI hardware, Nordic, US listing and revenue, Mag-7, revenue geography, country of origin, revenue currency, sector
group and sector, economic driver, serial acquirers, rate sensitivity, China look-through; plus concentration (top 5,
top 10, effective number of names).

### 6.5 Weights between snapshots
Your weights are a dated **snapshot** (holdings.yaml, edited in the dashboard). Between snapshots they **drift with
prices** in EUR, and every page uses the drifted weights. **Performance** is computed buy-and-hold between snapshots
and chained across them, so trades don't distort it.

## 7. When and how to act
*Source: `profile.yaml` (act_only_at, switch_rule), `AGENTS.md` (decision rules), `src/expanse/monitor_spec.py`.*

- **Act only at earnings or quarterly reviews**, not on headlines. News is for information; the **Explain** button
  records what an item means for the thesis but changes nothing.
- **Event checks (`/event`)** between earnings: one researched brief per news item (`research/events/`), one modelling channel per
  name, measured in memory (and across holdings when more than one is exposed). Outcome: nothing, a measured contrast item for
  You, or a flag when a thesis-break line is hit. Never a trade by itself.
- **Switch rule:** replace a holding only if the expected-return gap is **at least 3 points a year and** a pre-written
  thesis-break test for that holding has failed.
- **Thesis-break tests (monitors):** each name carries tests written in advance by the red team ("the thesis is wrong
  if X by date Y"). Status rules:

| Status | Meaning |
|---|---|
| **Break signal** | the test is due; the reading is the same kind of number as the test; it is strictly past the break line; every required reading failed (e.g. two quarters in a row). Confirmed by You at the earnings review before anything changes |
| **Watch** | early warning: past the line before the test date, one of two required quarters, exactly on the line, or within a third of the gap |
| **Neutral** | between the support and break lines |
| **On track** | at or better than the support line |
| **Not comparable** | a different kind of number (e.g. a quarter against a full-year test); never a break |
| **Not measured** | no reading yet; the earnings review fills it |

- **Earnings review:** the monitor agent fills the readings, updates facts, reruns the models, and writes the five-category change log plus an act / no-act note.
- **Change log, five categories:** new facts · price moves · modelling corrections · changed assumptions · unchanged assumptions.
- **Decision journal:** every decision is recorded with the probabilities stated at the time.
- **Rebalancing:** **no calendar rebalance.** Money moves only at earnings and quarterly reviews, through the next-euro
  and funding-order rules. A sizing alert prompts a review, never an automatic trim, and speculative is never trimmed on valuation.

**How a decision is shown (2026-12-21).** Every researched name carries a short verdict (`companies/<T>/verdict.yaml`): a status
(buy zone, waiting on a gate, good business at the wrong price, speculative, pass, broken; held names hold / add / trim), one action
line, the business in three lines, three reasons to own it and three reasons not yet, what the price implies and the next dated gate.
The watchlist and the company Summary tab show it with ONE decision number: the decision blend (§4.0), and for speculative
names the scenario model's expected multiple. The buy-below price is the price at which the blend returns 15%. The ranking uses
the same blend. Held names without a verdict keep the
older Overview until the next /refresh or /earnings writes one.

## 8. Research process and evidence standards
*Source: `AGENTS.md`, `.opencode/command/dd.md`, `frameworks/analysis_template.md`.*

- **Full due diligence:**
  1. analyst research (business, results, strict TAM / SAM / SOM, growth drivers, moat, optionality, management);
  2. quality scoring;
  3. an independent **red team** (bear case) and **bull advocate**, each auditing the model for double-counted risk
     or excess conservatism;
  4. the model;
  5. **rulings** that settle each disagreement;
  6. monitors, a thesis entry and a report.
- **Source order:**
  1. filings (10-K / 10-Q / 20-F / annual reports);
  2. letters, results presentations, earnings calls and investor-relations material. Every DD reads the **latest call plus
     the 3 before it** (and an investor day from the last 2 years): `expanse transcripts` takes them from your notes folder
     folders first, then Motley Fool, then the company's IR site where one is set in settings.yaml (the file is saved into notes folder). The analyst writes one ≤ 500-word call digest; the other agents read the digest;
  3. your TIKR / Koyfin / Fiscal.ai exports;
  4. reputable third parties.
  your own notes are checklists, never inputs.
- **Evidence standards:**
  - never fabricate figures, quotations, probabilities or citations;
  - tag unverified items;
  - use exact dates and flag stale figures;
  - cite every number to file and line.
- **Analysis template:** lead with the verdict (action, size, buy zone, sleeve), then business, market, growth,
  optionality, management, risks with falsification tests, the reverse DCF, scenarios and debate, DCF outputs,
  quality, and portfolio fit.
- **Optionality in research:** options are classified as embedded (proven), emerging (visible, not yet monetised) or
  speculative. Only embedded options enter the base case.

## 9. Risk management
- **Permanent loss over volatility:** downside is judged through the bear and failure branches, P(loss > 50%) for
  speculative names, the strict DCF floor, and the balance-sheet factor.
- **Holdability:** sizing references and a diversified spread of risk drivers matter more than fixed caps.
- **Portfolio stress tests** (in-memory, never written into models): AI capex pause, USD −10%, recession with
  de-rating, a LatAm shock, rates +1 point, and AI disruption (permanent moat erosion: growth and margin cut by an
  exposure tier per name, phased in over 5 years; serial acquirers take it as organic growth; downside only; tiers in
  `portfolio/ai_exposure.yaml`), plus a **Combined** case (recession + AI capex pause + USD −10% in one pass: shocks on the
  same input add; rates +1 is left out because the recession already carries +0.75 pt). Each shows the value move by sleeve
  and by name. **Stressed blend (2026-12-22):** every scenario also runs on the CIO view and the independent engine, and
  each name's three stressed 5y returns are blended with its decision-blend weights; that is the stress headline (the
  decision number), with your model beside it. Value moves are on your model. Shocks are applied after every
  accepted path ruling, so a re-anchored growth path cannot cancel them.
- **Concentration** is reported through the top-5 and top-10 weights and the effective number of names.
- **Confidence caps:** private names start at low confidence; wide model dispersion caps confidence at medium;
  governance events (e.g. a material weakness) lower governance and confidence.
- **Single-channel risk** (§4.4) keeps a risk from being penalised twice, so the bear case reflects reality instead of
  stacked haircuts.

## 11. Glossary
| Term | Meaning |
|---|---|
| Your model / unified DCF | Your Google-Sheet DCF with today's facts; 40% of the decision blend |
| Decision blend | You 40 / CIO 40 / Engine 20, confidence-weighted; decides ranking, verdicts, buy price (since 2026-12-22) |
| CIO view | your model with every CIO proposal applied together; 40% of the decision blend |
| Engine | the independent 30-year Expanse DCF; the cross-check, 20% of the decision blend |
| 5y return | expected annual EUR return over 5 years, buying today and exiting at model value, probability-weighted 25/50/25 |
| Long-run return | the discount rate at which value equals today's price |
| Buy below (15%) | the price at which the 5-year return equals 15% (the decision buy price uses the blend) |
| Q | quality score 0–100 from the 9 factors |
| Confidence | how far the model can be trusted (data, distance of value in time, unobservable drivers) |
| Sleeve | core / satellite / speculative; the system suggests, your label wins |
| Near core | satellite close to core; 7% initial reference |
| Outcome tree | the decision model for speculative names: 4 outcomes over 10 years |
| Proposal / Contrast / Override | recommended change awaiting you / evidence measured but not proposed / applied fix with a ruling |
| Thesis-break test (monitor) | a pre-written falsification test with support and break lines and a due date |
| Snapshot vs drifted weight | weights you last entered vs what prices did to them since |
| Switch rule | replace only with a ≥ 3-point gap AND a broken thesis test |
| Next euro / funding order | who gets new money / who gives it up first |

---

## Appendix B: where each rule lives
| Topic | File |
|---|---|
| Investor profile, sleeves, sizing, guidance, exposures | `profile.yaml` |
| Quality factors and scoring | `frameworks/quality.md` |
| Unified DCF and engine DCF | `frameworks/dcf.md` |
| Modelling conventions (WACC bands, terminal value, premiums, fades) | `frameworks/conventions.md` |
| Calibration evidence | `frameworks/calibration.md` |
| Analysis report template | `frameworks/analysis_template.md` |
| Agent rules, research discipline, decision rules | `AGENTS.md` |
| Speculative outcome tree | `src/expanse/outcomes.py`, `companies/<T>/outcomes.yaml` |
| Thesis-break test statuses | `src/expanse/monitor_spec.py`, `companies/<T>/monitors.yaml` |
| Holdings, snapshots, journal | `portfolio/holdings.yaml`, `portfolio/history/`, `portfolio/journal.md` |
