"""Pre-export consistency check (2026-12-15, after Muse found label / text mismatches in the export).

    uv run expanse check            # prints problems; exit code 1 if any ERROR

Checks per name (holdings + researched watchlist), against the LATEST run:
  (verdict numbers are not parsed: the export headline is generated from the latest run, the written verdict is shown with its date)
  - CIO view vs your rulings: an item marked `rejected:` in unified.yaml that is still applied -> ERROR
  - thesis text saying "no CIO view" while a CIO view exists (or the reverse) -> WARN
  - method label: valuation_method in results.json vs unified.yaml main/main_source (equity|nav|sotp) -> ERROR if they differ
  - engine values: the run carries price_reporting_ccy when reporting != price currency -> WARN if missing
  - stale estimates: roll_forward replace_by dates in the past -> WARN
  - thesis-break tests: empty template rows in monitors.yaml -> ERROR; no tests -> WARN
"""
from __future__ import annotations

import datetime as dt
import json
import re

import yaml

from .io import company_dir, root

EQ = {"bank_distributable", "broker_owner_earnings", "holdco_de", "holdco_nav_compounding"}


def _latest(t: str, unified: bool = True) -> dict | None:
    rd = company_dir(t) / "runs"
    if not rd.exists():
        return None
    ds = sorted(p for p in rd.iterdir() if (p / "results.json").exists()
                and (("_unified" in p.name) if unified else ("_unified" not in p.name and "_outcomes" not in p.name and "_speculative" not in p.name)))
    return json.loads((ds[-1] / "results.json").read_text()) if ds else None


def _nums(text: str) -> list[float]:
    return [float(x.replace(",", "")) for x in re.findall(r"(?<![\w.])(\d[\d,]*\.\d+|\d{2,}[\d,]*)(?![\w.%])", text)]


def check_one(t: str) -> list[tuple[str, str]]:
    out = []
    cd = company_dir(t)
    if not (cd / "unified.yaml").exists():
        return out
    u = yaml.safe_load((cd / "unified.yaml").read_text()) or {}
    r = _latest(t)
    if not r:
        return [("WARN", f"{t}: unified.yaml but no unified run")]
    w = r["weighted"]["central"]
    # method label
    main = u.get("main")
    exp = {"equity": None, "nav": "holdco_nav_compounding"}.get(main)
    vm = r.get("valuation_method")
    if main in ("equity", "nav") and vm not in EQ:
        out.append(("ERROR", f"{t}: unified.yaml main={main} but the run's valuation_method is {vm}"))
    if main == "nav" and vm != exp:
        out.append(("ERROR", f"{t}: NAV model but valuation_method {vm}"))
    # CIO view vs rejected items (rejected: <date> in unified.yaml)
    rej = {c.get("name") for c in u.get("contrast") or [] if c.get("rejected")}
    cio = r.get("cio_view") or {}
    for it in cio.get("items") or []:
        if it in rej:
            out.append(("ERROR", f"{t}: CIO view still applies '{it}', which the user rejected"))
    # blend exclusions / down-weights (exclude_views): a dated ruling, a known view, a factor in (0, 1) if given
    for x in u.get("exclude_views") or []:
        if not isinstance(x, dict) or x.get("view") not in ("owner", "cio", "engine"):
            out.append(("ERROR", f"{t}: exclude_views entry needs view: owner|cio|engine ({x})"))
        elif not x.get("ruling") or not re.search(r"20\d\d-\d\d-\d\d", str(x.get("ruling"))):
            out.append(("ERROR", f"{t}: exclude_views {x.get('view')} has no dated ruling: it is ignored"))
        elif x.get("factor") is not None and not (isinstance(x["factor"], (int, float)) and 0 < float(x["factor"]) < 1):
            out.append(("ERROR", f"{t}: exclude_views {x.get('view')} factor must be between 0 and 1 (got {x['factor']})"))
        elif x.get("review") and str(x["review"])[:10] < str(__import__('datetime').date.today()):
            out.append(("WARN", f"{t}: exclude_views {x.get('view')} review date {x['review']} has passed: re-rule or remove"))
    if (cd / "decisions.yaml").exists():
        out.append(("ERROR", f"{t}: decisions.yaml exists (inbox retired 2026-12-15): fold it into unified.yaml"))
    # thesis text vs CIO existence
    th = (cd / "thesis.md").read_text() if (cd / "thesis.md").exists() else ""
    head = th[:4000]
    if re.search(r"there is no CIO view today|no CIO view", head) and cio.get("items"):
        if not re.search(r"CIO view shown since|new, single proposal", head):
            out.append(("WARN", f"{t}: thesis says there is no CIO view, but the latest run has one ({len(cio['items'])} items)"))
    # engine currency
    e = _latest(t, unified=False)
    if e:
        mk = e.get("market") or {}
        rep = (yaml.safe_load((cd / "assumptions.yaml").read_text()) or {}).get("reporting_currency") if (cd / "assumptions.yaml").exists() else None
        if rep and mk.get("currency") and rep != mk.get("currency") and rep != {"GBp": "GBP"}.get(mk.get("currency")) and not mk.get("price_reporting_ccy"):
            out.append(("WARN", f"{t}: engine reports in {rep}, price in {mk.get('currency')}, no conversion factor in the run"))
    # stale estimates
    for k, x in (u.get("roll_forward") or {}).items():
        if isinstance(x, dict) and x.get("replace_by") and dt.date.today() > dt.date.fromisoformat(str(x["replace_by"])):
            out.append(("WARN", f"{t}: roll_forward.{k} estimate past replace_by {x['replace_by']}"))
    out += check_monitors(t)
    return out


def check_monitors(t: str) -> list[tuple[str, str]]:
    """Thesis-break tests: a missing file or an empty template row would be exported as 'monitored' -> ERROR (2026-12-15)."""
    p = company_dir(t) / "monitors.yaml"
    if not p.exists():
        return [("WARN", f"{t}: no monitors.yaml (no thesis-break tests)")]
    ind = (yaml.safe_load(p.read_text()) or {}).get("indicators") or []
    if not ind:
        return [("WARN", f"{t}: monitors.yaml has no thesis-break tests")]
    bad = [n for n, i in enumerate(ind) if not str(i.get("name") or "").strip()
           or (i.get("breaks") in (None, "", 0) and i.get("supports") in (None, "", 0) and not i.get("breaks_text"))]
    return [("ERROR", f"{t}: monitors.yaml test row(s) {bad} are empty template rows (no name or no break line)")] if bad else []


def run() -> list[tuple[str, str]]:
    h = yaml.safe_load((root() / "portfolio" / "holdings.yaml").read_text())
    names = [p["ticker"] for p in h.get("positions") or []] + [p["ticker"] for p in h.get("watchlist") or [] if company_dir(p["ticker"]).exists()]
    out = []
    for t in names:
        try:
            out += check_one(t)
        except Exception as ex:  # noqa: BLE001
            out.append(("WARN", f"{t}: check failed ({type(ex).__name__}: {ex})"))
    # verdict.yaml (2026-12-21): required for researched watchlist names (cards + Summary tab); held names fall back to
    # the thesis text until /refresh or /earnings writes one, so a missing verdict there is not reported.
    from .verdict import check_all
    held = {p["ticker"] for p in h.get("positions") or []}
    for line in check_all([t for t in names if t not in held]) + [x for x in check_all(sorted(held)) if "no verdict.yaml" not in x]:
        lvl, msg = line.split(" ", 1)
        out.append(("WARN" if lvl == "WARN" else "INFO", msg))
    return out
