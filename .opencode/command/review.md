---
description: Quarterly portfolio review - forced rankings, exposures, guidance flags, cash deployment (next-euro recipients), stale models.
agent: cio
---

Run the quarterly portfolio review. Notes from the user: $ARGUMENTS

1. Run `uv run expanse rank` and `uv run expanse portfolio`.
2. List holdings that are **unranked**, or whose latest run is more than 100 days old or older than their latest earnings. Propose the order to refresh them: biggest weights and stalest first.
3. Show the forced ranking (no ties): core/satellite and optionality separately. Then exposures: AI hardware, Nordic, US, Mag-7, geography, sector. These are reported only, with no caps.
4. Cash deployment: name the next-euro recipient(s), the amount and pace, and buy zones. Optionality names get stepped buys only. If nothing clears the 15% hurdle, say so and keep cash.
5. Switch candidates: only where the gap is ≥ 3 points a year **and** a thesis-break signal has been hit. Funding order: lowest-ranked plain satellites first, then near-core satellites, then core; never from optionality unless its thesis is broken. There is no calendar rebalance: sizing alerts prompt a review, never an automatic trim.
6. Save to `portfolio/reviews/<today>.md` and add proposed entries to the journal.
