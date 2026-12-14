# Speculative sleeve playbook (template)

Rules for a sleeve of market-creating companies valued on explicit scenarios (engine: `src/expanse/playbook.py`, template `companies/_TEMPLATE/speculative.yaml`). Edit the numbers to your own rules.

---

## 1. Why a separate sleeve, and why "speculative"

The core portfolio is valued with 15-year owner-FCF models, exit multiples bounded by history, and a ranking score. That method works for businesses whose cash economics already exist. It fails for companies that may **create or dominate markets that do not yet exist at scale**, because:
- today's cash flow is small, negative or distorted by heavy investment;
- the outcome range is extremely wide (total loss to many times the price);
- no historical multiple range is meaningful;
- the value sits mostly in the right tail.

"Speculative" is deliberately honest: these positions can lose most of their value. The sleeve exists to own that right tail **knowingly and in controlled size**, not to raise the portfolio's central return.

**What the sleeve is not:**
- a place for expensive compounders that fail the core return hurdle;
- a home for turnarounds (those go to "Recovery");
- a way to hold more AI exposure without counting it (AI-linked names here count in the AI-linked total).

---

## 2. Membership criteria (all must hold)

1. **Market creation or dominance thesis:** the company is building, or plausibly could lead, a market expected to be much larger in 2036 than today.
2. **Evidence, not narrative:** at least one of — revenue growth ≥30% a year at meaningful scale; a proven product with expanding usage (net retention ≥115%, volume growth ≥25%); a regulatory or technical milestone already passed.
3. **Outcome range a DCF cannot bound:** the gap between the base and multibagger cases is at least ~3x, and no meaningful historical multiple range exists.
4. **Exceptional leadership or platform position:** a founder or team with a record of creating markets, or a clear structural lead.
5. **Survivability:** enough funding (cash, committed capital, or self-funding) to reach the next two milestones without existential dilution.

**Exit from the sleeve:** thesis break (§9) → sell; graduation (§10) → move to a core engine and value with the standard DCF.

**One sleeve only:** a holding cannot count toward two sleeves.

---

## 3. Sizing

| Rule | Detail |
|---|---|
| Sleeve size | Soft target ~10%; may run above when names are proving themselves  |
| Entry size | Typically 1–2% per name, staged (two or three tranches), preferably after drawdowns of ≥30% |
| Per-name cap | **None.** Very large market-creating opportunities with exceptional leadership may exceed 2% by your judgement |
| Size driver | The **conviction lens** (§5) |
| Adds (fresh money only) | Allowed only if **all three**: (a) evidence-lens expected multiple **>1.0x**; (b) the name ranks **first on asymmetry** in the sleeve (highest evidence-lens expected multiple with the lowest P(loss)); (c) the conviction-lens milestones due so far are **met** |
| No adds | To the name with the lowest evidence-lens expected multiple |
| Trims | **None on valuation alone.** Exit only on a thesis break; review (not trim) if a name grows above your largest core weights |
| Averaging down | Not automatic. Only if the thesis and milestones are intact and the add rules are met |
| Governance/key-person risk | Enters through scenario weights and sizing judgement; never a hard cap |

---

## 4. The explicit scenario model

For each name, five scenarios — **severe bear, bear, base, optimistic, multibagger** — valued in **2036** (10-year horizon):

**Value per share (2036) = [2036 revenue × net margin × exit multiple + net cash] ÷ [fully diluted shares × (1 + further dilution)]**

**Payoff multiple = value per share (2036) ÷ today's price.** Approximate annual return = multiple^(1/10) − 1. Dividends ignored unless material.

### 4.1 Inputs — rules for each

| Input | Rule |
|---|---|
| Starting share count | **Fully diluted**: basic + options + RSUs + convertibles/SAFEs as converted + known issuance after the last report |
| 2026/2027 revenue anchor | Reported results and consensus, labelled as such; Year-1 path no higher than consensus unless justified |
| 2031 checkpoint revenue | Stated for every scenario (enables the 5-year checkpoint and falsification) |
| 2036 revenue | Scenario-specific; must pass the plausibility check (§7) |
| Net margin (2036) | **After SBC and all economic compute/R&D costs** (e.g. training compute booked in R&D is a real cost). Reference: mature software 20–30%; infrastructure/hardware 10–20%; capital-intensive compute rental lower |
| Exit multiple | P/E on 2036 earnings: 12–16x for decline or stagnation; 18–22x for mature leaders growing ~5–8% (evidence lens); **up to 30x only for optimistic/multibagger outcomes still growing ≥15% in 2036** (conviction lens) |
| Further dilution | SBC plus expected equity raises to 2036; higher in the bear cases (funding stress) |
| Net cash (2036) | Scenario-specific; can be negative when commitments require borrowing |
| Segment splits | Model separately any segment with very different economics (e.g. Acme vs space vs AI compute rental) |
| Binary events | Give their own branch (e.g. FIND readout) rather than blurring them into the base case |

### 4.2 Scenario definitions and default evidence weights (set by you 2026-12-14)

| Scenario | Definition | Default evidence weight |
|---|---|---|
| Severe bear | Thesis fails: commoditised, displaced, or funding crisis with heavy dilution | 10% |
| Bear | Survives as one of several players; growth and margins disappoint | 15% |
| Base | Credible leader; consensus near term, growth fading to single digits by 2036 | 30% |
| **Optimistic** | Clear category leader; strong margins | 30% |
| **Multibagger** (ultra-optimistic) | Captures a new, very large profit pool. **Label used only if the payoff is ≥3x**; if a name's top scenario is below 3x, it is reported as a second optimistic case and the name has no multibagger case | 15% |

Deviations from the default weights must be justified in one sentence each (e.g. open investigations raise the severe-bear weight; a pending binary readout splits the base).

---

## 5. Two lenses

Both lenses use **the same five scenarios and the same inputs**. They differ only in **weights** and, for still-fast-growing outcomes, the **exit multiple**.

| | Evidence lens | Conviction lens |
|---|---|---|
| Purpose | What current evidence supports | What you believes the opportunity could be |
| Weights | **Default 10 / 15 / 30 / 30 / 15%**; per-name changes justified in writing | your per-name believer weights (default = evidence weights until he sets them) |
| Optimistic/multibagger exit | Up to 22x (mature leader) | Up to 30x if still growing ≥15% in 2036 |
| Used for | **Add test** (a) and the asymmetry ranking (b) | **Sizing** |
| Discipline | Updated at each review from facts | **Every weight above the evidence weight, and every 30x exit, is tied to a dated milestone.** If the milestone is missed, it reverts to the evidence setting |
| Reference line | Also report the result at the prior default 10 / 25 / 40 / 20 / 5% (sensitivity only, not a decision input) | — |

**Why both:** the manifesto requires right-tail outcomes to be assessed separately and never dismissed, and also requires valuation discipline and equal weight on the downside. Showing both lenses, plus the reference line, makes conviction explicit and turns it into testable claims.

---

## 6. Price-implied tests (mandatory)

1. **Revenue the price needs:** the 2036 revenue required for break-even, 10% and 15% a year, at the base-case margin, multiple and dilution. Express it as a growth rate from 2026 and from 2027 consensus.
2. **Implied right-tail probability:** the combined optimistic + multibagger weight at which the expected multiple equals 1.0x (break-even) and 2.0x (~7% a year).
3. **Interpretation:** if break-even already requires the base case, the market is pricing success; the position is a bet that the optimistic/multibagger probability is higher than the price implies.

---

## 7. Plausibility checks

For the optimistic and multibagger cases, state:
- implied **2036 market value**, compared with the largest companies today;
- implied **share of the target market** (revenue ÷ credible 2036 market size);
- implied **revenue per customer or per unit** versus today.

Rule of thumb: the larger the starting value, the less plausible very high multiples become. A ~$2T company reaching 8x requires ~$16T+ of value; a ~$40B company reaching 7x requires ~$280B. Starting size, not the quality of the story, usually caps the multiple.

---

## 8. Reporting template (per name, every review)

| Item | Evidence lens | Conviction lens | Reference (10/25/40/20/5) |
|---|---|---|---|
| Price, date, fully diluted value | | | |
| Scenario table (2031 revenue, 2036 revenue, margin, multiple, dilution, net cash, value/share, payoff multiple, annual return) | | | |
| Weights | | | |
| Expected multiple / approx. annual return | | | |
| P(loss) | | | |
| P(≥3x) | | | |
| P(≥15% a year) (≈ ≥4.05x) | | | |
| Price-implied revenue (break-even / 10% / 15%) | | | |
| Plausibility (optimistic/multibagger 2036 market value) | | | |
| Milestones tied to conviction settings (with dates) | | | |
| Next-two-quarters falsification tests | | | |
| Thesis-break triggers | | | |
| Add test (a) / (b) / (c) result | | | |
| External model result (e.g. expanse-flow) and the input explaining any gap | | | |
| Change log | | | |

---

## 9. Milestones, falsification and thesis breaks

- **Milestones** are dated, observable and tied to a specific conviction setting. Example: "run-rate revenue ≥ X by mid-2027 with cost Y < Z% of revenue → supports the 30x optimistic exit."
- **Falsification tests** cover the next two reported quarters and say what result would cut the base case.
- **Thesis-break triggers** are the conditions under which the position is sold (not trimmed). Each name has 2–4.
- **Missed milestone → setting reverts; missed falsification test → base case cut; thesis break → exit.**

---

## 10. Graduation

A speculative name graduates to a core engine (and to the standard 15-year DCF and ranking score) when **all** hold:
1. Positive owner FCF after SBC for four consecutive quarters (or two full years for seasonal businesses);
2. The base case has become the evidence-lens central case for two reviews running;
3. Trading history is long enough (~3 years listed) to bound exit multiples.

On graduation, the name leaves the sleeve total and becomes subject to the core switch rule (thesis break + ~3pp).

---

## 11. Review cadence

- **Each earnings release:** update facts, falsification tests and milestone status; re-run both lenses and the reference line.
- **Lockups, index inclusions, large financings:** note as events; no action unless a thesis-break trigger or the add test is affected.
- **Annual rebalance:** apply the add rules to fresh money; check the sleeve total and the AI-linked total.

---

