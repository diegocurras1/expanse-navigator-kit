"""Normalised fundamentals: one schema for SEC XBRL (US GAAP / IFRS) and provider exports (TIKR, Koyfin, Fiscal.ai).

    uv run expanse fundamentals EXMP                       # SEC EDGAR companyfacts
    uv run expanse fundamentals ACME --export f.csv --provider tikr

Output: companies/<T>/sources/fundamentals_<date>.json
  {ticker, currency, units: "millions", source, retrieved,
   annual: {period_end: {item: value}},  ltm: {item: value, as_of},  latest_balance: {...},
   derived: {...}, provenance: {item: concept/label}, gaps: [...]}
All flow and balance items are in millions of reporting currency (shares in millions).
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

import requests
import yaml

from .data import _HEAD, _ts, cik_for

# canonical items -> SEC concept candidates (first non-empty per period wins, in list order)
SEC_ITEMS: dict[str, list[str]] = {
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "Revenue"],
    "gross_profit": ["GrossProfit"],
    "ebit": ["OperatingIncomeLoss", "ProfitLossFromOperatingActivities"],
    "pretax_income": ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
                      "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
                      "ProfitLossBeforeTax"],
    "income_tax": ["IncomeTaxExpenseBenefit", "IncomeTaxExpenseContinuingOperations"],
    "net_income": ["NetIncomeLoss", "ProfitLossAttributableToOwnersOfParent", "ProfitLoss"],
    "rnd": ["ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"],
    "d_and_a": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization",
                "DepreciationAmortizationAndAccretionNet", "DepreciationAndAmortisationExpense"],
    "amortisation": ["AmortizationOfIntangibleAssets", "AmortisationExpense"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets",
              "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"],
    "capex_intangibles": ["PaymentsToAcquireIntangibleAssets", "PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities"],
    "acquisitions": ["PaymentsToAcquireBusinessesNetOfCashAcquired",
                     "CashFlowsUsedInObtainingControlOfSubsidiariesOrOtherBusinessesClassifiedAsInvestingActivities"],
    "cfo": ["NetCashProvidedByUsedInOperatingActivities", "CashFlowsFromUsedInOperatingActivities"],
    "sbc": ["ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"],
    "tax_paid": ["IncomeTaxesPaidNet", "IncomeTaxesPaid", "IncomeTaxesPaidRefundClassifiedAsOperatingActivities"],
    "interest_paid": ["InterestPaidNet", "InterestPaid"],
    "repurchases": ["PaymentsForRepurchaseOfCommonStock"],
    "dividends_paid": ["PaymentsOfDividendsCommonStock", "PaymentsOfDividends", "DividendsPaidClassifiedAsFinancingActivities"],
    "diluted_shares": ["WeightedAverageNumberOfDilutedSharesOutstanding", "WeightedAverageNumberOfDilutedSharesOutstandingAdjustment",
                       "AdjustedWeightedAverageShares"],
    # balance (instant)
    "cash": ["CashAndCashEquivalentsAtCarryingValue", "CashAndCashEquivalents"],
    "short_term_investments": ["ShortTermInvestments", "AvailableForSaleSecuritiesDebtSecuritiesCurrent", "MarketableSecuritiesCurrent",
                               "CurrentInvestments"],
    "long_term_investments": ["MarketableSecuritiesNoncurrent", "LongTermInvestments"],
    "debt_current": ["LongTermDebtCurrent", "DebtCurrent", "ShortTermBorrowings", "CurrentBorrowings"],
    "debt_noncurrent": ["LongTermDebtNoncurrent", "LongTermDebt", "NoncurrentBorrowings"],
    "operating_lease_liability": ["OperatingLeaseLiability", "LeaseLiabilities"],
    "receivables": ["AccountsReceivableNetCurrent", "TradeAndOtherCurrentReceivables"],
    "inventory": ["InventoryNet", "Inventories"],
    "payables": ["AccountsPayableCurrent", "TradeAndOtherCurrentPayables"],
    "minority_interest": ["MinorityInterest", "NoncontrollingInterestInSubsidiaries", "EquityAttributableToNoncontrollingInterests"],
    "goodwill": ["Goodwill"],
    "intangibles": ["IntangibleAssetsNetExcludingGoodwill", "IntangibleAssetsOtherThanGoodwill"],
    "equity": ["StockholdersEquity", "EquityAttributableToOwnersOfParent"],
    "shares_outstanding": ["EntityCommonStockSharesOutstanding", "CommonStockSharesOutstanding"],
}
BALANCE = {"cash", "short_term_investments", "long_term_investments", "debt_current", "debt_noncurrent",
           "operating_lease_liability", "receivables", "inventory", "payables", "minority_interest", "goodwill",
           "intangibles", "equity", "shares_outstanding"}
SHARE_ITEMS = {"diluted_shares", "shares_outstanding"}
NEGATIVE_OUTFLOWS = {"capex", "capex_intangibles", "acquisitions", "repurchases", "dividends_paid"}  # stored as positive outflows

# provider-export labels -> canonical items (case/space/bullet-insensitive)
EXPORT_LABELS: dict[str, list[str]] = {
    "revenue": ["total revenues", "total revenue", "revenue", "revenues", "net sales", "sales"],
    "gross_profit": ["gross profit"],
    "ebit": ["operating income", "operating profit", "ebit"],
    "ebita": ["ebita"],
    "ebitda": ["ebitda"],
    "pretax_income": ["income before provision for income taxes", "ebt, incl. unusual items", "ebt incl unusual items",
                      "pretax income", "pre-tax income", "income before taxes"],
    "income_tax": ["provision for income taxes", "income tax expense", "income taxes"],
    "net_income": ["net income attributable to common shareholders", "net income to company", "net income",
                   "consolidated net income"],
    "rnd": ["research & development expenses", "r&d expenses", "research and development"],
    "d_and_a": ["depreciation & amortization", "depreciation & amort., total", "depreciation and amortization",
                "total depreciation & amortization"],
    "amortisation": ["amortization of goodwill and intangible assets", "amort. of goodwill and intangibles",
                     "amortization of intangibles"],
    "capex": ["capital expenditure", "capital expenditures", "capex"],
    "capex_intangibles": ["purchases of intangible assets", "sale (purchase) of intangible assets"],
    "acquisitions": ["payments for business acquisitions", "cash acquisitions", "acquisitions", "acquisition of businesses"],
    "cfo": ["cash from operating activities", "cash from operations", "operating cash flow"],
    "sbc": ["stock-based compensation", "stock based compensation", "share-based compensation"],
    "tax_paid": ["cash income tax paid (refund)", "income taxes paid", "cash taxes paid"],
    "repurchases": ["repurchases of common shares", "repurchase of common stock"],
    "dividends_paid": ["common share dividends paid", "common dividends paid", "dividends paid"],
    "diluted_shares": ["diluted weighted average shares outstanding", "weighted avg. diluted shares outstanding",
                       "weighted average diluted shares outstanding"],
    "shares_outstanding": ["shares outstanding", "total shares outstanding"],
    "cash": ["total cash and cash equivalents", "cash and equivalents", "cash and cash equivalents", "total cash & st investments"],
    "short_term_investments": ["short-term investments", "short term investments"],
    "debt_current": ["short-term debt", "short-term borrowings"],
    "debt_current_ltd": ["current portion of long-term debt", "curr. port. of ltd"],
    "debt_noncurrent": ["long-term debt", "long term debt"],
    "lease_current": ["current portion of leases", "curr. port. of leases"],
    "operating_lease_liability": ["leases", "long-term leases"],
    "total_debt": ["total debt"],
    "net_debt": ["net debt"],
    "receivables": ["accounts receivable", "total trade receivables"],
    "inventory": ["inventories", "inventory"],
    "payables": ["accounts payable"],
    "minority_interest": ["minority interests and other", "minority interest", "total minority interest"],
    "goodwill": ["goodwill"],
    "intangibles": ["net intangible assets", "other intangibles"],
    "equity": ["total common shareholders' equity", "total common equity", "total shareholders' equity", "total equity"],
    "ev_ebit": ["ev/ebit", "tev/ebit"],
    "ev_ebitda": ["ev/ebitda", "tev/ebitda"],
    "pe": ["p/e"],
}


def _norm(s: str) -> str:
    s = re.sub(r"^[^a-z0-9]+", "", str(s).strip().lower())
    return re.sub(r"\s+", " ", s)


_LABEL_INDEX = {_norm(l): k for k, ls in EXPORT_LABELS.items() for l in ls}

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def parse_period(label: str) -> str | None:
    """'Mar '17' / 'Mar 2017' / '3/31/17' / 'FY2017' / '2017' / 'LTM' -> ISO end date or 'LTM'."""
    s = str(label).strip().replace("’", "'").replace('"', "'")
    if re.match(r"(?i)^(ltm|ttm)", s):
        return "LTM"
    m = re.match(r"(?i)^([a-z]{3})[a-z]*\.?\s*'?(\d{2,4})", s)
    if m and m.group(1).lower() in MONTHS:
        mon = MONTHS[m.group(1).lower()]
        yr = int(m.group(2)); yr = yr + 2000 if yr < 100 else yr
        nxt = dt.date(yr + (mon == 12), mon % 12 + 1, 1)
        return str(nxt - dt.timedelta(days=1))
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2,4})", s)
    if m:
        yr = int(m.group(3)); yr = yr + 2000 if yr < 100 else yr
        return str(dt.date(yr, int(m.group(1)), int(m.group(2))))
    m = re.match(r"(?i)^(?:fy\s*)?(\d{4})$", s)
    if m and 1990 <= int(m.group(1)) <= 2100:
        return f"{m.group(1)}-12-31"
    try:
        d = dt.date.fromisoformat(s[:10])
        return str(d) if 1990 <= d.year <= 2100 else None
    except ValueError:
        return None


def _num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return None if v != v else float(v)  # NaN → None
    s = str(v).strip().replace(",", "").replace("\u2212", "-")
    if s in ("", "-", "--", "NA", "N/A", "nan", "NM"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()").rstrip("%x")
    try:
        x = float(s)
    except ValueError:
        return None
    return -x if neg else x


# ---------------------------------------------------------------- SEC

def _pick(units: dict, prefer: str | None = None) -> tuple[str, list]:
    """Reporting currency = unit with the most data points (20-F filers also tag USD convenience translations)."""
    if prefer and prefer in units:
        return prefer, units[prefer]
    if "shares" in units:
        return "shares", units["shares"]
    u = max(units, key=lambda k: len(units[k]))
    return u, units[u]


def parse_companyfacts(facts: dict, years: int = 10) -> dict:
    ff = facts.get("facts", {})
    pool = {**ff.get("ifrs-full", {}), **ff.get("us-gaap", {}), **ff.get("dei", {})}
    annual: dict[str, dict] = {}
    ytd: dict[str, dict] = {}       # end -> {item: (days, value)}
    inst_q: dict[str, dict] = {}
    prov: dict[str, str] = {}
    currency = None
    for c in SEC_ITEMS["revenue"]:
        if c in pool:
            currency = _pick(pool[c]["units"])[0]
            break
    for item, concepts in SEC_ITEMS.items():
        for c in concepts:
            src = pool.get(c)
            if not src:
                continue
            unit, pts = _pick(src["units"], None if item in SHARE_ITEMS else currency)
            scale = 1e-6
            best_fy: dict[str, tuple] = {}
            best_ytd: dict[str, tuple] = {}
            for p in pts:
                form = p.get("form", "")
                if not form.startswith(("10-K", "10-Q", "20-F", "40-F")):
                    continue
                end, start, filed = p["end"], p.get("start"), p.get("filed", "")
                annual_form = form.startswith(("10-K", "20-F", "40-F"))
                if start:
                    days = (dt.date.fromisoformat(end) - dt.date.fromisoformat(start)).days
                    if annual_form and 350 <= days <= 380:
                        if end not in best_fy or filed > best_fy[end][1]:
                            best_fy[end] = (p["val"], filed)
                    elif not annual_form and 80 <= days <= 285:
                        cur = best_ytd.get(end)
                        if cur is None or days > cur[0] or (days == cur[0] and filed > cur[2]):
                            best_ytd[end] = (days, p["val"], filed)
                else:
                    tgt = best_fy if annual_form else best_ytd
                    if annual_form:
                        if end not in best_fy or filed > best_fy[end][1]:
                            best_fy[end] = (p["val"], filed)
                    else:
                        if end not in best_ytd or filed > best_ytd[end][2]:
                            best_ytd[end] = (0, p["val"], filed)
            if not best_fy and not best_ytd:
                continue
            prov.setdefault(item, f"{c} [{unit}]")
            for end, (v, _) in best_fy.items():
                annual.setdefault(end, {}).setdefault(item, v * scale)
            for end, (d, v, _) in best_ytd.items():
                (inst_q if item in BALANCE else ytd).setdefault(end, {}).setdefault(item, (d, v * scale))
    ends = sorted(e for e in annual if "revenue" in annual[e] or "ebit" in annual[e])
    keep = set(ends[-years:])
    # balance items appear at FY ends too; keep only FY-end rows that align with flow rows
    annual = {e: v for e, v in sorted(annual.items()) if e in keep}
    for e in annual:
        for k in NEGATIVE_OUTFLOWS:
            if k in annual[e] and annual[e][k] is not None:
                annual[e][k] = abs(annual[e][k])
    ltm, as_of, ltm_note = _ltm(annual, ytd)
    latest_bal = {}
    bal_src = dict(inst_q)
    for e, row in annual.items():
        for k, v in row.items():
            if k in BALANCE:
                bal_src.setdefault(e, {})[k] = (0, v)
    for e in sorted(bal_src):
        for k, (d, v) in bal_src[e].items():
            latest_bal[k] = v
            latest_bal[f"{k}__as_of"] = e
    return {"currency": currency, "annual": annual, "ltm": ltm, "ltm_as_of": as_of, "ltm_note": ltm_note,
            "latest_balance": {k: v for k, v in latest_bal.items() if not k.endswith("__as_of")},
            "balance_as_of": max((v for k, v in latest_bal.items() if k.endswith("__as_of")), default=None),
            "provenance": prov}


def _ltm(annual: dict, ytd: dict) -> tuple[dict, str | None, str]:
    if not annual:
        return {}, None, "no annual data"
    fy_end = max(annual)
    later = sorted(e for e in ytd if e > fy_end and "revenue" in ytd[e] or (e > fy_end and "ebit" in ytd[e]))
    if not later:
        flows = {k: v for k, v in annual[fy_end].items() if k not in BALANCE}
        return flows, fy_end, "LTM = latest fiscal year (no later 10-Q in XBRL)"
    e = later[-1]
    ed = dt.date.fromisoformat(e)
    prior_end = next((p for p in sorted(ytd) if 355 <= (ed - dt.date.fromisoformat(p)).days <= 375), None)
    out = {}
    for k, v in annual[fy_end].items():
        if k in BALANCE:
            continue
        cur = ytd[e].get(k)
        pri = ytd.get(prior_end, {}).get(k) if prior_end else None
        if cur is not None and pri is not None and abs(cur[0] - pri[0]) <= 10:
            out[k] = v + cur[1] - pri[1]
        else:
            out[k] = v
    for k in NEGATIVE_OUTFLOWS:
        if out.get(k) is not None:
            out[k] = abs(out[k])
    if "diluted_shares" in ytd[e]:
        out["diluted_shares"] = ytd[e]["diluted_shares"][1]
    return out, e, f"LTM = FY{fy_end[:4]} + YTD to {e} − prior-year YTD ({prior_end})"


def sec_fundamentals(ticker: str) -> dict:
    cik = cik_for(ticker)
    r = requests.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json", headers=_HEAD, timeout=60)
    r.raise_for_status()
    facts = r.json()
    out = parse_companyfacts(facts)
    out.update(source=f"SEC EDGAR XBRL companyfacts CIK{cik} ({facts.get('entityName')})", type="reported")
    return out


# ---------------------------------------------------------------- provider exports

def export_fundamentals(file: Path, provider: str, units_scale: float = 1.0) -> dict:
    """Read a TIKR/Koyfin/Fiscal.ai CSV/XLSX (one or several statements) and map rows to canonical items."""
    import pandas as pd

    if file.suffix.lower() in (".xlsx", ".xls"):
        sheets = pd.read_excel(file, sheet_name=None, header=None)
    else:
        sheets = {"csv": pd.read_csv(file, header=None)}
    annual: dict[str, dict] = {}
    ltm: dict = {}
    prov: dict = {}
    unmapped: list[str] = []
    for name, df in sheets.items():
        df = df.dropna(how="all").dropna(axis=1, how="all")
        if df.empty:
            continue
        hdr_i, periods = None, None
        for i in range(min(20, len(df))):
            cand = [parse_period(c) for c in df.iloc[i].tolist()[1:]]
            if sum(c is not None for c in cand) >= 3:
                hdr_i, periods = i, cand
                break
        if hdr_i is None:
            continue
        for i in range(hdr_i + 1, len(df)):
            row = df.iloc[i].tolist()
            lab = _norm(row[0])
            item = _LABEL_INDEX.get(lab)
            if item is None:
                if lab and lab != "nan":
                    unmapped.append(str(row[0]))
                continue
            prov.setdefault(item, f"{provider}:{name}:{row[0]}")
            for p, v in zip(periods, row[1:]):
                x = _num(v)
                if p is None or x is None:
                    continue
                if item not in ("ev_ebit", "ev_ebitda", "pe") and item not in SHARE_ITEMS:
                    x *= units_scale
                if item in NEGATIVE_OUTFLOWS:
                    x = abs(x)
                tgt = ltm if p == "LTM" else annual.setdefault(p, {})
                tgt.setdefault(item, x)
    # combine debt pieces
    for row in list(annual.values()) + [ltm]:
        if "debt_current_ltd" in row:
            row["debt_current"] = row.get("debt_current", 0) + row.pop("debt_current_ltd")
        if "lease_current" in row:
            row["operating_lease_liability"] = row.get("operating_lease_liability", 0) + row.pop("lease_current")
    annual = dict(sorted(annual.items()))
    last = max(annual) if annual else None
    bal = {}
    for e in sorted(annual):
        for k, v in annual[e].items():
            if k in BALANCE or k in ("total_debt", "net_debt"):
                bal[k] = v
    for k, v in ltm.items():
        if k in BALANCE or k in ("total_debt", "net_debt"):
            bal[k] = v
    flows_ltm = {k: v for k, v in ltm.items() if k not in BALANCE}
    return {"currency": None, "annual": annual, "ltm": flows_ltm or {k: v for k, v in (annual.get(last) or {}).items() if k not in BALANCE},
            "ltm_as_of": "LTM (provider)" if flows_ltm else last, "ltm_note": f"{provider} export",
            "latest_balance": bal, "balance_as_of": "latest (provider)", "provenance": prov,
            "source": f"{provider} export {file.name}", "type": "third_party", "unmapped_rows": sorted(set(unmapped))[:80]}


# ---------------------------------------------------------------- derived ratios

def _safe(a, b):
    return a / b if a is not None and b not in (None, 0) else None


def derive(f: dict) -> dict:
    A = f["annual"]
    ends = sorted(A)
    rev = {e: A[e].get("revenue") for e in ends}
    ebit = {e: A[e].get("ebit") for e in ends}
    d: dict = {}
    margins = {e: _safe(ebit[e], rev[e]) for e in ends if _safe(ebit[e], rev[e]) is not None}
    d["ebit_margin_by_year"] = {e[:7]: round(m, 4) for e, m in margins.items()}
    if margins:
        pk = max(margins, key=margins.get)
        tr = min(margins, key=margins.get)
        d["peak_ebit_margin"] = {"value": round(margins[pk], 4), "period": pk, "years_covered": len(margins)}
        d["trough_ebit_margin"] = {"value": round(margins[tr], 4), "period": tr}
    revs = [(e, rev[e]) for e in ends if rev[e]]
    for n in (3, 5, 10):
        if len(revs) > n:
            d[f"revenue_cagr_{n}y"] = round((revs[-1][1] / revs[-1 - n][1]) ** (1 / n) - 1, 4)
    L = f.get("ltm") or {}
    lrev = L.get("revenue")
    if lrev:
        for k in ("ebit", "ebita", "ebitda", "gross_profit", "d_and_a", "amortisation", "capex", "capex_intangibles",
                  "acquisitions", "sbc", "rnd", "cfo", "repurchases", "dividends_paid"):
            if L.get(k) is not None:
                d[f"ltm_{k}_pct_rev"] = round(L[k] / lrev, 4)
        if L.get("tax_paid") and L.get("pretax_income"):
            d["ltm_cash_tax_rate"] = round(L["tax_paid"] / L["pretax_income"], 4)
        if L.get("income_tax") and L.get("pretax_income"):
            d["ltm_effective_tax_rate"] = round(L["income_tax"] / L["pretax_income"], 4)
    last3 = ends[-3:]

    def avg_pct(k):
        xs = [_safe(A[e].get(k), A[e].get("revenue")) for e in last3]
        xs = [x for x in xs if x is not None]
        return round(sum(xs) / len(xs), 4) if xs else None

    for k in ("d_and_a", "amortisation", "capex", "acquisitions", "sbc"):
        v = avg_pct(k)
        if v is not None:
            d[f"avg3y_{k}_pct_rev"] = v
    if d.get("avg3y_d_and_a_pct_rev") and d.get("avg3y_capex_pct_rev"):
        d["avg3y_capex_to_da"] = round(d["avg3y_capex_pct_rev"] / d["avg3y_d_and_a_pct_rev"], 3)
    sh = [(e, A[e].get("diluted_shares")) for e in ends if A[e].get("diluted_shares")]
    if len(sh) >= 4:
        d["diluted_share_cagr_3y"] = round((sh[-1][1] / sh[-4][1]) ** (1 / 3) - 1, 4)
    # working capital intensity: Δ(rec+inv−pay)/Δrev over the history
    wc = [(e, (A[e].get("receivables") or 0) + (A[e].get("inventory") or 0) - (A[e].get("payables") or 0), rev[e])
          for e in ends if A[e].get("receivables") is not None and rev[e]]
    if len(wc) >= 4 and wc[-1][2] != wc[-4][2]:
        d["nwc_pct_delta_rev_3y"] = round((wc[-1][1] - wc[-4][1]) / (wc[-1][2] - wc[-4][2]), 4)
    acq = [A[e].get("acquisitions") for e in last3 if A[e].get("acquisitions") is not None]
    if acq:
        d["avg3y_acquisitions"] = round(sum(acq) / len(acq), 1)
    B = f.get("latest_balance") or {}
    if L.get("diluted_shares") is None and B.get("shares_outstanding"):
        L["diluted_shares"] = B["shares_outstanding"]
        d["diluted_shares_note"] = "LTM diluted shares = latest shares outstanding (no diluted WASO in source)"
    has_cap = any(k in B for k in ("cash", "short_term_investments", "debt_current", "debt_noncurrent", "total_debt"))
    if has_cap:
        cash = (B.get("cash") or 0) + (B.get("short_term_investments") or 0)
        debt = B.get("total_debt")
        if debt is None:
            debt = (B.get("debt_current") or 0) + (B.get("debt_noncurrent") or 0)
            if B.get("operating_lease_liability") and "total_debt" not in B:
                d["lease_liabilities"] = round(B["operating_lease_liability"], 1)
        d["cash_and_st_investments"] = round(cash, 1)
        d["debt_excl_leases" if "total_debt" not in B else "total_debt_provider"] = round(debt, 1)
        d["net_debt_simple"] = round(debt - cash, 1)
    if B and B.get("minority_interest"):
        d["minority_interest_book"] = round(B["minority_interest"], 1)
    for k in ("ev_ebit", "ev_ebitda", "pe"):
        xs = [A[e].get(k) for e in ends if A[e].get(k) is not None and 0 < A[e][k] < 500]
        if len(xs) >= 3:
            d[f"hist_{k}_range"] = [round(min(xs), 1), round(max(xs), 1)]
            d[f"hist_{k}_median"] = round(sorted(xs)[len(xs) // 2], 1)
    gaps = [k for k in ("revenue", "ebit", "d_and_a", "capex", "sbc", "diluted_shares", "pretax_income")
            if L.get(k) is None]
    d["gaps_ltm"] = gaps
    return d


def historical_multiples(f: dict, yf_symbol: str | None, fx_price_to_reporting: float | None = None,
                         adr_ratio: float | None = None, current_mcap: float | None = None) -> dict:
    """Compute EV/EBIT, EV/EBITA, EV/EBITDA and P/E at each fiscal year-end from our own fundamentals +
    month-end closing prices (yfinance). EV = price × shares + debt (incl. leases if reported) + minorities − cash.
    Returns {by_year: {...}, ranges: {...}, method: ...}. Calculated, not provider multiples."""
    if not yf_symbol or not f.get("annual"):
        return {}
    import yfinance as yf

    A = f["annual"]
    ends = sorted(A)
    try:
        h = yf.Ticker(yf_symbol).history(start=str(dt.date.fromisoformat(ends[0]) - dt.timedelta(days=10)),
                                         auto_adjust=False)["Close"]
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)[:160]}
    if h is None or len(h) == 0:
        return {"error": f"no price history for {yf_symbol}"}
    h.index = h.index.tz_localize(None) if getattr(h.index, "tz", None) else h.index
    fx = fx_price_to_reporting or 1.0
    by, carry = {}, {}
    for e in ends:
        row = A[e]
        for k in ("cash", "short_term_investments", "debt_current", "debt_noncurrent", "operating_lease_liability",
                  "total_debt", "minority_interest", "shares_outstanding", "diluted_shares"):
            if row.get(k) is not None:
                carry[k] = row[k]
        ed = dt.date.fromisoformat(e)
        win = h[(h.index.date <= ed) & (h.index.date >= ed - dt.timedelta(days=10))]
        if len(win) == 0:
            continue
        px = float(win.iloc[-1]) * fx
        sh_d, sh_o = row.get("diluted_shares"), row.get("shares_outstanding") or carry.get("shares_outstanding")
        # XBRL scale errors: diluted WASO sometimes tagged in thousands; prefer the count consistent with outstanding
        sh = sh_d if (sh_d and (not sh_o or 0.5 < sh_d / sh_o < 2)) else sh_o or sh_d
        if not sh:
            continue
        if adr_ratio:
            sh = sh / adr_ratio
        mcap = px * sh
        debt = carry.get("total_debt")
        if debt is None:
            debt = (carry.get("debt_current") or 0) + (carry.get("debt_noncurrent") or 0) + (carry.get("operating_lease_liability") or 0)
        cash = (carry.get("cash") or 0) + (carry.get("short_term_investments") or 0)
        ev = mcap + debt + (carry.get("minority_interest") or 0) - cash
        ebit = row.get("ebit")
        am = row.get("amortisation")
        ebita = row.get("ebita") or (ebit + am if ebit is not None and am else None)
        ebitda = row.get("ebitda") or (ebit + row["d_and_a"] if ebit is not None and row.get("d_and_a") else None)
        ni = row.get("net_income")
        r = {"price": round(px, 2), "market_cap": round(mcap, 1), "ev": round(ev, 1)}
        for k, den in (("ev_ebit", ebit), ("ev_ebita", ebita), ("ev_ebitda", ebitda)):
            if den and den > 0:
                r[k] = round(ev / den, 1)
        if ni and ni > 0:
            r["pe"] = round(mcap / ni, 1)
        by[e] = r
    # sanity: latest-year market cap must be within 3x of today's provider market cap (catches ADR / unit / scale errors)
    if current_mcap and by:
        last = by[max(by)]
        ratio = last["market_cap"] / current_mcap if current_mcap else 1
        if not 0.33 < ratio < 3:
            return {"error": f"historical market cap {last['market_cap']:.0f} vs current {current_mcap:.0f} (×{ratio:.2f}): "
                             "share-count/ADR/unit mismatch; history unreliable", "by_year": by, "ranges": {}, "clean_years": 0}
    # clean years: margin not abnormally depressed vs the company's own median (distorted denominators inflate multiples)
    margins = {e: (A[e].get("ebit") or 0) / A[e]["revenue"] for e in by if A[e].get("revenue")}
    med_m = sorted(margins.values())[len(margins) // 2] if margins else 0
    clean = {e for e in by if e not in margins} | {e for e, m in margins.items() if med_m > 0 and m >= 0.6 * med_m}
    for e in by:
        by[e]["clean"] = e in clean
    rng = {}
    for k in ("ev_ebit", "ev_ebita", "ev_ebitda", "pe"):
        xs = sorted(v[k] for e, v in by.items() if k in v and 0 < v[k] < 150 and e in clean)
        if len(xs) >= 3:
            rng[k] = {"min": xs[0], "p25": xs[len(xs) // 4], "median": xs[len(xs) // 2], "p75": xs[(3 * len(xs)) // 4],
                      "max": xs[-1], "n": len(xs), "sanity_range": [xs[len(xs) // 4], xs[(3 * len(xs)) // 4]]}
    return {"by_year": by, "ranges": rng, "clean_years": len(clean), "price_symbol": yf_symbol, "fx_price_to_reporting": fx,
            "method": "calc: fiscal-year-end close × shares + debt (+leases if in source) + minorities − cash, "
                      "÷ that year's EBIT / EBITA (EBIT + amortisation) / EBITDA; trailing multiples"}


def build(ticker: str, out_dir: Path, export: Path | None = None, provider: str | None = None,
          units_scale: float = 1.0, currency: str | None = None) -> Path:
    if export:
        f = export_fundamentals(export, provider or "export", units_scale)
    else:
        f = sec_fundamentals(ticker)
    if currency:
        f["currency"] = currency
    f.update(ticker=ticker.upper(), retrieved=_ts(), units="millions (shares in millions)")
    f["derived"] = derive(f)
    asof = f.get("ltm_as_of")
    try:
        age = (dt.date.today() - dt.date.fromisoformat(str(asof)[:10])).days
        if age > 200:
            f["derived"]["stale_warning"] = (f"latest period {asof} is {age} days old — filings after it are not in XBRL; "
                                             "read the latest interim report / ask for an export")
    except ValueError:
        pass
    try:
        from .io import root as _root
        import yaml as _y
        h = _y.safe_load((_root() / "portfolio" / "holdings.yaml").read_text())
        sym = next((q.get("yf_symbol") or q["ticker"] for q in h["positions"] + (h.get("watchlist") or []) + (h.get("candidates") or [])
                    if q["ticker"].upper() == ticker.upper()), ticker)
        fxp = None
        import yfinance as yf
        if f.get("currency"):
            pc = (yf.Ticker(sym).fast_info or {}).get("currency")
            if pc == "GBp":
                fxp, pc = 0.01, "GBP"
            if pc and pc != f["currency"] and pc != "GBP":
                fh = yf.Ticker(f"{pc}{f['currency']}=X").history(period="5d")["Close"]
                fxp = float(fh.iloc[-1]) if len(fh) else None
                if fxp:
                    f.setdefault("notes", []).append(f"historical multiples use today's {pc}{f['currency']} rate for all years (approx.)")
        try:
            info = yf.Ticker(sym).fast_info if f.get("currency") else {}
            mc = (info.get("market_cap") or info.get("marketCap")) if info else None
        except Exception:  # noqa: BLE001
            mc = None
        mc_rep = (mc / 1e6) * (fxp or 1.0) if mc else None
        adr = next((q.get("adr_ratio") for q in h["positions"] + (h.get("watchlist") or []) + (h.get("candidates") or []) if q["ticker"].upper() == ticker.upper()), None)
        f["historical_multiples"] = historical_multiples(f, sym, fxp, adr, mc_rep)
        for k, v in (f["historical_multiples"].get("ranges") or {}).items():
            f["derived"][f"hist_{k}_range"] = v["sanity_range"]
            f["derived"][f"hist_{k}_n"] = v["n"]
            f["derived"][f"hist_{k}_median"] = v["median"]
    except Exception as e:  # noqa: BLE001
        f["historical_multiples"] = {"error": str(e)[:200]}
    out_dir.mkdir(parents=True, exist_ok=True)
    tag = (provider or "sec") if export else "sec"
    p = out_dir / f"fundamentals_{tag}_{dt.date.today()}.json"
    p.write_text(json.dumps(f, indent=2, default=str))
    return p


def latest(ticker_dir: Path) -> dict | None:
    fs = sorted((ticker_dir / "sources").glob("fundamentals_*.json"), key=lambda p: p.stat().st_mtime)
    return json.loads(fs[-1].read_text()) | {"_file": str(fs[-1].name)} if fs else None


def summary(f: dict) -> str:
    d = f["derived"]
    L = f.get("ltm") or {}
    lines = [f"{f['ticker']} fundamentals ({f.get('source')}; {f.get('currency') or 'ccy?'}, {f.get('units')})",
             f"  LTM ({f.get('ltm_as_of')}): revenue {L.get('revenue')}, EBIT {L.get('ebit')}, "
             f"D&A {L.get('d_and_a')}, capex {L.get('capex')}, SBC {L.get('sbc')}, diluted shares {L.get('diluted_shares')}",
             f"  {f.get('ltm_note')}"]
    if d.get("stale_warning"):
        lines.append(f"  STALE: {d['stale_warning']}")
    for k in ("peak_ebit_margin", "trough_ebit_margin", "revenue_cagr_5y", "revenue_cagr_10y", "avg3y_d_and_a_pct_rev",
              "avg3y_capex_pct_rev", "avg3y_capex_to_da", "avg3y_acquisitions_pct_rev", "ltm_sbc_pct_rev",
              "ltm_cash_tax_rate", "ltm_effective_tax_rate", "diluted_share_cagr_3y", "nwc_pct_delta_rev_3y",
              "net_debt_simple", "minority_interest_book", "hist_ev_ebit_range", "hist_ev_ebita_range",
              "hist_ev_ebitda_range", "hist_pe_range"):
        if k in d:
            lines.append(f"  {k}: {d[k]}")
    if d.get("gaps_ltm"):
        lines.append(f"  GAPS (LTM): {', '.join(d['gaps_ltm'])} → ask the user for an export or read the filing")
    if f.get("unmapped_rows"):
        lines.append(f"  unmapped export rows: {len(f['unmapped_rows'])} (extend EXPORT_LABELS if needed)")
    return "\n".join(lines)
