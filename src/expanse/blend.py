"""Decision blend (the user 2026-12-22: "adopt blend with confidence weighting").

The decision return for a core / satellite name is a confidence-weighted blend of the three views, kept visible side by side:

    You (unified DCF, your inputs)  0.40     CIO view (his model + proposals)  0.40     Engine (independent)  0.20

- One decision model only (financials: bank / broker / holdco formula, no CIO view): 0.80 decision model / 0.20 engine.
- A missing view drops out and the rest renormalise.
- Per-view confidence: the engine uses its own run's confidence; You and CIO use the unified run's. A view is also
  downgraded one level when its Base-case growth needs a 5y revenue CAGR above the 90th percentile of peer base rates
  (`base_rates.y5` in the unified run; the outside view). The CIO view is exempt from that check when its proposals
  change growth (it is the corrected path); otherwise it inherits it. A low view gets half its weight.
- `exclude_views:` in companies/<T>/unified.yaml ({view: owner|cio|engine, reason, ruling[, factor, review]}) removes a view
  with a dated ruling, or with `factor: 0.5` scales its weight (e.g. half weight on thin data) instead of removing it;
  `review:` says when to revisit. It is labelled wherever the blend is shown.
- Blended buy price: the price at which the blended 5y return = the hurdle, solved from each view's cash-flow vectors
  (You / CIO from the dcf tables, engine scaled from its own buy-zone price).

Speculative names are unchanged (scenario model, evidence lens). This module never edits a model.
"""
from __future__ import annotations

import yaml

from .io import company_dir, load_profile

DEFAULT = {"owner": 0.40, "cio": 0.40, "engine": 0.20}
SINGLE = {"decision": 0.80, "engine": 0.20}
LOW_FACTOR = 0.5
PCTL_LINE = 0.90
VIEW_LABEL = {"owner": "You", "cio": "CIO view", "engine": "Engine", "decision": "Decision model"}
_LEVELS = ["low", "medium", "high"]


def rule() -> dict:
    p = load_profile()
    b = p.get("decision_blend") or {}
    return {"weights": {**DEFAULT, **(b.get("weights") or {})}, "single": {**SINGLE, **(b.get("single_model") or {})},
            "low_factor": float(b.get("low_confidence_factor", LOW_FACTOR)), "pctl_line": float(b.get("base_rate_percentile_line", PCTL_LINE))}


def _down(level: str | None) -> str:
    if level not in _LEVELS:
        return "low"
    return _LEVELS[max(0, _LEVELS.index(level) - 1)]


def exclusions(t: str) -> list[dict]:
    p = company_dir(t) / "unified.yaml"
    if not p.exists():
        return []
    try:
        d = yaml.safe_load(p.read_text()) or {}
    except Exception:  # noqa: BLE001
        return []
    out = []
    for x in d.get("exclude_views") or []:
        if isinstance(x, dict) and x.get("view") in ("owner", "cio", "engine") and x.get("ruling"):
            f = x.get("factor")
            if f is not None and not (isinstance(f, (int, float)) and 0 < float(f) < 1):
                continue                      # invalid factor: ignored (expanse check reports it)
            out.append(x)
    return out


def _base_pctl(u: dict) -> float | None:
    req = (((u or {}).get("base_rates") or {}).get("y5") or {}).get("required") or {}
    base = next((x for k, x in req.items() if "Base" in k), None)
    return base.get("percentile") if base else None


def _cio_changes_growth(u: dict) -> bool:
    cio = (u or {}).get("cio_view") or ((u or {}).get("three_way") or {}).get("cio_view") or {}
    return any("growth" in str(i).lower() for i in cio.get("items") or [])


def views_of(t: str, u: dict | None, e: dict | None) -> dict:
    """{view: {r5, lr, conf, why}} for the views that exist (core / satellite)."""
    out: dict = {}
    if u:
        w = u["weighted"]["central"]
        uc = (u.get("confidence") or {}).get("final")
        single = u.get("valuation_method") in ("bank_distributable", "broker_owner_earnings", "holdco_de", "holdco_nav_compounding")
        pc = _base_pctl(u)
        hot = pc is not None and pc > rule()["pctl_line"]
        why_hot = f"Base case needs growth above the {pc:.0%} percentile of peers" if hot else ""
        key = "decision" if single else "owner"
        out[key] = {"r5": w.get("cagr_5y_eur"), "lr": u.get("irr_long_run_eur"), "conf": _down(uc) if hot else uc,
                    "why": why_hot, "value": w.get("value_today")}
        cio = u.get("cio_view") or (u.get("three_way") or {}).get("cio_view") or {}
        if not single and cio and cio.get("items") and "error" not in cio and cio.get("cagr_5y_eur") is not None:
            ch = hot and not _cio_changes_growth(u)
            out["cio"] = {"r5": cio.get("cagr_5y_eur"), "lr": cio.get("irr_long_run_eur"), "conf": _down(uc) if ch else uc,
                          "why": why_hot if ch else "", "value": cio.get("value_today")}
        eng = (u.get("three_way") or {}).get("expanse_engine") or {}
        if eng.get("central_5y_eur") is not None:
            out["engine"] = {"r5": eng.get("central_5y_eur"), "lr": eng.get("irr_long_run_eur"),
                             "conf": ((e or {}).get("confidence") or {}).get("final") or uc, "why": "", "value": eng.get("value_today")}
    elif e:
        w = e["weighted"]["central"]
        out["engine"] = {"r5": w.get("cagr_5y_eur"), "lr": None, "conf": (e.get("confidence") or {}).get("final"), "why": "", "value": w.get("value_today")}
    return out


def weights_for(t: str, vs: dict) -> tuple[dict, list[str]]:
    """Effective (normalised) weights and notes (exclusions, low-confidence halvings)."""
    R = rule()
    base = R["single"] if "decision" in vs else R["weights"]
    if "cio" not in vs and "owner" in vs:          # no CIO proposals: the CIO view equals your model
        base = {"owner": base["owner"] + base["cio"], "engine": base["engine"]}
    notes = []
    ex = {x["view"]: x for x in exclusions(t)}
    w = {}
    for k, b in base.items():
        if k not in vs or vs[k].get("r5") is None:
            continue
        rf = 1.0
        if k in ex:
            if ex[k].get("factor") is None:
                notes.append(f"{VIEW_LABEL[k]} excluded: {ex[k].get('reason')} ({ex[k].get('ruling')})")
                continue
            rf = float(ex[k]["factor"])
            notes.append(f"{VIEW_LABEL[k]} at {rf:.0%} weight by ruling: {ex[k].get('reason')} ({ex[k].get('ruling')})")
        f = R["low_factor"] if vs[k].get("conf") == "low" else 1.0
        if f < 1:
            notes.append(f"{VIEW_LABEL[k]} half weight (low confidence{': ' + vs[k]['why'] if vs[k].get('why') else ''})")
        w[k] = b * f * rf
    s = sum(w.values())
    return ({k: v / s for k, v in w.items()} if s else {}), notes


def blend(t: str, u: dict | None, e: dict | None) -> dict:
    """{'r5', 'lr', 'weights', 'views', 'notes', 'buy_below'} — the decision return for a core / satellite name."""
    vs = views_of(t, u, e)
    w, notes = weights_for(t, vs)
    if not w:
        return {"r5": None, "lr": None, "weights": {}, "views": vs, "notes": notes, "buy_below": None}
    r5 = sum(w[k] * vs[k]["r5"] for k in w)
    lw = {k: x for k, x in w.items() if vs[k].get("lr") is not None}
    s = sum(lw.values())
    lr = sum(lw[k] * vs[k]["lr"] for k in lw) / s if s else None
    return {"r5": r5, "lr": lr, "weights": w, "views": vs, "notes": notes, "buy_below": buy_below(t, u, e, w)}


# ------------------------------------------------------------------ blended buy price

def _irr(cf: list[float]) -> float | None:
    lo, hi = -0.95, 3.0

    def f(r):
        return sum(x / (1 + r) ** i for i, x in enumerate(cf))
    if f(lo) * f(hi) > 0:
        return None
    for _ in range(80):
        m = (lo + hi) / 2
        if f(lo) * f(m) <= 0:
            hi = m
        else:
            lo = m
    return (lo + hi) / 2


def buy_below(t: str, u: dict | None, e: dict | None, w: dict, hurdle: float | None = None) -> float | None:
    """Price at which the blended 5y EUR return equals the hurdle. You / CIO / decision views reprice exactly from
    their 5-year cash-flow vectors; the engine is approximated by a constant-elasticity curve through (price, its 5y) and
    (its 15% price, 15%)."""
    from .analytics import thresholds
    hurdle = thresholds()["hurdle"] if hurdle is None else hurdle
    if not w or not u:
        return None
    try:
        from .dcf_tables import latest as _dl
        tb = _dl(t) or {}
    except Exception:  # noqa: BLE001
        tb = {}
    V = tb.get("views") or {}
    price = ((u.get("market") or {}).get("price"))
    if not price:
        return None
    fns = {}
    for k, tk in (("owner", "user"), ("decision", "user"), ("cio", "cio")):
        if k not in w:
            continue
        r = (V.get(tk) or {}).get("returns") or {}
        vec = r.get("vectors") or {}
        c = (vec.get("cases") or {}).get("Weighted 25/50/25")
        if not c:
            return None
        d = vec.get("drift") or 0.0
        fl = list(c["flows5"])
        fns[k] = (lambda px, fl=fl, d=d: (lambda i: None if i is None else (1 + i) * (1 + d) - 1)(_irr([-px] + fl)))
    if "engine" in w:
        eng = (u.get("three_way") or {}).get("expanse_engine") or {}
        e5 = eng.get("central_5y_eur")
        eb = ((e or {}).get("buyzone") or {}).get("price_for_15pct")
        ep = ((e or {}).get("buyzone") or {}).get("price") or eng.get("price") or price
        if e5 is None or not eb:
            return None
        # 5y return ~ (V5/px)^(1/5) - 1  ->  (1+r)^5 * px = const ; fit const from the engine buy price, rescale to this price unit
        k5 = (1 + hurdle) ** 5 * eb / ep            # in units of the engine's own price
        fns["engine"] = (lambda px, k5=k5: (k5 / (px / price)) ** 0.2 - 1)

    def g(px):
        tot = 0.0
        for k, f in fns.items():
            x = f(px)
            if x is None:
                return None
            tot += w[k] * x
        return tot - hurdle
    lo, hi = price * 0.05, price * 20
    glo, ghi = g(lo), g(hi)
    if glo is None or ghi is None or glo * ghi > 0:
        return None
    for _ in range(60):
        m = (lo + hi) / 2
        gm = g(m)
        if gm is None:
            return None
        if glo * gm <= 0:
            hi = m
        else:
            lo, glo = m, gm
    return (lo + hi) / 2
