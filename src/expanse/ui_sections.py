"""Section pages rebuilt from the Muse briefs (2026-12-22, Parts G–J): Monitors, Stress, News, Quality.
Shared by the local dashboard, the private online copy and the Navigator Edition (ui.READER).

Same rules as ui_pages (Parts B–F): one as-of date per page, colour marks exceptions only, every number comes from
engine outputs or the cached feeds (nothing is typed in), the Navigator never shows buttons, CLI hints, file paths or
the owner's trading rules.
"""
from __future__ import annotations

import datetime as dt
import json

from .io import root
from .ui_pages import kstrip, phead, timeline

CSS = """
/* section pages G–J (Muse briefs, 2026-12-22) */
.recbar{display:flex;height:14px;border-radius:6px;overflow:hidden;background:var(--panel2);margin:8px 0 6px}.recbar i{display:block;height:100%}
.leg{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12px;color:var(--mut)}.leg i{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px;vertical-align:-1px}
.kstrip.k6{grid-template-columns:repeat(6,1fr)}.kstrip.k5{grid-template-columns:repeat(5,1fr)}
.chipbar{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin:0 0 10px}
.chipbar button{background:var(--panel2);border:1px solid var(--line);color:var(--mut);border-radius:99px;padding:5px 12px;cursor:pointer;font:inherit;font-size:12.5px;min-height:34px}
.chipbar button.on{color:var(--fg);border-color:var(--acc);font-weight:650}
.chipbar input{background:var(--panel2);border:1px solid var(--line);color:var(--fg);border-radius:8px;padding:6px 9px;font:inherit;min-height:34px;flex:1;min-width:160px;max-width:320px}
.chipbar .cnt{margin-left:auto;color:var(--mut);font-size:12px}
details.mg{border:1px solid var(--line);border-radius:10px;background:var(--panel);margin:0 0 8px;overflow:hidden}
details.mg>summary{cursor:pointer;padding:9px 12px;display:flex;gap:10px;align-items:center;flex-wrap:wrap;list-style:none}
details.mg>summary::-webkit-details-marker{display:none}
details.mg .tk{font-weight:750;min-width:70px}details.mg .gs{flex:1;min-width:180px;color:var(--mut);font-size:12.5px}
details.mg .nx{color:var(--mut);font-size:12px;white-space:nowrap}
.mtests{border-top:1px solid var(--line);padding:4px 12px 8px}
.mt1{display:grid;grid-template-columns:minmax(0,1.4fr) 90px minmax(0,1fr);gap:4px 12px;padding:7px 0;border-bottom:1px solid var(--line);font-size:12.5px}
.mt1:last-child{border-bottom:0}.mt1 .why{grid-column:1/-1;color:var(--mut);font-size:11.5px}
.pill{display:inline-block;padding:1px 8px;border-radius:99px;font-size:11px;border:1px solid var(--line);color:var(--mut);white-space:nowrap}
.pill.w{color:var(--warn);border-color:color-mix(in srgb,var(--warn) 45%,transparent)}.pill.b{color:var(--bad);border-color:color-mix(in srgb,var(--bad) 45%,transparent)}
.pill.g{color:var(--good);border-color:color-mix(in srgb,var(--good) 45%,transparent)}.pill.k{color:var(--acc);border-color:color-mix(in srgb,var(--acc) 45%,transparent)}
.empty{color:var(--mut);padding:12px 4px}
/* stress */
.scgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.sc{text-align:left;font:inherit;color:inherit;background:var(--panel);border:1px solid var(--line);border-radius:11px;padding:11px;cursor:pointer;min-width:0}
.sc.on{border-color:var(--acc);box-shadow:inset 0 0 0 1px var(--acc)}.sc .sn{font-weight:700;min-height:34px}.sc .sv{font-size:21px;font-weight:740;margin:3px 0 1px}
.sc .s5{color:var(--mut);font-size:12px;margin-bottom:6px}
.vrow{display:grid;grid-template-columns:170px minmax(0,1fr) 150px;gap:12px;align-items:center;padding:6px 0;border-bottom:1px solid var(--line)}
.vrow:last-child{border-bottom:0}.vtr{height:14px;background:var(--panel2);border-radius:5px;overflow:hidden}.vtr i{display:block;height:100%;border-radius:5px}
.vnum{text-align:right;font-variant-numeric:tabular-nums;font-size:12.5px}
.sdet{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:18px}
.sk3{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:10px 0}.sk3 div{background:var(--panel2);border:1px solid var(--line);border-radius:9px;padding:8px 10px}
.sk3 span{display:block;font-size:10.5px;color:var(--mut);text-transform:uppercase;letter-spacing:.06em}.sk3 b{font-size:20px}
.mk{position:relative;height:16px;background:var(--panel2);border-radius:6px;margin:20px 0 4px}.mk i{display:block;height:100%;border-radius:6px}
.mk em{position:absolute;top:-4px;bottom:-4px;width:2px;background:var(--fg)}.mk em span{position:absolute;top:-16px;left:50%;transform:translateX(-50%);font-size:10.5px;white-space:nowrap;font-style:normal}
.ax{display:flex;justify-content:space-between;color:var(--mut);font-size:10.5px}
table.sev{border-collapse:separate;border-spacing:3px;width:100%}table.sev td,table.sev th{padding:7px 9px;border-radius:7px;font-size:12.5px}
table.sev td.rh{background:var(--panel2);cursor:pointer;font-weight:650}table.sev td.c0{background:color-mix(in srgb,var(--good) 16%,transparent)}
table.sev td.c1{background:color-mix(in srgb,var(--warn) 18%,transparent)}table.sev td.c2{background:color-mix(in srgb,var(--bad) 20%,transparent)}
table.sev td.c3{background:color-mix(in srgb,var(--bad) 34%,transparent);font-weight:700}
.warnbox{border:1px solid color-mix(in srgb,var(--warn) 45%,transparent);background:color-mix(in srgb,var(--warn) 9%,transparent);border-radius:9px;padding:8px 11px;font-size:12.5px;margin:0 0 12px}
.badbox{border:1px solid color-mix(in srgb,var(--bad) 50%,transparent);background:color-mix(in srgb,var(--bad) 11%,transparent);border-radius:10px;padding:10px 13px;margin:0 0 12px}
/* news */
.ev{border:1px solid var(--line);border-left:3px solid var(--line);border-radius:10px;background:var(--panel);padding:10px 13px;margin:0 0 8px}
.ev.High{border-left-color:var(--bad)}.ev.Medium{border-left-color:var(--warn)}.ev.Noise{opacity:.65}
.ev .er{display:flex;gap:9px;flex-wrap:wrap;align-items:baseline}.ev .tk{font-weight:750;min-width:60px}.ev .et{flex:1;min-width:200px;font-weight:600}
.ev .wh{color:var(--mut);font-size:12.5px;margin:5px 0 0}.ev .bd{display:flex;gap:5px;flex-wrap:wrap;margin-top:7px}
.ev details summary{cursor:pointer;color:var(--mut);font-size:12px}.ev details ul{margin:4px 0;padding-left:18px;font-size:12px;color:var(--mut)}
/* quality */
.qgl{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:0 0 12px}.qgl .card{margin:0}
table.qh td.s{text-align:center}table.qh td.s a{display:inline-block;min-width:30px;padding:1px 0;border-radius:5px;color:var(--fg)}
table.qh .hi{background:color-mix(in srgb,var(--good) 24%,transparent)}table.qh .mid{background:color-mix(in srgb,var(--warn) 17%,transparent)}
table.qh .lo{background:color-mix(in srgb,var(--bad) 22%,transparent)}
@media(max-width:1000px){.kstrip.k6,.kstrip.k5{grid-template-columns:1fr 1fr}.sdet,.qgl{grid-template-columns:1fr}}
@media(max-width:700px){.vrow{grid-template-columns:minmax(0,1fr) 130px}.vrow .vtr{grid-column:1/-1;order:3}.mt1{grid-template-columns:1fr 80px}.mt1>:nth-child(3){grid-column:1/-1}
 table.sev td,table.sev th{padding:6px 4px;font-size:11px}.sk3{grid-template-columns:1fr 1fr}
 table.qh thead{display:none}table.qh,table.qh tbody{display:block}table.qh tr{display:grid;grid-template-columns:repeat(3,1fr);gap:2px 8px;border:1px solid var(--line);border-radius:10px;padding:8px;margin-bottom:8px}
 table.qh td{display:block;border:0;padding:3px 2px;text-align:left!important;white-space:normal}table.qh td:first-child{grid-column:1/-1}
 table.qh td[data-l]::before{content:attr(data-l);display:block;color:var(--mut);font-size:10px;text-transform:uppercase;letter-spacing:.05em}}
"""

JS = r"""
/* section pages G–J (2026-12-22) */
function mgSet(f,btn){window.MGF=f;document.querySelectorAll('#mgF button').forEach(x=>x.classList.toggle('on',x===btn));mgApply()}
function mgApply(){const f=window.MGF||'exc',q=((document.getElementById('mgQ')||{}).value||'').toLowerCase();let n=0;
 document.querySelectorAll('#mgL details.mg').forEach(g=>{const st=g.dataset.st.split(' '),k=g.dataset.k;
  const ok=(f==='all'||(f==='exc'&&g.dataset.exc==='1')||(['holding','speculative','watchlist'].includes(f)?k===f:st.includes(f)))&&(!q||g.dataset.s.includes(q));
  g.style.display=ok?'':'none';if(ok)n++;
  g.querySelectorAll('.mt1').forEach(r=>{r.style.display=(f==='all'||f==='exc'||['holding','speculative','watchlist'].includes(f)||r.dataset.st===f)?'':'none'})});
 const e=document.getElementById('mgE');if(e)e.style.display=n?'none':'';const c=document.getElementById('mgC');if(c)c.textContent=n+' names shown'}
function stSel(k){const S=window.STR;if(!S)return;const s=S.sc.find(x=>x.key===k);if(!s)return;
 document.querySelectorAll('.sc').forEach(c=>{const on=c.dataset.k===k;c.classList.toggle('on',on);c.setAttribute('aria-pressed',on?'true':'false')});
 const f=v=>v==null?'—':((v<0?'−':'+')+Math.abs(v*100).toFixed(1)+'%'),p=v=>v==null?'—':(v*100).toFixed(1)+'%',g=s.gap;
 const cl=v=>v==null?'':v>=0?'x-g':v<=-0.04?'x-b':'x-w';
 document.getElementById('stN').textContent=s.label;document.getElementById('stW').textContent=s.note;
 document.getElementById('stV').textContent=f(s.vm);document.getElementById('stV').className=s.sev>=2?'x-b':s.sev===1?'x-w':'';
 document.getElementById('st5').textContent=p(s.d1);document.getElementById('st5').className=cl(g);
 const n5=document.getElementById('st5n');if(n5)n5.textContent=S.blend?' You '+p(s.dn):'';
 document.getElementById('stG').textContent=g==null?'—':((g<0?'−':'+')+Math.abs(g*100).toFixed(1)+' pp');document.getElementById('stG').className=cl(g);
 document.getElementById('stGn').textContent=g==null?'':g>=0?'above the hurdle':'below the hurdle';
 const vb=document.getElementById('stVB');vb.style.width=(Math.min(1,Math.abs(s.vm)/S.scale)*100)+'%';vb.style.background=s.sev>=2?'var(--bad)':s.sev===1?'var(--warn)':'var(--good)';
 const yb=document.getElementById('st5B');yb.style.width=(Math.max(0,Math.min(1,s.d1/S.ymax))*100)+'%';yb.style.background=g>=0?'var(--good)':g<=-0.04?'var(--bad)':'var(--warn)';
 document.getElementById('stX').innerHTML=s.worst.length?s.worst.map(x=>`<span class="chipx">${x.t} <b>${f(x.v)}</b></span>`).join(''):'<span class="mut">no name moves</span>';
 document.getElementById('stCs').innerHTML=s.sleeves.map(x=>`<span class="chipx">${x.k} <b>${f(x.v)}</b></span>`).join('')}
function nwSet(f,btn){window.NWF=f;document.querySelectorAll('#nwF button[data-f]').forEach(x=>x.classList.toggle('on',x===btn));nwApply()}
function nwNoise(btn){window.NWN=!window.NWN;btn.classList.toggle('on',window.NWN);btn.textContent=(window.NWN?'Hide':'Show')+' noise ('+btn.dataset.n+')';nwApply()}
function nwApply(){const f=window.NWF||'all',no=!!window.NWN,q=((document.getElementById('nwQ')||{}).value||'').toLowerCase(),d=+((document.getElementById('nwD')||{}).value||90);
 const cut=new Date(Date.now()-d*864e5).toISOString().slice(0,10);let n=0,hi=0,me=0,ns=0;
 document.querySelectorAll('#nwL .ev').forEach(e=>{const l=e.dataset.l;let ok=(no||l!=='Noise')&&(!e.dataset.d||e.dataset.d>=cut)&&(!q||e.dataset.s.includes(q));
  if(f==='High'||f==='Medium')ok=ok&&l===f;if(f==='held')ok=ok&&e.dataset.h==='1';if(f==='watch')ok=ok&&e.dataset.h==='0';if(f==='official')ok=ok&&e.dataset.o==='1';
  e.style.display=ok?'':'none';if(ok){n++;if(l==='High')hi++;else if(l==='Medium')me++;else ns++}});
 const S=(id,v)=>{const x=document.getElementById(id);if(x)x.textContent=v};S('nwK0',n);S('nwK1',hi);S('nwK2',me);S('nwK3',no?ns+' shown':document.getElementById('nwK3').dataset.n);
 const e=document.getElementById('nwE');if(e)e.style.display=n?'none':''}
function qhSet(f,btn){window.QHF=f;document.querySelectorAll('#qhF button').forEach(x=>x.classList.toggle('on',x===btn));qhApply()}
function qhApply(){const f=window.QHF||'all',q=((document.getElementById('qhQ')||{}).value||'').toLowerCase();let n=0;
 document.querySelectorAll('#qh tbody tr').forEach(r=>{const ok=(f==='all'||r.dataset.k===f)&&(!q||r.dataset.s.includes(q));r.style.display=ok?'':'none';if(ok)n++});
 const c=document.getElementById('qhC');if(c)c.textContent=n+' names'}
onReady(()=>{if(document.getElementById('mgL'))mgApply();if(window.STR)stSel(window.STR.default);if(document.getElementById('nwL'))nwApply();if(document.getElementById('qh'))qhApply()});
"""


def _ui():
    from . import ui
    return ui


def _esc(x) -> str:
    return _ui().esc(x)


def _pc(x, d=1, sign=False):
    return _ui().pc(x, d, sign)


def _fmt_d(d: str | None) -> str:
    """'2027-01-14' -> '14 Jan 2027' (dates always with the year)."""
    try:
        x = dt.date.fromisoformat(str(d)[:10])
        return f"{x.day} {x.strftime('%b')} {x.year}"
    except (TypeError, ValueError):
        return _esc(d or "—")


# ====================================================================== G. Monitors

MON_COL = {"break_signal": "var(--bad)", "watch": "var(--warn)", "on_track": "var(--good)", "neutral": "#6e7e96",
           "not_comparable": "#3d4a5e", "not_measured": "#2a3446"}
MON_LAB = {"break_signal": "Break signal", "watch": "Watch", "on_track": "On track", "neutral": "Neutral",
           "not_comparable": "Not comparable", "not_measured": "Waiting for first reading"}
MON_PILL = {"break_signal": "b", "watch": "w", "on_track": "g"}


def _mval(m: dict) -> str:
    ui = _ui()
    last = m.get("last")
    thr = [x for x in (m.get("sup_v"), m.get("brk_v")) if isinstance(x, (int, float))]
    as_pct = bool(thr) and all(abs(x) <= 1.5 for x in thr) and not all(float(x).is_integer() for x in thr)
    if isinstance(last, (int, float)):
        return ui.pc(last) if as_pct else ui.nm(last, 2)
    return _esc(last) if last not in (None, "") else "—"


def mon_stance(S: dict) -> str:
    c = S["counts"]
    b, w = c.get("break_signal", 0), c.get("watch", 0)
    head = f"<b class='x-b'>{b} break signal{'s' if b != 1 else ''}</b> — confirm at the earnings review." if b else "<b class='x-g'>No break signals.</b>"
    return (f"{head} {w} test{'s' if w != 1 else ''} on watch across {S['exception_names']} name{'s' if S['exception_names'] != 1 else ''}; "
            f"{S['overdue']} overdue. {c.get('not_measured', 0)} tests are waiting for results that are not out yet — dated, not missing.")


def build_monitors(D: dict) -> str:
    ui = _ui()
    from .extras import monitor_summary
    R = ui.READER
    S = monitor_summary()
    c, tot = S["counts"], S["total"] or 1
    body = [phead("Thesis monitors", f"{S['total']} pre-written thesis-break tests · {S['names']} names · as of <b>{_fmt_d(S['as_of'])}</b> · read at each earnings review",
                  mon_stance(S))]
    pct = lambda k: f"{100 * c.get(k, 0) / tot:.0f}% of tests"  # noqa: E731
    body.append("<div class='kstrip k6'>" + "".join(
        f"<div class='card'><div class='l'>{_esc(MON_LAB[k])}</div><div class='v {('x-' + MON_PILL[k]) if (k in MON_PILL and c.get(k) and k != 'on_track') else ''}'>{c.get(k, 0)}</div>"
        f"<div class='s'>{pct(k)}</div></div>" for k in ("break_signal", "watch", "on_track", "neutral", "not_comparable", "not_measured")) + "</div>")
    eq = " + ".join(str(c.get(k, 0)) for k in ("break_signal", "watch", "on_track", "neutral", "not_comparable", "not_measured"))
    bar = "".join(f"<i style='width:{100 * c.get(k, 0) / tot:.2f}%;background:{MON_COL[k]}' title='{_esc(MON_LAB[k])} {c.get(k, 0)}'></i>" for k in MON_COL)
    leg = "".join(f"<span><i style='background:{MON_COL[k]}'></i>{_esc(MON_LAB[k])} {c.get(k, 0)}</span>" for k in MON_COL)
    body.append(f"<div class='card'><h3>Every test counted once</h3><div class='recbar' role='img' aria-label='{S['total']} tests: {eq}'>{bar}</div>"
                f"<div class='leg'>{leg}<span><b style='color:var(--fg)'>Total {S['total']}</b> = {eq}</span></div>"
                f"<div class='small mut' style='margin-top:8px'><b>{S['measured']} of {S['total']}</b> tests have a reading that can be compared "
                f"({_pc(S['measured'] / tot, 0)}). The other {c.get('not_measured', 0) + c.get('not_comparable', 0)} have no comparable reading yet and are grey — "
                f"never counted as passing. <b>{S['unclear']}</b> tests are flagged <i>unclear</i> (period or date read from the text with low certainty); "
                f"that is a flag on top of their status above, not an extra bucket, and an unclear test is never shown as a break."
                + (f" <b class='x-b'>{S['overdue']} overdue</b>: due date passed with no reading." if S["overdue"] else " 0 overdue: no test is past its date without a reading.")
                + "</div></div>")
    # groups
    chips = [("exc", "Break + Watch"), ("watch", "Watch"), ("on_track", "On track"), ("neutral", "Neutral"), ("not_comparable", "Not comparable"),
             ("not_measured", "Waiting"), ("holding", "Holdings"), ("speculative", "Speculative"), ("watchlist", "Watchlist"), ("all", "All")]
    ctr = ("<div class='chipbar' id='mgF'>" + "".join(f"<button class='{'on' if k == 'exc' else ''}' onclick=\"mgSet('{k}',this)\">{_esc(lab)}</button>" for k, lab in chips)
           + "<input id='mgQ' type='search' placeholder='Search ticker or test…' aria-label='Search ticker or test' oninput='mgApply()'><span class='cnt' id='mgC'></span></div>")
    gl = []
    from . import verdict as V
    for g in S["groups"]:
        t = g["ticker"]
        kind_tag = {"holding": "", "speculative": "<span class='pill'>speculative</span>",
                    "watchlist": "<span class='pill'>watchlist · not a holding</span>"}[g["kind"]]
        gate = ""
        if g["kind"] == "watchlist":
            try:
                vv = V.load(t) or {}
                if (vv.get("status") in ("pass", "gate")) and g["exception"]:
                    gate = "<span class='pill b'>gated</span>"
            except Exception:  # noqa: BLE001
                pass
        cc = g["counts"]
        wst = g["worst"]
        npill = cc.get(wst, 0)
        pill = f"<span class='pill {MON_PILL.get(wst, '')}'>{_esc(MON_LAB[wst])}{' ×' + str(npill) if npill > 1 else ''}</span>"
        exc = [m for m in g["tests"] if m["status"] in ("break_signal", "watch")]
        summ = ("; ".join(m["name"] for m in exc[:3]) + (f" + {len(exc) - 3} more" if len(exc) > 3 else "")) if exc else \
            " · ".join(f"{n} {MON_LAB[k].lower()}" for k, n in sorted(cc.items(), key=lambda kv: -kv[1]))
        tests = []
        for m in g["tests"]:
            rule = {"single": "one reading", "consecutive_2": "2 in a row", "level_by_date": "by the date"}.get(m.get("rule"), m.get("rule") or "")
            tests.append(f"<div class='mt1' data-st='{m['status']}'><span>{_esc(m['name'])}{' <span class=pill>unclear</span>' if m.get('unclear') else ''}</span>"
                         f"<span><span class='pill {MON_PILL.get(m['status'], '')}'>{_esc(MON_LAB[m['status']])}</span>"
                         f"{' <span class=pill b>overdue</span>' if m.get('overdue') else ''}</span>"
                         f"<span class='small'>latest <b>{_mval(m)}</b>{(' · ' + _esc(m.get('last_period'))) if m.get('last_period') else ''} · due {_fmt_d(m.get('visible_by')) if m.get('visible_by') else '—'}</span>"
                         f"<span class='why'>Breaks if {_esc(m.get('breaks'))} · supports if {_esc(m.get('supports'))} · {_esc(m.get('period') or '')} · {_esc(rule)} · {_esc(m.get('reason'))}</span></div>")
        sts = " ".join(sorted(cc))
        srch = (t + " " + " ".join(m["name"] for m in g["tests"])).lower()
        gl.append(f"<details class='mg' data-st='{sts}' data-k='{g['kind']}' data-exc='{1 if g['exception'] else 0}' data-s='{_esc(srch)}'{' open' if wst == 'break_signal' else ''}>"
                  f"<summary><a class='tk' href='c/{_esc(t)}.html#thesis' onclick='event.stopPropagation()'>{_esc(t)}</a>{pill}{kind_tag}{gate}"
                  f"<span class='gs'>{_esc(summ)}</span><span class='nx'>next check · {_fmt_d(g['next']) if g['next'] else 'at results'}</span></summary>"
                  f"<div class='mtests'>{''.join(tests)}</div></details>")
    body.append(f"<div class='card'><h3>Exceptions first, grouped by name</h3>{ctr}<div id='mgL'>{''.join(gl)}</div>"
                "<div class='empty' id='mgE' style='display:none'>No names match. With the default filter this means: no break or watch tests — nothing to act on.</div>"
                "<div class='small mut'>Default view = Break + Watch. Open a name for each test's lines, latest reading and due date. "
                "Red = break signal (confirm at the earnings review), amber = watch, green = measured and passing, grey = no verdict yet.</div></div>")
    # due timeline
    today = dt.date.today()
    tl = []
    for x in S["due"][:18]:
        d = (dt.date.fromisoformat(x["date"][:10]) - today).days
        cls = "b" if d < 0 and x["n_wait"] else ("w" if x["exception"] else "")
        tl.append({"date": _fmt_d(x["date"]), "cls": cls, "title": f"<a href='c/{_esc(x['ticker'])}.html#thesis'>{_esc(x['ticker'])}</a>",
                   "sub": (f"{x['n_watch']} on watch · " if x["n_watch"] else "") + f"{x['n_wait']} waiting for this reading",
                   "tag": (f"in {d} days" if d >= 0 else "past") + f" · {_esc(x['from'])}"})
    body.append(f"<div class='sgrid2'><div class='card'><h3>Due next — checks by date</h3>{timeline(tl)}"
                "<div class='small mut'>From the earnings calendar (third-party dates, verify on IR pages); names without a date use their earliest test due date.</div></div>"
                f"<div class='card'><h3>How to read</h3><div class='small'>{ui.MON_HELP}</div></div></div>")
    unc = [m for g in S["groups"] for m in g["tests"] if m.get("unclear")]
    if unc:
        hint = "" if R else " The monitor agent fixes them at the next earnings review (or edit the <code>test:</code> line in monitors.yaml)."
        body.append(f"<details class='adv'><summary>Unclear tests ({len(unc)})</summary><div class='small mut'>The period type or test date could not be read reliably "
                    f"from the test's text. They are never shown as a break.{hint}</div>"
                    "<div class='tw'><table class='sort'><thead><tr><th>Ticker</th><th>Test</th><th>Status</th><th>What is unclear</th></tr></thead><tbody>"
                    + "".join(f"<tr><td>{_esc(m['ticker'])}</td><td>{_esc(m['name'])}</td><td class='small'>{_esc(MON_LAB[m['status']])}</td><td class='small mut'>{_esc(m['unclear'])}</td></tr>" for m in unc)
                    + "</tbody></table></div></details>")
    return ui.page("Monitors", "".join(body), "monitors.html")


def monitors_export() -> dict:
    """monitors.json for the Muse export: the reconciled counts, groups (tests trimmed) and the due list."""
    from .extras import monitor_summary
    S = monitor_summary()
    keep = ("name", "status", "label", "breaks", "supports", "last", "last_period", "visible_by", "period", "rule", "unclear", "overdue", "reason")
    return {**{k: S[k] for k in ("as_of", "total", "counts", "sum_ok", "unclear", "overdue", "measured", "names", "exception_names", "due")},
            "groups": [{**{k: g[k] for k in ("ticker", "kind", "weight", "next", "counts", "worst", "exception", "overdue")},
                        "tests": [{k: m.get(k) for k in keep} for m in g["tests"]]} for g in S["groups"]]}


# ====================================================================== H. Stress

SEV_CUTS = (-0.05, -0.15, -0.25)      # value move: mild > −5% ≥ moderate > −15% ≥ severe > −25% ≥ worst


def _sev(vm: float | None) -> int:
    if vm is None:
        return 0
    return 0 if vm > SEV_CUTS[0] else 1 if vm > SEV_CUTS[1] else 2 if vm > SEV_CUTS[2] else 3


def _med(xs: list[float]) -> float:
    xs = sorted(xs)
    if not xs:
        return 0.0
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


def stress_records(S: dict, hurdle: float) -> list[dict]:
    """One record per scenario (the single source for stance, KPIs, cards, bars, matrix and chips)."""
    out = []
    for k, sc in S["scenarios"].items():
        vm, d0, d1 = sc.get("value_move"), sc.get("d5_0"), sc.get("d5_1")
        worst = sorted([x for x in sc["rows"] if x.get("value_move") not in (None, 0.0) and not x.get("skipped")], key=lambda x: x["value_move"])[:5]
        bs = sc.get("by_sleeve") or {}
        b0, b1 = sc.get("b5_0"), sc.get("b5_1")
        out.append({"key": k, "label": sc["label"], "note": sc["note"], "vm": vm, "d0": d0, "d1": d1,
                    "b0": b0, "b1": b1, "bgap": (b1 - hurdle) if b1 is not None else None,
                    "floored": [x["ticker"] for x in sc["rows"] if x.get("b_floored")],
                    "gap": (d1 - hurdle) if d1 is not None else None, "sev": _sev(vm), "cov": sc.get("covered_weight"),
                    "worst": [{"t": x["ticker"], "v": x["value_move"]} for x in worst],
                    "sleeves": [{"k": s_, "v": (bs.get(s_) or {}).get("value_move")} for s_ in ("core", "satellite") if bs.get(s_)],
                    "overrides": sc.get("overrides"), "run_at": sc.get("run_at")})
    return out


def _stress_stale(date: str) -> str | None:
    """The stress run is stale when the holdings snapshot or a latest unified run is newer than it."""
    try:
        from .holdings_io import load
        h = load(drift=False)
        snap = str(h.get("as_of"))[:10]
        newest = max((p.name[:10] for p in root().glob("companies/*/runs/*_unified*")), default="")
        late = [x for x, lab in ((snap, "holdings snapshot"), (newest, "latest model run")) if x and x > date]
        if late:
            return f"Run {date} is older than the {' and '.join(lab for x, lab in ((snap, 'holdings snapshot'), (newest, 'latest model run')) if x and x > date)}: rerun stress."
    except Exception:  # noqa: BLE001
        return None
    return None


def build_stress(D: dict) -> str:
    ui = _ui()
    from .analytics import reconcile, thresholds
    R = ui.READER
    p = root() / "portfolio" / "stress.json"
    if not p.exists():
        return ui.page("Stress", "<h1>Portfolio stress</h1><div class='card'>Not computed yet" + ("" if R else ": <code>uv run expanse pstress</code>") + ".</div>", "stress.html")
    S = json.loads(p.read_text())
    th = thresholds()
    hz = th["hurdle"]
    recs = stress_records(S, hz)
    held = [r for r in D["rows"] if r["held"]]
    RC = reconcile(held)
    base_n = next((x["d0"] for x in recs if x["d0"] is not None), None)
    base_b = next((x["b0"] for x in recs if x.get("b0") is not None), None)
    has_b = base_b is not None
    if not has_b:
        base_b = RC.get("blend_5y")
    G = (lambda x: x["bgap"]) if has_b else (lambda x: x["gap"])  # noqa: E731   the verdict is on the decision number
    D1 = (lambda x: x["b1"]) if has_b else (lambda x: x["d1"])  # noqa: E731
    below = [x for x in recs if G(x) is not None and G(x) < 0]
    worst = min(recs, key=lambda x: x["vm"] if x["vm"] is not None else 0)
    by_vm = sorted(recs, key=lambda x: x["vm"] if x["vm"] is not None else 0)
    single = [x for x in by_vm if x["key"] != "combined"][:2]
    stale = _stress_stale(S["date"])
    basis = "decision blend" if has_b else "your model"
    stance = (f"<b>{'Survives, thinner' if (D1(worst) or 0) > 0 else 'Breaks'}.</b> Worst case ({_esc(worst['label'].split(' (')[0])}): value "
              f"{_pc(worst['vm'], 1, True)}; 5y {_pc(D1(worst))} a year on the {basis}" + (f" ({_pc(worst['d1'])} on your model)" if has_b else "")
              + (f". The unstressed blend ({_pc(base_b)}) is already below the {_pc(hz, 0)} hurdle, so every scenario ends below it; "
                 f"the blend loses {_pc(min(x['b0'] - x['b1'] for x in recs if x.get('b1') is not None))}–{_pc(max(x['b0'] - x['b1'] for x in recs if x.get('b1') is not None))} a year"
                 if has_b and base_b is not None and base_b < hz else f". {len(below)} of {len(recs)} scenarios fall below the {_pc(hz, 0)} hurdle on the {basis}")
              + "; the largest single shocks are " + " and ".join(f"{_esc(x['label'].split(' (')[0].lower())} ({_pc(x['vm'], 1, True)})" for x in single) + ".")
    body = [phead("Portfolio stress", f"Core + satellite ({_pc(recs[0]['cov'], 0)} of the portfolio) · {len(recs)} scenarios · run <b>{_fmt_d(S['date'])}</b> · weights fixed · "
                  "speculative names use their scenario model", stance)]
    if stale:
        body.append(f"<div class='warnbox'><b>Stale:</b> {_esc(stale)}</div>")
    body.append("<div class='kstrip k5'>" + "".join(
        f"<div class='card'><div class='l'>{lab}</div><div class='v {cls}'>{v}</div><div class='s'>{sub}</div></div>" for lab, v, cls, sub in (
            ("Base 5y · decision blend", _pc(base_b), "x-w" if (base_b or 0) < hz else "", "unstressed · You 40 / CIO 40 / Engine 20 per name" if has_b else "unstressed · stressed blend not in this run"),
            ("Base 5y · your model", _pc(base_n), "", "unstressed, for comparison"),
            (("Typical cost · blend", f"{_med([(x['b1'] - x['b0']) * 100 for x in recs if x.get('b1') is not None]):+.1f} <small>pts</small>", "",
              f"median 5y change across scenarios · {len(below)} of {len(recs)} end below {_pc(hz, 0)}") if has_b else
             ("Below the hurdle", f"{len(below)} <small>of {len(recs)}</small>", "x-w" if below else "", f"on your model · hurdle {_pc(hz, 0)}")),
            ("Worst case · blend" if has_b else "Worst case", _pc(D1(worst)), "x-b" if (D1(worst) or 0) < hz - 0.04 else "x-w",
             f"{_esc(worst['label'].split(' (')[0])} · 5y a year" + (f" · You {_pc(worst['d1'])}" if has_b else "")),
            ("Worst value move", _pc(worst["vm"], 1, True), "x-b" if worst["sev"] >= 2 else "x-w" if worst["sev"] else "", "your model, core + satellite"),
        )) + "</div>")
    if has_b:
        body.append("<div class='small mut' style='margin:0 0 12px'><b>Two numbers per scenario.</b> The <b>stressed blend</b> is the decision number: each "
                    "scenario is run on your model, the CIO view and the independent engine, and each name's three stressed returns are blended with its "
                    "decision-blend weights (half weight for a low-confidence view; exclusions applied). <b>your model</b> is shown beside it; value moves are on "
                    "your model.</div>")
    else:
        body.append("<div class='warnbox'><b>Read the base correctly:</b> stressed 5-year figures are on <b>your model</b>; this run has no stressed blend "
                    "(rerun stress).</div>")
    # cards + detail
    def card(x: dict) -> str:
        g = G(x) or 0
        sub = "value · 5y " + _pc(D1(x)) + ((" blend · " + _pc(x["d1"]) + " You") if has_b else "")
        pill = "g" if g >= 0 else "b" if g <= -0.04 else "w"
        vs = ("x-b" if x["sev"] >= 2 else "x-w" if x["sev"] else "")
        extra = (f" <span class='pill'>{(x['b1'] - x['b0']) * 100:+.1f} pts vs base</span>" if has_b and x.get("b1") is not None else "")
        return (f"<button class='sc' data-k='{_esc(x['key'])}' aria-pressed='false' onclick=\"stSel('{_esc(x['key'])}')\">"
                f"<div class='sn'>{_esc(x['label'].split(' (')[0])}</div><div class='sv {vs}'>{_pc(x['vm'], 1, True)}</div>"
                f"<div class='s5'>{sub}</div><span class='pill {pill}'>{'above' if g >= 0 else 'below'} hurdle {g * 100:+.1f} pp</span>{extra}</button>")
    cards = "".join(card(x) for x in by_vm)
    scale = max(0.05, -min((x["vm"] or 0) for x in recs))
    scale = (int(scale * 20) + 1) / 20                    # round the worst move down to the next −5%
    ymax = max(0.20, (int(max((base_n or 0), (base_b or 0), max((x["d1"] or 0) for x in recs)) * 20) + 1) / 20)
    body.append(f"<div class='card'><h3>Pick a scenario</h3><div class='scgrid'>{cards}</div>"
                f"<div class='small mut' style='margin-top:8px'>Sorted worst first. Value move on your model; the pill and the first 5y are on the {basis}. Colour marks exceptions: amber = moderate or below the hurdle, red = severe.</div></div>")
    ax = lambda n: "".join(f"<span>{'−' if v else ''}{v}%</span>" for v in [round(scale * 100 * i / n) for i in range(n + 1)])  # noqa: E731
    yx = "".join(f"<span>{round(ymax * 100 * i / 4)}%</span>" for i in range(5))
    body.append("<div class='card' aria-live='polite'><h3>Scenario detail</h3><div class='sdet'><div>"
                "<h2 id='stN' style='margin:2px 0 4px'></h2><div class='small mut' id='stW'></div>"
                "<div class='sk3'><div><span>Value move · You</span><b id='stV'></b></div><div><span>Stressed 5y · " + ("blend" if has_b else "You") + "</span><b id='st5'></b>"
                "<small class='mut' id='st5n'></small></div><div><span>Vs the hurdle</span><b id='stG'></b><small class='mut' id='stGn'></small></div></div>"
                "<div class='small'><b>By sleeve:</b> <span id='stCs'></span></div></div><div>"
                f"<div class='small mut'>Value move · shared scale 0 to −{round(scale * 100)}%</div><div class='mk'><i id='stVB'></i></div><div class='ax'>{ax(4)}</div>"
                f"<div class='small mut' style='margin-top:16px'>5-year return on the {basis} vs the hurdle and its base</div>"
                f"<div class='mk'><i id='st5B'></i><em style='left:{100 * hz / ymax:.1f}%'><span>hurdle {_pc(hz, 0)}</span></em>"
                f"<em style='left:{100 * max(0, base_b or 0) / ymax:.1f}%;background:var(--acc)'><span style='color:var(--acc)'>base {_pc(base_b)}</span></em></div><div class='ax'>{yx}</div>"
                "<div class='small mut' style='margin-top:14px'>Most exposed names (value move)</div><div id='stX' style='margin-top:4px'></div></div></div></div>")
    # shared-scale bars
    vb = "".join(f"<div class='vrow'><span><b>{_esc(x['label'].split(' (')[0])}</b></span><div class='vtr'><i style='width:{100 * min(1, abs(x['vm'] or 0) / scale):.1f}%;"
                 f"background:{['var(--good)', 'var(--warn)', 'var(--bad)', 'var(--bad)'][x['sev']]}'></i></div>"
                 f"<span class='vnum'><b>{_pc(x['vm'], 1, True)}</b> · 5y {_pc(D1(x))}</span></div>" for x in by_vm)
    body.append(f"<div class='card'><h3>Value move by scenario · one shared scale</h3>{vb}<div class='ax' style='margin:4px 162px 0 182px'>{ax(4)}</div>"
                "<div class='small mut' style='margin-top:6px'>Same 0 to −" + f"{round(scale * 100)}% scale for every bar, worst first.</div></div>")
    # severity matrix
    def cv(x, g=None):
        g = G(x) if g is None else g
        return "c0" if (g or 0) >= 0 else "c2"
    mrows = "".join(f"<tr><td class='rh' onclick=\"stSel('{_esc(x['key'])}');document.getElementById('stN').scrollIntoView({{behavior:'smooth',block:'center'}})\">{_esc(x['label'].split(' (')[0])}</td>"
                    f"<td class='c{x['sev']}'>{_pc(x['vm'], 1, True)} value</td>"
                    + "".join(f"<td class='c{_sev(s_['v'])}'>{_pc(s_['v'], 1, True) if s_['v'] else '0.0% (not hit)'}</td>" for s_ in x["sleeves"])
                    + (f"<td class='{cv(x)}'>{_pc(x['b1'])} a year</td>" if has_b else "")
                    + f"<td class='{cv(x, x['gap'])}'>{_pc(x['d1'])} a year</td><td class='{cv(x)}'>{(G(x) or 0) * 100:+.1f} pp</td>"
                    f"<td class='{cv(x)}'>{'Above hurdle' if (G(x) or 0) >= 0 else 'Below hurdle'}</td></tr>" for x in by_vm)
    body.append("<div class='card'><h3>Severity matrix</h3><div class='tw'><table class='sev'><thead><tr><th>Scenario</th><th>Value move</th><th>Core</th><th>Satellite</th>"
                + ("<th>Stressed 5y · blend</th>" if has_b else "") + f"<th>Stressed 5y · You</th><th>Gap to {_pc(hz, 0)}{' · blend' if has_b else ''}</th><th>Verdict</th></tr></thead><tbody>{mrows}</tbody></table></div>"
                "<div class='leg' style='margin-top:6px'><span><i style='background:color-mix(in srgb,var(--good) 30%,transparent)'></i>mild (&gt; −5%) / above hurdle</span>"
                "<span><i style='background:color-mix(in srgb,var(--warn) 35%,transparent)'></i>moderate (−5 to −15%)</span>"
                "<span><i style='background:color-mix(in srgb,var(--bad) 35%,transparent)'></i>severe (−15 to −25%) / below hurdle</span>"
                "<span><i style='background:color-mix(in srgb,var(--bad) 60%,transparent)'></i>worst (≤ −25%)</span><span>Click a scenario to load it above.</span></div></div>")
    # assumptions + per-name (folded)
    def ovs(x):
        o = x.get("overrides") or {}
        if "merged" in o:
            return "merged: " + ", ".join(o["merged"]) + f"; USD {o.get('fx_after', 0):+.0%} after the run"
        if "overrides" in o:
            return ", ".join(o["overrides"]) or "—"
        if "fx" in o:
            return f"USD {o['fx']:+.0%} on the North-America revenue share × 0.95"
        return "AI exposure tiers (growth / margin, phased in)" if o else "—"
    note = (lambda s_: s_.replace("portfolio/ai_exposure.yaml", "the AI exposure list")) if R else (lambda s_: s_)
    body.append("<details class='adv'><summary>Assumptions: what each scenario shocks</summary><ul class='small'>"
                + "".join(f"<li><b>{_esc(x['label'])}</b> — {_esc(note(x['note']))}<br><span class='mut'>Exact inputs: <code>{_esc(note(ovs(x)))}</code></span></li>" for x in recs)
                + f"</ul><div class='small mut'>Each scenario reruns the unified models in memory; nothing is written. Value move = change in the weighted model value; "
                "5y = your unified 5y return at today's price. Sensitivities, not forecasts.</div></details>")
    body.append(f"<details class='adv'><summary>Value move by name, every scenario</summary>{ui.build_stress_old(D, parts_only=True)}</details>")
    if not R:
        body.append(ui.action_bar([("stress",)], "Update"))
    fl = sorted({t for x in recs for t in x.get("floored") or []})
    if fl:
        body.append(f"<div class='small mut'>Floored: in at least one scenario the stressed value of {_esc(', '.join(fl))} on a view is zero or negative; "
                    "that view's 5y is counted as −100% in the blend.</div>")
    data = {"default": worst["key"], "scale": scale, "ymax": ymax, "blend": has_b,
            "sc": [{**{k: x[k] for k in ("key", "label", "note", "vm", "sev", "worst", "sleeves")},
                    "d1": D1(x), "gap": G(x), "dn": x["d1"]} for x in recs]}
    if R:
        for x in data["sc"]:
            x["note"] = note(x["note"])
    body.append("<script>window.STR=" + json.dumps(data).replace("</", "<\\/") + ";</script>")
    return ui.page("Stress", "".join(body), "stress.html")


def stress_export() -> dict:
    from .analytics import thresholds
    p = root() / "portfolio" / "stress.json"
    if not p.exists():
        return {"note": "not computed"}
    S = json.loads(p.read_text())
    recs = stress_records(S, thresholds()["hurdle"])
    return {"date": S["date"], "basis": "core + satellite, weights fixed; b0/b1 = decision blend (each scenario on You, CIO view and engine, "
                                        "blended per name with its decision weights); d0/d1 and value moves = your model",
            "stale": _stress_stale(S["date"]), "scenarios": recs,
            "rows": {k: sc["rows"] for k, sc in S["scenarios"].items()}}


# ====================================================================== I. News

SRC_BADGE = {"filing": "SEC filing", "release": "Company release"}


def _src_badge(x: dict) -> str:
    from .news import NOISE_SOURCES, WIRES
    k = x.get("kind")
    if k in SRC_BADGE:
        return SRC_BADGE[k]
    s = x.get("source") or "headline"
    if x.get("event") == "Analyst rating":
        return f"Analyst · {s}"
    return f"News wire · {s}" if s in WIRES else (f"Aggregator · {s}" if s in NOISE_SOURCES or s in ("Yahoo Finance", "Yahoo Finance Video") else f"Headline · {s}")


def news_events() -> tuple[list[dict], dict, dict]:
    """(events, raw counts, freshness) from the cached feed with the labelling policy applied (no fetch)."""
    from collections import Counter

    from .news import POLICY_VERSION, events, freshness, load, relabel
    d = load()
    raw = d.get("items") or []
    items = raw if d.get("policy") == POLICY_VERSION else relabel(raw)
    sig = events([x for x in items if x["level"] != "Noise"])          # signal and noise are grouped separately: a noise
    noise = events([x for x in items if x["level"] == "Noise"])        # item never becomes the primary of a High event
    return sig + noise, {"raw": len(raw), **Counter(x["level"] for x in items)}, freshness(d)


def build_news(D: dict) -> str:
    ui = _ui()
    R = ui.READER
    ev, C, F = news_events()
    sleeves = {r["ticker"]: r.get("sleeve") for r in D["rows"] if r["held"]}
    if R:
        ev = [x for x in ev if x["level"] != "Noise"]
    nN = sum(1 for x in ev if x["level"] == "Noise")
    when = (F.get("last_success") or "").replace("T", " ")[:16]
    if F["stale"]:
        age = f"{F['age_days']} day{'s' if F.get('age_days') != 1 else ''}" if F.get("age_days") is not None else "never fetched"
        fresh = (f"<div class='badbox' role='alert'><b class='x-b' style='font-size:18px'>Stale · {age}</b> &nbsp;Last successful update <b>{_esc(when or '—')}</b>. "
                 f"Nothing after that is in this feed: results, filings and releases since then are <b>missing, not absent</b>. Do not read silence as no news."
                 + (f" <span class='mut'>Last attempt {_esc((F.get('last_attempt') or '').replace('T', ' ')[:16])}: {_esc(F.get('error'))}.</span>" if F.get("error") and not R else "")
                 + "</div>")
    else:
        fresh = f"<div class='small mut' style='margin:0 0 10px'>Feed fresh · last updated <b>{_esc(when)}</b>.</div>"
    stance = "<b>Fewer, truer items.</b> High means the business changed (results, guidance, a material agreement, a deal, a regulator, a CEO / CFO change) — not that a headline appeared."
    body = [phead("News", f"Holdings + watchlist · grouped by event, duplicates folded · {C['raw']} raw items", stance), fresh]
    hi_n = sum(1 for x in ev if x["level"] == "High")
    me_n = sum(1 for x in ev if x["level"] == "Medium")
    body.append("<div class='kstrip k5'>"
                f"<div class='card'><div class='l'>Showing now</div><div class='v' id='nwK0'>{hi_n + me_n}</div><div class='s'>events after filters</div></div>"
                f"<div class='card'><div class='l'>High</div><div class='v x-b' id='nwK1'>{hi_n}</div><div class='s'>events on screen</div></div>"
                f"<div class='card'><div class='l'>Medium</div><div class='v x-w' id='nwK2'>{me_n}</div><div class='s'>events on screen</div></div>"
                + ("" if R else f"<div class='card'><div class='l'>Noise hidden</div><div class='v' id='nwK3' data-n='{C.get('Noise', 0)} items'>{C.get('Noise', 0)} items</div><div class='s'>commentary, lists, opinion</div></div>")
                + f"<div class='card'><div class='l'>Raw feed</div><div class='v'>{C['raw']}</div><div class='s'>{C.get('High', 0)} High · {C.get('Medium', 0)} Medium · {C.get('Noise', 0)} noise (items)</div></div></div>")
    chips = [("all", "All signal"), ("High", "High"), ("Medium", "Medium"), ("held", "Held"), ("watch", "Watchlist"), ("official", "SEC / company")]
    ctr = ("<div class='chipbar' id='nwF'>" + "".join(f"<button data-f='{k}' class='{'on' if k == 'all' else ''}' onclick=\"nwSet('{k}',this)\">{lab}</button>" for k, lab in chips)
           + ("" if R else f"<button data-n='{nN}' onclick='nwNoise(this)'>Show noise ({nN})</button>")
           + "<select id='nwD' onchange='nwApply()' aria-label='Period'><option value='7'>last 7 days</option><option value='30'>last 30 days</option><option value='90' selected>last 90 days</option></select>"
           "<input id='nwQ' type='search' placeholder='Search ticker or event…' aria-label='Search ticker or event' oninput='nwApply()'></div>")
    cards = []
    for x in ev:
        t = x["ticker"]
        scope = (f"Held · {sleeves.get(t)}" if x.get("held") else "Watchlist")
        title = f"<a href='{_esc(x['url'])}' target='_blank' rel='noopener'>{_esc(x['title'])}</a>" if x.get("url") else _esc(x["title"])
        dups = ""
        if x.get("dups"):
            dups = ("<details><summary>" + f"{x['n_items']} items → 1 event</summary><ul>"
                    + "".join(f"<li>{_esc(y.get('date'))} · {_esc(_src_badge(y))} · {_esc((y.get('title') or '')[:110])}</li>" for y in x["dups"]) + "</ul></details>")
        exp = ""
        if not R and x["level"] == "High":
            note = (x["title"][:180]).replace("'", " ").replace('"', " ").replace("\\", " ")
            exp = (f" <button class='srvonly small' onclick=\"act('agent_news',{{ticker:'{_esc(t)}',note:'{_esc(note)} ({_esc(x.get('source'))} {_esc(x.get('date'))})'}})\" "
                   "title='an agent writes what this means for the thesis (minutes, model credits)'>Explain</button>")
        why = x.get("rule") or ""
        lead = {"High": "Why High", "Medium": "Why Medium", "Noise": "Noise"}[x["level"]]
        srch = f"{t} {x.get('name') or ''} {x.get('event') or ''} {x.get('title') or ''}".lower()
        cards.append(f"<article class='ev {x['level']}' data-l='{x['level']}' data-h='{1 if x.get('held') else 0}' data-o='{1 if x.get('kind') in ('filing', 'release') else 0}' "
                     f"data-d='{_esc(x.get('date'))}' data-s='{_esc(srch)}'><div class='er'><a class='tk' href='c/{_esc(t)}.html'>{_esc(t)}</a><span class='et'>{title}</span>"
                     f"<span class='small mut'>{_fmt_d(x.get('date'))}</span></div>"
                     + (f"<div class='wh'><b>{lead}:</b> {_esc(why)}.</div>" if why else "")
                     + f"<div class='bd'><span class='pill {'b' if x['level'] == 'High' else 'w' if x['level'] == 'Medium' else ''}'>{x['level']}</span>"
                     f"<span class='pill'>{_esc(x.get('event') or 'headline')}</span><span class='pill {'g' if x.get('held') else ''}'>{_esc(scope)}</span>"
                     f"<span class='pill k'>{_esc(_src_badge(x))}</span>{exp}</div>{dups}</article>")
    body.append(f"<div class='card'>{ctr}<div id='nwL'>{''.join(cards)}</div><div class='empty' id='nwE' style='display:none'>No events match. Clear the search or choose All signal.</div></div>")
    rules = ("<ul class='small'><li><b>High</b> = the business changed: results, guidance, a material agreement, a deal actually announced, a regulator with P&amp;L "
             "scope, a CEO / CFO / chair change, a late filing, or an official item that touches a thesis test.</li>"
             "<li><b>Analyst ratings and price targets: never High</b>, never M&amp;A.</li><li><b>Aggregators and commentary: never High</b>; they can corroborate, not originate.</li>"
             "<li><b>Official source first:</b> SEC filing for US filers, the company release elsewhere. Non-US names get no SEC lookup.</li>"
             "<li><b>One event, one card:</b> items of the same name and event type within ±3 days fold under the primary source.</li>"
             "<li><b>Wrong-company headlines are dropped</b> (the headline must name the company).</li></ul>")
    body.append(f"<div class='sgrid2'><div class='card'><h3>Labelling rules</h3>{rules}</div>"
                "<div class='card'><h3>How fresh</h3><div class='small'>The feed is fetched on demand (and before each Navigator publish), never pushed: no digest, no alerts. "
                "Older than 48 hours = stale, shown in red at the top. A failed refresh keeps the last good feed and the banner.</div>"
                + ("" if R else "<div style='margin-top:8px'>" + ui.action_bar([("news",)], "Update") + "</div>") + "</div></div>")
    return ui.page("News", "".join(body), "news.html")


def news_export() -> dict:
    ev, C, F = news_events()
    keep = ("ticker", "name", "date", "level", "event", "rule", "kind", "source", "title", "url", "held", "n_items", "thesis")
    return {"freshness": F, "counts_items": C, "events": [{k: x.get(k) for k in keep} for x in ev if x["level"] != "Noise"],
            "note": "High / Medium events after the labelling policy (news.policy) and grouping (news.events); noise left out."}


# ====================================================================== J. Quality

def results_dates() -> dict[str, str]:
    """Latest *reported* results date per name: official Results filings / releases in the news cache, plus past entries
    in the earnings calendar. Used for the stale-score rule (a score that predates the latest results)."""
    out: dict[str, str] = {}
    today = str(dt.date.today())
    try:
        from .news import load
        for x in load().get("items") or []:
            if x.get("kind") in ("filing", "release") and "Results" in (x.get("event") or "") and x.get("date"):
                out[x["ticker"]] = max(out.get(x["ticker"], ""), x["date"])
    except Exception:  # noqa: BLE001
        pass
    p = root() / "research" / "calendar.json"
    if p.exists():
        for t, x in (json.loads(p.read_text()).get("names") or {}).items():
            for e in x.get("earnings") or []:
                if e[:10] < today:
                    out[t] = max(out.get(t, ""), e[:10])
    return out


def weakest_all(q: dict) -> tuple[list[str], float | None]:
    from .ui import FACTORS
    fs = q.get("factors") or {}
    xs = {f: float((fs.get(f) or {}).get("score")) for f in FACTORS if (fs.get(f) or {}).get("score") is not None}
    if not xs:
        return [], None
    lo = min(xs.values())
    return [f for f in FACTORS if xs.get(f) == lo], lo


def label_nudge(pts: list[tuple[float, float, str]], dx: float = 46, step: float = 12) -> list[float]:
    """Greedy vertical nudge so labels near the same x do not overlap: returns the label y per point (same order)."""
    placed: list[tuple[float, float]] = []
    out = [0.0] * len(pts)
    for i in sorted(range(len(pts)), key=lambda i: pts[i][1]):
        x, y, _ = pts[i]
        ly = y - 7
        moved = True
        while moved:
            moved = False
            for px, py in placed:
                if abs(px - x) < dx and abs(py - ly) < step:
                    ly = py + step
                    moved = True
        placed.append((x, ly))
        out[i] = ly
    return out


def q_scatter(pts: list[dict], hx: float = 80, hy: float = 0.15, w: int = 880, h: int = 440) -> str:
    """Quality (x) vs decision-blend 5y (y). pts: {t, q, r, kind, gated}. Gated names are never buy-zone green."""
    ui = _ui()
    if not pts:
        return ""
    L, Rm, T_, B = 50, 16, 22, 40
    x0, x1 = min(50, min(p["q"] for p in pts) - 2), 92
    y0 = min(-0.05, min(p["r"] for p in pts) - 0.02)
    y1 = max(0.32, max(p["r"] for p in pts) + 0.02)
    X = lambda v: L + (v - x0) / (x1 - x0) * (w - L - Rm)  # noqa: E731
    Y = lambda v: T_ + (y1 - v) / (y1 - y0) * (h - T_ - B)  # noqa: E731
    g = [f"<rect x='{X(hx):.1f}' y='{T_}' width='{X(x1) - X(hx):.1f}' height='{Y(hy) - T_:.1f}' fill='var(--good)' opacity='.07'/>",
         f"<line x1='{X(hx):.1f}' x2='{X(hx):.1f}' y1='{T_}' y2='{h - B}' stroke='var(--mut)' stroke-dasharray='4 4'/>",
         f"<line x1='{L}' x2='{w - Rm}' y1='{Y(hy):.1f}' y2='{Y(hy):.1f}' stroke='var(--mut)' stroke-dasharray='4 4'/>"]
    v = -0.1
    while v <= y1:
        if v >= y0:
            g.append(f"<line x1='{L}' x2='{w - Rm}' y1='{Y(v):.1f}' y2='{Y(v):.1f}' stroke='var(--line)' opacity='.5'/>"
                     f"<text x='{L - 6}' y='{Y(v) + 4:.1f}' text-anchor='end' font-size='11' fill='var(--mut)'>{v:.0%}</text>")
        v = round(v + 0.1, 2)
    for xv in range(int(x0 // 10 * 10 + 10), int(x1) + 1, 10):
        g.append(f"<text x='{X(xv):.1f}' y='{h - B + 16}' text-anchor='middle' font-size='11' fill='var(--mut)'>{xv}</text>")
    for s_, x, y, a in (("Great business, good price", X(x1) - 6, T_ + 14, "end"), ("Great business, wrong price", X(x1) - 6, h - B - 8, "end"),
                        ("Return, weaker business", L + 6, T_ + 14, "start"), ("Neither", L + 6, h - B - 8, "start")):
        g.append(f"<text x='{x:.1f}' y='{y:.1f}' text-anchor='{a}' font-size='11' fill='var(--mut)' font-weight='600'>{_esc(s_)}</text>")
    xy = [(X(p["q"]), Y(max(y0, min(y1, p["r"]))), p["t"]) for p in pts]
    ly = label_nudge(xy)
    for p, (cx, cy, _), lyy in zip(pts, xy, ly):
        col = "var(--warn)" if p.get("gated") else ("var(--acc)" if p["kind"] == "holding" else "var(--cio)")
        fill = col if p["kind"] == "holding" or p.get("gated") else "none"
        lead = f"<line x1='{cx:.1f}' y1='{cy:.1f}' x2='{cx + 6:.1f}' y2='{lyy - 3:.1f}' stroke='var(--line)'/>" if abs(lyy - (cy - 7)) > 9 else ""
        g.append(f"<g><title>{_esc(p['t'])}: Q {p['q']:.0f}, blended 5y {p['r'] * 100:.1f}%{' · gated, not buyable' if p.get('gated') else ''}</title>"
                 f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='5' fill='{fill}' stroke='{col}' stroke-width='1.6'/>{lead}"
                 f"<text x='{cx + 7:.1f}' y='{lyy:.1f}' font-size='10.5' fill='var(--fg)'>{_esc(p['t'])}{' ⛔' if p.get('gated') else ''}</text></g>")
    g.append(f"<text x='{(L + w - Rm) / 2:.0f}' y='{h - 6}' text-anchor='middle' font-size='11' fill='var(--mut)'>Quality (business, 0–100)</text>")
    g.append(f"<text x='12' y='{(T_ + h - B) / 2:.0f}' text-anchor='middle' font-size='11' fill='var(--mut)' transform='rotate(-90 12 {(T_ + h - B) / 2:.0f})'>Blended 5y return a year (price)</text>")
    ui  # noqa: B018
    return f"<svg class='qscatter' viewBox='0 0 {w} {h}' width='100%' role='img' aria-label='Quality versus blended expected return'>{''.join(g)}</svg>"


def build_quality(D: dict) -> str:
    ui = _ui()
    from .ui import FACTOR_LABEL, FACTORS
    from .ui_verdict import tip
    from . import verdict as V
    R = ui.READER
    rows = [(r, ui.quality_doc(r["ticker"])) for r in D["rows"]]
    rows = [(r, q) for r, q in rows if q and r["views"].get("q") is not None]
    rd = results_dates()
    hold = [x for x in rows if x[0]["held"]]
    avgs = {}
    for sl in ("core", "satellite", "speculative"):
        xs = [r for r, _ in hold if r.get("sleeve") == sl]
        w = sum(float(r.get("weight") or 0) for r in xs)
        if w:
            avgs[sl] = sum(r["views"]["q"] * float(r.get("weight") or 0) for r in xs) / w
    top = max(rows, key=lambda x: x[0]["views"]["q"])[0]
    dates = sorted(str(q.get("as_of")) for _, q in rows if q.get("as_of"))
    kind = lambda r: ("speculative" if r.get("sleeve") == "speculative" else "holding") if r["held"] else ("speculative" if r.get("sleeve") == "speculative" else "watchlist")  # noqa: E731
    stale = {r["ticker"]: rd[r["ticker"]] for r, q in rows if rd.get(r["ticker"]) and rd[r["ticker"]] > str(q.get("as_of"))}
    body = [phead("Quality", f"Business quality, not price · {len(rows)} scored names · scores {_fmt_d(dates[0]) if dates else '—'} – {_fmt_d(dates[-1]) if dates else '—'} · "
                  f"returns as of {ui._as_of([r for r, _ in rows])}",
                  "<b>Quality decides how much to trust a return; price decides the return.</b> Nine factors scored 1–5 with evidence; "
                  "70 = solid all-round business, 80 = proven compounder, 90 = exceptional.")]
    body.append(kstrip([
        ("Core quality", f"{avgs.get('core', 0):.0f}", "", "weight-averaged, holdings"),
        ("Satellite quality", f"{avgs.get('satellite', 0):.0f}", "", "weight-averaged, holdings"),
        ("Speculative quality", f"{avgs.get('speculative', 0):.0f}", "", "weight-averaged · lower by design"),
        ("Highest scored", f"{_esc(top['ticker'])} {top['views']['q']:.1f}", "", "holding" if top["held"] else "watchlist"),
    ]))
    # glance cards (Navigator) — generated
    strong = sorted(rows, key=lambda x: -x[0]["views"]["q"])[:5]
    mis = sorted([(r, q) for r, q in rows if r.get("sleeve") != "speculative" and r["views"].get("b5") is not None and r["views"]["q"] >= 80],
                 key=lambda x: x[0]["views"]["b5"])
    wid = [r["ticker"] for r, q in rows if str(q.get("moat_trend")) == "widening"]
    nar = [r["ticker"] for r, q in rows if str(q.get("moat_trend")) == "narrowing"]
    if R:
        mh = [x for x in mis if x[0]["held"]]
        m0 = (mh or mis)[0][0] if mis else None
        body.append("<div class='qgl'>"
                    f"<div class='card'><b>Strongest businesses</b><div class='small mut'>{_esc(', '.join(r['ticker'] for r, _ in strong))} score "
                    f"{strong[-1][0]['views']['q']:.0f}+ of 100 across nine factors: growth runway, durability, moat, margins, economic spread, dependencies, capital allocation, governance and balance sheet.</div></div>"
                    + (f"<div class='card'><b>Quality ≠ return</b><div class='small mut'>A great business can still be a poor investment at the wrong price. "
                       f"{_esc(m0['ticker'])} scores {m0['views']['q']:.0f} but its blended expected return is {_pc(m0['views']['b5'])} a year.</div></div>" if m0 else "")
                    + f"<div class='card'><b>Moat direction</b><div class='small mut'>Most moats are stable. Widening: {_esc(', '.join(wid) or 'none')}. "
                    f"Narrowing: {_esc(', '.join(nar) or 'none')}.</div></div>"
                    f"<div class='card'><b>How fresh</b><div class='small mut'>Scores were set {_fmt_d(dates[0])} – {_fmt_d(dates[-1])} and are reviewed at results. "
                    f"{len(stale)} name{'s' if len(stale) != 1 else ''} reported results after {'its' if len(stale) == 1 else 'their'} score{(': ' + _esc(', '.join(stale))) if stale else ''}.</div></div></div>")
    # scatter on the blend
    pts = []
    for r, q in rows:
        if r.get("sleeve") == "speculative" or r["views"].get("b5") is None:
            continue
        gated = False
        if not r["held"]:
            try:
                from .ui_pages import gated as _g
                vv = V.load(r["ticker"]) or {}
                gated = bool(vv and _g(r["ticker"], {"status": vv.get("status"), "v": vv}))
            except Exception:  # noqa: BLE001
                gated = False
        pts.append({"t": r["ticker"], "q": r["views"]["q"], "r": r["views"]["b5"], "kind": "holding" if r["held"] else "watchlist", "gated": gated})
    adj = [r["ticker"] for r, _ in rows if r.get("sleeve") != "speculative" and (r["views"].get("bnotes") or [])]
    ex = []
    for r, _ in rows:
        try:
            from .blend import exclusions
            if exclusions(r["ticker"]):
                ex.append(r["ticker"])
        except Exception:  # noqa: BLE001
            pass
    body.append(f"<div class='card'><h3>Quality vs blended expected return</h3><div class='small mut'>{len(pts)} non-speculative names · x = Quality · y = decision-blend 5y "
                "(You 40 / CIO 40 / Engine 20 per name, renormalised when a view is missing"
                + (f"; half weight on a low-confidence view for {_esc(', '.join(adj))}" if adj else "")
                + (f"; views excluded by ruling: {_esc(', '.join(ex))}" if ex else "; no view excluded by ruling") + ") · dashed lines: Quality 80 and the 15% hurdle · "
                "filled = held, ring = watchlist, ⛔ amber = gated (never buy-zone green) · speculative names are judged on scenarios and left out.</div>"
                f"{q_scatter(pts)}</div>")
    # heatmap: one table
    def band(s_):
        return "hi" if s_ >= 4 else ("mid" if s_ >= 3 else "lo")
    trs = []
    for r, q in sorted(rows, key=lambda x: -x[0]["views"]["q"]):
        t = r["ticker"]
        fs = q.get("factors") or {}
        cells = "".join((f"<td class='s' data-l='{_esc(FACTOR_LABEL[f])}'><a class='{band(float(fs[f]['score']))}' href='c/{_esc(t)}.html#quality'>{float(fs[f]['score']):g}</a></td>"
                         if (fs.get(f) or {}).get("score") is not None else f"<td class='s mut' data-l='{_esc(FACTOR_LABEL[f])}'>—</td>") for f in FACTORS)
        wk, lo = weakest_all(q)
        why = ui.weakest_factor(q)[2]
        wtxt = (f"<b>{_esc(FACTOR_LABEL[wk[0]])} {lo:g}</b>" + (f" <span class='mut'>+{len(wk) - 1} tied: {_esc(', '.join(FACTOR_LABEL[f] for f in wk[1:]))}</span>" if len(wk) > 1 else "")
                + (f"<div class='small mut'>{_esc(why)}</div>" if why else "")) if wk else ""
        mt = str(q.get("moat_trend") or "")
        mtc = "<span class='x-g'>widening</span>" if mt == "widening" else "<span class='x-b'>narrowing</span>" if mt == "narrowing" else ""
        st = stale.get(t)
        sd = (f"<span class='x-w' title='results reported {_esc(st)} after this score: re-score at the earnings review (a stale score, not a stale thesis)'>{_fmt_d(q.get('as_of'))} · results since</span>"
              if st else f"<span class='mut'>{_fmt_d(q.get('as_of'))}</span>")
        k = kind(r)
        trs.append(f"<tr data-k='{k}' data-s='{_esc((t + ' ' + str(r.get('name') or '')).lower())}'><td><a href='c/{_esc(t)}.html#quality'><b>{_esc(t)}</b></a> "
                   f"<span class='small mut'>{_esc(k)}</span></td><td class='n' data-l='Quality'><b>{r['views']['q']:.0f}</b></td>{cells}"
                   f"<td class='small' data-l='Weakest factor'>{wtxt}</td><td class='small' data-l='Moat trend'>{mtc}</td><td class='small' data-l='Scored'>{sd}</td></tr>")
    head = ("<tr><th>Name</th><th class='n'>" + tip("Q", "Quality") + "</th>" + "".join(f"<th>{tip('moat_f' if f == 'moat' else f, FACTOR_LABEL[f])}</th>" for f in FACTORS)
            + "<th>Weakest factor</th><th>Moat trend</th><th>Scored</th></tr>")
    n_k = {k_: sum(1 for r, _ in rows if kind(r) == k_) for k_ in ("holding", "watchlist", "speculative")}
    ctr = ("<div class='chipbar' id='qhF'>" + "".join(f"<button class='{'on' if k_ == 'all' else ''}' onclick=\"qhSet('{k_}',this)\">{lab}</button>" for k_, lab in
                                                      (("all", f"All {len(rows)}"), ("holding", f"Holdings {n_k['holding']}"), ("watchlist", f"Watchlist {n_k['watchlist']}"),
                                                       ("speculative", f"Speculative {n_k['speculative']}")))
           + "<input id='qhQ' type='search' placeholder='Search ticker…' aria-label='Search ticker' oninput='qhApply()'><span class='cnt' id='qhC'></span></div>")
    body.append(f"<div class='card'><h3>Factor heatmap</h3><div class='small mut' style='margin-bottom:8px'>1–5 per factor: "
                "<span class='pill g'>≥ 4 better than peers</span> <span class='pill w'>3–3.5 average</span> <span class='pill b'>≤ 2.5 weak</span> · click a score for its evidence · "
                "moat trend shown only when it moves · <span class='x-w'>amber date</span> = results reported after the score (re-score due; a stale score is not a stale thesis).</div>"
                f"{ctr}<div class='tw'><table class='sort qh' id='qh'><thead>{head}</thead><tbody>{''.join(trs)}</tbody></table></div></div>")
    if not R:
        body.append("<details class='adv'><summary>Previous layout (by sleeve, with Δ Q)</summary>" + ui.build_quality_old(D, parts_only=True) + "</details>")
    n_new = sum(1 for r in D["rows"] if not r["held"] and not r.get("researched"))
    if n_new:
        body.append(f"<p class='small mut'>{n_new} watchlist names have no full research yet and no quality score (<a href='watchlist.html'>Watchlist</a>).</p>")
    return ui.page("Quality", "".join(body), "quality.html")
