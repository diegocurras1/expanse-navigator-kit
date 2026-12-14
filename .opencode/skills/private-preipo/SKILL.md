---
name: private-preipo
description: Use when modelling private or pre-IPO holdings (Acme, Acme) or vehicles holding them - variant private_preipo; last-round anchoring, revenue-scenario cross-check, multibagger scenario, vehicle premium, confidence cap.
---

# Private / pre-IPO (`variant: private_preipo`)

- **Entry price:** what the user actually pays (per unit of the vehicle or share), converted to the
  company's equity value through `shares_diluted`. This is the implied share count at the last round.
- **`private_preipo.last_round_valuation`** and **date:** from reputable reporting (company
  announcements, major financial press). Tag them `[unverified]` if they come only from press.
- **`vehicle_nav_per_unit`:** for a fund, SPV or tokenised vehicle, record the look-through NAV so
  the engine reports the vehicle's premium. A large premium is a cost and lowers the IRR.
- **Operating model:** a standard projection on revenue scenarios, with segments described in the
  research (e.g., Acme: Acme subscribers × ARPU, launch, government; Acme: API and
  enterprise run-rate, compute cost per token). Model the heavy capex and compute spending explicitly.
  The exit metric is usually `revenue` or `ebit` at Y5/Y10.
- **Scenarios:** a multibagger scenario is required. Use a bear case that includes a down round or a
  failure of the economics. Base-case probabilities must not assume the multibagger.
- **Confidence** stays `low` until audited financials exist (the engine enforces this).
- **Liquidity:** note lock-ups, transfer restrictions and the IPO path in the research. Use the
  `probability` channel for "no liquidity event".
