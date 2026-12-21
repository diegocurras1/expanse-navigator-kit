"""Draft assumptions.yaml: deterministic facts from fundamentals + price + conventions; judgement left as TODO.

    uv run expanse draft ACME --variant serial_acquirer [--force]

Facts filled (with source/date/type):  price, trading ccy, FX to reporting ccy (both legs resolved), shares,
net debt (simple; flagged for review), base-year revenue/margin, 10-yr peak EBIT margin, D&A, capex split
(maintenance = min(capex, D&A) by convention), SBC, cash tax, acquisitions EV/Sales placeholder from history.
Convention defaults (type: assumption, source: conventions): WACC band by currency, terminal g/RONIC, retention.
Judgement fields are written as the string "TODO" -> `expanse validate` refuses until replaced.
"""
from __future__ import annotations

import datetime as dt
import glob
import json
from pathlib import Path

import yaml

from . import fundamentals as F
from .io import company_dir

# conventions.md WACC base by reporting/risk currency (average business risk); modeler adjusts within band
WACC_BASE = {"USD": (0.08, "conventions (calibrated 2026-11-29): USD 7.5% defensive / 8.0% average / 8.5–9.5% cyclical"),
             "EUR": (0.0725, "conventions (calibrated): EUR 7.0 / 7.25 / 7.75–8.5%"),
             "SEK": (0.0725, "conventions (calibrated): SEK 7.0 / 7.25 / 7.75–8.5%"),
             "DKK": (0.0725, "conventions (calibrated): ~EUR band"),
             "GBP": (0.08, "conventions (calibrated): GBP 7.5–8.5%"),
             "CAD": (0.0775, "conventions (calibrated): CAD 7.25–8.5%"),
             "NOK": (0.0775, "conventions (calibrated): NOK 7.25–8.25%"),
             "TWD": (0.08, "TWD: built as a USD ADR per conventions")}
TODO = "TODO"


def _latest_json(d: Path, pattern: str) -> dict | None:
    fs = sorted(glob.glob(str(d / pattern)), key=lambda p: Path(p).stat().st_mtime)
    return (json.loads(Path(fs[-1]).read_text()) | {"_file": Path(fs[-1]).name}) if fs else None


def _fx(trading: str, reporting: str, src_dir: Path) -> tuple[float | None, str]:
    """1 trading = x reporting. Uses any price snapshot's fx_<CCY>EUR legs across companies/*/sources."""
    if trading == reporting:
        return 1.0, "same currency"
    legs: dict[str, tuple[float, str]] = {}
    for p in sorted(glob.glob(str(src_dir.parent.parent / "*" / "sources" / "price_*.json"))):
        try:
            j = json.loads(Path(p).read_text())
        except Exception:  # noqa: BLE001
            continue
        for k, v in j.items():
            if k.startswith("fx_") and k.endswith("EUR") and v:
                legs[k[3:-3]] = (float(v), f"{Path(p).parent.parent.name}/{Path(p).name}")
    legs["EUR"] = (1.0, "identity")
    if trading in legs and reporting in legs:
        a, sa = legs[trading]
        b, sb = legs[reporting]
        return a / b, f"calc: {trading}EUR {a:.5f} ({sa}) / {reporting}EUR {b:.5f} ({sb})"
    return None, f"no FX legs for {trading}/{reporting}: run `expanse price` for a {reporting}-listed name or fill manually"


def _history(d: dict, variant: str) -> dict:
    key = "hist_ev_ebita_range" if variant in ("serial_acquirer", "heico_type") and d.get("hist_ev_ebita_range") else "hist_ev_ebit_range"
    rng = d.get(key)
    if not rng:
        return {"multiple_range": None, "multiple_range_source": "not computable (missing price history, shares or EBIT): REVIEW"}
    n = d.get(key.replace("range", "n"))
    med = d.get(key.replace("range", "median"))
    return {"multiple_range": rng, "median_multiple": med, "clean_years": n, "reliable": bool(n and n >= 5),
            "multiple_range_source": f"calc: interquartile range of fiscal-year-end trailing {key[5:-6].upper().replace('_', '/')} "
                                     f"over {n} clean years (margin ≥60% of own median) from fundamentals + closes; median {med}. "
                                     "Feeds the central-exit blend (conventions v2). REVIEW: set reliable=false if shares/debt/FX are suspect"}


def anchors(y1, y5=None, y10=None, y15=None, source="", typ="assumption", date=None, note=None):
    y5 = y1 if y5 is None else y5
    y10 = y5 if y10 is None else y10
    y15 = y10 if y15 is None else y15
    d = {"y1": y1, "y5": y5, "y10": y10, "y15": y15, "source": source, "date": date, "type": typ}
    if note:
        d["note"] = note
    return d


def _r(x, n=4):
    return None if x is None else round(float(x), n)


def _growth_hint(fund: dict, cdir: Path) -> dict:
    """Track-record growth reference for the modeler (conventions v2): proven compounders keep their 5–10y
    history through Y5 before fading; others start from the 3–5y average."""
    d = fund.get("derived", {})
    g5, g10, g3 = d.get("revenue_cagr_5y"), d.get("revenue_cagr_10y"), d.get("revenue_cagr_3y")
    comp = _compounder(cdir)
    ref = g10 if (comp and g10) else (g5 if comp else (g3 or g5))
    return {"compounder": comp, "revenue_cagr_3y": g3, "revenue_cagr_5y": g5, "revenue_cagr_10y": g10,
            "suggested_y5_growth": round(min(ref, 0.25) * (0.9 if comp else 0.7), 4) if ref else None,
            "note": "Guide only (not used by the engine): compounders hold ~90% of the 5–10y revenue CAGR at Y5, others ~70% "
                    "of the 3–5y average; then fade to the SOM by Y10–15. Strip acquired growth for serial acquirers."}


def _compounder(cdir: Path) -> bool:
    """Q ≥ 75 from quality.yaml, or a 10-year EPS/owner-earnings CAGR above 10% in fundamentals."""
    try:
        from .quality import quality_score
        from .schema import Quality
        q = cdir / "quality.yaml"
        if q.exists() and quality_score(Quality.model_validate(yaml.safe_load(q.read_text()))) >= 75:
            return True
    except Exception:  # noqa: BLE001
        pass
    f = F.latest(cdir)
    if f:
        A = f.get("annual", {})
        sh = lambda r: r.get("diluted_shares") or r.get("shares_outstanding")  # noqa: E731
        ends = sorted(e for e in A if A[e].get("net_income") and sh(A[e]))
        if len(ends) >= 8:
            e0, e1 = ends[0], ends[-1]
            eps0 = A[e0]["net_income"] / sh(A[e0])
            eps1 = A[e1]["net_income"] / sh(A[e1])
            yrs = (int(e1[:4]) - int(e0[:4])) or 1
            if eps0 > 0 and (eps1 / eps0) ** (1 / yrs) - 1 > 0.10:
                return True
    return False


def _facts(cdir: Path) -> dict:
    p = cdir / "facts.yaml"
    if not p.exists():
        return {}
    d = yaml.safe_load(p.read_text()) or {}
    out = {}
    for k, v in (d.get("facts") or {}).items():
        if isinstance(v, dict) and v.get("value") is not None:
            out[k] = v | {"_asof": d.get("as_of"), "_period": d.get("period")}
    return out


def _apply_facts(A: dict, F_: dict, variant: str, notes: list[str]) -> None:
    """Override draft facts with analyst-verified facts.yaml (primary sources)."""
    if not F_:
        return
    rev = F_.get("revenue", {}).get("value") or A["base_year"]["revenue"].get("value")
    rev = rev if isinstance(rev, (int, float)) else None

    def src(k):
        f = F_[k]
        return {"source": f"facts.yaml (analyst): {f.get('source', '')}", "date": str(f.get("date") or f["_asof"]),
                "type": f.get("type", "reported")}

    def setv(path, k, val=None, typ=None):
        tgt = A
        for p in path[:-1]:
            tgt = tgt[p]
        d = {"value": round(val if val is not None else F_[k]["value"], 6)} | src(k)
        if typ:
            d["type"] = typ
        if F_[k].get("note"):
            d["note"] = F_[k]["note"]
        tgt[path[-1]] = d
    used = []
    if "revenue" in F_:
        setv(["base_year", "revenue"], "revenue"); A["base_year"]["label"] = F_["revenue"].get("_period") or A["base_year"]["label"]; used.append("revenue")
    if "ebit" in F_ and rev:
        setv(["base_year", "ebit_margin"], "ebit", F_["ebit"]["value"] / rev, "calc"); used.append("ebit")
    if "peak_ebit_margin" in F_:
        setv(["base_year", "peak_ebit_margin"], "peak_ebit_margin"); used.append("peak_ebit_margin")
    for k, path in (("diluted_shares", ["market", "shares_diluted"]), ("net_debt", ["market", "net_debt"]),
                    ("other_claims", ["market", "other_claims"]), ("lease_liabilities", ["market", "lease_liabilities"])):
        if k in F_:
            setv(path, k); used.append(k)
    D = A.get("drivers") or {}

    def anch(k, pct):
        f = F_[k]
        return anchors(round(pct, 4), source=f"facts.yaml (analyst): {f.get('source', '')}", typ="calc", date=str(f["_asof"]))
    if rev and D:
        if "da_total" in F_:
            D["da_pct_rev"] = anch("da_total", F_["da_total"]["value"] / rev); used.append("da_total")
        elif "depreciation" in F_ and "amortisation" in F_:
            D["da_pct_rev"] = anch("depreciation", (F_["depreciation"]["value"] + F_["amortisation"]["value"]) / rev); used.append("D&A")
        if "capex_maintenance" in F_:
            D["maint_capex_pct_rev"] = anch("capex_maintenance", F_["capex_maintenance"]["value"] / rev); used.append("capex_maintenance")
        if "capex_growth" in F_:
            g = F_["capex_growth"]["value"] / rev
            D["growth_capex_pct_rev"] = anchors(round(g, 4), round(g * 0.6, 4), round(g * 0.3, 4), round(g * 0.15, 4),
                                                source=f"facts.yaml (analyst): {F_['capex_growth'].get('source', '')}; fading",
                                                date=str(F_["capex_growth"]["_asof"])); used.append("capex_growth")
        if "sbc" in F_:
            D["sbc_pct_rev"] = anch("sbc", F_["sbc"]["value"] / rev); used.append("sbc")
        if "amortisation" in F_ and variant in ("serial_acquirer", "heico_type"):
            a = F_["amortisation"]["value"] / rev
            D["amortisation_pct_rev"] = anchors(round(a, 4), round(a * 0.95, 4), round(a * 0.9, 4), round(a * 0.85, 4),
                                                source=f"facts.yaml (analyst): {F_['amortisation'].get('source', '')}; new deals keep "
                                                       "adding amortisation, so it fades only slowly (REVIEW)", typ="calc",
                                                date=str(F_["amortisation"]["_asof"])); used.append("amortisation")
    for k, dk in (("cash_tax_rate", "cash_tax_rate"), ("nwc_pct_delta_rev", "nwc_pct_delta_rev")):
        if k in F_ and D:
            v = F_[k]["value"]
            D[dk] = anchors(v, source=f"facts.yaml (analyst): {F_[k].get('source', '')}", date=str(F_[k]["_asof"]))
            used.append(k)
    if "acquisitions_ev_sales" in F_ and "acquisitions_ev_sales" in D:
        D["acquisitions_ev_sales"] = {"value": F_["acquisitions_ev_sales"]["value"]} | src("acquisitions_ev_sales")
        used.append("acquisitions_ev_sales")
    notes.insert(0, f"facts.yaml used for: {', '.join(used)}")
    # gaps covered by facts are no longer gaps
    covered = {"d_and_a": {"da_total", "D&A"}, "capex": {"capex_maintenance"}, "sbc": {"sbc"}, "diluted_shares": {"diluted_shares"}}
    for g, ks in covered.items():
        if ks & set(used):
            notes[:] = [n for n in notes if n != f"gap: LTM {g} missing in fundamentals"]


def draft(ticker: str, variant: str = "standard", sleeve: str | None = None, name: str | None = None,
          reporting_currency: str | None = None) -> tuple[dict, list[str]]:
    cdir = company_dir(ticker)
    src = cdir / "sources"
    today = str(dt.date.today())
    fund = F.latest(cdir)
    price = _latest_json(src, "price_*.json")
    notes: list[str] = []
    if fund is None:
        notes.append("no fundamentals_*.json: run `expanse fundamentals` first (facts left TODO)")
        fund = {"annual": {}, "ltm": {}, "latest_balance": {}, "derived": {}, "currency": None}
    if price is None:
        notes.append("no price snapshot: run `expanse price` first")
    d, L = fund.get("derived", {}), fund.get("ltm") or {}
    rep = reporting_currency or fund.get("currency") or (price or {}).get("currency") or TODO
    trading = (price or {}).get("currency") or TODO
    if trading == "GBp":
        notes.append("price in GBp (pence): divide by 100 → GBP before use")
    fsrc = f"{fund.get('_file', 'fundamentals')} ({fund.get('source')})"
    asof = fund.get("ltm_as_of") or today
    if F.parse_period(str(asof)) in (None, "LTM"):
        asof = str(dt.date.fromtimestamp((cdir / "sources" / fund["_file"]).stat().st_mtime)) if fund.get("_file") else today
    elif len(str(asof)) == 10:
        pass
    rev = L.get("revenue")
    pct = lambda k: _r(L[k] / rev) if rev and L.get(k) is not None else None  # noqa: E731
    fx_val, fx_src = _fx(trading, rep, src) if TODO not in (trading, rep) else (None, "currency unknown")
    shares, sh_src = L.get("diluted_shares"), f"{fsrc}: LTM diluted WASO"
    if not shares and (price or {}).get("shares_outstanding"):
        shares, sh_src = price["shares_outstanding"] / 1e6, f"{(price or {}).get('_file')}: yfinance sharesOutstanding (REVIEW vs filing)"
    nd = d.get("net_debt_simple")

    da = pct("d_and_a") or d.get("avg3y_d_and_a_pct_rev")
    capex = pct("capex") or d.get("avg3y_capex_pct_rev")
    maint = min(da, capex) if (da and capex) else (da or capex)
    growth_cx = max((capex or 0) - (maint or 0), 0) if capex else None
    sbc = pct("sbc")
    tax = d.get("ltm_cash_tax_rate") or d.get("ltm_effective_tax_rate")
    if tax is not None and not 0.05 <= tax <= 0.45:
        notes.append(f"LTM tax rate {tax:.1%} looks abnormal — check one-offs")
    ebit_m = pct("ebit")
    peak = d.get("peak_ebit_margin", {})
    wb, wsrc = WACC_BASE.get(rep, (0.09, "default; check conventions.md"))

    A = {
        "ticker": ticker.upper(), "name": name or TODO, "as_of": today, "reporting_currency": rep,
        "sleeve": sleeve or TODO, "variant": variant, "sbc_treatment": "cash",
        "market": {
            "price": {"value": _r((price or {}).get("price"), 4) or TODO,
                      "source": f"expanse price ({(price or {}).get('_file')}, {(price or {}).get('source')})",
                      "date": (price or {}).get("price_date") or today, "type": "reported"},
            "trading_currency": trading,
            "fx_trading_to_reporting": {"value": _r(fx_val, 6) if fx_val else TODO, "source": fx_src, "date": today,
                                        "type": "calc" if fx_val and fx_val != 1.0 else "reported"},
            "shares_diluted": {"value": _r(shares, 4) or TODO, "source": sh_src, "date": asof,
                               "type": "reported"},
            "net_debt": {"value": _r(nd, 1) if nd is not None else TODO,
                         "source": f"{fsrc}: debt (excl. leases) − cash & ST investments", "date": asof if not str(fund.get("balance_as_of") or "")[:2].isdigit() else fund["balance_as_of"],
                         "type": "calc",
                         "note": "REVIEW: simple net debt. Decide leases (in EBIT or not), restricted/customer cash, stakes, "
                                 "minorities (→ other_claims), earn-outs."},
        },
        "base_year": {
            "label": f"LTM to {fund.get('ltm_as_of')}",
            "revenue": {"value": _r(rev, 1) or TODO, "source": f"{fsrc}: {fund.get('ltm_note')}", "date": asof, "type": "calc"},
            "ebit_margin": {"value": ebit_m if ebit_m is not None else TODO, "source": f"{fsrc}: LTM EBIT / revenue",
                            "date": asof, "type": "calc"},
            "peak_ebit_margin": {"value": peak.get("value", TODO),
                                 "source": f"{fsrc}: max annual EBIT margin over {peak.get('years_covered', '?')} years "
                                           f"(peak {peak.get('period')})", "date": peak.get("period") or asof, "type": "calc"},
        },
        "history": _history(d, variant),
        "wacc": {"base": {"value": wb, "source": f"conventions.md: {wsrc}", "date": today, "type": "assumption",
                          "note": "REVIEW: move within band for business risk (defensive / average / cyclical)."},
                 "adders": []},
        "drivers": {
            "organic_growth": TODO,
            "ebit_margin": TODO,
            "da_pct_rev": anchors(da, source=f"{fsrc}: LTM D&A / revenue (3y avg {d.get('avg3y_d_and_a_pct_rev')})",
                                  typ="calc", date=asof) if da is not None else TODO,
            "maint_capex_pct_rev": anchors(maint, source="conventions: maintenance = min(capex, D&A) today, → D&A at maturity",
                                           date=asof) if maint is not None else TODO,
            "growth_capex_pct_rev": anchors(growth_cx, _r(growth_cx * 0.6 if growth_cx else 0),
                                            _r(growth_cx * 0.3 if growth_cx else 0), _r(growth_cx * 0.15 if growth_cx else 0),
                                            source="conventions: LTM capex − maintenance, fading (REVIEW against capacity plans)",
                                            date=asof) if growth_cx is not None else TODO,
            "nwc_pct_delta_rev": anchors(_r(d.get("nwc_pct_delta_rev_3y", 0.05) or 0.05), 
                                         source=f"{fsrc}: Δ(rec+inv−pay)/Δrev over 3y" if d.get("nwc_pct_delta_rev_3y") is not None
                                         else "conventions default 5% (REVIEW)", date=asof),
            "sbc_pct_rev": anchors(sbc, source=f"{fsrc}: LTM SBC / revenue", typ="calc", date=asof) if sbc is not None
            else anchors(0.0, source="no SBC reported in source (REVIEW: confirm none / LTIP in cash)", date=asof),
            "cash_tax_rate": anchors(tax, source=f"{fsrc}: LTM cash/effective tax rate (REVIEW one-offs, statutory)",
                                     date=asof) if tax is not None else TODO,
        },
        "terminal": {"growth": {"value": 0.03 if _compounder(cdir) else 0.025,
                                "source": "conventions: 3.0% superior compounders (Q≥75 or proven reinvestment record); "
                                          "2.0–2.5% mature/cyclical (REVIEW)", "date": today, "type": "assumption"},
                     "ronic": {"value": 0.20 if _compounder(cdir) else 0.15,
                               "source": "conventions (calibrated): 20% default for Q≥70 / proven incremental ROIC; 12–15% low-return (REVIEW)",
                               "date": today, "type": "assumption"}},
        "exit": {"metric": "ebita" if variant in ("serial_acquirer", "heico_type") else "ebit",
                 "premiums": TODO, "discounts": [], "premium_retention_y10": 0.8 if _compounder(cdir) else 0.6},
        "risks": TODO,
        "growth_hint": _growth_hint(fund, cdir),
        "scenarios": {"bear": {"probability": 0.25, "narrative": TODO, "overrides": TODO, "risks_applied": []},
                      "base": {"probability": 0.50, "narrative": TODO},
                      "bull": {"probability": 0.25, "narrative": TODO, "overrides": TODO}},
        "confidence": {"rating": TODO, "rationale": TODO},
        "fx": {"drift_trading_vs_eur": 0.0, "rationale": "no FX view (conventions)"},
    }
    if variant in ("serial_acquirer", "heico_type"):
        acq_pct = d.get("avg3y_acquisitions_pct_rev")
        A["drivers"]["acquired_growth"] = TODO
        A["drivers"]["acquisitions_ev_sales"] = {
            "value": TODO, "source": f"history: acquisitions avg {d.get('avg3y_acquisitions')} m/yr "
                                     f"({acq_pct} of revenue) — divide by acquired revenue from the acquisitions note",
            "date": today, "type": "calc"}
        am = pct("amortisation") or d.get("avg3y_amortisation_pct_rev")
        A["drivers"]["amortisation_pct_rev"] = anchors(am, _r(am * 0.8), _r(am * 0.5), _r(am * 0.3),
                                                       source=f"{fsrc}: LTM amortisation / revenue, fading as cohorts age",
                                                       typ="calc", date=asof) if am else TODO
    if variant == "embedded_lending":
        A["embedded_lending"] = {"credit_book_0": TODO, "credit_book_growth": TODO, "equity_ratio": TODO}
    if variant == "private_preipo":
        A["private_preipo"] = {"last_round_valuation": TODO, "last_round_date": TODO}
        A["scenarios"]["multibagger"] = {"probability": 0.10, "narrative": TODO, "overrides": TODO}
        A["scenarios"]["base"]["probability"] = 0.40
        A["confidence"]["rating"] = "low"
    if variant == "holdco_nav":
        for k in ("drivers", "terminal"):
            A.pop(k)
        A["holdco_nav"] = TODO
    for g in d.get("gaps_ltm", []):
        notes.append(f"gap: LTM {g} missing in fundamentals")
    if d.get("stale_warning"):
        notes.append(d["stale_warning"])
    _apply_facts(A, _facts(cdir), variant, notes)
    return A, notes


def count_todos(obj) -> list[str]:
    out = []

    def walk(o, p=""):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, f"{p}.{k}" if p else k)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{p}[{i}]")
        elif o == TODO:
            out.append(p)

    walk(obj)
    return out


HEADER = """# {T} — DRAFT assumptions generated by `expanse draft` on {date}.
# Facts come from fundamentals/price snapshots (cite them, don't retype). Conventions = defaults.
# Replace every TODO with a sourced judgement; `expanse validate` refuses while any TODO remains.
# Notes from draft:
{notes}
"""


def write_draft(ticker: str, force: bool = False, **kw) -> tuple[Path, list[str], list[str]]:
    A, notes = draft(ticker, **kw)
    p = company_dir(ticker) / "assumptions.yaml"
    if p.exists() and not force and "TICKER" not in p.read_text() and "Company name" not in p.read_text():
        p = company_dir(ticker) / "assumptions.draft.yaml"
    body = yaml.safe_dump(A, sort_keys=False, allow_unicode=True, width=140)
    p.write_text(HEADER.format(T=ticker.upper(), date=dt.date.today(),
                               notes="\n".join(f"#  - {n}" for n in notes) or "#  - none") + "\n" + body)
    return p, notes, count_todos(A)
