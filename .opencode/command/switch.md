---
description: Compare a holding vs a candidate under the switch rule (>=3pt/yr gap AND thesis-break signal). Usage /switch HOLDING CANDIDATE
agent: cio
---

Switch analysis: holding **$1** vs candidate **$2**.

1. Make sure both have a current engine run. If not, run `/dcf`-level modelling for the missing one.
2. Compare them side by side:
   - Q, central 5y EUR CAGR, P(>15%), confidence;
   - overlap of main risk driver;
   - tax effects (from `profile.yaml` investor.tax_notes: realised gain or loss, wash-sale / repurchase rules, fund transfers).
3. Run `uv run expanse switch $1 <candidate central 5y EUR CAGR> [--thesis-break]`, using `monitors.yaml` to decide whether a break signal has been hit.
4. Verdict: switch / partial / no switch, with the funding amount. If $1 is in the speculative sleeve, a switch is only allowed if its thesis is broken.
