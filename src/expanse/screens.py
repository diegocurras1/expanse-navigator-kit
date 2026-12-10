"""Screenshot → financial table, column-aligned, cross-checked.

    uv run expanse screenshot EXMP ~/Desktop/Screenshot*.png [--provider fiscal|tikr] [--currency SEK]

1. macOS Vision OCR with bounding boxes (tools/ocr.swift --json).
2. Header row = the row with ≥3 period-like tokens; each period gets a column x-centre.
3. Every other row: label = left-most text; numbers are assigned to the nearest column centre
   (so a missing cell stays missing instead of shifting the row left — the failure mode of naive OCR).
4. Numbers are cleaned of common OCR confusions (O→0, l→1, S→5 …) only inside numeric-looking tokens.
5. Cross-checks (revenue = COGS + gross profit, EBIT/revenue vs a margin row, net income ≈ EPS × shares,
   assets = liabilities + equity, FCF = CFO − capex). Cells failing a check are dropped and reported.
6. Output: sources/screens_<provider>_<date>.csv (wide: label × period) + a QA report; this CSV then feeds
   `expanse fundamentals --export ... --provider <p>`.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import re
import subprocess
from pathlib import Path

from .fundamentals import _LABEL_INDEX, _norm, parse_period
from .io import company_dir, root

FIX = str.maketrans({"O": "0", "o": "0", "D": "0", "Q": "0", "l": "1", "I": "1", "|": "1", "S": "5", "s": "5",
                     "B": "8", "Z": "2", "z": "2", "g": "9", "q": "9", "G": "6", "b": "6", "T": "7"})
NUMLIKE = re.compile(r"^[\(\-−–]?[\$€£]?[0-9OoDQlISsBZzgqGbT,.\s]+%?[\)x]?$")


def _bin() -> Path:
    b = root() / "tools" / "ocr"
    src = root() / "tools" / "ocr.swift"
    if not b.exists() or b.stat().st_mtime < src.stat().st_mtime:
        subprocess.run(["swiftc", "-O", str(src), "-o", str(b)], check=True, capture_output=True)
    return b


def ocr_boxes(image: Path) -> list[dict]:
    res = subprocess.run([str(_bin()), str(image), "--json"], check=True, capture_output=True, text=True)
    return json.loads(res.stdout)


def clean_num(tok: str, strict: bool = True):
    """strict: reject tokens that need a letter→digit substitution (ambiguous, e.g. '-S6' = -56 or -956?)."""
    t = tok.strip().replace("\u2212", "-").replace("–", "-")
    if strict and re.search(r"[A-Za-z|]", t.strip("()-$€£%x ")):
        return None
    if not t or not NUMLIKE.match(t):
        return None
    if sum(c.isdigit() for c in t) < max(1, len(re.sub(r"[^\w]", "", t)) // 2):
        return None  # mostly letters -> not a number
    neg = t.startswith("(") and t.endswith(")") or t.startswith("-")
    pct = t.endswith("%")
    t = t.strip("()-$€£%x ").translate(FIX).replace(" ", "")
    # thousands separators: '1,234' / '1.234' (EU) / '1,234.5'
    if re.match(r"^\d{1,3}([,.]\d{3})+$", t):
        t = re.sub(r"[,.]", "", t)
    else:
        t = t.replace(",", "")
    try:
        x = float(t)
    except ValueError:
        return None
    x = -x if neg else x
    return x / 100 if pct else x


def _rows(boxes: list[dict], tol: float | None = None) -> list[list[dict]]:
    if not boxes:
        return []
    hs = sorted(b["h"] for b in boxes)
    tol = tol or max(hs[len(hs) // 2] * 0.55, 0.003)
    boxes = sorted(boxes, key=lambda b: b["y"])
    rows, cur = [], [boxes[0]]
    for b in boxes[1:]:
        if abs(b["y"] - sum(c["y"] for c in cur) / len(cur)) <= tol:
            cur.append(b)
        else:
            rows.append(sorted(cur, key=lambda c: c["x"]))
            cur = [b]
    rows.append(sorted(cur, key=lambda c: c["x"]))
    return rows


def parse_image(image: Path) -> dict:
    """Return {periods: [...], rows: {label: {period: value}}, raw_rows: n, unassigned: [...]}."""
    boxes = ocr_boxes(image)
    rows = _rows(boxes)
    header, hdr_idx = None, None
    for i, r in enumerate(rows):
        per = [(b, parse_period(b["t"])) for b in r]
        per = [(b, p) for b, p in per if p]
        if len(per) >= 3:
            header, hdr_idx = per, i
            break
    if header is None:
        return {"periods": [], "rows": {}, "error": "no period header found"}
    cols = [(b["x"] + b["w"] / 2, p) for b, p in header]
    spacing = min((cols[i + 1][0] - cols[i][0]) for i in range(len(cols) - 1)) if len(cols) > 1 else 0.1
    first_col_x = min(c for c, _ in cols)
    out: dict[str, dict] = {}
    unassigned = []
    for r in rows[hdr_idx + 1:]:
        # re-detect a header (multi-statement screenshots): rows full of periods
        per = [parse_period(b["t"]) for b in r]
        if sum(p is not None for p in per) >= 3:
            hb = [(b, p) for b, p in zip(r, per) if p]
            cols = [(b["x"] + b["w"] / 2, p) for b, p in hb]
            first_col_x = min(c for c, _ in cols)
            continue
        label_parts = [b["t"] for b in r if b["x"] + b["w"] / 2 < first_col_x - spacing * 0.5]
        label = " ".join(label_parts).strip()
        if not label:
            continue
        vals = {}
        for b in r:
            cx = b["x"] + b["w"] / 2
            if cx < first_col_x - spacing * 0.5:
                continue
            x = clean_num(b["t"])
            if x is None:
                continue
            j = min(range(len(cols)), key=lambda k: abs(cols[k][0] - cx))
            if abs(cols[j][0] - cx) > spacing * 0.6:
                unassigned.append((label, b["t"]))
                continue
            vals.setdefault(cols[j][1], x)
        if vals:
            out[label] = vals
    return {"periods": [p for _, p in cols], "rows": out, "unassigned": unassigned}


def _canon(label: str) -> str | None:
    return _LABEL_INDEX.get(_norm(label))


def crosscheck(table: dict[str, dict]) -> tuple[dict, list[str]]:
    """table: canonical-or-raw label -> {period: value}. Returns (kept, issues)."""
    issues = []
    by = {}
    for lab, vals in table.items():
        k = _canon(lab) or _norm(lab)
        by.setdefault(k, vals)
    periods = sorted({p for v in by.values() for p in v})
    drop: set[tuple[str, str]] = set()

    def g(k, p):
        return by.get(k, {}).get(p)

    for p in periods:
        rev, gp, cogs = g("revenue", p), g("gross_profit", p), g("cost of sales", p) or g("cost of revenues", p) or g("cost of goods sold", p)
        if rev and gp and cogs:
            if abs(abs(cogs) + gp - rev) > 0.01 * rev:
                issues.append(f"{p}: revenue {rev} ≠ COGS {cogs} + GP {gp}")
                drop.add(("revenue", p))
        ebit = g("ebit", p)
        om = g("operating margin", p) or g("ebit margin", p)
        if rev and ebit is not None and om is not None:
            m = om if abs(om) < 1.5 else om / 100
            if abs(ebit / rev - m) > 0.003:
                issues.append(f"{p}: EBIT/revenue {ebit/rev:.4f} vs margin row {m:.4f}")
                drop.add(("ebit", p))
        ni, eps, sh = g("net_income", p), g("diluted eps", p) or g("eps diluted", p), g("diluted_shares", p) or g("shares_outstanding", p)
        if ni and eps and sh and abs(eps * sh - ni) > 0.03 * abs(ni):
            issues.append(f"{p}: EPS×shares {eps*sh:.1f} vs net income {ni}")
        ta, tl, te = g("total assets", p), g("total liabilities", p), g("total shareholders' equity", p) or g("equity", p)
        if ta and tl and te and abs(tl + te - ta) > 0.01 * ta:
            issues.append(f"{p}: assets {ta} ≠ liabilities {tl} + equity {te}")
        cfo, cx, fcf = g("cfo", p), g("capex", p), g("free cash flow", p)
        if cfo and cx and fcf and abs(cfo - abs(cx) - fcf) > 0.02 * abs(cfo):
            issues.append(f"{p}: FCF {fcf} ≠ CFO {cfo} − capex {cx}")
    kept = {k: {p: v for p, v in vals.items() if (k, p) not in drop} for k, vals in by.items()}
    cogs_k = next((k for k in ("cost of sales", "cost of revenues", "cost of goods sold") if k in kept), None)
    if cogs_k and "gross_profit" in kept:
        rv = kept.setdefault("revenue", {})
        for p in periods:
            if p not in rv and p in kept[cogs_k] and p in kept["gross_profit"]:
                rv[p] = abs(kept[cogs_k][p]) + kept["gross_profit"][p]
                issues.append(f"{p}: revenue derived as COGS + gross profit (cell unreadable)")
    return kept, issues


def screenshots_to_csv(ticker: str, images: list[Path], provider: str = "fiscal") -> tuple[Path, Path, list[str]]:
    merged: dict[str, dict] = {}
    log = []
    for im in images:
        t = parse_image(im)
        if t.get("error"):
            log.append(f"{im.name}: {t['error']}")
            continue
        log.append(f"{im.name}: {len(t['rows'])} rows × {len(t['periods'])} periods"
                   + (f"; {len(t['unassigned'])} unaligned cells dropped" if t["unassigned"] else ""))
        for lab, vals in t["rows"].items():
            merged.setdefault(lab, {}).update({p: v for p, v in vals.items() if p not in merged.get(lab, {})})
    kept, issues = crosscheck(merged)
    periods = sorted({p for v in kept.values() for p in v}, key=lambda p: (p == "LTM", p))
    src = company_dir(ticker) / "sources"
    src.mkdir(parents=True, exist_ok=True)
    out = src / f"screens_{provider}_{dt.date.today()}.csv"
    inv = {v: k for k, v in _LABEL_INDEX.items()}
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Line item"] + [("LTM" if p == "LTM" else p) for p in periods])
        for k, vals in kept.items():
            label = next((l for l in _LABEL_INDEX if _LABEL_INDEX[l] == k), k)  # canonical → a mapped label
            w.writerow([label] + [vals.get(p, "") for p in periods])
    qa = src / f"screens_{provider}_{dt.date.today()}_QA.md"
    canon_found = sorted(k for k in kept if k in set(_LABEL_INDEX.values()))
    missing = [k for k in ("revenue", "ebit", "d_and_a", "capex", "sbc", "acquisitions", "cfo", "diluted_shares",
                           "cash", "debt_noncurrent", "income_tax") if k not in kept]
    qa.write_text(f"# Screenshot import QA — {ticker} ({provider}, {dt.date.today()})\n\n"
                  f"Images: {len(images)}\n\n" + "\n".join(f"- {l}" for l in log) +
                  f"\n\n## Cross-check issues ({len(issues)})\n" + ("\n".join(f"- {i}" for i in issues) or "- none") +
                  f"\n\n## Canonical items found\n{', '.join(canon_found)}\n\n## Still missing (send screenshots of these)\n"
                  f"{', '.join(missing) or 'none'}\n\n**Verify** a few cells against the screenshots before relying on them; "
                  "values are type `third_party` (OCR of provider screens).\n")
    return out, qa, issues


IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".heic", ".tiff"}


def screenshot_folder(ticker: str) -> Path:
    return company_dir(ticker) / "screenshots"


def folder_images(ticker: str) -> list[Path]:
    """All images under companies/<T>/screenshots/ (any sub-folders, e.g. screenshots/2026-11/)."""
    d = screenshot_folder(ticker)
    return sorted(p for p in d.rglob("*") if p.suffix.lower() in IMG_EXT) if d.exists() else []


def needs_import(ticker: str) -> bool:
    imgs = folder_images(ticker)
    if not imgs:
        return False
    stamp = screenshot_folder(ticker) / ".imported.json"
    if not stamp.exists():
        return True
    seen = json.loads(stamp.read_text()).get("files", {})
    return any(seen.get(str(p.relative_to(screenshot_folder(ticker)))) != p.stat().st_mtime for p in imgs)


def mark_imported(ticker: str, imgs: list[Path], out: Path) -> None:
    d = screenshot_folder(ticker)
    (d / ".imported.json").write_text(json.dumps({
        "imported": str(dt.datetime.now().isoformat(timespec="seconds")), "table": out.name,
        "files": {str(p.relative_to(d)): p.stat().st_mtime for p in imgs}}, indent=2))
