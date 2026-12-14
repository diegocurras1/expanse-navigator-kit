# Quality Framework

Score each factor from 1 to 5. Half points are allowed. The score is combined into a 0–100 total by
`engine/quality.py`:

```
avg = Σ wᵢ·sᵢ / Σ wᵢ                         # weights are equal by default (1.0 each)
Q   = piecewise map of avg (v2, 2026-12-01): 1→0, 2→25, 3→55, 3.5→70, 4→80, 4.5→90, 5→100
Ranking score (core/satellite) = central CAGR (in % points) + 0.1 × (Q − 80)
```
The v2 scale is **relative to quality compounders**: a solid all-round business (3.5 on every factor) scores ~70,
a proven compounder (≈4.0–4.4) 80–88. The v1 linear map scored the same 3.5 business at 62.5, which penalised every
good company in the ranking formula.

**Investment-phase rule (v2).** When growth capex exceeds ~1.5× maintenance capex (a ramp phase, e.g. new plants or
a logistics build-out), score:
- **Margins & FCF** on owner cash *before growth capex* (CFO − maintenance capex − SBC) / revenue, mid-cycle.
- **Economic spread** on returns of **mature assets**, plus evidence-based target returns of the new capacity.
  Do not use group ROIC diluted by assets that are still ramping.
Penalise a weakness **once**: a cash-flow gap caused by expansion belongs in the DCF (growth capex), not again in
two quality factors.

A score of 1 maps to 0, a score of 5 maps to 100, and 3 across the board gives 50. A Q of 80 means
an average factor score of 4.2.

**Evidence rule.** Every factor score needs at least one evidence item tagged
`reported | company_claim | third_party | calc | judgement`. It also needs a one-line explanation of
why the score is not one point higher and why it is not one point lower. A score with no
evidence is rejected by the schema.

**Separation rule.** Quality describes the *business*. It is not the stock. Valuation, price and
portfolio fit never enter the quality score.

---

## 1. Growth & runway — size and length of the reinvestment opportunity
| Score | Anchor |
|---|---|
| 5 | 10+ years of reinvestment at high incremental returns. A realistic SOM is several times current revenue. Growth is mostly organic or comes from repeatable M&A |
| 4 | 7–10 years of above-market growth. SOM is clearly larger than current revenue |
| 3 | 5 or more years of mid-to-high single-digit growth, roughly in line with a growing market |
| 2 | GDP-like growth, or growth that depends on a cyclical upturn |
| 1 | Mature or shrinking. Little to reinvest in |

Evidence: strict TAM/SAM/SOM, current penetration, organic growth history, incremental ROIC.

## 2. Durability — demand resilience through cycles and disruption (incl. AI)
| Score | Anchor |
|---|---|
| 5 | Mission-critical, recurring or consumable demand. Grew or held through 2008/2020-type stress. AI is a tailwind or neutral |
| 4 | Modest cyclicality, quick recovery, low risk of being replaced by new technology |
| 3 | Clearly cyclical but structurally intact. Some exposure to disruption |
| 2 | Highly cyclical, or faces credible substitution risk |
| 1 | Demand is fragile, discretionary, or being displaced |

Evidence: revenue and gross profit in past downturns, retention and recurring share, a plain
explanation of how AI disrupts it or helps it.

## 3. Moat — switching costs, scale, network effects, brand, regulation
**The moat must be explainable in one sentence.** Write that sentence in the `moat_sentence` field.
| Score | Anchor |
|---|---|
| 5 | Clear, measurable advantage that is widening (e.g., monopoly or near-monopoly tool, two-sided network that is still compounding) |
| 4 | Strong advantage that is stable, with clear proof such as pricing power, retention or share gains |
| 3 | Real but contestable advantage |
| 2 | Thin, mostly from execution |
| 1 | None, a commodity |

Also record the **moat trend** (widening / stable / narrowing). The DCF exit-multiple premium uses it.

## 4. Margins & FCF — profitability and cash conversion
| Score | Anchor |
|---|---|
| 5 | High and rising margins. FCF/NOPAT ≥ 90% after stock comp. Capital-light |
| 4 | Attractive margins with good conversion through the cycle. Moderate capital intensity |
| 3 | Average margins, or conversion that depends on working capital |
| 2 | Low or volatile margins. Heavy capex |
| 1 | Losses, or persistent cash burn |

- Use stock-comp-adjusted FCF. For lenders and embedded finance, use FCF after funding the credit book.
- **Judge conversion over a full cycle** (3–5-year average, mid-cycle). Do not judge it on one weak year.
- **Do not penalise working capital that funds organic growth** in an inventory-heavy niche-products business,
  as long as returns on working capital are high (e.g. Acme EBITA / working capital ≥ 60%).
  Penalise working capital only when it grows faster than profit without growth to show for it.
- Acquisition spend is **not** a conversion failure. It is reinvestment, and it is judged under economic
  spread and capital allocation.

## 5. Economic spread — returns on capital vs cost of capital
Judge the **economics of reinvestment**, not just the accounting stock of capital.

| Score | Anchor |
|---|---|
| 5 | Incremental return on reinvested capital above WACC + 15 points, sustained for 5+ years. Tangible capital returns are very high (asset-light) |
| 4 | Incremental return WACC + 8–15 points, or very high tangible returns with incremental returns clearly above WACC |
| 3 | Spread of 3–8 points |
| 2 | Spread of 0–3 points |
| 1 | Returns below WACC |

**Serial acquirers and Acme-type companies** (2026-11-29 recalibration): ROIC including all goodwill
mechanically understates them, because every deal adds goodwill at a market price. Score on the
**best supported** of these, and state all three:
- **Full cohort return:** first-year after-tax yield on the purchase price **plus** the organic growth and margin
  improvement the acquired businesses then deliver. Acme example: ~9% yield + 4–5% organic growth ≈ 13–15%.
- **Return on tangible capital** (EBITA after tax / (working capital + PP&E)). Acme example: 30%+.
- **Long-run per-share owner-earnings growth** with little dilution and moderate leverage (10-year EPS or FCF per share CAGR).

ROIC including goodwill is still shown, but it does not cap the score.

## 6. Dependencies — customer, supplier, regulatory, geographic concentration (5 = low dependence)
| Score | Anchor |
|---|---|
| 5 | No customer above 5% of revenue, diversified suppliers and geographies, low regulatory leverage |
| 4 | Small concentrations that are manageable |
| 3 | One material dependency (e.g., one country above 50%, or a key supplier) |
| 2 | Several material dependencies |
| 1 | Existential dependency (one customer, one regulator, one fab) |

## 7. Capital allocation — M&A discipline, buybacks, reinvestment returns
| Score | Anchor |
|---|---|
| 5 | Documented high returns on reinvested capital. Disciplined, repeatable M&A. Buybacks only below intrinsic value |
| 4 | Good record with small mistakes |
| 3 | Adequate, or not enough history to judge |
| 2 | Empire-building, poorly timed buybacks, or mediocre M&A returns |
| 1 | Destroys value |

## 8. Governance — alignment, controls, dilution, key-person risk
| Score | Anchor |
|---|---|
| 5 | Founder or owner-operator with large ownership, net dilution ≤ 1% a year, clean accounting and a succession plan |
| 4 | Aligned, with small issues |
| 3 | Typical professional management |
| 2 | Heavy stock comp or dilution, dual-class without a strong track record, related-party or control issues |
| 1 | Serious governance or accounting red flags |

## 9. Balance sheet — leverage and resilience
| Score | Anchor |
|---|---|
| 5 | Net cash, or net debt/EBITDA below 1x, with no refinancing pressure |
| 4 | Below 2x with long-dated debt |
| 3 | 2–3x, or capital needs funded from inside the business |
| 2 | Above 3x, or depends on outside funding |
| 1 | Distressed, or needs constant capital raises |

Lenders, brokers and embedded finance: judge capital ratios, funding mix and deposit or
warehouse dependence instead of net debt/EBITDA.

---

## Speculative-sleeve names
Score them on the same 9 factors. Low scores are expected and they are **not** a reason to exit. These
names are ranked separately, on their **outcome tree** (decision model since 2026-12-07; `src/expanse/outcomes.py`,
`companies/<T>/outcomes.yaml`), not on the DCF:

```
Speculative ranking score (0–100) = 40 × evidence_score/5 + 30 × thesis_health + 30 × payoff
  evidence_score: 1–5, how much of the multibagger path is already visible in reported numbers (outcomes.yaml)
  thesis_health:  intact 1.0 · watch 0.6 · strained 0.3 · broken 0  (from the thesis-break tests)
  payoff:         clip((prob-weighted 10y EUR CAGR + 5%) / 30%, 0, 1)
```
The older formula (CAGR incl. multibagger + 5 × evidence + 3 × thesis health) is retired; it is still used only as a
fallback for a name that has no outcome tree yet.

## Reruns
When a factor score changes, the change log must say whether it was driven by a **new fact** or a
**changed judgement**.
