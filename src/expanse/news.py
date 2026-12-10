"""News feed (the user 2026-12-08): latest meaningful news per holding / watchlist name, ranked, noise hidden.

Sources (each wrapped: one failure never breaks the rest):
  1. SEC current reports (8-K / 6-K / NT 10-Q / NT 10-K) for US filers, labelled by 8-K item codes.
  2. Company press-release feeds (research/news_sources.yaml): MFN (Swedish names), GlobeNewswire, company RSS.
  3. Yahoo Finance headlines (yfinance), kept only when they match a material-event keyword.
Ranking is rule-based (no model credits): High / Medium / Noise. A headline that touches one of the name's thesis
tests gets a 'thesis' badge. Fetching happens only in `expanse news` (Refresh news / Refresh prices & models), in
parallel threads, cached once a day in research/news.json; page builds only read the cache.
"""
from __future__ import annotations

import datetime as dt
import email.utils
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

from .io import company_dir, root

CACHE = lambda: root() / "research" / "news.json"  # noqa: E731
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) Expanse Navigator research"}
DAYS = 45                 # headlines
DAYS_OFFICIAL = 90        # filings and company releases (quarterly cadence)

# 8-K item codes -> (event, level)
ITEMS = {
    "1.01": ("Material agreement", "High"), "1.02": ("Agreement terminated", "High"), "1.03": ("Bankruptcy", "High"),
    "2.01": ("Acquisition / disposal completed", "High"), "2.02": ("Results", "High"), "2.03": ("New debt / obligation", "High"),
    "2.05": ("Restructuring / exit costs", "High"), "2.06": ("Impairment", "High"), "3.01": ("Delisting notice", "High"),
    "3.02": ("Unregistered share sale", "Medium"), "4.01": ("Auditor change", "High"), "4.02": ("Non-reliance on financials", "High"),
    "5.02": ("Director / officer change", "High"), "5.03": ("Charter / bylaw change", "Medium"), "5.07": ("Shareholder vote", "Medium"),
    "7.01": ("Reg FD disclosure", "Medium"), "8.01": ("Other material event", "Medium"), "9.01": ("Exhibits", None),
}
# keyword rules for headlines / press releases: (regex, event, level)
RULES = [
    (r"\b(investigat\w*|subpoena|probe|SEC charges|DOJ|antitrust|fine[ds]?|penalt\w+|indict\w*|fraud|whistleblow\w*)\b", "Investigation / legal", "High"),
    (r"\b(material weakness|restat\w+|non-reliance|delay\w* (?:its )?(?:10-[QK]|annual report|filing)|late filing|NT 10)\b", "Accounting / filing", "High"),
    (r"\b(CEO|CFO|chief executive|chief financial|chair(?:man|woman)?)\b.{0,40}\b(resign\w*|step\w* down|depart\w*|appoint\w*|named|leav\w*|successor|retire\w*)\b|\b(resign\w*|appoint\w*|steps? down)\b.{0,40}\b(CEO|CFO|chief executive)\b", "Management change", "High"),
    (r"\b(guidance|outlook)\b.{0,30}\b(raise[sd]?|cut[s]?|lower\w*|withdraw\w*|reaffirm\w*|maintain\w*)\b|\b(raise[sd]?|cut[s]?|lower\w*|withdraw\w*)\b.{0,25}\b(guidance|outlook|forecast)\b|profit warning", "Guidance", "High"),
    (r"\b(acqui\w+|to buy|takeover|merger|merge[sd]?|combination|tender offer|divest\w*|to sell .{0,20}(unit|business|division)|spin-?off)\b", "M&A", "High"),
    (r"\b(export (?:control|ban|licen\w+|restriction)s?|sanction\w*|tariff\w*|ban(?:ned|s)?)\b", "Regulation / trade", "High"),
    (r"\b(recall\w*|FDA|EMA|approv\w+|clearance|reimburse\w*|MolDX|CMS)\b", "Regulatory / approval", "Medium"),
    (r"\b(quarterly|interim|half-year|full-year|annual|Q[1-4]|third quarter|second quarter|first quarter|fourth quarter)\b.{0,30}\b(results?|report|earnings)\b|\breports? .{0,20}(results|earnings)\b|\binterim (report|management statement)\b|\b(EBITA|EBIT|EBITDA|operating profit|net sales|revenue)\b.{0,30}\b(increas\w*|decreas\w*|grew|rose|fell|jump\w*|up|down)\b", "Results", "High"),
    (r"\b(buyback|repurchase|special dividend|dividend (?:cut|increase|raise)|share issue|rights issue|placement|secondary offering|convertible|notes due|bond issue)\b", "Capital", "Medium"),
    (r"\b(contract|order|award\w*|partnership|agreement|deal with)\b", "Contract / partnership", "Medium"),
    (r"\b(downgrad\w*|upgrad\w*|price target|target to \$|initiat\w* coverage)\b", "Analyst rating", "Medium"),
    (r"\b(lawsuit|sues?|sued|litigation|settle\w*|verdict|patent)\b", "Litigation", "Medium"),
    (r"\b(outage|data breach|cyberattack|was hacked|strike at|plant fire|explosion|recalls?)\b", "Operational incident", "Medium"),
]
NOISE = [r"\b(stock|shares?) (?:may|could|is|are) (?:trade|trading|undervalued|overvalued)", r"\bfair value\b", r"\bshould you (?:buy|sell|hold)\b",
         r"\b(?:top|best) \d+ stocks?\b", r"\bis it time\b", r"\b(?:buy|sell) (?:rating|now)\?", r"\bmotley fool\b", r"\bsimply wall st\b",
         r"\bzacks rank\b", r"\bstocks? to (?:buy|watch)\b", r"\bwhy .{0,40} (?:stock|shares) (?:is|are) (?:up|down|soaring|falling|jumping|sliding)",
         r"\b(?:here's|here is) why\b", r"\bvs\.? .{0,30}: which\b", r"\bbillionaire\b", r"\bretire\w* (?:rich|early)\b"]
NOISE_SOURCES = {"Zacks", "Simply Wall St.", "Motley Fool", "The Motley Fool", "Benzinga", "InvestorPlace", "24/7 Wall St.", "GuruFocus.com",
                 "Insider Monkey", "TipRanks", "MarketBeat", "Seeking Alpha"}


def _holdings() -> list[dict]:
    h = yaml.safe_load((root() / "portfolio" / "holdings.yaml").read_text())
    return [dict(r, held=True) for r in h["positions"]] + [dict(r, held=False) for r in h.get("watchlist") or []]


def _feeds() -> dict:
    p = root() / "research" / "news_sources.yaml"
    return (yaml.safe_load(p.read_text()) or {}).get("feeds", {}) if p.exists() else {}


def classify(title: str, summary: str = "", source: str = "") -> tuple[str | None, str]:
    """(event, level) for a headline. level in High | Medium | Noise."""
    txt = f"{title} {summary or ''}"
    if source in NOISE_SOURCES or any(re.search(p, txt, re.I) for p in NOISE):
        ev = next((e for p, e, _ in RULES if re.search(p, txt, re.I)), None)
        # official-sounding hard events survive even from commentary sources
        if ev in ("Investigation / legal", "Accounting / filing", "Management change") and source not in NOISE_SOURCES:
            return ev, "Medium"
        return ev, "Noise"
    for p, ev, lvl in RULES:
        if re.search(p, txt, re.I):
            return ev, lvl
    return None, "Noise"


def _thesis_words(t: str) -> list[str]:
    """Distinctive words from the name's thesis tests (for the 'thesis' badge)."""
    p = company_dir(t) / "monitors.yaml"
    words = set()
    stop = {"growth", "share", "revenue", "margin", "quarter", "quarterly", "annual", "ratio", "total", "group", "share", "count",
            "diluted", "year", "rate", "price", "the", "and", "per", "with", "from", "than", "after", "below", "above", "customer",
            "customers", "operating", "organic", "investigation", "material", "other", "company", "business", "segment", "largest",
            "income", "profit", "sales", "capital", "musk", "board", "market", "terms", "combination", "named", "filed", "report"}
    try:
        d = yaml.safe_load(p.read_text()) or {}
        for i in d.get("indicators") or []:
            for w in re.findall(r"[A-Za-z][A-Za-z\-]{5,}", str(i.get("name") or "")):
                if w.lower() not in stop:
                    words.add(w.lower())
    except Exception:  # noqa: BLE001
        pass
    return sorted(words)


# ------------------------------------------------------------------ fetchers

_TICKMAP: dict = {}


def _cik(sym: str) -> str | None:
    import requests

    from .data import _HEAD
    if not _TICKMAP:
        r = requests.get("https://www.sec.gov/files/company_tickers.json", headers=_HEAD, timeout=30)
        _TICKMAP.update({row["ticker"].upper(): f"{int(row['cik_str']):010d}" for row in r.json().values()})
    return _TICKMAP.get(sym.upper())


def _sec(t: str, r_: dict | None = None) -> list[dict]:
    """US-listed names only (a non-US ticker like RR can collide with an unrelated US company)."""
    import requests

    from .data import _HEAD
    if (r_ or {}).get("listing") not in ("US", None):
        return []
    sym = ((r_ or {}).get("yf_symbol") or t).split(".")[0]
    cik = _cik(sym) or _cik(t)
    if not cik:
        return []
    r = requests.get(f"https://data.sec.gov/submissions/CIK{cik}.json", headers=_HEAD, timeout=20)
    rec = r.json()["filings"]["recent"]
    cutoff = str(dt.date.today() - dt.timedelta(days=DAYS_OFFICIAL))
    out = []
    for f, d, a, doc, items, desc in zip(rec["form"], rec["filingDate"], rec["accessionNumber"], rec["primaryDocument"],
                                         rec.get("items", [""] * len(rec["form"])), rec.get("primaryDocDescription", [""] * len(rec["form"]))):
        if d < cutoff:
            break
        if f not in ("8-K", "6-K", "NT 10-Q", "NT 10-K", "8-K/A", "SC 13D", "SC TO-T"):
            continue
        url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{a.replace('-', '')}/{doc}"
        if f.startswith("NT 10"):
            ev, lvl, title = "Late filing notice", "High", f"{f}: late periodic report"
        elif f == "6-K":
            ev, lvl = classify(desc or "")
            ev, lvl = ev or "Foreign issuer report (6-K)", ("High" if ev == "Results" else lvl if lvl != "Noise" else "Medium")
            title = f"6-K: {desc or 'report of foreign issuer'}"
        else:
            codes = [c.strip() for c in (items or "").split(",") if c.strip()]
            labs = [ITEMS[c] for c in codes if c in ITEMS and ITEMS[c][1]]
            if not labs:
                continue
            ev = "; ".join(x[0] for x in labs)
            lvl = "High" if any(x[1] == "High" for x in labs) else "Medium"
            title = f"{f}: {ev}"
        out.append({"ticker": t, "date": d, "source": "SEC", "kind": "filing", "title": title, "event": ev, "level": lvl, "url": url})
    return out


def _rss(t: str, cfg: dict) -> list[dict]:
    import requests
    out = []
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=DAYS_OFFICIAL)
    for u in cfg.get("rss") or []:
        try:
            x = requests.get(u, headers=UA, timeout=15).text
        except Exception:  # noqa: BLE001
            continue
        for it in re.findall(r"<item>(.*?)</item>|<entry>(.*?)</entry>", x, re.S):
            body = it[0] or it[1]
            g = lambda tag: (re.search(rf"<{tag}[^>]*>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</{tag}>", body, re.S) or [None, ""])[1].strip()  # noqa: E731
            import html as _h
            title = _h.unescape(re.sub(r"<[^>]+>", "", g("title")))
            if not title:
                continue
            if cfg.get("match") and not any(w.lower() in title.lower() for w in cfg["match"]):
                continue
            if cfg.get("lang_en_only") and re.search(r"[åäöÅÄÖ]|\b(och|med|för|i|av|utsedd|delårsrapport|bokslutskommuniké|förvärvar|aktie\w*)\b", title, re.I):
                continue
            if re.search(r"\b(Amplía|Adquisición|Presencia|para|Expande)\b", title):     # Spanish duplicates of English releases
                continue
            link = g("link") or (re.search(r'<link[^>]*href="([^"]+)"', body) or [None, ""])[1]
            pd_ = g("pubDate") or g("updated") or g("published")
            try:
                when = email.utils.parsedate_to_datetime(pd_) if "," in pd_ else dt.datetime.fromisoformat(pd_.replace("Z", "+00:00"))
            except Exception:  # noqa: BLE001
                when = None
            if when and when.tzinfo is None:
                when = when.replace(tzinfo=dt.timezone.utc)
            if when and when < cutoff:
                continue
            ev, lvl = classify(title, re.sub(r"<[^>]+>", "", g("description"))[:300])
            if re.search(r"\b(invitation|webcast|nomination committee|valberedning|annual general meeting|AGM)\b", title, re.I):
                ev, lvl = "Company calendar", "Medium"
            # an official company release is at least Medium when it matches an event, else Medium 'Company release'
            lvl = "High" if lvl == "High" else "Medium"
            out.append({"ticker": t, "date": when.date().isoformat() if when else "", "source": "Company release", "kind": "release",
                        "title": title[:240], "event": ev or "Company release", "level": lvl, "url": link})
    return out


def _news_aliases() -> dict:
    from .settings import get
    return get()["news_aliases"] or {}




def _about(t: str, title: str) -> bool:
    """The headline names the company (Yahoo's per-ticker feed also returns sector and market stories)."""
    words = _news_aliases().get(t, []) + [t.split("-")[0]]
    return any(re.search(rf"\b{re.escape(w)}\b", title, re.I if len(w) > 4 else 0) for w in words)


def _yahoo(t: str, sym: str) -> list[dict]:
    import yfinance as yf
    out = []
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=DAYS)
    for n in (yf.Ticker(sym).news or [])[:15]:
        c = n.get("content") or n
        title = c.get("title") or ""
        if not title:
            continue
        src = ((c.get("provider") or {}).get("displayName")) or c.get("publisher") or ""
        pd_ = c.get("pubDate") or c.get("displayTime") or ""
        try:
            when = dt.datetime.fromisoformat(pd_.replace("Z", "+00:00"))
        except Exception:  # noqa: BLE001
            when = None
        if when and when < cutoff:
            continue
        url = ((c.get("canonicalUrl") or {}).get("url")) or ((c.get("clickThroughUrl") or {}).get("url")) or c.get("link") or ""
        ev, lvl = classify(title, c.get("summary") or "", src)
        if not _about(t, title):
            lvl = "Noise"                                   # sector / market story that does not name the company
        elif re.search(r"\$1,000 in .{0,40} ago|\bis it still\b|\bstock (?:market )?today\b|\bvaluation check\b", title, re.I):
            lvl = "Noise"
        elif ev == "Results" and re.search(r"\b(call summary|snapshot|questions from|transcript|highlights)\b", title, re.I):
            lvl = "Medium"
        out.append({"ticker": t, "date": when.date().isoformat() if when else "", "source": src or "Yahoo Finance", "kind": "headline",
                    "title": title[:240], "summary": (c.get("summary") or "")[:280], "event": ev, "level": lvl, "url": url})
    return out


def _dedupe(items: list[dict]) -> list[dict]:
    """Merge near-duplicate titles per ticker (keep the highest level / official source)."""
    rank = {"High": 0, "Medium": 1, "Noise": 2}
    srank = {"filing": 0, "release": 1, "headline": 2}
    items = sorted(items, key=lambda x: (x["ticker"], rank[x["level"]], srank[x["kind"]], x.get("date") or ""), reverse=False)
    out, seen = [], {}
    for x in items:
        key = (x["ticker"], frozenset(w for w in re.findall(r"[a-z0-9]{4,}", x["title"].lower())[:8]))
        dup = next((k for k in seen.get(x["ticker"], []) if len(k & key[1]) >= max(3, int(0.6 * min(len(k), len(key[1]))))), None)
        if dup:
            continue
        seen.setdefault(x["ticker"], []).append(key[1])
        out.append(x)
    return out


def fetch(force: bool = False, tickers: list[str] | None = None) -> dict:
    """All names (default) or only `tickers`: their items are replaced in the cache, everyone else's are kept."""
    p = CACHE()
    if p.exists() and not force and not tickers:
        d = json.loads(p.read_text())
        if d.get("date") == str(dt.date.today()):
            return d
    feeds = _feeds()
    names = _holdings()
    if tickers:
        want = {x.upper() for x in tickers}
        unknown = want - {r["ticker"].upper() for r in names}
        if unknown:
            raise KeyError(f"not in holdings / watchlist: {', '.join(sorted(unknown))}")
        names = [r for r in names if r["ticker"].upper() in want]
    errors = {}

    def one(r):
        t = r["ticker"]
        items = []
        for name, fn in (("sec", lambda: _sec(t, r)), ("rss", lambda: _rss(t, feeds.get(t) or {}) if t in feeds else []),
                         ("yahoo", lambda: _yahoo(t, r.get("yf_symbol") or t))):
            try:
                items += fn()
            except Exception as e:  # noqa: BLE001
                errors[f"{t}:{name}"] = str(e)[:120]
        own = {w.lower() for w in re.findall(r"[A-Za-z]{4,}", f"{r.get('name') or ''} {t}")}
        tw = [w for w in _thesis_words(t) if w not in own]
        for x in items:
            hit = [w for w in tw if re.search(rf"\b{re.escape(w)}", x["title"].lower())]
            if hit and x["level"] != "Noise":
                x["thesis"] = hit[:3]
                x["level"] = "High"
            x["held"] = r["held"]
            x["name"] = r.get("name")
        return items
    with ThreadPoolExecutor(max_workers=8) as ex:
        allitems = [x for lst in ex.map(one, names) for x in lst]
    allitems = _dedupe(allitems)
    now = dt.datetime.now().isoformat(timespec="seconds")
    done = {r["ticker"] for r in names}
    per = {}
    if tickers and p.exists():
        old = json.loads(p.read_text())
        allitems += [x for x in old.get("items") or [] if x["ticker"] not in done]
        per = old.get("per_ticker") or {}
        errors = {**{k: v for k, v in (old.get("errors") or {}).items() if k.split(":")[0] not in done}, **errors}
        base = {k: old.get(k) for k in ("date", "fetched", "no_feed")}
    else:
        base = {"date": str(dt.date.today()), "fetched": now,
                "no_feed": [r["ticker"] for r in names if r["ticker"] not in feeds and r.get("listing") not in ("US",)]}
    per.update({t: now for t in done})
    allitems.sort(key=lambda x: (x.get("date") or "", {"High": 2, "Medium": 1, "Noise": 0}[x["level"]]), reverse=True)
    out = {**base, "days": DAYS, "items": allitems, "errors": errors, "per_ticker": per}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=1, default=str))
    return out


def load() -> dict:
    p = CACHE()
    return json.loads(p.read_text()) if p.exists() else {"items": [], "date": None}


def updated_at(t: str) -> str | None:
    d = load()
    return (d.get("per_ticker") or {}).get(t) or d.get("fetched")


def for_ticker(t: str, n: int = 5, include_noise: bool = False) -> list[dict]:
    items = [x for x in load().get("items") or [] if x["ticker"] == t and (include_noise or x["level"] != "Noise")]
    rank = {"High": 0, "Medium": 1, "Noise": 2}
    return sorted(items, key=lambda x: (x.get("date") or "", -rank[x["level"]]), reverse=True)[:n]
