---
name: embedded-lending
description: Use when modelling companies whose growth includes an on-balance-sheet credit book (Acme/Acme, Sea/Monee, Nubank, Coupang credit) - variant embedded_lending; how to deduct equity for credit-book growth without double-counting credit risk.
---

# Embedded lending (`variant: embedded_lending`)

**Principle.** Growth in the loan book is funded partly with equity. That equity is reinvestment
the owner cannot take out, so the engine deducts it:

```
variant reinvestment_t = equity_ratio × (Book_t − Book_t−1)
terminal: − equity_ratio × Book_15 × terminal_book_growth
```

## Inputs
- `credit_book_0`: gross or net loans receivable (state which), from the 10-Q/10-K. Include
  credit-card receivables. Exclude merchant-acquiring receivables that are self-funded and
  short-dated (those go in NWC).
- `credit_book_growth` anchors: tie them to the fintech revenue drivers. Book growth faster than
  revenue growth needs a reason, e.g. a shift toward credit cards or longer tenors.
- `equity_ratio`: the equity the business has to hold per unit of book. Estimate it from
  reported equity allocated to fintech, regulatory capital ratios (e.g., Brazil/Mexico banking
  licences), or funding mix (deposits / warehouse / securitisation). Typical range: 0.15–0.30.
  State the basis.

## Where credit risk goes (choose ONE)
- **Margin** (recommended): provisions run through EBIT, so the bear case raises the cost of
  risk by cutting `ebit_margin`.
- **Probability:** a separate credit-cycle scenario.
- Do **not** add a WACC adder for credit risk on top of a margin penalty.

## Other checks
- Interest on funding debt sits inside operating costs for fintech. Do not deduct it again
  through net debt. The usual approach: treat fintech funding debt as operating, and include only
  corporate debt in `net_debt`. Say which approach you used.
- Cash held at the payments arm on behalf of users is **not** surplus cash.
- Report the credit book / equity ratio and the NIMAL (net interest margin after losses) trend in
  the research.
