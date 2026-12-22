"""Source cache: find your local material, extract it, fetch latest SEC filings, write a manifest.

    uv run expanse sources EXMP            # local scan + extraction + SEC filing list (+ download latest 10-K/10-Q/20-F/6-K/8-K text)
    uv run expanse sources ACME --no-sec

companies/<T>/sources/manifest.json lists every source with path, kind, date, extracted text path, stale flag.
Images are listed as `needs_text` (agents cannot read them; macOS OCR is available via `expanse ocr`).
"""
from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
from pathlib import Path

import requests

from .data import _HEAD, _ts, cik_for, extract_text
from .io import company_dir, root

def _aliases() -> dict:
    from .settings import get
    return get()["aliases"] or {}


DOC = {".pdf", ".docx", ".txt", ".md", ".csv", ".xlsx"}
IMG = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
FORMS = ("10-K", "10-Q", "20-F", "6-K", "8-K", "40-F")


def _names(t: str) -> list[str]:
    return _aliases().get(t.upper(), [t.upper().split("-")[0]])


def local_candidates(t: str) -> list[Path]:
    from .settings import get
    cfg = get()
    base = root().parent
    names = [n.lower() for n in _names(t)]
    out = []
    sn = (root() / cfg["local_notes_dir"]).resolve() if cfg["local_notes_dir"] else None
    if sn and sn.exists():
        for d in sn.iterdir():
            if d.is_dir() and any(re.search(rf"(^|[\s&_]){re.escape(n)}($|[\s&_])", d.name.lower()) for n in names):
                out += [p for p in d.rglob("*") if p.is_file()]
    for d in (base.iterdir() if cfg["local_scan_parent"] else []):
        if d.is_dir() and d.name not in set(cfg["local_scan_exclude"] or []) | {root().name} and \
                any(re.search(rf"(^|[\s&_\-]){re.escape(n)}($|[\s&_\-])", d.name.lower()) for n in names
                    if len(n) >= 4 or n == t.lower()):
            out += [p for p in d.rglob("*") if p.is_file()]
    return sorted(set(out))


def _period_from(p: Path) -> str | None:
    m = re.search(r"Q([1-4])\s*(20\d\d)", str(p))
    return f"{m.group(2)}-Q{m.group(1)}" if m else None


def sec_filings(t: str, out_dir: Path, download: int = 3) -> list[dict]:
    cik = cik_for(t)
    r = requests.get(f"https://data.sec.gov/submissions/CIK{cik}.json", headers=_HEAD, timeout=60)
    r.raise_for_status()
    rec = r.json()["filings"]["recent"]
    rows = [dict(form=f, date=d, acc=a, doc=pd) for f, d, a, pd in
            zip(rec["form"], rec["filingDate"], rec["accessionNumber"], rec["primaryDocument"]) if f in FORMS]
    got, out = 0, []
    periodic = []
    for f in (("10-K", "20-F", "40-F"), ("10-Q",)):
        hit = next((x for x in rows if x["form"] in f), None)
        if hit:
            periodic.append(hit)
    current = [x for x in rows if x["form"] in ("8-K", "6-K")][:max(download - len(periodic), 1)]
    for x in periodic + current:
        url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{x['acc'].replace('-', '')}/{x['doc']}"
        x["url"] = url
        fn = out_dir / f"sec_{x['form']}_{x['date']}.txt"
        if not fn.exists():
            try:
                h = requests.get(url, headers=_HEAD, timeout=90)
                h.raise_for_status()
                txt = re.sub(r"<[^>]+>", " ", h.text)
                txt = re.sub(r"&nbsp;|&#160;", " ", txt)
                txt = re.sub(r"[ \t]+", " ", txt)
                txt = re.sub(r"\n\s*\n+", "\n\n", txt)
                from .pack import reflow
                fn.write_text(f"# {x['form']} filed {x['date']} — {url}\n# retrieved {_ts()}\n\n{reflow(txt)}")
                got += 1
            except Exception as e:  # noqa: BLE001
                x["error"] = str(e)[:120]
                continue
        x["text"] = fn.name
        out.append(x)
    return out


def build_sources(t: str, sec: bool = True, stale_days: int = 120) -> Path:
    cdir = company_dir(t)
    src = cdir / "sources"
    src.mkdir(parents=True, exist_ok=True)
    today = dt.date.today()
    items = []
    for p in local_candidates(t):
        kind = "doc" if p.suffix.lower() in DOC else "image" if p.suffix.lower() in IMG else "other"
        mtime = dt.date.fromtimestamp(p.stat().st_mtime)
        it = {"path": str(p.relative_to(root().parent)), "kind": kind, "period": _period_from(p), "modified": str(mtime),
              "stale": (today - mtime).days > stale_days}
        if kind == "doc" and p.suffix.lower() in (".pdf", ".docx"):
            target = src / f"{p.stem.replace(' ', '_')}.txt"
            if not target.exists():
                try:
                    extract_text(p, src)
                except Exception as e:  # noqa: BLE001
                    it["error"] = str(e)[:120]
            it["text"] = target.name if target.exists() else None
        elif kind == "image":
            it["needs_text"] = True
        items.append(it)
    filings = []
    if sec:
        try:
            filings = sec_filings(t, src)
        except KeyError as e:
            filings = [{"note": str(e)}]
        except Exception as e:  # noqa: BLE001
            filings = [{"error": str(e)[:160]}]
    snaps = sorted(p.name for p in src.glob("*.json") if p.name != "manifest.json")
    from .screens import folder_images, needs_import
    shots = folder_images(t)
    periods = sorted({i["period"] for i in items if i.get("period")})
    man = {"ticker": t.upper(), "built": _ts(), "local": items, "sec_filings": filings, "snapshots": snaps,
           "latest_local_period": periods[-1] if periods else None,
           "images_needing_text": [i["path"] for i in items if i.get("needs_text")],
           "screenshots": {"folder": f"companies/{cdir.name}/screenshots", "count": len(shots),
                           "pending_import": needs_import(t)},
           "notes": ["Images cannot be read by the model: run `expanse ocr <file> <T>` or ask the user for text/CSV.",
                     "your own commentary docs are checklists only (never inputs)."]}
    mp = src / "manifest.json"
    mp.write_text(json.dumps(man, indent=2))
    return mp


def ocr(image: Path, t: str) -> Path:
    """macOS Vision OCR → companies/<T>/sources/ocr_<name>.txt (rows reconstructed by y-position)."""
    swift = root() / "tools" / "ocr.swift"
    binp = root() / "tools" / "ocr"
    if not binp.exists():
        subprocess.run(["swiftc", "-O", str(swift), "-o", str(binp)], check=True, capture_output=True)
    res = subprocess.run([str(binp), str(image)], check=True, capture_output=True, text=True)
    out = company_dir(t) / "sources" / f"ocr_{image.stem.replace(' ', '_')}.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f"# OCR (macOS Vision) of {image} on {_ts()} — VERIFY numbers (cross-check totals/margins) before use\n\n"
                   + res.stdout)
    return out


def fetch(url: str, t: str, name: str | None = None) -> Path:
    """Download a PDF/HTML/DOCX from investor relations and extract its text into sources/; add to the manifest."""
    src = company_dir(t) / "sources"
    src.mkdir(parents=True, exist_ok=True)
    ua = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 Expanse Navigator research"}
    r = requests.get(url, headers=ua, timeout=120, allow_redirects=True)
    r.raise_for_status()
    ctype = r.headers.get("content-type", "").lower()
    stem = name or re.sub(r"[^A-Za-z0-9._-]+", "_", Path(url.split("?")[0]).stem or "page")[:80]
    raw_dir = src / "raw"
    raw_dir.mkdir(exist_ok=True)
    if "pdf" in ctype or url.lower().endswith(".pdf"):
        raw = raw_dir / f"{stem}.pdf"
    elif "word" in ctype or url.lower().endswith(".docx"):
        raw = raw_dir / f"{stem}.docx"
    elif ("spreadsheet" in ctype or "excel" in ctype or url.lower().split("?")[0].endswith((".xlsx", ".xlsm"))
          or r.content[:2] == b"PK" and b"xl/" in r.content[:4000]):
        raw = raw_dir / f"{stem}.xlsx"                 # fix 2026-12-22: was saved as HTML -> binary .txt
    else:
        raw = raw_dir / f"{stem}.html"
    raw.write_bytes(r.content)
    if raw.suffix == ".html":
        from .data import html_to_text
        txt = html_to_text(r.text)
        out = src / f"{stem}.txt"
        out.write_text(f"# fetched from: {url}\n# retrieved: {_ts()}\n\n{txt}")
    else:
        out = extract_text(raw, src)
        out.write_text(f"# fetched from: {url}\n" + out.read_text())
    mp = src / "manifest.json"
    man = json.loads(mp.read_text()) if mp.exists() else {"ticker": t.upper(), "local": [], "sec_filings": []}
    man.setdefault("fetched", [])
    man["fetched"] = [f for f in man["fetched"] if f.get("url") != url] + [
        {"url": url, "text": out.name, "raw": str(raw.relative_to(src)), "retrieved": _ts(), "bytes": len(r.content)}]
    mp.write_text(json.dumps(man, indent=2))
    return out
