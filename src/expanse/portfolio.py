"""Portfolio layer: forced rankings, guidance flags, exposure reporting, cash deployment.

Inputs:
  portfolio/holdings.yaml            – positions, weights, sleeve, tags
  companies/<T>/runs/<latest>/results.json  – engine outputs (central CAGR, P(>15%), Q, etc.)

Rules (see profile.yaml): quality + DCF drive the ranking; speculative ranked separately and never a
funding source unless thesis broken; guidance items are flags, exposures are reported only.
"""
from __future__ import annotations

import json
from pathlib import Path

import yaml

from .io import company_dir, load_profile, root
from .quality import speculative_score, ranking_score
from .legacy import upgrade as _legacy_upgrade


def load_holdings(path: Path | None = None) -> dict:
    if path is None:
        from .holdings_io import load
        return load(drift=True)
    return yaml.safe_load(path.read_text())


def latest_result(ticker: str, prefer_unified: bool = True) -> dict | None:
    """Latest run. The unified model (your structure, runs/<date>_unified*) drives decisions when it exists;
    prefer_unified=False returns the latest Expanse-engine run (used as the cross-check column)."""
    runs = company_dir(ticker) / "runs"
    if not runs.exists():
        return None
    dirs = sorted(p for p in runs.iterdir() if (p / "results.json").exists())
    uni = [p for p in dirs if "_unified" in p.name]
    eng = [p for p in dirs if "_unified" not in p.name and "_outcomes" not in p.name and "_speculative" not in p.name]
    pick = (uni or eng) if prefer_unified else eng
    return _legacy_upgrade(json.loads((pick[-1] / "results.json").read_text())) | {"run": pick[-1].name} if pick else None


def build_rankings(h: dict) -> dict:
    core, opt, missing = [], [], []
    for pos in h["positions"]:
        t = pos["ticker"]
        res = latest_result(t)
        if res is None:
            missing.append(t)
            continue
        cagr = res["weighted"]["central"]["cagr_5y_eur"]
        Q = res.get("quality_score")
        row = {"ticker": t, "sleeve": pos["sleeve"], "weight": pos["weight"], "central_5y_eur": cagr,
               "p_gt_15": res["monte_carlo"].get("p_gt_hurdle_5y"), "quality": Q,
               "confidence": res["confidence"]["final"], "run": res["run"],
               "model": "unified" if res.get("model") == "unified" else "engine",
               "long_run_eur": res.get("irr_long_run_eur"),
               "cio_5y_eur": (((res.get("three_way") or {}).get("cio_view") or {}).get("cagr_5y_eur")),
               "cio_long_run_eur": (((res.get("three_way") or {}).get("cio_view") or {}).get("irr_long_run_eur")),
               "engine_5y_eur": (((res.get("three_way") or {}).get("expanse_engine") or {}).get("central_5y_eur")),
               "thesis_status": pos.get("thesis_status", "intact")}
        if pos["sleeve"] == "speculative":
            # decision model = outcome tree (the user 2026-12-07); DCF kept as reference
            from .outcomes import latest as _otree
            ot = _otree(t)
            if ot:
                hs = {"intact": 1.0, "watch": 0.6, "strained": 0.3, "broken": 0.0}
                row.update(model="outcome_tree", outcome_10y_eur=ot["cagr_10y_eur"], multibagger_payoff=ot["multibagger_payoff"],
                           implied_multibagger_p=ot["implied_multibagger_p_for_hurdle"], p_loss_gt_50=ot["p_loss_gt_50"],
                           thesis_health=ot.get("thesis_health"))
                ev = (ot.get("evidence_score") or 2.5) / 5
                th = hs.get((ot.get("thesis_health") or "watch").lower(), 0.6)
                pay = max(0.0, min(1.0, (ot["cagr_10y_eur"] + 0.05) / 0.30))
                row["score"] = round(100 * (0.4 * ev + 0.3 * th + 0.3 * pay), 1)
                row["dcf_5y_eur"] = row["central_5y_eur"]
                row["central_5y_eur"] = ot["cagr_10y_eur"]     # decision return for this sleeve (10y outcome tree)
            else:
                o = res.get("speculative") or {}
                row["score"] = speculative_score(cagr, o.get("evidence_strength", 0.0), o.get("thesis_health", 1.0))
            opt.append(row)
        else:
            if Q is None:
                missing.append(f"{t} (no quality.yaml)")
                continue
            # decision blend (the user 2026-12-22): ranking, next euro and the switch rule use the blended 5y
            row["owner_5y_eur"] = cagr
            try:
                from .blend import blend as _bl
                u_ = res if res.get("model") == "unified" or "three_way" in res else None
                e_ = latest_result(t, prefer_unified=False) if u_ else res
                B = _bl(t, u_, e_ if u_ else res)
                if B.get("r5") is not None:
                    row.update(central_5y_eur=B["r5"], long_run_eur=B["lr"], blend_weights=B["weights"], blend_notes=B["notes"],
                               buy_below=B["buy_below"], model="blend")
            except Exception as ex:  # noqa: BLE001
                row["blend_notes"] = [f"blend error: {ex}"]
            row["score"] = ranking_score(row["central_5y_eur"], Q)
            core.append(row)
    # forced ranking, no ties: score, then P(>15%), then quality, then ticker
    key = lambda r: (-r["score"], -(r["p_gt_15"] or 0), -(r["quality"] or 0), r["ticker"])  # noqa: E731
    core.sort(key=key)
    opt.sort(key=key)
    for i, r in enumerate(core, 1):
        r["rank"] = i
    for i, r in enumerate(opt, 1):
        r["rank"] = i
    # watchlist speculative names (fix 2026-12-22, EXMP): scored the same way and placed against the held sleeve
    # ("would rank #k"), never ranked into it and never a funding target
    watch = []
    for w_ in (h.get("watchlist") or []) + (h.get("candidates") or []):
        if w_.get("sleeve") != "speculative":
            continue
        from .outcomes import latest as _otree
        ot = _otree(w_["ticker"])
        if not ot:
            continue
        hs = {"intact": 1.0, "watch": 0.6, "strained": 0.3, "broken": 0.0}
        ev = (ot.get("evidence_score") or 2.5) / 5
        th = hs.get((ot.get("thesis_health") or "watch").lower(), 0.6)
        pay = max(0.0, min(1.0, (ot["cagr_10y_eur"] + 0.05) / 0.30))
        sc = round(100 * (0.4 * ev + 0.3 * th + 0.3 * pay), 1)
        watch.append({"ticker": w_["ticker"], "sleeve": "speculative", "weight": 0.0, "model": "outcome_tree", "score": sc,
                      "outcome_10y_eur": ot["cagr_10y_eur"], "multibagger_payoff": ot["multibagger_payoff"],
                      "implied_multibagger_p": ot["implied_multibagger_p_for_hurdle"], "p_loss_gt_50": ot["p_loss_gt_50"],
                      "thesis_health": ot.get("thesis_health"), "would_rank": 1 + sum(1 for r in opt if r["score"] >= sc)})
    watch.sort(key=lambda r: (-r["score"], r["ticker"]))
    return {"core_satellite": core, "speculative": opt, "speculative_watch": watch, "unranked": missing}


def guidance_flags(h: dict, rk: dict) -> list[str]:
    prof = load_profile()
    g = prof["portfolio_guidance"]
    flags = []
    lo = g["position_size"]["min"]
    from .sleeves import size_flag, suggest
    for p in h["positions"]:
        w = p["weight"]
        if p["sleeve"] == "speculative":
            continue        # per-name speculative size is a soft mental model (the user 2026-12-08): no flag
        if w < lo:
            flags.append(f"GUIDE {p['ticker']} weight {w:.1%} below the {lo:.0%} starter minimum")
        sf = size_flag(w, suggest(p["ticker"], p))
        if sf and "alert" in sf:
            flags.append(f"GUIDE {p['ticker']} {sf}: review at the next earnings / quarterly review (no automatic trim)")
    ow = sum(p["weight"] for p in h["positions"] if p["sleeve"] == "speculative")
    # sleeve total: informational only (shown on the Speculative page), no flag
    drivers: dict[str, list] = {}
    for p in h["positions"]:
        if p.get("driver"):
            drivers.setdefault(p["driver"], []).append(p)
    for d, ps in drivers.items():
        if len(ps) > 1 and not all(p.get("deliberate_overlap") for p in ps):
            flags.append(f"GUIDE same driver '{d}': {', '.join(p['ticker'] for p in ps)} — mark deliberate_overlap or justify")
    for p in h["positions"]:
        if p["sleeve"] == "speculative" and p.get("thesis_status") == "broken":
            flags.append(f"ACTION {p['ticker']} speculative thesis BROKEN → exit candidate / funding source")
    return flags


def exposures(h: dict) -> dict:
    out: dict[str, dict] = {}
    tot = {"ai_hardware": 0.0, "nordic": 0.0, "us_listed": 0.0, "mag7": 0.0}
    geo, sector = {}, {}
    for p in h["positions"]:
        w = p["weight"]
        tags = set(p.get("tags", []))
        lt = p.get("lookthrough", {})  # for ETFs: {"ai_hardware": 0.3, "mag7": 0.25, ...}
        tot["ai_hardware"] += w * (lt.get("ai_hardware", 1.0 if "ai_hardware" in tags else 0.0))
        tot["mag7"] += w * (lt.get("mag7", 1.0 if "mag7" in tags else 0.0))
        tot["nordic"] += w * (1.0 if "nordic" in tags else 0.0)
        tot["us_listed"] += w * (1.0 if p.get("listing") == "US" else 0.0)
        for k, v in (p.get("revenue_geography") or {}).items():
            geo[k] = geo.get(k, 0) + w * v
        if p.get("sector"):
            sector[p["sector"]] = sector.get(p["sector"], 0) + w
    invested = sum(p["weight"] for p in h["positions"])
    out["totals_pct_portfolio"] = tot
    out["totals_pct_invested"] = {k: v / invested for k, v in tot.items()} if invested else {}
    out["revenue_geography"] = dict(sorted(geo.items(), key=lambda x: -x[1]))
    out["sector"] = dict(sorted(sector.items(), key=lambda x: -x[1]))
    out["cash"] = h.get("cash", 0)
    out["invested"] = invested
    return out


def deployment(h: dict, rk: dict, hurdle: float = 0.15) -> dict:
    """Next-euro recipients: ranked holdings/candidates clearing the hurdle with room under their sleeve's sizing alert.
    Speculative names are suggested only as stepped buys (ideally after 30%+ drawdowns)."""
    from .sleeves import suggest
    weights = {p["ticker"]: p["weight"] for p in h["positions"]}
    byt = {p["ticker"]: p for p in h["positions"]}
    cands = list(h.get("watchlist") or []) + list(h.get("candidates") or [])
    recips = []
    for r in rk["core_satellite"]:
        if r["central_5y_eur"] >= hurdle and r["thesis_status"] == "intact":
            # room up to the sleeve's alert level (no global maximum since 2026-12-09)
            ref = (suggest(r["ticker"], byt.get(r["ticker"], {"sleeve": r.get("sleeve")})).get("size_ref") or {})
            cap = ref.get("alert") or ref.get("initial_max") or 0.07
            room = max(cap - weights.get(r["ticker"], 0), 0)
            if room > 0:
                recips.append({"ticker": r["ticker"], "rank": r["rank"], "central_5y_eur": r["central_5y_eur"],
                               "p_gt_15": r["p_gt_15"], "room_to_max": room, "confidence": r["confidence"]})
    opt_steps = [{"ticker": r["ticker"], "central_5y_eur": r["central_5y_eur"],
                  "note": "stepped buy only; prefer after 30%+ drawdown; only if the playbook add test passes"}
                 for r in rk["speculative"] if r["central_5y_eur"] >= hurdle and r["thesis_status"] == "intact"]
    # funding order (the user 2026-12-07): plain satellites first (lowest-ranked first), then near-core satellites, then core
    from .analytics import funding_order
    funding = funding_order()[:3]
    return {"cash": h.get("cash", 0), "next_euro": recips[:5], "speculative_steps": opt_steps,
            "candidates_to_underwrite": cands, "lowest_ranked_funding_sources": funding,
            "verdict": ("deploy to next_euro in steps at the next earnings/quarterly review"
                        if recips else "nothing clears the hurdle — hold cash; do not force deployment")}


def switch_test(rk: dict, hold: str, cand_cagr: float, thesis_break_hit: bool, gap: float = 0.03) -> dict:
    row = next((r for r in rk["core_satellite"] + rk["speculative"] if r["ticker"] == hold), None)
    if row is None:
        raise KeyError(hold)
    d = cand_cagr - row["central_5y_eur"]
    ok = d >= gap and thesis_break_hit
    if row["sleeve"] == "speculative" and row["thesis_status"] != "broken":
        ok = False
    return {"holding": hold, "holding_cagr": row["central_5y_eur"], "candidate_cagr": cand_cagr, "gap": d,
            "thesis_break_hit": thesis_break_hit, "switch": ok,
            "reason": ("speculative holdings are not a funding source unless thesis broken"
                       if row["sleeve"] == "speculative" else
                       f"needs gap ≥ {gap:.0%} AND a pre-written thesis-break signal")}
