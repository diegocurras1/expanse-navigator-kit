"""Price refresh: latest market price -> facts (unified.yaml, assumptions.yaml, outcomes.yaml) -> rerun.

Only the price fact is refreshed (FX conversion facts, shares, debt and cash stay as dated facts; stale ones show
on the Freshness page). Safety: the snapshot currency must match the model's price currency, and a move larger than
40% versus the stored price is NOT written (split / unit / pence-vs-pounds risk) - it is reported for review.
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys

from .io import company_dir, root

MAX_MOVE = 0.40
_CCY_ALIAS = {"GBp": "GBX", "GBX": "GBX", "GBP": "GBP"}


def _ry():
    from ruamel.yaml import YAML
    y = YAML()
    y.preserve_quotes = True
    y.width = 160
    return y


def _holding(t: str) -> dict:
    import yaml
    h = yaml.safe_load((root() / "portfolio" / "holdings.yaml").read_text())
    return next((p for p in h["positions"] + (h.get("watchlist") or []) + (h.get("candidates") or [])
                 if p["ticker"].upper() == t.upper()), {})


def snapshot(t: str) -> dict:
    from . import data
    p = data.price_snapshot(t, company_dir(t) / "sources", _holding(t).get("yf_symbol"))
    d = json.loads(open(p).read())
    d["_file"] = p.name if hasattr(p, "name") else str(p)
    return d


def _ccy_ok(snap_ccy: str | None, model_ccy: str | None, stored: float | None, new: float) -> tuple[bool, str]:
    if stored and abs(new / stored - 1) > MAX_MOVE:
        return False, f"move {new / stored - 1:+.0%} vs stored {stored:,.2f} exceeds {MAX_MOVE:.0%}: check split / units before writing"
    if snap_ccy and model_ccy:
        a, b = _CCY_ALIAS.get(snap_ccy, snap_ccy), _CCY_ALIAS.get(model_ccy, model_ccy)
        if a != b and not (a == "GBX" and b in ("GBP", "GBX") and stored and abs(new / stored - 1) < MAX_MOVE):
            return False, f"snapshot currency {snap_ccy} != model price currency {model_ccy}"
    return True, ""


def _edit_price_block(text: str, parent: str, new: float, date: str, src: str) -> tuple[str, float | None, str | None]:
    """Line-level edit of `<parent>:\n  price:` (block or flow mapping). Returns (text, stored, model_ccy_hint).
    Only the value/source/date of that one mapping change, so the rest of the file is untouched."""
    import re
    lines = text.split("\n")
    # find parent block
    pi = next((k for k, l in enumerate(lines) if re.match(rf"^{parent}:\s*(#.*)?$", l)), None)
    if pi is None:
        return text, None, None
    k = pi + 1
    while k < len(lines) and not re.match(r"^\s+price:", lines[k]):
        if lines[k] and not lines[k].startswith(" "):
            return text, None, None
        k += 1
    if k >= len(lines):
        return text, None, None
    ind = len(lines[k]) - len(lines[k].lstrip())
    line = lines[k]
    m = re.match(r"^(\s+price:\s*)\{(.*)\}\s*$", line)
    if m:  # flow mapping on one line
        body = m.group(2)
        sv = re.search(r"value:\s*([-\d.]+)", body)
        stored = float(sv.group(1)) if sv else None
        body = re.sub(r"value:\s*[-\d.]+", f"value: {new:.4f}".rstrip("0").rstrip("."), body, 1)
        body = re.sub(r'source:\s*("([^"\\]|\\.)*"|\'[^\']*\'|[^,]*)', f'source: "{src}"', body, 1)
        body = re.sub(r"date:\s*[^,}]+", f"date: '{date}'", body, 1)
        lines[k] = f"{m.group(1)}{{{body}}}"
        return "\n".join(lines), stored, None
    # block mapping: children with greater indent
    stored = None
    e = k + 1
    while e < len(lines) and (not lines[e].strip() or len(lines[e]) - len(lines[e].lstrip()) > ind):
        e += 1
    child = None
    out = lines[:k + 1]
    q = k + 1
    while q < e:
        l = lines[q]
        cm = re.match(r"^(\s+)(value|source|date):(.*)$", l)
        if cm and child is None:
            child = len(cm.group(1))
        if cm and len(cm.group(1)) == child:
            key = cm.group(2)
            # skip continuation lines of multi-line scalars
            r = q + 1
            while r < e and lines[r].strip() and len(lines[r]) - len(lines[r].lstrip()) > child:
                r += 1
            if key == "value":
                try:
                    stored = float(cm.group(3).strip().strip("'\""))
                except ValueError:
                    stored = None
                out.append(f"{cm.group(1)}value: {round(new, 4)}")
            elif key == "source":
                out.append(f'{cm.group(1)}source: "{src}"')
            else:
                out.append(f"{cm.group(1)}date: '{date}'")
            q = r
            continue
        out.append(l)
        q += 1
    out += lines[e:]
    return "\n".join(out), stored, None


def _ccy_field(text: str, keys: list[str]) -> str | None:
    import re
    for k in keys:
        m = re.search(rf"{k}:\s*['\"]?([A-Za-z]{{3}})", text)
        if m:
            return m.group(1)
    return None


def refresh_price(t: str, snap: dict | None = None) -> dict:
    """Write the latest price into the model files (minimal line edits). Returns a log dict."""
    t = company_dir(t).name
    snap = snap or snapshot(t)
    new = snap.get("price")
    if new is None:
        return {"ticker": t, "ok": False, "msg": "no price in snapshot"}
    new = float(new)
    date = str(snap.get("price_date"))
    src = f"expanse refresh (sources/price_{dt.date.today()}.json, Yahoo Finance via yfinance)"
    log = {"ticker": t, "ok": True, "price": new, "date": date, "written": [], "skipped": []}
    cd = company_dir(t)
    for fname, parent, ccy_keys in (("unified.yaml", "facts", [r"\n\s+price"]), ("assumptions.yaml", "market", ["trading_currency"]),
                                    ("outcomes.yaml", "start", ["price_currency"]),
                                    ("speculative.yaml", "start", ["price_currency", "currency"])):
        p = cd / fname
        if not p.exists():
            continue
        if fname in ("outcomes.yaml", "speculative.yaml") and not _filled(p):
            continue   # unfilled template (e.g. a core name's outcome tree): nothing to refresh, and the run would fail
        txt = p.read_text()
        if fname == "unified.yaml":
            import re
            m = re.search(r"currency:\s*\{[^}]*price:\s*([A-Za-z]{3})", txt) or re.search(r"^currency:\n(?:\s+.*\n)*?\s+price:\s*([A-Za-z]{3})", txt, re.M)
            mccy = m.group(1) if m else None
        else:
            mccy = _ccy_field(txt, ccy_keys)
        new_txt, stored, _ = _edit_price_block(txt, parent, new, date, src)
        if stored is None and new_txt == txt:
            continue
        ok, why = _ccy_ok(snap.get("currency"), mccy, stored, new)
        if not ok:
            log["skipped"].append(f"{fname}: {why}")
            log["ok"] = False
            continue
        p.write_text(new_txt)
        log["written"].append(f"{fname} {stored} -> {new:.2f}")
    return log


def _filled(p) -> bool:
    """True when a speculative / outcome-tree file has real start facts (shares), i.e. is not the blank template."""
    import yaml
    try:
        d = yaml.safe_load(p.read_text()) or {}
    except Exception:  # noqa: BLE001
        return False
    st = d.get("start") or {}
    sh = st.get("shares_fully_diluted", st.get("shares"))
    v = sh.get("value") if isinstance(sh, dict) else sh
    return v is not None


def rerun(t: str, engine: bool = True) -> list[str]:
    """Rerun the models after a fact change (subprocess so each run is isolated). No UI rebuild here.

    The engine runs first (2026-12-21): assumptions.yaml carries the new price, so its saved run must match it (the
    unified report's engine cross-check, gap split and `expanse apply` all read the latest engine run)."""
    cd = company_dir(t)
    out = []
    exe = [sys.executable, "-m", "expanse.cli"]
    steps = []
    if engine and (cd / "assumptions.yaml").exists():
        steps.append(["run", t])
    if (cd / "unified.yaml").exists():
        steps.append(["unified", t])
    if ((cd / "speculative.yaml").exists() and _filled(cd / "speculative.yaml")) or \
            ((cd / "outcomes.yaml").exists() and _filled(cd / "outcomes.yaml")):
        steps.append(["outcomes", t])
    for s in steps:
        r = subprocess.run(exe + s, capture_output=True, text=True, cwd=root(), env={**__import__("os").environ, "EXPANSE_NO_UI": "1"})
        out.append(f"$ expanse {' '.join(s)} -> exit {r.returncode}")
        tail = (r.stdout + r.stderr).strip().splitlines()[-3:]
        out += [f"    {x}" for x in tail]
    return out


def tickers_all() -> list[str]:
    import yaml
    h = yaml.safe_load((root() / "portfolio" / "holdings.yaml").read_text())
    return [p["ticker"] for p in h["positions"] + (h.get("watchlist") or []) if company_dir(p["ticker"]).exists()]
