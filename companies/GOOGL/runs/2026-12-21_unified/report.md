# GOOGL — unified DCF (2026-12-21)

Main model: **Expanse-built** inputs in your **standard** structure (expanse-built standard (standard_expanse.yaml)). Base year 2026; year 1 = 2027. WACC 9.77% (your CAPM at today's market value), terminal growth 2.50%. Price 273.98 USD (2026-12-10).

## Three views (decide on these)
| View | Value/share | Upside | 5y EUR | Long-run implied (EUR) | Price for 15% 5y |
|---|---|---|---|---|---|
| **the user's unified** (your inputs + fact fixes + overrides) | **269.28** | -1.7% | **9.1%** | **9.7%** | 212.6 |
| **CIO view** (+ all proposed changes) | **206.95** | -24.5% | **3.3%** | **8.3%** | 162.5 |

CIO view applies: lower_terminal_margin; slower_cloud_growth; higher_capex.

## Expected value and returns per view (EUR, per year)
5y / 10y = yearly return if the price reaches the model value by then (FCF per share received meanwhile). Long-run = yearly return holding forever if the company delivers exactly the model's cash flows (the discount rate at which value = today's price).

| View | Case | Weight | Value/share | Upside | 5y / yr | 10y / yr | Long-run / yr |
|---|---|---|---|---|---|---|---|
| your unified | Conservative | 25% | 197.42 | -27.9% | 2.1% | 5.4% | 7.9% |
| your unified | Base | 50% | 264.47 | -3.5% | 8.7% | 9.1% | 9.6% |
| your unified | Optimistic | 25% | 350.76 | 28.0% | 15.3% | 12.6% | 11.2% |
| your unified | **Weighted 25/50/25** | 100% | **269.28** | -1.7% | **9.1%** | 9.3% | 9.7% |
| CIO view | Conservative | 25% | 150.37 | -45.1% | -3.5% | 2.1% | 6.7% |
| CIO view | Base | 50% | 203.18 | -25.8% | 2.9% | 5.8% | 8.2% |
| CIO view | Optimistic | 25% | 271.07 | -1.1% | 9.2% | 9.4% | 9.7% |
| CIO view | **Weighted 25/50/25** | 100% | **206.95** | -24.5% | **3.3%** | 6.1% | 8.3% |

## Headline
| Metric | Value |
|---|---|
| Value per share (Conservative/Base/Optimistic 25/50/25) | **269.28 USD** |
| Upside to value | **-1.7%** |
| Long-run implied return at today's price (EUR) | **9.7%** |
| 5y return, EUR (price converges to model value rolled forward) | **9.1%** |
| 10y return, EUR | 9.3% |
| P(5y > 15%) / P(loss 5y) | **7%** / 2% |
| MC 5y P10 / P50 / P90 | 3.2% / 8.6% / 14.2% |
| MC value P10 / P50 / P90 | 207.2 / 264.1 / 335.5 |
| Price for 15% / 12% 5y | 212.6 / 241.4 USD |
| Quality Q / ranking score | 73.3 / 8.42 |

## Three-way comparison
| | Value/share | Price used | Upside | 5y EUR | WACC |
|---|---|---|---|---|---|
| your sheet | none (no tab) | | | | |
| **Unified** | **269.28** | 273.98 | **-1.7%** | **9.1%** | 9.77% |

## Bridge: your sheet → unified value (per share)
| Step | Value/share | vs price |
|---|---|---|
| your sheet: none (main model Expanse-built in your structure) | n/a | — |
| Expanse-built Base case at current facts | 264.47 | -3.5% |
| + scenario weighting Conservative/Base/Optimistic 25/50/25 | 269.28 | -1.7% |

## Scenarios
| Scenario | p | Value/share | Upside | 5y EUR | 10y EUR | per model (value) |
|---|---|---|---|---|---|---|
| Conservative | 25% | 197.42 | -27.9% | 2.1% | 5.4% | standard/expanse 197.4 |
| Base | 50% | 264.47 | -3.5% | 8.7% | 9.1% | standard/expanse 264.5 |
| Optimistic | 25% | 350.76 | 28.0% | 15.3% | 12.6% | standard/expanse 350.8 |

## Models (Base case)
| Model | Source | Weight | Value/share | Implied long-run return | Value after year 20 | TV share |
|---|---|---|---|---|---|---|
| standard | expanse | 100% | 264.47 | 9.6% | 37% | 19% |

## What changed versus your sheet (facts and roll-forward only, unless listed under overrides)
| Input | your sheet | Unified | Source |
|---|---|---|---|
| price | — | 273.98 | expanse price GOOGL (sources/price_2026-12-10.json) (2026-12-10) |
| shares | — | 12368 | 10-Q Q3-26 Note 12 diluted weighted shares (sec_10-Q_2026-10-29.txt:593) (2026-09-30) |
| debt | — | 126118.0 | 10-Q 2026-09-30: long-term debt 125,102 + current portion of notes 1,016 (L47, L360); leases excluded (cost in EBIT). C$6bn notes of 2026-11-24 (8-K) treated as cash-neutral (2026-09-30) |
| cash | — | 265098.0 | 10-Q 2026-09-30: cash 56,334 + marketable securities 208,764 (L46); non-marketable securities 135,230 excluded (2026-09-30) |
| other_claims | — | 25900 | NCI 6.9bn at book (10-Q L384) + 6.25% mandatory convertible preferred 19.0bn liquidation preference (10-Q L48) (2026-09-30) |
| reporting_to_price | — | 1.0 | 1 / fx_trading_to_reporting (USD price, USD reporting) (2026-12-10) |
| roll_forward.base_year | — | 2026 |  |
| roll_forward.base_revenue | — | 496140 | 9M26 reported 357,269 (10-Q L52) + Q4E 138,871 = Q4-25 113,829 (FY25 402,836 - 9M25 289,007) x 1.22 (Q3-26 YoY +25%, assumed slight moderation) |
| WACC | 9.80% | 9.77% | your beta/rf/market return; equity weight at today's price × shares (96.4% equity) |

## Contrast — Expanse evidence vs your inputs (reported, NOT applied)
| Item | the user | Expanse view | Value impact | 5y EUR if applied | Evidence |
|---|---|---|---|---|---|
| lower_terminal_margin **(CIO proposal)** | year-30 margins 22/26/29/31/32% | -3pt on every case (Base 26%) | -5.9% | 7.7% (-1.4 pts) | AI search competition and regulation (10-K Item 1A) may push margins toward the 10y average ~27% (expanse fundamentals) rather than the FY24 peak |
| slower_cloud_growth **(CIO proposal)** | Base growth 13.0% (2027-31), 8.5% (2032-36) | -2pt in 2027-31, -1pt in 2032-36 | -9.9% | 6.7% (-2.4 pts) | Q3-26 Cloud +103% includes one-off TPU system sales (10-Q L707); backlog conversion may be slower than bookings |
| higher_capex **(CIO proposal)** | capex 30% of revenue in 2027 fading to ~12% by 2036 | capex path x1.15 (AI capex intensity stays higher for longer) | -8.8% | 7.0% (-2.1 pts) | 9M26 capex 132.0bn vs 63.6bn (10-Q L782); 2026 funding via debt, ATM equity and convertible preferred (10-Q L73) signals continued intensity |

## CIO proposals (in the CIO view, not in your model; adopted only when he asks in a session)
- **lower_terminal_margin**: -3pt on every case (Base 26%) — value -5.9%, 5y -1.4 pts.
- **slower_cloud_growth**: -2pt in 2027-31, -1pt in 2032-36 — value -9.9%, 5y -2.4 pts.
- **higher_capex**: capex path x1.15 (AI capex intensity stays higher for longer) — value -8.8%, 5y -2.1 pts.

## Sensitivities (main model, Base unless stated; value per share)
**growth_x_margin**

| | Highly Conservative | Conservative | Base | Optimistic | Highly Optimistic |
|---|---|---|---|---|---|
| Highly Conservative | 146.3 | 157.8 | 166.5 | 172.2 | 175.1 |
| Conservative | 181.9 | 197.4 | 209.0 | 216.8 | 220.7 |
| Base | 228.1 | 248.9 | 264.5 | 274.9 | 280.1 |
| Optimistic | 287.9 | 315.8 | 336.8 | 350.8 | 357.7 |
| Highly Optimistic | 365.6 | 403.1 | 431.3 | 450.0 | 459.4 |

**wacc_x_tgr**

| | 2.00% | 2.50% | 3.00% |
|---|---|---|---|
| 8.77% | 312.6 | 318.4 | 325.2 |
| 9.27% | 284.9 | 289.3 | 294.3 |
| 9.77% | 261.2 | 264.5 | 268.3 |
| 10.27% | 240.5 | 243.1 | 246.0 |
| 10.77% | 222.5 | 224.5 | 226.8 |

## Flags
- INFO roll_forward.base_revenue includes a Q4 estimate; replace with the reported figure by 2027-02-15
- INFO main model is EXPANSE-BUILT in your structure (no tab in your sheets); judgement inputs are Expanse's until the user adds a tab or reviews them

_Return definitions: upside = value/price − 1. Long-run implied return = flat discount rate at which the scenario-weighted value equals today's price. 5y/10y = IRR of buying at today's price, receiving FCF per share, and selling at the model's value rolled forward at its own WACC (if price = value, the return equals the WACC)._
