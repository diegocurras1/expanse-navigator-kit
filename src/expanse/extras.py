"""Dashboard extras (the user 2026-12-07): A earnings calendar, B what changed, E watchlist triage, G monitors, H stress.

Everything here is read-only reporting from engine outputs. Numbers that drive decisions still come only from the
engine (unified / outcomes / run); the stress page uses `unified.ustress`-style in-memory overrides of the models.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import yaml

from .io import company_dir, root
from .legacy import upgrade as _legacy_upgrade


def _holdings() -> dict:
    from .holdings_io import load
    return load(drift=True)


# ------------------------------------------------------------------ A. earnings calendar

def calendar_path() -> Path:
    return root() / "research" / "calendar.json"


def fetch_calendar(force: bool = False) -> dict:
    """Next earnings dates from yfinance (third-party, unverified); cached per day in research/calendar.json."""
    p = calendar_path()
    if p.exists() and not force:
        d = json.loads(p.read_text())
        if d.get("date") == str(dt.date.today()):
            return d
    import yfinance as yf
    h = _holdings()
    out = {"date": str(dt.date.today()), "source": "Yahoo Finance via yfinance (calendar); verify on IR pages", "names": {}}
    for r in h["positions"] + [w for w in (h.get("watchlist") or []) if company_dir(w["ticker"]).exists()]:
        sym = r.get("yf_symbol") or r["ticker"]
        try:
            c = yf.Ticker(sym).calendar or {}
            ed = c.get("Earnings Date") or []
            ed = [str(x) for x in (ed if isinstance(ed, list) else [ed]) if x]
            out["names"][r["ticker"]] = {"earnings": ed, "symbol": sym}
        except Exception as e:  # noqa: BLE001
            out["names"][r["ticker"]] = {"earnings": [], "error": str(e)[:120]}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=1))
    return out


def upcoming(days: int = 14) -> list[dict]:
    p = calendar_path()
    if not p.exists():
        return []
    d = json.loads(p.read_text())
    today = dt.date.today()
    out = []
    for t, x in (d.get("names") or {}).items():
        for e in x.get("earnings") or []:
            try:
                ed = dt.date.fromisoformat(e[:10])
            except ValueError:
                continue
            if -3 <= (ed - today).days <= days:
                out.append({"ticker": t, "date": str(ed), "in_days": (ed - today).days})
                break
    return sorted(out, key=lambda x: x["date"])


def next_dates() -> dict[str, str]:
    p = calendar_path()
    if not p.exists():
        return {}
    d = json.loads(p.read_text())
    today = dt.date.today()
    out = {}
    for t, x in (d.get("names") or {}).items():
        fut = sorted(e[:10] for e in x.get("earnings") or [] if e[:10] >= str(today - dt.timedelta(days=3)))
        if fut:
            out[t] = fut[0]
    return out


# ------------------------------------------------------------------ B. what changed

def _runs(t: str) -> list[Path]:
    rd = company_dir(t) / "runs"
    if not rd.exists():
        return []
    return sorted(p for p in rd.iterdir() if (p / "results.json").exists())


def _kind(p: Path) -> str:
    return "outcomes" if ("_outcomes" in p.name or "_speculative" in p.name) else ("unified" if "_unified" in p.name else "engine")


def _headline(res: dict, kind: str) -> dict:
    if kind == "outcomes":
        return {"ret": res.get("cagr_10y_eur"), "value": None, "price": res.get("price"), "label": "10y outcome tree"}
    w = res.get("weighted") or {}
    w = w.get("central", w)
    return {"ret": w.get("cagr_5y_eur"), "value": w.get("value_today"), "price": (res.get("market") or {}).get("price"),
            "label": "the user 5y" if kind == "unified" else "engine 5y"}


def what_changed(since_days: int = 21, threshold_pts: float = 1.0) -> list[dict]:
    """Per name and model kind: latest run vs the previous run of the same kind, if the latest is recent."""
    h = _holdings()
    cutoff = str(dt.date.today() - dt.timedelta(days=since_days))
    out = []
    for r in h["positions"] + (h.get("watchlist") or []):
        t = r["ticker"]
        runs = _runs(t)
        for kind in ("unified", "outcomes", "engine"):
            ks = [p for p in runs if _kind(p) == kind]
            if not ks or ks[-1].name[:10] < cutoff:
                continue
            new = _headline(_legacy_upgrade(json.loads((ks[-1] / "results.json").read_text())), kind)
            old = _headline(_legacy_upgrade(json.loads((ks[-2] / "results.json").read_text())), kind) if len(ks) > 1 else None
            d = (new["ret"] - old["ret"]) * 100 if old and new["ret"] is not None and old["ret"] is not None else None
            pm = (new["price"] / old["price"] - 1) if old and new.get("price") and old.get("price") else None
            vm = (new["value"] / old["value"] - 1) if old and new.get("value") and old.get("value") else None
            cl = company_dir(t) / "changelog.md"
            out.append({"ticker": t, "kind": kind, "run": ks[-1].name, "prev": ks[-2].name if len(ks) > 1 else None,
                        "label": new["label"], "ret": new["ret"], "delta_pts": d, "price_move": pm, "value_move": vm,
                        "big": d is not None and abs(d) >= threshold_pts, "new": old is None,
                        "changelog": cl.exists() and cl.stat().st_mtime > (dt.datetime.now() - dt.timedelta(days=since_days)).timestamp()})
    return sorted(out, key=lambda x: (x["run"][:10], abs(x["delta_pts"] or 0)), reverse=True)


# ------------------------------------------------------------------ E. watchlist triage

def triage() -> list[dict]:
    """'Worth a DD?' score for watchlist names: quality, valuation vs the 15% buy price, diversification."""
    from .analytics import geography, holdings, metrics
    from .ui import latest_runs, views
    h = holdings()
    pos = h["positions"]
    drivers = {}
    sectors = {}
    for p in pos:
        drivers[p.get("driver")] = drivers.get(p.get("driver"), 0) + float(p["weight"])
        sectors[p.get("sector")] = sectors.get(p.get("sector"), 0) + float(p["weight"])
    geo = geography()
    # portfolio geography
    pg = {}
    for p in pos:
        for k, v in (geo.get(p["ticker"]) or {}).items():
            if isinstance(v, (int, float)) and k != "china":
                pg[k] = pg.get(k, 0) + float(p["weight"]) * v
    out = []
    for r in (h.get("watchlist") or []) + (h.get("candidates") or []):
        t = r["ticker"]
        if not company_dir(t).exists():
            continue                        # no DD yet: nothing to triage
        u, e, _, _ = latest_runs(t)
        v = views(u, e)
        m = metrics(t)
        q = v.get("q") or m.get("q")
        d5, c5 = v.get("user5"), (v.get("cio5") if v.get("has_cio") else v.get("user5"))
        price, bz = v.get("price"), v.get("bz15")
        gap = (price / bz - 1) if price and bz else None          # >0 = above the 15% price
        overlap = drivers.get(r.get("driver"), 0) + 0.5 * sectors.get(r.get("sector"), 0)
        g = geo.get(t) or {}
        # diversification: 1 - overlap of its revenue geography with the portfolio's
        gd = 1 - sum(min(float(g.get(k) or 0), pg.get(k, 0)) for k in pg) if g else None
        sq = min(1.0, max(0.0, ((q or 60) - 60) / 30))
        sv = 1.0 if gap is not None and gap <= 0 else (max(0.0, 1 - gap / 0.30) if gap is not None else 0.3)
        sr = min(1.0, max(0.0, ((min(d5, c5) if d5 is not None and c5 is not None else (d5 or -0.05)) + 0.05) / 0.25))
        sd = min(1.0, max(0.0, 1 - overlap / 0.12)) * 0.7 + (gd if gd is not None else 0.3) * 0.3
        score = round(100 * (0.35 * sq + 0.25 * sv + 0.25 * sr + 0.15 * sd), 0)
        why = []
        if q:
            why.append(f"Q {q:.0f}")
        if gap is not None:
            why.append(f"price {gap:+.0%} vs 15% buy price {bz:,.1f}")
        if d5 is not None:
            why.append(f"5y the user {d5:.1%}" + (f" / CIO {c5:.1%}" if c5 is not None and c5 != d5 else ""))
        if overlap > 0.04:
            why.append(f"overlap {overlap:.0%} (driver/sector)")
        lo5 = min(d5, c5) if d5 is not None and c5 is not None else d5
        verdict = ("clears 15%: run Fit" if lo5 is not None and lo5 >= 0.15 and score >= 65 else
                   "close: refresh DD / set alert" if score >= 70 and gap is not None and gap <= 0.10 else
                   "watch: set alert" if score >= 60 else "wait")
        out.append({"ticker": t, "name": r.get("name"), "score": score, "q": q, "user5": d5, "cio5": c5, "price": price,
                    "buy15": bz, "gap": gap, "overlap": overlap, "geo_div": gd, "verdict": verdict, "why": why,
                    "last_run": (u or e or {}).get("run") or (u or {}).get("as_of")})
    return sorted(out, key=lambda x: -x["score"])


# ------------------------------------------------------------------ G. monitors

def _due_from_text(txt: str) -> str:
    """Infer when a test is due from free text ('FY27', 'FY2027', 'Q3 2027', '9M27', 'target date Q3 2027')."""
    import re
    best = ""
    for m in re.finditer(r"\b(?:FY|9M|H1|H2)\s?'?(20)?(\d{2})\b", txt):
        y = 2000 + int(m.group(2))
        best = max(best, f"{y + (1 if txt[m.start():m.start() + 2] == 'FY' else 0)}-02-28" if txt[m.start():m.start() + 2] == "FY" else f"{y}-11-15")
    for m in re.finditer(r"\bQ([1-4])[\s-]?(20\d{2})\b", txt):
        q, y = int(m.group(1)), int(m.group(2))
        best = max(best, f"{y + (1 if q == 4 else 0)}-{['05', '08', '11', '02'][q - 1]}-15")
    return best


def monitors() -> list[dict]:
    from .monitor_spec import ORDER
    h = _holdings()
    rows = []
    for r in h["positions"] + (h.get("watchlist") or []):
        rows += monitor_rows(r["ticker"], r)
    return sorted(rows, key=lambda x: (ORDER[x["status"]], x["visible_by"] or "9999", x["ticker"]))


def monitor_rows(t: str, r: dict | None = None) -> list[dict]:
    from .monitor_spec import STATUS_LABEL, classify
    r = r or {}
    p = company_dir(t) / "monitors.yaml"
    if not p.exists():
        return []
    try:
        d = yaml.safe_load(p.read_text()) or {}
    except Exception:  # noqa: BLE001
        return []
    rows = []
    for i in d.get("indicators") or []:
        if not i.get("name"):
            continue
        c = classify(i, prev=(i.get("history") or [None])[-1] if i.get("history") else None)
        sp = c["spec"]
        if isinstance(sp.get("due"), str) and len(sp["due"]) > 10:
            sp["due"] = sp["due"][:10]
        rows.append({"ticker": t, "sleeve": r.get("sleeve"), "weight": r.get("weight"), "name": i.get("name"),
                     "supports": i.get("supports_text") or i.get("supports"), "breaks": i.get("breaks_text") or i.get("breaks"),
                     "sup_v": i.get("supports"), "brk_v": i.get("breaks"), "last": i.get("last"), "last_period": i.get("last_period"),
                     "status": c["status"], "label": STATUS_LABEL[c["status"]], "reason": c["reason"], "dist": c["dist"],
                     "visible_by": sp.get("due") or "", "period": sp.get("period"), "rule": sp.get("rule"),
                     "unclear": sp.get("unclear"), "metric": i.get("metric"), "confirmed": i.get("break_confirmed")})
    return rows


# ------------------------------------------------------------------ H. portfolio stress

FIRST = "first"   # marker: shift only the first sheet growth period (2027–30 in most tabs), i.e. a temporary shock

SCENARIOS = {
    "ai_capex_pause": {
        "label": "AI capex pause (≈2 years)",
        "note": "AI-hardware names only: growth −12 pts in the first sheet period (2027–30 ≈ two flat years inside four), "
                "long-run path and margins unchanged. Temporary demand shock, not a moat change.",
        "who": lambda r: "ai_hardware" in (r.get("tags") or []),
        "ov": ["shift.growth=first:-0.12"]},
    "usd_minus_10": {
        "label": "USD −10% vs EUR (permanent)",
        "note": "Translation only: the North-America revenue share of each name (look-through geography, ×0.95) loses 10% "
                "of value in EUR; no competitive effect; 5y return re-based at today's price.",
        "fx": -0.10},
    "recession": {
        "label": "Recession + de-rating",
        "note": "All modelled core/satellite names: growth −6 pts in the first sheet period (≈ one lost year), plus WACC "
                "+0.75 pt for the whole path as a proxy for a ~15–25% lower exit multiple. Margins' end points unchanged.",
        "who": lambda r: True, "ov": ["shift.growth=first:-0.06", "wacc.value=+0.0075"]},
    "latam_shock": {
        "label": "LatAm shock",
        "note": "LatAm-driver names: growth −10 pts in the first sheet period, end margin −2 pts, WACC +1.5 pts "
                "(country risk). Others unchanged.",
        "who": lambda r: (r.get("driver") or "").startswith(("latam", "mexico")),
        "ov": ["shift.growth=first:-0.10", "shift.margin=-0.02", "wacc.value=+0.015"]},
    "rates_plus_1": {
        "label": "Rates +1 pt (valuation sensitivity)",
        "note": "All modelled core/satellite names: WACC +1 pt for the whole path. A sensitivity of today's DCF to the "
                "discount rate, not a forecast; long-duration names move most. Banks and brokers (ACME, ACME): cost of equity +1 pt "
                "AND the policy rate +1 pt in their own drivers (credit yield, float income, funding cost, net interest income).",
        "who": lambda r: True, "ov": ["wacc.value=+0.01"]},
    "ai_disruption": {
        "label": "AI disruption (moat erosion)",
        "note": "Permanent erosion from AI (lower build and switching costs, agents bypassing the franchise), phased in over 5 years, "
                "every case. Tiers in portfolio/ai_exposure.yaml: high −3 pts growth and −2 pts margin, medium −1.5 / −1, low −0.5 / 0 "
                "(per-name overrides allowed in the file). Serial acquirers take it as organic growth of the acquired base; "
                "brokers as account growth and the margin cap. Downside only: AI winners are not modelled. Speculative names are not in this page.",
        "ai": True},
}


def ai_exposure() -> dict:
    """portfolio/ai_exposure.yaml -> {ticker: {tier, growth, margin, why}} (tier defaults filled in) + ramp."""
    p = root() / "portfolio" / "ai_exposure.yaml"
    if not p.exists():
        return {"ramp": 5, "names": {}}
    d = yaml.safe_load(p.read_text()) or {}
    tiers = d.get("tiers") or {}
    out = {}
    for t, x in (d.get("names") or {}).items():
        tier = x.get("tier", "none")
        base = tiers.get(tier) or {}
        out[t] = {"tier": tier, "growth": float(x.get("growth", base.get("growth", 0.0))),
                  "margin": float(x.get("margin", base.get("margin", 0.0))), "why": x.get("why", "")}
    return {"ramp": int(d.get("ramp", 5)), "names": out}


def _ai_overrides(u: dict, main, models, g: float, m: float, ramp: int) -> list[dict]:
    """AI-disruption shock mapped to each structure's own channel (no double count: one channel per structure)."""
    src = u.get("main_source")
    ex = []
    if main.layout == "equity" and src == "broker":
        if g:
            ex.append({"key": "broker.cases.all.account_growth_shock", "value": {"years": 30, "add": g}})
        if m:
            ex.append({"key": "broker.cases.all.margin_cap_shock", "value": {"years": 30, "add": m}})
        return ex
    if main.layout in ("equity", "nav"):
        raise ValueError(f"AI shock not mapped for the {src} model")
    for mod, _w in models:
        tag = {} if mod is main else {"model": mod.layout}
        if mod.layout == "serial":
            if g:
                ex.append({"key": "stress.organic", "value": {"add": g, "ramp": ramp}, **tag})
        else:
            if g:
                ex.append({"key": "stress.growth", "value": {"add": g, "ramp": ramp}, **tag})
            if m:
                ex.append({"key": "stress.margin", "value": {"add": m, "ramp": ramp}, **tag})
    return ex


def _stress_ai(t: str, g: float, m: float, ramp: int) -> dict:
    from . import unified as U
    try:
        u, _, main, models = U.build_models(t)
    except Exception as e:  # noqa: BLE001
        return {"error": f"base: {e}"}
    price = models[0][0].price
    drift = (u.get("currency") or {}).get("fx_drift_vs_eur", 0.0)
    w0 = U._weighted(models, price, drift)
    try:
        _, _, _, ms = U.build_models(t, u, _ai_overrides(u, main, models, g, m, ramp))
        w1 = U._weighted(ms, price, drift)
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {e}"}
    return {"d5_0": w0["cagr_5y_eur"], "d5_1": w1["cagr_5y_eur"], "v_0": w0["value_today"], "v_1": w1["value_today"], "price": price}


def _financial_stress(u: dict, main, ovs: list[str]) -> list[dict]:
    """Map the generic scenario edits to the financial model's drivers:
    wacc.value=+x  -> cost of equity +x (wacc.value on the equity model)
    shift.growth=first:-x (recession / LatAm) -> bank: cost of risk +x/2 for 3 years and customer growth -x/2 in year 1;
                                                  broker: account growth -x in year 1; holdco: Base growth -x in year 1
    shift.margin=-x -> bank: cost of risk +x; broker: margin cap -x; holdco: none (no margin)."""
    src = u.get("main_source")
    out = []
    for o in ovs:
        k, v = o.split("=", 1)
        first = v.startswith("first:")
        x = float(v.split(":", 1)[1]) if first else (float(v[1:]) if v.startswith("+") else float(v))
        if k == "wacc.value":
            out.append({"key": "wacc.value", "value": round(float(main.W1) + x, 5)})
            # for rate-sensitive financials the same rate move also changes the business: policy rate +x in every year
            if src in ("bank", "broker"):
                out.append({"key": f"{src}.cases.all.rate_shock", "value": {"years": 30, "add": x}})
        elif k == "shift.growth" and src == "bank":
            out.append({"key": "bank.cases.all.cost_of_risk_shock", "value": {"years": 3, "add": abs(x) / 2}})
            out.append({"key": "bank.cases.all.customer_growth_shock", "value": {"years": 1, "add": x / 2}})
        elif k == "shift.growth" and src == "broker":
            out.append({"key": "broker.cases.all.account_growth_shock", "value": {"years": 1, "add": x}})
        elif k == "shift.growth" and src == "holdco":
            out.append({"key": "holdco.growth_shock", "value": {"years": 1, "add": x}})
        elif k == "shift.margin" and src == "bank":
            out.append({"key": "bank.cases.all.cost_of_risk_shock", "value": {"years": 30, "add": abs(x)}})
        elif k == "shift.margin" and src == "broker":
            out.append({"key": "broker.cases.all.margin_cap_shock", "value": {"years": 30, "add": x}})
    return out


def _stress_one(t: str, ovs: list[str]) -> dict | None:
    """Unified model in memory with overrides ('wacc.value=+x' adds to each model's current WACC)."""
    from . import unified as U
    try:
        u, _, main, models = U.build_models(t)
    except Exception as e:  # noqa: BLE001
        return {"error": f"base: {e}"}
    price = models[0][0].price
    drift = (u.get("currency") or {}).get("fx_drift_vs_eur", 0.0)
    w0 = U._weighted(models, price, drift)
    extra = []
    if main.layout in ("equity", "nav"):
        # financial companies (2026-12-15): each scenario hits the business through its OWN drivers, consistently
        extra = _financial_stress(u, main, ovs)
        ovs = []
    for o in ovs:
        k, v = o.split("=", 1)
        if v.startswith("first:"):
            x = float(v.split(":", 1)[1])
            v_list = [x] + [0.0] * 12
            if u.get("main") == "serial" and k == "shift.growth":
                extra.append({"key": "shift.rr", "value": [round(x * 1.5, 4)] + [0.0] * 12})
            else:
                extra.append({"key": k, "value": v_list})
            continue
        if k == "wacc.value" and v.startswith("+"):
            base_w = float(main.W1)
            extra.append({"key": "wacc.value", "value": round(float(base_w) + float(v[1:]), 5)})
        elif u.get("main") == "serial" and k in ("shift.growth", "shift.margin"):
            # serial structure has no growth/margin rows: growth -> reinvestment rate, margin -> ROIC (same direction)
            if k == "shift.growth":
                extra.append({"key": "shift.rr", "value": round(float(v) * 1.5, 4)})
            else:
                extra.append({"key": "shift.roic", "value": float(v)})
        else:
            extra.append({"key": k, "value": float(v)})
    # cross-check model (serial for Nordics etc.) gets the mapped shift too
    cc = (u.get("cross_check") or {}).get("model")
    if cc == "serial" and u.get("main") != "serial":
        for o in list(extra):
            if o["key"] == "shift.growth":
                gv = o["value"]
                extra.append({"key": "shift.rr", "value": [round(x * 1.5, 4) for x in gv] if isinstance(gv, list) else round(gv * 1.5, 4), "model": "serial"})
            elif o["key"] == "shift.margin":
                extra.append({"key": "shift.roic", "value": o["value"], "model": "serial"})
    try:
        _, _, _, ms = U.build_models(t, u, extra)
        w1 = U._weighted(ms, price, drift)
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {e}"}
    return {"d5_0": w0["cagr_5y_eur"], "d5_1": w1["cagr_5y_eur"], "v_0": w0["value_today"], "v_1": w1["value_today"], "price": price}


def stress(key: str) -> dict:
    """Portfolio impact of one scenario: by name, by sleeve and total (weights fixed)."""
    from .analytics import geography
    sc = SCENARIOS[key]
    h = _holdings()
    geo = geography()
    rows = []
    for r in h["positions"]:
        t = r["ticker"]
        w = float(r["weight"])
        if r.get("sleeve") == "speculative" or not (company_dir(t) / "unified.yaml").exists():
            rows.append({"ticker": t, "weight": w, "sleeve": r.get("sleeve"), "skipped": "speculative / no unified model"})
            continue
        if "fx" in sc:
            us = float((geo.get(t) or {}).get("north_america") or 0) * 0.95
            from .ui import latest_runs, views
            u, e, _, _ = latest_runs(t)
            v = views(u, e)
            if v.get("user5") is None or not v.get("value"):
                rows.append({"ticker": t, "weight": w, "sleeve": r.get("sleeve"), "skipped": "no run"})
                continue
            v1 = v["value"] * (1 + sc["fx"] * us)
            # 5y return: value scales -> (v1/v0)^(1/5) factor on the exit path approximation
            d5_1 = (1 + v["user5"]) * ((v1 / v["value"]) ** (1 / 5)) - 1
            rows.append({"ticker": t, "weight": w, "sleeve": r.get("sleeve"), "d5_0": v["user5"], "d5_1": d5_1,
                         "value_move": v1 / v["value"] - 1, "usd_share": us})
            continue
        if sc.get("ai"):
            AX = ai_exposure()
            ax = AX["names"].get(t) or {"tier": "none", "growth": 0.0, "margin": 0.0}
            if not (ax["growth"] or ax["margin"]):
                rows.append({"ticker": t, "weight": w, "sleeve": r.get("sleeve"), "unaffected": True, "ai_tier": ax["tier"]})
                continue
            x = _stress_ai(t, ax["growth"], ax["margin"], AX["ramp"])
            if not x or "error" in x:
                rows.append({"ticker": t, "weight": w, "sleeve": r.get("sleeve"), "skipped": (x or {}).get("error", "model error")[:80]})
                continue
            rows.append({"ticker": t, "weight": w, "sleeve": r.get("sleeve"), "d5_0": x["d5_0"], "d5_1": x["d5_1"],
                         "value_move": x["v_1"] / x["v_0"] - 1, "ai_tier": ax["tier"], "ai_why": ax["why"]})
            continue
        if not sc["who"](r):
            rows.append({"ticker": t, "weight": w, "sleeve": r.get("sleeve"), "unaffected": True})
            continue
        x = _stress_one(t, sc["ov"])
        if not x or "error" in (x or {}):
            rows.append({"ticker": t, "weight": w, "sleeve": r.get("sleeve"), "skipped": (x or {}).get("error", "model error")[:80]})
            continue
        rows.append({"ticker": t, "weight": w, "sleeve": r.get("sleeve"), "d5_0": x["d5_0"], "d5_1": x["d5_1"],
                     "value_move": x["v_1"] / x["v_0"] - 1})
    # aggregate over core+satellite modelled names (unaffected names keep their base)
    from .ui import latest_runs, views
    tot0 = tot1 = wsum = vm = 0.0
    by: dict[str, dict] = {}
    for x in rows:
        if x.get("skipped"):
            continue
        if x.get("unaffected"):
            u, e, _, _ = latest_runs(x["ticker"])
            d = views(u, e).get("user5")
            if d is None:
                continue
            x["d5_0"] = x["d5_1"] = d
            x["value_move"] = 0.0
        w = x["weight"]
        tot0 += w * x["d5_0"]
        tot1 += w * x["d5_1"]
        vm += w * x["value_move"]
        wsum += w
        b = by.setdefault(x["sleeve"], {"w": 0.0, "d0": 0.0, "d1": 0.0, "vm": 0.0})
        b["w"] += w
        b["d0"] += w * x["d5_0"]
        b["d1"] += w * x["d5_1"]
        b["vm"] += w * x["value_move"]
    res = {"key": key, "label": sc["label"], "note": sc["note"], "rows": rows, "covered_weight": wsum,
           "d5_0": tot0 / wsum if wsum else None, "d5_1": tot1 / wsum if wsum else None,
           "value_move": vm / wsum if wsum else None,
           "by_sleeve": {k: {"weight": b["w"], "d5_0": b["d0"] / b["w"], "d5_1": b["d1"] / b["w"], "value_move": b["vm"] / b["w"]}
                         for k, b in by.items() if b["w"]}}
    return res


def stress_all(write: bool = True) -> dict:
    out = {"date": str(dt.date.today()), "scenarios": {k: stress(k) for k in SCENARIOS}}
    if write:
        p = root() / "portfolio" / "stress.json"
        p.write_text(json.dumps(out, indent=1, default=str))
    return out


# ------------------------------------------------------------------ event stress (2026-12-21, /event)

def event_stress(cases: dict[str, str], prob: float | None = None) -> dict:
    """Portfolio effect of one event mapped per name: {ticker: 'key=value;key=value'} measured in memory on each unified
    model (same override keys as ustress), weighted by current holding weights. Watchlist names are measured but carry
    weight 0. `prob` (0-1) adds a probability-weighted portfolio line. Nothing is written."""
    from . import unified as U
    import yaml as _y
    pos = {r["ticker"]: float(r["weight"]) for r in _holdings()["positions"]}
    rows, w_cov, d0, d1, vm = [], 0.0, 0.0, 0.0, 0.0
    for t, case in cases.items():
        w = pos.get(t, 0.0)
        try:
            u, _, _, models = U.build_models(t)
            price = models[0][0].price
            drift = (u.get("currency") or {}).get("fx_drift_vs_eur", 0.0)
            w0 = U._weighted(models, price, drift)
            ovs = []
            for part in case.split(";"):
                k, v = part.split("=", 1)
                o = {"key": k.strip(), "value": _y.safe_load(v)}
                if "@" in o["key"]:
                    o["key"], o["model"] = o["key"].split("@", 1)
                ovs.append(o)
            _, _, _, ms = U.build_models(t, u, ovs)
            w1 = U._weighted(ms, price, drift)
        except Exception as e:  # noqa: BLE001
            rows.append({"ticker": t, "weight": w, "error": f"{type(e).__name__}: {e}"})
            continue
        r = {"ticker": t, "weight": w, "case": case, "d5_0": w0["cagr_5y_eur"], "d5_1": w1["cagr_5y_eur"],
             "value_move": (w1["value_today"] / w0["value_today"] - 1) if w0["value_today"] else None}
        rows.append(r)
        if w and r["d5_0"] is not None and r["d5_1"] is not None:
            w_cov += w
            d0 += w * r["d5_0"]
            d1 += w * r["d5_1"]
            vm += w * (r["value_move"] or 0.0)
    out = {"rows": rows, "held_weight": w_cov,
           # portfolio-level: the event moves only the exposed names; the rest of the book is unchanged
           "portfolio_d5_pts": (d1 - d0) if w_cov else 0.0, "portfolio_value_move": vm}
    if prob is not None:
        out["prob"] = prob
        out["portfolio_d5_pts_expected"] = out["portfolio_d5_pts"] * prob
    return out
