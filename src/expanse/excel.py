"""Excel export.

Sheets:
  Summary     – headline outputs (values from the engine)
  Inputs      – base-scenario annual drivers (editable)
  DCF         – LIVE FORMULAS: revenue → EBIT → NOPAT → owner FCF → per share → strict value,
                justified & central exit multiples, 5y/10y IRR. Edit Inputs and it recalculates.
  Scenarios   – per scenario × case results (values)
  MonteCarlo  – distribution summary (values)
  Quality     – factor scores and evidence
  Sources     – provenance of every input

The live DCF sheet covers operating-company variants (standard, serial_acquirer, heico_type,
embedded_lending, retail_rollout, broker_lender, private_preipo). holdco_nav exports values only.
"""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from pydantic import BaseModel
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter as L

from . import dcf
from .schema import Assumptions, Quality

BOLD = Font(bold=True)
INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")
HEAD_FILL = PatternFill("solid", fgColor="DDEBF7")

DRIVER_ROWS = [
    ("organic_growth", "Organic growth"), ("acquired_growth", "Acquired growth"),
    ("ebit_margin", "EBIT margin (GAAP, after SBC)"), ("da", "D&A % rev"),
    ("maint_capex", "Maintenance capex % rev"), ("growth_capex", "Growth capex % rev"),
    ("nwc", "ΔNWC % Δrev"), ("sbc", "SBC % rev"), ("tax", "Cash tax rate"),
    ("other_dilution", "Other net dilution"), ("sbc_dilution", "SBC dilution (dilution mode)"),
    ("amort", "Acquired amortisation % rev"),
]


def write_workbook(path: Path, a: Assumptions, result, quality: Quality | None = None,
                   qscore: float | None = None, reverse: dict | None = None) -> Path:
    wb = Workbook()
    _summary(wb.active, a, result, qscore, reverse)
    if a.variant != "holdco_nav":
        _inputs_and_dcf(wb, a)
    _scenarios(wb.create_sheet("Scenarios"), result)
    _mc(wb.create_sheet("MonteCarlo"), result)
    if quality is not None:
        _quality(wb.create_sheet("Quality"), quality, qscore)
    _sources(wb.create_sheet("Sources"), a)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def _summary(ws, a, r, qscore, reverse):
    ws.title = "Summary"
    ws["A1"] = f"{a.name} ({a.ticker}) — Expanse Navigator valuation"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = f"As of {a.as_of} · variant {a.variant} · sleeve {a.sleeve} · SBC as {a.sbc_treatment}"
    rows = [
        ("Price", r.market["price"], r.market["currency"]),
        ("Price date", r.market["price_date"], ""),
        ("WACC", r.market["wacc"], ""),
        ("Quality score Q", qscore, "0–100"),
    ]
    for case in ("strict", "central", "upper"):
        w = r.weighted[case]
        rows += [(f"{case}: prob-weighted value today", w["value_today"], a.reporting_currency),
                 (f"{case}: 5y CAGR (EUR)", w["cagr_5y_eur"], ""),
                 (f"{case}: 10y CAGR (EUR)", w["cagr_10y_eur"], "")]
    mc = r.monte_carlo or {}
    rows += [("P(>15%) 5y", mc.get("p_gt_hurdle_5y"), "Monte Carlo"),
             ("P(>15%) 10y", mc.get("p_gt_hurdle_10y"), ""),
             ("P(loss) 5y", mc.get("p_loss_5y"), ""),
             ("Model confidence", r.confidence["final"], "; ".join(r.confidence["caps"]))]
    if reverse and isinstance(reverse.get("price_implied_strict"), dict):
        rows.append(("Price-implied rev CAGR Y1–5 (strict)", reverse["price_implied_strict"]["revenue_cagr_y1_5"], ""))
    for i, (k, v, n) in enumerate(rows, start=4):
        ws.cell(i, 1, k).font = BOLD
        ws.cell(i, 2, v)
        ws.cell(i, 3, n)
        if isinstance(v, float) and abs(v) < 2 and "Price" != k:
            ws.cell(i, 2).number_format = "0.0%"
    i += 2
    ws.cell(i, 1, "Flags").font = BOLD
    for j, f in enumerate(r.flags, start=i + 1):
        ws.cell(j, 1, f)
    ws.column_dimensions["A"].width = 42
    ws.column_dimensions["B"].width = 16


def _inputs_and_dcf(wb, a: Assumptions):
    dr = dcf.resolve_drivers(a, "base")
    wi = wb.create_sheet("Inputs")
    wi["A1"] = (f"Base-scenario drivers (yellow = editable; anchors Y1/5/10/15 interpolated; years 16–{dcf.H}: growth fades to terminal "
                "growth and FCF = NOPAT × (1 − g / RONIC) + SBC add-back − variant reinvestment)")
    wi["A1"].font = BOLD
    wi.cell(2, 1, "Driver").font = BOLD
    for t in range(1, dcf.H + 1):
        wi.cell(2, 1 + t, f"Y{t}").font = BOLD
    for i, (attr, label) in enumerate(DRIVER_ROWS, start=3):
        wi.cell(i, 1, label)
        arr = getattr(dr, attr)
        for t in range(dcf.H):
            c = wi.cell(i, 2 + t, float(arr[t]))
            c.fill, c.number_format = INPUT_FILL, "0.0%"
    s = 3 + len(DRIVER_ROWS) + 1
    scalars = [
        ("Base revenue (Y0)", a.base_year.revenue.value), ("Shares Y0 (m)", a.market.shares_diluted.value),
        ("Net debt (incl. claims)", dcf.total_net_debt(a)), ("Price (reporting ccy)", dcf.price_reporting(a)),
        ("WACC", a.wacc.total()), ("Terminal growth", dr.terminal_growth), ("Terminal RONIC", dr.ronic),
        ("Acq. EV/Sales", dr.acq_ev_sales), ("Central net premium", dr.premium),
        ("Premium retention Y10", a.exit.premium_retention_y10),
        ("History weight (central exit)", dcf.history_weight(a)[0]),
        ("Market anchor multiple (today fwd; history fallback)", dcf.market_anchor(a)),
        ("SBC add-back (1 = dilution mode)", 1 if a.sbc_treatment == "dilution" else 0),
    ]
    variant_rows = {}
    if a.variant == "embedded_lending":
        el = a.embedded_lending
        scalars += [("Credit book Y0", el.credit_book_0.value), ("Equity ratio on book", el.equity_ratio.value),
                    ("Terminal book growth", el.terminal_book_growth if el.terminal_book_growth is not None else dr.terminal_growth)]
        variant_rows["book_growth"] = dr.variant["credit_book_growth"]
    if a.variant == "retail_rollout":
        scalars += [("Lease capital per Δrev", a.retail_rollout.lease_capital_per_rev.value)]
    if a.variant == "broker_lender":
        variant_rows["capital_retention"] = dr.variant["capital_retention"]
    if a.market.current_multiple_override is not None:
        scalars += [("Current multiple override", a.market.current_multiple_override.value)]
    ref = {}
    for j, (k, v) in enumerate(scalars):
        wi.cell(s + j, 1, k)
        c = wi.cell(s + j, 2, v)
        c.fill = INPUT_FILL
        ref[k] = f"Inputs!$B${s + j}"
    vr0 = s + len(scalars) + 1
    vref = {}
    for j, (k, arr) in enumerate(variant_rows.items()):
        wi.cell(vr0 + j, 1, k)
        for t in range(dcf.H):
            c = wi.cell(vr0 + j, 2 + t, float(arr[t]))
            c.fill, c.number_format = INPUT_FILL, "0.0%"
        vref[k] = vr0 + j
    wi.column_dimensions["A"].width = 36
    drow = {attr: 3 + i for i, (attr, _) in enumerate(DRIVER_ROWS)}

    ws = wb.create_sheet("DCF")
    ws["A1"] = f"Live DCF — base scenario · exit metric {a.exit.metric} · values in {a.reporting_currency} m"
    ws["A1"].font = BOLD
    ws.cell(2, 1, "Line").font = BOLD
    ws.cell(2, 2, "Y0").font = BOLD
    for t in range(1, dcf.H + 1):
        ws.cell(2, 2 + t, f"Y{t}").font = BOLD
    lines = ["revenue", "d_rev", "ebit", "nopat", "da", "maint", "gcap", "dnwc", "acq_rev", "acq",
             "sbc_add", "var_reinv", "owner_fcf", "harvest_fcf", "shares", "fcf_ps", "ebita", "ebitda",
             "metric", "df", "pv_fcf_ps"]
    if a.variant == "embedded_lending":
        lines.insert(lines.index("var_reinv"), "book")
    R = {k: 3 + i for i, k in enumerate(lines)}
    labels = dict(revenue="Revenue", d_rev="ΔRevenue", ebit="EBIT", nopat="NOPAT", da="+ D&A",
                  maint="− Maintenance capex", gcap="− Growth capex", dnwc="− ΔNWC", acq_rev="Acquired revenue",
                  acq="− Acquisitions", sbc_add="+ SBC add-back (dilution mode only)", book="Credit book",
                  var_reinv="− Variant reinvestment", owner_fcf="Owner FCF (all-in)", harvest_fcf="Harvest FCF",
                  shares="Diluted shares", fcf_ps="Owner FCF / share", ebita="EBITA", ebitda="EBITDA",
                  metric=f"Exit metric ({a.exit.metric})", df="Discount factor", pv_fcf_ps="PV FCF / share")
    for k, r in R.items():
        ws.cell(r, 1, labels[k])
    ws.cell(R["revenue"], 2, f"={ref['Base revenue (Y0)']}")
    ws.cell(R["shares"], 2, f"={ref['Shares Y0 (m)']}")
    if "book" in R:
        ws.cell(R["book"], 2, f"={ref['Credit book Y0']}")
    for t in range(1, dcf.H + 1):
        c, p = L(2 + t), L(1 + t)
        I = lambda attr: f"Inputs!{L(1 + t)}{drow[attr]}"  # noqa: E731
        f = {
            "revenue": f"={p}{R['revenue']}*(1+{I('organic_growth')}+{I('acquired_growth')})",
            "d_rev": f"={c}{R['revenue']}-{p}{R['revenue']}",
            "ebit": f"={c}{R['revenue']}*{I('ebit_margin')}",
            "nopat": f"={c}{R['ebit']}-MAX({c}{R['ebit']},0)*{I('tax')}",
            "da": f"={c}{R['revenue']}*{I('da')}",
            "maint": f"={c}{R['revenue']}*{I('maint_capex')}",
            "gcap": f"={c}{R['revenue']}*{I('growth_capex')}",
            "dnwc": f"={c}{R['d_rev']}*{I('nwc')}",
            "acq_rev": f"={p}{R['revenue']}*{I('acquired_growth')}",
            "acq": f"={c}{R['acq_rev']}*{ref['Acq. EV/Sales']}",
            "sbc_add": f"={c}{R['revenue']}*{I('sbc')}*{ref['SBC add-back (1 = dilution mode)']}",
            "shares": f"={p}{R['shares']}*(1+{I('other_dilution')}+{I('sbc_dilution')}*{ref['SBC add-back (1 = dilution mode)']})",
            "ebita": f"={c}{R['ebit']}+{c}{R['revenue']}*{I('amort')}",
            "ebitda": f"={c}{R['ebit']}+{c}{R['da']}",
            "df": f"=1/(1+{ref['WACC']})^{t}",
        }
        if a.variant == "embedded_lending":
            f["book"] = f"={p}{R['book']}*(1+Inputs!{L(1 + t)}{vref['book_growth']})"
            f["var_reinv"] = f"={ref['Equity ratio on book']}*({c}{R['book']}-{p}{R['book']})"
        elif a.variant == "retail_rollout":
            f["var_reinv"] = f"={ref['Lease capital per Δrev']}*MAX({c}{R['d_rev']},0)"
        elif a.variant == "broker_lender":
            f["var_reinv"] = f"=MAX({c}{R['nopat']},0)*Inputs!{L(1 + t)}{vref['capital_retention']}"
        else:
            f["var_reinv"] = "=0"
        if t <= dcf.EXPLICIT:
            f["owner_fcf"] = (f"={c}{R['nopat']}+{c}{R['da']}-{c}{R['maint']}-{c}{R['gcap']}-{c}{R['acq']}"
                              f"-{c}{R['dnwc']}+{c}{R['sbc_add']}-{c}{R['var_reinv']}")
            f["harvest_fcf"] = f"={c}{R['owner_fcf']}+{c}{R['gcap']}+{c}{R['acq']}+{c}{R['var_reinv']}"
        else:
            gr = f"({I('organic_growth')}+{I('acquired_growth')})"
            rr = f"MIN(MAX({gr}/{ref['Terminal RONIC']},0),1)"
            if a.variant == "broker_lender":
                rr = f"MAX({rr},Inputs!{L(1 + t)}{vref['capital_retention']})"
            reinv = f"{c}{R['nopat']}*{rr}"
            if a.variant in ("embedded_lending", "retail_rollout"):
                reinv = f"MAX({reinv},{c}{R['var_reinv']})"
            f["owner_fcf"] = f"={c}{R['nopat']}-{reinv}+{c}{R['sbc_add']}"
            f["harvest_fcf"] = f"={c}{R['owner_fcf']}+{reinv}"
        f["fcf_ps"] = f"={c}{R['owner_fcf']}/{c}{R['shares']}"
        f["pv_fcf_ps"] = f"={c}{R['fcf_ps']}*{c}{R['df']}"
        mkey = {"ebit": "ebit", "ebita": "ebita", "ebitda": "ebitda", "nopat": "nopat", "owner_fcf": "owner_fcf",
                "harvest_fcf": "harvest_fcf", "revenue": "revenue"}[a.exit.metric]
        f["metric"] = f"={c}{R[mkey]}"
        for k, formula in f.items():
            ws.cell(R[k], 2 + t, formula)

    # terminal & valuation block
    b = R["pv_fcf_ps"] + 2
    Y15, Y14 = L(2 + dcf.H), L(1 + dcf.H)          # last explicit year (Y30) and the one before
    g, wacc, ronic = ref["Terminal growth"], ref["WACC"], ref["Terminal RONIC"]
    blk = [
        ("Terminal per-share dilution (Y15)", f"={Y15}{R['shares']}/{Y14}{R['shares']}-1"),
        ("Terminal per-share growth", f"=(1+{g})/(1+B{b})-1"),
    ]
    term_fcf = f"{Y15}{R['nopat']}*(1+{g})*(1-{g}/{ronic})+{Y15}{R['sbc_add']}*(1+{g})"
    if a.variant == "embedded_lending":
        term_fcf += f"-{ref['Equity ratio on book']}*{Y15}{R['book']}*{ref['Terminal book growth']}"
    if a.variant == "retail_rollout":
        term_fcf += f"-{ref['Lease capital per Δrev']}*{Y15}{R['revenue']}*{g}"
    if a.variant == "broker_lender":
        term_fcf = (f"{Y15}{R['nopat']}*(1+{g})*(1-MAX({g}/{ronic},Inputs!{Y15}{vref['capital_retention']}))"
                    f"+{Y15}{R['sbc_add']}*(1+{g})")
    blk += [
        ("Terminal FCF Y16", f"={term_fcf}"),
        ("Shares Y16", f"={Y15}{R['shares']}*(1+B{b})"),
        ("Terminal value / share at Y15", f"=B{b+2}/B{b+3}/({wacc}-B{b+1})"),
        ("Strict value / share today", f"=SUM(C{R['pv_fcf_ps']}:{Y15}{R['pv_fcf_ps']})+B{b+4}*{Y15}{R['df']}-{ref['Net debt (incl. claims)']}/B{R['shares']}"),
        ("Price (reporting ccy)", f"={ref['Price (reporting ccy)']}"),
        ("Current multiple (EV / metric Y1)",
         f"={ref['Current multiple override']}" if a.market.current_multiple_override is not None else
         f"=(B{b+6}*B{R['shares']}+{ref['Net debt (incl. claims)']})/C{R['metric']}"),
    ]
    for j, (k, v) in enumerate(blk):
        ws.cell(b + j, 1, k).font = BOLD
        ws.cell(b + j, 2, v)
    base = {k: b + j for j, (k, _) in enumerate(blk)}
    h = b + len(blk) + 1
    ws.cell(h, 1, "Horizon").font = BOLD
    for j, N in enumerate((5, 10)):
        col = 2 + j
        ws.cell(h, col, N).font = BOLD
        cN, cN1 = L(2 + N), L(3 + N)
        sh = f"{cN}{R['shares']}"
        nd = ref["Net debt (incl. claims)"]
        # strict value per share at year N
        pv_future = "+".join(f"{L(2 + t)}{R['fcf_ps']}/(1+{wacc})^{t - N}" for t in range(N + 1, dcf.H + 1))
        strict = f"={pv_future}+B{base['Terminal value / share at Y15']}/(1+{wacc})^{dcf.H - N}-{nd}/{sh}"
        ret = f"(1-(1-{ref['Premium retention Y10']})*{N}/10)"
        wh, hm = ref["History weight (central exit)"], ref["Market anchor multiple (today fwd; history fallback)"]
        rows = [
            ("Strict value / share at N", strict),
            ("Justified multiple (EV_N / metric_N+1)", f"=({L(col)}{h+1}+{nd}/{sh})*{sh}/{cN1}{R['metric']}"),
            ("Central multiple", f"=((1-{wh})*{L(col)}{h+2}+{wh}*{hm})*(1+{ref['Central net premium']}*{ret})"),
            ("Central exit / share", f"={L(col)}{h+3}*{cN1}{R['metric']}/{sh}-{nd}/{sh}"),
            ("Upper exit / share (multiple holds)", f"=B{base['Current multiple (EV / metric Y1)']}*{cN1}{R['metric']}/{sh}-{nd}/{sh}"),
        ]
        for k, (lab, fo) in enumerate(rows, start=1):
            ws.cell(h + k, 1, lab)
            ws.cell(h + k, col, fo)
        # cash-flow strip for IRR: rows below
        strip0 = h + 8 + j * 4
        ws.cell(strip0, 1, f"IRR cash flows {N}y (central / strict / upper)")
        for case_i, exit_row in enumerate((h + 4, h + 1, h + 5)):
            r_ = strip0 + 1 + case_i
            ws.cell(r_, 1, ["central", "strict", "upper"][case_i])
            ws.cell(r_, 2, f"=-B{base['Price (reporting ccy)']}")
            for t in range(1, N + 1):
                fo = f"={L(2 + t)}{R['fcf_ps']}"
                if t == N:
                    fo += f"+{L(col)}{exit_row}"
                ws.cell(r_, 2 + t, fo)
            ws.cell(r_, 19, f"=IRR(B{r_}:{L(2 + N)}{r_})")
            ws.cell(r_, 19).number_format = "0.0%"
        ws.cell(strip0, 19, "IRR (local)").font = BOLD
    ws.column_dimensions["A"].width = 40


def _scenarios(ws, r):
    hdr = ["scenario", "prob", "case", "value_today", "exit_ps_y5", "exit_ps_y10", "multiple_y5", "multiple_y10",
           "cagr_5y_eur", "cagr_10y_eur", "cagr_5y_local"]
    for j, h in enumerate(hdr, 1):
        ws.cell(1, j, h).font = BOLD
    i = 2
    for name, s in r.scenarios.items():
        for case in ("strict", "central", "upper"):
            row = [name, s["probability"], case] + [s[case].get(k) for k in hdr[3:]]
            for j, v in enumerate(row, 1):
                ws.cell(i, j, v)
            i += 1
    i += 1
    ws.cell(i, 1, "Probability-weighted").font = BOLD
    for case, w in r.weighted.items():
        i += 1
        ws.cell(i, 3, case)
        ws.cell(i, 4, w["value_today"])
        ws.cell(i, 9, w["cagr_5y_eur"])
        ws.cell(i, 10, w["cagr_10y_eur"])


def _mc(ws, r):
    for i, (k, v) in enumerate((r.monte_carlo or {}).items(), 1):
        ws.cell(i, 1, k)
        ws.cell(i, 2, v)


def _quality(ws, q: Quality, qscore):
    ws["A1"], ws["B1"] = "Quality score", qscore
    ws["A2"], ws["B2"] = "Moat (one sentence)", q.moat_sentence
    ws["A3"], ws["B3"] = "Moat trend", q.moat_trend
    for j, h in enumerate(["factor", "score", "weight", "evidence", "why not higher", "why not lower"], 1):
        ws.cell(5, j, h).font = BOLD
    for i, (f, s) in enumerate(q.factors.items(), 6):
        for j, v in enumerate([f, s.score, s.weight, "; ".join(f"[{e.type}] {e.text} ({e.source})" for e in s.evidence),
                               s.why_not_higher, s.why_not_lower], 1):
            ws.cell(i, j, v)


def _sources(ws, a: Assumptions):
    for j, h in enumerate(["path", "value", "type", "source", "date", "note"], 1):
        ws.cell(1, j, h).font = BOLD
    rows = []

    def walk(obj, path):
        if isinstance(obj, BaseModel):
            if {"source", "date", "type"} <= set(type(obj).model_fields):
                val = getattr(obj, "value", None)
                if val is None and hasattr(obj, "y1"):
                    val = f"{obj.y1}/{obj.y5}/{obj.y10}/{obj.y15}"
                rows.append([path, val, obj.type, obj.source, str(obj.date), getattr(obj, "note", None)])
                return
            for k in type(obj).model_fields:
                walk(getattr(obj, k), f"{path}.{k}" if path else k)
        elif isinstance(obj, dict):
            for k, v in obj.items():
                walk(v, f"{path}.{k}")
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                walk(v, f"{path}[{i}]")

    walk(a, "")
    for i, r in enumerate(rows, 2):
        for j, v in enumerate(r, 1):
            ws.cell(i, j, v)
    ws.column_dimensions["A"].width = 45
    ws.column_dimensions["D"].width = 60
