"""Filing text cleanup and compact research packs (speed: agents read ~30–60 KB of indexed text instead of 1+ MB).

    uv run expanse pack ACME            # reflow sec_*.txt into lines, split into sections, write sources/pack.md

Why: EDGAR HTML stripped naively becomes ~6 giant lines per 10-K. Agents then cannot grep or read sections and fall
back to reading whole files or scripting. `reflow` restores sentence/paragraph line breaks; `sections` cuts the 10-K /
10-Q into its Items (MD&A, risk factors, financial statements, notes) so each can be read on its own; `pack` writes a
short index with the key numbers already extracted (fundamentals, facts, price, your tab) and pointers
(file:line) to every section, so every agent starts from the same map.
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

from .io import company_dir

ITEM_RX = re.compile(r"\b(ITEM|Item)\s+(\d{1,2}[A-C]?)\.\s+([A-Z][A-Za-z ,'’&\-]{3,90})")
KEY_ITEMS = {"1": "Business", "1A": "Risk Factors", "7": "MD&A", "7A": "Market risk", "8": "Financial statements",
             "2": "MD&A (10-Q)", "1C": "Cybersecurity", "3": "Legal / market risk", "4": "Controls"}
# 20-F (foreign private issuers): Item 3 key info / risks, 4 business, 5 operating & financial review (= MD&A),
# 6 directors / compensation, 7 shareholders / related parties, 11 market risk, 18 financial statements
KEY_ITEMS_20F = {"3", "4", "4A", "5", "6", "7", "8", "11", "15", "18"}
# topics an analyst always needs (heading-based TOC for long documents without Items: annual reports, 6-K exhibits,
# interim reports, shareholder letters)
TOPICS = [
    ("Results / MD&A", r"management.?s discussion|operating and financial review|results of operations|financial review|overview of (the )?(quarter|year)"),
    ("Segments", r"segment (information|results|performance)|reportable segments|by segment"),
    ("Guidance / outlook", r"\b(guidance|outlook)\b"),
    ("Liquidity, debt, capital", r"liquidity and capital resources|capital resources|borrowings|corporate (debt|borrowings)|capital ratio|regulatory capital|basel"),
    ("Credit quality", r"credit quality|non-?performing|npl|allowance for (expected )?credit loss|cost of risk|delinquen"),
    ("Share count, buybacks, SBC", r"share (capital|repurchase)|repurchase program|normal course issuer bid|share-based compensation|stock-based compensation|diluted"),
    ("Income statement", r"(consolidated |condensed )?(statements? of (income|operations|profit or loss)|income statements?)"),
    ("Balance sheet", r"(consolidated |condensed )?(statements? of financial position|balance sheets?)"),
    ("Cash flow", r"(consolidated |condensed )?statements? of cash flows?"),
    ("Related parties", r"related part(y|ies)"),
    ("Risk factors", r"risk factors"),
    ("Tax", r"income tax(es)? expense|effective tax rate"),
    ("Litigation / contingencies", r"contingenc|legal proceedings|litigation"),
    ("Holdings / NAV / plan value", r"plan value|net asset value|intrinsic value|sum of the parts|distributable earnings"),
]


def reflow(text: str) -> str:
    """Insert line breaks at sentence/table boundaries so filings become grep-able (idempotent)."""
    t = html.unescape(text)
    if t.count("\n") > len(t) / 400:       # already has reasonable line structure
        return t
    t = re.sub(r"\s+(ITEM|Item)\s+(\d{1,2}[A-C]?\.)", r"\n\n\1 \2", t)
    t = re.sub(r"\s+(NOTE|Note)\s+(\d{1,2}\.)", r"\n\n\1 \2", t)
    t = re.sub(r"(Table of Contents)", r"\n\1\n", t)
    t = re.sub(r"([.;:])\s+(?=[A-Z(\"“])", r"\1\n", t)
    t = re.sub(r"[ \t]{2,}", " ", t)
    return t


def reflow_dir(src: Path) -> list[str]:
    """Reflow every extracted text file (filings, fetched exhibits, annual reports). Idempotent."""
    done = []
    for p in sorted(src.glob("*.txt")):
        s = p.read_text(errors="ignore")
        r = reflow(s)
        if r != s:
            p.write_text(r)
            done.append(p.name)
    return done


def sections(path: Path) -> list[dict]:
    """Return [{item, title, line}] for the Items of a 10-K/10-Q text file (first occurrence after the TOC)."""
    lines = path.read_text(errors="ignore").splitlines()
    rx = re.compile(r"^(ITEM|Item)\s+(\d{1,2}[A-C]?)\.\s*(.*)$")
    hits = []
    for i, ln in enumerate(lines):
        m = rx.match(ln.strip())
        if m:
            title = m.group(3).strip() or (lines[i + 1].strip() if i + 1 < len(lines) else "")
            hits.append({"item": m.group(2), "title": title[:60], "line": i + 1, "upper": m.group(1) == "ITEM"})
    # body headings: prefer upper-case ITEM hits and the occurrence with the most text after it (TOC lines are short)
    best = {}
    for j, h in enumerate(hits):
        nxt = hits[j + 1]["line"] if j + 1 < len(hits) else len(lines)
        h["span"] = nxt - h["line"]
        if h["item"] not in best or h["span"] > best[h["item"]]["span"]:
            best[h["item"]] = h
    return sorted(best.values(), key=lambda h: h["line"])


def _topic_toc(path: Path, per_topic: int = 3) -> list[tuple[str, list[int]]]:
    """Heading-like lines (short, no final period) matching each topic -> first line numbers. Works on any document."""
    lines = path.read_text(errors="ignore").splitlines()
    out = []
    for name, pat in TOPICS:
        rx = re.compile(pat, re.I)
        hits = []
        for i, ln in enumerate(lines):
            x = ln.strip()
            heading = 3 < len(x) <= 110 and not x.endswith((".", ",", ";")) and rx.search(x)
            lead = 3 < len(x) <= 260 and rx.match(x)          # reports that run the heading into the first sentence
            if heading or lead:
                if not hits or i + 1 - hits[-1] > 40:          # skip clustered repeats (TOC blocks)
                    hits.append(i + 1)
                if len(hits) >= per_topic:
                    break
        if hits:
            out.append((name, hits))
    return out


CALL_TOPICS = [
    ("guidance", r"\b(guidance|outlook|we expect|full[- ]year)\b"),
    ("M&A", r"\b(acquisition|acquire|pipeline|deal flow|multiple|valuation)s?\b"),
    ("pricing", r"\b(pricing|price increase|escalator)s?\b"),
    ("margin", r"\bmargins?\b"),
    ("capital return", r"\b(buyback|repurchase|dividend)s?\b"),
    ("capex", r"\b(capex|capital expenditure|capacity)\b"),
    ("competition", r"\b(competit(ion|or|ive)|share gain|market share)\b"),
]


def _call_hits(path: Path, n: int = 3) -> list[tuple[str, str]]:
    lines = path.read_text(errors="ignore").splitlines()
    out = []
    for name, pat in CALL_TOPICS:
        rx = re.compile(pat, re.I)
        hs = [str(i + 1) for i, ln in enumerate(lines) if rx.search(ln)][:n]
        if hs:
            out.append((name, ", L".join(hs)))
    return out


def _notes(path: Path) -> list[tuple[str, int]]:
    out, seen = [], set()
    for i, ln in enumerate(path.read_text(errors="ignore").splitlines()):
        m = re.match(r"^(NOTE|Note)\s+(\d{1,2})\.\s*(.{0,40})", ln.strip())
        if m and m.group(2) not in seen and len(m.group(3)) > 3:
            seen.add(m.group(2))
            out.append((f"Note {m.group(2)} {m.group(3).strip()[:24]}", i + 1))
    return out


def _grep(path: Path, pats: list[str], n: int = 3) -> list[str]:
    out = []
    lines = path.read_text(errors="ignore").splitlines()
    for pat in pats:
        rx = re.compile(pat, re.I)
        k = 0
        for i, ln in enumerate(lines):
            if rx.search(ln):
                out.append(f"{path.name}:{i + 1}: {ln.strip()[:220]}")
                k += 1
                if k >= n:
                    break
    return out


def pack(t: str, reflow: bool = True) -> Path:
    cd = company_dir(t)
    src = cd / "sources"
    if reflow:
        reflow_dir(src)
    L = [f"# {cd.name} research pack (auto, `expanse pack`) — start here; read sections via file:line", ""]
    # key numbers
    fs = sorted(src.glob("fundamentals_*.json"))
    if fs:
        f = json.loads(fs[-1].read_text())
        d, ltm = f.get("derived", {}), f.get("ltm", {})
        L += [f"## Fundamentals ({fs[-1].name}, LTM to {f.get('ltm_as_of')}, {f.get('currency')} m)",
              "| item | value |", "|---|---|"]
        for k in ("revenue", "ebit", "d_and_a", "capex", "sbc", "cfo", "acquisitions", "repurchases", "diluted_shares"):
            if ltm.get(k) is not None:
                L.append(f"| {k} | {ltm[k]:,.1f} |")
        for k in ("peak_ebit_margin", "revenue_cagr_3y", "revenue_cagr_5y", "ltm_ebit_pct_rev", "ltm_cash_tax_rate",
                  "net_debt_simple", "hist_ev_ebit_range", "gaps_ltm"):
            if d.get(k) is not None:
                L.append(f"| {k} | {d[k]} |")
        L.append("")
    ps = sorted(src.glob("price_*.json"))
    if ps:
        p = json.loads(ps[-1].read_text())
        L += [f"Price: {p.get('price')} {p.get('currency')} ({p.get('price_date')}); mcap {p.get('market_cap')}; "
              f"52w {p.get('low_52w')}–{p.get('high_52w')}", ""]
    if (cd / "sheet_dcf.yaml").exists():
        import yaml
        dd = yaml.safe_load((cd / "sheet_dcf.yaml").read_text())
        for b, x in dd.items():
            if isinstance(x, dict) and "layout" in x:
                L.append(f"your {b} tab: value {x['sheet'].get('value_ps')} vs price {x['balance'].get('price')}; "
                         f"WACC {x['wacc'].get('value'):.2%}; TGR {x.get('terminal_growth')}; flags: {'; '.join(x.get('flags') or []) or 'none'}")
        L.append("")
    # section map for filings
    L += ["## Filing sections (read only what you need)", ""]
    for p in sorted(src.glob("sec_*.txt")):
        secs = sections(p)
        size = p.stat().st_size // 1000
        keys = KEY_ITEMS_20F if "20-F" in p.name else KEY_ITEMS
        keep = [s for s in secs if s["item"] in keys and s["span"] > 20]
        L.append(f"**{p.name}** ({size} KB)" + (": " + ", ".join(f"Item {s['item']} {s['title'][:30]} → L{s['line']} ({s['span']} lines)"
                                                         for s in keep) if keep else ""))
        notes = _notes(p)
        if notes:
            L.append("  notes: " + ", ".join(f"{n} → L{l}" for n, l in notes[:25]))
    L.append("")
    # other docs
    others = [p for p in sorted(src.glob("*.txt")) if not p.name.startswith("sec_")]
    if others:
        L += ["## Other extracted docs (transcripts, releases, your notes = checklist only)", ""]
        L += [f"- {p.name} ({p.stat().st_size // 1000} KB, {sum(1 for _ in p.open(errors='ignore'))} lines)" for p in others]
        L.append("")
    # earnings calls (expanse transcripts): line ranges + topic pointers, so agents read slices, not whole calls
    mp = src / "manifest.json"
    calls = (json.loads(mp.read_text()).get("calls") or {}) if mp.exists() else {}
    if calls.get("calls"):
        L += ["## Calls (latest first; `expanse transcripts`) — analyst writes the call digest; others read the digest", ""]
        for c in calls["calls"]:
            p = src / c["text"]
            if not p.exists():
                continue
            qa = c.get("qa_line")
            L.append(f"- **{c['period']}** {c['date']} ({c['source']}): {c['text']} — remarks L1–{(qa or c['lines']) - 1}"
                     + (f", Q&A L{qa}–{c['lines']}" if qa else ", Q&A not marked"))
            hits = _call_hits(p)
            if hits:
                L.append("  " + " · ".join(f"{name} L{h}" for name, h in hits))
        for m in calls.get("missing") or []:
            L.append(f"- MISSING: {m}")
        L.append("")
    # topic map for every long document (the expensive part of research is finding the right pages)
    longdocs = [p for p in sorted(src.glob("*.txt")) if p.stat().st_size > 40_000]
    if longdocs:
        L += ["## Topic map (heading lines per topic; read ~150 lines from each pointer)", ""]
        for p in longdocs:
            toc = _topic_toc(p)
            if toc:
                L.append(f"**{p.name}**: " + " · ".join(f"{n} L{', L'.join(map(str, hs))}" for n, hs in toc))
        L.append("")
    # quick pointers to decision-relevant passages
    pats = [r"guidance|outlook|expect(s|ed)? (full[- ]year|fiscal)", r"backlog|remaining performance obligations",
            r"share repurchase|repurchased", r"stock-based compensation expense|share-based compensation expense",
            r"customer(s)? accounted for|largest customer|concentration", r"material weakness", r"litigation|settlement"]
    ptr = []
    for p in sorted(src.glob("*.txt")):
        ptr += _grep(p, pats, n=2)
    if ptr:
        L += ["## Pointers (first hits per topic)", ""] + [f"- {x}" for x in ptr[:60]] + [""]
    out = src / "pack.md"
    out.write_text("\n".join(L) + "\n")
    return out
