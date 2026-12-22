"""Structured verdict per company (2026-12-21): companies/<T>/verdict.yaml.

One small file the CIO writes at the end of /dd, /refresh and /earnings. The dashboard, the private online copy and the
Navigator read it for the watchlist cards and the company Summary tab, instead of parsing free text in thesis.md.

    uv run expanse verdict T            # show the verdict (and what the engine says now)
    uv run expanse verdict T --draft    # write a draft from the latest runs + monitors (judgement fields marked TODO)

Fields (all text is reader-facing: plain words, no file paths, no sizing or funding — those go in `private_note`):
    as_of            date the verdict was written
    status           ready | gate | wrong_price | speculative | pass | broken | hold | add | trim
    action           one line, what to do ("Buy below ¥919", "Wait for Q1 FY27 results")
    business         ≤ 3 short lines: what the company does
    why_for          up to 3 one-line reasons to own it
    why_against      up to 3 one-line reasons not to (yet)
    implied          one line: what today's price assumes
    gate             {event, date, monitor}: the next dated check that decides
    changes          plain-words list of model changes and proposals with their effect (optional)
    private_note     sizing / funding / anything not for Navigator members (private apps only)
    decision         filled by the engine at build time (never typed): view, label, value, ret5, multiple, buy_below, price
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

import yaml

from .io import company_dir

STATUS = {
    "ready": ("Buy zone", "g", "Price is at or below the buy price, thesis intact."),
    "add": ("Add", "g", "Held: adding is supported at this price."),
    "gate": ("Waiting on a gate", "w", "A dated event decides it; act only after it."),
    "hold": ("Hold", "", "Held: keep, no action."),
    "wrong_price": ("Good business, wrong price", "w", "Quality is there; the price does not clear the hurdle."),
    "speculative": ("Speculative", "spec", "Judged on the five-scenario playbook, not the DCF."),
    "trim": ("Trim / review", "b", "Held: review the position."),
    "pass": ("Pass", "mut", "Not interesting at any reasonable price today."),
    "broken": ("Thesis broken", "b", "A pre-written break line has been hit."),
}
ORDER = ["ready", "add", "gate", "hold", "wrong_price", "speculative", "trim", "pass", "broken"]
STALE_DAYS = 90
# words that must never reach Navigator members through verdict text (sizing / funding / owner decisions)
def _owner_words() -> str:
    from .alias import _OWNERS, ALIAS
    names = [re.escape(x) for x in list(_OWNERS) + [ALIAS] if x and x != "You"]
    return ("|" + "|".join(rf"\b{n}\b" for n in names)) if names else ""


PRIVATE_WORDS = re.compile(r"(?i)\bstarter\b|\bfund(?:ed|ing)? from\b|\b\d+(?:\.\d+)?\s*[–-]\s*\d+(?:\.\d+)?\s*%\s*(?:position|starter|weight)"
                           r"|\bsize\b|\bsizing\b|owner'?s decision|your decision" + _owner_words())


def path(t: str) -> Path:
    return company_dir(t) / "verdict.yaml"


def load(t: str) -> dict | None:
    p = path(t)
    if not p.exists():
        return None
    try:
        d = yaml.safe_load(p.read_text()) or {}
    except Exception:  # noqa: BLE001
        return None
    return d if isinstance(d, dict) else None


def validate(d: dict) -> list[str]:
    out = []
    if d.get("status") not in STATUS:
        out.append(f"status must be one of {', '.join(STATUS)}")
    for k in ("action", "as_of"):
        if not d.get(k):
            out.append(f"missing {k}")
    for k in ("why_for", "why_against", "business"):
        v = d.get(k)
        if v is not None and not isinstance(v, (list, str)):
            out.append(f"{k} must be a list of lines")
        if isinstance(v, list) and len(v) > 3:
            out.append(f"{k}: at most 3 lines")
    for k in ("action", "implied", "why_for", "why_against", "business", "changes"):
        txt = " ".join(d.get(k) or []) if isinstance(d.get(k), list) else str(d.get(k) or "")
        if PRIVATE_WORDS.search(txt):
            out.append(f"{k}: sizing/funding/owner wording belongs in private_note (members see this field)")
    return out


def _lines(x) -> list[str]:
    if not x:
        return []
    return [str(i) for i in x] if isinstance(x, list) else [str(x)]


# ------------------------------------------------------------------ the decision number (engine data, never typed)

def decision(t: str, u: dict | None, e: dict | None, sleeve: str | None) -> dict:
    """ONE decision number per name. Speculative → playbook evidence lens (expected multiple). Otherwise: the CIO view
    when it differs from the unified model (proposals exist), else the unified model, else the engine.
    The buy-below price is taken from the same view (the CIO buy price is re-derived from its value path)."""
    out = {"view": None, "label": None, "ret5": None, "lr": None, "multiple": None, "value": None, "price": None, "ccy": None,
           "buy_below": None, "p15": None, "note": None}
    if sleeve == "speculative":
        try:
            from .playbook import latest as _pl
            pb = _pl(t)
        except Exception:  # noqa: BLE001
            pb = None
        if pb:
            ev = (pb.get("lenses") or {}).get("evidence") or {}
            out.update(view="playbook", label="Scenario model (evidence weights)", multiple=ev.get("expected_multiple"),
                       ret5=None, lr=ev.get("annual_return"), price=pb.get("price"), ccy=pb.get("currency"),
                       note="expected value in 2036 ÷ today's price")
            em = ev.get("expected_multiple")
            if em and pb.get("price"):
                out["buy_below"] = float(pb["price"]) * float(em)          # price at which the expected multiple = 1.0x
            return out
    if u:
        # decision blend (the user 2026-12-22): You 40 / CIO 40 / Engine 20, confidence-weighted (blend.py)
        try:
            from .blend import blend as _bl
            B = _bl(t, u, e)
        except Exception:  # noqa: BLE001
            B = {}
        if B.get("r5") is not None:
            m = u.get("market") or {}
            w = u["weighted"]["central"]
            ws = B["weights"]
            lab = " / ".join(f"{k.replace('owner', 'You').replace('cio', 'CIO').replace('engine', 'Engine').replace('decision', 'Decision')} {100 * x:.0f}" for k, x in ws.items())
            out.update(view="blend", label=f"Blended ({lab})", ret5=B["r5"], lr=B["lr"], price=m.get("price"), ccy=m.get("currency"),
                       buy_below=B["buy_below"], value=w.get("value_today"), p15=(u.get("monte_carlo") or {}).get("p_gt_hurdle_5y"),
                       note="; ".join(B.get("notes") or []) or None, weights=ws, views=B["views"])
            return out
    if u:
        w = u["weighted"]["central"]
        m = u.get("market") or {}
        out.update(price=m.get("price"), ccy=m.get("currency"))
        cio = u.get("cio_view") or (u.get("three_way") or {}).get("cio_view") or {}
        if cio and cio.get("items") and "error" not in cio and cio.get("cagr_5y_eur") is not None:
            out.update(view="cio", label="CIO view (your model + proposed changes)", ret5=cio.get("cagr_5y_eur"),
                       lr=cio.get("irr_long_run_eur"), value=cio.get("value_today"))
            out["buy_below"] = cio.get("price_for_15pct") or _buy_below_from(u, cio, w)
            out["note"] = "your model alone: " + (f"{w.get('cagr_5y_eur') * 100:.1f}%" if w.get("cagr_5y_eur") is not None else "n/a")
            return out
        ms = None
        try:
            ms = (yaml.safe_load((company_dir(t) / "unified.yaml").read_text()) or {}).get("main_source")
        except Exception:  # noqa: BLE001
            pass
        out.update(view="unified", label="your model" if ms in (None, "user") else "Expanse-built model in your structure",
                   ret5=w.get("cagr_5y_eur"), lr=u.get("irr_long_run_eur"), value=w.get("value_today"),
                   buy_below=(u.get("buyzone") or {}).get("price_for_15pct"), p15=(u.get("monte_carlo") or {}).get("p_gt_hurdle_5y"))
        return out
    if e:
        w = e["weighted"]["central"]
        m = e.get("market") or {}
        out.update(view="engine", label="Expanse engine", ret5=w.get("cagr_5y_eur"), value=w.get("value_today"),
                   price=m.get("price"), ccy=m.get("currency"), buy_below=(e.get("buyzone") or {}).get("price_for_15pct"),
                   p15=(e.get("monte_carlo") or {}).get("p_gt_hurdle_5y"))
    return out


def _buy_below_from(u: dict, cio: dict, w: dict) -> float | None:
    """Price at which the CIO view returns 15% a year over 5 years. The unified buy zone scales with the value per share
    (price_for_15pct / value_today is the same discount for a given value path), so apply that ratio to the CIO value."""
    bz = (u.get("buyzone") or {}).get("price_for_15pct")
    v0, v1 = w.get("value_today"), cio.get("value_today")
    if not (bz and v0 and v1):
        return None
    return float(bz) * float(v1) / float(v0)


# ------------------------------------------------------------------ next gate from monitors

def next_gate(t: str) -> dict | None:
    try:
        from .extras import monitor_rows
        rows = monitor_rows(t)
    except Exception:  # noqa: BLE001
        return None
    today = dt.date.today().isoformat()
    due = sorted((r for r in rows if r.get("visible_by") and str(r["visible_by"]) >= today), key=lambda r: str(r["visible_by"]))
    if not due:
        return None
    r = due[0]
    return {"event": r["name"], "date": str(r["visible_by"]), "monitor": r["name"],
            "breaks": str(r.get("breaks") or ""), "supports": str(r.get("supports") or "")}


def top_tests(t: str, n: int = 3) -> list[dict]:
    try:
        from .extras import monitor_rows
        rows = monitor_rows(t)
    except Exception:  # noqa: BLE001
        return []
    from .monitor_spec import ORDER as MO
    rows = sorted(rows, key=lambda r: (MO.get(r["status"], 9) if r["status"] in ("break_signal", "watch") else 5, str(r.get("visible_by") or "9999")))
    return rows[:n]


# ------------------------------------------------------------------ staleness and summary for the UI

def freshness(t: str, d: dict | None) -> dict:
    """{'age_days', 'stale', 'behind_run'}: stale = older than STALE_DAYS; behind_run = a model run is newer than the verdict."""
    if not d or not d.get("as_of"):
        return {"age_days": None, "stale": True, "behind_run": False}
    try:
        a = dt.date.fromisoformat(str(d["as_of"])[:10])
    except ValueError:
        return {"age_days": None, "stale": True, "behind_run": False}
    age = (dt.date.today() - a).days
    rd = company_dir(t) / "runs"
    newest = max((p.name[:10] for p in rd.iterdir() if p.is_dir() and re.match(r"\d{4}-\d\d-\d\d", p.name)), default=None) if rd.exists() else None
    return {"age_days": age, "stale": age > STALE_DAYS, "behind_run": bool(newest and newest > str(a))}


def check_all(tickers: list[str]) -> list[str]:
    """Warnings for `expanse check`: researched names without a verdict, invalid ones, stale ones."""
    out = []
    for t in tickers:
        cd = company_dir(t)
        if not (cd / "runs").exists():
            continue
        d = load(t)
        if d is None:
            out.append(f"WARN {t}: no verdict.yaml (the watchlist card and Summary tab fall back to older text) — `expanse verdict {t} --draft`")
            continue
        for p in validate(d):
            out.append(f"WARN {t}: verdict.yaml {p}")
        f = freshness(t, d)
        if f["stale"]:
            out.append(f"WARN {t}: verdict.yaml older than {STALE_DAYS} days ({d.get('as_of')})")
        elif f["behind_run"]:
            out.append(f"INFO {t}: a model run is newer than verdict.yaml ({d.get('as_of')}); review the verdict")
    return out


# ------------------------------------------------------------------ draft

def draft(t: str, write: bool = True, force: bool = False) -> str:
    from .ui import latest_runs
    import yaml as _y
    cd = company_dir(t)
    if not cd.exists():
        raise SystemExit(f"{t}: no company folder")
    h = _y.safe_load((cd.parent.parent / "portfolio" / "holdings.yaml").read_text()) or {}
    row = next((x for x in (h.get("positions") or []) + (h.get("watchlist") or []) if x.get("ticker") == t), {})
    held = row in (h.get("positions") or [])
    u, e, _, _ = latest_runs(t)
    dc = decision(t, u, e, row.get("sleeve"))
    g = next_gate(t)
    if row.get("sleeve") == "speculative":
        st = "speculative"
    elif held:
        st = "hold"
    elif dc.get("ret5") is not None and dc["ret5"] >= 0.15 and dc.get("price") and dc.get("buy_below") and dc["price"] <= dc["buy_below"]:
        st = "ready"
    elif dc.get("ret5") is not None and dc["ret5"] >= 0.15:
        st = "gate"
    else:
        st = "wrong_price"
    bb = dc.get("buy_below")
    d = {"as_of": dt.date.today().isoformat(), "status": st,
         "action": (f"TODO: e.g. 'Buy below {bb:,.0f}'" if bb else "TODO: one line, what to do"),
         "business": [row.get("description") or "TODO: what the company does, ≤ 3 lines"],
         "why_for": ["TODO"], "why_against": ["TODO"],
         "implied": "TODO: what today's price assumes (from the reverse DCF)",
         "gate": ({"event": g["event"], "date": g["date"], "monitor": g["monitor"]} if g else {"event": "TODO", "date": "TODO"}),
         "changes": [], "private_note": ""}
    txt = ("# Verdict (reader-facing; plain words, no sizing/funding: use private_note). Written by the CIO at /dd, /refresh, /earnings.\n"
           "# The decision number is NOT typed here: the dashboard reads it from the latest runs (see src/expanse/verdict.py).\n"
           + _y.safe_dump(d, sort_keys=False, allow_unicode=True, width=140))
    if write:
        p = path(t)
        if p.exists() and not force:
            raise SystemExit(f"{p} exists (use --force to overwrite)")
        p.write_text(txt)
    return txt


def show(t: str) -> str:
    from .ui import latest_runs
    import yaml as _y
    d = load(t)
    h = _y.safe_load((company_dir(t).parent.parent / "portfolio" / "holdings.yaml").read_text()) or {}
    row = next((x for x in (h.get("positions") or []) + (h.get("watchlist") or []) if x.get("ticker") == t), {})
    u, e, _, _ = latest_runs(t)
    dc = decision(t, u, e, row.get("sleeve"))
    lines = [f"{t}: decision view = {dc['label']}"]
    if dc.get("multiple") is not None:
        lines.append(f"  expected multiple {dc['multiple']:.2f}x · price for 1.0x {dc['buy_below']:,.2f} {dc.get('ccy') or ''}")
    elif dc.get("ret5") is not None:
        lines.append(f"  5y {dc['ret5'] * 100:.1f}% · value {dc['value']:,.2f} · buy below (15%) "
                     + (f"{dc['buy_below']:,.2f}" if dc.get("buy_below") else "n/a") + f" {dc.get('ccy') or ''} · price {dc.get('price')}")
    if d:
        lines.append(f"  verdict {d.get('as_of')}: [{d.get('status')}] {d.get('action')}")
        for p in validate(d):
            lines.append(f"  ! {p}")
    else:
        lines.append("  no verdict.yaml (expanse verdict T --draft)")
    return "\n".join(lines)


# ------------------------------------------------------------------ derived status for holdings (2026-12-22)

def monitor_health(t: str) -> dict:
    """Thesis-test summary from monitors.yaml: {'status': broken|watch|ok|none, 'n_watch', 'n_break', 'names'}."""
    try:
        from .extras import monitor_rows
        rows = monitor_rows(t)
    except Exception:  # noqa: BLE001
        rows = []
    if not rows:
        return {"status": "none", "n_watch": 0, "n_break": 0, "names": []}
    br = [r["name"] for r in rows if r["status"] == "break_signal"]
    wa = [r["name"] for r in rows if r["status"] == "watch"]
    return {"status": "broken" if br else ("watch" if wa else "ok"), "n_break": len(br), "n_watch": len(wa), "names": br or wa}


def derived_status(t: str, row: dict, dc: dict, weak_line: float = 0.10, hurdle: float = 0.15) -> tuple[str, str]:
    """Status for a HELD name without typing anything: verdict.yaml wins when present; otherwise from the engine data.
    broken = thesis_status broken or a break signal in monitors; speculative = its own sleeve; trim = decision 5y below
    `weak_line` (review, never an automatic sale); add = price at or below the buy-below price; wrong_price = Q >= 80 but
    below the hurdle; else hold. Returns (status, reason)."""
    v = load(t)
    if v and v.get("status") in STATUS:
        return v["status"], "written verdict " + str(v.get("as_of") or "")
    mh = monitor_health(t)
    if row.get("thesis_status") == "broken" or mh["status"] == "broken":
        return "broken", "break signal: " + ", ".join(mh["names"][:2]) if mh["names"] else "thesis marked broken"
    if row.get("sleeve") == "speculative":
        return "speculative", "judged on the scenario model"
    r5 = dc.get("ret5")
    if r5 is None:
        return "hold", "no model yet"
    p, b = dc.get("price"), dc.get("buy_below")
    if r5 < weak_line:
        return "trim", f"5y {r5 * 100:.1f}% below the {weak_line:.0%} line: review"
    if p and b and p <= b:
        return "add", "price at or below the buy-below price"
    q = (row.get("views") or {}).get("q")
    if r5 < hurdle and q is not None and q >= 80:
        return "wrong_price", f"Q {q:.0f}, 5y {r5 * 100:.1f}% below the hurdle"
    return "hold", f"5y {r5 * 100:.1f}%"


def prev_ret5(t: str) -> tuple[float | None, str | None]:
    """5y return of the previous unified run with a different date (for 'changed since last run')."""
    import json
    rd = company_dir(t) / "runs"
    if not rd.exists():
        return None, None
    runs = sorted(p for p in rd.iterdir() if "_unified" in p.name and (p / "results.json").exists())
    if len(runs) < 2:
        return None, None
    last_day = runs[-1].name[:10]
    older = [p for p in runs if p.name[:10] < last_day]
    if not older:
        return None, None
    try:
        r = json.loads((older[-1] / "results.json").read_text())
        return (r.get("weighted") or {}).get("central", {}).get("cagr_5y_eur"), older[-1].name[:10]
    except Exception:  # noqa: BLE001
        return None, None
