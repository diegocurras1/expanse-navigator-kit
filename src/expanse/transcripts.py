"""Earnings-call transcripts for research (2026-12-21): the latest call plus the 3 before it (one year of context),
plus an investor / capital-markets day from the last 24 months when one is found.

    uv run expanse transcripts ACME               # local notes first, then Motley Fool; writes manifest "calls"
    uv run expanse transcripts ACME ACME2 --n 4
    uv run expanse transcripts ACME --no-web      # local files only

Sources, in order (first one found per quarter wins):
  1. The local notes folder (settings.local_notes_dir, sub-folders '<T> Qx YYYY/'): any PDF/DOCX/TXT whose
     name says transcript / call / CC / conference / Q&A. Existing extracted texts are reused (never renamed).
  2. Motley Fool public transcripts, found through its monthly sitemaps (fool.com/sitemap/YYYY/MM; robots.txt allows
     ai-input). Saved as companies/<T>/sources/call_<YYYY>-Q<n>.txt with a header and a "=== Q&A ===" marker.
Seeking Alpha / Investing.com block automated access (403) and are not used. Missing quarters are reported so the user can
drop the file (e.g. from the Quartr app) into the notes folder; nothing is guessed.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import time
from pathlib import Path

import requests

from .data import _ts, extract_text
from .io import company_dir, root

UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120 Safari/537.36"}
CALL_NAME = re.compile(r"(?i)(transcript|conference|q&a|(^|[^a-z])cc([^a-z]|$)|(^|[^a-z])call([^a-z]|$))")
NOT_CALL = re.compile(r"(?i)(copilot|takes|recap|expert|analys[ie]s|letter|presentation|highlights)")
DOC_PREF = {".docx": 0, ".txt": 1, ".md": 1, ".pdf": 2}
# Q&A start: the operator's hand-over first (strong), generic mentions only as a fallback (intros often say
# "...followed by a question-and-answer session")
QA_STRONG = re.compile(r"(?i)(first question|(start|begin) taking questions|open it up (for|to) questions|(now )?(begin|open|start|move to|turn to)( the)? (call |line |floor )?"
                       r"(up )?(for |to )?(the )?(q&a|question)|we('ll| will) now (take|open|begin)|"
                       r"question[- ](and[- ]answer|&[- ]answer) (session|portion) (will now|now)|=== Q&A ===)")
QA_RX = re.compile(r"(?i)(question[- ]and[- ]answer|q&a session|take (your |some )?questions)")
EVENT_RX = re.compile(r"(?i)investor[- ]day|capital[- ]markets[- ]day|analyst[- ]day|cmd-")


# ------------------------------------------------------------------ helpers

def _cfg() -> dict:
    from .settings import get
    return get().get("transcripts") or {}


def fool_ticker(t: str) -> str:
    """Ticker as it appears in Motley Fool transcript URLs (ABC-A -> abc; overrides in settings.transcripts.fool_ticker)."""
    return ((_cfg().get("fool_ticker") or {}).get(t.upper()) or t.split("-")[0]).lower()


def is_call_file(name: str) -> bool:
    stem = Path(name).stem
    return bool(CALL_NAME.search(stem)) and not NOT_CALL.search(stem)


def period_of(path: str) -> str | None:
    m = re.search(r"Q([1-4])\s*[-_ ]?\s*(20\d\d)", path)
    return f"{m.group(2)}-Q{m.group(1)}" if m else None


def qa_line(lines: list[str]) -> int | None:
    """1-based line where the Q&A starts: explicit marker, then the operator's hand-over, then a generic mention
    outside the first 10% of the call."""
    for i, ln in enumerate(lines):
        if ln.strip() == "=== Q&A ===":
            return i + 1
    for i, ln in enumerate(lines):
        if i > 5 and QA_STRONG.search(ln):
            return i + 1
    lo = max(6, len(lines) // 10)
    for i, ln in enumerate(lines):
        if i >= lo and QA_RX.search(ln):
            return i + 1
    return None


def months_back(n: int, today: dt.date | None = None) -> list[str]:
    d = (today or dt.date.today()).replace(day=1)
    out = []
    for _ in range(n):
        out.append(f"{d.year}/{d.month:02d}")
        d = (d - dt.timedelta(days=1)).replace(day=1)
    return out


# ------------------------------------------------------------------ local notes folder

def local_calls(t: str) -> list[dict]:
    from .sources import local_candidates
    best: dict[str, dict] = {}
    for p in local_candidates(t):
        if p.suffix.lower() not in DOC_PREF or not is_call_file(p.name):
            continue
        per = period_of(str(p.parent.name)) or period_of(p.name)
        if not per:
            continue
        cand = {"period": per, "source": "local", "path": str(p.relative_to(root().parent)), "_p": p,
                "date": str(dt.date.fromtimestamp(p.stat().st_mtime))}
        cur = best.get(per)
        if cur is None or DOC_PREF[p.suffix.lower()] < DOC_PREF[cur["_p"].suffix.lower()]:
            best[per] = cand
    return list(best.values())


def _same_doc(head: str, p: Path) -> bool:
    """Header 'extracted from: <path>' names the same document (relative or absolute path, PDF or DOCX twin)."""
    if not head.startswith("# extracted from:"):
        return False
    q = Path(head.split(":", 1)[1].strip())
    return q.parent.name == p.parent.name and q.stem == p.stem


def _local_text(c: dict, src: Path) -> Path:
    """Reuse an existing extracted text of this document (keeps the user's file names); else extract to call_<period>.txt."""
    p: Path = c["_p"]
    for txt in sorted(src.glob("*.txt"), key=lambda x: x.name.startswith("call_")):
        try:
            head = txt.open(errors="ignore").readline()
        except OSError:
            continue
        if _same_doc(head, p):
            return txt
    out = src / f"call_{c['period']}.txt"
    if not out.exists():
        tmp = extract_text(p, src / "raw")
        out.write_text(tmp.read_text())
        tmp.unlink()
    return out


def _quarter_before(date: str) -> str:
    """Period reported on a call held on `date` = the last calendar quarter that ended before it (fiscal-year
    companies can differ by one quarter: such periods are flagged period_inferred)."""
    d = dt.date.fromisoformat(date)
    q = (d.month - 1) // 3          # quarter index of the call month, 0..3; the previous one ended before it
    return f"{d.year}-Q{q}" if q else f"{d.year - 1}-Q4"


# ------------------------------------------------------------------ Motley Fool

def _sitemap(month: str, cache: Path) -> list[str]:
    """Transcript URLs in one monthly sitemap. Past months are cached for good; the last two are refreshed daily."""
    f = cache / f"{month.replace('/', '-')}.txt"
    recent = month in months_back(2)
    if f.exists() and (not recent or dt.date.fromtimestamp(f.stat().st_mtime) == dt.date.today()):
        return f.read_text().split()
    r = requests.get(f"https://www.fool.com/sitemap/{month}", headers=UA, timeout=60)
    r.raise_for_status()
    urls = sorted(set(re.findall(r"https://www\.fool\.com/earnings/call-transcripts/[^<\"\s]+", r.text)))
    cache.mkdir(parents=True, exist_ok=True)
    f.write_text("\n".join(urls))
    return urls


def name_words(t: str) -> tuple[list[str], bool]:
    """Words that must appear in a Fool slug prefix (company name + settings aliases), and whether the name is US-listed
    (only then is a ticker-only slug like 'abc-q1-2026-...' accepted: short tickers collide across exchanges)."""
    from .settings import get
    import yaml
    words, us = set(), True
    hp = root() / "portfolio" / "holdings.yaml"
    if hp.exists():
        h = yaml.safe_load(hp.read_text()) or {}
        for x in (h.get("positions") or []) + (h.get("watchlist") or []):
            if isinstance(x, dict) and str(x.get("ticker", "")).upper() == t.upper():
                words |= {w for w in re.findall(r"[a-z0-9]+", str(x.get("name", "")).lower()) if len(w) >= 3}
                us = str(x.get("listing") or "US").upper() == "US"
    for a in (get().get("aliases") or {}).get(t.upper(), []):
        words |= {w for w in re.findall(r"[a-z0-9]+", str(a).lower()) if len(w) >= 3}
    words |= {w for w in ((_cfg().get("fool_names") or {}).get(t.upper()) or [])}
    return sorted(words - {"inc", "corp", "the", "group", "holdings", "company", "plc", "ltd"}), us


def match_fool(urls: list[str], tk: str, words: list[str] | None = None, us: bool = True) -> list[dict]:
    """Fool URLs for this ticker. Slugs vary: '<name>-<tk>-q3-2026-earnings-call-transcript', '...-earnings-transcript',
    '<tk>-q1-2026-...' and some omit the quarter (period then inferred from the call date, flagged). The text after the
    ticker must start with the quarter or 'earnings' (so a longer ticker that starts the same is not matched), and a name prefix must contain one
    of `words` when given (another company with the same ticker on another exchange is skipped)."""
    base = re.compile(rf"/call-transcripts/(\d{{4}})/(\d\d)/(\d\d)/(([a-z0-9-]*)-)?{re.escape(tk)}-"
                      r"(q[1-4]-\d{4}-[a-z-]*|earnings[a-z-]*|[a-z0-9-]*(investor-day|capital-markets-day|analyst-day)[a-z0-9-]*)/?$")
    out = []
    for u in urls:
        m = base.search(u)
        if not m:
            continue
        prefix, rest = m.group(5) or "", m.group(6)
        if prefix and words is not None and words and not any(w in prefix.split("-") for w in words):
            continue
        if not prefix and not us:
            continue
        date = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
        if EVENT_RX.search(rest):
            out.append({"period": f"event-{date[:7]}", "source": "fool", "url": u, "kind": "event", "date": date})
            continue
        if "transcript" not in rest:
            continue
        q = re.match(r"q([1-4])-(\d{4})-", rest)
        c = {"source": "fool", "url": u, "date": date}
        if q:
            c["period"] = f"{q.group(2)}-Q{q.group(1)}"
        else:
            c["period"], c["period_inferred"] = _quarter_before(date), True
        out.append(c)
    return out


def parse_fool(page: str) -> str:
    """Fool transcript page -> text: the 'Full Conference Call Transcript' section (one paragraph per line), with a
    '=== Q&A ===' marker; Fool's own summary sections are kept above it, labelled third-party."""
    i = page.find('id="full-conference-call-transcript"')
    if i < 0:
        raise ValueError("no 'Full Conference Call Transcript' section")
    j = page.find("Read Next", i)
    body = page[i:j if j > 0 else None]
    summ = page[:i]
    k = summ.find(">TAKEAWAYS<")
    summ = summ[k:] if k >= 0 else ""

    def txt(h: str) -> list[str]:
        h = re.sub(r"(?is)<(script|style).*?</\1>", " ", h)
        h = re.sub(r"(?i)</(p|li|h2|h3|div)>|<br\s*/?>", "\n", h)
        h = html.unescape(re.sub(r"<[^>]+>", " ", h))
        return [re.sub(r"\s+", " ", x).strip() for x in h.split("\n") if x.strip()]

    lines = txt(body)[1:]                 # drop the section heading
    q = qa_line(lines)
    if q:
        lines.insert(q - 1, "=== Q&A ===")
    head = ["=== Motley Fool summary (third party, AI-assisted: verify against the transcript) ==="] + txt(summ)[:60] \
        if summ else []
    return "\n".join(head + ["", "=== Transcript ==="] + lines) + "\n"


# ------------------------------------------------------------------ main

def _near_local(c: dict, cands: dict) -> bool:
    """A local file for the same call under another label (fiscal vs calendar quarter): file date within 25 days."""
    d = dt.date.fromisoformat(c["date"])
    return any(x["source"] == "local" and abs((dt.date.fromisoformat(x["date"]) - d).days) <= 25 for x in cands.values())


def gather(t: str, n: int = 4, web: bool = True, months: int = 15, today: dt.date | None = None) -> dict:
    cd = company_dir(t)
    t = cd.name
    src = cd / "sources"
    src.mkdir(parents=True, exist_ok=True)
    today = today or dt.date.today()
    cands = {c["period"]: c for c in local_calls(t)}
    events, errors = [], []
    if web:
        cache = root() / "research" / "cache" / "fool_sitemaps"
        tk = fool_ticker(t)
        words, us = name_words(t)
        for m in months_back(months, today):
            try:
                for c in match_fool(_sitemap(m, cache), tk, words, us):
                    if c.get("kind") == "event":
                        events.append(c)
                    elif c["period"] not in cands and not _near_local(c, cands):
                        cands[c["period"]] = c              # local wins (same label or a local call within ~25 days)
            except Exception as e:  # noqa: BLE001
                errors.append(f"sitemap {m}: {str(e)[:80]}")
    chosen = [cands[p] for p in sorted(cands, reverse=True)[:n]]
    cutoff = str(today - dt.timedelta(days=730))
    chosen += sorted([e for e in events if e["date"] >= cutoff], key=lambda e: e["date"], reverse=True)[:1]
    calls = []
    for c in chosen:
        try:
            if c["source"] == "local":
                out = _local_text(c, src)
            else:
                out = src / f"call_{c['period']}.txt"
                if not out.exists():
                    r = requests.get(c["url"], headers=UA, timeout=60)
                    r.raise_for_status()
                    out.write_text(f"# {t} earnings call {c['period']} ({c['date']}) — {c['url']}\n"
                                   f"# source Motley Fool transcript, retrieved {_ts()}\n\n" + parse_fool(r.text))
                    time.sleep(1.0)
            if out.name.startswith("call_"):             # only files this command created; existing texts keep their
                from .pack import reflow                  # line numbers (research cites file:line)
                raw_txt = out.read_text(errors="ignore")
                if reflow(raw_txt) != raw_txt:
                    out.write_text(reflow(raw_txt))
            lines = out.read_text(errors="ignore").splitlines()
            calls.append({k: v for k, v in c.items() if not k.startswith("_")} |
                         {"text": out.name, "lines": len(lines), "qa_line": qa_line(lines)})
        except Exception as e:  # noqa: BLE001
            errors.append(f"{c['period']} {c.get('url') or c.get('path')}: {str(e)[:100]}")
    got = [c for c in calls if c.get("kind") != "event"]
    latest = max((c["date"] for c in got), default=None)
    missing = []
    if len(got) < n:
        missing.append(f"found {len(got)} of {n} calls; drop the missing ones (e.g. from Quartr) into "
                       f"'<notes folder>/{t} Qx YYYY/' with 'transcript' or 'CC' in the file name")
    if latest and latest < str(today - dt.timedelta(days=120)):
        missing.append(f"latest call file dated {latest} (> 120 days): check for a newer call")
    res = {"ticker": t, "built": _ts(), "wanted": n, "calls": calls, "missing": missing, "errors": errors}
    mp = src / "manifest.json"
    man = json.loads(mp.read_text()) if mp.exists() else {"ticker": t, "local": [], "sec_filings": []}
    man["calls"] = res
    mp.write_text(json.dumps(man, indent=2))
    return res
