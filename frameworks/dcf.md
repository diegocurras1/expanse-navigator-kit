# DCF Framework

> **Since 2026-12-02 the unified DCF (§0) is your model of record; since 2026-12-22 decisions use the blend of the
> unified DCF, the CIO view and the engine (§0, "decision blend").** Sections 1–8 describe the Expanse engine, which is kept as the cross-check column and as the fallback for
> companies without a tab in your workbooks.

## 0. Unified DCF (your model) and the decision blend

> **Decision blend (the user, 2026-12-22).** The decision return for core and satellite names is a confidence-weighted blend
> of the three views, kept visible side by side: **You (unified DCF) 40% + CIO view 40% + Expanse engine 20%**
> (one fitted decision model for financials: 80/20; no CIO proposals: the CIO weight goes to You; a missing view
> drops out). A view gets **half weight** when its confidence is low; a view whose Base case needs 5-year revenue growth
> above the **90th percentile of peer base rates** counts one confidence level lower (the CIO view is exempt when its
> proposals change growth). `exclude_views:` in unified.yaml removes a view (or scales it with `factor:`) only with a dated ruling, labelled wherever
> shown. Ranking, verdicts, next euro, the switch rule and the **buy price** (the price at which the blend returns 15%,
> solved from each view's cash flows) use the blend. Settings: `profile.yaml decision_blend`; code: `src/expanse/blend.py`.
> Speculative names are unchanged (scenario playbook). The unified DCF below is still the model of record for your inputs.


**Structures (your Google-Drive workbooks, read by `uv run expanse gsheet`):**
| Structure | Mechanics | Used as main for |
|---|---|---|
| **Standard** (30-yr, some tabs 20-yr) | Rev_t = Rev_{t−1}(1+g); EBIT = Rev × margin (linear from year 1 to the year-30 target); NOPAT = EBIT(1−tax); FCF = NOPAT + D&A − capex − ΔNWC (each % of revenue; capex trims ×0.995/yr from yr 11; ΔNWC fades to 0); Gordon TV at WACC | every company except the ACME family |
| **Serial** (40-yr) | NOPAT_t = NOPAT_{t−1}(1 + RR_t × ROIC_t); FCFF = NOPAT × (1 − RR); WACC flat 5 yrs then ×0.995/yr; Gordon TV | e.g. Acme-style compounders |
Both: WACC = CAPM (rf, beta, market return) and after-tax cost of debt, weighted at market value. Equity = EV −
debt + cash − other claims. Value/share × FX to the price currency.

**Exact reproduction is a precondition.** `expanse gsheet` rebuilds every tab from its own rows and must match the
sheet's share price to <1% (all 58 tabs match to 0.0000% on 2026-12-02). A tab that does not reproduce is flagged
`ERROR` and is not used.

**What the unified model changes versus your sheet (and nothing else unless listed as an override):**
1. **Facts:** price, diluted shares, debt, cash (latest filing, same definitions as the sheet), FX to the price
   currency, and **other claims** (minorities at market, earn-outs, holdbacks, NCI puts; your chosen default
   guardrail). The WACC weights use today's price × shares.
2. **Roll-forward:** base year = the current fiscal year (9M reported + a Q4 estimate with its maths shown); year 1 =
   next year. your per-year paths shift one year earlier so each calendar year keeps the user's assumption. The serial
   WACC maturity path stays anchored to the valuation date.
3. **Scenarios:** 25 / 50 / 25 around the case the sheet **selects** (Conservative / Base / Optimistic when Base is selected),
   with growth and margin (or RR and ROIC) moving together; beyond the edge the end case takes the weight; an axis re-anchored by
   a proposal (path_base / path_tail / shift) is centred on its corrected path (the user 2026-12-22, rule (b)). The two Highly cases are tails used by the Monte Carlo (case position ~ N(0, 0.71) per axis,
   correlation 0.5, interpolated between your five cases).
4. **Serial acquirers:** main 70% / cross-check 30%. ACME family: serial main, standard cross-check. Nordic serial
   acquirers, Acme, Acme etc.: standard main, serial cross-check. Where the user has no tab for the cross-check, the
   cross-check is **your structure filled with the Expanse engine's operating forecast** (marked `expanse`), at the
   same WACC, TGR and balance sheet. A gap above 25% between the two is flagged.

**Overrides vs contrast.**
- `overrides:` change one of your judgement inputs (growth / margin / RR / ROIC cases, beta, rf, market return,
  TGR, tax, capex / D&A / NWC). They need a source, a reason and a ruling, and are listed in the report. **your
  standing instruction (2026-12-02): correct stale numbers and sheet mistakes as facts, and override a judgement input
  when it clearly does not make sense against the evidence** (e.g. SBC dropping out of costs, terminal margins far above
  any history). Every override is reported to the user. **If unsure, your input stays, and the change is proposed to the user as
  a `contrast:` item with `proposed: true`** (the CIO view; listed under "CIO proposals" in the report). It becomes an override only when he asks for it in a session.
- `contrast:` holds the Expanse evidence that disagrees with your inputs. The engine measures the value and return
  impact of each item but **does not apply it**. This is how the two models are contrasted honestly without silently
  replacing your judgement.

**Returns (reported separately):**
| Output | Definition |
|---|---|
| Upside to value | scenario-weighted value / price − 1 |
| Long-run implied return | flat discount rate at which the scenario-weighted value equals today's price |
| 5y / 10y return (EUR) | IRR of: −price, FCF/share years 1..N, + model value/share at N (EV rolled forward at the model's own WACC; debt, cash and claims constant). If price = value the return equals the WACC |
| P(5y > 15%) | Monte Carlo over case positions |
| Price for 15% / 12% | price at which the weighted 5y EUR return equals the target |
The 5y return assumes the market converges to the model's value within five years. The long-run implied return makes
no such assumption, so both are shown. **Ranking and the next euro use the 5y EUR return**, as before.

**Flags (never bypassed; explain or fix):** value after year 20 > 50%; serial capital deployed ×5 by year 20;
EV / base EBITA > 35x; ROIC above WACC in the last year; cross-check gap > 25%; hard-coded edits in the sheet (kept,
value shown with and without); stale facts (> 100 days); non-reproducing sheet.

**No tab in your sheets (approved 2026-12-02).** The main model is still your structure, filled with Expanse
inputs (`companies/<T>/standard_expanse.yaml` and/or `serial_expanse.yaml`, `main_source: expanse`): 5 cases spaced like
his, his CAPM conventions (rf 4%, market return 10% for USD; for EUR/GBP/SEK/JPY the local 10y yield + 6% ERP, rule A 2026-12-18, JPY added the same day (JGB 2.701%); beta per company, after-tax cost of debt), TGR 2–2.5%, terminal
margins not above the historical peak without evidence. So every ranked name uses the same structure and discount-rate
method. The report shows "your sheet: none" and flags the inputs as Expanse-built until the user adds a tab or reviews them.

**Commands:** `expanse gsheet <T>` → `expanse unified-init <T>` (then fill TODOs: base-year fact, other claims) →
`expanse unified <T> --dry` → `expanse unified <T>` (saves `runs/<date>_unified/{results.json, report.md, model.xlsx}`;
the workbook has live formulas in your layout) → `expanse changelog <T>`.

---
This is the investor's framework, implemented in `engine/` (`dcf.py`, `scenarios.py`, `variants.py`,
`reverse_dcf.py`). **All arithmetic is done by the engine. Agents choose and justify the
assumptions in `companies/<T>/assumptions.yaml`. They never compute valuation results by hand.**

## 1. Owner FCF
```
EBIT            = Revenue × EBIT margin                 (EBIT after TOTAL D&A)
NOPAT           = EBIT × (1 − cash tax)                 (no tax credit on losses)
Owner FCF       = NOPAT + D&A − maintenance capex − growth capex − acquisitions − ΔNWC
                  − SBC (if sbc_treatment = cash)
                  − variant reinvestment (credit-book equity, growth lease investment, regulatory capital)
Harvest FCF     = Owner FCF + growth capex + acquisitions + variant growth reinvestment
EBITA           = EBIT + acquired-intangible amortisation
```
- Always identify D&A, maintenance capex, growth capex and acquisitions separately.
- Deduct acquisitions when they are part of the growth algorithm. This is the default whenever
  `acquired_growth` > 0.
- **SBC is a real cost.** Use `sbc_treatment: cash`, which deducts SBC and leaves the share count
  flat except for explicit non-SBC issuance. Or use `sbc_treatment: dilution`, which does not deduct
  SBC and grows the share count by the SBC issuance rate. The schema enforces exactly one of these,
  so SBC can never vanish from both and can never be counted twice.
- **SBC level: recurring vs one-off (rule (b), the user 2026-12-16).** Split SBC before costing it:
  - **Recurring SBC** (time-based RSUs, options, ESPP, normal annual performance grants) is costed in full. It fades
    from today's recurring level to a **mature-peer level by year 10**, held after that: ~5–6% of revenue for
    software / hardware hybrids, ~7–9% for pure software, ~2–4% for hardware, industrials, payments and
    healthcare services. Faster fades need evidence (falling SBC per employee, a headcount plan).
    **Company floor (2026-12-16, first application):** without that evidence the mature level is no lower than ~70%
    of the company's lowest SBC/revenue year in the last eight. Repeated price-hurdle programmes (two or more waves,
    e.g. ACME 2018/2019/2024/2026, ACME 2022/2026) are recurring: add a ~1–1.5pt re-grant allowance above the peer level.
  - **One-off price-hurdle awards** (e.g. ACME XSP / CEO award, tranches vesting only at share prices far above
    today's) are **not** a recurring margin cost. Each tranche is costed once, as SBC in the year its hurdle is
    within ~25% of the price. Tranches far out of the money stay out of the base case. They come back through the
    margin if the company resets them (a re-grant counts as recurring).
  - Still one channel (cost, not also dilution). The year-1 margin stays on the GAAP evidence. Every case shifts by
    the same per-year amount, so your case spread is kept.
  - Applied to a company only when the user asks ("apply rule (b) to X"), as an `overrides:` entry. Until then it is
    measured as `contrast:`.
- **Buybacks** are a *use* of owner FCF (FCF is treated as distributable to the owner). So
  buybacks are not credited again through a falling share count. That way they only count after
  offsetting SBC issuance.

## 2. Forecast structure
> **Since 2026-12-08 the engine forecasts 30 explicit years (to year 30), terminal value from year 31.** Years 1–15 are
> driven by the anchors below. Years 16–30 are the long-run fade unless `y20` / `y30` anchors are given: total growth
> fades linearly to terminal growth (acquired growth to 0) and owner FCF follows the value-driver rule
> `NOPAT × (1 − g / RONIC)` (credit-book or new-store capital charged instead when larger, never both). The engine also
> reports a **long-run implied return** (flat rate at which the probability-weighted strict value equals the price), the
> same definition as the unified model. 5y / 10y returns keep the calibrated blended exit.

Each driver is given as **anchor values for Year 1, 5, 10 and 15**. These are the values for those
exact years, not averages. The engine interpolates linearly between anchors.
- **Phase 1 (Y1–5):** guidance, capacity, backlog, committed reinvestment.
- **Phase 2 (Y6–10):** explicit fade of growth, incremental margins, returns on new capital,
  acquisition returns, pricing and competitive advantage. The fade follows the industry's
  structure; it does not automatically converge to the market average.
- **Phase 3 (Y11–15):** mature economics. Keep only the structural advantages that can be defended
  (long runway, fragmented markets, switching costs, scale, retention, low capital intensity,
  exceptional allocators).
- **Terminal (Y31+; Y16+ before 2026-12-08):** value-driver formula `FCF_T+1 = NOPAT_T+1 × (1 − g / RONIC)`.
  - g = 2.0–2.5% for mature, cyclical or capital-intensive companies; 2.5–3.0% for superior
    global compounders. A higher g needs a written justification.
  - **Peak margins are never capitalised.** If the terminal margin is above the historical peak
    margin, the run fails unless `terminal.margin_justification` explains why.

## 3. Three valuation cases, applied identically to every company and to the S&P 500 benchmark
| Case | Exit value at Year N (N = 5, 10) | Role |
|---|---|---|
| **Strict DCF** | PV at Year N of FCF from N+1 to 30 (the explicit horizon), plus terminal value from year 31; mature terminal economics; no optionality | Floor |
| **Quality-adjusted (central)** | `M_N × metric_N+1`, where `M_N = justified_N × (1 + net premium × retention_N)` | Main decision case |
| **Multiple holds** | Today's multiple `(Mkt cap + net debt) / metric_1` applied to `metric_N+1` | Upper sensitivity |

How the central exit multiple is built:
- **`justified_N` comes from fundamentals.** It equals strict EV at Year N divided by `metric_N+1`,
  so it already reflects the post-Year-N fade, ROIC/RONIC and WACC.
- **Explicit premiums:**
  - secular durability
  - widening moat
  - recurring or mission-critical revenue
  - decentralised acquisition capability
  - exceptional management and capital allocation
  - evidence-based optionality
  - low disruption risk
  - long runway
- **Explicit discounts:**
  - commoditisation
  - customer concentration
  - technological substitution
  - regulation
  - geopolitics
  - funding dependence
  - falling incremental returns
  - weakening unit economics
  - excessive SBC
- **Premium fade.** `retention_5 = 1`. `retention_10 = premium_retention_y10` (default 0.6). Elite,
  secularly advantaged businesses can keep a higher retention, with a written justification.
- **Historical range is a sanity check only.** A central multiple outside `history.multiple_range`
  produces a warning unless `exit.outside_range_explanation` is given.

## 4. Returns
- **Per-share cash flows to the owner:** −price at t0, owner FCF per share for t = 1…N, then exit
  equity per share at N. IRR = 5-year and 10-year CAGR. Exit equity = EV − net debt, where net debt
  stays constant because FCF is distributed.
- **EUR conversion:** `(1 + IRR_local) × (1 + fx_drift_vs_eur) − 1`. Default drift = 0. Change it
  only with a stated view.
- **Scenarios (Expanse engine only):** bear, base and bull, by default 25 / 50 / 25 (conventions.md); a different
  weighting needs a written "skew" reason. Probabilities sum to 1.
  - **Scope.** These are the *engine's* scenarios. **Your model** (§0, the decision model) uses your own
    Conservative / Base / Optimistic cases at 25 / 50 / 25. **Speculative names** are decided on the **outcome tree**
    (multibagger / success / muddle / failure over 10 years, `companies/<T>/outcomes.yaml`); an engine "multibagger" scenario
    for them is reference only.
- **Three outputs, always reported separately:**
  1. **Central CAGR:** the probability-weighted central-case IRR, computed from the probability-weighted value path.
  2. **P(>15%):** Monte Carlo over scenario choice plus noise on growth, margin and exit multiple.
  3. **Model confidence:** high, medium or low. It is the analyst's rating, capped by the
     engine (private company → low; wide Monte Carlo dispersion → medium at most; stale price → flagged).

## 5. Do not penalise the same risk twice
Every named risk is declared once in `risks:` with a single **channel**: `growth | margin |
multiple | discount_rate | probability`. Each risk then points to the place in the model where it
is applied:
- `growth` and `margin` → scenario overrides
- `multiple` → `exit.discounts`
- `discount_rate` → `wacc.adders`
- `probability` → scenario probabilities

The schema rejects a risk that is applied through more than one channel.

### Scenario-specific deal prices and tail events
- `scenarios.<name>.acquisitions_ev_sales` overrides the purchase EV/Sales in that scenario only, so a bear
  case can say "deals got pricier". Not allowed in `base`.
- `scenarios.tail` with `tail_event: {year, value_loss, rationale}` models a discrete loss event, such as a
  Taiwan blockade: from that year on, flows and the exit are cut by `value_loss`. The risk must be applied
  with channel `probability`, so it cannot also appear as a WACC adder.
- FX: `fx.drift_reporting_vs_eur` is the expected annual move of the **reporting** currency against EUR.
  Returns are computed in the reporting currency at spot. The older name `drift_trading_vs_eur` is
  still accepted for existing files.

## 6. Business-model variants (`variant:`)
| Variant | Adjustment |
|---|---|
| `standard` | none |
| `embedded_lending` (EXMP, SE) | Deduct `equity_ratio × Δcredit book`. Credit losses go in the margin (or the provision line), not also in WACC |
| `serial_acquirer` | Acquisition cohorts: acquired revenue = revenue × acquired growth, spend = acquired revenue × purchase EV/Sales. Report harvest vs all-in FCF and the cohort return. Use harvest FCF for the exit cross-check |
| `heico_type` | Serial acquirer plus an EBITA exit metric. Amortisation is added back only while acquisitions are still deducted. Maintenance capex, cash interest and tax are still deducted |
| `retail_rollout` | Growth lease investment = capitalised lease per € of revenue × ΔRevenue. Lease liabilities are included in net debt if they are material |
| `broker_lender` | Distributable earnings: deduct the regulatory or required capital needed for balance-sheet growth. Client cash is not counted as net cash |
| `holdco_nav` | Market NAV: stakes at market or appraised value with haircuts, minus net debt, minus capitalised holdco costs. Investee dividends are counted **once** (stake value only). Return = NAV growth plus the change in discount |
| `private_preipo` (Acme, Acme) | Valued from the latest round or listing, cross-checked with revenue scenarios. Engine multibagger scenario optional (reference); the speculative decision model is the outcome tree. Vehicle premium or discount tracked. Confidence capped at low until audited financials exist |

## 7. Reverse DCF
Solve for the scale factor on organic growth anchors that makes the strict DCF equal to today's price,
and separately the growth needed for a 15% central IRR. Report both as the implied revenue CAGR for
Years 1–5.

### Base rates (outside view, 2026-12-21)
The reverse DCF says what growth the price needs; base rates say **how often similar companies actually achieved it**.
`src/expanse/baserates.py`, dataset `research/baserates/revenue_frames.json` (SEC XBRL frames: annual revenue of every
US-GAAP filer, CY2009 onward, ~11,000 companies; refresh with `expanse baserates --build`). Peers = revenue within ×/÷ 2.5
(in USD) and trailing 3-year revenue growth within ±5 pts (widened until ≥ 150 peers). Output: the share of peers whose
5y / 10y revenue CAGR reached the requirement, read as common (≥ 50%) / plausible (≥ 25%) / demanding (≥ 10%) / rare (≥ 3%)
/ very rare. Shown for the engine (base, price-implied, needed for 15%) and the unified model (Base, Optimistic,
Conservative). No analyst input goes in, so it checks both models. Limits (printed every time): total revenue incl.
acquisitions, nominal USD, no sector filter, US filers only, and companies that stopped filing are excluded (survivorship
bias: true rates are somewhat lower). It is evidence for the debate, not an input: it never changes a value by itself.

## 7b. Engine vs unified gap and the pure DCF (2026-12-21)
Every unified report splits the engine-to-unified gap into three engine reruns: (1) **discount rate** (engine at the
unified WACC), (2) **exit method** (engine pure DCF, no blend with today's multiple, at the unified terminal growth),
(3) the remainder = **the business** (growth, margins, reinvestment, scenarios, model structure). Only (3) is a genuine
disagreement about the company. The engine's **pure DCF** (the strict case: 30-year forecast + terminal value, no market
anchor) is shown next to its central case, because the central case's 50/50 blend with today's multiple pulls every name
toward the market price.

## 8. Reruns
Each run stores `assumptions.yaml` and `results.json` under `runs/<date>/`. `changelog.py` sorts
every difference into: **new facts | price moves | modelling corrections | changed assumptions |
unchanged assumptions**.
