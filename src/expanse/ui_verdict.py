"""Reader-first views (2026-12-21): watchlist decision cards, the company Summary tab, research briefs and inline
glossary tips. Shared by the local dashboard, the private online copy and the Navigator Edition (ui.READER = True there).

Principle: answer first (status, action, ONE decision number, buy-below price, next gate), then the evidence (why own /
why not yet, what the price implies, what would change our mind), then detail (the existing tabs).
Text comes from companies/<T>/verdict.yaml (written by the CIO); numbers come from the latest engine runs (verdict.decision).
"""
from __future__ import annotations

import datetime as dt
import html
import re
from pathlib import Path

from .io import company_dir, root
from . import verdict as V

CSS = """
/* reader-first views (2026-12-21) */
.vgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:12px;margin:8px 0 18px}
.vcard{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px;box-shadow:var(--shadow);display:flex;flex-direction:column;gap:6px}
.vcard .vh{display:flex;align-items:baseline;gap:8px;flex-wrap:wrap}.vcard .vh a{font-weight:700;font-size:15px}.vcard .vh .nm{color:var(--mut);font-size:12.5px;flex:1;min-width:0}
.vcard .vact{font-size:13.5px;font-weight:600;line-height:1.35}
.vcard .vnum{display:flex;align-items:baseline;gap:8px;flex-wrap:wrap}.vcard .vnum b{font-size:20px;letter-spacing:-.3px}
.vcard .vwhy{font-size:12.5px;line-height:1.4}.vcard .vwhy div{margin:2px 0}.vcard .vwhy .p::before{content:'▲ ';color:var(--good)}.vcard .vwhy .m::before{content:'▼ ';color:var(--bad)}
.vcard .vfoot{display:flex;justify-content:space-between;gap:8px;font-size:11.5px;color:var(--mut);border-top:1px dashed var(--line);padding-top:6px;margin-top:2px;flex-wrap:wrap}
.vst{display:inline-block;padding:1px 8px;border-radius:6px;font-size:11px;font-weight:600;border:1px solid var(--line);background:var(--panel2);color:var(--mut)}
.vst.g{color:var(--good);border-color:color-mix(in srgb,var(--good) 40%,transparent);background:color-mix(in srgb,var(--good) 10%,transparent)}
.vst.w{color:var(--warn);border-color:color-mix(in srgb,var(--warn) 40%,transparent);background:color-mix(in srgb,var(--warn) 10%,transparent)}
.vst.b{color:var(--bad);border-color:color-mix(in srgb,var(--bad) 40%,transparent);background:color-mix(in srgb,var(--bad) 10%,transparent)}
.vst.spec{color:#c3a2ff;border-color:rgba(180,140,255,.35);background:rgba(180,140,255,.10)}
.pbar{position:relative;height:8px;border-radius:999px;background:var(--panel3);margin:4px 0 2px}
.pbar i{position:absolute;top:-3px;width:2px;height:14px;background:var(--fg);border-radius:2px}
.pbar s{position:absolute;top:0;bottom:0;left:0;border-radius:999px;background:color-mix(in srgb,var(--good) 55%,transparent)}
.pbl{display:flex;justify-content:space-between;font-size:11px;color:var(--mut)}
.vbox{border:1px solid var(--line);border-left:4px solid var(--acc);border-radius:12px;background:var(--panel);box-shadow:var(--shadow);padding:14px 16px;margin:6px 0 14px}
.vbox.vg{border-left-color:var(--good)}.vbox.vw{border-left-color:var(--warn)}.vbox.vb{border-left-color:var(--bad)}.vbox.vspec{border-left-color:#b48cff}
.vbox .va{font-size:17px;font-weight:650;margin:6px 0 8px;line-height:1.35}
.vbox .vk{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-top:8px}
.vbox .vk div .l{font-size:11px;color:var(--mut);text-transform:uppercase;letter-spacing:.4px}.vbox .vk div .v{font-size:18px;font-weight:650}
.vbox .vk div .s{font-size:11.5px;color:var(--mut)}
.two{display:grid;grid-template-columns:1fr 1fr;gap:12px}.two .card ul{margin:6px 0 0 18px;padding:0}.two .card li{margin:4px 0}
.brief .bl{font-size:14px;line-height:1.5}.brief ul{margin:6px 0 4px 18px}.brief li{margin:3px 0}
abbr.gt{text-decoration:underline dotted;text-underline-offset:3px;cursor:help}
.gtip{position:fixed;z-index:80;max-width:300px;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:8px 10px;font-size:12.5px;box-shadow:var(--shadow);display:none}
.fresh{font-size:11.5px;color:var(--mut)}.fresh .st{color:var(--warn)}
.tests li{margin:4px 0}.tests .due{color:var(--mut);font-size:12px}
@media(max-width:760px){
 .vgrid{grid-template-columns:1fr}.two{grid-template-columns:1fr}.vbox .va{font-size:16px}
 .vbox .vk{grid-template-columns:1fr 1fr}
 .tabbar.six a{font-size:9.5px;min-width:0}.tabbar.six a i{font-size:17px}
}
@media(max-width:360px){.tabbar.six a span{display:none}}
"""

# plain-English definitions shown on first use per page (hover on desktop, tap on phone)
TIPS = {
    "CIO view": "Your model with the CIO's proposed changes applied together (read-only until you ask for a change): 40% of the decision blend.",
    "your model": "Your own DCF (Google sheet) rolled to today's facts: price, shares, debt, cash, latest base year. Your judgement inputs are kept. 40% of the decision blend.",
    "Expanse-built model": "No sheet tab exists, so Expanse built the inputs in your model's structure (30-year growth × margin).",
    "decision number": "The one return we decide on: the blended return (You 40 / CIO 40 / Engine 20, confidence-weighted); for speculative names the scenario model.",
    "blended return": "You 40% + CIO view 40% + Engine 20% (80/20 when only one decision model exists), each view's weight halved if its confidence is low. A view whose Base case needs growth above the 90th percentile of peers counts as one confidence level lower. Rule since 2026-12-22.",
    "5-year return": "Expected yearly return in EUR over 5 years if the price moves to the model value, including cash flow received.",
    "long-run return": "The yearly return if you hold forever and the company delivers exactly the model's cash flows.",
    "buy below": "The price at which the blended return reaches 15% a year over 5 years (the hurdle).",
    "hurdle": "15% a year over 5 years: the bar for adding money.",
    "gate": "A dated event (results, a guide, a regulatory step) that decides the next action. Nothing is done before it.",
    "scenario model": "For speculative names: five ways the next ten years could go, valued in 2036 and weighted by evidence.",
    "expected multiple": "Probability-weighted value per share in 2036 ÷ today's price. Above 1.0x = expected gain.",
    "quality": "Score 0–100 from nine factors (runway, durability, moat, margins, returns, dependencies, capital allocation, governance, balance sheet).",
    "moat": "What stops competitors from taking the profits: switching costs, network effects, scale, licences, brand.",
    "what the price implies": "The growth the share price needs (reverse DCF): compare it with what the company has delivered.",
    "confidence": "How much to trust the model: data quality, how much value sits far in the future, how forecastable the drivers are.",
    # added 2026-12-22 (Holdings, Speculative, Quality pages)
    "engine": "An independent Expanse DCF with its own structure, discount-rate bands and exit multiple: the cross-check, 20% of the decision blend.",
    "P(>15%)": "The chance the 5-year return beats 15% a year, from a simulation over the model's scenarios.",
    "Q": "Quality score 0–100 from nine factors. It measures the business, not the price.",
    "upside": "Model value per share ÷ today's price − 1.",
    "verdict": "Hold, Add (price at or below the buy price), Good business wrong price, Review (5y return under 10%), Thesis broken or Speculative. From the written verdict when there is one, otherwise from the models and the thesis tests.",
    "thesis tests": "Tests written in advance in monitors: a break line means the thesis is wrong. Dot: green on track, amber watch, red break signal.",
    "next results": "Next scheduled results date (third-party calendar; check the investor-relations page).",
    "milestone": "A dated, measurable test written in advance. Meeting it supports the optimistic weights; missing it reverts them.",
    "evidence view": "Scenario weights the facts support today. Decides whether adding money is justified.",
    "conviction view": "Higher weights for the optimistic cases, each tied to a dated milestone and reverted if the milestone is missed.",
    "severe bear": "Scenario: the business fails or is badly diluted; most of the investment is lost.",
    "multibagger": "Scenario: the company becomes the leader of the market it creates; pays at least 3x by 2036.",
    "drawdown": "Price today vs its highest close in five years. The playbook prefers buying after 30%+ drawdowns.",
    "weakest factor": "The lowest-scored of the nine quality factors, with the reason it is not higher.",
    "growth_runway": "How long and how fast it can keep growing.", "durability": "How resilient demand is through cycles and change.",
    "moat_f": "What stops rivals from taking the profits.", "margins_fcf": "Profitability and cash conversion.",
    "economic_spread": "Return on capital vs its cost.", "dependencies": "Reliance on few customers, suppliers or regulators.",
    "capital_allocation": "How management uses the cash: deals, buybacks, reinvestment.",
    "governance": "Alignment, disclosure and control of the people in charge.", "balance_sheet": "Debt, liquidity and claims ahead of shareholders.",
}


def esc(x) -> str:
    return html.escape("" if x is None else str(x))


def _ui():
    from . import ui
    return ui


def tip(term: str, label: str | None = None) -> str:
    d = TIPS.get(term)
    lab = esc(label or term)
    return f"<abbr class='gt' data-tip='{esc(d)}' tabindex='0'>{lab}</abbr>" if d else lab


TIP_JS = """
(function(){var b=null;function show(e){var a=e.target.closest&&e.target.closest('abbr.gt');if(!a){if(b)b.style.display='none';return}
 if(!b){b=document.createElement('div');b.className='gtip';document.body.appendChild(b)}b.textContent=a.getAttribute('data-tip');
 var r=a.getBoundingClientRect();b.style.display='block';var x=Math.min(r.left,window.innerWidth-320);b.style.left=Math.max(8,x)+'px';
 b.style.top=(r.bottom+6)+'px';if(e.type==='click')e.preventDefault()}
 document.addEventListener('mouseover',show);document.addEventListener('click',show);document.addEventListener('focusin',show)})();
"""


# ------------------------------------------------------------------ data for one row

def _live_price(t: str):
    try:
        from .pricehist import series
        ps = series(t)
        return (ps[-1][1], ps[-1][0]) if ps else (None, None)
    except Exception:  # noqa: BLE001
        return None, None


_INFO: dict = {}


def info(r: dict) -> dict:
    """Everything a card / Summary needs for one company row from ui.collect() (cached per build)."""
    t = r["ticker"]
    key = (t, id(r.get("u")), id(r.get("e")))
    if key in _INFO:
        return _INFO[key]
    d = V.load(t)
    dc = V.decision(t, r.get("u"), r.get("e"), r.get("sleeve"))
    lp, ld = _live_price(t)
    # returns and the buy price are computed at the model's price; the live close is shown next to it (not mixed in)
    if lp and dc.get("price") and abs(lp / dc["price"] - 1) < 0.4:     # same currency/units (split guard)
        dc["live_price"], dc["live_date"] = lp, ld
    st = (d or {}).get("status")
    if not st:
        st = "speculative" if r.get("sleeve") == "speculative" else ("hold" if r.get("held") else "wrong_price")
    fr = V.freshness(t, d)
    last_dd = None
    rd = company_dir(t) / "runs"
    if rd.exists():
        names = sorted(p.name[:10] for p in rd.iterdir() if p.is_dir() and re.match(r"\d{4}-\d\d-\d\d", p.name))
        last_dd = names[-1] if names else None
    out = {"t": t, "v": d, "dc": dc, "status": st, "fresh": fr, "last_run": last_dd}
    _INFO[key] = out
    return out


def _num(dc: dict) -> tuple[str, str, str]:
    """(big number, sub label, css class) for the decision number."""
    ui = _ui()
    if dc.get("multiple") is not None:
        m = dc["multiple"]
        return f"{m:.2f}x", f"{tip('expected multiple')} by 2036 · {tip('scenario model')}", ("g" if m >= 1.5 else "w" if m >= 1.0 else "b")
    r5 = dc.get("ret5")
    if r5 is None:
        return "—", "no model run yet", ""
    lab = {"blend": tip("blended return", "blended (You / CIO / Engine)"), "cio": tip("CIO view"), "unified": tip("your model") if dc.get("label") == "your model" else tip("Expanse-built model"),
           "engine": "Expanse engine"}.get(dc.get("view"), esc(dc.get("label")))
    return ui.pc(r5), f"a year over 5 years · {lab}", ui.ret_cls(r5)


def _pbar(dc: dict) -> str:
    """Price vs buy-below bar: green zone = at or below the buy price; marker = today's price."""
    ui = _ui()
    p, b = dc.get("price"), dc.get("buy_below")
    if not (p and b):
        return ""
    gap = p / b - 1
    hi = max(p, b) * 1.25
    pos = min(max(p / hi, 0), 1) * 100
    zone = min(max(b / hi, 0), 1) * 100
    txt = (f"price {ui.nm(p, 2)} · {tip('buy below')} {ui.nm(b, 2)} {esc(dc.get('ccy') or '')} · "
           + (f"<b class='g'>{abs(gap) * 100:.0f}% below the buy price</b>" if gap <= 0 else f"<b class='{'w' if gap < 0.15 else 'b'}'>{gap * 100:.0f}% above</b>"))
    if dc.get("multiple") is not None:
        txt = (f"price {ui.nm(p, 2)} · 1.0x at {ui.nm(b, 2)} {esc(dc.get('ccy') or '')} · "
               + (f"<b class='g'>below</b>" if gap <= 0 else f"<b class='{'w' if gap < 0.15 else 'b'}'>{gap * 100:.0f}% above</b>"))
    return (f"<div class='pbar' title='green = at or below the buy price'><s style='width:{zone:.1f}%'></s><i style='left:calc({pos:.1f}% - 1px)'></i></div>"
            f"<div class='pbl'><span>{txt}</span></div>")


def _status_pill(st: str) -> str:
    lab, cls, why = V.STATUS.get(st, (st, "", ""))
    return f"<span class='vst {cls}' title='{esc(why)}'>{esc(lab)}</span>"


def _gate_txt(v: dict | None, t: str) -> str:
    g = (v or {}).get("gate") or V.next_gate(t) or {}
    if not g.get("event"):
        return ""
    est = " (est.)" if "estimate" in str(g.get("date_source") or "") else ""
    return f"Next: {esc(g.get('event'))} · <b>{esc(g.get('date'))}</b>{est}"


# ------------------------------------------------------------------ watchlist cards

def card(r: dict, pre: str = "") -> str:
    ui = _ui()
    I = info(r)
    t, v, dc = I["t"], I["v"] or {}, I["dc"]
    big, sub, cls = _num(dc)
    wf = (v.get("why_for") or [])[:1]
    wa = (v.get("why_against") or [])[:1]
    act = v.get("action") or ("No verdict written yet — see the company page." if not v else "")
    fr = I["fresh"]
    age = (f"verdict {esc(v.get('as_of'))}" + (" · <span class='st'>stale</span>" if fr.get("stale") else (" · <span class='st'>model newer</span>" if fr.get("behind_run") else ""))
           if v else (f"last run {esc(I['last_run'])}" if I["last_run"] else "no run"))
    q = r["views"].get("q")
    return (f"<div class='vcard' data-st='{esc(I['status'])}'>"
            f"<div class='vh'><a href='{pre}c/{esc(t)}.html'>{esc(t)}</a><span class='nm'>{esc(r.get('name'))}</span>{_status_pill(I['status'])}</div>"
            f"<div class='small mut'>{esc(r.get('sector'))} · {esc(r.get('country'))}"
            + (f" · {tip('quality', 'Q')} {ui.nm(q, 0)}" if q is not None else "")
            + (" · <span class='pill speculative'>speculative</span>" if r.get("sleeve") == "speculative" else "") + "</div>"
            + (f"<div class='vact'>{esc(act)}</div>" if act else "")
            + f"<div class='vnum'><b class='{cls}'>{big}</b><span class='small mut'>{sub}</span></div>"
            + _pbar(dc)
            + ("<div class='vwhy'>" + "".join(f"<div class='p'>{esc(x)}</div>" for x in wf) + "".join(f"<div class='m'>{esc(x)}</div>" for x in wa) + "</div>" if (wf or wa) else "")
            + f"<div class='vfoot'><span>{_gate_txt(I['v'], t)}</span><span>{age}</span></div></div>")


GROUPS = [("ready", "Buy zone", "Price at or below the buy price, thesis intact."),
          ("gate", "Waiting on a gate", "A dated event decides it; nothing is done before it."),
          ("wrong_price", "Good business, wrong price", "Quality is there; today's price does not clear the 15% hurdle."),
          ("speculative", "Speculative", "Judged on the five-scenario playbook (expected multiple), not on the DCF."),
          ("pass", "Pass / blocked", "Not interesting at a reasonable price, or blocked (e.g. governance)."),
          ("broken", "Thesis broken", "A pre-written break line has been hit.")]


def watchlist_cards(rows: list[dict]) -> str:
    by: dict[str, list] = {}
    for r in rows:
        st = info(r)["status"]
        st = "ready" if st == "add" else ("pass" if st in ("hold", "trim") else st)
        by.setdefault(st, []).append(r)
    out = []
    for st, lab, why in GROUPS:
        xs = by.get(st) or []
        if not xs:
            continue

        def key(r):
            dc = info(r)["dc"]
            p, b = dc.get("price"), dc.get("buy_below")
            return (p / b - 1) if (p and b) else 9
        xs.sort(key=key)
        out.append(f"<h2>{esc(lab)} <span class='small mut'>{len(xs)} · {esc(why)}</span></h2><div class='vgrid'>" + "".join(card(r) for r in xs) + "</div>")
    return "".join(out)


def recent_decisions(tickers: set[str], n: int = 8) -> str:
    """Latest journal entries for watchlist names (private apps only)."""
    jp = root() / "portfolio" / "journal.md"
    if not jp.exists():
        return ""
    ents = re.findall(r"^## (20\d\d-\d\d-\d\d) — ([A-Z0-9.-]+) — ([^\n]+)\n(.*?)(?=^## |\Z)", jp.read_text(), re.M | re.S)
    xs = [(d, t, a, b) for d, t, a, b in ents if t in tickers][-n:][::-1]
    if not xs:
        return ""
    rows = []
    for d, t, a, b in xs:
        dec = re.search(r"- (?:the user|You)'s decision:[ \t]*([^\n]*)", b)
        dtxt = (dec.group(1).strip() if dec else "") or "<span class='mut'>awaiting your decision</span>"
        rows.append(f"<tr><td class='small'>{esc(d)}</td><td><a href='c/{esc(t)}.html'><b>{esc(t)}</b></a></td><td class='small'>{esc(a.replace('(PROPOSAL, awaiting the user)', '').strip())}</td><td class='small'>{dtxt if dec and dec.group(1).strip() else dtxt}</td></tr>")
    return ("<h2>Recent watchlist decisions <span class='small mut'>from the journal</span></h2><div class='tw'><table><thead><tr><th>Date</th><th>Name</th>"
            "<th>Proposal</th><th>Your decision</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")


# ------------------------------------------------------------------ company Summary tab

def _tests_html(t: str) -> str:
    ui = _ui()
    xs = V.top_tests(t, 3)
    if not xs:
        return ""
    li = "".join(f"<li><b>{esc(m['name'])}</b> — breaks if {esc(m.get('breaks'))}; supports if {esc(m.get('supports'))}"
                 f" <span class='due'>· {esc(m.get('label'))}{(' · due ' + esc(m['visible_by'])) if m.get('visible_by') else ''}</span></li>" for m in xs)
    return (f"<div class='sec'><h2>What would change our mind</h2>{ui.help_text('Tests written in advance. The thesis is wrong if one breaks.')}"
            f"<ul class='tests'>{li}</ul><div class='small'><a href='#thesis' onclick=\"tab('thesis',document.querySelector('[data-t=thesis]'))\">all tests →</a></div></div>")


def _changed(t: str) -> str:
    """'What changed since the last review': first lines of the newest change-log entry (if any)."""
    p = company_dir(t) / "changelog.md"
    if not p.exists():
        return ""
    txt = p.read_text()
    m = re.search(r"^##+ ([^\n]+)\n(.*?)(?=^##+ |\Z)", txt, re.M | re.S)
    if not m:
        return ""
    lines = [l.strip()[2:] for l in m.group(2).splitlines() if l.strip().startswith(("- ", "* "))][:3]
    if not lines:
        return ""
    ui = _ui()
    return ("<details class='adv'><summary>What changed in the last model run <span class='small mut'>" + esc(m.group(1)[:60]) + "</span></summary><ul class='small'>"
            + "".join(f"<li>{ui.md_inline(ui._research_text(x))}</li>" for x in lines) + "</ul></details>")


def summary_tab(r: dict) -> str | None:
    """The answer first. Returns None if there is no verdict.yaml (the old Overview stays the first tab)."""
    ui = _ui()
    I = info(r)
    v = I["v"]
    if not v:
        return None
    t, dc = I["t"], I["dc"]
    lab, cls, why = V.STATUS.get(I["status"], (I["status"], "", ""))
    big, sub, ncls = _num(dc)
    q = r["views"].get("q")
    conf = r["views"].get("conf")
    k = [f"<div><div class='l'>{tip('decision number', 'Decision number')}</div><div class='v {ncls}'>{big}</div><div class='s'>{sub}</div></div>"]
    if dc.get("buy_below"):
        k.append(f"<div><div class='l'>{tip('buy below', 'Buy below') if dc.get('multiple') is None else 'Price for 1.0x'}</div>"
                 f"<div class='v'>{ui.nm(dc['buy_below'], 2)}</div><div class='s'>{esc(dc.get('ccy') or '')} · price {ui.nm(dc.get('price'), 2)}</div></div>")
    if dc.get("lr") is not None and dc.get("multiple") is None:
        k.append(f"<div><div class='l'>{tip('long-run return', 'Long-run return')}</div><div class='v {ui.ret_cls(dc['lr'])}'>{ui.pc(dc['lr'])}</div><div class='s'>holding forever</div></div>")
    if q is not None:
        k.append(f"<div><div class='l'>{tip('quality', 'Quality')}</div><div class='v'>{ui.nm(q, 0)}<span class='small mut'>/100</span></div><div class='s'>{tip('confidence', 'confidence')} {esc(conf or '—')}</div></div>")
    note = f"<div class='small mut' style='margin-top:6px'>{esc(dc['note'])}</div>" if dc.get("note") and dc.get("view") in ("cio", "blend") else ""
    fr = I["fresh"]
    fresh = (f"<div class='fresh'>Verdict written {esc(v.get('as_of'))}" + (" · <span class='st'>older than 90 days</span>" if fr.get("stale") else "")
             + (" · <span class='st'>a newer model run exists</span>" if fr.get("behind_run") else "")
             + (f" · numbers at the model price {ui.nm(dc.get('price'), 2)}" if dc.get("price") else "")
             + (f" · last close {ui.nm(dc['live_price'], 2)} ({esc(dc.get('live_date'))}, {(dc['live_price'] / dc['price'] - 1) * 100:+.1f}%)"
                if dc.get("live_price") and abs(dc["live_price"] / dc["price"] - 1) > 0.005 else "") + "</div>")
    S = [f"<div class='vbox v{cls}'>{_status_pill(I['status'])} <span class='small mut'>{esc(why)}</span>"
         f"<div class='va'>{esc(v.get('action'))}</div>{_pbar(dc)}<div class='vk'>{''.join(k)}</div>{note}"
         + (f"<div class='small' style='margin-top:8px'>{_gate_txt(v, t)}</div>" if _gate_txt(v, t) else "") + f"{fresh}</div>"]
    biz = V._lines(v.get("business"))
    if biz:
        S.append("<div class='sec'><h2>The business</h2>" + "".join(f"<p style='margin:4px 0'>{esc(x)}</p>" for x in biz)
                 + (f"<p class='small'><b>{tip('moat', 'Moat')}.</b> {esc((ui.quality_doc(t) or {}).get('moat_sentence'))}</p>" if (ui.quality_doc(t) or {}).get("moat_sentence") else "") + "</div>")
    wf, wa = V._lines(v.get("why_for")), V._lines(v.get("why_against"))
    if wf or wa:
        S.append("<div class='sec'><h2>Why we'd own it · why not yet</h2><div class='two'>"
                 f"<div class='card bull'><div class='bbh g'>▲ Why we'd own it</div><ul>{''.join(f'<li>{esc(x)}</li>' for x in wf)}</ul></div>"
                 f"<div class='card bear'><div class='bbh b'>▼ Why not yet</div><ul>{''.join(f'<li>{esc(x)}</li>' for x in wa)}</ul></div></div></div>")
    if v.get("implied"):
        S.append(f"<div class='sec'><h2>{tip('what the price implies', 'What the price implies')}</h2><p class='lead'>{esc(v['implied'])}</p></div>")
    S.append(_tests_html(t))
    ch = V._lines(v.get("changes"))
    if ch:
        S.append("<div class='sec'><h2>Changes to the model</h2>" + ui.help_text("In plain words. Full detail: Valuation → Advanced.")
                 + "<ul>" + "".join(f"<li class='small'>{esc(x)}</li>" for x in ch) + "</ul></div>")
    if v.get("private_note") and not ui.READER:
        S.append(f"<div class='card' style='border-left:3px solid var(--warn)'><b>Private note</b> <span class='small mut'>(not in the Navigator)</span><div class='small'>{esc(v['private_note'])}</div></div>")
    S.append(_changed(t))
    return "".join(S)


# ------------------------------------------------------------------ research briefs

_HEADS = r"(?:Bottom line|Conclusion(?: first)?|Verdict|Strongest (?:bull|bear) (?:thesis|case)|(?:Bull|Bear) thesis)"


def _section(txt: str) -> str | None:
    """The conclusion of a research file. Order: a bold label that starts a paragraph near the top ('**Conclusion:** …',
    '**Bottom line.** …', first match = the phase-1 view), then a '## Conclusion / Strongest … thesis' section."""
    m = re.search(r"^\*\*((?:Bottom line|Conclusion(?: first)?|Verdict)[^*]{0,300})\*\*[.:]?\s*(.*?)(?=\n\s*\n|\Z)", txt, re.S | re.I | re.M)
    if m:
        head = re.sub(r"^(?:Bottom line|Conclusion(?: first)?|Verdict)\s*[.:]?\s*", "", m.group(1), flags=re.I).strip()
        head = head[:1].upper() + head[1:] if head else head
        body = ((f"**{head}** " if head else "") + m.group(2).strip()).strip()
        if len(body) > 60:
            return body
    m = re.search(rf"^##+\s+(?:\d+\.\s+)?{_HEADS}[^\n]*\n(.*?)(?=^##+ |\Z)", txt, re.M | re.S | re.I)
    if m and m.group(1).strip():
        return m.group(1).strip()
    return None


_PROSE_BAD = re.compile(r"^(?:[-|#>]|\*(?!\*)|\d+\.|Files?:|Run \d|Q\d|Sources|Status|Sleeve:|Price )|\n\s*[-*]\s", re.I)


def _bullets(block: str) -> list[str]:
    """Top-level bullets of a block (sub-bullets are folded away)."""
    return [m.group(1).strip() for m in re.finditer(r"^(?:[-*]|\d+\.)\s+(.+)$", block, re.M)]


def _lead(x: str) -> str:
    """'**Lead sentence.** rest' -> keep the bold lead plus its first sentence of support."""
    m = re.match(r"\*\*([^*]+)\*\*\s*[.:]?\s*(.*)", x)
    if not m:
        return x
    lead = m.group(1).strip().rstrip(".:")
    rest = ""
    if m.group(2):
        parts = re.split(r"(?<=[.!?])\s+(?=[A-Z(])", m.group(2))
        rest = parts[0]
        for nxt in parts[1:]:                     # keep going if the 'sentence' ended on an abbreviation (adj., e.g., vs., approx.)
            if re.search(r"\b(?:adj|e\.g|i\.e|vs|approx|incl|excl|est|no|Fig|cf)\.$", rest) or len(rest) < 25:
                rest += " " + nxt
            else:
                break
    return (f"**{lead}.** {rest}" if rest else f"**{lead}.**").strip()


_SKIP = re.compile(r"^\*\*(?:Quality score|Data hygiene|Sources|What moves the model|Status|Run \d|Scores|Software|Product|NewEdge|Customers)\b", re.I)


def _bottom_line(txt: str) -> str | None:
    sec = _section(txt)
    if sec:
        paras = [re.split(r"\n\s*[-*]\s", p.strip(), maxsplit=1)[0].strip() for p in re.split(r"\n\s*\n", sec) if p.strip()]
        prose = next((p for p in paras if not _PROSE_BAD.search(p) and len(p) > 60), None)
        if prose:
            return prose[:1].upper() + prose[1:]
        bl = [x for x in _bullets(sec) if not _SKIP.match(x)]
        if bl:
            return _lead(bl[0])
    # no conclusion section: the first clean prose paragraph of the document (title, status lines and sources skipped)
    for para in re.split(r"\n\s*\n", txt):
        p = para.strip()
        if p and len(p) > 140 and not _PROSE_BAD.search(p) and not p.startswith(("**Status", "**Sources", "<!--", "```")):
            return p
    return None


def _key_points(txt: str, n: int = 3) -> list[str]:
    """Key points = the other top-level bullets of the conclusion section only (no guessing elsewhere in the file:
    a wrong bullet is worse than none). Labels with no content (sources, data hygiene, sub-headings) are skipped."""
    # red-team / bull files: the '## 1. Strongest … thesis' table — its bold Thesis cells are the key points
    m = re.search(r"^##+\s+(?:\d+\.\s+)?Strongest (?:bull|bear)[^\n]*\n(.*?)(?=^##+ |\Z)", txt, re.M | re.S | re.I)
    if m:
        cells = re.findall(r"^\|\s*[A-Z]?\d+\s*\|\s*(\*\*[^|]+?\*\*[^|]*)\|", m.group(1), re.M)
        if cells:
            return [_lead(c.strip()) for c in cells[:n]]
    sec = _section(txt)
    if not sec:
        return []
    bl = [x for x in _bullets(sec) if not _SKIP.match(x) and len(re.sub(r"\*\*[^*]*\*\*", "", x).strip(" .:")) > 25]
    has_prose = any(not re.match(r"^(?:[-*|#>]|\d+\.)", p.strip()) for p in re.split(r"\n\s*\n", sec) if p.strip())
    out = [_lead(x) for x in (bl if has_prose else bl[1:])]
    return out[:n]


_CLEAN = [(re.compile(r"\s*\[(?:S\d+|F|calc|unverified)[^\]]*\]"), ""), (re.compile(r"\s*\((?:calc|source|sources)\b[^)]*\)", re.I), ""), (re.compile(r"\s*\((?:S\d+|10-[KQ])[^)]*:\d[^)]*\)"), ""),
          (re.compile(r"`[^`]*\.(?:txt|json|yaml|md|pdf)`"), "")]


def _clean(x: str, limit: int) -> str:
    for p, r in _CLEAN:
        x = p.sub(r, x)
    x = re.sub(r"\s{2,}", " ", x).strip()
    return x if len(x) <= limit else x[:limit].rsplit(" ", 1)[0] + " …"


def brief(p: Path) -> tuple[str | None, list[str]]:
    if not p.exists():
        return None, []
    txt = p.read_text()
    bl = _bottom_line(txt)
    return (_clean(bl, 650) if bl else None), [_clean(x, 220) for x in _key_points(txt)]


def research_tab(cd: Path) -> str | None:
    ui = _ui()
    R = []
    for fn, label, expl in (("research.md", "Analyst research", "business, latest results, market size, management, risks"),
                            ("bullcase.md", "Bull case", "the strongest evidence-based case for the stock"),
                            ("redteam.md", "Red team (bear case)", "the strongest evidence-based case against")):
        p = cd / fn
        if not p.exists():
            continue
        bl, pts = brief(p)
        full = f"<details class='adv'><summary>Read the full document</summary><div class='md'>{ui.md_to_html(ui._research_text(p.read_text()))}</div></details>"
        R.append(f"<div class='card brief' style='margin:10px 0'><h3 style='margin-top:0'>{esc(label)} <span class='small mut'>— {esc(expl)}</span></h3>"
                 + (f"<div class='bl'>{ui.md_inline(ui._research_text(bl))}</div>" if bl else "")
                 + (("<ul>" + "".join(f"<li>{ui.md_inline(ui._research_text(x))}</li>" for x in pts) + "</ul>") if pts else "") + full + "</div>")
    rul = sorted(cd.glob("rulings.yaml"))
    rows = []
    if rul:
        import yaml
        try:
            Rd = yaml.safe_load(rul[0].read_text()) or {}
        except Exception:  # noqa: BLE001
            Rd = {}
        for x in Rd.get("rulings") or []:
            rows.append(f"<tr><td class='small'>{esc(x.get('side') or ('bull' if str(x.get('id', '')).startswith('B') else 'bear'))}</td>"
                        f"<td class='small'>{esc(_clean(str(x.get('point') or ''), 140))}</td><td><b>{esc(x.get('ruling'))}</b></td>"
                        f"<td class='small'>{esc(_clean(str(x.get('reason') or ''), 220))}</td></tr>")
    if rows:
        R.append("<h3>How the disagreements were settled</h3>" + ui.help_text("Each point from the red team (bear) and the bull case, the CIO's ruling, and why in one line.")
                 + "<div class='tw'><table><thead><tr><th>Side</th><th>Point</th><th>Ruling</th><th>Why</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")
    old = sorted(cd.glob("rulings_*.md"))
    if old:
        R.append("<details class='adv'><summary>All rulings, full text</summary>" + "".join(f"<div class='md'>{ui.md_to_html(ui._research_text(p.read_text()))}</div>" for p in old[::-1]) + "</details>")
    return "".join(R) or None
