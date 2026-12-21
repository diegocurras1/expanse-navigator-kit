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
  3. The company's investor-relations site (settings.transcripts.ir.<T>, 2026-12-21), for quarters still missing among
     the latest n: `pages` (a results page per quarter, searched for a transcript PDF link naming that quarter) and/or
     `pdf` (a direct file-name template). Placeholders {year} {q} {yy} {Q}. A found file is saved into the notes folder
     ('<T> Q<n> YYYY/<name>'), so the local pass reads it like any other note. 403s and script-only pages are reported.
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

def _local_rank(p: Path) -> tuple[int, int]:
    """Two call files for one quarter: a name with 'transcript' beats 'CC'/'call' (a short 'XYZ_CC' file in the folder is
    often a peer's call kept for comparison), then the document type (DOCX, TXT, PDF)."""
    return (0 if "transcript" in p.stem.lower() else 1, DOC_PREF[p.suffix.lower()])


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
        if cur is None or _local_rank(p) < _local_rank(cur["_p"]):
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
        # name words exclude the ticker itself: an alias equal to the ticker ('net') would accept another
        # company's slug ('global-net-lease-gnl-...') where the regex matched the ticker inside the name
        nw = [w for w in (words or []) if w != tk]
        if prefix and prefix != tk and words is not None and nw and not any(w in prefix.split("-") for w in nw):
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

# ------------------------------------------------------------------ investor-relations site (fallback)

def _q_tokens(period: str) -> list[str]:
    """How a quarter is written in IR file names and paths: 4Q25, Q4_2025, Q4 2025, Q42025, 2025/q4, 2025Q4."""
    y, q = period.split("-Q")
    yy = y[2:]
    return [f"{q}q{yy}", f"q{q}{yy}", f"q{q}_{y}", f"q{q}-{y}", f"q{q} {y}", f"q{q}%20{y}", f"q{q}{y}", f"{y}/q{q}",
            f"{y}q{q}", f"{y}-q{q}", f"{y}_q{q}", f"{q}q{y}"]


def ir_urls(template: str, period: str) -> str:
    """Fill {year} {yy} {q} {Q} (Q = upper-case 'Q<n>') in an IR page or file template for one quarter."""
    y, q = period.split("-Q")
    return template.format(year=y, yy=y[2:], q=q, Q=f"Q{q}")


def match_ir_links(page: str, base: str, period: str) -> list[str]:
    """Absolute links on an IR page to a transcript document (PDF/DOCX/HTML) for `period`: the link (or its anchor
    text) must say 'transcript' and name that quarter in one of the usual forms; other quarters are rejected."""
    from urllib.parse import unquote, urljoin
    toks = _q_tokens(period)
    out = []
    for m in re.finditer(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>|href="([^"]+)"', page, re.I | re.S):
        href = m.group(1) or m.group(3)
        text = re.sub(r"<[^>]+>", " ", m.group(2) or "")
        hay = unquote(f"{href} {text}").lower()
        if "transcript" not in hay or not re.search(r"\.(pdf|docx?|html?)($|\?)|/[^./]+$", href.lower()):
            continue
        if any(t in hay for t in toks):
            u = urljoin(base, href)
            if u not in out:
                out.append(u)
    return out


def _ir_fetch(t: str, period: str, notes: Path, errors: list[str]) -> Path | None:
    """Try the IR entries for one quarter; save the first transcript into the notes folder. None if nothing found."""
    cfg = ((_cfg().get("ir") or {}).get(t.upper())) or {}
    cands: list[str] = []
    ses = requests.Session()                          # cookies from the page carry over to the file (some IR CDNs need it)
    ref = None
    for pg in cfg.get("pages") or []:
        url = ir_urls(pg, period)
        try:
            r = ses.get(url, headers=UA, timeout=60)
            ref = url
            time.sleep(1.0)
            if r.status_code != 200:
                errors.append(f"ir {period} {url}: HTTP {r.status_code}")
                continue
            links = match_ir_links(r.text, url, period)
            if not links:
                errors.append(f"ir {period} {url}: no transcript link (script-only page?)")
            cands += links
        except Exception as e:  # noqa: BLE001
            errors.append(f"ir {period} {url}: {str(e)[:80]}")
    cands += [ir_urls(x, period) for x in (cfg.get("pdf") or [])]
    for u in cands:
        try:
            r = ses.get(u, headers=dict(UA, Referer=ref) if ref else UA, timeout=60, allow_redirects=True)
            time.sleep(1.0)
            ctype = r.headers.get("content-type", "").lower()
            if r.status_code != 200 or len(r.content) < 20_000 or not ("pdf" in ctype or "word" in ctype or "html" in ctype):
                errors.append(f"ir {period} {u}: HTTP {r.status_code}, {ctype or '?'}, {len(r.content)} bytes")
                continue
            ext = ".pdf" if "pdf" in ctype else ".docx" if "word" in ctype else ".html"
            y, q = period.split("-Q")
            d = notes / f"{t} Q{q} {y}"
            d.mkdir(parents=True, exist_ok=True)
            out = d / f"{t}_Q{q}_{y}_Earnings_Call_Transcript_IR{ext}"
            out.write_bytes(r.content)
            return out
        except Exception as e:  # noqa: BLE001
            errors.append(f"ir {period} {u}: {str(e)[:80]}")
    return None


def _wanted_periods(n: int, today: dt.date) -> list[str]:
    """The n calendar quarters a 'latest n calls' set should cover: the last n quarters ended at least ~3 weeks ago."""
    d = today - dt.timedelta(days=21)
    y, q = d.year, (d.month - 1) // 3          # quarters fully ended before d
    out = []
    for _ in range(n):
        if q == 0:
            y, q = y - 1, 4
        out.append(f"{y}-Q{q}")
        q -= 1
    return out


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
    if web and (_cfg().get("ir") or {}).get(t.upper()):
        from .settings import get
        nd = get().get("local_notes_dir")
        notes = (root() / nd).resolve() if nd else None
        have = {p for p in cands}
        for per in _wanted_periods(n, today):
            if per in have or notes is None:
                continue
            if _ir_fetch(t, per, notes, errors):
                for c in local_calls(t):            # re-read the notes folder: the new file is now a local call
                    if c["period"] == per:
                        cands[per] = c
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
