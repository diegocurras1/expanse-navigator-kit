---
name: quality-scoring
description: Use when scoring the 9-factor Expanse quality framework into companies/<T>/quality.yaml - calibration examples, evidence standards, common scoring errors.
---

# Quality scoring

`frameworks/quality.md` is the source of truth for the anchors. This skill covers calibration.

## Calibration
- Q ≥ 85 (average factor score ≥ 4.4) is rare: ASML-type monopolies, top serial acquirers
  with long records.
- Q 70–85: high-quality compounders with one or two real weaknesses.
- Q 55–70: good businesses with material dependencies, cyclicality or governance questions.
- Below 55: rarely belongs in core or satellite.

## Evidence standard
- Every factor needs evidence: a reported figure, a company statement (labelled as a claim), a
  third-party source or a calculation. A judgement alone is not enough.
- `why_not_higher` and `why_not_lower` force calibration. Name the specific anchor the company
  misses or meets.
- The moat sentence explains **mechanism**, not adjectives. Example: "Merchants and buyers
  concentrate on the marketplace with the best logistics and payments, and each side's scale
  lowers costs for the other."

## Reference set (calibration, 2026-11-29)
Anchors are relative to quality compounders, not perfection. Indicative ranges:

| Company type | Example | Indicative Q |
|---|---|---|
| Elite decentralised serial acquirer, 20+ year record | ACME | 80–88 |
| Proven niche-industrial compounder | Acme, Lifco, Acme | 75–85 |
| Technology monopoly with cyclical end-markets | ACME, Acme | 75–85 |
| Platform with an excellent moat but heavy reinvestment and EM risk | EXMP | 68–78 |

A score far below these ranges must be explained factor by factor in `why_not_higher`.

## Common errors
- **Penalising a serial acquirer's economic spread** with ROIC including all goodwill. Use cohort or
  tangible-capital returns (see `quality.md` §5).
- **Penalising margins and FCF** for acquisition spend or for growth working capital. That spend is
  reinvestment, not a conversion failure.
- Scoring the stock instead of the business: price never enters the quality score.
- Counting the same weakness in several factors. Country risk belongs in *dependencies*, not also
  in *durability* and *balance sheet*, unless the mechanism is genuinely different.
- Treating an execution record as a moat.
- Lenders and embedded finance: judge the balance sheet on capital ratios and funding, not on
  net debt/EBITDA.
- Speculative names: a low score here is expected. Fill in `speculative.evidence_strength`
  (0 = narrative, 1 = commercially proven) and `thesis_health` (1 = all signals intact).
- **Financial companies (2026-12-15): read three factors on the business's own measures**, so scores stay comparable
  with operating companies:
  - *margins_fcf*: banks / brokers → ROE and its stability through a credit or rate cycle, efficiency ratio, distributable
    share of net income; holding companies → look-through owner earnings and the share paid out to the holdco
    (not "FCF margin" on revenue).
  - *economic_spread*: ROE (or return on required capital) minus the cost of equity, sustained; holdcos → NAV growth per
    share vs the cost of equity over 10 years, ex re-rating.
  - *balance_sheet*: banks → CET1 vs target and regulatory minimum, deposit funding, loan-to-deposit; brokers → excess
    regulatory capital, client-money segregation; holdcos → loan-to-value, corporate debt / look-through earnings, maturity
    ladder. Never net debt / EBITDA for these businesses.
