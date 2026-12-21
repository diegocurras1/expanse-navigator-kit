---
name: serial-acquirer
description: Use when modelling serial acquirers and Acme-type compounders (Acme, Acme, Acme, Acme, Lifco, Acme, Acme, Acme, Acme) - variants serial_acquirer / heico_type, acquisition cohorts, harvest vs all-in owner FCF, EBITA exits.
---

# Serial acquirers (`serial_acquirer`, `heico_type`)

## Unified DCF first (decision model since 2026-12-02)
your **serial-acquirer structure** (serial workbook, tabs ACME / TOI / LMN / LAGR / EXMP):
`NOPAT_t = NOPAT_{t−1} × (1 + RR_t × ROIC_t)`, `FCFF = NOPAT × (1 − RR)`, 40 years, WACC flat for 5 years then
×0.995/yr, Gordon terminal value. There is no separate organic-growth line (the user removed the double count on
2026-12-02): organic growth is inside ROIC.
- **Main vs cross-check (70/30):** ACME, TOI and LMN use the serial model as main and the standard model as cross-check.
  LAGR, EXMP, KARNEL, Acme, Acme and others use the standard model as main and the serial model as cross-check.
  Without a second tab, the cross-check is `source: expanse` (your structure with the Expanse operating forecast).
- **Base fact:** 2026E EBITA = operating income + acquired-intangible amortisation (9M reported + Q4 estimate).
- **Default guardrail (the user):** `other_claims` = minorities at market (Acme non-CSU 68.7%, Acme NCI 38.6% for ACME),
  holdbacks, contingent consideration, NCI puts, less non-operating stakes at market (Asseco, Sabre). Do not also add
  the IRGA liability (Joday's stake is inside the minorities).
- **Not applied by default; report as contrast/sensitivity:** excess returns ending at year 25, flat WACC, ROIC on new
  capital anchored to deal pricing (cohort cash yield ≈ EBITA margin × (1 − tax) / EV-to-sales, plus organic growth on
  acquired bases), and cash tax on EBITA.
- **Building serial inputs for names without a tab (e.g. names without a user tab):** RR = (net capex + ΔNWC + cash acquisitions) /
  NOPAT, 5-year history; ROIC = NOPAT / invested capital (PP&E + intangibles + goodwill + accumulated amortisation +
  NWC), 5-year history; five cases spaced like your (±0.5–1pt ROIC, ±5pt RR per step), fading over 40 years. Mark
  them `source: expanse` until the user reviews them.
- Watch the flags: value after year 20, capital deployed ×5 by year 20, EV/EBITA > 35x.

## Expanse engine mechanics (cross-check / fallback)
```
acquired revenue_t = Revenue_t−1 × acquired_growth_t
acquisition spend_t = acquired revenue_t × acquisitions_ev_sales
Owner FCF (all-in) deducts the spend; Harvest FCF adds it back (plus growth capex).
```
- **`acquisitions_ev_sales`:** the purchase EV/Sales. Derive it from the cash spent on
  acquisitions divided by acquired revenue, using 3–5 years of disclosure. Include earn-outs and
  deferred consideration.
- **Cohort return check** (put it in the research): the incremental return on an acquisition
  cohort ≈ (acquired revenue × steady-state EBITA margin × (1 − tax)) / spend. It should be well
  above WACC. If the gap is narrowing, fade `acquired_growth` and/or raise `acquisitions_ev_sales`.
- **Fade:** acquired growth fades as the company gets larger (the law of large numbers), unless
  capital is pushed down to more decentralised units (ACME spin-offs, Lifco divisions).
- **Exit metric:**
  - `ebita` for Acme-type companies (amortisation of acquired intangibles is added back while
    acquisitions are still deducted in FCF);
  - harvest FCF as a cross-check;
  - do not use headline P/E.

## Acme-type
- Set `amortisation_pct_rev`.
- Value on FCF, owner earnings and EBITA, while still deducting maintenance capex, cash interest
  (through net debt) and tax.
- Assess incremental acquisition returns.

## Holding-structure notes
- Acme-style groups with listed subsidiaries: show minority interests and IRGA/preferred structures in
  `market.other_claims`.
- Nordic compounders: data is often on the investor-relations site only. Ask the user for a
  TIKR/Koyfin/Fiscal.ai export of 10-year history (revenue, EBITA, acquisition spend, number of
  deals).
