"""Sleeve classification, sizing references and sector groups.

Sleeve rule (suggestion; your label in holdings.yaml always wins, mismatches are flagged):
  core         Q >= 75, durability >= 3.5, balance sheet >= 4, no factor < 2.5, confidence not low
  satellite    not core, Q >= 55, proven business model (positive operating profit)
  speculative  your list (new-market creators, value depends on a multibagger) - never auto-assigned
Satellite "near core" (high growth + speculative): Q >= 70 and (5y revenue growth >= 15% or speculative evidence).

Sizing references (profile.yaml sizing; guidance only - used by Fit / Builds, never hard limits):
  core            initial <= 7%; may grow if it proves itself; alert at 10% (Q < 80) or 12% (Q >= 80)
  satellite_near  initial <= 7%; may grow, more carefully; alert at 9%
  satellite       initial ~5%; alert above 6%; first funding sources (subject to execution / earnings)
  speculative     per profile.yaml sleeve rules
"""
from __future__ import annotations

import yaml

from .io import company_dir, load_profile, root

SECTOR_GROUPS = {
    "Semiconductors & equipment": ["Semiconductors", "Semiconductor equipment", "Electronic components"],
    "Software": ["Vertical software", "Infrastructure software", "Design software", "Public safety technology", "Software",
                 "Cybersecurity", "Analytics"],
    "Internet & e-commerce": ["Interactive media", "Internet retail & cloud", "E-commerce & fintech"],
    "Industrial compounders": ["Industrial technology", "Industrial compounder", "Specialist distribution",
                               "Specialty chemicals", "Industrial serial acquirer", "Industrials", "Industrial services"],
    "Healthcare & life science": ["CRO", "Medical devices", "Medtech & life science", "Life-science tools",
                                  "Diagnostics", "Pharma packaging", "Medtech", "Biotech", "CDMO", "Animal diagnostics",
                                  "Testing laboratories", "Healthcare services"],
    "Financials": ["Brokerage", "Holding company", "Payments", "Asset management", "Digital banking"],
    "Aerospace, defence & space": ["Aerospace parts", "Aero engines", "Space", "Aerospace", "Aerospace components",
                                   "Space & defence components", "Defence technology"],
    "Technology hardware": ["Networking", "Networking equipment", "Technology"],
    "Consumer": ["Food retail", "Luxury", "Gaming", "Consumer IP", "Funeral services"],
    "AI models": ["AI models"],
}
_SECTOR_TO_GROUP = {s: g for g, ss in SECTOR_GROUPS.items() for s in ss}


def sector_group(row: dict) -> str:
    return row.get("sector_group") or _SECTOR_TO_GROUP.get(row.get("sector") or "", row.get("sector") or "—")


def _quality(t: str):
    from .io import load_quality
    from .quality import quality_score
    try:
        q = load_quality(t)
    except Exception:  # noqa: BLE001
        return None, {}
    if q is None:
        return None, {}
    return quality_score(q), {k: q.factors[k].score for k in q.factors}


def suggest(t: str, row: dict, views: dict | None = None) -> dict:
    """Suggested sleeve + near-core flag + sizing reference + reasons."""
    Q, f = _quality(t)
    conf = (views or {}).get("conf")
    reasons = []
    if row.get("sleeve") == "speculative":
        sug = "speculative"
        reasons.append("your speculative list (not auto-assigned)")
    elif Q is None:
        sug = row.get("sleeve") or "satellite"
        reasons.append("no quality score yet")
    else:
        fails = []
        if Q < 75:
            fails.append(f"Q {Q:.1f} < 75")
        if f.get("durability", 0) < 3.5:
            fails.append(f"durability {f.get('durability')} < 3.5")
        if f.get("balance_sheet", 0) < 4:
            fails.append(f"balance sheet {f.get('balance_sheet')} < 4")
        low = [k for k, v in f.items() if v < 2.5]
        if low:
            fails.append("factor < 2.5: " + ", ".join(low))
        if conf == "low":
            fails.append("confidence low")
        if not fails:
            sug = "core"
            reasons.append(f"Q {Q:.1f}, durability {f.get('durability')}, balance sheet {f.get('balance_sheet')}")
        else:
            sug = "satellite" if Q >= 55 else "watch"
            reasons += fails
    near = False
    if sug == "satellite" and Q is not None and Q >= 70:
        g5 = _growth5(t)
        if (g5 is not None and g5 >= 0.15) or _has_speculative(t):
            near = True
            reasons.append("near core: Q ≥ 70 with high growth / speculative" + (f" (5y rev CAGR {g5:.0%})" if g5 else ""))
    override = row.get("near_core")
    if override is not None:
        near = bool(override)
    prof = (load_profile().get("sizing") or {})
    key = "core" if (row.get("sleeve") == "core") else ("speculative" if row.get("sleeve") == "speculative"
                                                        else ("satellite_near" if near else "satellite"))
    ref = dict(prof.get(key) or {})
    if key == "core" and Q is not None:
        ref["alert"] = ref.get("alert_high_quality" if Q >= 80 else "alert", ref.get("alert"))
    return {"suggested": sug, "label": row.get("sleeve"), "mismatch": bool(row.get("sleeve") not in (sug, None)
                                                                         and row.get("sleeve") != "speculative"),
            "near_core": near, "size_key": key, "size_ref": ref, "reasons": reasons, "q": Q}


def _growth5(t: str):
    import glob
    import json
    fs = sorted(glob.glob(str(company_dir(t) / "sources" / "fundamentals_*.json")))
    if not fs:
        return None
    try:
        return json.loads(open(fs[-1]).read()).get("derived", {}).get("revenue_cagr_5y")
    except Exception:  # noqa: BLE001
        return None


def _has_speculative(t: str) -> bool:
    p = company_dir(t) / "quality.yaml"
    try:
        q = yaml.safe_load(p.read_text()) if p.exists() else {}
        return bool((q or {}).get("speculative"))
    except Exception:  # noqa: BLE001
        return False


def size_flag(weight: float, sug: dict) -> str | None:
    if sug.get("size_key") == "speculative":
        return None                     # soft mental model only (the user 2026-12-08)
    ref = sug.get("size_ref") or {}
    alert = ref.get("alert")
    if alert and weight >= alert:
        return f"weight {weight:.1%} ≥ alert {alert:.0%} ({sug['size_key'].replace('_', ' ')})"
    ini = ref.get("initial_max")
    if ini and weight > ini:
        return f"above initial reference {ini:.1%} (allowed if it has proven itself)"
    return None


def all_suggestions() -> dict:
    from .ui import latest_runs, views
    from .holdings_io import load
    h = load(drift=True)
    out = {}
    for r in (h.get("positions") or []) + (h.get("watchlist") or []):
        u, e, _, _ = latest_runs(r["ticker"])
        out[r["ticker"]] = suggest(r["ticker"], r, views(u, e))
    return out
