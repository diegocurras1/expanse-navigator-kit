# Screenshots (for companies not in SEC/EDGAR)

Put Fiscal.ai / TIKR / Koyfin screenshots here. Sub-folders are fine (e.g. `2026-11/`). Then run:

    uv run expanse screenshot TICKER --provider fiscal --currency SEK

Only new or changed files are re-imported (tracked in `.imported.json`). The output goes to
`../sources/screens_<provider>_<date>.csv`, with a QA file and an updated fundamentals file.

Checklist (annual, 10 years + LTM, row labels and year header visible, units visible):
1. Income statement (incl. D&A, SBC, amortisation, tax, diluted shares)
2. Cash flow statement (CFO, capex, acquisitions, buybacks, dividends)
3. Balance sheet (cash, debt, leases, minorities, goodwill)
4. (Valuation history not needed: calculated by the engine from the financials and prices)
5. Optional: segments / organic growth / backlog
