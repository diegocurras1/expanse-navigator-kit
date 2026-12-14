---
name: dcf-modeling
description: Use when writing or editing companies/<T>/assumptions.yaml or running the Expanse DCF engine - explains every field, how to pick anchors, exit premiums, risk channels, scenarios and how to resolve engine flags.
---

# DCF modelling with the Expanse engine

## Field guide (`assumptions.yaml`)
- **Units:** millions in the reporting currency. Shares are in millions. `price` is per share in
  the trading currency. `fx_trading_to_reporting` converts the price.
- **`base_year.revenue`:** LTM or the last fiscal year, whichever is the cleaner run-rate. State
  which in `label`.
- **`peak_ebit_margin`:** the highest margin from roughly the last 10 years (or the cycle peak).
  The engine stops a Y15 margin above it unless `terminal.margin_justification` is given.
- **Anchors (y1/y5/y10/y15):** the values for those exact years, interpolated linearly in between.
  - y1 = next 12 months, from guidance or consensus.
  - y5 = the end of Phase 1.
  - y10 = after the fade.
  - y15 = mature economics.
- **`ebit_margin`:** GAAP EBIT after SBC. With `sbc_treatment: cash` (the default), SBC stays as an
  expense. Use `dilution` only when SBC is better shown as share growth. Then set
  `sbc_dilution_rate` and the engine adds SBC back to cash flow.
- **Capex:**
  - Maintenance capex is usually at or around D&A for asset-heavy businesses. For growing
    platforms it is often 50–80% of D&A.
  - Growth capex is the rest.
  - State your basis in `note`.
- **`nwc_pct_delta_rev`:** can be negative for businesses with negative working capital
  (marketplaces, customer advances). The framework asks you to **normalise** temporary working
  capital benefits, so fade them toward 0 by y10 unless they are structural.
- **`other_net_dilution`:** non-SBC share issuance, e.g. converts or equity raises. Do not enter
  buybacks here: owner FCF is assumed to be distributed, and buybacks are a use of that FCF.

## Exit multiple
- The engine computes `justified_N` from strict EV / metric in year N+1. You add **explicit**
  premiums and discounts as fractions:
  - 0.05–0.15 each is typical;
  - a total net premium above 0.4 needs strong evidence.
- Premiums are only for: durability/secularity, moat trend, management or capital-allocation
  skill, and evidence-based optionality.
- Discounts reference a risk whose `channel` is `multiple`.
- Set `premium_retention_y10` to 0.5–0.7 by default. It can be up to 0.8, or higher with
  `retention_justification`, but only for elite, secularly advantaged businesses.
- Pick the exit `metric` that best fits the business:
  - `ebit` by default;
  - `ebita` for Acme-type and serial acquirers;
  - `owner_fcf` or `nopat` for lenders and brokers;
  - `revenue` only for businesses that are not yet profitable.

## Historical multiple range (sanity bound)
`expanse fundamentals` calculates historical trailing EV/EBIT, EV/EBITA, EV/EBITDA and P/E at each
fiscal year-end. It uses the company's own financials plus year-end closing prices, so no provider
multiples are needed. `expanse draft` puts the interquartile range in `history.multiple_range` (EBITA
for serial acquirers when amortisation is available, otherwise EBIT).
- These are **trailing** multiples. The engine's exit multiple is **forward**, applied to the Y+1 metric,
  so a central exit multiple slightly below the range is normal. Note this in `outside_range_explanation`.
- Year-end EV uses the debt and cash in the source. If leases or minorities are missing there, the
  multiples run slightly low. Say so in the source note.

## Risks: one channel each
```yaml
risks:
  - {name: argentina_macro, channel: probability, description: "..."}
  - {name: credit_cycle, channel: margin, description: "..."}
scenarios:
  bear: {probability: 0.25, overrides: {ebit_margin: {y5: 0.09}}, risks_applied: [{risk: credit_cycle, channel: margin}]}
```
- `discount_rate` → `wacc.adders[].risk`
- `multiple` → `exit.discounts[].risk`
- `growth` / `margin` → scenario overrides plus `risks_applied`
- `probability` → scenario weights (state the shift in the narrative)

## Scenarios
- Probabilities are specific to the company and sum to 1.
- `base` has no overrides.
- `multibagger` (~10%) is for possible new-market creators. Make its growth and margin evidence-based,
  not blue-sky.
- `premium_shift` moves the net exit premium for a scenario, e.g. −0.10 in the bear case. It must
  not repeat a risk that is already applied through `multiple`.

## Typical flags
| Flag | Fix |
|---|---|
| DOUBLE-COUNT | Keep the most natural channel and remove the others |
| peak margins | Lower y15, or add a justification based on structural evidence |
| outside historical range | Add `exit.outside_range_explanation`, or revisit the premiums |
| price N days old | `uv run expanse price <T>` and update `market.price` |
| wide MC dispersion → medium | Expected for high-uncertainty names. Say so in the report |

## Commands
`uv run expanse validate T` · `uv run expanse run T --dry` · `uv run expanse run T` · `uv run expanse reverse T` · `uv run expanse changelog T`
