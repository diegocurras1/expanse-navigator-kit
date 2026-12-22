"""Data layer: SEC EDGAR XBRL, prices/FX (yfinance), document text extraction, provider exports.

All snapshots are written to companies/<T>/sources/ with a retrieval timestamp so the analyst can
cite them (type: reported) and staleness can be detected.
"""
from __future__ import annotations

import re

import datetime as dt
import json
from pathlib import Path

import requests

class _SecHeaders(dict):
    """SEC asks every client to identify itself with a contact: the User-Agent comes from settings.yaml."""
    def _fill(self):
        if "User-Agent" not in self:
            from .settings import get
            dict.__setitem__(self, "User-Agent", get()["sec_user_agent"])
            dict.__setitem__(self, "Accept-Encoding", "gzip, deflate")

    def __iter__(self):
        self._fill()
        return dict.__iter__(self)

    def keys(self):
        self._fill()
        return dict.keys(self)

    def items(self):
        self._fill()
        return dict.items(self)

    def __getitem__(self, k):
        self._fill()
        return dict.__getitem__(self, k)

    def __len__(self):
        self._fill()
        return dict.__len__(self)


_HEAD = _SecHeaders()

# Concepts pulled from companyfacts (first one found wins); values in reported units.
CONCEPTS = {
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet", "Revenue"],
    "operating_income": ["OperatingIncomeLoss", "ProfitLossFromOperatingActivities"],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],
    "d_and_a": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization", "DepreciationAmortizationAndAccretionNet",
                "DepreciationAndAmortisationExpense"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets",
              "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"],
    "capex_intangibles": ["PaymentsToAcquireIntangibleAssets"],
    "acquisitions": ["PaymentsToAcquireBusinessesNetOfCashAcquired"],
    "cfo": ["NetCashProvidedByUsedInOperatingActivities"],
    "sbc": ["ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"],
    "income_tax_paid": ["IncomeTaxesPaidNet", "IncomeTaxesPaid"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue"],
    "short_term_investments": ["ShortTermInvestments", "AvailableForSaleSecuritiesDebtSecuritiesCurrent"],
    "debt_current": ["LongTermDebtCurrent", "DebtCurrent", "ShortTermBorrowings"],
    "debt_noncurrent": ["LongTermDebtNoncurrent", "LongTermDebt"],
    "equity": ["StockholdersEquity"],
    "diluted_shares": ["WeightedAverageNumberOfDilutedSharesOutstanding"],
    "shares_outstanding": ["EntityCommonStockSharesOutstanding", "CommonStockSharesOutstanding"],
    "repurchases": ["PaymentsForRepurchaseOfCommonStock"],
    "loans_receivable": ["FinancingReceivableExcludingAccruedInterestAfterAllowanceForCreditLoss",
                         "LoansAndLeasesReceivableNetReportedAmount", "NotesReceivableNet"],
    "provision_credit_losses": ["ProvisionForLoanLeaseAndOtherLosses", "ProvisionForLoanAndLeaseLosses",
                                "FinancingReceivableCreditLossExpenseReversal"],
    "operating_lease_liability": ["OperatingLeaseLiability"],
}


def _ts() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def cik_for(ticker: str) -> str:
    r = requests.get("https://www.sec.gov/files/company_tickers.json", headers=_HEAD, timeout=30)
    r.raise_for_status()
    for row in r.json().values():
        if row["ticker"].upper() == ticker.upper():
            return f"{int(row['cik_str']):010d}"
    raise KeyError(f"{ticker} not found in SEC ticker map (non-US filer? use IR reports / exports)")


def edgar_snapshot(ticker: str, out_dir: Path, years: int = 6) -> Path:
    cik = cik_for(ticker)
    r = requests.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json", headers=_HEAD, timeout=60)
    r.raise_for_status()
    facts = r.json()
    ff = facts.get("facts", {})
    gaap = {**ff.get("ifrs-full", {}), **ff.get("us-gaap", {})}  # IFRS filers (20-F) fall back to ifrs-full
    dei = ff.get("dei", {})
    annual: dict[str, dict] = {}
    quarterly: dict[str, dict] = {}
    used: dict[str, str] = {}
    for key, names in CONCEPTS.items():
        for nm in names:
            src = gaap.get(nm) or dei.get(nm)
            if not src:
                continue
            units = src["units"]
            unit = next((u for u in ("USD", "EUR", "TWD", "shares") if u in units), next(iter(units)))
            pts = units[unit]
            fy = {}
            q = {}
            for p_ in pts:
                form = p_.get("form", "")
                if form not in ("10-K", "10-Q", "20-F", "10-K/A", "40-F"):
                    continue
                start, end = p_.get("start"), p_["end"]
                if start:
                    days = (dt.date.fromisoformat(end) - dt.date.fromisoformat(start)).days
                    if 350 <= days <= 380 and form.startswith(("10-K", "20-F", "40-F")):
                        fy[end] = p_["val"]
                    elif 80 <= days <= 100:
                        q[end] = p_["val"]
                else:  # instant
                    (fy if form.startswith(("10-K", "20-F", "40-F")) else q)[end] = p_["val"]
            if fy or q:
                used[key] = f"{nm} [{unit}]"
                for end, v in sorted(fy.items())[-years:]:
                    annual.setdefault(end, {})[key] = v
                for end, v in sorted(q.items())[-8:]:
                    quarterly.setdefault(end, {})[key] = v
                break
    snap = {
        "ticker": ticker.upper(), "cik": cik, "entity": facts.get("entityName"), "retrieved": _ts(),
        "source": f"SEC EDGAR XBRL companyfacts CIK{cik}", "type": "reported",
        "concepts_used": used, "annual": dict(sorted(annual.items())), "quarterly": dict(sorted(quarterly.items())),
        "note": "Quarterly flows are discrete-quarter values where filed (Q4 usually only in 10-K annual). "
                "Verify against the filing before using as an input.",
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"edgar_{dt.date.today()}.json"
    path.write_text(json.dumps(snap, indent=2))
    return path


def price_snapshot(ticker: str, out_dir: Path, yf_symbol: str | None = None, fx_to: str = "EUR") -> Path:
    import yfinance as yf

    sym = yf_symbol or ticker
    t = yf.Ticker(sym)
    info = {}
    try:
        info = t.info or {}
    except Exception as e:  # noqa: BLE001
        info = {"error": str(e)}
    hist = t.history(period="5y", auto_adjust=False)
    if len(hist):  # drop an empty trailing bar (e.g. Tokyo same-day row with NaN close)
        hist = hist[hist["Close"].notna()]
    last = hist.iloc[-1] if len(hist) else None
    ccy = info.get("currency") or "USD"
    fx = None
    if ccy != fx_to:
        fh = yf.Ticker(f"{ccy}{fx_to}=X").history(period="5d")
        fx = float(fh["Close"].iloc[-1]) if len(fh) else None
    closes = hist["Close"] if len(hist) else None
    snap = {
        "ticker": ticker.upper(), "yf_symbol": sym, "retrieved": _ts(), "source": "Yahoo Finance via yfinance",
        "type": "reported",
        "price": float(last["Close"]) if last is not None else None,
        "price_date": str(hist.index[-1].date()) if len(hist) else None,
        "currency": ccy, f"fx_{ccy}{fx_to}": fx,
        "market_cap": info.get("marketCap"), "shares_outstanding": info.get("sharesOutstanding"),
        "enterprise_value": info.get("enterpriseValue"),
        "high_52w": info.get("fiftyTwoWeekHigh"), "low_52w": info.get("fiftyTwoWeekLow"),
        "drawdown_from_5y_high": float(closes.iloc[-1] / closes.max() - 1) if closes is not None else None,
        "trailing_pe": info.get("trailingPE"), "forward_pe": info.get("forwardPE"),
        "ev_ebitda": info.get("enterpriseToEbitda"), "ev_revenue": info.get("enterpriseToRevenue"),
        "note": "Third-party market data; verify price date. Ratios are provider-defined (type: third_party).",
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"price_{dt.date.today()}.json"
    path.write_text(json.dumps(snap, indent=2, default=str))
    return path


def html_to_text(h: str) -> str:
    """HTML (incl. EDGAR .htm with inline XBRL) -> readable text: table rows become ' | '-joined lines."""
    import html as _h
    h = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", " ", h)
    h = re.sub(r"(?is)<ix:header>.*?</ix:header>", " ", h)
    h = re.sub(r"(?i)</t[dh]\s*>", " | ", h)
    h = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h[1-6])\s*>", "\n", h)
    h = re.sub(r"<[^>]+>", " ", h)
    h = _h.unescape(h).replace("\xa0", " ")
    h = re.sub(r"[ \t]+", " ", h)
    h = re.sub(r" ?\| ?(\| ?)+", " | ", h)
    lines = [ln.strip(" |") for ln in h.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(ln for ln in lines if ln.strip() or True)).strip()


def xlsx_to_text(file: Path) -> str:
    """Every sheet of a workbook as text: '## Sheet' then one ' | '-joined line per non-empty row (values, not formulas)."""
    from openpyxl import load_workbook
    wb = load_workbook(str(file), data_only=True, read_only=True)
    out = []
    for ws in wb.worksheets:
        out.append(f"## {ws.title}")
        for row in ws.iter_rows(values_only=True):
            vals = ["" if v is None else str(v) for v in row]
            if any(v.strip() for v in vals):
                while vals and not vals[-1].strip():
                    vals.pop()
                out.append(" | ".join(vals))
        out.append("")
    return "\n".join(out)


def extract_text(file: Path, out_dir: Path) -> Path:
    """PDF / DOCX / TXT → plain text (so agents can read filings, letters, transcripts)."""
    suf = file.suffix.lower()
    if suf == ".pdf":
        from pypdf import PdfReader

        rd = PdfReader(str(file))
        text = "\n\n".join(f"--- page {i + 1} ---\n{(p.extract_text() or '')}" for i, p in enumerate(rd.pages))
    elif suf == ".docx":
        import docx

        d = docx.Document(str(file))
        parts = [p.text for p in d.paragraphs]
        for t in d.tables:
            for row in t.rows:
                parts.append(" | ".join(c.text.strip() for c in row.cells))
        text = "\n".join(parts)
    elif suf in (".txt", ".md", ".csv"):
        text = file.read_text(errors="ignore")
    elif suf in (".htm", ".html", ".xhtml"):
        text = html_to_text(file.read_text(errors="ignore"))        # EDGAR exhibits (fix 2026-12-22)
    elif suf in (".xlsx", ".xlsm"):
        text = xlsx_to_text(file)                                    # IR data sheets (fix 2026-12-22)
    else:
        raise ValueError(f"unsupported file type {suf} (images: describe them or use macOS OCR)")
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{file.stem.replace(' ', '_')}.txt"
    header = f"# extracted from: {file}\n# extracted: {_ts()}\n\n"
    out.write_text(header + text)
    return out


def import_export(file: Path, out_dir: Path, provider: str) -> Path:
    """TIKR / Koyfin / Fiscal.ai CSV or XLSX → normalised JSON (line item × period), metric
    definitions preserved as given by the provider (type: third_party/adjusted)."""
    import pandas as pd

    if file.suffix.lower() in (".xlsx", ".xls"):
        sheets = pd.read_excel(file, sheet_name=None, header=None)
    else:
        sheets = {"csv": pd.read_csv(file, header=None)}
    out = {"provider": provider, "file": str(file), "imported": _ts(), "type": "third_party", "sheets": {}}
    for name, df in sheets.items():
        df = df.dropna(how="all").dropna(axis=1, how="all")
        if df.empty:
            continue
        # header row = first row with >= 3 period-like cells
        hdr_idx = 0
        for i in range(min(15, len(df))):
            row = df.iloc[i].astype(str)
            if sum(any(tok in c for tok in ("20", "FY", "LTM", "Q")) for c in row[1:]) >= 3:
                hdr_idx = i
                break
        header = [str(c) for c in df.iloc[hdr_idx].tolist()]
        rows = {}
        for i in range(hdr_idx + 1, len(df)):
            r = df.iloc[i].tolist()
            label = str(r[0]).strip()
            if not label or label == "nan":
                continue
            rows[label] = {header[j]: (None if pd.isna(r[j]) else r[j]) for j in range(1, len(r))}
        out["sheets"][str(name)] = {"periods": header[1:], "rows": rows}
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{provider}_{file.stem.replace(' ', '_')}.json"
    path.write_text(json.dumps(out, indent=2, default=str))
    return path
