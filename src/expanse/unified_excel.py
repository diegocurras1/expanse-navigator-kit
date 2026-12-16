"""Unified-model workbook: your layout with live formulas (base case), plus scenario / sensitivity values.

Sheets:
  Summary      headline (values from the engine): value, upside, long-run IRR, 5y/10y return, scenarios, three-way
  <Main> DCF   LIVE FORMULAS in your structure for the Base case of the main model (edit the yellow cells)
  Cross DCF    same for the cross-check model (if any)
  Scenarios    per scenario (values)
  Sensitivity  grids (values)
  Inputs       facts, roll-forward, overrides, contrast (with sources)
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter as L

BOLD = Font(bold=True)
INPUT = PatternFill("solid", fgColor="FFF2CC")
HEAD = PatternFill("solid", fgColor="DDEBF7")


def _hdr(ws, r, c, v):
    x = ws.cell(r, c, v)
    x.font = BOLD
    x.fill = HEAD
    return x


def _inp(ws, r, c, v):
    x = ws.cell(r, c, float(v) if isinstance(v, (int, float, np.floating)) else v)
    x.fill = INPUT
    return x


def _dcf_sheet(ws, m, title: str):
    """Write the base case of model m with live formulas. Returns the cell holding value/share."""
    z = np.array([0.0])
    A, B = m.paths(z, z)
    A, B = A[0], B[0]
    N = m.N
    ws["A1"] = title
    ws["A1"].font = BOLD
    # balance + WACC block
    rows = [("Debt", m.debt), ("Cash", m.cash), ("Other claims (minorities, earn-outs, holdbacks)", m.claims),
            ("Diluted shares (m)", m.shares), ("Reporting → price currency", m.mult), ("Price", m.price),
            ("Risk-free rate", m.wacc_detail.get("rf")), ("Beta", m.wacc_detail.get("beta")),
            ("Expected market return", m.wacc_detail.get("market_return")),
            ("Cost of debt", m.wacc_detail.get("cost_of_debt")), ("Tax rate (WACC)", m.wacc_detail.get("tax")),
            ("Terminal growth", m.tgr)]
    ref = {}
    for i, (lab, v) in enumerate(rows, start=3):
        ws.cell(i, 1, lab)
        if v is not None:
            _inp(ws, i, 2, v)
        ref[lab] = f"$B${i}"
    r = 3 + len(rows)
    ws.cell(r, 1, "Market value of equity")
    ws.cell(r, 2, f"={ref['Price']}/{ref['Reporting → price currency']}*{ref['Diluted shares (m)']}")
    ref["E"] = f"$B${r}"
    r += 1
    ws.cell(r, 1, "Cost of equity")
    ws.cell(r, 2, f"={ref['Risk-free rate']}+{ref['Beta']}*({ref['Expected market return']}-{ref['Risk-free rate']})")
    ref["ke"] = f"$B${r}"
    r += 1
    ws.cell(r, 1, "WACC (year 1)")
    if m.wacc_detail.get("method") == "override":
        _inp(ws, r, 2, m.W1)
    else:
        ws.cell(r, 2, f"={ref['E']}/({ref['E']}+{ref['Debt']})*{ref['ke']}+{ref['Debt']}/({ref['E']}+{ref['Debt']})"
                      f"*{ref['Cost of debt']}*(1-{ref['Tax rate (WACC)']})")
    ref["W"] = f"$B${r}"
    r0 = r + 2
    # timeline
    _hdr(ws, r0, 1, "Year")
    _hdr(ws, r0, 2, m.base_year)
    for t in range(1, N + 1):
        _hdr(ws, r0, 2 + t, m.base_year + t)
    ws.cell(r0 + 1, 1, "t")
    for t in range(1, N + 1):
        ws.cell(r0 + 1, 2 + t, t)
    C = lambda t: L(2 + t)  # noqa: E731
    T = r0 + 1
    if m.layout == "standard":
        R = {k: r0 + 2 + i for i, k in enumerate(
            ["growth", "revenue", "margin", "ebit", "tax", "nopat", "capex", "da", "nwc", "fcf", "disc", "pv"])}
        labels = {"growth": "Revenue growth", "revenue": "Revenue", "margin": "Operating margin", "ebit": "Operating income",
                  "tax": "Tax rate", "nopat": "NOPAT", "capex": "CapEx % rev", "da": "D&A % rev", "nwc": "ΔNWC % rev",
                  "fcf": "Free cash flow (NOPAT + D&A − CapEx − ΔNWC)", "disc": "Discount factor", "pv": "PV of FCF"}
        for k, rr in R.items():
            ws.cell(rr, 1, labels[k])
        _inp(ws, R["revenue"], 2, m.base)
        CX = np.atleast_2d(m.capex_for(A))[0]      # per-case capex (capex_follows_growth), else the capex path
        for t in range(1, N + 1):
            c, p = C(t), C(t - 1)
            _inp(ws, R["growth"], 2 + t, A[t - 1])
            ws[f"{c}{R['revenue']}"] = f"={p}{R['revenue']}*(1+{c}{R['growth']})"
            _inp(ws, R["margin"], 2 + t, B[t - 1])
            ws[f"{c}{R['ebit']}"] = f"={c}{R['revenue']}*{c}{R['margin']}"
            _inp(ws, R["tax"], 2 + t, m.tax[t - 1])
            ws[f"{c}{R['nopat']}"] = f"={c}{R['ebit']}*(1-{c}{R['tax']})"
            _inp(ws, R["capex"], 2 + t, CX[t - 1])
            _inp(ws, R["da"], 2 + t, m.da[t - 1])
            _inp(ws, R["nwc"], 2 + t, float(m.nwc_at(np.array([0.0]))[0][t - 1]))
            ws[f"{c}{R['fcf']}"] = (f"={c}{R['nopat']}+{c}{R['revenue']}*{c}{R['da']}-{c}{R['revenue']}*{c}{R['capex']}"
                                    f"-{c}{R['revenue']}*{c}{R['nwc']}")
            ws[f"{c}{R['disc']}"] = f"=(1+{ref['W']})^{c}{T}"
            ws[f"{c}{R['pv']}"] = f"={c}{R['fcf']}/{c}{R['disc']}"
        last = R["pv"]
        tvw = ref["W"]
        tvw_last = ref["W"]
    else:
        R = {k: r0 + 2 + i for i, k in enumerate(
            ["rr", "roic", "factor", "growth", "nopat", "reinv", "fcf", "wrel", "w", "disc", "pv"])}
        labels = {"rr": "Reinvestment rate", "roic": "ROIC", "factor": "NOPAT factor (sheet)", "growth": "g = RR × ROIC",
                  "nopat": "NOPAT", "reinv": "Net reinvestment", "fcf": "FCFF = NOPAT × (1 − RR)",
                  "wrel": "WACC path (× year-1)", "w": "WACC", "disc": "Discount factor", "pv": "PV of FCFF"}
        for k, rr_ in R.items():
            ws.cell(rr_, 1, labels[k])
        _inp(ws, R["nopat"], 2, m.base)
        W = m.W1 * m.wrel
        for t in range(1, N + 1):
            c, p = C(t), C(t - 1)
            _inp(ws, R["rr"], 2 + t, A[t - 1])
            _inp(ws, R["roic"], 2 + t, B[t - 1])
            _inp(ws, R["factor"], 2 + t, float(m.factor[t - 1] * (1 + m.g_org[t - 1] / (1 + A[t - 1] * B[t - 1]))))
            ws[f"{c}{R['growth']}"] = f"={c}{R['rr']}*{c}{R['roic']}"
            ws[f"{c}{R['nopat']}"] = f"={p}{R['nopat']}*(1+{c}{R['growth']})*{c}{R['factor']}"
            ws[f"{c}{R['reinv']}"] = f"={c}{R['nopat']}*{c}{R['rr']}"
            ws[f"{c}{R['fcf']}"] = f"={c}{R['nopat']}-{c}{R['reinv']}"
            _inp(ws, R["wrel"], 2 + t, float(W[t - 1] / m.W1))
            ws[f"{c}{R['w']}"] = f"={ref['W']}*{c}{R['wrel']}"
            ws[f"{c}{R['disc']}"] = f"=(1+{c}{R['w']})^{c}{T}"
            ws[f"{c}{R['pv']}"] = f"={c}{R['fcf']}/{c}{R['disc']}"
        last = R["pv"]
        tvw = ref["W"]
        tvw_last = f"{C(N)}{R['w']}"
    r = last + 2
    cN = C(N)
    ws.cell(r, 1, "Terminal value")
    ws.cell(r, 2, f"={cN}{R['fcf']}*(1+{ref['Terminal growth']})/({tvw_last}-{ref['Terminal growth']})")
    ws.cell(r + 1, 1, "PV of terminal value")
    ws.cell(r + 1, 2, f"=B{r}/(1+{tvw})^{N}")
    ws.cell(r + 2, 1, "Enterprise value")
    ws.cell(r + 2, 2, f"=SUM({C(1)}{last}:{cN}{last})+B{r + 1}")
    ws.cell(r + 3, 1, "Equity value")
    ws.cell(r + 3, 2, f"=B{r + 2}-{ref['Debt']}+{ref['Cash']}-{ref['Other claims (minorities, earn-outs, holdbacks)']}")
    ws.cell(r + 4, 1, "Value per share (price currency)")
    ws.cell(r + 4, 2, f"=B{r + 3}/{ref['Diluted shares (m)']}*{ref['Reporting → price currency']}")
    ws.cell(r + 4, 1).font = BOLD
    ws.cell(r + 5, 1, "Upside to value")
    ws.cell(r + 5, 2, f"=B{r + 4}/{ref['Price']}-1")
    ws.column_dimensions["A"].width = 48
    return f"B{r + 4}"


def _equity_sheet(ws, m, t: str):
    """Equity / NAV model, Base case: the projected lines per year with live discounting formulas."""
    from .equity_models import METHOD_LABEL
    rows = m.rows(0.0)
    N = m.N
    ws["A1"] = f"{t} — {METHOD_LABEL.get(m.method, m.method)}, Base case"
    ws["A1"].font = BOLD
    ws["A2"] = "Cost of equity"
    _inp(ws, 2, 2, m.W1)
    ws["A3"] = "Terminal growth"
    _inp(ws, 3, 2, m.tgr)
    _hdr(ws, 5, 1, "Year")
    for j in range(N):
        _hdr(ws, 5, 2 + j, m.base_year + 1 + j)
    r = 6
    ref = {}
    for k, vals in rows.items():
        ws.cell(r, 1, k)
        for j, x in enumerate(vals[:N]):
            ws.cell(r, 2 + j, float(x) if x == x else None)
        ref[k] = r
        r += 1
    flow = "distributable" if "distributable" in ref else ("dividend_ps" if "dividend_ps" in ref else None)
    if flow:
        ws.cell(r, 1, "discount factor (live)").font = BOLD
        for j in range(N):
            ws.cell(r, 2 + j, f"=1/(1+$B$2)^{j + 1}")
        ws.cell(r + 1, 1, "PV of the flow (live)").font = BOLD
        for j in range(N):
            c = L(2 + j)
            ws.cell(r + 1, 2 + j, f"={c}{ref[flow]}*{c}{r}")
        ws.cell(r + 2, 1, "sum of PV, years 1-30 (live)").font = BOLD
        ws.cell(r + 2, 2, f"=SUM(B{r + 1}:{L(1 + N)}{r + 1})")
    ws.column_dimensions["A"].width = 36


def write_unified_workbook(path: Path, t: str, R: dict, res: dict) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    w = res["weighted"]["central"]
    m = res["market"]
    rows = [("Ticker", t), ("Model", (f"decision model · {R['main'].method}" if R["main"].layout in ("equity", "nav") else f"unified · main {R['main'].layout} (the user)")
                            + (f" · cross-check {R['models'][1][0].layout} ({R['models'][1][0].source}) "
                               f"{R['models'][1][1]:.0%}" if len(R["models"]) > 1 else "")),
            ("Price", f"{m['price']:,.2f} {m['currency']} ({m['price_date']})"),
            ("WACC year 1", m["wacc"]), ("Terminal growth", m["terminal_growth"]),
            ("Value / share (prob-weighted)", w["value_today"]), ("Upside to value", w["upside_to_value"]),
            ("Long-run implied return (EUR)", res["irr_long_run_eur"]),
            ("5y return (EUR, prob-weighted)", w["cagr_5y_eur"]), ("10y return (EUR)", w["cagr_10y_eur"]),
            ("P(5y > 15%)", res["monte_carlo"].get("p_gt_hurdle_5y")),
            ("Price for 15% 5y", res["buyzone"].get("price_for_15pct")),
            ("your sheet as built: value / price",
             f"{R['sheet']['value_ps']:,.2f} / {R['sheet']['price']}" if R["sheet"].get("value_ps") is not None
             else "none (main model Expanse-built in your structure)"),
            ("Expanse engine central (5y EUR)", (R["engine"] or {}).get("central_5y_eur"))]
    for i, (k, v) in enumerate(rows, 1):
        ws.cell(i, 1, k).font = BOLD
        ws.cell(i, 2, v)
    ws.column_dimensions["A"].width = 40
    ws.column_dimensions["B"].width = 60
    if R["main"].layout in ("equity", "nav"):
        _equity_sheet(wb.create_sheet("Main model"), R["main"], t)
        wb.save(path)
        return path
    _dcf_sheet(wb.create_sheet("Main DCF"), R["main"], f"{t} — main model ({R['main'].layout}), Base case, live formulas")
    if len(R["models"]) > 1:
        x = R["models"][1][0]
        _dcf_sheet(wb.create_sheet("Cross DCF"), x, f"{t} — cross-check ({x.layout}, {x.source}), Base case")
    # CIO view: your model + all proposals (live formulas)
    try:
        from . import unified as U
        u_ = R["u"]
        props = [c for c in (u_.get("contrast") or []) if c.get("proposed") and c.get("cio") is not False]
        if props:
            _, _, cm, _ = U.build_models(t, u_, [o for c in props for o in (c.get("apply") or [])])
            ws2 = wb.create_sheet("CIO DCF")
            _dcf_sheet(ws2, cm, f"{t} — CIO view (your model + proposals: {'; '.join(c['name'] for c in props)}), Base case, live formulas")
    except Exception as e:  # noqa: BLE001
        wb.create_sheet("CIO DCF").cell(1, 1, f"CIO view unavailable: {e}")
    # Engine view (values: the engine is a separate model; its own workbook is in the engine run folder)
    try:
        from .dcf_tables import engine_table
        et = engine_table(t)
        if et and et["cases"].get("Base", {}).get("rows"):
            ws3 = wb.create_sheet("Engine (values)")
            ws3.cell(1, 1, f"{t} — Expanse engine, Base scenario (values; live formulas in the engine run's model.xlsx)").font = BOLD
            rows_ = et["cases"]["Base"]["rows"]
            keys = [k for k in rows_ if k != "year"]
            _hdr(ws3, 3, 1, "Year")
            for j, y in enumerate(rows_["year"], 2):
                _hdr(ws3, 3, j, y)
            for i, k in enumerate(keys, 4):
                ws3.cell(i, 1, k.replace("_", " "))
                for j, x in enumerate(rows_[k], 2):
                    ws3.cell(i, j, x)
    except Exception:  # noqa: BLE001
        pass
    s = wb.create_sheet("Scenarios")
    hd = ["Scenario", "p", "Value/share", "Upside", "5y EUR", "10y EUR"]
    for j, h in enumerate(hd, 1):
        _hdr(s, 1, j, h)
    for i, (k, v) in enumerate(res["scenarios"].items(), 2):
        c = v["central"]
        for j, x in enumerate([k, v["probability"], c["value_today"], c["upside_to_value"], c["cagr_5y_eur"], c["cagr_10y_eur"]], 1):
            s.cell(i, j, x)
    g = wb.create_sheet("Sensitivity")
    r = 1
    for name, grid in res["sensitivities"].items():
        _hdr(g, r, 1, name)
        r += 1
        if isinstance(next(iter(grid.values())), dict):
            cols = list(next(iter(grid.values())).keys())
            for j, cname in enumerate(cols, 2):
                _hdr(g, r, j, cname)
            for rk, row in grid.items():
                r += 1
                g.cell(r, 1, rk)
                for j, cname in enumerate(cols, 2):
                    g.cell(r, j, row[cname])
        else:
            for rk, v in grid.items():
                g.cell(r, 1, rk)
                g.cell(r, 2, v)
                r += 1
        r += 2
    ip = wb.create_sheet("Inputs")
    u = R["u"]
    r = 1
    for sect in ("facts", "roll_forward"):
        _hdr(ip, r, 1, sect)
        r += 1
        for k, v in (u.get(sect) or {}).items():
            ip.cell(r, 1, k)
            if isinstance(v, dict):
                ip.cell(r, 2, v.get("value"))
                ip.cell(r, 3, str(v.get("source")))
                ip.cell(r, 4, str(v.get("date")))
                ip.cell(r, 5, str(v.get("user", "")))
            else:
                ip.cell(r, 2, v if isinstance(v, (int, float)) else str(v))
            r += 1
        r += 1
    for sect in ("overrides", "contrast"):
        _hdr(ip, r, 1, sect)
        r += 1
        for o in u.get(sect) or []:
            ip.cell(r, 1, str(o.get("key") or o.get("name")))
            ip.cell(r, 2, str(o.get("value") if "value" in o else o.get("apply")))
            ip.cell(r, 3, str(o.get("reason") or o.get("evidence")))
            r += 1
        r += 1
    ip.column_dimensions["A"].width = 30
    ip.column_dimensions["C"].width = 90
    path.parent.mkdir(parents=True, exist_ok=True)
    from .alias import workbook as _alias
    _alias(wb)
    wb.save(path)
    return path
