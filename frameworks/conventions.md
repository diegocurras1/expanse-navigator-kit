# Cross-company modelling conventions (version 2026-11-29: realigned to your DCF framework)

> Change log 2026-11-29: the user found the central cases systematically too harsh. These are the changes:
> - the "long runway" and "decentralised acquisition capability" premiums are restored, as listed in the user's framework;
> - the +0.30 premium ceiling is replaced by an evidence rule;
> - terminal growth is 3.0% for superior compounders;
> - acquired-growth fades now follow each company's track record;
> - a REVIEW flag fires when the central exit sits far below history;
> - the discount-rate bands are subject to calibration (`expanse backtest`; see `frameworks/calibration.md`).

These conventions keep the forced rankings comparable across companies. Every modeler follows
them. Deviate only with a written reason in `assumptions.yaml`.

## Discount rate (WACC base, before any adders); calibrated 2026-11-29 (see `frameworks/calibration.md`)
- These bands are **calibrated by backtest**, not set by intuition. The previous bands (USD average 9%) priced the
  S&P 500 at a ~0% central 5-year return and under-predicted 155 company-years by ~10pt. Bands:
  - **USD:** defensive or monopoly businesses **7.5%**; average **8.0%**; cyclical, levered or early-stage **8.5–9.5%**.
  - **EUR / SEK / DKK:** defensive 7.0%; average **7.25%**; cyclical 7.75–8.5%.
  - **GBP:** 7.5–8.5%. **CAD:** 7.25–8.5%. **NOK:** 7.25–8.25%. **TWD:** build it in USD and treat it as a USD ADR.
- Do not move the discount rate to express a view on a company. Use growth, margins, scenarios or premiums for that.
- Country or geopolitical risk goes in a `wacc.adders` entry **only** if the channel is
  discount_rate (e.g., LatAm +1pt, Taiwan +0.5–1pt). Do not also penalise it in the exit multiple.
- Model in the **reporting currency**. Use `fx_trading_to_reporting` for the price, and
  `fx.drift_trading_vs_eur` = 0 unless you have a stated view.

## Terminal value
- g: 2.0–2.5% for mature or cyclical businesses. **3.0% is the default for superior compounders**
  (quality Q ≥ 75, or a proven reinvestment record: 10+ years of per-share owner-earnings growth above
  10% a year). Above 3% needs a justification.
- RONIC: anchor on the company's demonstrated incremental return on capital, without fading it to
  the cost of capital by default. **Default 20%** for Q ≥ 70 or a demonstrated incremental return on capital above 15%;
  12–15% for low-return or commoditised businesses; 30%+ only for asset-light monopolies, with evidence (calibration.md).
  - For serial acquirers, RONIC = the cohort return on acquisitions **plus** the organic growth those
    businesses then achieve (the full return on a deal), not the first-year yield alone.

## Scenarios
- Default **25 / 50 / 25** (v2, 2026-12-01). A different weighting is allowed but must be explained
  in `confidence.rationale`, using the word "skew".
- Bull and bear should sit at **similar distances** from the base. The engine flags a downside-skewed
  structure, where probability × downside clearly exceeds probability × upside, unless it is explained.
- The base scenario has no overrides.
- **Multibagger** (~5–10%) is optional in the *engine* for any company that could create a new market. For the
  speculative sleeve the decision model is the **outcome tree** (`outcomes.yaml`), which has
  its own multibagger branch; the engine's multibagger scenario there is reference only.
- The bear narrative must match its inputs. Penalising each risk once is not the same as
  modelling a bear case that is too mild.

## Exit premiums (per your DCF framework §5)
- **Allowed premiums:**
  - secular growth durability;
  - increasing moat;
  - recurring or mission-critical revenue;
  - **decentralised acquisition capability**;
  - **exceptional management and capital allocation**;
  - evidence-based optionality;
  - low disruption risk;
  - **unusually long reinvestment runway**.
- **The runway premium is legitimate** when the evidence shows reinvestment beyond Y15 that the
  15-year forecast cannot capture: a fragmented target market with many years of deals left, organic
  reinvestment needs that keep growing, or 10+ years of compounding at high incremental returns.
  The justified multiple covers Y6–15. The runway premium covers what comes after.
- **Size each premium on evidence:** typically +0.05 to +0.15 each.
  - **Calibrated range for proven compounders** (Q ≥ 75 or 10+ years of per-share compounding above 10%): a net
    premium of **+0.15 to +0.35** with retention 0.8. The backtest shows smaller premiums leave a −9pt bias for this group.
  - There is **no fixed ceiling** on the total.
  - A total net premium above +0.40 needs at least 3 independent pieces of evidence, plus a check that
    the central exit is not above the historical median without a reason.
- `premium_retention_y10`: 0.6 by default; **0.8 for elite, secularly advantaged businesses** (your
  framework: "must not force an elite business to lose its entire premium merely because five years have passed").

## Central exit multiple: blend of DCF value and the market anchor (v2, 2026-12-01; calibration.md v2)
`central_Y5 = [(1 − w) × justified_Y5 + w × market_anchor] × (1 + net premium × retention_path)`
- **market_anchor** = today's forward multiple (EV / Y1 metric). If that is not meaningful (negative, or above 150×), use the
  own historical median × 0.90. The backtest showed own-history medians alone *increased* bias; today's multiple worked best.
- **Guard:** today's multiple is capped at max(2 × justified_Y5, own historical median). A multiple on trough earnings
  (e.g. ~100× depressed EBIT) cannot dominate the central case.
- `justified_Y5` is the strict DCF value at Y5 divided by the Y+1 metric. **The strict case is unchanged and remains the floor.**
- **Own historical median** (fallback only): `history.median_multiple`, the trailing median over the clean years computed by
  `expanse fundamentals`. Clean years exclude years with depressed margins, and the share count is checked against
  today's market cap. The 0.90 factor converts a trailing multiple to a forward one.
- **w (anchor weight):** default **0.5**, from calibration (`calibration.md` v2).
  - Half weight if `exit.economics_deteriorating: true`, which needs evidence: falling incremental returns,
    slower reinvestment, a weaker moat.
  - Zero if the history is unreliable (fewer than 5 clean years, `reliable: false`) or missing.
  - An override needs `exit.history_weight_reason`.
- **Retention path:** the premium fades linearly from full at Y0 to `premium_retention_y10` at Y10, so the Y5 exit
  carries the midpoint. This means retention now affects the 5-year result.

## Central exit vs history (sanity bound, not a target)
- `history.multiple_range` is the interquartile range of trailing multiples, calculated by `expanse fundamentals`.
- If the central Y5 exit multiple is **more than 30% below the low end** of that range, the engine raises a
  **REVIEW** flag. The modeler must then show, with evidence, that the company's economics have deteriorated:
  falling incremental returns, slower reinvestment, a weaker moat.
  - "Acquisitions cost money" is **not** sufficient. That is true in every year of the history too.
  - If there is no such evidence, revisit the premiums, the fade and the RONIC.

## Growth fades (organic and acquired)
- Base the fade on the company's **own track record and reinvestment capacity**, not a generic schedule.
- **Serial acquirers:** acquired growth ≈ reinvestment rate × cohort return.
  - It may stay near the historical rate through Y10 if the target market is still fragmented and
    cohort returns are stable or rising, and the company is deploying at least its owner FCF.
  - Fade to roughly half the historical rate by Y15, not to 2–3%, unless there is evidence that the
    supply of deals is running out.
  - The bear case tests a faster fade and pricier deals (scenario-level `acquisitions_ev_sales`).
- **Organic growth:**
  - **Proven compounders** (Q ≥ 75, or 10y per-share compounding > 10%) hold ~90% of their 5–10-year revenue CAGR
    (organic part) through Y5, then fade toward the SOM by Y10–15.
  - **Others:** start from ~70% of the 3–5-year average.
  - `expanse draft` writes a `growth_hint` with these references. Deviate with evidence: backlog, awards,
    capacity, guidance.
  - The backtest showed that 3-year-average rules under-predict compounders.

## Inputs that are often wrong
- **Maintenance capex** converges to roughly D&A by Y10–15 for capital-intensive businesses.
- **SBC:** default `sbc_treatment: cash`, with GAAP EBIT (SBC already expensed). Check that
  `ebit_margin` is GAAP, not adjusted. If the company reports adjusted EBIT, subtract SBC.
- **FX losses and other recurring items below EBIT:** fold them into the margin if they recur.
- **Peak margin:** `base_year.peak_ebit_margin` = the highest annual GAAP EBIT margin in roughly
  the last 10 years. For cyclicals (semis, semicap), the base case at Y15 must sit **below** the
  peak unless there is structural evidence.
- **Net debt:** corporate debt minus cash. Include lease liabilities only if lease cost is **not**
  already in EBIT. Include minorities, preference shares and earn-outs in `other_claims`.
- **Exit metric:** `ebit` by default; `ebita` for serial acquirers and Acme-type businesses;
  `owner_fcf` or `nopat` for brokers. Use `revenue` only for businesses that are not yet profitable.

## Sources
- Use filings first. The the user notes in `your notes folder (settings.yaml: local_notes_dir)/` are checklists, **not inputs**. Never
  copy your CAGRs or targets. Stay independent.
- `uv run expanse price <T>` reads `yf_symbol` from `portfolio/holdings.yaml`.
- If a key input is unavailable from free sources, use a clearly labelled assumption with
  `type: assumption`, lower the confidence rating, and add it to "Data requests for the user" in
  `research.md`.
