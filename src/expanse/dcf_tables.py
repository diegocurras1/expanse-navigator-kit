"""Year-by-year DCF tables for the three views (the user unified, CIO view, Expanse engine) and three cases.

Written to runs/<date>_unified*/dcf_tables.json at every unified run; the UI's DCF tab reads it. Engine tables are
taken from the latest engine run (assumptions.yaml) at the same time. Values in the reporting currency (millions),
per-share values in the price currency.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import unified as U

CASES3 = {"Conservative": -1.0, "Base": 0.0, "Optimistic": 1.0}


def _r(x, k=6):
    try:
        x = float(x)
    except Exception:  # noqa: BLE001
        return None
    return None if not np.isfinite(x) else round(x, k)


def _equity_table(m, pos: float) -> dict:
    z = np.array([pos])
    r = m.value(z, z)
    N = m.N
    rows = {"year": list(range(m.base_year + 1, m.base_year + 1 + N))}
    rows.update(m.rows(pos))
    out = {"layout": m.layout, "source": m.source, "method": m.method,
           "rows": {k: [_r(x, 6) for x in v] if k != "year" else v for k, v in rows.items()}}
    if m.layout == "equity":
        out["terminal"] = {"growth": m.tgr, "roe": float(np.atleast_1d(r["roe_terminal"])[0]), "pv_tv": float(r["pv_tv"][0]),
                           "share_of_ev": float(r["pv_tv"][0] / r["ev"][0]) if r["ev"][0] else None}
        out["bridge"] = {"sum_pv": float(r["pv"][0].sum()), "pv_tv": float(r["pv_tv"][0]), "ev": float(r["ev"][0]),
                         "structural_discount": m.sdisc, "debt": m.debt, "cash": m.cash, "other_claims": m.claims,
                         "equity": float(r["ev"][0] - m.debt + m.cash - m.claims), "shares": m.shares, "to_price_ccy": m.mult,
                         "value_ps": float(r["value_ps"][0]), "price": m.price}
        if "residual_income_value" in r:
            out["bridge"]["residual_income_value"] = float(r["residual_income_value"][0])
    else:
        out["terminal"] = {"exit_discount": float(r["exit_discount"][0]), "nav_ps_y30": float(r["nav_ps"][0, -1])}
        out["bridge"] = {"nav_0_ps": m.nav0, "value_discount": m.vdisc, "value_ps": float(r["value_ps"][0]), "price": m.price}
    out["wacc"] = {k: _r(v) for k, v in m.wacc_detail.items() if isinstance(v, (int, float))}
    return out


def model_table(m, pos: float) -> dict:
    if m.layout in ("equity", "nav"):
        return _equity_table(m, pos)
    z = np.array([pos])
    A, B = m.paths(z, z)
    r = m.value(z, z)
    N = m.N
    years = list(range(m.base_year + 1, m.base_year + 1 + N))
    rows: dict[str, list] = {"year": years}
    if m.layout == "standard":
        rev = r["revenue"][0]
        rows.update(revenue=rev, growth=A[0], margin=B[0], ebit=r["ebit"][0], tax_rate=m.tax, nopat=r["nopat"][0],
                    da=rev * m.da, capex=rev * np.atleast_2d(m.capex_for(A))[0], nwc=rev * m.nwc_at(z)[0])
    else:
        rows.update(nopat=r["nopat"][0], reinvestment_rate=A[0], roic=B[0], growth=r["growth"][0], reinvestment=r["reinvestment"][0],
                    wacc_path=r["W"])
    rows.update(fcf=r["fcf"][0], discount_factor=1 / r["disc"][0], pv=r["pv"][0])
    out = {"layout": m.layout, "source": m.source, "rows": {k: [_r(x, 6) for x in v] if k != "year" else v for k, v in rows.items()}}
    tvl = float(r["fcf"][0][-1]) * (1 + m.tgr) / ((r["W"][-1] if m.layout == "serial" else m.W1) - m.tgr)
    out["terminal"] = {"growth": m.tgr, "fcf_next": float(r["fcf"][0][-1]) * (1 + m.tgr), "tv": tvl, "pv_tv": float(r["pv_tv"][0]),
                       "share_of_ev": float(r["pv_tv"][0] / r["ev"][0]) if r["ev"][0] else None}
    out["bridge"] = {"sum_pv": float(r["pv"][0].sum()), "pv_tv": float(r["pv_tv"][0]), "ev": float(r["ev"][0]), "debt": m.debt,
                     "cash": m.cash, "other_claims": m.claims, "equity": float(r["ev"][0] - m.debt + m.cash - m.claims),
                     "shares": m.shares, "to_price_ccy": m.mult, "value_ps": float(r["value_ps"][0]), "price": m.price}
    out["wacc"] = {k: _r(v) for k, v in m.wacc_detail.items() if isinstance(v, (int, float))}
    return out


def inputs_table(m) -> dict:
    """your five cases as used (after facts, roll-forward and overrides)."""
    d = m.d
    if m.layout in ("equity", "nav"):
        return {"layout": m.layout, "method": m.method, "terminal_growth": m.tgr}
    if m.layout == "standard":
        gc = d.get("growth_cases") or {}
        return {"layout": "standard", "growth_periods": gc.get("periods"),
                "growth": {c: gc.get(c) for c in U.CASES if c in gc}, "margin_end": {c: (d.get("margin_cases") or {}).get(c) for c in U.CASES},
                "margin_y1": d.get("margin_y1"), "terminal_growth": m.tgr}
    rc, oc = d.get("rr_cases") or {}, d.get("roic_cases") or {}
    return {"layout": "serial", "rr": {c: rc.get(c) for c in U.CASES if c in rc}, "roic": {c: oc.get(c) for c in U.CASES if c in oc},
            "periods": rc.get("periods") or oc.get("periods"), "terminal_growth": m.tgr}


def _implied_case(models, name, price) -> float | None:
    """Long-run return for one scenario: flat discount rate at which that scenario's blended value = price."""
    pos = np.array([U.POS[name]], float)

    def val(r):
        return sum(w * float(m.value(pos, pos, wacc=r)["value_ps"][0]) for m, w in models)
    lo, hi = max(m.tgr for m, _ in models) + 0.003, 0.6
    try:
        if val(lo) < price:
            return None
        if val(hi) > price:
            return hi
        for _ in range(50):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if val(mid) > price else (lo, mid)
    except Exception:  # noqa: BLE001
        return None
    return (lo + hi) / 2


def _cash_vectors(models, drift: float) -> dict:
    """Price-independent cash vectors per scenario and weighted, from the same flows() the engine uses.
    Each: 'flows5' / 'flows10' = per-share cash for years 1..N incl. the exit value at N (price currency, before FX).
    The browser re-prices a typed price by replacing only the t=0 outflow: -price. IRR is then solved in the browser.
    At the run's own price this reproduces the engine's 5y / 10y returns."""
    def vec(cf):
        return [float(x) for x in np.asarray(cf)[0][1:]]
    out = {"cases": {}, "drift": drift, "price_run": models[0][0].price}
    for name, p in U.SCEN.items():
        pos = np.array([U.POS[name]], float)
        f5 = np.zeros(5); f10 = np.zeros(10)
        for m, w in models:
            r = m.value(pos, pos)
            f5 += w * np.asarray(m.flows(r, 5, 0.0))[0, 1:]
            f10 += w * np.asarray(m.flows(r, 10, 0.0))[0, 1:]
        out["cases"][name] = {"probability": p, "flows5": [float(x) for x in f5], "flows10": [float(x) for x in f10]}
    # weighted (probability-weighted cash vectors)
    w5 = np.zeros(5); w10 = np.zeros(10)
    for name, p in U.SCEN.items():
        w5 += p * np.array(out["cases"][name]["flows5"]); w10 += p * np.array(out["cases"][name]["flows10"])
    out["cases"]["Weighted 25/50/25"] = {"probability": 1.0, "flows5": [float(x) for x in w5], "flows10": [float(x) for x in w10]}
    return out


def returns_block(models, drift: float) -> dict:
    """Expected returns of one view, per scenario and probability-weighted: value per share, upside, 5y and 10y return
    per year (price converges to the model value at year N, FCF per share received meanwhile), long-run return per year
    (flat discount rate at which the value equals today's price = hold forever and receive exactly the model's cash
    flows), and the price at which the weighted 5y return is 15%. EUR returns use the view's FX drift."""
    from .dcf import to_eur
    price = models[0][0].price
    sc = U._scenario_block(models, price, drift)
    rows = []
    for name, r in sc.items():
        lr = _implied_case(models, name, price)
        rows.append({"case": name, "probability": r["probability"], "value_ps": _r(r["value_today"], 4),
                     "upside": _r(r["upside_to_value"]), "cagr_5y_eur": _r(r["cagr_5y_eur"]), "cagr_10y_eur": _r(r["cagr_10y_eur"]),
                     "long_run_eur": _r(to_eur(lr, drift)) if lr is not None else None})
    w = U._weighted(models, price, drift)
    lr = U._implied_blend(models, price)
    rows.append({"case": "Weighted 25/50/25", "probability": 1.0, "value_ps": _r(w["value_today"], 4), "upside": _r(w["upside_to_value"]),
                 "cagr_5y_eur": _r(w["cagr_5y_eur"]), "cagr_10y_eur": _r(w["cagr_10y_eur"]),
                 "long_run_eur": _r(to_eur(lr, drift)) if lr == lr else None})
    p15 = U._price_for(models, 0.15, drift)
    return {"price": price, "rows": rows, "price_for_15pct": _r(p15, 4), "drift": drift, "vectors": _cash_vectors(models, drift)}


_UT_CACHE: dict | None = None   # set to {} by the dashboard build: one computation per company per rebuild


def unified_tables(t: str, R: dict | None = None) -> dict:
    if _UT_CACHE is not None and R is None:
        if t not in _UT_CACHE:
            _UT_CACHE[t] = _unified_tables(t, None)
        return _UT_CACHE[t]
    return _unified_tables(t, R)


def _unified_tables(t: str, R: dict | None = None) -> dict:
    u = U.load_unified(t)
    _, _, main, models = U.build_models(t, u)
    out = {"ticker": t, "views": {}}
    view = {"label": ("Decision model (" + main.method + ")" if main.layout in ("equity", "nav") else "Your model (today's facts)"),
            "models": [], "method": getattr(main, "method", None)}
    drift = float((u.get("currency") or {}).get("fx_drift_vs_eur", 0.0) or 0.0)
    for m, w in models:
        view["models"].append({"weight": w, "cases": {c: model_table(m, p) for c, p in CASES3.items()}, "inputs": inputs_table(m)})
    view["returns"] = returns_block(models, drift)
    out["views"]["user"] = view
    props = [c for c in (u.get("contrast") or []) if c.get("proposed") and c.get("cio") is not False]
    if main.layout in ("equity", "nav"):
        props = []                       # one decision model (You 2026-12-14): no CIO view for these
    if props:
        ovs = [o for c in props for o in (c.get("apply") or [])]
        _, _, _, ms = U.build_models(t, u, ovs)
        v2 = {"label": "CIO view (your model + all proposals)", "items": [c["name"] for c in props], "models": []}
        for m, w in ms:
            if getattr(m, "layout", None) == "sotp":       # two-part model: one table per part (each at its own rate)
                v2["parts_note"] = ("Two-part model: value = " + " + ".join(n for n, _ in m.parts)
                                    + "; each part is discounted at its own rate and has its own debt and cash. Highlights are not shown "
                                    "(the parts do not line up with your one-model sheet).")
                for n, pm in m.parts:
                    v2["models"].append({"weight": w, "part": n, "cases": {c: model_table(pm, p) for c, p in CASES3.items()},
                                         "inputs": inputs_table(pm)})
                continue
            v2["models"].append({"weight": w, "cases": {c: model_table(m, p) for c, p in CASES3.items()}, "inputs": inputs_table(m)})
        v2["returns"] = returns_block(ms, drift)
        out["views"]["cio"] = v2
    elif main.layout not in ("equity", "nav"):
        out["views"]["user"]["cio_note"] = _cio_note(t, u)
    eng = engine_table(t)
    if eng:
        eng["returns"] = engine_returns(t)
        out["views"]["engine"] = eng
    return out


def _cio_note(t: str, u: dict) -> str:
    """Why there is no separate CIO view: the CIO agrees with the model (audit comment) or nothing was audited yet."""
    import re
    from .io import company_dir
    txt = (company_dir(t) / "unified.yaml").read_text()
    m = re.search(r"#\s*CIO audit (\d{4}-\d{2}-\d{2}): no change proposed\s*[—-]\s*(.+)", txt)
    if m:
        return f"CIO view = You model (audit {m.group(1)}: no change proposed — {m.group(2).strip()})"
    decided = [c for c in (u.get("contrast") or []) if c.get("decision")]
    if decided:
        return "CIO view = You model: every CIO proposal has been decided (accepted ones are now part of the model)"
    return "CIO view = You model: no CIO proposals on file"


def engine_returns(t: str) -> dict | None:
    """Engine (assumptions.yaml) returns per scenario from its latest run: value, upside, 5y/10y EUR; long-run is
    reported once (exit-multiple model)."""
    import glob
    import json as _j
    from .io import company_dir
    runs = sorted(p for p in glob.glob(str(company_dir(t) / "runs" / "*" / "results.json"))
                  if "_unified" not in p and "_outcomes" not in p and "_speculative" not in p)
    if not runs:
        return None
    R = _j.loads(Path(runs[-1]).read_text())
    mk = R.get("market") or {}
    price = mk.get("price")
    # engine values are in the reporting currency; convert to the price currency (e.g. MXN -> USD for ACME)
    k = (price / mk["price_reporting_ccy"]) if price and mk.get("price_reporting_ccy") else 1.0
    rows = []
    for sc, lab in (("bear", "Conservative"), ("base", "Base"), ("bull", "Optimistic")):
        x = (R.get("scenarios") or {}).get(sc)
        if not x:
            continue
        c = x.get("central") or {}
        vt = c.get("value_today") * k if c.get("value_today") is not None else None
        rows.append({"case": lab, "probability": x.get("probability"), "value_ps": _r(vt, 4),
                     "upside": _r(vt / price - 1) if price and vt is not None else None,
                     "cagr_5y_eur": _r(c.get("cagr_5y_eur")), "cagr_10y_eur": _r(c.get("cagr_10y_eur")), "long_run_eur": None})
    w = (R.get("weighted") or {}).get("central") or {}
    wv = w.get("value_today") * k if w.get("value_today") is not None else None
    rows.append({"case": "Weighted (engine probabilities)", "probability": 1.0, "value_ps": _r(wv, 4),
                 "upside": _r(w.get("upside_to_value")) if w.get("upside_to_value") is not None else None,
                 "cagr_5y_eur": _r(w.get("cagr_5y_eur")), "cagr_10y_eur": _r(w.get("cagr_10y_eur")),
                 "long_run_eur": _r((R.get("market") or {}).get("irr_long_run_eur"))})
    return {"price": price, "rows": rows, "price_for_15pct": _r((R.get("buyzone") or {}).get("price_for_15pct"), 4),
            "run": Path(runs[-1]).parent.name}


def engine_table(t: str) -> dict | None:
    """Expanse engine (assumptions.yaml): explicit years + terminal, per scenario (bear / base / bull)."""
    try:
        from .dcf import project, resolve_drivers
        from .io import load_assumptions
        a = load_assumptions(t)
    except Exception:  # noqa: BLE001
        return None
    out = {"label": "Expanse engine (independent model)", "cases": {}, "variant": a.variant,
           "currency": a.reporting_currency, "note": f"values in the reporting currency ({a.reporting_currency})"}
    names = {"bear": "Conservative", "base": "Base", "bull": "Optimistic"}
    for sc, lab in names.items():
        try:
            dr = resolve_drivers(a, sc)
            p = project(a, dr)
        except Exception as e:  # noqa: BLE001
            msg = (f"The engine's {a.variant} model has no year-by-year operating table (it values the company on a different basis); "
                   "its value and returns are in the Valuation tab." if "NoneType" in str(e) else str(e))
            out["cases"][lab] = {"error": msg}
            continue
        n = p["revenue"].shape[1]
        y0 = _base_year(a)
        rows = {"year": list(range(y0 + 1, y0 + 1 + n))}
        for k in ("revenue", "growth", "ebit_margin", "ebit", "nopat", "da", "maint_capex", "growth_capex", "acquisitions", "d_nwc",
                  "sbc", "variant_reinvestment", "owner_fcf", "shares", "fcf_ps"):
            if k in p and getattr(p[k], "shape", None) and p[k].shape[-1] == n:
                rows[k] = [_r(x) for x in np.asarray(p[k])[0]]
        scs = a.scenarios if isinstance(a.scenarios, dict) else {}
        out["cases"][lab] = {"rows": rows, "probability": getattr(scs.get(sc), "probability", None),
                             "terminal": {"growth": dr.terminal_growth, "ronic": dr.ronic, "fcf_next": _r(np.asarray(p["fcf16"])[0])}}
    out["wacc"] = _r(a.wacc.total())
    return out


def _base_year(a) -> int:
    import re
    lab = str(a.base_year.label or "")
    m = re.findall(r"(20\d\d)", lab)
    return int(m[-1]) if m else 2026


def write(t: str, run_dir: Path, R: dict | None = None) -> Path:
    d = unified_tables(t, R)
    p = run_dir / "dcf_tables.json"
    p.write_text(json.dumps(d, default=lambda x: x.tolist() if hasattr(x, "tolist") else str(x)))
    return p


def latest(t: str) -> dict | None:
    from .io import company_dir
    rd = company_dir(t) / "runs"
    if not rd.exists():
        return None
    ds = sorted(p for p in rd.iterdir() if "_unified" in p.name and (p / "dcf_tables.json").exists())
    return json.loads((ds[-1] / "dcf_tables.json").read_text()) if ds else None
