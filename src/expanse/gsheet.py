"""Read your Google-Drive DCF workbooks into normalised inputs (companies/<T>/sheet_dcf.yaml).

    uv run expanse gsheet ACME ACME          # download (≈3 s), parse, write sheet_dcf.yaml, reproduction check
    uv run expanse gsheet --all             # every tab; sheet_dcf.yaml for tabs with a company folder
    uv run expanse gsheet ACME --file x.xlsx --book standard   # offline fallback

Two layouts:
  standard  revenue growth (5 cases × 5-year periods) × operating margin (5 cases, linear to a target year),
            tax / capex / D&A / ΔNWC as % of revenue, FCFF = NOPAT + D&A − capex − ΔNWC, 20 or 30 years,
            Gordon terminal value, WACC = CAPM; EV − debt + cash → value per share (× optional FX factor).
  serial    NOPAT_t = NOPAT_{t-1} × (1 + RR_t × ROIC_t) [× optional margin factor], FCFF = NOPAT × (1 − RR),
            40 years, WACC decaying ×0.995 a year after year 5, Gordon terminal value.

The parser is label-driven (row labels in column A, result labels in the results block), so moved rows and the
older 32-column layout are handled. Inputs are read as Google last calculated them. Hard-coded edits inside formulas
(e.g. `*1.05` on a margin cell) are detected by comparing the sheet's rows with the rule-based path and kept as
explicit `*_delta` / multiplier paths, and flagged.
"""
from __future__ import annotations

import datetime as dt
import io
import re
from pathlib import Path

import requests
import yaml
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from .io import company_dir, root

CASES = ["Highly Conservative", "Conservative", "Base", "Optimistic", "Highly Optimistic"]
EXPORT = "https://docs.google.com/spreadsheets/d/{id}/export?format=xlsx"


# ---------------------------------------------------------------- download

def config() -> dict:
    return yaml.safe_load((root() / "research" / "gsheet" / "config.yaml").read_text())


def download(book: str, cache_dir: Path | None = None) -> bytes:
    cfg = config()["workbooks"][book]
    r = requests.get(EXPORT.format(id=cfg["id"]), timeout=60)
    r.raise_for_status()
    if not r.content.startswith(b"PK"):
        raise RuntimeError(f"{book}: download is not an .xlsx (sharing switched off?). "
                           "Download it manually and use --file.")
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        (cache_dir / f"{book}.xlsx").write_bytes(r.content)
    return r.content


def tab_ticker(tab: str) -> str | None:
    name = re.sub(r"^DCF\s*", "", tab).strip()
    tm = config().get("tabmap", {})
    if name in tm:
        return tm[name]
    return name.upper().replace(" ", "-")


# ---------------------------------------------------------------- helpers

def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _r(x, n=6):
    return None if x is None else round(float(x), n)


class Tab:
    def __init__(self, wv, wf):
        self.v, self.f, self.title = wv, wf, wv.title
        self.maxc = min(wv.max_column, 60)
        self.maxr = min(wv.max_row, 120)

    def val(self, r, c):
        return self.v.cell(r, c).value

    def form(self, r, c):
        x = self.f.cell(r, c).value
        return x if isinstance(x, str) and x.startswith("=") else None

    def find(self, pred, cols=None, rows=None):
        for r in rows or range(1, self.maxr + 1):
            for c in cols or range(1, self.maxc + 1):
                x = self.val(r, c)
                if isinstance(x, str) and pred(x.strip()):
                    return r, c
        return None

    def right_num(self, r, c, span=8):
        for cc in range(c + 1, c + 1 + span):
            n = _num(self.val(r, cc))
            if n is not None:
                return n, cc
        return None, None

    def label_rows(self, col=1):
        return {r: str(self.val(r, col)).strip() for r in range(1, self.maxr + 1)
                if isinstance(self.val(r, col), str)}


def _case_table(t: Tab, header_pred, ncols_max=10):
    """Rows of the 5 cases under a header; returns (periods, {case: [values]}, header_row)."""
    h = t.find(header_pred, cols=[1])
    if not h:
        return None, None, None
    hr = h[0]
    per_row = hr + 1
    periods = []
    for c in range(2, 2 + ncols_max):
        x = t.val(per_row, c)
        if isinstance(x, str) and re.search(r"year", x, re.I):
            nums = [int(n) for n in re.findall(r"\d+", x)]
            periods.append((c, nums))
    out = {}
    for r in range(hr + 1, hr + 9):
        lab = t.val(r, 1)
        if isinstance(lab, str) and lab.strip() in CASES:
            out[lab.strip()] = [_num(t.val(r, c)) for c, _ in periods]
    return periods, out, hr


def _results_block(t: Tab) -> dict:
    labels = {"ev": "Implied Enterprise Value", "debt": "- Debt", "cash": "+ Cash", "equity": "Implied Value",
              "shares": "Shares Outstanding", "value_ps": "Implied Share Price", "price": "Current Share Price",
              "upside": "Implied Upside / (Downside)"}
    out, cells = {}, {}
    alt = {"shares": ("Shares Outstanding", "Fully Diluted Share Count", "Diluted Shares Outstanding", "Share Count")}
    for k, lab in labels.items():
        opts = alt.get(k, (lab,))
        p = t.find(lambda s, opts=opts: s in opts, rows=range(1, 30))
        if p:
            n, cc = t.right_num(*p)
            out[k] = n
            cells[k] = (p[0], cc)
    # FX / unit factor on the share price formula, e.g. =(O10/O11)*1.38
    mult = 1.0
    if "value_ps" in cells and cells["value_ps"][1]:
        fm = t.form(*cells["value_ps"]) or ""
        m = re.search(r"\)?\s*\*\s*([\d.]+)\s*$", fm)
        if m and "/" in fm:
            mult = float(m.group(1))
    out["price_multiplier"] = mult
    if "ev" in cells and cells["ev"][1]:
        out["ev_formula"] = t.form(*cells["ev"])
    return out


def _wacc_block(t: Tab, label_col: int, value_col: int) -> dict:
    want = {"debt": ("Total Long-Term Debt", "Debt"), "cost_of_debt": ("Cost of Debt",), "tax": ("Tax Rate",),
            "equity_mv": ("Market Value of Equity",), "rf": ("Risk Free Rate",), "beta": ("Beta",),
            "market_return": ("Expected Market Return",), "wacc": ("WACC",)}
    top = t.find(lambda s: s.startswith("Weighted Average Cost of Capital") or s == "Current Weighted Average Cost of Capital",
                 cols=list(range(1, 8)))
    r0 = top[0] if top else 50
    out = {}
    for r in range(r0, min(r0 + 25, t.maxr + 1)):
        lab = t.val(r, label_col)
        if not isinstance(lab, str):
            continue
        s = lab.strip()
        for k, opts in want.items():
            if k in out:
                continue
            if any(s == o or s.startswith(o + " (") for o in opts):
                out[k] = _num(t.val(r, value_col))
    return out


# ---------------------------------------------------------------- standard layout

def parse_standard(t: Tab) -> dict:
    flags: list[str] = []
    rows = t.label_rows(1)
    sel_g = t.val(5, 1) if t.val(5, 1) in CASES else "Base"
    sel_m = t.val(8, 1) if t.val(8, 1) in CASES else "Base"
    periods, gcases, _ = _case_table(t, lambda s: s.startswith("Revenue Growth Assumptions"))
    mper, mcases, mhr = _case_table(t, lambda s: "Assumptions" in s and not s.startswith("Revenue")
                                    and ("Margin" in s or "EBIT" in s), ncols_max=6)
    margin_label = t.val(mhr, 1) if mhr else None
    # timeline rows
    year_row = next(r for r, s in rows.items() if s.startswith("Millions"))
    idx_row = year_row - 1
    first_c = next(c for c in range(2, t.maxc + 1) if _num(t.val(idx_row, c)) == 1.0)
    last_c = max(c for c in range(first_c, t.maxc + 1) if _num(t.val(idx_row, c)) is not None)
    N = int(_num(t.val(idx_row, last_c)))
    years = [int(_num(t.val(year_row, c))) for c in range(first_c, last_c + 1)]
    after = {r: s for r, s in rows.items() if r > year_row}

    def row_of(pred, start=year_row):
        return next((r for r, s in sorted(after.items()) if r > start and pred(s)), None)

    r_rev = row_of(lambda s: s == "Revenue" or s.startswith("Revenue"))
    r_yoy = row_of(lambda s: s.startswith("YoY"), r_rev)
    r_oi = row_of(lambda s: not s.startswith(("5-year", "YoY", "As %", "Revenue")) and "Tax" not in s, r_yoy)
    r_m = row_of(lambda s: s.startswith("As % of Revenue"), r_oi)
    r_tax = row_of(lambda s: s.startswith("Tax Rate"), r_m)
    r_nopat = row_of(lambda s: "NOPAT" in s, r_tax)
    r_capex = row_of(lambda s: "CapEx" in s, r_nopat)
    r_da = row_of(lambda s: "Depreciation" in s, r_nopat)
    r_nwc = row_of(lambda s: "NWC" in s or "Working Capital" in s, r_nopat)
    r_fcf = row_of(lambda s: s.startswith("Free Cash Flow"), r_nopat)
    r_pv = row_of(lambda s: s.startswith("Present Value of Free"), r_fcf)
    pct = lambda r: r + 1 if r and str(t.val(r + 1, 1)).startswith("As %") else None  # noqa: E731
    fc = range(first_c, last_c + 1)
    get = lambda r: [_num(t.val(r, c)) for c in fc] if r else None  # noqa: E731

    rev = get(r_rev)
    growth = get(r_yoy)
    margin = get(r_m)
    tax = get(r_tax)
    capex = get(pct(r_capex))
    da = get(pct(r_da))
    nwc = get(pct(r_nwc))
    fcf = get(r_fcf)
    pv = get(r_pv)
    # sign convention of D&A row ("+ D&A" vs "- D&A" label; both are added back in FCF formula)
    fcf_form = t.form(r_fcf, first_c) or ""
    # history (base year = column before first forecast)
    base_c = first_c - 1
    hist = {}
    for c in range(2, first_c):
        y = _num(t.val(year_row, c))
        if y is None:
            continue
        hist[int(y)] = {"revenue": _num(t.val(r_rev, c)), "operating_income": _num(t.val(r_oi, c)),
                        "margin": _num(t.val(r_m, c)), "tax": _num(t.val(r_tax, c)) if r_tax else None,
                        "capex": _num(t.val(r_capex, c)) if r_capex else None,
                        "da": _num(t.val(r_da, c)) if r_da else None,
                        "d_nwc": _num(t.val(r_nwc, c)) if r_nwc else None}
    base_rev = _num(t.val(r_rev, base_c))
    # terminal + wacc
    p = t.find(lambda s: s.startswith("Terminal Growth Rate"))
    tgr = t.right_num(*p)[0] if p else None
    p = t.find(lambda s: s == "WACC", rows=range(15, 25))
    wacc_v = t.right_num(*p)[0] if p else None
    p = t.find(lambda s: s.startswith("Present Value of Terminal"))
    pv_tv = t.right_num(*p)[0] if p else None
    wb = _wacc_block(t, 1, 2)
    res = _results_block(t)

    # rule-based paths and detected hard-coded deltas (selected case)
    gsel = gcases.get(sel_g) if gcases else None
    per_year_g = []
    for i in range(1, N + 1):
        k = next((j for j, (_, nums) in enumerate(periods) if len(nums) >= 2 and nums[0] <= i <= nums[1]),
                 len(periods) - 1)
        per_year_g.append(gsel[k] if gsel else None)
    g_delta = [_r((growth[i] or 0) - (per_year_g[i] or 0), 8) for i in range(N)]
    m_target = mcases.get(sel_m)[0] if mcases and mcases.get(sel_m) else margin[-1]
    m_y1 = margin[0]
    lerp = [m_y1 + (m_target - m_y1) * i / (N - 1) for i in range(N)]
    m_delta = [_r(margin[i] - lerp[i], 8) for i in range(N)]
    if any(abs(x) > 1e-6 for x in g_delta):
        flags.append("growth row differs from the case table in some years (hard-coded edits kept as growth_delta)")
    if max(abs(x) for x in m_delta) > 1e-5:
        bad = [years[i] for i in range(N) if abs(m_delta[i]) > 1e-5]
        flags.append(f"margin row differs from the linear rule in {len(bad)} years ({bad[0]}–{bad[-1]}; e.g. hard-coded "
                     f"multipliers or a wrong reference). Kept as margin_delta, max {max(m_delta, key=abs):+.2%}")
    if margin_label and re.search(r"non-?gaap|sbc", margin_label, re.I):
        flags.append(f"margin label '{margin_label.strip()}': check SBC is costed (no dilution modelled in the sheet)")
    if "-" not in fcf_form or "+" not in fcf_form:
        flags.append(f"unusual FCF formula {fcf_form}")
    return {
        "layout": "standard", "tab": t.title, "currency_label": t.val(year_row, 1),
        "first_year": years[0], "horizon": N,
        "selected": {"growth": sel_g, "margin": sel_m},
        "growth_cases": {"periods": [nums for _, nums in periods], **{k: v for k, v in (gcases or {}).items()}},
        "margin_cases": {k: v[0] for k, v in (mcases or {}).items()},
        "margin_label": margin_label.strip() if margin_label else None,
        "margin_y1": _r(m_y1, 8),
        "paths": {"growth_delta": g_delta, "margin_delta": m_delta, "tax": [_r(x, 8) for x in tax],
                  "capex_pct": [_r(x, 8) for x in capex], "da_pct": [_r(x, 8) for x in da],
                  "nwc_pct": [_r(x, 8) for x in nwc]},
        "base": {"year": years[0] - 1, "revenue": base_rev},
        "terminal_growth": tgr,
        "wacc": {"value": wacc_v, **wb},
        "balance": {k: res.get(k) for k in ("debt", "cash", "shares", "price", "price_multiplier")},
        "sheet": {"ev": res.get("ev"), "equity": res.get("equity"), "value_ps": res.get("value_ps"),
                  "upside": res.get("upside"), "pv_tv": pv_tv, "ev_formula": res.get("ev_formula"),
                  "revenue": [_r(x, 3) for x in rev], "fcf": [_r(x, 3) for x in fcf], "pv": [_r(x, 3) for x in pv]},
        "history": hist,
        "flags": flags,
    }


# ---------------------------------------------------------------- serial layout

def parse_serial(t: Tab) -> dict:
    flags: list[str] = []
    rows = t.label_rows(1)
    sel_rr = t.val(5, 1) if t.val(5, 1) in CASES else "Base"
    sel_ro = t.val(8, 1) if t.val(8, 1) in CASES else "Base"
    per, rr_cases, _ = _case_table(t, lambda s: "Reinvestment Rate Assumptions" in s)
    per2, roic_cases, _ = _case_table(t, lambda s: "ROIC Assumptions" in s)
    year_row = next(r for r, s in rows.items() if s.startswith("Millions"))
    idx_row = year_row - 1
    first_c = next(c for c in range(2, t.maxc + 1) if _num(t.val(idx_row, c)) == 1.0)
    last_c = max(c for c in range(first_c, t.maxc + 1) if _num(t.val(idx_row, c)) is not None)
    N = int(_num(t.val(idx_row, last_c)))
    years = [int(_num(t.val(year_row, c))) for c in range(first_c, last_c + 1)]

    def row_of(pred):
        return next((r for r, s in sorted(rows.items()) if r > year_row and pred(s)), None)

    r_ebit = row_of(lambda s: "EBIT" in s or "Operating Income" in s)
    r_tax = row_of(lambda s: "Tax Rate" in s)
    r_nopat = row_of(lambda s: "NOPAT" in s)
    r_reinv = row_of(lambda s: "Net Reinvestment" in s and s.startswith("-"))
    r_fcf = row_of(lambda s: s.startswith("Free Cash Flow"))
    r_pv = row_of(lambda s: s.startswith("Present Value of Free"))
    r_rr = row_of(lambda s: s == "Reinvestment Rate")
    r_roic = row_of(lambda s: s == "ROIC")
    r_w = row_of(lambda s: s.startswith("WACC"))
    r_gorg = row_of(lambda s: s.lower().startswith("g organic"))
    if r_gorg:
        flags.append("sheet still has a separate 'g organic' row (double count with RR × ROIC)")
    a0 = 2  # assumption rows: column B = year 1
    rr = [_num(t.val(r_rr, a0 + i)) for i in range(N)]
    ro = [_num(t.val(r_roic, a0 + i)) for i in range(N)]
    w = [_num(t.val(r_w, a0 + i)) for i in range(N)]
    nopat = [_num(t.val(r_nopat, first_c + i)) for i in range(N)]
    fcf = [_num(t.val(r_fcf, first_c + i)) for i in range(N)]
    pv = [_num(t.val(r_pv, first_c + i)) for i in range(N)]
    # hard-coded NOPAT factor in the growth formula, e.g. =B36*(1+B48)*1.003487
    mult = []
    for i in range(N):
        fm = t.form(r_nopat, first_c + i) or ""
        m = re.search(r"\)\s*\*\s*([\d.]+)\s*$", fm)
        mult.append(float(m.group(1)) if m else 1.0)
    if any(abs(x - 1) > 1e-9 for x in mult):
        flags.append(f"NOPAT growth formula carries a hard-coded factor ×{max(mult):.6g} (margin expansion); kept as nopat_factor")
    if r_gorg:
        go = [_num(t.val(r_gorg, a0 + i)) or 0.0 for i in range(N)]
    else:
        go = [0.0] * N
    w_rel = [_r(x / w[0], 10) for x in w]
    base_c = first_c - 1
    p = t.find(lambda s: s.startswith("Terminal Growth Rate"))
    tgr = t.right_num(*p)[0] if p else None
    p = t.find(lambda s: s.startswith("Present Value of Terminal"))
    pv_tv = t.right_num(*p)[0] if p else None
    res = _results_block(t)
    # WACC block lives in columns E (label) / H (value) in the serial layout
    wb = _wacc_block(t, 5, 8)
    if not wb.get("beta"):
        wb = _wacc_block(t, 1, 2)
    hist = {}
    for lab, key in (("ROIC (", "roic_last"), ("Average ROIC", "roic_avg"), ("Reinvestment Rate (", "rr_last"),
                     ("Average Reinvestment", "rr_avg"), ("Avg. Reinvestment", "rr_avg"), ("Invested Capital (a", "invested_capital")):
        r = next((r for r, s in rows.items() if lab in s), None)
        if r:
            hist[key] = _num(t.val(r, 2))
    rr_check = [(rr_cases.get(sel_rr) or [None])[0], (roic_cases.get(sel_ro) or [None])[0]]
    return {
        "layout": "serial", "tab": t.title, "currency_label": t.val(year_row, 1),
        "first_year": years[0], "horizon": N,
        "selected": {"rr": sel_rr, "roic": sel_ro},
        "rr_cases": {"periods": [nums for _, nums in per], **rr_cases},
        "roic_cases": {"periods": [nums for _, nums in per2], **roic_cases},
        "paths": {"rr": [_r(x, 8) for x in rr], "roic": [_r(x, 8) for x in ro], "wacc_rel": w_rel,
                  "nopat_factor": mult, "g_organic": go},
        "base": {"year": years[0] - 1, "ebit": _num(t.val(r_ebit, base_c)), "tax": _num(t.val(r_tax, base_c)),
                 "nopat": _num(t.val(r_nopat, base_c)), "ebit_formula": t.form(r_ebit, base_c)},
        "terminal_growth": tgr,
        "wacc": {"value": w[0], "decay": _r(w[5] / w[4], 6) if N > 5 and w[4] else None, **wb},
        "balance": {k: res.get(k) for k in ("debt", "cash", "shares", "price", "price_multiplier")},
        "sheet": {"ev": res.get("ev"), "equity": res.get("equity"), "value_ps": res.get("value_ps"),
                  "upside": res.get("upside"), "pv_tv": pv_tv, "ev_formula": res.get("ev_formula"),
                  "nopat": [_r(x, 3) for x in nopat], "fcf": [_r(x, 3) for x in fcf], "pv": [_r(x, 3) for x in pv]},
        "history": hist, "check_first_case_values": rr_check,
        "flags": flags,
    }


# ---------------------------------------------------------------- workbook level

def parse_workbook(content: bytes, book: str) -> dict[str, dict]:
    wv = load_workbook(io.BytesIO(content), data_only=True)
    wf = load_workbook(io.BytesIO(content), data_only=False)
    out = {}
    for ws in wv.worksheets:
        t = Tab(ws, wf[ws.title])
        tick = tab_ticker(ws.title)
        if tick is None:
            continue
        try:
            d = parse_serial(t) if book == "serial" else parse_standard(t)
        except Exception as e:  # noqa: BLE001
            out[tick] = {"layout": book, "tab": ws.title, "error": f"{type(e).__name__}: {e}"}
            continue
        if d["sheet"].get("value_ps") is None:
            d.setdefault("flags", []).append("no calculated share price (empty template?)")
        out[tick] = d
    return out


def run(tickers: list[str] | None, all_tabs: bool = False, files: dict[str, Path] | None = None,
        write: bool = True) -> dict:
    """Download/parse both workbooks; write sheet_dcf.yaml for requested tickers. Returns {ticker: {book: parsed}}."""
    from .sheet_models import reproduce

    today = dt.date.today()
    cache = root() / "research" / "gsheet" / str(today)
    parsed: dict[str, dict] = {}
    for book in config()["workbooks"]:
        if files and book in files:
            content = Path(files[book]).read_bytes()
        elif files:
            continue
        else:
            content = download(book, cache)
        for tick, d in parse_workbook(content, book).items():
            parsed.setdefault(tick, {})[book] = d
    want = [t.upper() for t in tickers or []]
    resolved = {}
    for tick, books in parsed.items():
        cd = company_dir(tick)
        hit = all_tabs or tick in want or cd.name in want or tick.split("-")[0] in [w.split("-")[0] for w in want]
        if not hit:
            continue
        for book, d in books.items():
            if "error" not in d and d["sheet"].get("value_ps") is not None:
                d["reproduction"] = reproduce(d)
        resolved[tick] = books
        if write and cd.exists():
            doc = {"ticker": cd.name, "retrieved": str(today), "source": "your Google-Drive DCF workbooks "
                   "(research/gsheet/config.yaml); parsed by expanse gsheet — do not edit by hand", **books}
            (cd / "sheet_dcf.yaml").write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=120))
    if write:
        cache.mkdir(parents=True, exist_ok=True)
        idx = {t: {b: {"tab": d.get("tab"), "value_ps": (d.get("sheet") or {}).get("value_ps"),
                       "price": (d.get("balance") or {}).get("price"),
                       "repro_gap": (d.get("reproduction") or {}).get("gap"),
                       "error": d.get("error"), "flags": d.get("flags")} for b, d in bs.items()}
               for t, bs in parsed.items()}
        (cache / "index.yaml").write_text(yaml.safe_dump(idx, sort_keys=True, allow_unicode=True, width=140))
    return resolved


def col(c: int) -> str:
    return get_column_letter(c)
