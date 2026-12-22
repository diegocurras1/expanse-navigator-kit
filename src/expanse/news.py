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
# keyword rules for headlines / press releases: (regex, event, level). Order matters (first match wins, 2026-12-22):
# hard events, then analyst ratings (never M&A, never High), then results before M&A ('profit jumps' is results).
RULES = [
    (r"\b(investigat\w*|subpoena|probe|SEC charges|DOJ|antitrust|fine[ds]?|penalt\w+|indict\w*|fraud|whistleblow\w*)\b", "Investigation / legal", "High"),
    (r"\b(material weakness|restat\w+|non-reliance|delay\w* (?:its )?(?:10-[QK]|annual report|filing)|late filing|NT 10)\b", "Accounting / filing", "High"),
    (r"\b(CEO|CFO|chief executive|chief financial|chair(?:man|woman)?)\b.{0,40}\b(resign\w*|step\w* down|depart\w*|appoint\w*|named|leav\w*|successor|retire\w*)\b|\b(resign\w*|appoint\w*|steps? down)\b.{0,40}\b(CEO|CFO|chief executive)\b", "Management change", "High"),
    (r"\b(downgrad\w*|upgrad\w*|price target|target to \$|initiat\w* coverage|(?:buy|sell|hold|outperform|overweight|underweight) rating|reiterat\w* (?:buy|sell|hold|outperform|overweight|rating))\b", "Analyst rating", "Medium"),
    (r"\b(guidance|outlook)\b.{0,30}\b(raise[sd]?|cut[s]?|lower\w*|withdraw\w*|reaffirm\w*|maintain\w*)\b|\b(raise[sd]?|cut[s]?|lower\w*|withdraw\w*)\b.{0,25}\b(guidance|outlook|forecast)\b|profit warning", "Guidance", "High"),
    (r"\b(quarterly|interim|half-year|full-year|annual|Q[1-4]|third quarter|second quarter|first quarter|fourth quarter)\b.{0,30}\b(results?|report|earnings)\b|\breports? .{0,20}(results|earnings)\b|\binterim (report|management statement)\b|\b(EBITA|EBIT|EBITDA|operating profit|net sales|revenue)\b.{0,30}\b(increas\w*|decreas\w*|grew|rose|fell|jump\w*|up|down)\b", "Results", "High"),
    (r"\b(acqui\w+|takeover|merger|merge[sd]?|combination|tender offer|divest\w*|to sell .{0,20}(unit|business|division)|spin-?off)\b", "M&A", "High"),
    (r"\b(export (?:control|ban|licen\w+|restriction)s?|sanction\w*|tariff\w*|ban(?:ned|s)?)\b", "Regulation / trade", "High"),
    (r"\b(recall\w*|FDA|EMA|approv\w+|clearance|reimburse\w*|MolDX|CMS)\b", "Regulatory / approval", "Medium"),
    (r"\b(buyback|repurchase|special dividend|dividend (?:cut|increase|raise)|share issue|rights issue|placement|secondary offering|convertible|notes due|bond issue)\b", "Capital", "Medium"),
    (r"\b(contract|order|award\w*|partnership|agreement|deal with)\b", "Contract / partnership", "Medium"),
    (r"\b(lawsuit|sues?|sued|litigation|settle\w*|verdict|patent)\b", "Litigation", "Medium"),
    (r"\b(outage|data breach|cyberattack|was hacked|strike at|plant fire|explosion|recalls?)\b", "Operational incident", "Medium"),
]
NOISE = [r"\b(stock|shares?) (?:may|could|is|are) (?:trade|trading|undervalued|overvalued)", r"\bfair value\b", r"\bshould you (?:buy|sell|hold)\b",
         r"\b(?:top|best) \d+ stocks?\b", r"\bis it time\b", r"\b(?:buy|sell) (?:rating|now)\?", r"\bmotley fool\b", r"\bsimply wall st\b",
         r"\bzacks rank\b", r"\bstocks? to (?:buy|watch)\b", r"\bwhy .{0,40} (?:stock|shares) (?:is|are) (?:up|down|soaring|falling|jumping|sliding)",
         r"\b(?:here's|here is) why\b", r"\bvs\.? .{0,30}: which\b", r"\bbillionaire\b", r"\bretire\w* (?:rich|early)\b"]
NOISE_SOURCES = {"Zacks", "Simply Wall St.", "Motley Fool", "The Motley Fool", "Benzinga", "InvestorPlace", "24/7 Wall St.", "GuruFocus.com",
                 "Insider Monkey", "TipRanks", "MarketBeat", "Seeking Alpha", "TIKR", "Trefis", "InvestorsHub", "Barchart", "Stocktwits", "CCN"}
# Muse brief I (2026-12-22): a headline is corroboration, not a source. It can be High only for a hard event reported by a
# news wire, and only for names with no official feed (no SEC filings, no company release feed); otherwise at most Medium.
WIRES = {"Reuters", "Bloomberg", "The Wall Street Journal", "Associated Press", "Financial Times", "Barrons.com", "MT Newswires",
         "Investing.com", "Dow Jones", "Nikkei Asia", "AFP"}
HARD = {"Investigation / legal", "Accounting / filing", "Management change", "Guidance", "M&A", "Results"}
NEVER_HIGH = {"Analyst rating"}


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
        roles = None
        if "5.02" in (items or ""):
            # who changed: read the filing text once (High only for CEO / CFO / chair, 2026-12-22)
            try:
                txt = re.sub(r"&#160;|&nbsp;", " ", re.sub(r"<[^>]+>", " ", requests.get(url, headers=_HEAD, timeout=20).text))
                m_ = re.search(r"Item\s*5\.02(.*?)(?:Item\s*\d\.\d\d|SIGNATURES?\b)", txt, re.I | re.S)
                txt = m_.group(1)[:20000] if m_ else ""          # the 5.02 section only (the signature block names the CFO in most 8-Ks)
                roles = sorted({m.group(0).lower() for m in re.finditer(r"chief executive officer|chief financial officer|\bCEO\b|\bCFO\b|chair(?:man|woman|person)? of the board|executive chair", txt, re.I)})
            except Exception:  # noqa: BLE001
                roles = None
        out.append({"ticker": t, "date": d, "source": "SEC", "kind": "filing", "title": title, "event": ev, "level": lvl, "url": url,
                    **({"roles": roles} if roles is not None else {})})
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
        if x["kind"] == "filing" and x.get("url"):
            # filings: one per accession (empty 6-K titles have no words to compare, 2026-12-22)
            acc = re.search(r"/(\d{18})/", x["url"])
            k_ = ("acc", acc.group(1) if acc else x["url"])
            if k_ in seen.setdefault("__acc__", []):
                continue
            seen["__acc__"].append(k_)
            if not re.search(r"[a-z0-9]{4,}", re.sub(r"^\S+:\s*", "", x["title"].lower()).replace("6-k", "")):
                out.append(x)
                continue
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
                if x.get("kind") in ("filing", "release"):          # a headline never becomes High on a thesis word (2026-12-22)
                    x["level"] = "High"
                    x["rule"] = "touches a thesis test: " + ", ".join(hit[:3])
            x["held"] = r["held"]
            x["name"] = r.get("name")
            x["listing"] = r.get("listing")
        return items
    with ThreadPoolExecutor(max_workers=8) as ex:
        allitems = [x for lst in ex.map(one, names) for x in lst]
    allitems = _dedupe(policy(allitems, feeds))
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
    n_src = 3 * len(names)
    ok = len(errors) < n_src * 0.5 and bool(allitems)
    old_ = json.loads(p.read_text()) if p.exists() else {}
    if not ok and old_.get("items"):
        # a failed refresh keeps the cache and its last success time; only the attempt is recorded (stale banner stays)
        old_.update(last_attempt=now, last_error=f"{len(errors)} of {n_src} sources failed")
        p.write_text(json.dumps(old_, indent=1, default=str))
        return old_
    out = {**base, "days": DAYS, "items": allitems, "errors": errors, "per_ticker": per, "last_attempt": now,
           "last_success": now if not tickers else (old_.get("last_success") or old_.get("fetched")), "policy": POLICY_VERSION}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=1, default=str))
    return out


POLICY_VERSION = "2026-12-22"
OFFICIAL = ("filing", "release")


def _is_aggregator(x: dict) -> bool:
    return x.get("kind") == "headline" and (x.get("source") in NOISE_SOURCES or x.get("source") not in WIRES)


def policy(items: list[dict], feeds: dict | None = None) -> list[dict]:
    """Hard labelling rules on top of the regex classifier (Muse brief I, 2026-12-22). Sets `rule` = why this level.
    - analyst ratings are never High and never M&A (Medium at most; Noise from commentary sources);
    - headlines: never High from an aggregator / commentary source; a wire headline can be High only for a hard event on a
      name with no official feed (no SEC filings and no company release feed), else Medium;
    - 8-K item 5.02 (director / officer change) is High only when the CEO, CFO or chair is named, else Medium."""
    feeds = _feeds() if feeds is None else feeds
    for x in items:
        ev, lvl, kind = x.get("event") or "", x["level"], x.get("kind")
        x.setdefault("rule", "")
        if kind == "headline" and x["level"] != "Noise":
            e2, l2 = classify(x.get("title") or "", x.get("summary") or "", x.get("source") or "")
            if e2 == "Analyst rating" or ev == "Analyst rating":
                x["event"], x["level"] = "Analyst rating", ("Noise" if x.get("source") in NOISE_SOURCES else "Medium")
                x["rule"] = "analyst rating: never High, never M&A"
                continue
            if e2 and e2 != ev:
                x["event"], ev = e2, e2
            if l2 == "Noise":
                x["level"], x["rule"] = "Noise", "commentary source or opinion headline"
                continue
            official = x.get("listing") in ("US", None) or x["ticker"] in feeds
            if lvl == "High":
                if x.get("source") in WIRES and ev in HARD and not official:
                    x["rule"] = f"{ev.lower()} reported by a news wire (no official feed for this name)"
                else:
                    x["level"] = "Medium"
                    x["rule"] = ("aggregator / commentary source: never High" if _is_aggregator(x)
                                 else f"{ev.lower() or 'headline'}: the official filing or release is the primary source")
            elif not x["rule"]:
                x["rule"] = f"{ev.lower() or 'company headline'} from {x.get('source')}"
        elif kind == "filing":
            if "Director / officer change" in ev and lvl == "High":
                others_high = any(p_[1] == "High" for c_, p_ in ITEMS.items() if p_[1] and p_[0] in ev and c_ != "5.02")
                if not others_high:
                    if "roles" not in x:
                        x["rule"] = "8-K item 5.02: director / officer change (who changed was not read: open the filing)"
                    elif x["roles"]:
                        x["rule"] = "8-K item 5.02: " + ", ".join(x["roles"][:2]) + " named in the filing"
                    else:
                        x["level"] = "Medium"
                        x["rule"] = "8-K item 5.02: board or officer change, no CEO / CFO / chair named"
            if not x["rule"]:
                x["rule"] = (f"SEC {x['title'].split(':')[0]}: {ev.lower()}" if ev else f"SEC {x['title'].split(':')[0]}")
        elif kind == "release" and not x["rule"]:
            x["rule"] = f"company release: {ev.lower() or 'announcement'}"
    return items


WINDOW = 3            # days: items of the same ticker + event type within ±3 days are one event


def events(items: list[dict]) -> list[dict]:
    """Group items into events: ticker + event type + ±3-day window. The primary item is the official one (filing, then
    release, then headline), then the highest level. Duplicates fold under it with a count."""
    rank_k = {"filing": 0, "release": 1, "headline": 2}
    rank_l = {"High": 0, "Medium": 1, "Noise": 2}

    def etype(x):
        e = (x.get("event") or "").split(";")[0].strip()
        return "Results" if "Results" in (x.get("event") or "") or e == "Foreign issuer report (6-K)" and "results" in x.get("title", "").lower() else e
    out: list[dict] = []
    by: dict[tuple, list[dict]] = {}
    for x in sorted(items, key=lambda x: (x["ticker"], x.get("date") or "")):
        k = (x["ticker"], etype(x))
        d = x.get("date") or ""
        grp = next((g for g in by.get(k, []) if d and g["_d"] and abs((dt.date.fromisoformat(d) - dt.date.fromisoformat(g["_d"])).days) <= WINDOW), None)
        if grp is None or not k[1]:
            grp = {"_d": d, "items": []}
            by.setdefault(k, []).append(grp)
            out.append(grp)
        grp["items"].append(x)
    evs = []
    for g in out:
        xs = sorted(g["items"], key=lambda x: (rank_k.get(x.get("kind"), 3), rank_l[x["level"]], -(len(x.get("title") or ""))))
        p = xs[0]
        lvl = min((x["level"] for x in xs if x.get("kind") in OFFICIAL), key=lambda l_: rank_l[l_], default=p["level"])
        lvl = min(lvl, p["level"], key=lambda l_: rank_l[l_]) if p.get("kind") in OFFICIAL else p["level"]
        evs.append({**p, "level": lvl, "n_items": len(xs), "dups": [{k: x.get(k) for k in ("date", "source", "kind", "title", "url", "level")} for x in xs[1:]],
                    "date": max((x.get("date") or "" for x in xs), default=p.get("date"))})
    evs.sort(key=lambda x: (x.get("date") or "", -rank_l[x["level"]]), reverse=True)
    return evs


def freshness(d: dict | None = None, hours: float = 48) -> dict:
    """Age of the last successful fetch; stale beyond `hours` (the user 2026-12-22: 48h)."""
    d = load() if d is None else d
    ls = d.get("last_success") or d.get("fetched")
    if not ls:
        return {"stale": True, "age_days": None, "last_success": None, "last_attempt": d.get("last_attempt"), "error": d.get("last_error")}
    age = (dt.datetime.now() - dt.datetime.fromisoformat(ls)).total_seconds() / 3600
    return {"stale": age > hours, "age_hours": age, "age_days": int(age // 24), "last_success": ls, "last_attempt": d.get("last_attempt") or ls,
            "error": d.get("last_error"), "hours": hours}


def relabel(raw: list[dict]) -> list[dict]:
    """The cached items with today's labelling policy applied (no fetch). Used by the page, the export and the audit."""
    import copy
    hs = {r["ticker"]: r for r in _holdings()}
    items = copy.deepcopy(raw)
    for x in items:
        x.setdefault("listing", (hs.get(x["ticker"]) or {}).get("listing"))
        x.pop("rule", None)
    return _dedupe(policy(items))


def audit() -> dict:
    """Rerun the labelling policy on the cached feed without fetching: before / after counts, event count and any High
    that rests only on an analyst or aggregator source (should be 0)."""
    from collections import Counter
    d = load()
    raw = d.get("items") or []
    before = Counter(x["level"] for x in raw)
    items = relabel(raw)
    after = Counter(x["level"] for x in items)
    ev = events([x for x in items if x["level"] != "Noise"])
    bad = [x for x in ev if x["level"] == "High" and x.get("kind") == "headline" and _is_aggregator(x)]
    ana_mna = [x for x in items if x.get("event") == "M&A" and re.search(RULES[3][0], x.get("title") or "", re.I)]
    return {"raw": len(raw), "before": dict(before), "after_items": len(items), "after": dict(after),
            "events": len(ev), "events_high": sum(1 for x in ev if x["level"] == "High"), "events_medium": sum(1 for x in ev if x["level"] == "Medium"),
            "high_from_aggregator_only": [(x["ticker"], x["title"][:80]) for x in bad], "analyst_as_mna": [(x["ticker"], x["title"][:80]) for x in ana_mna],
            "items": items}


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
