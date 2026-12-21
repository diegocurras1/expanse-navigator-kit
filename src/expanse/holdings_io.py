"""Holdings: load (with price drift), snapshots, edits, imports.

Weights in holdings.yaml are your snapshot (as of `as_of`). Between snapshots the weights drift with prices:
    w_i(today) ∝ w_i(snapshot) × P_i,EUR(today) / P_i,EUR(snapshot date)
renormalised so positions + cash = 100% (cash does not move). Computed from the daily price cache that `expanse perf`
already downloads (research/prices/close_<date>.csv), written to portfolio/drift.json. Exact if the user did not trade
since the snapshot; every new snapshot (editor / screenshot / text import) resets the base.

Every save keeps a dated copy in portfolio/history/holdings_<date>[_n].yaml and a journal line.
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import re
from pathlib import Path

import yaml

from .io import company_dir, root

HP = lambda: root() / "portfolio" / "holdings.yaml"  # noqa: E731
DRIFT = lambda: root() / "portfolio" / "drift.json"  # noqa: E731
HIST = lambda: root() / "portfolio" / "history"  # noqa: E731


def raw() -> dict:
    return yaml.safe_load(HP().read_text())


def load(drift: bool = True) -> dict:
    """Holdings; with drift=True each position's `weight` is today's drifted weight (snapshot in `weight_snapshot`)."""
    h = raw()
    if not drift or not DRIFT().exists():
        return h
    try:
        d = json.loads(DRIFT().read_text())
    except Exception:  # noqa: BLE001
        return h
    if str(d.get("snapshot_as_of")) != str(h.get("as_of")):
        return h                      # drift computed for an older snapshot -> ignore until recomputed
    w = d.get("weights") or {}
    for p in h.get("positions") or []:
        if p["ticker"] in w:
            p["weight_snapshot"] = p["weight"]
            p["weight"] = w[p["ticker"]]
    if "cash" in d:
        h["cash_snapshot"] = h.get("cash", 0)
        h["cash"] = d["cash"]
    h["drift"] = {k: d.get(k) for k in ("snapshot_as_of", "prices_as_of", "computed", "missing")}
    return h


# ------------------------------------------------------------------ drift

def _ccy_of(sym: str) -> str:
    return ("EUR" if sym.endswith((".AS", ".PA", ".DE", ".MI", ".MC")) else "SEK" if sym.endswith(".ST") else
            "GBP" if sym.endswith(".L") else "CAD" if sym.endswith((".TO", ".V")) else "USD")


def compute_drift(px=None, fxd=None) -> dict:
    """Drift weights from the snapshot date to the last price date. px/fxd: price and FX frames (from perf cache)."""
    import pandas as pd
    h = raw()
    pos = h.get("positions") or []
    if px is None:
        from .analytics import perf
        perf(force=False)
        cache = root() / "research" / "prices"
        fs = sorted(cache.glob("close_*.csv"))
        xs = sorted(cache.glob("fx_*.csv"))
        if not fs:
            raise FileNotFoundError("no price cache: run `expanse perf`")
        px = pd.read_csv(fs[-1], index_col=0, parse_dates=True).ffill()
        fxd = pd.read_csv(xs[-1], index_col=0, parse_dates=True).ffill() if xs else None
    snap = pd.Timestamp(str(h["as_of"]))
    out, missing, moves = {}, [], {}
    for p in pos:
        sym = p.get("yf_symbol") or p["ticker"]
        if sym not in px or px[sym].dropna().empty:
            out[p["ticker"]] = float(p["weight"])
            missing.append(p["ticker"])
            continue
        s = px[sym].dropna()
        c = _ccy_of(sym)
        if c != "EUR" and fxd is not None and f"{c}EUR=X" in fxd:
            fx = fxd[f"{c}EUR=X"].reindex(s.index).ffill().bfill()
            s = s * fx
        base = s[s.index <= snap]
        b0 = float(base.iloc[-1]) if len(base) else float(s.iloc[0])
        m = float(s.iloc[-1]) / b0 if b0 else 1.0
        moves[p["ticker"]] = m - 1
        out[p["ticker"]] = float(p["weight"]) * m
    cash = float(h.get("cash") or 0)
    tot = sum(out.values()) + cash
    w = {k: round(v / tot, 6) for k, v in out.items()}
    port_move = tot / (sum(float(p["weight"]) for p in pos) + cash) - 1 if pos else 0.0
    res = {"snapshot_as_of": str(h["as_of"]), "prices_as_of": str(px.index[-1].date()), "computed": str(dt.datetime.now())[:16],
           "weights": w, "cash": round(cash / tot, 6) if tot else cash, "price_move_since_snapshot": moves,
           "portfolio_move_eur": port_move, "missing": missing,
           "note": "Snapshot weights drifted by EUR price change since the snapshot date (no trades assumed)."}
    DRIFT().write_text(json.dumps(res, indent=1))
    return res


# ------------------------------------------------------------------ snapshots + saving

def _snap_path(date: str) -> Path:
    HIST().mkdir(parents=True, exist_ok=True)
    p = HIST() / f"holdings_{date}.yaml"
    i = 2
    while p.exists():
        p = HIST() / f"holdings_{date}_{i}.yaml"
        i += 1
    return p


def ensure_first_snapshot():
    """Seed history with the current holdings.yaml if history is empty."""
    if not HIST().exists() or not any(HIST().glob("holdings_*.yaml")):
        h = raw()
        _snap_path(str(h["as_of"])).write_text(HP().read_text())


def _fmt_row(r: dict) -> str:
    """One flow-style YAML line per position (matches the hand-written style of holdings.yaml)."""
    s = yaml.safe_dump(r, default_flow_style=True, sort_keys=False, allow_unicode=True, width=10000).strip()
    return f"  - {s}"


TRADES = lambda: root() / "portfolio" / "trades.yaml"  # noqa: E731


def record_trades(old: dict, new: dict, edits: list[dict], date: str, note: str | None = None) -> list[dict]:
    """Append one trade record per changed position to portfolio/trades.yaml (append-only).
    kind: initiated | increased | trimmed | sold; price / avg_cost / note optional (from the editor or CLI)."""
    ow = {p["ticker"]: float(p["weight"]) for p in old.get("positions") or []}
    nw = {p["ticker"]: float(p["weight"]) for p in new.get("positions") or []}
    ex = {e["ticker"].upper(): e for e in edits}
    ratios = sorted(nw[t] / ow[t] for t in set(ow) & set(nw) if ow[t] > 0)
    k = ratios[len(ratios) // 2] if len(ratios) >= 3 else 1.0     # rescale factor (needs a few untouched names)
    recs = []
    for t in sorted(set(ow) | set(nw)):
        a, b = ow.get(t), nw.get(t)
        e = ex.get(t.upper(), {})
        if a is None:
            kind = "initiated"
        elif b is None:
            kind = "sold"
        elif abs(b - a * k) >= 0.0015 or e.get("price") is not None:
            kind = "increased" if b > a else "trimmed"
        else:
            continue
        r = {"date": date, "ticker": t, "kind": kind, "weight_before": a, "weight_after": b}
        for f_ in ("price", "avg_cost", "ccy"):
            if e.get(f_) is not None:
                r[f_] = e[f_]
        if e.get("price") is not None and e.get("avg_cost"):
            r["vs_avg_cost"] = round(float(e["price"]) / float(e["avg_cost"]) - 1, 4)
        if e.get("note") or note:
            r["note"] = e.get("note") or note
        recs.append(r)
    if recs:
        log = yaml.safe_load(TRADES().read_text()) if TRADES().exists() else None
        log = log or {"note": "Trades log (append-only), written when holdings are saved. Edit prices / notes by hand if needed.", "trades": []}
        log["trades"] = (log.get("trades") or []) + recs
        TRADES().write_text(yaml.safe_dump(log, sort_keys=False, allow_unicode=True))
    return recs


def write(h: dict, reason: str, changes: list[str], edits: list[dict] | None = None, old: dict | None = None) -> Path:
    """Write holdings.yaml (keeping the header comments), a dated snapshot and a journal line; reset drift.
    With `edits` (and the previous holdings), also append the trades to portfolio/trades.yaml."""
    if edits is not None:
        try:
            record_trades(old if old is not None else raw(), h, edits, str(h["as_of"]), reason if reason and not reason.startswith(("expanse holdings", "edited in")) else None)
        except Exception:  # noqa: BLE001
            pass
    ensure_first_snapshot()
    txt = HP().read_text()
    header = []
    for line in txt.splitlines():
        if line.startswith("#") or not line.strip():
            header.append(line)
        else:
            break
    body = [f"as_of: {h['as_of']}", f"base_currency: {h.get('base_currency', 'EUR')}", f"cash: {h.get('cash', 0.0)}", "", "positions:"]
    keep = ("ticker", "country", "yf_symbol", "adr_ratio", "name", "weight", "sleeve", "near_core", "driver", "deliberate_overlap", "listing",
            "sector", "industry", "tags", "thesis_status", "note", "description", "reason")
    def clean(r):
        return {k: r[k] for k in keep if k in r and r[k] is not None and r[k] != []}
    body += [_fmt_row(clean(r)) for r in h.get("positions") or []]
    body += ["", "watchlist:              # researched or to be researched, not held"]
    body += [_fmt_row(clean(r)) for r in h.get("watchlist") or []]
    body += ["", "candidates: []          # legacy key (use watchlist)", ""]
    new = "\n".join(header + body)
    yaml.safe_load(new)                               # must parse
    HP().write_text(new)
    sp = _snap_path(str(h["as_of"]))
    sp.write_text(new)
    if DRIFT().exists():
        DRIFT().unlink()
    jp = root() / "portfolio" / "journal.md"
    if jp.exists():
        with open(jp, "a") as f:
            f.write(f"\n## {dt.date.today()} — PORTFOLIO — holdings updated ({reason})\n" + "".join(f"- {c}\n" for c in changes)
                    + f"- Snapshot: portfolio/history/{sp.name}\n")
    return sp


# ------------------------------------------------------------------ diff / apply

def diff(old: dict, new: dict) -> list[str]:
    """Trades first (added / removed / trimmed / added to, beyond a pure rescale), then one line for the rescale."""
    ow = {p["ticker"]: float(p["weight"]) for p in old.get("positions") or []}
    nw = {p["ticker"]: float(p["weight"]) for p in new.get("positions") or []}
    out = []
    common = set(ow) & set(nw)
    # rescale factor applied to untouched names (median ratio) -> report moves beyond it only
    ratios = sorted(nw[t] / ow[t] for t in common if ow[t] > 0)
    k = ratios[len(ratios) // 2] if ratios else 1.0
    rescaled = 0
    for t in sorted(set(ow) | set(nw), key=lambda x: -(nw.get(x, 0) or ow.get(x, 0))):
        a, b = ow.get(t), nw.get(t)
        if a is None:
            out.append(f"added {t} at {b:.1%}")
        elif b is None:
            out.append(f"removed {t} (was {a:.1%})")
        elif abs(b - a * k) >= 0.0015 or (abs(k - 1) < 1e-9 and abs(a - b) >= 0.0005):
            out.append(f"{'added to' if b > a else 'trimmed'} {t}: {a:.1%} → {b:.1%}")
        elif abs(a - b) >= 0.0005:
            rescaled += 1
    if rescaled:
        out.append(f"{rescaled} other weights rescaled ×{k:.3f} so the total is 100%")
    oc, nc = float(old.get("cash") or 0), float(new.get("cash") or 0)
    if abs(oc - nc) >= 0.0005:
        out.append(f"cash {oc:.1%} → {nc:.1%}")
    return out


def _find(h: dict, t: str):
    for k in ("positions", "watchlist", "candidates"):
        for i, r in enumerate(h.get(k) or []):
            if r["ticker"].upper() == t.upper():
                return k, i, r
    return None, None, None


def apply_edits(edits: list[dict], as_of: str | None = None, cash: float | None = None, base: dict | None = None,
                full: bool = False) -> tuple[dict, list[str], list[str]]:
    """edits: [{ticker, weight?, op: set|remove, name?, sleeve?, country?, ...}]. Returns (new holdings, warnings, notes).
    full=True: the edit list IS the whole portfolio (names not listed are moved to the watchlist).
    Removed names move to the watchlist (research and models are kept)."""
    old = base or raw()
    h = copy.deepcopy(old)
    h.setdefault("watchlist", [])
    warn, notes = [], []
    listed = set()
    for e in edits:
        t = e["ticker"].upper()
        listed.add(t)
        k, i, r = _find(h, t)
        if e.get("op") == "remove" or (e.get("weight") is not None and float(e["weight"]) <= 0):
            if k == "positions":
                r = h["positions"].pop(i)
                r.pop("weight", None)
                r["reason"] = f"removed from portfolio {dt.date.today()}"
                h["watchlist"].insert(0, r)
            continue
        w = float(e["weight"]) if e.get("weight") is not None else None
        if k == "positions":
            if w is not None:
                r["weight"] = round(w, 4)
            for f in ("sleeve", "country", "name", "sector", "driver"):
                if e.get(f):
                    r[f] = e[f]
        elif k in ("watchlist", "candidates"):
            r = h[k].pop(i)
            r.pop("reason", None)
            r["weight"] = round(w or 0.0, 4)
            for f in ("sleeve", "country", "name"):
                if e.get(f):
                    r[f] = e[f]
            h["positions"].append(r)
            notes.append(f"{t}: moved from watchlist to holdings")
        else:
            r = {"ticker": t, "country": e.get("country"), "name": e.get("name") or t, "weight": round(w or 0.0, 4),
                 "sleeve": e.get("sleeve") or "satellite", "listing": e.get("listing"), "sector": e.get("sector"),
                 "yf_symbol": e.get("yf_symbol")}
            h["positions"].append(r)
            notes.append(f"{t}: NEW name — no research yet: run a full DD (company page → Update → Full due diligence)")
            if not company_dir(t).exists():
                warn.append(f"{t}: no company folder yet (the dashboard lists it but shows no model until a DD)")
    if full:
        for p in list(h["positions"]):
            if p["ticker"].upper() not in listed:
                h["positions"].remove(p)
                p.pop("weight", None)
                p["reason"] = f"not in the {dt.date.today()} portfolio import"
                h["watchlist"].insert(0, p)
    if cash is not None:
        h["cash"] = round(float(cash), 4)
    h["as_of"] = as_of or str(dt.date.today())
    tot = sum(float(p["weight"]) for p in h["positions"]) + float(h.get("cash") or 0)
    if abs(tot - 1) > 0.005:
        warn.append(f"weights + cash sum to {tot:.1%} (not 100%): normalise or set cash")
    h["positions"].sort(key=lambda p: -float(p["weight"]))
    return h, warn, notes


def normalise(h: dict) -> dict:
    tot = sum(float(p["weight"]) for p in h["positions"]) + float(h.get("cash") or 0)
    if tot > 0:
        for p in h["positions"]:
            p["weight"] = round(float(p["weight"]) / tot, 4)
        h["cash"] = round(float(h.get("cash") or 0) / tot, 4)
    return h


# ------------------------------------------------------------------ parsing (text / OCR)

def _aliases() -> dict[str, str]:
    """name / symbol / folder aliases -> ticker."""
    h = raw()
    out = {}
    for r in (h.get("positions") or []) + (h.get("watchlist") or []) + (h.get("candidates") or []):
        t = r["ticker"]
        for a in {t, r.get("yf_symbol"), (r.get("yf_symbol") or "").split(".")[0], r.get("name"), t.replace("-", " "), t.split("-")[0],
                  t.replace("-", ""), t.replace("-", ".")}:
            if a:
                out[re.sub(r"[^a-z0-9]", "", str(a).lower())] = t
        n = (r.get("name") or "").split("(")[0].strip()
        if n:
            out[re.sub(r"[^a-z0-9]", "", n.lower())] = t
            out[re.sub(r"[^a-z0-9]", "", n.split()[0].lower())] = t if len(n.split()[0]) > 4 else out.get(re.sub(r"[^a-z0-9]", "", n.split()[0].lower()), t)
    return out


_NUM = r"(-?\d{1,3}(?:[.,]\d{1,3})?)\s*%?"


def _match(name: str, al: dict[str, str]) -> str | None:
    key = re.sub(r"[^a-z0-9]", "", name.lower())
    if not key:
        return None
    if key in al:
        return al[key]
    # OCR glues a logo letter (or two) in front: 'GGOOGL', 'SASML', 'OMEDP', 'APRM', 'BRGEN'
    for cut in (1, 2):
        if len(key) - cut >= 2 and key[cut:] in al:
            return al[key[cut:]]
    for k2, t2 in al.items():                         # prefix match on long names ('Interactive' -> ACME)
        if len(key) >= 5 and len(k2) >= 5 and (k2.startswith(key) or key.startswith(k2)):
            return t2
    return None


_CONFUSABLE = str.maketrans("АВСЕНІКМОРТХУаеорсухкіЅѕԁ", "ABCEHIKMOPTXYaeopcyxkiSsd")


_TICK_H = ("ticker", "symbol", "name", "instrument", "position", "holding", "stock", "security", "asset")
_W_H = ("weight", "%", "allocation", "share", "peso", "porcentaje")


def parse_table(text: str) -> tuple[list[dict], list[str], float | None] | None:
    """Broker tables (2026-12-21): a header row naming a ticker column and a weight column, cells split by '|' or tabs,
    e.g. OCR 'Ticker | Country | Average Cost | Quantity | • Weight'. Takes only the ticker and weight cells, so other
    columns (country, cost '1,300.00', quantity) are ignored. Returns None when no such header is found."""
    lines = [ln.translate(_CONFUSABLE) for ln in text.splitlines()]
    split = lambda s: [c.strip(" •·*-\u2022") for c in re.split(r"\s*\|\s*|\t", s.strip(" \r\n"))]  # noqa: E731
    hdr_i, ti, wi = None, None, None
    for i, ln in enumerate(lines):
        if "|" not in ln and "\t" not in ln:
            continue
        cells = [c.lower() for c in split(ln)]
        t_ = next((j for j, c in enumerate(cells) if any(c.startswith(h) for h in _TICK_H)), None)
        w_ = next((j for j, c in enumerate(cells) if any(h in c for h in _W_H)), None)
        if t_ is not None and w_ is not None and t_ != w_:
            hdr_i, ti, wi = i, t_, w_
            break
    if hdr_i is None:
        return None
    rows = []
    for ln in lines[hdr_i + 1:]:
        if not ln.strip():
            continue
        cells = split(ln)
        if len(cells) <= max(ti, wi):
            continue
        nm, w = cells[ti], cells[wi].replace("%", "").strip()
        if not re.fullmatch(r"-?\d{1,3}(?:[.,]\d{1,4})?", w):
            pc_ = [c for c in cells if c.endswith("%")]        # fall back to the last % cell
            if not pc_:
                continue
            w = pc_[-1].rstrip("%").strip()
        rows.append(f"{nm} {w}%")
    return parse_text("\n".join(rows)) if rows else None


def parse_any(text: str) -> tuple[list[dict], list[str], float | None]:
    """Broker table if a header is found, else the free-text parser."""
    return parse_table(text) or parse_text(text)


def parse_text(text: str) -> tuple[list[dict], list[str], float | None]:
    """Lines like 'EXMP 6.2%', 'Alphabet 6,8', 'GOOGL: 0.068', 'cash 2%', and OCR'd legends with several
    'NAME: x%' items per line. Returns (edits, unmatched fragments, cash)."""
    al = _aliases()
    edits, bad, cash = [], [], None
    vals = []
    seen = set()

    def add(name, num, raw_):
        nonlocal cash
        x = float(num.replace(",", "."))
        key = re.sub(r"[^a-z0-9]", "", name.lower())
        if key in ("cash", "liquidez", "efectivo", "cashbalance", "efectivodisponible"):
            cash = x
            vals.append(x)
            return
        t = _match(name, al)
        if not t:
            tk = re.sub(r"[^A-Z0-9.\-]", "", name.upper())
            if re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", tk) and len(tk) >= 2:
                t = tk                                # unknown ticker -> new name (shown in the preview)
            else:
                bad.append(raw_.strip())
                return
        if t in seen:
            return
        seen.add(t)
        vals.append(x)
        edits.append({"ticker": t, "weight": x})
    for line in text.translate(_CONFUSABLE).splitlines():
        s = line.strip()
        if not s or s.startswith("#") or re.fullmatch(r"\d{1,3}[.)]?", s):
            continue                                  # blank, comment, or a bare row number from a copied table
        # several 'NAME: x%' / 'NAME x%' items on one line (OCR legends), split on '|' first
        items = re.findall(r"([A-Za-zÀ-ÿ][\w.&' \-]{0,40}?)\s*[:=]?\s*(-?\d{1,3}(?:[.,]\d{1,3})?)\s*%", s)
        if items:
            for name, num in items:
                # keep the last word-ish token run as the name (drops leading OCR noise like '• к')
                toks = re.findall(r"[A-Za-z][\w.&'\-]*", name)
                nm_ = " ".join(toks[-3:]) if toks else name
                if _match(nm_, al) is None and len(toks) > 1 and _match(toks[-1], al):
                    nm_ = toks[-1]
                add(nm_, num, f"{name} {num}%")
            continue
        m = re.search(rf"^(.*?)[\s:;=\t|]+{_NUM}\s*$", s) or re.search(rf"^{_NUM}[\s:;=\t|]+(.*?)$", s)
        if not m:
            bad.append(s)
            continue
        a, b = m.group(1), m.group(2)
        name, num = (a, b) if re.search(r"[A-Za-z]", a) else (b, a)
        if not re.fullmatch(r"-?\d{1,3}(?:[.,]\d{1,3})?", num.strip()) or not re.search(r"[A-Za-z]", name):
            bad.append(s)
            continue
        add(name, num.strip(), s)
    scale = 100.0 if vals and max(vals) > 1.0 else 1.0
    for e in edits:
        e["weight"] = e["weight"] / scale
    if cash is not None:
        cash /= scale
    return edits, bad, cash


def parse_image(path: Path) -> tuple[list[dict], list[str], float | None, str]:
    """OCR (macOS Vision via tools/ocr) then parse_text. Returns (edits, unmatched, cash, raw text)."""
    import subprocess
    ocr = root() / "tools" / "ocr"
    if not ocr.exists():
        raise FileNotFoundError("tools/ocr missing: build it with `swiftc -O tools/ocr.swift -o tools/ocr`")
    r = subprocess.run([str(ocr), str(path)], capture_output=True, text=True, timeout=120)
    txt = r.stdout
    tab = parse_table(txt)
    if tab is not None:
        return (*tab, txt)
    lines = [line.replace("|", "  ") for line in txt.splitlines()]
    e, bad, cash = parse_text("\n".join(lines))
    return e, bad, cash, txt


# ------------------------------------------------------------------ weights-only refresh (no trades)

def weights_refresh(edits: list[dict], cash: float | None = None, as_of: str | None = None, tol: float = 0.01) -> dict:
    """Exact broker weights for the SAME names (2026-12-21): new snapshot, no trades logged. Refuses when the names differ
    (that is a trade: use `holdings import`) or the total is off by more than `tol` (rescaled to 100% within it)."""
    old = raw()
    have = {p["ticker"] for p in old.get("positions") or []}
    got = {e["ticker"] for e in edits}
    new_n, missing = sorted(got - have), sorted(have - got)
    tot = sum(float(e["weight"]) for e in edits) + float(cash or 0)
    res = {"ok": False, "new": new_n, "missing": missing, "total": tot, "n": len(edits)}
    if new_n or missing:
        res["error"] = ("names differ from your holdings" + (f"; not held: {', '.join(new_n)}" if new_n else "")
                        + (f"; not in the list: {', '.join(missing)}" if missing else "")
                        + ". That is a trade: use `uv run expanse holdings import` (preview with --dry).")
        return res
    if abs(tot - 1) > tol:
        res["error"] = f"weights + cash sum to {tot:.2%} (more than {tol:.0%} from 100%): check the list (or set cash)"
        return res
    h, _, _ = apply_edits(edits, as_of=as_of, cash=cash if cash is not None else float(old.get("cash") or 0), full=True)
    h = normalise(h)
    ch = diff(old, h)
    moved = [c for c in ch if not c.startswith(("added ", "removed "))]
    sp = write(h, "weights refreshed from broker, no trades", moved or ["no weight changes"], edits=None)
    res.update(ok=True, snapshot=sp.name, changes=moved, as_of=str(h["as_of"]))
    return res


def after_change(quiet: bool = True) -> list[str]:
    """After any holdings save: drift + performance, stress page (weights fixed at the new snapshot). Dashboard rebuild is
    left to the caller (CLI rebuilds after `holdings` / `weights`)."""
    out = []
    try:
        from .analytics import perf
        perf(force=True)
        out.append("performance + drift updated")
    except Exception as e:  # noqa: BLE001
        out.append(f"performance failed: {e}")
    try:
        from .extras import stress_all
        stress_all()
        out.append("stress page updated")
    except Exception as e:  # noqa: BLE001
        out.append(f"stress failed: {e}")
    return out
