"""Expanse Navigator local UI: a static HTML site generated from the repository (no server, no dependencies).

    uv run expanse ui            # build ui/ and print the path to ui/index.html
    uv run expanse ui --open     # build and open in the browser

Pages: Portfolio (sleeve / sector / industry / driver groupings, exposures, ranking with the three views), Watchlist,
Company pages (Valuation: three views, scenarios, path charts, bridge, overrides / proposals / contrast, sensitivities,
flags; Quality; Research; Thesis & monitors; Files), Quality matrix, CIO proposals (read-only), Data freshness, Reports & journal.
Everything is read from files the engine and agents already write; the build takes well under a second.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import math
import re
import shutil
from pathlib import Path

import yaml

from .alias import display
from .io import company_dir, root
from .mdlite import md_to_html
from .ui_copy import ACTIONS, GLOSSARY, action_bar, help_text
from .legacy import upgrade as _legacy_upgrade

FACTORS = ["growth_runway", "durability", "moat", "margins_fcf", "economic_spread", "dependencies",
           "capital_allocation", "governance", "balance_sheet"]
FACTOR_LABEL = {"growth_runway": "Growth runway", "durability": "Durability", "moat": "Moat", "margins_fcf": "Margins & FCF",
                "economic_spread": "Economic spread", "dependencies": "Dependencies", "capital_allocation": "Capital allocation",
                "governance": "Governance", "balance_sheet": "Balance sheet"}
HURDLE = 0.15
FACTOR_MEANING = {"growth_runway": "how long and how fast it can keep growing", "durability": "how resilient demand is through cycles and change",
                  "moat": "what stops rivals from taking the profits", "margins_fcf": "profitability and cash conversion",
                  "economic_spread": "return on capital vs its cost", "dependencies": "reliance on few customers, suppliers or regulators",
                  "capital_allocation": "how management uses the cash (deals, buybacks, reinvestment)",
                  "governance": "alignment, disclosure and control of the people in charge", "balance_sheet": "debt, liquidity and claims ahead of shareholders"}

CSS = """.dcf td,.dcf th{padding:3px 6px;white-space:nowrap}.dcf td:first-child{position:sticky;left:0;background:var(--panel)}td.chg{background:rgba(192,132,252,.18)!important;color:var(--cio)}
tr.sel td{background:var(--panel2)}

.guide-link{border:1px solid var(--line);border-radius:999px;padding:2px 10px;font-size:12px;white-space:nowrap}
.abar{background:var(--panel);border:1px solid var(--line);border-left:3px solid var(--acc);border-radius:8px;padding:8px 12px;margin:10px 0 14px}
.abar-h{font-size:11px;text-transform:uppercase;letter-spacing:.4px;color:var(--mut);margin-bottom:4px}
.abtn{display:flex;gap:10px;align-items:baseline;margin:4px 0}.abtn button{white-space:nowrap;background:var(--panel2);color:var(--fg);border:1px solid var(--line);border-radius:6px;padding:4px 10px;cursor:pointer}
.abtn button:hover{border-color:var(--acc)}
.help{color:var(--mut);font-size:13px;margin:-4px 0 10px;max-width:980px}
.lead{font-size:15px;max-width:980px}
.verdict{border-left:4px solid var(--acc);padding:10px 14px;background:var(--panel);border-radius:8px;margin:8px 0 14px}
.kv{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px}
.kv>div{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:10px}
.kv .l{font-size:11px;color:var(--mut);text-transform:uppercase;letter-spacing:.4px}.kv .v{font-size:20px;font-weight:700;margin-top:2px}.kv .s{font-size:12px;color:var(--mut)}
.sec{margin-top:18px}.sec>h2{margin-bottom:4px}
.qbar{display:grid;grid-template-columns:150px 1fr 40px;gap:8px;align-items:center;font-size:13px;margin:3px 0}
.chips span{display:inline-block;margin:2px 6px 2px 0}
.gl dt{font-weight:600;margin-top:8px}.gl dd{margin:2px 0 0 0;color:var(--mut)}
.toc a{margin-right:14px}
details.adv{margin-top:12px;border:1px solid var(--line);border-radius:8px;padding:8px 12px;background:var(--panel)}
details.adv>summary{font-weight:600;color:var(--fg)}

/* mobile (phones only; desktop unchanged) */
@media(max-width:760px){
 main{padding:10px}h1{font-size:20px}.kpi .v{font-size:22px}
 .xpgrid svg{width:100%;height:auto}.jobs{left:6px;right:6px;width:auto}
 table.cards thead{display:none}table.cards,table.cards tbody,table.cards tr,table.cards td{display:block;width:100%}
 table.cards tr{border:1px solid var(--line);border-radius:8px;margin:0 0 8px;padding:6px 8px;background:var(--panel)}
 table.cards td{border:0!important;padding:2px 0!important;text-align:left!important;display:flex;justify-content:space-between;gap:10px}
 table.cards td::before{content:attr(data-l);color:var(--mut);font-size:11px}
 table.cards td:first-child{font-size:15px}table.cards td:first-child::before{content:''}
 .tw{overflow-x:visible}.actions{float:none!important;display:block;margin-bottom:8px}.actions .menu{left:0;right:auto;min-width:0;width:calc(100vw - 30px)}
}

.srv{display:none;gap:4px;margin-right:6px}.serving .srv{display:inline-flex}.srv button{white-space:nowrap;font-size:12px;padding:3px 8px}
.srvonly{display:none}.serving .srvonly{display:revert}.serving .nosrv{display:none}
.jobs{position:fixed;right:12px;top:56px;width:460px;max-height:75vh;overflow:auto;background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:10px;z-index:30;display:none;box-shadow:0 8px 30px rgba(0,0,0,.35)}
.jobs.on{display:block}.jh{display:flex;align-items:center;gap:8px;margin-bottom:6px}.jh .sp{flex:1}
.job{border-top:1px solid var(--line);padding:6px 0}.job pre{max-height:180px;overflow:auto;font-size:11px;background:var(--panel2);padding:6px;border-radius:6px;white-space:pre-wrap;margin:4px 0 0}
.st-running,.st-queued{color:var(--w)}.st-done{color:var(--g)}.st-failed{color:var(--b)}
.actions{position:relative;display:inline-block}.actions .menu{display:none;position:absolute;right:0;top:110%;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:6px;z-index:25;min-width:300px}
.actions.on .menu{display:block}.menu button{display:block;width:100%;text-align:left;margin:2px 0}.menu .h{font-size:11px;color:var(--mut);margin:6px 4px 2px}
.menu input{width:100%;box-sizing:border-box;margin:2px 0;background:var(--panel2);color:var(--fg);border:1px solid var(--line);border-radius:6px;padding:4px}
button.ok{border-color:var(--g)}button.no{border-color:var(--b)}

.segs{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:10px}.segs .sp{flex:1}
.seg{background:var(--panel2);color:var(--mut);border:1px solid var(--line);border-radius:999px;padding:4px 12px;cursor:pointer;font-size:12px}
.seg.on{color:var(--fg);border-color:var(--acc)}
.xpgrid{display:grid;grid-template-columns:300px 1fr 1fr;gap:18px;align-items:start}
@media(max-width:1100px){.xpgrid{grid-template-columns:1fr}}
.xppanel{background:var(--panel2);border-radius:8px;padding:10px;max-height:360px;overflow:auto}
#xpPie path{cursor:pointer;transition:opacity .15s}#xpPie path:hover{opacity:.8}
#xpTable tr{cursor:pointer}#xpTable tr.sel td{background:var(--panel2)}
.sw{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;vertical-align:-1px}
.fbar{display:grid;grid-template-columns:220px 1fr 60px;gap:8px;align-items:center;margin:3px 0;font-size:12px}
.tip{position:fixed;pointer-events:none;background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:6px 8px;font-size:12px;z-index:20;display:none;max-width:280px}

:root{--bg:#0f1218;--panel:#171b23;--panel2:#1d222c;--fg:#e6e9ef;--mut:#9aa3b2;--line:#2a303c;--acc:#5aa9ff;--good:#3fb950;
--warn:#d29922;--bad:#f85149;--cio:#c084fc;--eng:#8b949e;--user:#5aa9ff}
html[data-theme=light]{--bg:#f6f7f9;--panel:#fff;--panel2:#f0f2f5;--fg:#1b1f24;--mut:#5b6472;--line:#dde1e7;--acc:#0a66c2;--eng:#6e7781}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Roboto,sans-serif}
a{color:var(--acc);text-decoration:none}a:hover{text-decoration:underline}
main{padding:20px;max-width:1500px;margin:0 auto}
h1{font-size:22px;margin:4px 0 14px}h2{font-size:17px;margin:22px 0 10px}h3{font-size:15px;margin:16px 0 8px}
.grid{display:grid;gap:14px}.g4{grid-template-columns:repeat(4,1fr)}.g3{grid-template-columns:repeat(3,1fr)}.g2{grid-template-columns:repeat(2,1fr)}
@media(max-width:1000px){.g4,.g3,.g2{grid-template-columns:1fr}}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:14px}
.kpi .v{font-size:22px;font-weight:700}.kpi .l{color:var(--mut);font-size:12px;text-transform:uppercase;letter-spacing:.4px}
.mut{color:var(--mut)}.small{font-size:12px}
.tw{overflow-x:auto}table{border-collapse:collapse;width:100%}th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{color:var(--mut);font-weight:600;font-size:12px;white-space:nowrap;cursor:pointer;user-select:none}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
tr:hover td{background:var(--panel2)}
.pill{display:inline-block;padding:1px 8px;border-radius:999px;font-size:11px;border:1px solid var(--line);color:var(--mut)}
.pill.core{color:#5aa9ff;border-color:#5aa9ff55}.pill.satellite{color:#d29922;border-color:#d2992255}.pill.speculative{color:#c084fc;border-color:#c084fc55}
.pill.high{color:var(--good)}.pill.medium{color:var(--warn)}.pill.low{color:var(--bad)}
.g{color:var(--good)}.w{color:var(--warn)}.b{color:var(--bad)}
.bar{height:8px;background:var(--panel2);border-radius:4px;overflow:hidden}.bar>i{display:block;height:100%;background:var(--acc)}
.tabs{display:flex;gap:6px;border-bottom:1px solid var(--line);margin:10px 0 14px}.tabs button{background:none;border:none;color:var(--mut);padding:8px 12px;cursor:pointer;font-weight:600;border-bottom:2px solid transparent}
.tabs button.on{color:var(--fg);border-color:var(--acc)}.tab{display:none}.tab.on{display:block}
.md h1{font-size:18px}.md h2{font-size:16px}.md h3{font-size:14px}.md table{font-size:13px}.md code{background:var(--panel2);padding:1px 4px;border-radius:4px}
.md blockquote{border-left:3px solid var(--line);margin:8px 0;padding:4px 12px;color:var(--mut)}
.heat td.s{font-weight:700;text-align:center}
.legend span{display:inline-block;margin-right:14px}.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}
input.search{background:var(--panel2);border:1px solid var(--line);color:var(--fg);border-radius:6px;padding:6px 10px;width:240px}
details>summary{cursor:pointer;color:var(--mut)}
.flag{font-size:12px;padding:3px 0;border-bottom:1px dashed var(--line)}
/* ============ Expanse Navigator design system v2 (2026-12-08): Fiscal-like, dark default ============ */
:root,html[data-theme=dark]{--bg:#0b0e14;--panel:#121722;--panel2:#18202d;--panel3:#1e2735;--fg:#e8ecf3;--mut:#8b96a8;--line:#222b3a;--line2:#2c3748;
 --acc:#4f8cff;--acc2:#2f6fe8;--good:#22c55e;--warn:#f5a524;--bad:#f2555a;--cio:#b48cff;--eng:#94a3b8;--user:#4f8cff;--shadow:0 1px 2px rgba(0,0,0,.4),0 8px 24px rgba(0,0,0,.25)}
html[data-theme=light]{--bg:#f5f7fb;--panel:#ffffff;--panel2:#f1f4f9;--panel3:#e9eef6;--fg:#0f172a;--mut:#5b667a;--line:#e3e8f0;--line2:#d5dce7;
 --acc:#2563eb;--acc2:#1d4ed8;--good:#16a34a;--warn:#d97706;--bad:#dc2626;--cio:#7c3aed;--eng:#64748b;--user:#2563eb;--shadow:0 1px 2px rgba(15,23,42,.06),0 6px 20px rgba(15,23,42,.06)}
body{font:13.5px/1.5 -apple-system,BlinkMacSystemFont,"SF Pro Text","Inter","Segoe UI",Roboto,sans-serif;font-feature-settings:"tnum" 1,"cv11" 1;-webkit-font-smoothing:antialiased;background:var(--bg)}
details.sec{margin:14px 0;border:1px solid var(--line,#2a3140);border-radius:10px;padding:6px 12px;background:var(--panel)}
details.sec>summary{cursor:pointer;padding:6px 0;font-size:15px;list-style:none}
details.sec>summary::-webkit-details-marker{display:none}
details.sec>summary:before{content:'▸ ';color:var(--mut,#8b949e)}
details.sec[open]>summary:before{content:'▾ '}
/* layout */
.side{position:fixed;left:0;top:0;bottom:0;width:226px;background:var(--panel);border-right:1px solid var(--line);display:flex;flex-direction:column;z-index:40;transition:width .15s}
.wrap{margin-left:226px;min-height:100vh;transition:margin .15s}
.sbrand{display:flex;align-items:center;justify-content:space-between;padding:14px 14px 10px 18px;font-size:15px;letter-spacing:.2px}
.sbrand a{color:var(--fg)}.sbrand b{color:var(--acc)}
.sbtn{background:none;border:1px solid var(--line);color:var(--mut);border-radius:6px;width:24px;height:24px;cursor:pointer;font-size:12px}
.snav{overflow:auto;padding:4px 8px 10px;flex:1}
.sg{font-size:10.5px;text-transform:uppercase;letter-spacing:.8px;color:var(--mut);padding:14px 10px 4px;opacity:.8}
.snav a{display:flex;align-items:center;gap:10px;padding:6px 10px;border-radius:7px;color:var(--mut);font-weight:500;margin:1px 0}
.snav a i{font-style:normal;width:16px;text-align:center;opacity:.85}
.snav a.logout{margin-top:14px;border-top:1px solid var(--line);border-radius:0;padding-top:12px;color:var(--mut)}
.snav a:hover{background:var(--panel2);color:var(--fg);text-decoration:none}.snav a.on{background:color-mix(in srgb,var(--acc) 16%,transparent);color:var(--fg)}
.snav a.on i{color:var(--acc);opacity:1}
.sfoot{padding:10px 18px;border-top:1px solid var(--line)}
html.sidemin .side{width:58px}html.sidemin .wrap{margin-left:58px}
html.sidemin .snav a span,html.sidemin .sg,html.sidemin .sfoot,html.sidemin .sbrand a{display:none}html.sidemin .sbrand{justify-content:center}
html.sidemin .sbtn{transform:rotate(180deg)}html.sidemin .snav a{justify-content:center}
header.top{position:sticky;top:0;z-index:30;display:flex;align-items:center;gap:10px;padding:10px 22px;background:color-mix(in srgb,var(--bg) 86%,transparent);
 backdrop-filter:saturate(1.4) blur(10px);-webkit-backdrop-filter:saturate(1.4) blur(10px);border-bottom:1px solid var(--line)}
header.top .sp{flex:1}
header.top button,.tbtn,.hamb{background:var(--panel);color:var(--fg);border:1px solid var(--line);border-radius:8px;padding:5px 11px;cursor:pointer;font-size:12.5px}
header.top button:hover{border-color:var(--line2)}
.hamb{display:none}
.gsearch{position:relative;width:min(460px,50vw)}
.gsearch input{width:100%;background:var(--panel);border:1px solid var(--line);color:var(--fg);border-radius:9px;padding:7px 12px 7px 32px;font-size:13px;outline:none;
 background-image:radial-gradient(circle at 13px 50%,transparent 5px,var(--mut) 5.5px,var(--mut) 6.5px,transparent 7px);background-repeat:no-repeat}
.gsearch input:focus{border-color:var(--acc);box-shadow:0 0 0 3px color-mix(in srgb,var(--acc) 22%,transparent)}
.gres{position:absolute;top:110%;left:0;right:0;background:var(--panel);border:1px solid var(--line);border-radius:10px;box-shadow:var(--shadow);display:none;max-height:380px;overflow:auto;z-index:60}
.gres.on{display:block}.gres a{display:flex;gap:10px;align-items:center;padding:8px 12px;color:var(--fg);border-bottom:1px solid var(--line)}
.gres a:last-child{border-bottom:0}.gres a.sel,.gres a:hover{background:var(--panel2);text-decoration:none}.gres .tk{font-weight:700;min-width:70px}.gres .nm{color:var(--mut);flex:1}
main{max-width:1480px;padding:22px 26px 40px}
h1{font-size:21px;font-weight:650;letter-spacing:-.2px;margin:2px 0 14px}h1 .small,h1 .mut{font-weight:400}
h2{font-size:15.5px;font-weight:650;margin:26px 0 10px;letter-spacing:-.1px}h3{font-size:13.5px;font-weight:650;margin:16px 0 8px}
/* surfaces */
.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px 16px;box-shadow:var(--shadow)}
.kpi .l{font-size:11px;letter-spacing:.6px}.kpi .v{font-size:24px;font-weight:650;letter-spacing:-.3px;margin-top:2px}
.kv>div{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px;box-shadow:var(--shadow)}
.kv .v{font-size:21px;font-weight:650;letter-spacing:-.3px}
.verdict{background:var(--panel);border:1px solid var(--line);border-left:3px solid var(--acc);border-radius:12px;box-shadow:var(--shadow)}
.abar{border-radius:12px;border-left-width:3px}
details.adv{border-radius:12px;background:var(--panel)}
/* tables */
table{font-size:12.8px}
th{font-size:11px;text-transform:uppercase;letter-spacing:.5px;color:var(--mut);font-weight:600;background:var(--panel);position:sticky;top:0;z-index:1}
th,td{padding:7px 10px;border-bottom:1px solid var(--line)}
.tw{border:1px solid var(--line);border-radius:12px;background:var(--panel);box-shadow:var(--shadow);max-height:78vh;overflow:auto}
.tw table th:first-child,.tw table td:first-child{padding-left:14px}
tbody tr:hover td{background:var(--panel2)}
td.n{font-variant-numeric:tabular-nums}
/* controls */
button{font:inherit}
.seg{background:var(--panel);border:1px solid var(--line);color:var(--mut);border-radius:8px;padding:5px 12px;font-size:12.5px}
.seg.on{background:color-mix(in srgb,var(--acc) 16%,transparent);border-color:color-mix(in srgb,var(--acc) 55%,transparent);color:var(--fg)}
.tabs{gap:2px;border-bottom:1px solid var(--line);margin:14px 0 16px;overflow-x:auto}
.tabs button{padding:9px 14px;font-weight:550;font-size:13px;color:var(--mut);border-bottom:2px solid transparent;white-space:nowrap}
.tabs button:hover{color:var(--fg)}.tabs button.on{color:var(--fg);border-bottom-color:var(--acc)}
.pill{border-radius:6px;padding:1px 8px;font-size:11px;font-weight:550;background:var(--panel2);border:1px solid var(--line)}
.pill.core{color:#6ea8ff;background:rgba(79,140,255,.10);border-color:rgba(79,140,255,.28)}
.pill.satellite{color:#f5b54a;background:rgba(245,165,36,.10);border-color:rgba(245,165,36,.28)}
.pill.speculative{color:#c3a2ff;background:rgba(180,140,255,.10);border-color:rgba(180,140,255,.28)}
input.search,select,.menu input,textarea{background:var(--panel);border:1px solid var(--line);color:var(--fg);border-radius:8px;padding:6px 10px;font:inherit}
input.search:focus,select:focus{border-color:var(--acc);outline:none}
.abtn button,.menu button,details.adv button,.card button{background:var(--panel2);color:var(--fg);border:1px solid var(--line);border-radius:8px;padding:5px 11px;cursor:pointer}
.abtn button:hover,.menu button:hover{border-color:var(--acc)}
button.ok{background:color-mix(in srgb,var(--good) 14%,var(--panel2));border-color:color-mix(in srgb,var(--good) 45%,transparent)!important}
button.no{background:color-mix(in srgb,var(--bad) 12%,var(--panel2));border-color:color-mix(in srgb,var(--bad) 40%,transparent)!important}
.actions .menu{border-radius:12px;box-shadow:var(--shadow);padding:8px}
.actions>button{background:var(--acc);color:#fff;border:0;border-radius:8px;padding:7px 14px;font-weight:600;cursor:pointer}
.bar{height:6px;border-radius:999px;background:var(--panel3)}.bar>i{border-radius:999px}
.jobs{top:58px;border-radius:12px;box-shadow:var(--shadow)}
.help{font-size:12.8px}
.flag{border-bottom-color:var(--line)}
.g{color:var(--good)}.w{color:var(--warn)}.b{color:var(--bad)}
a{color:var(--acc)}
::-webkit-scrollbar{width:10px;height:10px}::-webkit-scrollbar-thumb{background:var(--line2);border-radius:10px;border:2px solid var(--bg)}::-webkit-scrollbar-track{background:transparent}
.scrim{display:none}
/* mobile */
@media(max-width:900px){
 .side{transform:translateX(-100%);transition:transform .18s;width:250px}html.sideopen .side{transform:none}
 html.sideopen .scrim{display:block;position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:35}
 .wrap,html.sidemin .wrap{margin-left:0}.hamb{display:inline-block}.gsearch{width:auto;flex:1}header.top .guide-link{display:none}
 main{padding:14px}
 .tw{max-height:none;overflow:visible;border:0;box-shadow:none;background:none}
}

/* company page v2 */
.chead{display:flex;align-items:flex-end;justify-content:space-between;gap:20px;flex-wrap:wrap;margin-top:2px}
.chead h1{margin:0 0 2px;font-size:24px}.cprice{text-align:right}.cprice .px{font-size:26px;font-weight:650;letter-spacing:-.4px}
.sgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px;margin:12px 0}
.sblk{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:10px 14px;box-shadow:var(--shadow)}
.sbt{font-size:11px;text-transform:uppercase;letter-spacing:.6px;color:var(--mut);margin-bottom:6px;font-weight:600}
.srow{display:flex;justify-content:space-between;gap:10px;padding:3px 0;border-bottom:1px dashed var(--line);font-size:12.8px}
.srow:last-child{border-bottom:0}.srow span{color:var(--mut)}.srow b{font-weight:600;text-align:right;font-variant-numeric:tabular-nums}
.qmini{display:inline-block;width:54px;height:5px;background:var(--panel3);border-radius:9px;vertical-align:middle;overflow:hidden}.qmini i{display:block;height:100%}
.bbh{font-weight:650;margin-bottom:6px}.card.bull{border-top:3px solid var(--good)}.card.bear{border-top:3px solid var(--bad)}
#pcSvg text{font-size:11px;fill:var(--mut)}

/* step 3: column chips, drag rows, KPI / exposure restyle */
.abar{padding:8px 12px}.abtn{align-items:center}.abd{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:900px;display:inline-block;vertical-align:middle}
.colbar{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:4px 0 8px}
.chip{display:inline-flex;align-items:center;gap:4px;padding:3px 9px;border-radius:999px;font-size:11.5px;background:color-mix(in srgb,var(--acc) 14%,var(--panel));
 border:1px solid color-mix(in srgb,var(--acc) 40%,transparent);color:var(--fg);cursor:pointer;user-select:none}
.chip.off{background:var(--panel);border-color:var(--line);color:var(--mut)}.chip.rst{background:var(--panel);border-style:dashed;color:var(--mut)}
tr.drg td:first-child{cursor:grab}tr.drg td:first-child::before{content:'⋮⋮';color:var(--line2);margin-right:8px;font-size:11px;letter-spacing:-2px}
tr.dragging td{opacity:.5;background:var(--panel3)!important}
.grid.g4>.card.kpi{position:relative;overflow:hidden}
.grid.g4>.card.kpi::after{content:'';position:absolute;left:0;top:0;bottom:0;width:3px;background:var(--acc);opacity:.7}
.kpi .v.g{color:var(--good)}.kpi .v.w{color:var(--warn)}.kpi .v.b{color:var(--bad)}
.card.xp{padding:16px 18px}.xppanel{background:var(--panel2);border:1px solid var(--line);border-radius:10px}
#xpPie{filter:drop-shadow(0 4px 14px rgba(0,0,0,.25))}
.fbar .bar{height:7px}

.md.fw{max-width:1040px;padding:22px 28px;line-height:1.6}.md.fw h1{font-size:24px}.md.fw h2{font-size:18px;margin-top:30px;padding-top:12px;border-top:1px solid var(--line)}
.md.fw h3{font-size:15px}.md.fw table{margin:8px 0 14px}.md.fw blockquote{background:var(--panel2);border-left:3px solid var(--acc);border-radius:8px}
.md.fw a{scroll-margin-top:70px}.md.fw [id]{scroll-margin-top:70px}

.efbanner{position:fixed;left:50%;transform:translateX(-50%);bottom:18px;z-index:90;background:var(--panel);border:1px solid var(--line);border-left:4px solid var(--acc);
 border-radius:10px;padding:10px 14px;box-shadow:var(--shadow);max-width:min(760px,92vw);font-size:13px}
.efbanner.b{border-left-color:var(--bad)}.efbanner.g{border-left-color:var(--good)}.efbanner button{margin-left:10px;background:none;border:0;color:var(--mut);cursor:pointer}

.rbanner{margin:0 26px;padding:8px 14px;border:1px solid var(--line);border-left:3px solid var(--warn);border-radius:10px;background:var(--panel);font-size:12px;color:var(--mut)}
body.reader .srvonly,body.reader .actions,body.reader .colbar .rst{display:none!important}

/* phone app (2026-12-17): bottom tab bar replaces ☰, readable text, sticky first column, compact banner, safe areas */
.tabbar{display:none}
header.top{padding-top:calc(10px + env(safe-area-inset-top))}
@media(max-width:760px){
 body{font-size:15px;padding-bottom:calc(64px + env(safe-area-inset-bottom))}
 .hamb{display:none!important}
 .tabbar{display:flex;position:fixed;left:0;right:0;bottom:0;z-index:45;background:color-mix(in srgb,var(--panel) 94%,transparent);
  backdrop-filter:saturate(1.4) blur(10px);-webkit-backdrop-filter:saturate(1.4) blur(10px);border-top:1px solid var(--line);
  padding:4px 4px calc(4px + env(safe-area-inset-bottom))}
 .tabbar a{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:1px;min-height:50px;color:var(--mut);font-size:10.5px;border-radius:10px}
 .tabbar a i{font-style:normal;font-size:19px;line-height:1.1}
 .tabbar a.on{color:var(--fg)}.tabbar a.on i{color:var(--acc)}.tabbar a:hover{text-decoration:none}
 html.sideopen .side{z-index:50}.side{padding-bottom:env(safe-area-inset-bottom)}.snav a{padding:10px 12px;font-size:15px}
 header.top{padding-left:12px;padding-right:12px;gap:8px}.gsearch input,input,select,textarea{font-size:16px}  /* 16px: no iOS zoom on focus */
 header.top .tbtn{padding:7px 11px}
 main{padding:12px 12px 24px}h1{font-size:21px}h2{font-size:17px;margin-top:22px}
 table{font-size:14px}th{font-size:11.5px}
 .tw{overflow-x:auto;-webkit-overflow-scrolling:touch}
 .tw table:not(.cards) th:first-child,.tw table:not(.cards) td:first-child,.dcf td:first-child,.dcf th:first-child{position:sticky;left:0;z-index:2;background:var(--panel);box-shadow:1px 0 0 var(--line)}
 .tw table:not(.cards) th:first-child{z-index:3}
 table.cards td{font-size:14.5px}table.cards td::before{font-size:12px}
 .tabs{position:sticky;top:calc(52px + env(safe-area-inset-top));z-index:20;background:var(--bg);margin:10px -12px 14px;padding:0 6px}
 .tabs button{padding:12px 14px;font-size:14px}
 .seg{padding:8px 13px;font-size:13.5px}.chip{padding:6px 11px;font-size:13px}
 .kv{grid-template-columns:1fr 1fr}.kv .v{font-size:19px}.sgrid{grid-template-columns:1fr}
 .chead{align-items:flex-start}.cprice{text-align:left}
 .rbanner{margin:8px 12px 0;padding:8px 12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;cursor:pointer}
 .rbanner.open{white-space:normal}
 .efbanner{bottom:calc(72px + env(safe-area-inset-bottom))}
 /* nothing wider than the phone: grids shrink, stray tables scroll inside themselves */
 .xpgrid,.grid{grid-template-columns:minmax(0,1fr)!important}.xpgrid>*,.grid>*{min-width:0}
 #xpPie,.xpgrid svg,.card svg{max-width:100%;height:auto}
 main table:not(.cards){display:block;max-width:100%;overflow-x:auto;-webkit-overflow-scrolling:touch}
 .tw>table:not(.cards){display:table}
 pre,code{white-space:pre-wrap;word-break:break-word}
 main input,main textarea,main select{max-width:100%}
}

"""
from .ui_verdict import CSS as _VCSS, TIP_JS as _TIPJS  # noqa: E402  reader-first views (2026-12-21)
CSS += _VCSS

JS = """
/* onReady (2026-12-17): run once the page is ready. Behind the password (StatiCrypt) the decrypted page is written in with
   document.write, and the browser's 'load' event has often fired already, so plain load listeners never ran (blank charts). */
/* Chrome never fires 'load' for a document.write'd page, so a short poll on readyState is the fallback; each function runs once. */
function onReady(f){let done=false;const go=()=>{if(done)return;done=true;f()};
 if(document.readyState==='complete'){setTimeout(go,0);return}
 window.addEventListener('load',go,{once:true});(function poll(){if(done)return;if(document.readyState==='complete')go();else setTimeout(poll,40)})()}
/* column chips (show / hide, remembered) + drag-to-reorder rows (remembered) for .colsel tables */
const COL_DEFAULT_OFF={hold:['You 5y','CIO 5y','Engine 5y','Beat 15%','Buy below','Price','Value','Confidence','Blend weights','Δ 5y','Contrib 3M'],wl:['the user LR','CIO LR','Model'],
 hold_r:['You 5y','CIO 5y','Engine 5y','Beat 15%','Buy below','Price','Value','Confidence','Blend weights']};
function colInit(){document.querySelectorAll('table.colsel').forEach(t=>{const id=t.id;const bar=document.querySelector(`.colbar[data-for="${id}"]`);if(!bar)return;
 const hs=[...t.tHead.rows[0].cells].map(c=>c.textContent.trim());const key='xf-cols3-'+location.pathname+'#'+id;
 let off;try{off=JSON.parse(localStorage.getItem(key))}catch(e){off=null}if(!Array.isArray(off))off=(document.body.classList.contains('reader')&&COL_DEFAULT_OFF[id+'_r'])||COL_DEFAULT_OFF[id]||[];
 const apply=()=>{hs.forEach((h,i)=>{const hide=off.includes(h);[...t.rows].forEach(r=>{if(r.cells[i])r.cells[i].style.display=hide?'none':''})});
  // phones (2026-12-22): one "Columns" button; the count is what is really on screen (the mobile CSS hides .hm columns)
  const ph=matchMedia('(max-width:760px)').matches;const hc=t.tHead.rows[0].cells;
  const shown=hs.filter((h,i)=>h&&!off.includes(h)&&!(ph&&hc[i]&&hc[i].classList.contains('hm'))).length,tot=hs.filter(h=>h).length;
  const chips=hs.map((h,i)=>h&&h!=='Ticker'?`<span class="chip ${off.includes(h)?'off':''}${ph&&hc[i]&&hc[i].classList.contains('hm')?' mhid':''}" data-i="${i}"${ph&&hc[i]&&hc[i].classList.contains('hm')?' title="hidden on phones to fit the screen"':''}>${h.replace(/</g,'&lt;')}${off.includes(h)?' +':' ×'}</span>`:'').join('');
  bar.innerHTML=(ph?`<button class="colbtn" onclick="this.parentElement.classList.toggle('open')">Columns · ${shown} of ${tot} shown ▾</button><div class="colpop">`:'<span class="small mut">Columns:</span> ')+chips+
   ` <span class="chip rst" title="reset columns and row order">reset</span>`+(ph?`<div class="small mut" style="margin-top:4px">Greyed = hidden on phones to fit the screen; turn the phone sideways or open on a computer for every column.</div></div>`:` <span class="small mut" style="margin-left:6px">drag rows to reorder</span>`);
  bar.querySelectorAll('.chip[data-i]').forEach(c=>c.onclick=()=>{const h=hs[+c.dataset.i];off=off.includes(h)?off.filter(x=>x!==h):[...off,h];localStorage.setItem(key,JSON.stringify(off));apply()});
  bar.querySelector('.rst').onclick=()=>{localStorage.removeItem(key);localStorage.removeItem('xf-rows-'+location.pathname+'#'+id);location.reload()}};
 apply();rowDrag(t)})}
function rowDrag(t){const tb=t.tBodies[0];if(!tb)return;const key='xf-rows-'+location.pathname+'#'+t.id;const tk=r=>(r.cells[0]&&r.cells[0].textContent.trim())||'';
 try{const ord=JSON.parse(localStorage.getItem(key)||'null');if(Array.isArray(ord)){const m={};[...tb.rows].forEach(r=>m[tk(r)]=r);ord.forEach(k=>{if(m[k])tb.appendChild(m[k])});[...tb.rows].forEach(r=>{if(!ord.includes(tk(r)))tb.appendChild(r)})}}catch(e){}
 let drag=null;[...tb.rows].forEach(r=>{r.draggable=true;r.classList.add('drg');
  r.addEventListener('dragstart',e=>{drag=r;r.classList.add('dragging');e.dataTransfer.effectAllowed='move'});
  r.addEventListener('dragend',()=>{r.classList.remove('dragging');drag=null;localStorage.setItem(key,JSON.stringify([...tb.rows].map(tk)))});
  r.addEventListener('dragover',e=>{e.preventDefault();if(!drag||drag===r)return;const b=r.getBoundingClientRect();tb.insertBefore(drag,(e.clientY-b.top)>b.height/2?r.nextSibling:r)})});
 t.querySelectorAll('th').forEach(th=>th.addEventListener('click',()=>localStorage.removeItem(key)))}
onReady(colInit);

/* company price chart */
let PCR='1Y';
function pcRange(k,b){PCR=k;document.querySelectorAll('.pchart .seg').forEach(x=>x.classList.toggle('on',x===b));pcDraw()}
function pcDraw(){if(!window.PC)return;const S=PC.s;const end=new Date(S[S.length-1][0]);let st=new Date(end);
 const mo={'1M':1,'3M':3,'6M':6,'1Y':12,'3Y':36,'5Y':60}[PCR];if(PCR==='YTD')st=new Date(end.getFullYear(),0,1);else st.setMonth(st.getMonth()-mo);
 const pts=S.filter(p=>new Date(p[0])>=st);if(pts.length<2)return;const ys=pts.map(p=>p[1]);
 const refs=[PC.bz,PC.val].filter(x=>x!=null&&isFinite(x));let lo=Math.min(...ys),hi=Math.max(...ys);
 refs.forEach(r=>{if(r<hi*1.6&&r>lo*0.5){lo=Math.min(lo,r);hi=Math.max(hi,r)}});const pad=(hi-lo)*0.08||1;lo-=pad;hi+=pad;
 const W=1000,H=260,L=8,R=60,T=10,B=24,x=i=>L+(W-L-R)*i/(pts.length-1),y=v=>T+(H-T-B)*(1-(v-lo)/(hi-lo));
 const up=ys[ys.length-1]>=ys[0];const col=up?'var(--good)':'var(--bad)';
 let d='M'+pts.map((p,i)=>x(i).toFixed(1)+','+y(p[1]).toFixed(1)).join(' L');
 let h=`<defs><linearGradient id="pcg" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="${up?'#22c55e':'#f2555a'}" stop-opacity=".28"/><stop offset="1" stop-color="${up?'#22c55e':'#f2555a'}" stop-opacity="0"/></linearGradient></defs>`;
 for(let k=0;k<=4;k++){const v=lo+(hi-lo)*k/4;h+=`<line x1="${L}" x2="${W-R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)" stroke-width="1"/><text x="${W-R+6}" y="${y(v)+4}">${v.toFixed(v<100?2:0)}</text>`}
 h+=`<path d="${d} L${x(pts.length-1)},${H-B} L${x(0)},${H-B} Z" fill="url(#pcg)"/><path d="${d}" fill="none" stroke="${col}" stroke-width="2"/>`;
 const lab=[];if(PC.bz!=null&&PC.bz>lo&&PC.bz<hi){h+=`<line x1="${L}" x2="${W-R}" y1="${y(PC.bz)}" y2="${y(PC.bz)}" stroke="var(--acc)" stroke-dasharray="5 5"/>`;lab.push('<span style="color:var(--acc)">- - buy below for 15%: '+PC.bz.toFixed(2)+'</span>')}
 if(PC.val!=null&&PC.val>lo&&PC.val<hi){h+=`<line x1="${L}" x2="${W-R}" y1="${y(PC.val)}" y2="${y(PC.val)}" stroke="var(--cio)" stroke-dasharray="2 4"/>`;lab.push('<span style="color:var(--cio)">··· model value: '+PC.val.toFixed(2)+'</span>')}
 const n=pts.length,ticks=[0,Math.floor(n/3),Math.floor(2*n/3),n-1];ticks.forEach(i=>{h+=`<text x="${x(i)-(i===n-1?50:0)}" y="${H-6}">${pts[i][0]}</text>`});
 h+=`<rect id="pcHov" x="0" y="0" width="${W}" height="${H}" fill="transparent"/><line id="pcX" y1="${T}" y2="${H-B}" stroke="var(--mut)" stroke-dasharray="3 3" style="display:none"/><circle id="pcDot" r="4" fill="${col}" style="display:none"/>`;
 const svg=document.getElementById('pcSvg');svg.innerHTML=h;
 const chg=ys[ys.length-1]/ys[0]-1;document.getElementById('pcChg').innerHTML=`<b class="${chg>=0?'g':'b'}">${chg>=0?'+':''}${(chg*100).toFixed(1)}%</b> <span class="mut">${PCR} · ${pts[0][0]} → ${pts[n-1][0]}</span>`;
 document.getElementById('pcLeg').innerHTML=lab.join(' &nbsp; ')+(lab.length?' &nbsp; ':'')+'price in '+PC.ccy+' (as quoted; daily last 12 months, weekly before)';
 svg.onmousemove=e=>{const bb=svg.getBoundingClientRect();const fx=(e.clientX-bb.left)/bb.width*W;let i=Math.round((fx-L)/(W-L-R)*(n-1));i=Math.max(0,Math.min(n-1,i));
  const X=document.getElementById('pcX'),D=document.getElementById('pcDot');X.setAttribute('x1',x(i));X.setAttribute('x2',x(i));X.style.display='';D.setAttribute('cx',x(i));D.setAttribute('cy',y(pts[i][1]));D.style.display='';
  document.getElementById('pcChg').innerHTML=`<b>${pts[i][1].toFixed(2)}</b> <span class="mut">${pts[i][0]} · ${((pts[i][1]/ys[0]-1)*100).toFixed(1)}% vs range start</span>`};
 const head=document.getElementById('pcChg').innerHTML;svg.onmouseleave=()=>{document.getElementById('pcX').style.display='none';document.getElementById('pcDot').style.display='none';
  const c2=ys[ys.length-1]/ys[0]-1;document.getElementById('pcChg').innerHTML=`<b class="${c2>=0?'g':'b'}">${c2>=0?'+':''}${(c2*100).toFixed(1)}%</b> <span class="mut">${PCR} · ${pts[0][0]} → ${pts[n-1][0]}</span>`}}
onReady(()=>{if(window.PC)pcDraw()});

/* DCF tab */
let DV=null,DC='Base';
function fmtN(x,k){if(x==null||isNaN(x))return '—';const a=Math.abs(x);return a>=1e5?Math.round(x).toLocaleString('en-US'):a>=100?x.toLocaleString('en-US',{maximumFractionDigits:0}):x.toLocaleString('en-US',{maximumFractionDigits:k??1})}
function fmtP(x){return x==null||isNaN(x)?'—':(x*100).toFixed(1)+'%'}
function dcfView(v,b){DV=v;document.querySelectorAll('.segs [data-v]').forEach(x=>x.classList.toggle('on',x===b));dcfRender()}
function dcfCase(c,b){DC=c;document.querySelectorAll('.segs [data-c]').forEach(x=>x.classList.toggle('on',x===b));dcfRender()}
const LAB={revenue:'Revenue',growth:'Growth',margin:'Operating margin',ebit:'Operating profit (EBIT)',tax_rate:'Tax rate',nopat:'After-tax operating profit (NOPAT)',
 da:'D&A (added back)',capex:'Capex',nwc:'Change in working capital',fcf:'Free cash flow',discount_factor:'Discount factor',pv:'Present value',
 reinvestment_rate:'Reinvestment rate',roic:'Return on invested capital',reinvestment:'Reinvestment',wacc_path:'Discount rate (WACC)',
 ebit_margin:'Operating margin',maint_capex:'Maintenance capex',growth_capex:'Growth capex',acquisitions:'Acquisitions',d_nwc:'Change in working capital',
 sbc:'Stock-based comp.',variant_reinvestment:'Credit book / other reinvestment',owner_fcf:'Owner free cash flow',shares:'Diluted shares',fcf_ps:'FCF per share'};
const PCT=new Set(['growth','margin','tax_rate','reinvestment_rate','roic','wacc_path','ebit_margin','policy_rate','credit_yield','cost_of_risk','cet1_target','roe','efficiency_ratio','pretax_margin','accounts_growth','nav_growth']);
Object.assign(LAB,{customers:'Customers (m)',credit_book:'Credit book',deposits:'Deposits & funding',policy_rate:'Policy rate',credit_yield:'Credit yield',
 funding_cost:'Funding cost',credit_losses:'Credit losses',cost_of_risk:'Cost of risk',operating_costs:'Operating costs',pretax:'Pretax profit',sbc:'Stock-based pay',
 net_income:'Net income',rwa:'Risk-weighted assets',cet1_target:'CET1 target',required_equity:'Required equity',roe:'Return on equity',efficiency_ratio:'Efficiency ratio',
 distributable:'Distributable to shareholders',accounts_growth:'Account growth',interest_earning_assets:'Interest-earning assets',net_interest_income:'Net interest income',
 commissions:'Commissions',pretax_margin:'Pretax margin',capital_retained:'Regulatory capital retained',margin_loans:'Margin loans',credits:'Client cash',
 segment_earnings:'Segment earnings',central_costs:'Central costs',corporate_interest:'Corporate interest',preferred_dividends:'Preferred dividends',
 distributable_earnings:'Distributable earnings',retained:'Retained for growth',gross_assets:'Gross assets',income_received:'Dividends & cash received',
 holdco_costs:'Holding costs',tax_leakage:'Tax leakage',dividend_paid:'Dividend paid',nav:'Net asset value',nav_ps:'NAV per share',dividend_ps:'Dividend per share',nav_growth:'NAV growth'});
function rowsTable(rows,base){const ys=rows.year;const keys=Object.keys(rows).filter(k=>k!=='year');
 let h='<div class="tw"><table class="small dcf"><thead><tr><th>Year</th>'+ys.map(y=>'<th class="n">'+y+'</th>').join('')+'</tr></thead><tbody>';
 keys.forEach(k=>{h+='<tr><td><b>'+(LAB[k]||k)+'</b></td>'+rows[k].map((x,i)=>{const b=base&&base[k]?base[k][i]:null;const ch=b!=null&&x!=null&&Math.abs(x-b)>Math.max(1e-6,Math.abs(b)*1e-4);
  return '<td class="n'+(ch?' chg':'')+'"'+(ch?' title="your model: '+(PCT.has(k)?fmtP(b):fmtN(b,k==='discount_factor'?3:1))+'"':'')+'>'+(PCT.has(k)?fmtP(x):fmtN(x,k==='discount_factor'?3:1))+'</td>'}).join('')+'</tr>'});
 return h+'</tbody></table></div>'}
function irrBisect(cf){let lo=-0.95,hi=3;const f=r=>{let s=0;for(let i=0;i<cf.length;i++)s+=cf[i]/Math.pow(1+r,i);return s};if(f(lo)*f(hi)>0)return null;for(let k=0;k<100;k++){const m=(lo+hi)/2;if(f(lo)*f(m)<=0)hi=m;else lo=m}return (lo+hi)/2}
function toEur(r,d){return r==null?null:(1+r)*(1+d)-1}
function pxKey(t){return 'xf-px-'+(t||window.DCF_T||location.pathname)}
function livePrice(R){const sv=localStorage.getItem(pxKey(R.t));const v=parseFloat(sv);return (sv!=null&&!isNaN(v)&&v>0)?v:R.price}
function recalc(R,px){const V=R.vectors;if(!V)return null;const out={};for(const k in V.cases){const c=V.cases[k];const i5=irrBisect([-px].concat(c.flows5)),i10=irrBisect([-px].concat(c.flows10)),o={cagr_5y_eur:toEur(i5,V.drift),cagr_10y_eur:toEur(i10,V.drift)};out[k]=o}return out}
function liveRow(el,V,run){if(!V)return;const px=livePrice({price:run,t:el.dataset.t});const rc=recalc({vectors:V,price:run},px);const q=rc['Weighted 25/50/25']||{};const v=parseFloat(el.dataset.val);const u=v/px-1;const cls=x=>x==null?'':(x>=0.15?'g':x<0?'b':'');const scope=el.closest('tr')||el.parentElement;const put=(k,x,txt)=>{scope.querySelectorAll('[data-k='+k+']').forEach(c=>{c.textContent=txt!=null?txt:fmtP(x);if(x!=null&&k!=='px')c.className=(c.className.split(' ').filter(z=>!/^[gb]$/.test(z)).join(' ')+' '+cls(x)).trim()})};put('up',u);put('c5',q.cagr_5y_eur);put('c10',q.cagr_10y_eur);put('px',null,fmtN(px,2))}
/* A test price typed on a DCF page is saved per ticker; it applies on that company page only (shown with a badge there).
   Portfolio / Watchlist tables always show the run's value (2026-12-22 fix: a stale test price changed a portfolio row). */
function liveAll(){if(!window.DCF_T&&!document.getElementById('pxIn'))return;
 document.querySelectorAll('[data-live]').forEach(el=>{try{const V=JSON.parse(el.dataset.vec);liveRow(el,V,parseFloat(el.dataset.run))}catch(e){}});pxBadge()}
function pxBadge(){const b=document.getElementById('pxBadge');if(!b)return;const sv=localStorage.getItem(pxKey());
 if(sv){b.innerHTML='at your test price <b>'+sv+'</b> · <a href="#" onclick="localStorage.removeItem(pxKey());location.reload();return false">reset to the run price</a>';b.style.display=''}else{b.style.display='none'}}
onReady(liveAll);
function retTable(R,note){if(!R||!R.rows)return '';const cl=x=>x==null?'':(x>=0.15?'g':x<0?'b':'');
 const px0=livePrice(R);const rc=recalc(R,px0);
 let h='<div class="card small rets" id="retCard"><b>Expected value and returns (this view)</b> <span class="mut">price <input id="pxIn" type="number" step="any" value="'+px0+'" style="width:9em"> '+DCF_CCY+' <a href="#" id="pxRst" class="mut">reset to run price '+fmtN(R.price,2)+'</a></span>'+
  '<div class="tw"><table class="small"><thead><tr><th>Case</th><th class="n" title="scenario weight">Weight</th><th class="n" title="model value per share today">Value / share</th><th class="n" title="value ÷ price − 1">Upside</th>'+
  '<th class="n" title="yearly return over 5 years if the price reaches the model value in year 5 (FCF per share received meanwhile), in EUR">5y return / yr</th>'+
  '<th class="n" title="same over 10 years">10y return / yr</th><th class="n" title="yearly return if you buy today, hold forever and the company delivers exactly this model: the discount rate at which value = price">Long-run return / yr</th></tr></thead><tbody>'+
  R.rows.map(r=>{const w=r.case.startsWith('Weighted');const q=rc&&rc[r.case]||{};const u=r.value_ps/px0-1;const c5=rc?q.cagr_5y_eur:r.cagr_5y_eur;const c10=rc?q.cagr_10y_eur:r.cagr_10y_eur;return '<tr'+(w?' class="sel"':'')+'><td>'+(w?'<b>'+r.case+'</b>':r.case)+'</td><td class="n">'+fmtP(r.probability)+'</td><td class="n">'+(w?'<b>':'')+fmtN(r.value_ps,2)+(w?'</b>':'')+'</td><td class="n '+cl(u)+'" data-up>'+fmtP(u)+'</td>'+
   '<td class="n '+cl(c5)+'" data-c5 data-case="'+esc2(r.case)+'">'+(w?'<b>':'')+fmtP(c5)+(w?'</b>':'')+'</td><td class="n '+cl(c10)+'" data-c10>'+fmtP(c10)+'</td><td class="n '+cl(r.long_run_eur)+'">'+(r.long_run_eur==null?'<span class="mut" title="the engine values the exit with a multiple: one long-run figure for the weighted case only">—</span>':fmtP(r.long_run_eur))+'</td></tr>'}).join('')+
  '</tbody></table></div><div class="small mut"><span>'+(rc?'Upside and 5y / 10y update with the price you type (saved in this browser). Long-run return and the price for 15% stay at the run price (they need the engine). ':'')+'</span>Price for a 15%/yr 5-year return (run price): <b>'+fmtN(R.price_for_15pct,2)+'</b>. '+
  '<b>5y / 10y</b> = what you earn per year if the share price reaches this model&#39;s value by then. <b>Long-run</b> = what you earn per year holding forever if the company delivers exactly these cash flows (no price convergence needed). Green ≥ 15% hurdle, red &lt; 0.'+(note?'<br><b>'+note+'</b>':'')+'</div></div>';
 return h}
function wirePx(R){const inp=document.getElementById('pxIn');if(!inp)return;const rerender=()=>dcfRender();inp.onchange=()=>{const v=parseFloat(inp.value);if(v>0){localStorage.setItem(pxKey(),String(v));rerender();liveAll()}};const rs=document.getElementById('pxRst');if(rs)rs.onclick=e=>{e.preventDefault();localStorage.removeItem(pxKey());rerender()}}
function dcfRender(){if(!window.DCF)return;const V=DCF.views;if(!DV)DV=Object.keys(V)[0];const v=V[DV];const el=document.getElementById('dcfBody');let h='';
 h+=retTable(v.returns,DV==='user'?v.cio_note:null);
 if(DV==='engine'){const c=v.cases[DC]||{};if(c.error){el.innerHTML='<div class="card">'+c.error+'</div>';return}
  h+='<p class="help">Explicit forecast years, then a terminal value: next-year owner FCF '+fmtN(c.terminal&&c.terminal.fcf_next)+' growing at '+fmtP(c.terminal&&c.terminal.growth)+
   ' with return on new capital '+fmtP(c.terminal&&c.terminal.ronic)+', discounted at '+fmtP(v.wacc)+'. The engine 5y/10y returns use an exit that blends this DCF with the company historical multiple.'+
   (c.probability!=null?' Scenario weight '+fmtP(c.probability)+'.':'')+'</p>'+rowsTable(c.rows);el.innerHTML=h;wirePx(v.returns);return}
 v.models.forEach((m,mi)=>{const c=m.cases[DC];const base=DV==='cio'?(V.user.models[mi]||{}).cases?.[DC]?.rows:null;
  if(m.part){h+='<h3>Part: '+m.part+' — '+c.layout+' structure ('+(c.source==='bank'?'bank model: distributable earnings at the cost of equity':'operating DCF at the WACC')+')</h3>'}
  else if(v.models.length>1)h+='<h3>'+(mi===0?'Main model':'Cross-check')+' — '+c.layout+' structure ('+(c.source==='user'?'your sheet':c.source==='broker'?'Expanse-built broker model: accounts, balances × rate spread, commissions, costs, required capital':c.source==='bank'?'Expanse-built digital-bank model: customers, credit book, deposits, rate, cost of risk, cost to serve, required equity':c.source==='holdco'?'Expanse-built holding-company model: look-through earnings by segment, reinvestment, central costs':'Expanse-built')+'), weight '+fmtP(m.weight)+'</h3>';
  if(DV==='cio'&&mi===0)h+='<p class="help">Proposals applied: '+(v.items||[]).join('; ')+'. '+(v.parts_note||'Highlighted cells differ from your model (hover to see yours).')+'</p>';
  h+=rowsTable(c.rows,m.part?null:base);
  if(c.layout==='equity'||c.layout==='nav'){const t=c.terminal||{},b=c.bridge||{},w=c.wacc||{};
   h+='<div class="grid g3" style="margin-top:10px">';
   if(c.layout==='equity'){h+='<div class="card small"><b>Terminal value</b><br>'+(t.roe!=null?'Normalised ROE '+fmtP(t.roe)+', growth '+fmtP(t.growth)+' (Gordon on equity)':'')+
     '<br>Present value '+fmtN(t.pv_tv)+' = <b>'+fmtP(t.share_of_ev)+'</b> of the value</div>'+
     '<div class="card small"><b>From distributable flows to value per share</b><table class="small">'+
     [['PV of distributable flows',b.sum_pv],['+ PV of terminal value',b.pv_tv],['Structural discount (applied)',b.structural_discount],['= Value of the flows',b.ev],['+ Excess capital / cash',b.cash],['− Other claims',b.other_claims],['= Equity value',b.equity],['÷ Shares (m)',b.shares]].filter(r=>r[1]!=null).map(r=>'<tr><td>'+r[0]+'</td><td class="n">'+(r[0].startsWith('Structural')?fmtP(r[1]):fmtN(r[1]))+'</td></tr>').join('')+
     '<tr><td><b>= Value per share</b></td><td class="n"><b>'+fmtN(b.value_ps,2)+' '+DCF_CCY+'</b></td></tr>'+(b.residual_income_value!=null?'<tr><td class="mut">Residual-income check</td><td class="n mut">'+fmtN(b.residual_income_value)+'</td></tr>':'')+'</table></div>'}
   else{h+='<div class="card small"><b>NAV method</b><br>Value today = NAV per share '+fmtN(b.nav_0_ps,2)+' × (1 − '+fmtP(b.value_discount)+') = <b>'+fmtN(b.value_ps,2)+' '+DCF_CCY+'</b><br>Exit at NAV × (1 − '+fmtP(t.exit_discount)+')</div>'}
   h+='<div class="card small"><b>Discount rate: cost of equity</b><table class="small">'+[['Risk-free rate',w.rf,1],['Beta',w.beta,0],['Market return',w.market_return,1],['Cost of equity',w.cost_of_equity,1]].filter(r=>r[1]!=null).map(r=>'<tr><td>'+r[0]+'</td><td class="n">'+(r[2]?fmtP(r[1]):fmtN(r[1],2))+'</td></tr>').join('')+
    '</table><div class="mut">No WACC: deposits, client balances and holdings are raw material for this business, not financing.</div></div></div>';return}
  const t=c.terminal,b=c.bridge,w=c.wacc;const px0=livePrice({price:b.price});
  h+='<div class="grid g3" style="margin-top:10px"><div class="card small"><b>Terminal value</b><br>Final-year FCF × (1 + '+fmtP(t.growth)+') ÷ (WACC − growth) = '+fmtN(t.tv)+
   '<br>Present value '+fmtN(t.pv_tv)+' = <b>'+fmtP(t.share_of_ev)+'</b> of enterprise value</div>'+
   '<div class="card small"><b>From enterprise value to value per share</b><table class="small">'+
   [['PV of yearly free cash flows',b.sum_pv],['+ PV of terminal value',b.pv_tv],['= Enterprise value',b.ev],['− Debt',b.debt],['+ Cash',b.cash],['− Other claims',b.other_claims],['= Equity value',b.equity],['÷ Diluted shares (m)',b.shares]].map(r=>'<tr><td>'+r[0]+'</td><td class="n">'+fmtN(r[1])+'</td></tr>').join('')+
   '<tr><td><b>= Value per share</b>'+(b.to_price_ccy!==1?' (× '+fmtN(b.to_price_ccy,4)+' to price ccy)':'')+'</td><td class="n"><b>'+fmtN(b.value_ps,2)+' '+DCF_CCY+'</b></td></tr><tr><td class="mut" title="the price you type above (saved in this browser), else the run price">Price</td><td class="n mut" data-bridge-px>'+fmtN(px0,2)+'</td></tr><tr><td class="mut">Upside to value</td><td class="n mut" data-bridge-up>'+fmtP(b.value_ps/px0-1)+'</td></tr></table></div>'+
   '<div class="card small"><b>Discount rate (WACC)</b><table class="small">'+
   [['Risk-free rate',w.rf,1],['Beta',w.beta,0],['Market return',w.market_return,1],['Cost of equity',w.cost_of_equity,1],['Cost of debt (pre-tax)',w.cost_of_debt,1],['Tax',w.tax,1],['Equity weight',w.e_weight,1],['WACC',w.wacc,1]].filter(r=>r[1]!=null).map(r=>'<tr><td>'+r[0]+'</td><td class="n">'+(r[2]?fmtP(r[1]):fmtN(r[1],2))+'</td></tr>').join('')+'</table></div></div>';
  const I=m.inputs;if(I){h+='<details class="adv"><summary>Your five cases (inputs as used, after facts and overrides)</summary>';
   if(I.layout==='standard'){const per=I.growth_periods||[];h+='<p class="small">Starting margin '+fmtP(I.margin_y1)+' → year-'+(c.rows.year.length)+' target per case; terminal growth '+fmtP(I.terminal_growth)+'.</p><table class="small"><thead><tr><th>Case</th>'+per.map(p=>'<th class="n">growth '+(Array.isArray(p)?p.join('–'):p)+'</th>').join('')+'<th class="n">end margin</th></tr></thead><tbody>'+
    Object.keys(I.growth).map(k=>'<tr class="'+(k===DC?'sel':'')+'"><td>'+k+'</td>'+(I.growth[k]||[]).map(x=>'<td class="n">'+fmtP(x)+'</td>').join('')+'<td class="n">'+fmtP(I.margin_end[k])+'</td></tr>').join('')+'</tbody></table>'}
   else{h+='<table class="small"><thead><tr><th>Case</th><th>Reinvestment rate by period</th><th>ROIC by period</th></tr></thead><tbody>'+Object.keys(I.rr).map(k=>'<tr class="'+(k===DC?'sel':'')+'"><td>'+k+'</td><td>'+(I.rr[k]||[]).map(fmtP).join(' · ')+'</td><td>'+((I.roic||{})[k]||[]).map(fmtP).join(' · ')+'</td></tr>').join('')+'</tbody></table>'}
   h+='</details>'}});
 el.innerHTML=h;wirePx(v.returns)}
onReady(()=>{if(window.DCF)dcfRender()});

/* holdings editor */
let HMODE='edit',HIMPORT=null,HREM=new Set(),HADD=[];
function hRemove(t,b){HREM.add(t);b.closest('tr').style.opacity=.35;b.disabled=true}
function hAdd(){const t=document.getElementById('nT').value.trim().toUpperCase();const w=parseFloat(document.getElementById('nW').value);if(!t||isNaN(w)){alert('ticker and weight needed');return}
 HADD.push({ticker:t,weight:w/100,sleeve:document.getElementById('nS').value,name:document.getElementById('nN').value||undefined,country:document.getElementById('nC').value||undefined,yf_symbol:document.getElementById('nY').value||undefined,price:parseFloat(document.getElementById('nP').value)||undefined});
 const tb=document.querySelector('#htab tbody');const tr=document.createElement('tr');tr.innerHTML=`<td><b>${t}</b> <span class="small g">new</span></td><td>${document.getElementById('nS').value}</td><td class="n mut">—</td><td class="n mut">—</td><td class="n">${w.toFixed(1)} %</td><td></td><td></td>`;tb.appendChild(tr);
 ['nT','nW','nN','nC','nY','nP'].forEach(i=>document.getElementById(i).value='')}
function hPayload(){if(HMODE!=='edit'&&HIMPORT)return {...HIMPORT,full:true,as_of:document.getElementById('hDate').value,normalise:document.getElementById('hNorm').checked};
 const px=t=>{const a=document.querySelector('.hpx[data-t="'+t+'"]'),b=document.querySelector('.havg[data-t="'+t+'"]');const o={};if(a&&a.value)o.price=parseFloat(a.value);if(b&&b.value)o.avg_cost=parseFloat(b.value);return o};
 const edits=[...document.querySelectorAll('.hw')].filter(i=>!HREM.has(i.dataset.t)).map(i=>({ticker:i.dataset.t,weight:parseFloat(i.value)/100,...px(i.dataset.t)}));
 HREM.forEach(t=>edits.push({ticker:t,op:'remove',...px(t)}));HADD.forEach(e=>edits.push(e));
 return {edits,cash:parseFloat(document.getElementById('hCash').value)/100,as_of:document.getElementById('hDate').value,normalise:document.getElementById('hNorm').checked}}
async function hPost(path,body){if(!TOK)await ping();let d=null;for(let i=0;i<25;i++){try{const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Expanse-Token':TOK},body:JSON.stringify(body)});d=await r.json()}catch(e){d={error:'server restarting',retry:true}}
 if(d&&d.error&&(d.retry||d.error.includes('token'))){await new Promise(z=>setTimeout(z,1500));await ping();continue}break}return d}
async function hPreview(){const d=await hPost('/api/holdings/preview',hPayload());const el=document.getElementById('hPrev');el.style.display='block';
 if(d.error){el.innerHTML='<b class="b">'+esc2(d.error)+'</b>';return}
 el.innerHTML=`<b>Preview</b> <span class="small mut">as of ${esc2(d.as_of)} · total ${(d.total*100).toFixed(1)}%</span>`+
  (d.changes.length?'<ul>'+d.changes.map(c=>'<li>'+esc2(c)+'</li>').join('')+'</ul>':'<p class="mut">No changes.</p>')+
  (d.warnings.concat(d.notes).map(w=>'<div class="flag w">'+esc2(w)+'</div>').join(''))+
  (d.changes.length?`<div style="margin-top:8px">Reason (journal): <input id="hReason" placeholder="e.g. trimmed __EX_TRADE__" style="width:340px"> <button class="ok" onclick="hSave()">Save holdings</button></div>`:'')}
async function hSave(){const b={...hPayload(),reason:document.getElementById('hReason').value||undefined};const d=await hPost('/api/holdings/save',b);
 if(d.error){alert(d.error);return}document.getElementById('hPrev').innerHTML='<b class="g">Saved.</b> Snapshot '+esc2(d.snapshot||'')+'. Drift, performance, stress and pages are being recomputed (≈30 s); this page reloads.';setTimeout(()=>location.reload(),30000)}
async function hParse(){HMODE='paste';hTextPreview(document.getElementById('hText').value)}
async function hTextPreview(txt){const d=await hPost('/api/holdings/parsetext',{text:txt});if(d.error){alert(d.error);return}
 HIMPORT={edits:d.edits,cash:d.cash};hShowParsed(d)}
function hShowParsed(d){const el=document.getElementById('hPrev');el.style.display='block';
 el.innerHTML='<b>Read '+d.edits.length+' positions</b>'+(d.cash!=null?' · cash '+(d.cash*100).toFixed(1)+'%':'')+
  (d.unmatched&&d.unmatched.length?'<div class="flag w">Not recognised (fix the text and read again, or add in tab 1): '+esc2(d.unmatched.join(' · '))+'</div>':'')+
  '<table class="small" style="margin-top:6px">'+d.edits.map(e=>'<tr><td>'+esc2(e.ticker)+'</td><td class="n">'+(e.weight*100).toFixed(1)+'%</td></tr>').join('')+'</table>'+
  '<div style="margin-top:8px"><button onclick="hWeights()" title="same names, nothing traded: save these exact weights as the new snapshot; no trades logged">Save as weights only (no trades)</button> '+
  '<button onclick="hPreview()">Preview as trades (full import)</button></div>'}
async function hWeights(){if(!HIMPORT){alert('read a list or screenshot first');return}
 const d=await hPost('/api/holdings/weights',{edits:HIMPORT.edits,cash:HIMPORT.cash});const el=document.getElementById('hPrev');el.style.display='block';
 el.innerHTML=d.ok?'<div class="flag g">'+d.n+' weights saved (snapshot '+esc2(d.as_of)+', no trades logged). Drift, performance and stress update in the background; reload in ~30 s.</div>'
  :'<div class="flag b">Not saved: '+esc2(d.error||'error')+'</div>'}
async function hUpload(){const f=document.getElementById('hFile').files[0];if(!f){alert('choose an image');return}if(!TOK)await ping();
 document.getElementById('hUpMsg').textContent='reading…';HMODE='img';
 const r=await fetch('/api/holdings/upload',{method:'POST',headers:{'Content-Type':f.type||'image/png','X-Expanse-Token':TOK},body:f});const d=await r.json();
 document.getElementById('hUpMsg').textContent=d.error?d.error:('read '+d.edits.length+' positions from '+d.file);if(d.error)return;HIMPORT={edits:d.edits,cash:d.cash};hShowParsed(d)}

/* saved filters + mobile card labels */
function filtSave(tid,q){try{localStorage.setItem('xf-filt-'+location.pathname+'#'+tid,q)}catch(e){}}
onReady(()=>{
 document.querySelectorAll('input.search').forEach(inp=>{const m=(inp.getAttribute('oninput')||'').match(/'([A-Za-z0-9_]+)'[)]/);if(!m)return;const tid=m[1];
  const v=localStorage.getItem('xf-filt-'+location.pathname+'#'+tid);if(v){inp.value=v;filt(inp,tid)}inp.addEventListener('input',()=>filtSave(tid,inp.value))});
 const cb=document.getElementById('bigOnly');if(cb){const k='xf-chk-'+location.pathname;if(localStorage.getItem(k)==='1'){cb.checked=true;cb.onchange()}cb.addEventListener('change',()=>localStorage.setItem(k,cb.checked?'1':'0'))}
 document.querySelectorAll('table.sort').forEach(t=>{const hs=[...t.querySelectorAll('thead th')].map(h=>h.innerText.trim());if(hs.length<5||t.classList.contains('nocards'))return;t.classList.add('cards');
  t.querySelectorAll('tbody tr').forEach(r=>[...r.cells].forEach((c,i)=>{if(hs[i])c.dataset.l=hs[i]}))});
 const tb=!location.hash&&localStorage.getItem('xf-tab-'+location.pathname);if(tb){const b=document.querySelector(`.tabs button[data-t="${tb}"]`);if(b)b.click()}
 document.querySelectorAll('.tabs button').forEach(b=>b.addEventListener('click',()=>localStorage.setItem('xf-tab-'+location.pathname,b.dataset.t)));
 if(window.XP){const v=localStorage.getItem('xf-xpv');const b=v&&document.querySelector(`.seg[data-v="${v}"]`);if(b)xpView(v,b);
  document.querySelectorAll('.seg').forEach(b=>b.addEventListener('click',()=>localStorage.setItem('xf-xpv',b.dataset.v)))}
});

let SERVE=false,JT=null,LASTRUN={},TOK='';const SRV='http://127.0.0.1:8765';
async function ping(){try{const r=await fetch('/api/ping',{cache:'no-store'});if(r.ok){const d=await r.json();TOK=d.token||'';SERVE=true;document.documentElement.classList.add('serving');jobsPoll()}}catch(e){}}
if(location.protocol.startsWith('http'))onReady(ping);
/* opened as a file: if the dashboard server is running, switch to the live page (same page, same tab) */
if(location.protocol==='file:'){const i=location.pathname.lastIndexOf('/ui/');if(i>=0){const rel=location.pathname.slice(i+4)+location.hash;
 fetch(SRV+'/api/ping',{mode:'no-cors',cache:'no-store'}).then(()=>location.replace(SRV+'/'+rel)).catch(()=>{})}}
async function act(action,extra){extra=extra||{};const agent=action.startsWith('agent_');
 const label=(extra.ticker?extra.ticker+': ':'')+action.replace('agent_','agent: ');
 if(agent&&!confirm('Run '+label+' with OpenCode?\\n\\nThis starts an agent job (minutes, uses model credits). Agent jobs run one at a time.'))return;
 if(!agent&&['refresh_all','gsheet_all'].includes(action)&&!confirm(label+' — run now?'))return;
 if(!TOK)await ping();
 let d=null;for(let attempt=0;attempt<25;attempt++){
  try{const r=await fetch('/api/run',{method:'POST',headers:{'Content-Type':'application/json','X-Expanse-Token':TOK},body:JSON.stringify({action,...extra})});d=await r.json()}
  catch(e){d={error:'server restarting',retry:true}}
  if(d&&d.error&&(d.retry||d.error.includes('token'))){if(attempt===0)efBanner('Dashboard server is updating, your click will go through in a few seconds…','');await new Promise(z=>setTimeout(z,1600));try{await ping()}catch(e){};continue}break}
 if(!d||d.error){efBanner('Not started: '+((d&&d.error)||'no reply from the dashboard server'),'b');return null}
 document.getElementById('jobs').classList.add('on');WATCH[d.id]={label,extra};jobsPoll();return d.id}
let WATCH={};
function efBanner(msg,cls){let b=document.getElementById('efBanner');if(!b){b=document.createElement('div');b.id='efBanner';b.className='efbanner';document.body.appendChild(b)}
 b.className='efbanner '+(cls||'');b.innerHTML=esc2(msg)+' <button onclick="this.parentNode.remove()">×</button>';if(cls!=='b')setTimeout(()=>{if(b.parentNode)b.remove()},6000)}
function jobsToggle(){document.getElementById('jobs').classList.toggle('on');jobsPoll()}
function esc2(s){return String(s??'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))}
async function jobsPoll(){if(!SERVE)return;clearTimeout(JT);try{const r=await fetch('/api/jobs',{cache:'no-store'});const d=await r.json();
 const act=d.jobs.filter(j=>['running','queued'].includes(j.status)).length;
 document.getElementById('jobsBtn').textContent=act?`Jobs (${act})`:'Jobs';
 document.getElementById('jobsNote').textContent=d.agent_busy?'agent busy':'';
 document.getElementById('jobsList').innerHTML=d.jobs.length?d.jobs.map(j=>`<div class="job"><b>${esc2(j.label)}</b> <span class="st-${j.status}">${j.status}${j.rc!=null&&j.rc!==0?' ('+j.rc+')':''}</span> <span class="small mut">${j.duration!=null?Math.round(j.duration)+'s':''} · ${esc2(j.kind)}</span>${j.args&&j.args.ticker?` · <a href="/c/${j.args.ticker}.html">open</a>`:''}<pre>${esc2((j.log||[]).join('\\n'))}</pre></div>`).join(''):'<div class="small mut">No jobs yet.</div>';
 let reload=false;d.jobs.forEach(j=>{if(LASTRUN[j.id]&&['running','queued'].includes(LASTRUN[j.id])&&['done','failed'].includes(j.status)){
   if(j.status==='failed'){const last=(j.log||[]).filter(x=>x&&!x.startsWith('[dashboard')).slice(-1)[0]||'';efBanner('Failed: '+j.label+' — '+last,'b');if(WATCH[j.id]&&WATCH[j.id].row)WATCH[j.id].row.style.opacity=''}
   else{efBanner('Done: '+j.label,'g');reload=true}}
  LASTRUN[j.id]=j.status});
 if(reload&&!document.querySelector('.actions.on'))setTimeout(()=>location.reload(),600);
 JT=setTimeout(jobsPoll,act?1500:8000)}catch(e){JT=setTimeout(jobsPoll,10000)}}
function menu(el){el.closest('.actions').classList.toggle('on')}
document.addEventListener('click',e=>{document.querySelectorAll('.more.on').forEach(a=>{if(!a.contains(e.target))a.classList.remove('on')});document.querySelectorAll('.actions.on').forEach(a=>{if(!a.contains(e.target))a.classList.remove('on')})});
function copyCmd(s){navigator.clipboard.writeText(s);}

const PAL=["#5aa9ff","#c084fc","#3fb950","#d29922","#f85149","#39c5cf","#f778ba","#a5d6ff","#ffa657","#7ee787","#d2a8ff","#79c0ff","#ff7b72","#e3b341","#56d364","#8b949e","#b392f0","#ffab70","#85e89d","#f97583"];
let XPV='group',XPSEL=null;
function pc1(x){return x==null||isNaN(x)?'—':(x*100).toFixed(1)+'%'}
function cls(x){return x==null?'':(x>=.15?'g':(x>=.10?'w':'b'))}
function xpGroups(view){const N=XP.names,G={};
 const add=(k,w,n,share)=>{if(!w)return;(G[k]=G[k]||{w:0,names:[]});G[k].w+=w;G[k].names.push({...n,share:share??1})};
 N.forEach(n=>{
  if(view==='geo'||view==='ccy'){const src=view==='geo'?Object.fromEntries(Object.entries(XP.regions).map(([k,lab])=>[lab,n.geo[k]])):(n.ccy||{});
   let tot=0;for(const[k,sh]of Object.entries(src)){if(sh){add(k,n.w*sh,n,sh);tot+=sh}}
   if(tot<0.9995)add('Unallocated',n.w*(1-tot),n,1-tot)}           /* look-through remainder: shown, never hidden (2026-12-22) */
  else if(view==='top'){add(n.t,n.w,n,1)}
  else add(n[view]||'—',n.w,n,1)});
 if(view==='top'){const it=Object.entries(G).sort((a,b)=>b[1].w-a[1].w);if(it.length>10){const R={w:0,names:[]};it.slice(10).forEach(([k,g])=>{R.w+=g.w;R.names.push(...g.names);delete G[k]});G[`Rest (${R.names.length} names)`]=R}}
 if(XPSEL&&view==='group'){const sub={};(G[XPSEL]||{names:[]}).names.forEach(n=>{(sub[n.sector]=sub[n.sector]||{w:0,names:[]});sub[n.sector].w+=n.w;sub[n.sector].names.push(n)});return sub}
 return G}
function wavg(names,key){let s=0,w=0;names.forEach(n=>{const x=n[key];if(x!=null){const ww=n.w*(n.share||1);s+=ww*x;w+=ww}});return w?s/w:null}
let XPHI=null;
function xpRender(){const G=xpGroups(XPV);const items=Object.entries(G).sort((a,b)=>(a[0]==='Unallocated')-(b[0]==='Unallocated')||b[1].w-a[1].w);const tot=items.reduce((s,[,g])=>s+g.w,0)||1;
 const svg=document.getElementById('xpPie');let a0=-Math.PI/2,h='';const R=146,r=92,c=150;
 const col=(k,i)=>k==='Unallocated'?'#4a5568':PAL[i%PAL.length];
 items.forEach(([k,g],i)=>{const a1=a0+2*Math.PI*g.w/tot,lg=(a1-a0)>Math.PI?1:0;let x1=c+R*Math.cos(a0),y1=c+R*Math.sin(a0),x2=c+R*Math.cos(a1),y2=c+R*Math.sin(a1);
  if(g.w/tot>.9999){x2-=.01}
  const x3=c+r*Math.cos(a1),y3=c+r*Math.sin(a1),x4=c+r*Math.cos(a0),y4=c+r*Math.sin(a0);
  h+=`<path d="M${x1},${y1} A${R},${R} 0 ${lg} 1 ${x2},${y2} L${x3},${y3} A${r},${r} 0 ${lg} 0 ${x4},${y4} Z" fill="${col(k,i)}" data-k="${k}" style="cursor:pointer;opacity:${XPHI&&XPHI!==k?.3:1}"></path>`;a0=a1});
 const vlab=({group:'Sector group',geo:'Geography (revenue)',country:'Country of origin',listing:'Listing',ccy:'Revenue currency',driver:'Economic driver',top:'Top positions'})[XPV];
 const sel=XPHI&&G[XPHI];const head=sel?XPHI:(XPSEL&&XPV==='group'?XPSEL:vlab);
 h+=`<text x="150" y="146" text-anchor="middle" fill="var(--fg)" font-size="${sel?20:14}" font-weight="700">${sel?pc1(sel.w):(head.length>20?head.slice(0,19)+'…':head)}</text>`
  +`<text x="150" y="166" text-anchor="middle" fill="var(--mut)" font-size="11.5">${sel?(head.length>24?head.slice(0,23)+'…':head):items.length+' groups · '+pc1(tot)}</text>`;
 svg.innerHTML=h;
 svg.querySelectorAll('path').forEach(p=>{p.onmousemove=e=>tip(e,p.dataset.k,G[p.dataset.k],tot);p.onmouseleave=()=>tipHide();p.onclick=()=>xpPick(p.dataset.k,G)});
 const t=document.getElementById('xpTable');t.innerHTML='<tr><th>Group</th><th class="n">Weight</th><th class="n">#</th><th>Names</th></tr>'+
  items.map(([k,g],i)=>{const ns=[...g.names].sort((a,b)=>b.w*(b.share||1)-a.w*(a.share||1)).map(n=>n.t);
   return `<tr data-k="${k}" class="${XPHI===k?'sel':''}" style="cursor:pointer"><td><span class="sw" style="background:${col(k,i)}"></span>${k}</td><td class="n"><b>${pc1(g.w)}</b></td><td class="n">${g.names.length}</td><td class="small mut">${k==='Unallocated'?'look-through remainder (no geography data, or regions not disclosed)':ns.slice(0,8).join(', ')+(ns.length>8?' …':'')}</td></tr>`}).join('')
  +`<tr><td class="small mut">Total</td><td class="n small mut">${pc1(tot)}</td><td></td><td></td></tr>`;
 t.querySelectorAll('tr[data-k]').forEach(tr=>tr.onclick=()=>xpPick(tr.dataset.k,G));
 document.getElementById('xpCrumb').innerHTML=(XPSEL&&XPV==='group'?`<a href="#" onclick="XPSEL=null;XPHI=null;xpRender();clearHold();return false">← all sector groups</a> `:'')
  +(XPHI?`<span>Showing <b>${XPHI}</b> · ${(G[XPHI]||{names:[]}).names.length} holdings · <a href="#" onclick="xpReset();return false">Reset</a></span>`:'');
 xpFactors()}
function xpReset(){XPHI=null;XPSEL=null;xpRender();clearHold();document.getElementById('xpPanel').innerHTML='<div class="mut small">Select a slice to see the names inside.</div>'}
function xpPick(k,G){if(XPHI===k){xpReset();return}
 if(XPV==='group'&&!XPSEL){const g=G[k];XPSEL=k;XPHI=null;xpRender();xpPanel(k,g);xpFilter(k,g);return}
 XPHI=k;xpRender();xpPanel(k,G[k]);xpFilter(k,G[k])}
function xpFilter(k,g){const tb=document.querySelector('#hold tbody');if(tb){const set=new Set((g||{names:[]}).names.map(n=>n.t));
  if(!set.size){clearHold();return}
  tb.querySelectorAll('tr').forEach(r=>{const tk=r.cells[0].innerText.trim().split(/\\s/)[0];r.style.display=set.has(tk)?'':'none'});
  document.getElementById('holdFilt').innerHTML=`filtered: <b>${k}</b> <a href="#" onclick="xpReset();return false">reset</a>`}}
function holdSleeve(k,b){document.querySelectorAll('#holdSl .seg').forEach(x=>x.classList.toggle('on',x===b));
 document.querySelectorAll('#hold tbody tr').forEach(r=>{r.dataset.slh=(k==='all'||r.dataset.sl===k)?'':'1';r.style.display=r.dataset.slh?'none':''})}
function holdSort(k){const tb=document.querySelector('#hold tbody');if(!tb)return;const rs=[...tb.rows];
 const col=h=>[...document.querySelectorAll('#hold thead th')].findIndex(x=>x.textContent.trim()===h);
 const num=(r,i)=>{const v=r.cells[i]&&r.cells[i].dataset.v;return v===undefined||v===''?-1e9:parseFloat(v)};
 let f;if(k==='w'){const i=col('Weight');f=r=>-num(r,i)}else if(k==='q'){const i=col('Quality');f=r=>-num(r,i)}
 else if(k==='sp'){f=r=>-parseFloat(r.dataset.sp||-1)}else if(k==='gap'){f=r=>parseFloat(r.dataset.gap||99)}else{const i=col('Blended 5y');f=r=>-num(r,i)}
 rs.sort((a,b)=>f(a)-f(b)).forEach(r=>tb.appendChild(r))}
function clearHold(){document.querySelectorAll('#hold tbody tr').forEach(r=>r.style.display='');const f=document.getElementById('holdFilt');if(f)f.innerHTML=''}
function xpPanel(k,g){if(!g)return;const ns=[...g.names].sort((a,b)=>b.w*(b.share||1)-a.w*(a.share||1));
 document.getElementById('xpPanel').innerHTML=`<b>${k}</b> <span class="mut small">${pc1(ns.reduce((s,n)=>s+n.w*(n.share||1),0))} of portfolio</span><table class="small" style="margin-top:6px"><tr><th>Name</th><th class="n">Wt in group</th><th class="n">You 5y</th><th class="n">CIO 5y</th><th class="n">Q</th></tr>`+
  ns.map(n=>`<tr><td><a href="c/${n.t}.html">${n.t}</a> <span class="mut">${(n.n||'').slice(0,22)}</span></td><td class="n">${pc1(n.w*(n.share||1))}${(n.share||1)<1?` <span class="mut">(${Math.round(n.share*100)}%)</span>`:''}</td><td class="n">${pc1(n.d5)}</td><td class="n">${pc1(n.c5)}</td><td class="n">${n.q==null?'—':n.q.toFixed(0)}</td></tr>`).join('')+'</table>'}
function xpView(v,b){XPV=v;XPSEL=null;XPHI=null;document.querySelectorAll('.segs .seg').forEach(x=>x.classList.toggle('on',x===b));xpRender();
 document.getElementById('xpPanel').innerHTML='<div class="mut small">Select a slice to see the names inside.</div>';clearHold()}
function xpConc(){const w=XP.names.map(n=>n.w).sort((a,b)=>b-a),s=w.reduce((a,b)=>a+b,0)||1,top=k=>w.slice(0,k).reduce((a,b)=>a+b,0)/s,hhi=w.reduce((a,x)=>a+(x/s)**2,0);
 return `<div class="small" style="margin-bottom:8px">Concentration: top-5 <b>${pc1(top(5))}</b> · top-10 <b>${pc1(top(10))}</b> · effective # names <b>${(1/hhi).toFixed(1)}</b> of ${w.length}</div>`}
function xpFactors(){const N=XP.names,F={};N.forEach(n=>n.factors.forEach(f=>{(F[f]=F[f]||{w:0,names:[]});F[f].w+=n.w;F[f].names.push(n.t)}));
 let china=N.reduce((s,n)=>s+n.w*(n.china||0),0);F['China revenue (look-through)']={w:china,names:N.filter(n=>n.china).map(n=>n.t)};
 const mx=Math.max(...Object.values(F).map(f=>f.w),.01);
 document.getElementById('xpFactors').innerHTML=xpConc()+Object.entries(F).sort((a,b)=>b[1].w-a[1].w).map(([k,f])=>`<div class="fbar" title="${f.names.join(', ')}"><span>${k}</span><div class="bar"><i style="width:${100*f.w/mx}%"></i></div><span class="n">${pc1(f.w)}</span></div>`).join('')}
function tip(e,k,g,tot){let d=document.getElementById('tip');if(!d){d=document.createElement('div');d.id='tip';d.className='tip';document.body.appendChild(d)}
 const ns=[...g.names].sort((a,b)=>b.w*(b.share||1)-a.w*(a.share||1)).slice(0,6).map(n=>n.t).join(', ');
 d.innerHTML=`<b>${k}</b><br>${pc1(g.w)} of portfolio (${(100*g.w/tot).toFixed(0)}% of chart)<br><span class="mut">${ns}${g.names.length>6?'…':''}</span>`;d.style.display='block';d.style.left=(e.clientX+14)+'px';d.style.top=(e.clientY+10)+'px'}
function tipHide(){const d=document.getElementById('tip');if(d)d.style.display='none'}
onReady(()=>{if(window.XP)xpRender()});

function sortTable(th){const t=th.closest('table'),i=[...th.parentNode.children].indexOf(th),b=t.tBodies[0];
const asc=th.dataset.s!=='a';[...t.querySelectorAll('th')].forEach(x=>delete x.dataset.s);th.dataset.s=asc?'a':'d';
const num=v=>{const m=(v||'').replace(/[,%€$]/g,'').match(/-?\\d+(\\.\\d+)?/);return m?parseFloat(m[0]):NaN};
[...b.rows].sort((r1,r2)=>{const a=r1.cells[i].dataset.v??r1.cells[i].innerText,c=r2.cells[i].dataset.v??r2.cells[i].innerText;
const x=num(a),y=num(c);let r=(!isNaN(x)&&!isNaN(y))?x-y:a.localeCompare(c);return asc?r:-r}).forEach(r=>b.appendChild(r))}
document.addEventListener('click',e=>{if(e.target.tagName==='TH'&&e.target.closest('table.sort'))sortTable(e.target)});
function tab(id,btn){const p=btn.closest('.tabwrap');p.querySelectorAll('.tab').forEach(x=>x.classList.toggle('on',x.id===id));
p.querySelectorAll('.tabs button').forEach(x=>x.classList.toggle('on',x===btn));history.replaceState(null,'','#'+id)}
onReady(()=>{const h=location.hash.slice(1);if(h){const b=document.querySelector(`.tabs button[data-t="${h}"]`);if(b)b.click()}
});
function theme(){const r=document.documentElement;r.dataset.theme=r.dataset.theme==='light'?'dark':'light';localStorage.setItem('xf-theme',r.dataset.theme)}
function sideToggle(){const r=document.documentElement;r.classList.toggle('sidemin');localStorage.setItem('xf-side',r.classList.contains('sidemin')?'min':'')}
document.addEventListener('keydown',e=>{if(e.key==='/'&&!/input|textarea|select/i.test(document.activeElement.tagName)){e.preventDefault();const q=document.getElementById('gq');if(q)q.focus()}});
function cp(s){navigator.clipboard.writeText(s).then(()=>{const o=document.getElementById('cpok');if(o)o.innerText='copied: '+s})}
function refreshCmd(v){return v.split(/\\s+/).filter(Boolean).map(t=>'uv run expanse price '+t+' && uv run expanse unified '+t).join(' && ')+' && uv run expanse ui'}
function fill(t){const T=document.getElementById('ddt').value.trim(),N=document.getElementById('ddn').value.trim();
return t.replace('{REFRESH}',refreshCmd(T)).replace('{T1}',T.split(/\\s+/)[0]||'TICKER').replace('{T}',T||'TICKER').replace('{N}',N).trim()}
function renderTpl(){document.querySelectorAll('.tpl').forEach(c=>c.innerText=fill(c.dataset.t))}
function filt(inp,tid){const q=inp.value.toLowerCase();document.querySelectorAll('#'+tid+' tbody tr').forEach(r=>r.style.display=(!r.dataset.slh&&r.innerText.toLowerCase().includes(q))?'':'none')}
"""
JS += _TIPJS

NAV_GROUPS = [
    ("Portfolio", [("index.html", "Portfolio", "▦"), ("speculative.html", "Speculative", "◈"), ("holdings.html", "Edit holdings", "✎"),
                   ("builds.html", "Builds", "⧉"), ("perf.html", "Performance", "↗"), ("stress.html", "Stress", "⚡")]),
    ("Analysis", [("models.html", "DCF models", "∑"), ("quality.html", "Quality", "★"), ("watchlist.html", "Watchlist", "◎"), ("fit.html", "Fit", "⊕")]),
    ("Research", [("corner.html", "Portfolio Corner", "✉"), ("news.html", "News", "☰"), ("monitors.html", "Monitors", "◉"), ("changes.html", "Changes", "Δ"),
                  ("decisions.html", "CIO proposals", "✓"), ("reports.html", "Reports & journal", "▤")]),
    ("System", [("framework.html", "Investing framework", "§"), ("freshness.html", "Freshness & calendar", "◷"), ("dd.html", "DD centre", "⚙"),
                ("guide.html", "Guide", "?")]),
]
NAV = [(h, n) for _, items in NAV_GROUPS for h, n, _i in items]          # kept for compatibility
READER_BANNER = ""
READER = False            # True while building the read-only Reader edition (expanse reader)
READER_XLSX = "xlsx"      # Reader: Excel folder, a random name per build (xlsx/<token>), linked only from encrypted pages
READER_GROUPS = [
    ("Portfolio", [("index.html", "Portfolio", "▦"), ("speculative.html", "Speculative", "◈"), ("builds.html", "Reference builds", "⧉"),
                   ("perf.html", "Performance", "↗"), ("stress.html", "Stress", "⚡")]),
    ("Analysis", [("models.html", "DCF models", "∑"), ("quality.html", "Quality", "★"), ("watchlist.html", "Watchlist", "◎")]),
    ("Research", [("monitors.html", "Monitors", "◉"), ("news.html", "News", "☰")]),
    ("About", [("framework.html", "Investing framework", "§"), ("kit.html", "Build your own", "🧭"), ("guide.html", "Navigator guide", "?"),
               ("about.html", "About & disclaimers", "ⓘ")]),
]
NAV_MORE: list = []
# phone bottom tab bar (≤760px; replaces the ☰ button). The last tab opens the full menu (every page, Log out).
TABS_PRIVATE = [("index.html", "Portfolio", "▦"), ("speculative.html", "Specs", "◈"), ("watchlist.html", "Watchlist", "◎"), ("monitors.html", "Monitors", "◉")]
TABS_READER = [("index.html", "Portfolio", "▦"), ("speculative.html", "Specs", "◈"), ("watchlist.html", "Watchlist", "◎"), ("models.html", "DCFs", "∑"),
               ("quality.html", "Quality", "★")]       # You 2026-12-21: Watch added, Models and Quality kept (6 tabs incl. Menu)


def _tabbar(pre: str, active: str) -> str:
    a = [f"<a href='{pre}{h}' class='{'on' if h == active else ''}'><i>{ic}</i><span>{n}</span></a>"
         for h, n, ic in (TABS_READER if READER else TABS_PRIVATE)]
    a.append("<a href='#' onclick=\"document.documentElement.classList.toggle('sideopen');return false\"><i>☰</i><span>Menu</span></a>")
    return f"<nav class='tabbar{' six' if len(a) > 5 else ''}'>{''.join(a)}</nav>"


# ------------------------------------------------------------------ helpers

def needs_update(t: str, v: dict | None = None) -> str | None:
    """Single flag (borrowed from the Muse app): why a held/watched name's model is incomplete, or None."""
    d = company_dir(t)
    if not d.exists():
        return "no research folder yet"
    if (d / "outcomes.yaml").exists() or (d / "speculative.yaml").exists():
        return None
    try:   # holding companies: the holdco_nav engine run IS the decision model (your DCF structures do not fit a holdco)
        if (yaml.safe_load((d / "assumptions.yaml").read_text()) or {}).get("variant") == "holdco_nav" and (d / "runs").exists():
            return None
    except Exception:  # noqa: BLE001
        pass
    if not (d / "unified.yaml").exists():
        return "engine only (no unified DCF)" if (d / "runs").exists() else "no model run yet"
    return None


def _needs_update_note(rows: list[dict]) -> str:
    nu = [(r["ticker"], r.get("weight") or 0, needs_update(r["ticker"])) for r in rows if r.get("held") and needs_update(r["ticker"])]
    if not nu:
        return ""
    return (f"<p class='small'><span class='pill watch'>Needs update</span> {len(nu)} holdings, {pc(sum(w for _, w, _ in nu), 0)} of the portfolio, "
            "have no full model yet and are left out of the weighted returns above: "
            + ", ".join(f"<a href='c/{esc(t)}.html' title='{esc(why)}'>{esc(t)}</a>" if company_dir(t).exists() else f"<span title='{esc(why)}'>{esc(t)}</span>"
                        for t, _, why in nu) + ".</p>")


def _model_cell(t: str, v: dict) -> str:
    why = needs_update(t, v)
    if why:
        return f"<span class='pill watch' title='{esc(why)}'>Needs update</span>"
    return esc(v.get('model') or 'no run')


def esc(x) -> str:
    return html.escape("" if x is None else str(x))


def pc(x, d=1, sign=False):
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return "—"
    return f"{x * 100:+.{d}f}%" if sign else f"{x * 100:.{d}f}%"


def nm(x, d=1):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "—"
    return f"{x:,.{d}f}"


def ret_cls(x):
    if x is None:
        return ""
    return "g" if x >= HURDLE else ("w" if x >= 0.10 else "b")


def td_ret(x, d=1):
    v = "" if x is None else f"{x:.6f}"
    return f'<td class="n {ret_cls(x)}" data-v="{v}">{pc(x, d)}</td>'


def _opt_names() -> list[str]:
    from .settings import speculative_tickers
    return speculative_tickers()


def examples(s: str, neutral: bool = False) -> str:
    """Fill example placeholders from settings.yaml (examples: ticker, ticker2, yahoo_non_us, trade, paste lines).
    neutral=True (public, unencrypted Navigator files): fixed made-up examples, so no real ticker or trade leaks."""
    from .settings import get
    e = {"ticker": "ACME", "ticker2": "ACME", "yahoo_non_us": "ACME.TO", "trade": "trimmed ACME after Q3",
         "paste_line": "ACME 6.2%", "paste_line2": "Acme Corp 6,8"} if neutral else get()["examples"]
    t = e.get("ticker", "ACME")
    return (s.replace("__EX_T__", t).replace("__EX_TRADE__", e.get("trade") or f"{t} after Q3").replace("__EX_T2__", e.get("ticker2") or t)
             .replace("__EX_Y__", e.get("yahoo_non_us") or f"{t}.TO").replace("__EX_P1__", e.get("paste_line") or f"{t} 6.2%")
             .replace("__EX_P2__", e.get("paste_line2") or "Acme Corp 6,8"))


def page(title: str, body: str, active: str = "", depth: int = 0) -> str:
    return examples(display(_page(title, body, active, depth)))


def _page(title: str, body: str, active: str = "", depth: int = 0) -> str:
    pre = "../" * depth
    side = []
    for grp, items in (READER_GROUPS if READER else NAV_GROUPS):
        side.append(f"<div class='sg'>{grp}</div>")
        side += [f'<a href="{pre}{h}" class="{"on" if h == active else ""}"><i>{ic}</i><span>{n}</span></a>' for h, n, ic in items]
    built = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    from .pwa import REGISTER_JS, head_tags
    return (f"<!doctype html><html data-theme='dark'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1,viewport-fit=cover'>"
            f"<title>{esc(title)} · {'Expanse Navigator Edition' if READER else 'Expanse Navigator'}</title><link rel='stylesheet' href='{pre}assets/app.css'>"
            + head_tags(pre, READER) +
            f"<script>window.EF_PRE={json.dumps(pre)};(function(){{try{{var t=localStorage.getItem('xf-theme');document.documentElement.dataset.theme=t==='light'?'light':'dark';"
            f"if(localStorage.getItem('xf-side')==='min')document.documentElement.classList.add('sidemin')}}catch(e){{}}}})();{REGISTER_JS}</script>"
            f"<script src='{pre}assets/app.js'></script><script src='{pre}assets/search.js'></script></head><body{' class=reader' if READER else ''}>"
            f"<aside class='side' id='side'><div class='sbrand'><a href='{pre}index.html'><b>Expanse</b> Navigator{' <span class=small>Edition</span>' if READER else ''}</a>"
            f"<button class='sbtn' onclick='sideToggle()' title='collapse / expand the sidebar'>⟨</button></div>"
            f"<nav class='snav'>{''.join(side)}"
            + ("<a href='#' class='logout' onclick=\"try{localStorage.removeItem('staticrypt_passphrase');localStorage.removeItem('staticrypt_expiration')}catch(e){};"
               "location.href=(window.EF_PRE||'')+'index.html';return false\" title='forget the password on this device'><i>⎋</i><span>Log out</span></a>" if READER else "")
            + f"</nav><div class='sfoot small mut'>{'edition built' if READER else 'built'} {built}</div></aside>"
            f"<div class='wrap'><header class='top'><button class='hamb' onclick=\"document.documentElement.classList.toggle('sideopen')\" title='menu'>☰</button>"
            f"<div class='gsearch'><input id='gq' placeholder='Search…' title='Search holdings and watchlist (press /)' aria-label='Search holdings and watchlist' autocomplete='off' "
            f"oninput='gsSearch(this.value)' onkeydown='gsKey(event)' onfocus='gsSearch(this.value)'><div id='gres' class='gres'></div></div>"
            f"<span class='sp'></span>"
            + ("" if READER else f"<span class='srv' id='srvBar'><button onclick='jobsToggle()' id='jobsBtn' title='Background jobs started from the buttons: status and live log'>Jobs</button></span>")
            + f"<a class='guide-link' href='{pre}guide.html' title='How to read this dashboard'>? Guide</a>"
            f"<button class='tbtn' onclick='theme()' title='light / dark'>◐</button></header>"
            + ("" if READER else f"<div id='jobs' class='jobs'><div class='jh'><b>Jobs</b><span class='sp'></span><span class='small mut' id='jobsNote'></span><button onclick='jobsToggle()'>×</button></div><div id='jobsList'></div></div>")
            + (f"<div class='rbanner' onclick=\"this.classList.toggle('open')\">{READER_BANNER}</div>" if READER else "")
            + f"<main>{body}</main></div>{_tabbar(pre, active)}<div class='scrim' onclick=\"document.documentElement.classList.remove('sideopen')\"></div></body></html>")


def load_yaml(p: Path):
    try:
        return yaml.safe_load(p.read_text()) if p.exists() else None
    except Exception:  # noqa: BLE001
        return None


def latest_runs(t: str) -> tuple[dict | None, dict | None, str | None, str | None]:
    """(unified results, engine results, unified run dir name, engine run dir name)."""
    rd = company_dir(t) / "runs"
    if not rd.exists():
        return None, None, None, None
    dirs = sorted(p for p in rd.iterdir() if (p / "results.json").exists())
    uni = [p for p in dirs if "_unified" in p.name]
    eng = [p for p in dirs if "_unified" not in p.name and "_outcomes" not in p.name and "_speculative" not in p.name]
    u = _legacy_upgrade(json.loads((uni[-1] / "results.json").read_text())) if uni else None
    e = _legacy_upgrade(json.loads((eng[-1] / "results.json").read_text())) if eng else None
    return u, e, (uni[-1].name if uni else None), (eng[-1].name if eng else None)


def views(u: dict | None, e: dict | None) -> dict:
    """The three views (5y EUR and long-run) for a company."""
    out = {"user5": None, "userLR": None, "cio5": None, "cioLR": None, "eng5": None, "value": None, "upside": None,
           "p15": None, "bz15": None, "conf": None, "model": None, "price": None, "ccy": None, "q": None, "flags": []}
    if u:
        w = u["weighted"]["central"]
        cio = u.get("cio_view") or (u.get("three_way") or {}).get("cio_view") or {}
        out.update(user5=w.get("cagr_5y_eur"), userLR=u.get("irr_long_run_eur"),
                   cio5=cio.get("cagr_5y_eur", w.get("cagr_5y_eur")) if cio and "error" not in cio else w.get("cagr_5y_eur"),
                   cioLR=cio.get("irr_long_run_eur", u.get("irr_long_run_eur")) if cio and "error" not in cio else u.get("irr_long_run_eur"),
                   value=w.get("value_today"), upside=w.get("upside_to_value"), p15=(u.get("monte_carlo") or {}).get("p_gt_hurdle_5y"),
                   bz15=(u.get("buyzone") or {}).get("price_for_15pct"), conf=(u.get("confidence") or {}).get("final"),
                   model="unified", price=(u.get("market") or {}).get("price"), ccy=(u.get("market") or {}).get("currency"),
                   q=u.get("quality_score"), flags=u.get("flags") or [], has_cio=bool(cio and cio.get("items")))
        eng = (u.get("three_way") or {}).get("expanse_engine") or {}
        out["eng5"] = eng.get("central_5y_eur")
    if e:
        out["eng5"] = out["eng5"] if out["eng5"] is not None else e["weighted"]["central"]["cagr_5y_eur"]
        if not u:
            w = e["weighted"]["central"]
            out.update(user5=None, cio5=None, value=w.get("value_today"), upside=w.get("upside_to_value"),
                       p15=(e.get("monte_carlo") or {}).get("p_gt_hurdle_5y"), bz15=(e.get("buyzone") or {}).get("price_for_15pct"),
                       conf=(e.get("confidence") or {}).get("final"), model="engine", price=(e.get("market") or {}).get("price"),
                       ccy=(e.get("market") or {}).get("currency"), q=e.get("quality_score"), flags=e.get("flags") or [])
    # decision blend (the user 2026-12-22): the decision return for core / satellite names; views stay separate
    out.update(b5=None, bLR=None, bbz=None, bw={}, bnotes=[])
    t_ = ((u or {}).get("ticker") or (e or {}).get("ticker"))
    if t_ and (u or e):
        try:
            from .blend import blend as _bl
            B = _bl(t_, u, e)
            out.update(b5=B["r5"], bLR=B["lr"], bbz=B["buy_below"], bw=B["weights"], bnotes=B["notes"], bviews=B["views"])
        except Exception as ex:  # noqa: BLE001
            out["bnotes"] = [f"blend error: {type(ex).__name__}: {ex}"]
    return out


def status_of(t: str) -> dict:
    from .cli import STEPS
    d = company_dir(t)
    marks = {s: (bool(fn(d)) if d.exists() else False) for s, fn in STEPS}
    marks["unified"] = (d / "unified.yaml").exists()
    marks["sheet_tab"] = (d / "sheet_dcf.yaml").exists()
    return marks


# ------------------------------------------------------------------ SVG charts

def svg_lines(series: list[tuple[str, list[float], str]], years: list[int], h=220, w=640, pct_axis=True, title="") -> str:
    vals = [v for _, ys, _ in series for v in ys if v is not None and not math.isnan(v)]
    if not vals:
        return ""
    lo, hi = min(vals + [0]), max(vals)
    if hi - lo < 1e-9:
        hi = lo + 1
    pad = 34
    X = lambda i: pad + (w - pad - 8) * i / max(len(years) - 1, 1)  # noqa: E731
    Y = lambda v: 8 + (h - 30) * (1 - (v - lo) / (hi - lo))  # noqa: E731
    g = []
    for k in range(5):
        v = lo + (hi - lo) * k / 4
        g.append(f"<line x1='{pad}' x2='{w - 8}' y1='{Y(v):.1f}' y2='{Y(v):.1f}' stroke='var(--line)'/>"
                 f"<text x='2' y='{Y(v) + 4:.1f}' fill='var(--mut)' font-size='10'>{(v * 100 if pct_axis else v):.0f}{'%' if pct_axis else ''}</text>")
    for i, yv in enumerate(years):
        if i % 5 == 0 or i == len(years) - 1:
            g.append(f"<text x='{X(i) - 12:.1f}' y='{h - 4}' fill='var(--mut)' font-size='10'>{yv}</text>")
    for name, ys, col in series:
        pts = " ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(ys) if v is not None)
        g.append(f"<polyline fill='none' stroke='{col}' stroke-width='2' points='{pts}'><title>{esc(name)}</title></polyline>")
    leg = "".join(f"<span><i style='background:{c}'></i>{esc(n)}</span>" for n, _, c in series)
    return (f"<div><div class='small mut'>{esc(title)}</div><svg viewBox='0 0 {w} {h}' width='100%' style='max-width:{w}px'>{''.join(g)}</svg>"
            f"<div class='legend small'>{leg}</div></div>")


PALETTE = ["#5aa9ff", "#c084fc", "#3fb950", "#d29922", "#f85149", "#39c5cf", "#f778ba", "#a5d6ff", "#ffa657",
           "#7ee787", "#d2a8ff", "#79c0ff", "#ff7b72", "#e3b341", "#56d364", "#8b949e"]


def donut(items: list[tuple[str, float]], title: str = "", size: int = 220, max_items: int = 99) -> str:
    """Pie-like donut chart as inline SVG with a legend (no JS)."""
    items = [(k, v) for k, v in items if v and v > 0]
    if not items:
        return ""
    items.sort(key=lambda x: -x[1])
    if len(items) > max_items:
        other = sum(v for _, v in items[max_items - 1:])
        items = items[:max_items - 1] + [("Other", other)]
    tot = sum(v for _, v in items)
    cx = cy = size / 2
    R, r = size / 2 - 4, size / 2 - 40
    a0 = -math.pi / 2
    segs = []
    for i, (k, v) in enumerate(items):
        a1 = a0 + 2 * math.pi * v / tot
        large = 1 if a1 - a0 > math.pi else 0
        p = [(cx + R * math.cos(a0), cy + R * math.sin(a0)), (cx + R * math.cos(a1), cy + R * math.sin(a1)),
             (cx + r * math.cos(a1), cy + r * math.sin(a1)), (cx + r * math.cos(a0), cy + r * math.sin(a0))]
        if v / tot > 0.9999:
            p[1] = (p[1][0] - 0.01, p[1][1])
            p[2] = (p[2][0] - 0.01, p[2][1])
        d = (f"M{p[0][0]:.2f},{p[0][1]:.2f} A{R},{R} 0 {large} 1 {p[1][0]:.2f},{p[1][1]:.2f} "
             f"L{p[2][0]:.2f},{p[2][1]:.2f} A{r},{r} 0 {large} 0 {p[3][0]:.2f},{p[3][1]:.2f} Z")
        segs.append(f"<path d='{d}' fill='{PALETTE[i % len(PALETTE)]}'><title>{esc(k)}: {v / tot:.1%}</title></path>")
        a0 = a1
    leg = "".join(f"<div class='small'><i style='display:inline-block;width:10px;height:10px;border-radius:2px;background:{PALETTE[i % len(PALETTE)]};margin-right:6px'></i>"
                  f"{esc(k)} <span class='mut'>{v / tot:.1%}</span></div>" for i, (k, v) in enumerate(items))
    return (f"<div class='card'><h3>{esc(title)}</h3><div style='display:flex;gap:16px;align-items:center;flex-wrap:wrap'>"
            f"<svg viewBox='0 0 {size} {size}' width='{size}' height='{size}'>{''.join(segs)}</svg><div>{leg}</div></div></div>")


def bars(items: list[tuple[str, float]], fmt=lambda v: pc(v), maxv=None) -> str:
    if not items:
        return ""
    mx = maxv or max(v for _, v in items) or 1
    rows = "".join(f"<tr><td>{esc(k)}</td><td style='width:55%'><div class='bar'><i style='width:{100 * v / mx:.1f}%'></i></div></td>"
                   f"<td class='n'>{fmt(v)}</td></tr>" for k, v in items)
    return f"<table>{rows}</table>"


# ------------------------------------------------------------------ data

def collect() -> dict:
    from .holdings_io import load
    h = load(drift=True)
    pos = h.get("positions") or []
    wl = (h.get("watchlist") or []) + (h.get("candidates") or [])
    rows = []
    for p in pos + wl:
        t = p["ticker"]
        u, e, ur, er = latest_runs(t)
        v = views(u, e)
        from .sleeves import sector_group, size_flag, suggest
        sg = suggest(t, p, v)
        rows.append({**p, "held": p in pos, "researched": company_dir(t).exists(), "views": v, "u": u, "e": e, "urun": ur, "erun": er,
                     "sector_group": sector_group(p), "sleeve_sug": sg,
                     "size_flag": size_flag(float(p.get("weight") or 0), sg) if p in pos else None,
                     "status": status_of(t) if company_dir(t).exists() else {}})
    try:
        from . import portfolio as P
        rk = P.build_rankings(h)
        dep = P.deployment(h, rk)
        ex = P.exposures(h)
        flags = P.guidance_flags(h, rk)
    except Exception as ex_:  # noqa: BLE001
        rk, dep, ex, flags = {"core_satellite": [], "speculative": [], "unranked": []}, {}, {}, [f"portfolio error: {ex_}"]
    return {"h": h, "rows": rows, "rk": rk, "dep": dep, "ex": ex, "flags": flags}


# ------------------------------------------------------------------ pages

def _sug_badge(r: dict) -> str:
    s = r.get("sleeve_sug") or {}
    out = ""
    if s.get("mismatch"):
        out += f" <span class='pill' title='{esc('; '.join(s.get('reasons', [])))}'>rule: {esc(s.get('suggested'))}</span>"
    if s.get("near_core") and r.get("sleeve") == "satellite":
        out += " <span class='pill' title='satellite close to core: initial up to 7%'>near core</span>"
    if r.get("size_flag"):
        out += f" <span class='pill w' title='{esc(r['size_flag'])}'>size</span>"
    return out


_HOLD_CTX: dict = {}


def _hold_ctx() -> dict:
    """Per-build context for the holdings table: next results dates, 3M contribution, thresholds (cached per build)."""
    if _HOLD_CTX:
        return _HOLD_CTX
    from .extras import next_dates
    try:
        _HOLD_CTX["nd"] = next_dates()
    except Exception:  # noqa: BLE001
        _HOLD_CTX["nd"] = {}
    try:
        _HOLD_CTX["contrib"] = (json.loads((root() / "portfolio" / "perf.json").read_text()).get("contrib") or {}).get("3M") or {}
    except Exception:  # noqa: BLE001
        _HOLD_CTX["contrib"] = {}
    from .analytics import thresholds
    _HOLD_CTX["th"] = thresholds()
    return _HOLD_CTX


def hold_info(r: dict) -> dict:
    """Verdict, gap to buy-below, next results, thesis tests and Δ5y for one row (your model = the decision model)."""
    from . import verdict as V
    t, v = r["ticker"], r["views"]
    ctx = _hold_ctx()
    r5 = v.get("b5") if v.get("b5") is not None else (v.get("user5") if v.get("user5") is not None else v.get("eng5"))
    bz = v.get("bbz") if v.get("b5") is not None else v.get("bz15")
    dc = {"ret5": r5, "price": v.get("price"), "buy_below": bz}
    st, why = V.derived_status(t, r, dc, ctx["th"]["low_line"], ctx["th"]["hurdle"]) if company_dir(t).exists() else ("hold", "no research folder")
    gap = (v["price"] / bz - 1) if v.get("price") and bz else None
    p5, pd_ = V.prev_ret5(t) if company_dir(t).exists() else (None, None)
    return {"status": st, "why": why, "gap": gap, "next": ctx["nd"].get(t), "mh": V.monitor_health(t) if company_dir(t).exists() else {"status": "none", "names": []},
            "d5": (v["user5"] - p5) if (v.get("user5") is not None and p5 is not None) else None, "prev_date": pd_,
            "contrib": ctx["contrib"].get(t)}


def _vchip(st: str, why: str = "") -> str:
    from .verdict import STATUS
    lab, cls, desc = STATUS.get(st, (st, "", ""))
    lab = "Review" if st == "trim" else lab
    return f"<span class='vst {cls}' title='{esc((why + ' · ' if why else '') + desc)}'>{esc(lab)}</span>"


def _mdot(mh: dict) -> str:
    s = mh.get("status")
    if s in (None, "none"):
        return "<td class='mut' data-v='9'>—</td>"
    cls, lab, o = {"broken": ("b", "break signal", 0), "watch": ("w", "watch", 1), "ok": ("g", "on track", 2)}[s]
    tipx = f"{lab}: " + ", ".join(mh.get("names") or []) if mh.get("names") else lab
    return f"<td data-v='{o}' title='{esc(tipx)}'><span class='{cls}'>●</span> <span class='small mut'>{esc(lab)}</span></td>"


SHORT_SECTOR = {"Semiconductor equipment": "Semicap", "Electronic components": "Components", "Public safety technology": "Public safety",
                "Specialist distribution": "Distribution", "Medtech & life science": "Medtech", "Industrial technology": "Industrial tech",
                "Life-science tools": "Life-sci tools", "Infrastructure software": "Infra software", "E-commerce & fintech": "E-comm / fintech",
                "Internet retail & cloud": "Retail / cloud", "Industrial serial acquirer": "Serial acquirer", "Interactive media": "Internet media"}


def _xcell(val_html: str, cls: str = "", dv=None, extra: str = "", hm: bool = False) -> str:
    """Neutral cell; `cls` x-g / x-w / x-b only when an exception threshold is crossed."""
    return (f"<td class='n{' ' + cls if cls else ''}{' hm' if hm else ''}'" + (f" data-v='{dv}'" if dv is not None else "") + f"{extra}>{val_html}</td>")


def _gap_words(gap) -> str:
    if gap is None:
        return "—"
    if abs(gap) < 0.005:
        return "at buy price"
    return f"{abs(gap) * 100:.0f}% {'below' if gap < 0 else 'above'}"


def _qband(q) -> str:
    if q is None:
        return "—"
    band = "compounder" if q >= 80 else ("solid" if q >= 70 else "weaker")
    cls = " x-w" if q < 60 else ""
    return f"<span class='qb{cls}'>{q:.0f}</span> <span class='small mut'>{band}</span>"


def _date_y(d: str | None) -> str:
    try:
        x = dt.date.fromisoformat(str(d)[:10])
        return x.strftime("%-d %b %Y")
    except Exception:  # noqa: BLE001
        return "—"


def _tests_cell(mh: dict) -> str:
    tcls = {"broken": "x-b", "watch": "x-w"}.get(mh.get("status"), "")
    if mh.get("status") == "broken":
        tst = f"break · {mh.get('n_break')}<div class='tnames'>{esc(', '.join(mh.get('names') or []))}</div>"
    elif mh.get("status") == "watch":
        tst = f"watch · {mh.get('n_watch')}<div class='tnames'>{esc(', '.join(mh.get('names') or []))}</div>"
    else:
        tst = ""
    return f"<td class='small hm {tcls}' data-v='{ {'broken': 0, 'watch': 1, 'ok': 2}.get(mh.get('status'), 9)}'>{tst}</td>"


def _hold_cell(r: dict) -> str:
    t = r["ticker"]
    link = f"<a href='c/{t}.html'><b>{esc(t)}</b></a>" if company_dir(t).exists() else f"<b>{esc(t)}</b>"
    sec = SHORT_SECTOR.get(r.get("sector") or "", r.get("sector") or "")
    return (f"<td data-v='{esc(t)}'>{link} <span class='small mut'>{esc(r.get('sleeve'))}</span>"
            f"<div class='small mut hm'><span class='stag'>{esc(sec)}</span> {esc(r.get('name'))}</div></td>")


def hold_table(rows: list[dict], tid: str = "hold") -> str:
    """Core + satellite holdings (Portfolio page, 2026-12-22): the blended 5y is the decision number (ranking basis),
    the three views as a band, exception-only colour, verdict blank for hold. 10 columns by default; the rest in chips.
    Speculative names are in their own table (spec_table)."""
    from .analytics import thresholds
    th = thresholds()
    priv = not READER
    rows = [r for r in rows if r.get("sleeve") != "speculative"]
    T = lambda lab, tip, n=True, hm=False: f"<th class='{'n' if n else ''}{' hm' if hm else ''}' title='{esc(tip)}'>{lab}</th>"  # noqa: E731
    head = ("<tr><th>Holding</th>" + T("Weight", "share of the portfolio today (drifted with prices)")
            + T("Quality", "quality score 0-100 (the business, not the price): 80+ compounder, 70-79 solid, under 70 weaker; amber under 60", True, True)
            + T("Blended 5y", "the decision number: You 40 / CIO 40 / Engine 20 (80/20 with one decision model), confidence-weighted; yearly return over 5 years in EUR. The ranking uses it")
            + T("Model spread", "the three views on one line: blue You, purple CIO view, grey engine; tick = 15% hurdle. Amber = CIO and You differ by 5 points or more", False, True)
            + T("Long-run", "blended yearly return holding forever if the company delivers the models' cash flows (EUR)", True, True)
            + T("Price vs buy price", "today's price vs the price at which the blended return reaches 15% a year over 5 years")
            + T("Verdict", "blank = hold. Add = price at or below the buy price; Review = blended 5y under 10%; Thesis break", False)
            + T("Next results", "next scheduled results date (third-party calendar)", False, True)
            + T("Tests", "thesis tests written in advance: blank = on track; amber = watch (names shown); red = break signal", False, True)
            + T("You 5y", "your own model, today's facts") + T("CIO 5y", "your model with every CIO proposal applied")
            + T("Engine 5y", "independent Expanse model: a cross-check") + T("Beat 15%", "chance your 5-year return beats 15% (simulation over the user's cases)")
            + T("Buy below", "price at which the blended return reaches 15% a year, trading currency") + T("Price", "latest close, trading currency")
            + T("Value", "your model value per share, trading currency") + T("Confidence", "how much to trust the model (evidence, disclosure, forecastability)", False)
            + T("Blend weights", "effective weights You / CIO / Engine after confidence (and any ruled exclusion)", False)
            + (T("Δ 5y", "change in You 5y since the previous model run") + T("Contrib 3M", "contribution to the portfolio return over 3 months (EUR, approximate)") if priv else "")
            + "</tr>")
    body = []
    for r in rows:
        v, t = r["views"], r["ticker"]
        ccy = v.get("ccy") or ""
        I = hold_info(r)
        w = _xcell(pc(r.get("weight")), dv=r.get("weight") or 0)
        q = f"<td class='n hm' data-v='{v.get('q') or 0}'>{_qband(v.get('q'))}</td>"
        nd = I.get("next")
        ndc = (f"<td class='small hm' data-v='{esc(nd)}'>{_date_y(nd)}</td>" if nd else "<td class='mut hm' data-v='9999'>—</td>")
        tests = _tests_cell(I["mh"])
        n5 = v.get("user5")
        c5 = v.get("cio5") if v.get("has_cio") else n5
        e5 = v.get("eng5")
        b5 = v.get("b5") if v.get("b5") is not None else n5
        blr = v.get("bLR") if v.get("bLR") is not None else v.get("userLR")
        bw = v.get("bw") or {}
        wtxt = "/".join(f"{100 * bw.get(k, 0):.0f}" for k in (("decision", "engine") if "decision" in bw else ("owner", "cio", "engine")))
        notes = "; ".join(v.get("bnotes") or [])
        detail = (_xcell(pc(n5), dv=n5 if n5 is not None else -9) + _xcell(pc(c5), dv=c5 if c5 is not None else -9)
                  + _xcell(pc(e5), dv=e5 if e5 is not None else -9) + _xcell(pc(v.get("p15"), 0), dv=v.get("p15") or 0)
                  + _xcell(f"{nm(v.get('bbz'), 1)} <span class='small mut'>{esc(ccy)}</span>" if v.get("bbz") else "—", dv=v.get("bbz") or 0)
                  + _xcell(f"{nm(v.get('price'), 2)} <span class='small mut'>{esc(ccy)}</span>", dv=v.get("price") or 0)
                  + _xcell(f"{nm(v.get('value'), 1)} <span class='small mut'>{esc(ccy)}</span>" if v.get("value") else "—", dv=v.get("value") or 0)
                  + f"<td class='small'>{esc(v.get('conf') or '—')}</td><td class='small' title='{esc(notes)}'>{esc(wtxt)}{' *' if notes else ''}</td>")
        pv = ""
        if priv:
            d5 = I.get("d5")
            pv = (_xcell(pc(d5, 1, True), dv=d5 or 0, extra=f" title='vs run of {esc(I.get('prev_date'))}'")
                  + _xcell(pc(I.get("contrib"), 2, True), dv=I.get("contrib") or 0))
        dis = n5 is not None and c5 is not None and abs(c5 - n5) >= 0.05
        vals = [x for x in (n5, c5, e5) if x is not None]
        sp = (max(vals) - min(vals)) if vals else -1
        band = view_band(n5, c5, e5, flag=dis, title=f"You {pc(n5)} · CIO {pc(c5)} · Engine {pc(e5)} · blended {pc(b5)} (weights {wtxt})"
                         + (f" · {notes}" if notes else "") + (" — CIO and You differ by 5+ pts" if dis else ""))
        gap = I.get("gap")
        st = I["status"]
        gcls = "x-g" if (gap is not None and gap <= 0) else ""
        bcls = "x-b" if b5 is not None and b5 < th["low_line"] else ""
        vch = _vchip(st, I["why"]) if st in ("add", "trim", "broken", "wrong_price") else ""
        body.append(f"<tr data-sl='{esc(r.get('sleeve'))}' data-sp='{sp:.4f}' data-gap='{gap if gap is not None else 99}'>{_hold_cell(r)}{w}{q}"
                    + _xcell(f"<b>{pc(b5)}</b>", bcls, dv=b5 if b5 is not None else -9, extra=f" title='{esc(notes)}'" if notes else "")
                    + f"<td class='hm' data-v='{sp:.4f}'>{band}</td>"
                    + _xcell(pc(blr), dv=blr or 0, hm=True)
                    + _xcell(_gap_words(gap), gcls, dv=gap if gap is not None else 99)
                    + f"<td data-v='{esc(st)}'>{vch}</td>{ndc}{tests}{detail}{pv}</tr>")
    return (f"<div class='colbar' data-for='{tid}'></div>"
            f"<div class='tw'><table class='sort colsel hold nocards' id='{tid}'><thead>{head}</thead><tbody>{''.join(body)}</tbody></table></div>")


def spec_table(rows: list[dict], tid: str = "spec") -> str:
    """Speculative holdings in their own table: scenario model, no DCF headline (Portfolio page, 2026-12-22)."""
    from .outcomes import latest as _ol
    from .playbook import next_milestone
    rows = [r for r in rows if r.get("sleeve") == "speculative"]
    if not rows:
        return ""
    head = ("<tr><th>Holding</th><th class='n'>Weight</th><th class='n hm'>Quality</th>"
            "<th class='n' title='expected value in 2036 ÷ today\\'s price, evidence view (decides adds)'>Evidence payoff</th>"
            "<th class='n' title='probability-weighted return a year over 10 years, evidence view (EUR)'>10y a year</th>"
            "<th class='n hm' title='best scenario: labelled multibagger only if it pays at least 3x'>Top case</th>"
            "<th class='hm'>Next milestone</th><th>Thesis</th><th class='hm'>Tests</th></tr>")
    body = []
    for r in sorted(rows, key=lambda r: -float(r.get("weight") or 0)):
        t = r["ticker"]
        x = _ol(t) or {}
        I = hold_info(r)
        m = next_milestone(x) if x else None
        ms = (f"<b>{_date_y(m['by'])}</b> <span class='mut'>{esc(m.get('id') or '')}</span>" if m and m.get("by") else ("all met" if m else "none set"))
        th_ = x.get("thesis_health")
        thc = {"broken": "x-b", "strained": "x-w", "watch": "x-w"}.get(th_, "")
        em = x.get("expected_payoff")
        body.append(f"<tr>{_hold_cell(r)}{_xcell(pc(r.get('weight')), dv=r.get('weight') or 0)}"
                    f"<td class='n hm' data-v='{r['views'].get('q') or 0}'>{_qband(r['views'].get('q'))}</td>"
                    + _xcell(f"<b>{nm(em, 2)}×</b>" if em is not None else "—", dv=em or 0)
                    + _xcell(pc(x.get("cagr_10y_eur")), dv=x.get("cagr_10y_eur") if x.get("cagr_10y_eur") is not None else -9)
                    + _xcell(f"{esc((x.get('labels') or {}).get('multibagger') or 'Top case')} {nm(x.get('multibagger_payoff'), 2)}×" if x else "—",
                             dv=x.get("multibagger_payoff") or 0, hm=True)
                    + f"<td class='small hm' data-v='{esc((m or {}).get('by') or '9999')}'>{ms}</td>"
                    + f"<td class='small {thc}'>{esc(th_ or '—')}</td>{_tests_cell(I['mh'])}</tr>")
    return (f"<h2 style='margin-top:18px'>Speculative holdings <span class='small mut'>scenario model, not the DCF · "
            f"<a href='speculative.html'>milestones and detail</a></span></h2>"
            f"<div class='tw'><table class='sort hold nocards' id='{tid}'><thead>{head}</thead><tbody>{''.join(body)}</tbody></table></div>")


def rank_table(rows: list[dict], tid: str, held: bool) -> str:
    T = lambda lab, tip, n=True: f"<th{' class=n' if n else ''} title='{esc(tip)}'>{lab}</th>"  # noqa: E731
    hx = held                                   # holdings-only columns (verdict, gap, results, tests, Δ, contribution)
    priv = held and not READER
    head = ("<tr><th>Ticker</th><th>Name</th>"
            + (T("Verdict", "Hold / Add / Good business wrong price / Review (5y under 10%) / Thesis broken / Speculative: written verdict if any, else from the model and the thesis tests", False) if hx else "")
            + T("Sleeve", "core / satellite / speculative: decides sizing and funding order", False)
            + (T("Weight", "share of the portfolio today (snapshot drifted with prices)") if held else "")
            + T("Sector", "sector" + ("; pills flag a sleeve-rule mismatch or a size alert" if not READER else ""), False)
            + T("Q", "quality score 0-100 from the 9-factor framework (business quality, not price)")
            + T("Price", "latest close, in the trading currency shown") + T("Value", "model value per share (your model, 25/50/25 scenarios), trading currency")
            + T("Upside", "model value ÷ price − 1")
            + T("You 5y", "yearly return over 5 years from your model, if the price reaches the model value by year 5 (EUR). Ranking uses this")
            + (T("Δ 5y", "change in the 5y return since the previous model run (price moves and new facts)") if priv else "")
            + T("You LR", "long-run: yearly return holding forever if the company delivers exactly the model (EUR)")
            + T("CIO 5y", "your model with every CIO proposal applied; = means the CIO agrees")
            + T("CIO LR", "long-run return of the CIO view")
            + T("Engine 5y", "independent Expanse model (different structure, exit multiple): a cross-check")
            + T("Beat 15%", "chance the 5-year return beats the 15% hurdle (simulation over the model's cases)")
            + T("Buy below", "price below which your model returns 15% a year over 5 years (trading currency)")
            + (T("To buy price", "how far the price is above (+) or below (−) the buy-below price") if hx else "")
            + (T("Next results", "next scheduled results date (third-party calendar)", False) if hx else "")
            + (T("Tests", "thesis tests written in advance: on track / watch / break signal", False) if hx else "")
            + (T("Contrib 3M", "contribution to the portfolio return over the last 3 months (EUR, approximate)") if priv else "")
            + T("Conf", "how much to trust the model (evidence, disclosure, forecastability)", False)
            + T("Model", "which model the row uses", False) + "</tr>")
    today = dt.date.today()
    body = []
    for r in rows:
        v = r["views"]
        t = r["ticker"]
        ccy = v.get("ccy") or ""
        link = f"<a href='c/{t}.html'>{esc(t)}</a>" if company_dir(t).exists() else esc(t)
        cio5 = v["cio5"] if v.get("has_cio") else None
        ciolr = v["cioLR"] if v.get("has_cio") else None
        I = hold_info(r) if hx else {}
        sector = f"<td class='small'>{esc(r.get('sector'))}{'' if READER else _sug_badge(r)}</td>"
        price = f"<td class='n' data-v='{v.get('price') or 0}'>{nm(v['price'], 2)} <span class='small mut'>{esc(ccy)}</span></td>"
        wcell = ((f"<td class='n' data-v='{r.get('weight', 0)}' title='snapshot {pc(r.get('weight_snapshot', r.get('weight')))}'>{pc(r.get('weight'))}"
                  + (f"<div class='small {'g' if r['weight'] > r['weight_snapshot'] else 'b'}'>{'+' if r['weight'] > r['weight_snapshot'] else ''}{100 * (r['weight'] - r['weight_snapshot']):.1f} pt</div>"
                     if not READER and r.get("weight_snapshot") is not None and abs(r["weight"] - r["weight_snapshot"]) >= 0.001 else "") + "</td>") if held else "")
        vcell = f"<td data-v='{esc(I.get('status'))}'>{_vchip(I['status'], I['why'])}</td>" if hx else ""
        nd = I.get("next")
        ndc = ""
        if hx:
            if nd:
                dd_ = (dt.date.fromisoformat(nd) - today).days
                ndc = f"<td class='small' data-v='{esc(nd)}'><span class='{'w' if 0 <= dd_ <= 14 else ''}'>{esc(nd)}</span></td>"
            else:
                ndc = "<td class='mut' data-v='9999'>—</td>"
        tail_h = (ndc + _mdot(I["mh"])) if hx else ""
        contrib = (f"<td class='n {'g' if (I.get('contrib') or 0) > 0 else 'b' if (I.get('contrib') or 0) < 0 else ''}' data-v='{I.get('contrib') or 0}'>{pc(I.get('contrib'), 2, True)}</td>" if priv else "")
        conf = f"<td><span class='pill {esc(v['conf'])}'>{esc(v['conf'] or '—')}</span></td>"
        if r.get("sleeve") == "speculative":
            # decision model = scenario model: no 5y DCF figures here (see the Speculative page)
            na = "<td class='n mut' data-v='' title='speculative: judged on its scenario model, not the 5-year DCF'>scen.</td>"
            n_na = 9 + (1 if priv else 0) + (1 if hx else 0)
            body.append("<tr>" + f"<td><b>{link}</b></td><td>{esc(r.get('name'))}</td>{vcell}<td><span class='pill speculative'>speculative</span></td>"
                        + wcell + sector + f"<td class='n'>{nm(v['q'], 0)}</td>{price}" + na * n_na + tail_h + contrib + conf
                        + "<td class='small mut'>scenario model</td></tr>")
            continue
        _lv = _live_view(t, "user") if company_dir(t).exists() else {}
        _lattr = (f" data-live data-t='{esc(t)}' data-run='{_lv.get('price') or 0}' data-val='{v.get('value') or 0}' data-vec='{esc(json.dumps(_lv.get('vectors') or {}))}'" if _lv.get("vectors") else "")
        d5 = I.get("d5")
        d5c = (f"<td class='n {'g' if (d5 or 0) > 0.0005 else 'b' if (d5 or 0) < -0.0005 else 'mut'}' data-v='{d5 or 0}' title='vs run of {esc(I.get('prev_date'))}'>{pc(d5, 1, True)}</td>" if priv else "")
        gap = I.get("gap")
        gapc = (f"<td class='n {'g' if gap is not None and gap <= 0 else 'w' if gap is not None and gap < 0.15 else ''}' data-v='{gap if gap is not None else 9}'>{pc(gap, 0, True)}</td>" if hx else "")
        body.append(
            f"<tr{_lattr}>" + f"<td><b>{link}</b></td><td>{esc(r.get('name'))}</td>{vcell}<td><span class='pill {esc(r.get('sleeve'))}'>{esc(r.get('sleeve'))}</span></td>"
            + wcell + sector + f"<td class='n'>{nm(v['q'], 0)}</td>"
            + price + f"<td class='n'>{nm(v['value'], 1)}</td><td class='n' data-k='up'>{pc(v['upside'], 0, True)}</td>"
            + td_ret(v["user5"]).replace('<td class="n', '<td data-k="c5" class="n', 1) + d5c + td_ret(v["userLR"])
            + (td_ret(cio5) if v.get("has_cio") else "<td class='n mut'>=</td>")
            + (td_ret(ciolr) if v.get("has_cio") else "<td class='n mut'>=</td>")
            + td_ret(v["eng5"]) + f"<td class='n'>{pc(v['p15'], 0)}</td><td class='n'>{nm(v['bz15'], 1)}</td>"
            + gapc + tail_h + contrib + conf + f"<td class='small mut'>{_model_cell(t, v)}</td></tr>")
    return (f"<div class='colbar' data-for='{tid}'></div>"
            f"<div class='tw'><table class='sort colsel' id='{tid}'><thead>{head}</thead><tbody>{''.join(body)}</tbody></table></div>"
            "<div class='small mut'><b>How to read:</b> <b>You 5y</b> = yearly return over 5 years from your model (own inputs + today's facts "
            "+ accepted changes; the ranking uses this). <b>CIO 5y</b> = the same with every CIO proposal applied ('=' = CIO agrees). "
            "<b>LR</b> (long-run) = yearly return if you hold forever and the company delivers exactly the model's cash flows. "
            "<b>Engine 5y</b> = the independent Expanse model. <b>Beat 15%</b> = chance the 5y return beats the 15% hurdle. "
            "<b>Buy below</b> = price below which the model returns 15%/yr. Returns in EUR; prices in the trading currency shown. Green ≥ 15%, amber ≥ 10%. "
            + ("<b>Verdict</b>: Review = 5y under 10% (a review, never an automatic sale). <b>Tests</b> = the pre-written thesis tests. " if hx else "")
            + "Speculative names show <b>scen.</b>: they are judged on their scenario model, not on a 5-year DCF. "
            "Use the column chips to show more columns.</div>")


def group_table(rows: list[dict], key: str) -> str:
    agg: dict[str, dict] = {}
    for r in rows:
        k = r.get(key) or "—"
        a = agg.setdefault(k, {"w": 0.0, "n": 0, "d5": 0.0, "wd": 0.0, "names": []})
        a["w"] += r.get("weight", 0)
        a["n"] += 1
        a["names"].append(r["ticker"])
        d5 = r["views"]["user5"] if r["views"]["user5"] is not None else r["views"]["eng5"]
        if d5 is not None and r.get("sleeve") != "speculative":
            a["d5"] += d5 * r.get("weight", 0)
            a["wd"] += r.get("weight", 0)
    mx = max((a["w"] for a in agg.values()), default=1)
    body = "".join(
        f"<tr><td>{esc(k)}</td><td class='n'>{a['n']}</td><td style='width:30%'><div class='bar'><i style='width:{100 * a['w'] / mx:.1f}%'></i></div></td>"
        f"<td class='n'>{pc(a['w'])}</td>{td_ret(a['d5'] / a['wd'] if a['wd'] else None)}<td class='small mut'>{', '.join(a['names'])}</td></tr>"
        for k, a in sorted(agg.items(), key=lambda x: -x[1]["w"]))
    return (f"<table class='sort'><thead><tr><th>{esc(key.title())}</th><th class='n'>#</th><th></th><th class='n'>Weight</th>"
            f"<th class='n' title='weighted 5y return of the core and satellite names in the group (speculative names are judged on their scenario modelee and left out)'>Wtd 5y</th><th>Names</th></tr></thead><tbody>{body}</tbody></table>")


def _concl(html_: str) -> str:
    return f"<div class='card concl' style='border-left:3px solid var(--acc);margin:0 0 12px'>{html_}</div>"


def _index_conclusion(rows, covered, k_d, wsum, OS, ow, dep) -> str:
    """Kept for compatibility (old one-paragraph summary); the Dashboard now uses dash_header()."""
    return dash_header(rows, OS, ow, dep)


def _as_of(rows: list[dict]) -> str:
    """One dominant 'as of' date for a page: the most common model price date (others counted)."""
    from collections import Counter
    ds = Counter(str(((r.get("u") or {}).get("market") or {}).get("price_date") or ((r.get("e") or {}).get("market") or {}).get("price_date") or "")[:10]
                 for r in rows)
    ds.pop("", None)
    ds.pop("None", None)
    if not ds:
        return "—"
    d, n = ds.most_common(1)[0]
    rest = sum(ds.values()) - n
    return f"{d}" + (f" <span class='mut' title='{esc(', '.join(sorted(k for k in ds if k != d)))}'>({rest} older)</span>" if rest else "")


def view_band(n5, c5, e5, lo=-0.05, hi=0.35, flag: bool = False, title: str = "") -> str:
    """Three-view band: range bar + dots (N = You, C = CIO, E = engine). Shared by Dashboard, Watchlist, Speculative."""
    vs = [x for x in (n5, c5, e5) if x is not None]
    if not vs:
        return "<span class='mut'>—</span>"
    pos = lambda v: max(0.0, min(100.0, (v - lo) / (hi - lo) * 100))  # noqa: E731
    a, b = min(vs), max(vs)
    dots = "".join(f"<i class='vb {k}' style='left:{pos(v):.1f}%' title='{lab}: {pc(v)}'></i>"
                   for k, lab, v in (("e", "Engine", e5), ("c", "CIO view", c5), ("n", "You", n5)) if v is not None)
    hz = f"<s class='hz' style='left:{pos(HURDLE):.1f}%'></s>"
    return (f"<div class='vband{' flag' if flag else ''}' title='{esc(title)}'><u style='left:{pos(a):.1f}%;width:{max(1.0, pos(b) - pos(a)):.1f}%'></u>{hz}{dots}</div>"
            f"<div class='small mut'>{pc(a)} – {pc(b)}</div>")


def dash_header(rows, OS, ow, dep) -> str:
    """Answer first: reconciliation of the three views, the sleeve split, what needs attention, one as-of date."""
    from .analytics import reconcile, thresholds
    from .ui_verdict import tip
    R = reconcile(rows)
    th = thresholds()
    v5, vl = R.get("views_5y") or {}, R.get("views_lr") or {}
    ag = R.get("agreement") or {}
    gs = R.get("gap_split") or {}
    # whole-portfolio figure (information): core+sat on your model blended with the speculative 10y basket by weight
    W = R.get("weight") or 0
    whole = ((R.get("blend_5y") or 0) * W + (OS.get("cagr_10y_eur") or 0) * ow) if OS.get("cagr_10y_eur") is not None else R.get("blend_5y")
    band = view_band(v5.get("owner"), v5.get("cio"), v5.get("engine"), lo=0.0, hi=0.25)
    why = ""
    if gs:
        big = sorted(gs.items(), key=lambda kv: -abs(kv[1]))
        why = ("Why the engine differs from your model: " + ", ".join(f"{k} {v * 100:+.1f} pts" for k, v in big)
               + f" <span class='mut'>({pc(R.get('gap_coverage'), 0)} of weight measured)</span>.")
    nb = sum(1 for x in R.get("names") or [] if (x.get("b5") or -1) >= th["hurdle"])
    rec = (f"<div class='card dh-rec'><div class='l'>Core + satellite · expected return a year over 5 years · EUR</div>"
           f"<div class='dh-top'><div><span class='small mut'>{tip('blended return', 'Blended')} · the decision number</span>"
           f"<div class='dh-big'>{pc(R.get('blend_5y'))}</div><div class='small mut'>long-run {pc(R.get('blend_lr'))} · "
           f"{nb} of {R.get('n')} names clear {pc(th['hurdle'], 0)}</div></div>"
           f"<div class='dh-views'>"
           f"<div><span class='vk n'></span>{tip('your model', 'You')}<b>{pc(v5.get('owner'))}</b><small>long-run {pc(vl.get('owner'))}</small></div>"
           f"<div><span class='vk c'></span>{tip('CIO view')}<b>{pc(v5.get('cio'))}</b><small>long-run {pc(vl.get('cio'))}</small></div>"
           f"<div><span class='vk e'></span>{tip('engine', 'Engine')}<b>{pc(v5.get('engine'))}</b><small>long-run {pc(vl.get('engine'))}</small></div></div></div>"
           f"{band}"
           f"<div class='small' style='margin-top:6px'><b>{pc(ag.get(3), 0)}</b> of the weight clears the {pc(th['hurdle'], 0)} {tip('hurdle')} on all three views · "
           f"{pc(ag.get(2), 0)} on two · {pc(ag.get(1), 0)} on one · {pc(ag.get(0), 0)} on none.</div>"
           + (f"<div class='small mut' style='margin-top:4px'>{why}</div>" if why else "")
           + f"<div class='small mut' style='margin-top:4px'>Blend = You 40 / CIO 40 / Engine 20 per name (80/20 with one decision model), "
           f"a view at half weight when its confidence is low or its Base case needs growth above the 90th percentile of peers "
           f"({R.get('n_adjusted', 0)} names adjusted). Ranking, verdicts and buy prices use it (rule since 2026-12-22). "
           f"Flat 40/40/20 of the three averages: {pc(R.get('flat_blend_5y'))}. <a href='guide.html#views'>What the three views are →</a></div></div>")
    # sleeves
    sw = {}
    for r in rows:
        sw[r.get("sleeve") or "—"] = sw.get(r.get("sleeve") or "—", 0) + float(r.get("weight") or 0)
    tot = sum(sw.values()) or 1
    SC = {"core": "var(--acc)", "satellite": "#d29922", "speculative": "var(--cio)"}
    sbar = ("<div class='sbar'>" + "".join(f"<i style='width:{100 * sw.get(k, 0) / tot:.2f}%;background:{SC[k]}' title='{k} {pc(sw.get(k, 0))}'></i>" for k in SC) + "</div>"
            + "<div class='small'>" + " · ".join(f"<span class='vk' style='background:{SC[k]}'></span>{k} <b>{pc(sw.get(k, 0))}</b>" for k in SC) + "</div>")
    spec = (f"<div class='small mut' style='margin-top:6px'><a href='speculative.html'>Speculative basket</a>: {pc(OS.get('cagr_10y_eur'))} a year over 10 years "
            f"(evidence view) — option-like bets judged on milestones. Whole portfolio, information only: <b>{pc(whole)}</b>.</div>")
    sl = f"<div class='card dh-sl'><div class='l'>Sleeves</div>{sbar}{spec}</div>"
    # attention
    infos = {r["ticker"]: hold_info(r) for r in rows}
    chips = []
    for t, i in infos.items():
        if i["status"] == "broken":
            chips.append(f"<a class='achip b' href='c/{esc(t)}.html' title='{esc(i['why'])}'>{esc(t)} · thesis break</a>")
    for t, i in infos.items():
        if i["status"] == "trim":
            chips.append(f"<a class='achip w' href='c/{esc(t)}.html' title='{esc(i['why'])}'>{esc(t)} · review</a>")
    if not READER:
        for r in rows:
            if r.get("size_flag") and "alert" in str(r.get("size_flag")):
                chips.append(f"<a class='achip w' href='c/{esc(r['ticker'])}.html'>{esc(r['ticker'])} · {esc(r['size_flag'])}</a>")
            sg = r.get("sleeve_sug") or {}
            if sg.get("mismatch") and r.get("sleeve") != "speculative":
                chips.append(f"<a class='achip' href='c/{esc(r['ticker'])}.html' title='{esc('; '.join(sg.get('reasons') or []))}'>"
                             f"{esc(r['ticker'])} · sleeve rule suggests {esc(sg.get('suggested'))}</a>")
        try:
            from .outcomes import sleeve as _sl
            S = _sl()
            for t in S.get("add_candidates") or []:
                chips.append(f"<a class='achip g' href='speculative.html'>{esc(t)} · add test passes</a>")
            if S.get("no_adds"):
                chips.append(f"<a class='achip' href='speculative.html'>{esc(S['no_adds'])} · no adds</a>")
        except Exception:  # noqa: BLE001
            pass
        nx = [x["ticker"] for x in (dep or {}).get("next_euro", [])[:3]]
        chips.append(f"<span class='achip'>next euro → {esc(' → '.join(nx) or 'nothing clears the hurdle')}</span>")
    today = dt.date.today()
    soon = sorted((i["next"], t) for t, i in infos.items() if i.get("next") and 0 <= (dt.date.fromisoformat(i["next"]) - today).days <= 30)
    if soon:
        chips.append("<span class='achip'>results ≤30d: " + esc(", ".join(f"{t} {d[5:]}" for d, t in soon[:6])) + "</span>")
    att = f"<div class='card dh-att'><div class='l'>Needs attention</div><div class='achips'>{''.join(chips) or '<span class=mut>nothing flagged</span>'}</div></div>"
    return f"<div class='dhead'>{rec}<div class='dh-side'>{sl}{att}</div></div>"


DASH_CSS = """
/* Dashboard (2026-12-22): answer-first header, three-view band, exception-only colour */
.dhead{display:grid;grid-template-columns:1.5fr 1fr;gap:12px;margin:0 0 14px}.dh-side{display:grid;gap:12px}
.dhead .l{font-size:10.5px;letter-spacing:.1em;text-transform:uppercase;color:var(--mut);margin-bottom:6px}
.dh-top{display:grid;grid-template-columns:auto 1fr;gap:14px;align-items:center;margin-bottom:6px}.dh-big{font-size:34px;font-weight:760;letter-spacing:-.6px;line-height:1.1}
.dh-views{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.dh-views>div{border:1px solid var(--line);border-radius:9px;padding:8px 10px;display:flex;flex-direction:column;gap:2px}
.dh-views>div.mid{border-color:color-mix(in srgb,var(--cio) 55%,var(--line))}.dh-views b{font-size:22px;letter-spacing:-.3px}.dh-views small{color:var(--mut);font-size:11px}
.vk{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px;vertical-align:middle;background:var(--mut)}.vk.n{background:var(--acc)}.vk.c{background:var(--cio)}.vk.e{background:#8b949e}
.vband{position:relative;height:16px;min-width:120px;margin:4px 0 1px}.vband::before{content:'';position:absolute;left:0;right:0;top:7px;height:2px;background:var(--line);border-radius:2px}
.vband u{position:absolute;top:5px;height:6px;border-radius:4px;background:color-mix(in srgb,var(--acc) 35%,transparent)}
.vband.flag u{background:color-mix(in srgb,var(--warn) 55%,transparent)}
.vband .hz{position:absolute;top:1px;width:1px;height:14px;background:var(--mut);opacity:.6}
.vband i.vb{position:absolute;top:3px;width:10px;height:10px;margin-left:-5px;border-radius:50%;border:2px solid var(--panel)}
.vband i.n{background:var(--acc)}.vband i.c{background:var(--cio)}.vband i.e{background:#8b949e}
.sbar{display:flex;height:9px;border-radius:9px;overflow:hidden;margin:4px 0 6px;background:var(--line)}.sbar i{display:block}
.achips{display:flex;flex-wrap:wrap;gap:6px}.achip{border:1px solid var(--line);border-radius:99px;padding:3px 9px;font-size:12px;color:var(--fg);background:var(--panel2)}
.achip.w{border-color:color-mix(in srgb,var(--warn) 50%,transparent);color:var(--warn)}.achip.b{border-color:color-mix(in srgb,var(--bad) 50%,transparent);color:var(--bad)}
.achip.g{border-color:color-mix(in srgb,var(--good) 50%,transparent);color:var(--good)}
table.hold td.n{color:var(--fg)}table.hold td.x-g{color:var(--good)!important}table.hold td.x-w{color:var(--warn)!important}table.hold td.x-b{color:var(--bad)!important}
table.hold .stag{display:inline-block;padding:0 6px;border:1px solid var(--line);border-radius:99px;color:var(--mut);font-size:10.5px;white-space:nowrap}
table.hold td:first-child{white-space:nowrap}table.hold .qb.x-w{color:var(--warn)}
table.hold .mdot{color:var(--mut);margin-left:4px;cursor:help;font-size:10px}
table.hold .tnames{font-size:10.5px;color:var(--mut);white-space:normal;max-width:200px}
.xp .segs{flex-wrap:wrap}#xpTable td{vertical-align:top}#xpTable tr.sel td{background:var(--panel2)}
@media(max-width:1100px){.dhead{grid-template-columns:1fr}}
@media(max-width:760px){.dh-top{grid-template-columns:1fr}.dh-views{grid-template-columns:1fr}.dh-views>div{flex-direction:row;align-items:baseline;gap:8px}.dh-views b{font-size:18px}
 table.hold td.hm,table.hold th.hm{display:none}table.hold{table-layout:auto}table.hold td,table.hold th{white-space:normal;padding:6px 5px}
 .xpgrid{grid-template-columns:1fr!important}#xpPie{width:240px!important;height:240px!important;display:block;margin:auto}}
"""
CSS += DASH_CSS
from .ui_pages import CSS as _PCSS, JS as _PJS  # noqa: E402  section pages (Muse B–F, 2026-12-22)
CSS += _PCSS
JS += _PJS
from .ui_sections import CSS as _SCSS, JS as _SJS  # noqa: E402  section pages (Muse G–J, 2026-12-22)
CSS += _SCSS
# ------------------------------------------------------------------ phones, last so it wins (Muse mobile review 2026-12-22)
CSS += """
.mobonly{display:none}.rb-s{display:none}.mdl{display:none}
@media(max-width:760px){
 .mobonly{display:block}
 /* sticky first column: ticker (+ sleeve) only, at most ~40% of the screen; name and sector tag go */
 table.hold td:first-child,table.hold th:first-child{max-width:38vw;width:auto;white-space:normal}
 table.mt td.sticky,table.mt th.sticky{min-width:84px;max-width:34vw;white-space:nowrap!important}
 table.hold td:first-child .hm,table.hold td:first-child>.small.mut,table.mt td.sticky>.small,table.mt td.sticky>span.small{display:none}
 table.hold td:first-child{white-space:nowrap}
 table.mt th{white-space:normal}table.mt td{white-space:nowrap}table.mt td:nth-child(6) .small{white-space:normal;min-width:110px;font-size:11px}
 table.mt td:nth-child(2) .dl{padding:2px 6px;font-size:12px}
 table.mt td:nth-child(5) small{display:block;font-size:10.5px}table.mt td:nth-child(5){padding-left:4px;padding-right:6px}
 table.mt tr{display:table-row}table.mt td:nth-child(2),table.mt th:nth-child(2){width:1%}
 /* numbers never break inside a cell */
 table.hold td.n,table.hold td.n *,table.pt td.n,td.n b{white-space:nowrap}
 table.pt td:first-child b{font-size:13px}
 /* DCF table on phones: name, decision 5y, spread, signal; the rest in the row detail / on a computer */
 table.mt .mdl{display:block;font-size:12px;font-weight:600}
 table.mt th:nth-child(2),table.mt td:nth-child(2),table.mt th:nth-child(3),table.mt td:nth-child(3),table.mt th:nth-child(4),table.mt td:nth-child(4),table.mt th:nth-child(7),table.mt td:nth-child(7),
 table.mt th:nth-child(8),table.mt td:nth-child(8),table.mt th:nth-child(9),table.mt td:nth-child(9){display:none}
 table.mt tr.det td{display:table-cell!important}
 table.mt .vband{min-width:90px}
 /* horizontal scroll hint where tables remain */
 .tw{background:linear-gradient(to right,var(--panel) 30%,transparent),linear-gradient(to left,var(--panel) 30%,transparent) right,
   radial-gradient(farthest-side at 100% 50%,rgba(0,0,0,.45),transparent) right;background-repeat:no-repeat;
   background-size:40px 100%,40px 100%,14px 100%;background-attachment:local,local,scroll;scrollbar-width:thin}
 .tw::-webkit-scrollbar{height:4px}.tw::-webkit-scrollbar-thumb{background:var(--line);border-radius:4px}
 /* columns: one button */
 .colbar{display:block}.colbtn{background:var(--panel2);border:1px solid var(--line);color:var(--fg);border-radius:8px;padding:7px 12px;font:inherit;font-size:13px}
 .colbar .colpop{display:none;margin-top:6px}.colbar.open .colpop{display:flex;flex-wrap:wrap;gap:6px}.colbar .chip.mhid{opacity:.45}
 /* KPI grids: compact, never an orphan (odd count -> the last card spans the row) */
 .kstrip,.kstrip.k5,.kstrip.k6,.grid.g4{grid-template-columns:1fr 1fr!important;gap:8px}
 .kstrip>.card:last-child:nth-child(odd),.grid.g4>.card:last-child:nth-child(odd){grid-column:1/-1}
 .kstrip.k6{grid-template-columns:1fr 1fr 1fr!important}.kstrip.k6>.card:last-child:nth-child(odd){grid-column:auto}
 .kstrip .card,.grid.g4>.card{padding:9px 10px}.kstrip .v{font-size:19px}.kstrip .s{font-size:11px;line-height:1.3}.kstrip .l{font-size:9.5px}
 /* Performance: period column wide enough, footnotes out of the cell, periods in one scrollable row */
 table.pt td:first-child{min-width:44px;white-space:nowrap}table.pt .pnote{display:none}
 table.pt th:nth-child(3),table.pt td:nth-child(3),table.pt th:nth-child(5),table.pt td:nth-child(5){display:none}
 table.pt td,table.pt th{padding:7px 5px}
 .ptab#pfSeg{flex-wrap:nowrap;overflow-x:auto;max-width:100%}.ptab#pfSeg button{flex:0 0 auto;padding:6px 11px}
 /* News: long pills wrap; no line wider than the phone */
 .ev .pill,.ev .bd span,.abd{white-space:normal!important;overflow-wrap:anywhere;max-width:100%}
 .ev .et{min-width:0}.chipbar input{min-width:0;max-width:none;flex:1 1 100%}
 /* News / Monitors: KPI strip as one compact line of numbers */
 .kstrip.k5 .card .s,.kstrip.k6 .card .s{display:none}.kstrip.k5,.kstrip.k6{grid-template-columns:repeat(3,1fr)!important}
 .kstrip.k5>.card:last-child:nth-child(odd),.kstrip.k6>.card:last-child:nth-child(odd){grid-column:auto}
 .kstrip.k5 .v,.kstrip.k6 .v{font-size:17px}.kstrip.k5 .card,.kstrip.k6 .card{padding:7px 8px}
 .chipbar{flex-wrap:nowrap;overflow-x:auto}.chipbar button{flex:0 0 auto}.chipbar select{flex:0 0 auto}.chipbar{flex-wrap:wrap}
 .sgrid2{grid-template-columns:minmax(0,1fr)!important}.sgrid2>*{min-width:0}
 main,main>*{min-width:0;max-width:100%}main{overflow-wrap:anywhere}
 /* Monitors: chevron on accordions, gated label inline */
 details.mg>summary::after{content:'▾';margin-left:auto;color:var(--mut)}details.mg[open]>summary::after{content:'▴'}
 details.mg .gs{min-width:0;flex-basis:100%;order:5}
 /* Quality cards: lateral padding */
 table.heat.cards tr,table.cards tr{padding:8px 12px}
 /* reader banner: the short line on phones */
 .rbanner .rb-l{display:none}.rbanner .rb-s{display:inline}.rbanner.open .rb-l{display:inline}.rbanner.open .rb-s{display:none}
 /* header: search fills, theme button a real tap target; tab bar labels and a clear active state */
 .gsearch{flex:1;min-width:0}.gsearch input{width:100%}header.top .tbtn{min-width:44px;min-height:44px}
 .tabbar a.on{background:color-mix(in srgb,var(--acc) 16%,transparent);color:var(--fg);font-weight:650}
 .tabbar a.on::before{content:'';position:absolute;top:0;left:22%;right:22%;height:2px;border-radius:2px;background:var(--acc)}.tabbar a{position:relative}
 /* stress bars: every other axis label */
 .ax span:nth-child(even){visibility:hidden}.ax{font-size:10px}
}

"""
JS += _SJS


def build_index(D: dict) -> str:
    h, rows = D["h"], [r for r in D["rows"] if r["held"]]
    from .outcomes import sleeve as _osl
    try:
        OS = _osl()
    except Exception:  # noqa: BLE001
        OS = {}
    ow = sum(r.get("weight", 0) for r in rows if r.get("sleeve") == "speculative")
    dep = D["dep"] or {}
    rows_sorted = sorted(rows, key=lambda r: -(r["views"].get("b5") if r["views"].get("b5") is not None else (r["views"]["user5"] if r["views"]["user5"] is not None else -9)))
    dr = h.get("drift") or {}
    wnote = (f"weights {esc(h.get('as_of'))}, drifted to {esc(dr.get('prices_as_of'))}" if dr.get("prices_as_of") and dr.get("prices_as_of") != str(h.get("as_of"))
             else f"weights {esc(h.get('as_of'))}")
    body = [f"<h1>Portfolio</h1><div class='small mut' style='margin:-8px 0 12px'>As of <b>{_as_of(rows)}</b> · {len(rows)} holdings · {wnote}</div>",
            dash_header(rows, OS, ow, dep),
            action_bar([("refresh_all",)], "Update") + ("" if READER else "<div class='small' style='margin:-6px 0 12px'><a href='holdings.html'>✎ Edit holdings</a> — record a trade, add / remove / trim a name, or import a broker screenshot or list</div>"),
            _needs_update_note(rows),
            "" if READER else earnings_strip(),
            "" if READER else news_strip(),
            donut_block(rows),
            "<h2>Holdings</h2>",
            "<div class='tools'><input class='search' placeholder='filter holdings: ticker, name, sector' oninput=\"filt(this,'hold')\" id='holdQ'> "
            "<span class='segs' id='holdSl'>" + "".join(f"<button class='seg{' on' if k == 'all' else ''}' onclick=\"holdSleeve('{k}',this)\">{k.title()}</button>" for k in ("all", "core", "satellite"))
            + "</span> <select id='holdSort' onchange='holdSort(this.value)'><option value=''>Sort: blended 5y</option><option value='w'>Weight</option>"
            "<option value='q'>Quality</option><option value='sp'>Model disagreement</option><option value='gap'>Closest to buy price</option></select> "
            "<span class='small' id='holdFilt'></span></div>",
            hold_table(rows_sorted, "hold"),
            spec_table(rows_sorted),
            "<details class='adv'><summary>How to read the holdings table</summary><div class='small'>"
            "<p><b>Three judgements per name, kept separate:</b> quality (the business), expected return (what you earn at today's price) and confidence "
            "(how much to trust the model). A great business at a high price can have a low return.</p>"
            "<p><b>Blended 5y</b> is the decision number and the ranking basis (rule since 2026-12-22): your model 40% + the CIO view 40% + the "
            "independent engine 20% (80/20 for financials with one fitted model). A view gets half weight when its confidence is low, or when its Base case "
            "needs revenue growth above the 90th percentile of peers. <b>Model spread</b> shows the three views on one line (blue You, purple CIO, grey "
            "engine; the tick is the 15% hurdle); amber when the CIO view and You differ by 5 points or more. <b>Price vs buy price</b> = today's price "
            "vs the price at which the blend returns 15% a year. <b>Verdict</b> is blank for a hold; Review = blended 5y under 10% (a review, never an "
            "automatic sale). <b>Tests</b>: blank when on track, amber with the names on watch, red on a break signal. <b>Quality</b>: 80+ compounder, "
            "70–79 solid, under 70 weaker (amber under 60).</p>"
            "<p>Colour marks exceptions only. More columns (each view's 5y, buy price, value, confidence, blend weights) are in the column chips. "
            "Speculative names are in their own table below, judged on their scenario model.</p></div></details>",
            "<h2 style='margin-top:18px'>Grouped</h2><div class='tabwrap'><div class='tabs'>"
            + "".join(f"<button data-t='g{k}' onclick=\"tab('g{k}',this)\" class='{'on' if i == 0 else ''}'>By {k.replace('_', ' ')}</button>"
                      for i, k in enumerate(["sleeve", "sector_group", "sector", "driver", "country"]))
            + "</div>"
            + "".join(f"<div class='tab {'on' if i == 0 else ''}' id='g{k}'>{group_table(rows, k)}</div>"
                      for i, k in enumerate(["sleeve", "sector_group", "sector", "driver", "country"])) + "</div>"]
    if D["flags"] and not READER:
        body.append("<details class='adv'><summary>Guidance flags (" + str(len(D["flags"])) + ")</summary>" + "".join(f"<div class='flag'>{esc(f)}</div>" for f in D["flags"]) + "</details>")
    unr = [r["ticker"] for r in rows if r["views"]["model"] is None]
    if unr and not READER:
        body.append(f"<div class='card' style='margin-top:14px'><b>Not yet modelled:</b> {', '.join(unr)} "
                    f"<span class='mut small'>— queue a /dd from the DD centre</span></div>")
    return page("Portfolio", "".join(body), "index.html")


def donut_block(rows: list[dict]) -> str:
    from .analytics import exposure_groups
    return exposure_groups(rows)


def _add_cell(x: dict, n: dict) -> str:
    a = x.get("add_test")
    if not a:
        return "<span class='mut'>tree model</span>"
    f = lambda v: "✓" if v else "✗"  # noqa: E731
    return (f"{f(a['a_evidence_gt_1x'])}{f(a.get('b_first_on_asymmetry'))}{f(a['c_milestones_met'])} "
            + ("<span class='pill core'>add allowed</span>" if n.get("add_ok") else "<span class='mut'>no add</span>"))


def _drawdown(t: str):
    ps = sorted((company_dir(t) / "sources").glob("price_*.json")) if (company_dir(t) / "sources").exists() else []
    for p in reversed(ps):
        try:
            x = json.loads(p.read_text()).get("drawdown_from_5y_high")
            if x is not None:
                return float(x)
        except Exception:  # noqa: BLE001
            continue
    return None


def _ms_cell(m: dict | None) -> str:
    if not m:
        return "<td class='mut' data-v='9999'>none set</td>"
    if m.get("status") == "met" and not m.get("id"):
        return "<td class='g' data-v='9998'>all met</td>"
    d = m.get("days")
    cls = "b" if m.get("status") == "missed" or m.get("overdue") else ("w" if d is not None and d <= 60 else "")
    when = ("overdue, not yet assessed" if m.get("overdue") else f"in {d} days" if d is not None and d >= 0 else "")
    return (f"<td class='small' data-v='{esc(m.get('by'))}'><b class='{cls}'>{esc(m.get('by'))}</b> <span class='mut'>({esc(when)})</span>"
            f"<div>{esc(m.get('test'))}</div></td>")


def build_speculative(D: dict) -> str:
    """Speculative page (Muse Part B, 2026-12-22): ui_pages.build_speculative; the previous page body is 'All numbers'."""
    from .ui_pages import build_speculative as _bs
    return _bs(D)


def build_speculative_table(D: dict) -> str:
    """The previous Speculative page body (KPIs, add rules, merged table), shown collapsed under 'All numbers'."""
    from .outcomes import sleeve
    from .outcomes import latest as _ol
    from .playbook import next_milestone, tranche_status
    from .ui_verdict import tip
    S = sleeve()
    held = {r["ticker"]: r for r in D["rows"] if r.get("sleeve") == "speculative" and r.get("held")}
    names = sorted(S.get("names") or [], key=lambda n: n.get("rank") or 99)
    # answer first
    nxt = []
    for n in names:
        m = next_milestone(_ol(n["ticker"]))
        if m and m.get("by"):
            nxt.append((m["by"], n["ticker"], m))
    nxt.sort()
    c10 = S.get("cagr_10y_eur")
    bn = S.get("multibaggers_needed")
    concl = (f"<b>Option-like bets, {pc(S.get('total_weight'), 0)} of the portfolio.</b> At today's prices the basket expects "
             f"<b class='{ret_cls(c10)}'>{pc(c10)}</b> a year over 10 years on the {tip('evidence view')}: "
             + ("no plausible number of multibaggers lifts it to 15%" if bn is None else f"it needs {bn} {tip('multibagger', 'multibagger' + ('s' if bn != 1 else ''))} to reach 15%")
             + ". That is the design: a few winners should carry the sleeve, so each name is judged on its dated milestones and thesis, "
             "not on its price." + (f" Next {tip('milestone')}: <b>{esc(nxt[0][1])} {esc(nxt[0][2]['id'] or '')}</b> by {esc(nxt[0][0])}." if nxt else ""))
    body = ["<h1>Speculative sleeve</h1>", _concl(concl),
            "<p class='small mut'>Rules: buy in steps, ideally after 30%+ drawdowns; "
            + ("" if READER else "adds (and averaging down) only if the add test passes; ")
            + "no trims on valuation; exit only on a thesis break; never sold to fund other ideas. Ranked on evidence (40%), "
            "thesis health (30%) and payoff (30%), not on a DCF.</p>", action_bar([("outcomes_all",)], "Update")]
    if "expected_payoff" in S:
        body.append("<div class='grid g4'>"
                    f"<div class='card kpi'><div class='l'>Basket, a year over 10 years</div><div class='v {ret_cls(c10)}'>{pc(c10)}</div><div class='small mut'>expected payoff {nm(S['expected_payoff'], 2)}x the money in</div></div>"
                    f"<div class='card kpi'><div class='l'>Chance the basket beats 15% a year</div><div class='v'>{pc(S['p_basket_ge_hurdle'], 0)}</div><div class='small mut'>over all scenario combinations</div></div>"
                    f"<div class='card kpi'><div class='l'>Chance the basket loses &gt; half</div><div class='v'>{pc(S['p_basket_loss_gt_50'], 0)}</div><div class='small mut'>over 10 years</div></div>"
                    f"<div class='card kpi'><div class='l'>Multibaggers needed for 15%</div><div class='v'>{bn if bn is not None else 'more than exist'}</div>"
                    f"<div class='small mut'>{esc(', '.join(S.get('multibaggers_needed_names') or [])) if bn else 'even if every name became a multibagger, with the rest at their middle case'}</div></div></div>")
        pb = S.get("p_multibaggers") or {}
        hb = S.get("p_hurdle_given_multibaggers") or {}
        body.append("<details class='adv'><summary>How many multibaggers, and what each count would do</summary><table><thead><tr><th>Multibaggers</th><th class='n'>Probability</th><th class='n'>Chance the basket beats 15% given that</th></tr></thead><tbody>"
                    + "".join(f"<tr><td>{k}</td><td class='n'>{pc(v, 1)}</td><td class='n'>{pc(hb.get(k), 0)}</td></tr>" for k, v in pb.items()) + "</tbody></table></details>")
    if S.get("asymmetry_order") and not READER:     # add-rule outcomes are the owner's trading rules: never in the subscriber edition
        body.append(f"<div class='card small' style='margin:12px 0'><b>Add rules (playbook §3)</b>: asymmetry order on the evidence lens "
                    f"{esc(' > '.join(S['asymmetry_order']))}. No adds to <b>{esc(S['no_adds'])}</b> (lowest evidence multiple). "
                    f"Add allowed now: <b>{esc(', '.join(S.get('add_candidates') or []) or 'none')}</b>.</div>")
    # one merged table: rank, milestone, thesis, evidence, payoff, odds
    rows = []
    for n in names:
        t = n["ticker"]
        x = n.get("res") or _ol(t)
        if not x:
            rows.append(f"<tr><td>—</td><td><a href='c/{t}.html'>{esc(t)}</a></td><td class='n'>{pc(n['weight'])}</td><td colspan='9' class='mut'>no scenario model yet</td></tr>")
            continue
        z = x.get("lens") or {}
        th, tp = x.get("thesis_health"), x.get("thesis_prev")
        order = {"broken": 0, "strained": 1, "watch": 2, "intact": 3}
        arrow = "" if not tp or tp == th else (" ↑" if order.get(th, 2) > order.get(tp, 2) else " ↓")
        thc = {"intact": "g", "watch": "w", "strained": "w", "broken": "b"}.get(th, "")
        gn, gb, gh = z.get("growth_now"), z.get("growth_needed_breakeven"), z.get("growth_needed_hurdle")
        gcls = "g" if gn is not None and gh is not None and gn >= gh else ("w" if gn is not None and gb is not None and gn >= gb else "b")
        ie, bp = x.get("implied_multibagger_p_for_breakeven"), x.get("multibagger_probability")
        oc = "g" if ie is not None and bp is not None and bp >= ie else "b"
        prog = z.get("progress")
        dd_ = _drawdown(t)
        trs = tranche_status(t) if not READER else None
        priv = "" if READER else (
            f"<td class='n {'g' if dd_ is not None and dd_ <= -0.30 else ''}' data-v='{dd_ if dd_ is not None else 0}'>{pc(dd_, 0)}</td>"
            + (f"<td class='small' data-v='{trs['done']}'>{trs['done']} of {trs['n']} done" + (f"<div class='mut'>next: {esc(trs['next'])}</div>" if trs.get("next") else "") + "</td>"
               if trs else "<td class='mut small' data-v='-1'>no plan</td>")
            + f"<td class='small'>{_add_cell(x, n)}</td>")
        rows.append(f"<tr><td class='n'>{n.get('rank') or '—'}</td><td><b><a href='c/{t}.html'>{esc(t)}</a></b> <span class='mut small'>{esc(n.get('name'))}</span></td>"
                    f"<td class='n'>{pc(n['weight'])}</td>{_ms_cell(next_milestone(x))}"
                    f"<td class='{thc}'>{esc(th)}{arrow}</td>"
                    f"<td class='n' data-v='{prog or 0}'>" + (f"{z.get('evidence_seen')} of {z.get('evidence_seen', 0) + z.get('evidence_must', 0)}" if prog is not None else "—") + "</td>"
                    f"<td class='n {gcls}' data-v='{gn or 0}'>{pc(gn, 0)}</td><td class='n' data-v='{gb or 0}'>{pc(gb, 0)} / {pc(gh, 0)}</td>"
                    f"<td class='n' data-v='{z.get('upside_x') or 0}'>{nm(z.get('upside_x'), 1)}x / −{pc(z.get('downside_loss'), 0)}</td>"
                    f"<td class='n {oc}' data-v='{bp or 0}'>{pc(bp, 0)} vs {pc(ie, 0) if ie is not None else 'n/a'}</td>"
                    f"{td_ret(x.get('cagr_10y_eur'))}" + priv + f"<td class='small mut'>{esc(x.get('as_of'))}</td></tr>")
    H = lambda lab, tp_, n=True: f"<th{' class=n' if n else ''} title='{esc(tp_)}'>{lab}</th>"  # noqa: E731
    head = ("<tr><th class='n'>#</th><th>Name</th>" + H("Weight", "share of the portfolio") + H("Next milestone", "the next dated test written in advance; meeting it supports the optimistic weights", False)
            + H("Thesis", "thesis health; arrow = change since the previous run", False) + H("Proven", "conditions for success already seen in reported numbers, out of all that must be true")
            + H("Growth now", "revenue growth delivered (latest reported period, year on year)")
            + H("Growth needed (0% / 15%)", "revenue growth a year for 10 years that today's price needs: to break even / to earn 15% a year")
            + H("Best / worst case", "multibagger payoff as a multiple of today's price / loss in the severe-bear case")
            + H("Multibagger odds: ours vs needed", "our probability of the multibagger case vs the probability today's price needs to break even")
            + H("10y a year", "probability-weighted return a year over 10 years on the evidence view (EUR)")
            + ("" if READER else H("From 5y high", "price vs highest close in 5 years; the playbook prefers buying after 30%+ drawdowns") + H("Steps", "step-buy plan (speculative.yaml tranches): done / planned, next trigger", False) + "<th>Add test a/b/c</th>")
            + "<th>Run</th></tr>")
    body.append("<h2>Each name</h2><div class='tw'><table class='sort'><thead>" + head + "</thead><tbody>" + "".join(rows) + "</tbody></table></div>")
    return "".join(body[1:])


OPT_EXPLAIN = ("<b>How to read a speculative name.</b> These companies are priced for markets they may create or win, so a 5-year DCF on "
               "today's numbers mostly says \"too expensive\". Instead each is valued on five futures in 2036: <b>severe bear</b> (most of the money lost), "
               "<b>bear</b>, <b>base</b>, <b>optimistic</b> and <b>multibagger</b> (becomes the leader; used only when it pays at least 3x). Each future has its own "
               "revenue, margin after stock pay, exit multiple, dilution and net cash. The same five futures are weighted three ways: the <b>evidence view</b> "
               "(what the facts support today; decides whether adding money is justified), the <b>conviction view</b> (higher weights for the good cases, "
               "each tied to a dated milestone and reverted if it is missed) and a fixed <b>reference</b> line 10/25/40/20/5 (sensitivity only). "
               "Columns: <b>next milestone</b>; <b>proven</b> = conditions already seen in reported numbers; <b>growth needed</b> = revenue growth a year "
               "the price needs to break even / for 15%, next to growth delivered; <b>best / worst case</b>; <b>odds</b> = our multibagger weight vs the "
               "weight the price needs to break even.")
OPT_ADD_NOTE = " Adds need the add test: evidence multiple &gt; 1.0x, first on asymmetry, milestones met."


def _opt_explain() -> str:
    return OPT_EXPLAIN + ("" if READER else OPT_ADD_NOTE)


def opt_lens_cells(x: dict | None) -> str:
    """Speculative lens cells for one name (outcome-tree results)."""
    if not x:
        return "<td colspan='7' class='mut'>no scenario model yet</td>"
    z = x.get("lens") or {}
    gn, gh, gb = z.get("growth_now"), z.get("growth_needed_hurdle"), z.get("growth_needed_breakeven")
    cls = "g" if gn is not None and gh is not None and gn >= gh else ("w" if gn is not None and gb is not None and gn >= gb else "b")
    ib, ie = x.get("implied_multibagger_p_for_hurdle"), x.get("implied_multibagger_p_for_breakeven")
    bp = x.get("multibagger_probability")
    oc = "g" if ie is not None and bp is not None and bp >= ie else "b"
    th, tp = x.get("thesis_health"), x.get("thesis_prev")
    order = {"broken": 0, "strained": 1, "watch": 2, "intact": 3}
    arrow = "" if not tp or tp == th else (" ↑" if order.get(th, 2) > order.get(tp, 2) else " ↓")
    prog = z.get("progress")
    return (f"<td class='n {cls}' data-v='{gn or 0}' title='revenue growth delivered now (latest reported)'>{pc(gn, 0)}</td>"
            f"<td class='n' data-v='{gb or 0}' title='10-year revenue growth per year the price needs to break even / to return 15% a year'>{pc(gb, 0)} / {pc(gh, 0)}</td>"
            f"<td class='n {oc}' data-v='{bp or 0}' title='our multibagger probability vs the probability the price needs to break even'>{pc(bp, 0)} vs {pc(ie, 0) if ie is not None else 'n/a'}</td>"
            f"<td class='n' data-v='{z.get('upside_x') or 0}' title='multibagger value in year 10 as a multiple of the price today, and the loss in the failure case'>{nm(z.get('upside_x'), 1)}x / −{pc(z.get('downside_loss'), 0)}</td>"
            f"<td class='n' data-v='{prog or 0}' title='conditions for success already seen in reported numbers vs still to prove'>"
            + (f"{z.get('evidence_seen')}/{z.get('evidence_seen', 0) + z.get('evidence_must', 0)}" if prog is not None else "—") + "</td>"
            f"<td title='thesis health; arrow = change since the previous run'>{esc(th)}{arrow}</td>"
            f"{td_ret(x.get('cagr_10y_eur'))}")


OPT_HEAD = ("<th class='n' title='revenue growth delivered now'>Growth now</th>"
            "<th class='n' title='10-year revenue growth per year the price needs: to break even / for 15% a year'>Growth needed (0% / 15%)</th>"
            "<th class='n' title='our multibagger probability vs the probability the price needs to break even'>Multibagger odds: ours vs needed</th>"
            "<th class='n' title='multibagger payoff (× the price today) / failure loss'>Upside / downside</th>"
            "<th class='n' title='must-be-true conditions already seen'>Proven</th><th>Thesis</th>"
            "<th class='n' title='probability-weighted return a year over 10 years, evidence view (EUR). Usually low: it is the basket that should carry the sleeve'>10y a year</th>")


def opt_table(rows: list[dict]) -> str:
    from .outcomes import latest as _ol
    body = "".join(f"<tr><td><b><a href='c/{esc(r['ticker'])}.html'>{esc(r['ticker'])}</a></b> <span class='small mut'>{esc(r.get('name'))}</span></td>"
                   f"<td class='n'>{pc(r.get('weight'))}</td>{opt_lens_cells(_ol(r['ticker']))}</tr>" for r in rows)
    return (f"<div class='tw'><table class='sort'><thead><tr><th>Name</th><th class='n'>Weight</th>{OPT_HEAD}</tr></thead><tbody>{body}</tbody></table></div>"
            f"<details class='adv'><summary>How to read this table</summary><div class='small'>{_opt_explain()}</div></details>")


SCEN_LABEL = {"failure": "Failure · it doesn't work", "muddle": "Muddle · survives, doesn't thrive",
              "success": "Success · works as planned", "multibagger": "Multibagger · becomes the leader"}


def playbook_tab(x: dict) -> str:
    """Speculative playbook model (five scenarios, three lenses) - frameworks/speculative_playbook.md §8."""
    from .playbook import LENSES, SCENARIOS
    Lz, lab = x["lenses"], x["labels"]
    def tr(name, fn, tip=""):
        return f"<tr><td title='{esc(tip)}'>{name}</td>" + "".join(f"<td class='n'>{fn(Lz[l])}</td>" for l in LENSES) + "</tr>"
    tail = lambda v: pc(v, 0) if v is not None else "&gt;100%"  # noqa: E731
    lens_tbl = ("<div class='tw'><table><thead><tr><th></th><th class='n'>Evidence <span class='mut small'>(adds)</span></th>"
                "<th class='n'>Conviction <span class='mut small'>(sizing)</span></th><th class='n'>Reference <span class='mut small'>10/25/40/20/5</span></th></tr></thead><tbody>"
                + tr("Weights: severe bear / bear / base / optimistic / multibagger", lambda z: "/".join(f"{100 * z['weights'][k]:.0f}" for k in SCENARIOS))
                + tr("<b>Expected multiple</b>", lambda z: f"<b>{nm(z['expected_multiple'], 2)}x</b>")
                + tr("Annual return (10y)", lambda z: f"<span class='{ret_cls(z['annual_return'])}'>{pc(z['annual_return'])}</span>")
                + tr("Median scenario", lambda z: f"{esc(lab[z['median']])} {nm(z['median_payoff'], 2)}x")
                + tr("P(loss)", lambda z: pc(z["p_loss"], 0)) + tr("P(≥3x)", lambda z: pc(z["p_ge_3x"], 0))
                + tr("P(≥15%/yr)", lambda z: pc(z["p_ge_15pct"], 0), "payoff ≥ ~4.05x")
                + tr("Weight on optimistic + multibagger", lambda z: pc(z["right_tail_weight"], 0))
                + tr("Right tail the price needs: 1.0x / 2.0x / 15%", lambda z: f"{tail(z['right_tail_needed_1x'])} / {tail(z['right_tail_needed_2x'])} / {tail(z['right_tail_needed_15pct'])}",
                     "combined optimistic + multibagger weight (mixes kept) for break-even, ~7%/yr and 15%/yr")
                + "</tbody></table></div>")
    rv = [r_ for z in Lz.values() for r_ in z.get("reverted") or []]
    sc_rows = ""
    for k in SCENARIOS:
        o, oc = x["scenarios"]["evidence"][k], x["scenarios"]["conviction"][k]
        sc_rows += (f"<tr><td><b>{esc(lab[k])}</b></td><td class='n'>{pc(o['probability'], 0)} / {pc(oc['probability'], 0)}</td>"
                    f"<td class='n'>{nm(o['revenue_2031'], 0)}</td><td class='n'>{nm(o['revenue_2036'], 0)}</td><td class='n'>{pc(o['net_margin_2036'], 1)}</td>"
                    f"<td class='n'>{nm(o['exit_multiple'], 0)}x" + (f" / {nm(oc['exit_multiple'], 0)}x" if abs(oc['exit_multiple'] - o['exit_multiple']) > 1e-9 else "") + "</td>"
                    f"<td class='n'>+{pc(o['dilution'], 0)}</td><td class='n'>{nm(o['net_cash_2036'], 0)}</td><td class='n'>{nm(o['value_ps_2036'], 2)}</td>"
                    f"<td class='n'><b>{nm(o['payoff'], 2)}x</b>" + (f" / {nm(oc['payoff'], 2)}x" if abs(oc['payoff'] - o['payoff']) > 1e-9 else "") + f"</td>{td_ret(o['annual_return'])}</tr>")
        for sg in o.get("segments") or []:
            sc_rows += (f"<tr class='small mut'><td>&nbsp;&nbsp;↳ {esc(sg['name'])}</td><td></td><td></td><td class='n'>{nm(sg['revenue_2036'], 0)}</td><td class='n'>{pc(sg['net_margin_2036'], 1)}</td>"
                        f"<td class='n'>{nm(sg['exit_multiple'], 0)}x</td><td colspan='5' class='n'>value {nm(sg['value_2036'], 0)}</td></tr>")
    sc_tbl = ("<div class='tw'><table class='small'><thead><tr><th>Scenario</th><th class='n'>P evid / conv</th><th class='n'>Rev 2031</th><th class='n'>Rev 2036</th>"
              "<th class='n'>Net margin</th><th class='n'>Exit evid / conv</th><th class='n'>Dilution</th><th class='n'>Net cash 2036</th><th class='n'>Value/sh 2036</th>"
              "<th class='n'>Payoff evid / conv</th><th class='n'>Annual</th></tr></thead><tbody>" + sc_rows + "</tbody></table></div>")
    ir = x["implied_revenue_2036"]
    need = " · ".join(f"{n_}: {nm(ir[k]['revenue_2036'], 0)} ({pc(ir[k]['cagr_from_2026'], 0)}/yr from 2026"
                      + (f", {pc(ir[k]['cagr_from_2027'], 0)} from 2027E" if ir[k].get('cagr_from_2027') is not None else "") + ")"
                      for k, n_ in (("breakeven", "break-even"), ("10pct", "10%/yr"), ("15pct", "15%/yr")) if ir[k]["revenue_2036"] is not None)
    pl = "".join(f"<li>{esc(lab[k])}: 2036 equity {nm(z['equity_2036_evidence'], 0)} (evidence) / {nm(z['equity_2036_conviction'], 0)} (conviction) · "
                 f"{nm(z['vs_largest_company_today'], 1) + 'x the largest company today' if z.get('vs_largest_company_today') is not None else 'largest company not set'}"
                 + (f" · market share {pc(z['market_share_2036'], 0)}" if z.get('market_share_2036') is not None else "") + "</li>" for k, z in x["plausibility"].items())
    ms = "".join(f"<li><b>{esc(mid)}</b> by {esc(m['by'])}: {esc(m['test'])} <span class='mut'>→ {esc(m.get('supports'))}</span> · "
                 f"<span class='pill {'core' if m['status'] == 'met' else ('bad' if m['status'] == 'missed' else 'watch')}'>{esc(m['status'])}</span>{' (due)' if m['due'] else ''}</li>"
                 for mid, m in x["milestones"].items())
    a = x["add_test"]
    yn = lambda v: "<span class='g'>pass</span>" if v else ("<span class='b'>fail</span>" if v is not None else "<span class='mut'>sleeve run</span>")  # noqa: E731
    add = "" if READER else (f"<div class='card small'><b>Add test (fresh money)</b>: (a) evidence multiple &gt; 1.0x {yn(a['a_evidence_gt_1x'])} · "
           f"(b) first on asymmetry {yn(a.get('b_first_on_asymmetry'))} · (c) milestones due met {yn(a['c_milestones_met'])}. "
           "All three are needed for an add or an average-down.</div>")
    g = x["graduation"]
    ev_ = "".join(f"<details><summary><b>{esc(lab[k])}</b> — {esc(x['inputs']['scenarios'][k].get('description'))}</summary><ul>"
                  + "".join(f"<li class='small'>{esc(e)}</li>" for e in x["inputs"]["scenarios"][k].get("evidence") or []) + "</ul></details>" for k in SCENARIOS)
    return ("<h3>Speculative playbook model <span class='small mut'>five scenarios in 2036 · three lenses</span></h3>"
            + help_text("Same scenarios and inputs in every lens; only the weights (and, for conviction, the exit multiple of outcomes still growing ≥15% in 2036) differ. "
                        "The <b>evidence</b> lens decides adds; the <b>conviction</b> lens sizes the position; the <b>reference</b> line is a sensitivity only. "
                        "Every conviction setting above evidence is tied to a dated milestone and reverts if it is missed.")
            + lens_tbl + ("<div class='flag'>" + esc("; ".join(rv)) + "</div>" if rv else "") + add + sc_tbl
            + (f"<p class='small'><b>What the price needs</b> (base-case margin, multiple, dilution): {need}."
               + (" <b>Break-even already needs more than the base case: the price is pricing success.</b>" if x.get("price_pricing_success") else "") + "</p>")
            + (f"<h3>Plausibility</h3><ul class='small'>{pl}</ul>" if pl else "")
            + (f"<h3>Milestones tied to conviction</h3><ul class='small'>{ms}</ul>" if ms else "")
            + ("<h3>Falsification · next two quarters</h3><ul class='small'>" + "".join(f"<li>{esc(z)}</li>" for z in x["falsification"]) + "</ul>" if x["falsification"] else "")
            + ("<h3>Thesis-break triggers (sell, not trim)</h3><ul class='small'>" + "".join(f"<li>{esc(z)}</li>" for z in x["thesis_breaks"]) + "</ul>" if x["thesis_breaks"] else "")
            + f"<p class='small'>Graduation: owner FCF 4 quarters {'✓' if g['owner_fcf_4q'] else '✗'} · base central two reviews {'✓' if g['base_central_two_reviews'] else '✗'} · "
            f"~3 years listed {'✓' if g['listed_3y'] else '✗'}</p>"
            + "".join(f"<div class='flag'>{esc(f)}</div>" for f in x["flags"]) + f"<h3>Evidence</h3>{ev_}"
            + ("<h3>External models (inputs only)</h3><ul class='small'>" + "".join(f"<li>{esc(z)}</li>" for z in x["external"]) + "</ul>" if x.get("external") else "")
            + f"<p class='small mut'>Run {esc(x['as_of'])} · inputs companies/{esc(x['ticker'])}/speculative.yaml · the unified DCF is reference, not decision.</p>")


def outcomes_tab(t: str) -> str | None:
    from .outcomes import OUTCOMES, latest
    x = latest(t)
    if not x:
        return None
    if x.get("model") == "playbook_v1":
        try:            # add test (b) is a sleeve-level result
            from .outcomes import sleeve as _sl
            order = _sl().get("asymmetry_order") or []
            if order:
                x["add_test"]["b_first_on_asymmetry"] = order[0] == t
        except Exception:  # noqa: BLE001
            pass
        return playbook_tab(x)
    def _mg(k, o):
        m = o.get("margin_y10", x["inputs"]["outcomes"][k].get("margin_y10"))
        return pc(m, 0) if m is not None else "—"

    def _mx(k, o):
        m = o.get("exit_multiple", x["inputs"]["outcomes"][k].get("exit_multiple"))
        return nm(m, 0) if m is not None else "—"
    rows = ""
    for k, o in x["outcomes"].items():
        rows += (f"<tr><td><b>{SCEN_LABEL.get(k, k)}</b></td><td class='n'>{pc(o['probability'], 0)}</td><td class='n'>{nm(o['revenue_y10'], 0) if o['revenue_y10'] else '—'}</td>"
                 f"<td class='n'>{_mg(k, o)}</td><td class='n'>{_mx(k, o)}</td>"
                 f"<td class='n'>{nm(o['value_ps_y10'], 2)}</td><td class='n'>{nm(o['payoff'], 2)}x</td>{td_ret(o['cagr_10y_eur'])}</tr>")
        for sg in o.get("segments") or []:
            rows += (f"<tr class='small mut'><td>&nbsp;&nbsp;↳ {esc(sg.get('name'))}</td><td></td><td class='n'>{nm(sg['revenue_y10'], 0)}</td>"
                     f"<td class='n'>{pc(sg['margin_y10'], 0)}</td><td class='n'>{nm(sg['exit_multiple'], 0)}</td><td class='n' colspan='3'>value {nm(sg['value_y10'], 0)}</td></tr>")
        mb = o.get("margin_build")
        if mb:
            parts = " · ".join(f"{esc(c)} {pc(v.get('value') if isinstance(v, dict) else v, 0)}" for c, v in (mb.get("costs") or {}).items())
            rows += (f"<tr class='small mut'><td colspan='8'>&nbsp;&nbsp;↳ margin build: {parts} · tax {pc(mb.get('tax_rate'), 0)}"
                     + (f" · reinvestment {pc(mb.get('reinvestment_pct'), 0)}" if mb.get("reinvestment_pct") else "") + "</td></tr>")
        if o.get("option_payoffs"):
            rows += (f"<tr class='small mut'><td colspan='8'>&nbsp;&nbsp;↳ without options {nm(o['payoff_core'], 2)}x · if every option works "
                     f"{nm(o['payoff_if_options_work'], 2)}x</td></tr>")
    if x.get("options"):
        rows += "".join(f"<tr><td colspan='8' class='small'><b>Option: {esc(op['name'])}</b> (P {pc(op['probability'], 0)}): adds "
                        f"{nm(op['expected_payoff_contribution'], 2)}x to the expected payoff · {esc(op.get('description') or '')}</td></tr>" for op in x["options"])
    ev = "".join(f"<details><summary><b>{SCEN_LABEL.get(k, k)}</b> — {esc(x['inputs']['outcomes'][k].get('description'))}</summary><ul>"
                 + "".join(f"<li class='small'>{esc(e)}</li>" for e in x["inputs"]["outcomes"][k].get("evidence") or []) + "</ul></details>" for k in OUTCOMES)
    sp = "".join(f"<li class='small'>{esc(z.get('signal'))} <span class='mut'>→ {esc(z.get('moves'))} · by {esc(z.get('by'))}</span></li>" for z in x["inputs"].get("signposts") or [])
    ib, ie = x["implied_multibagger_p_for_hurdle"], x["implied_multibagger_p_for_breakeven"]
    z = x.get("lens") or {}
    lens = ""
    if z:
        lens = ("<h3>Speculative lens</h3><div class='tw'><table class='small'><thead><tr>" + OPT_HEAD + "</tr></thead><tbody><tr>"
                + opt_lens_cells(x) + "</tr></tbody></table></div>"
                f"<p class='small'>The price needs <b>{pc(z.get('growth_needed_breakeven'), 0)}</b> a year of revenue growth for 10 years to break even and "
                f"<b>{pc(z.get('growth_needed_hurdle'), 0)}</b> for 15% a year (at the success case's {pc(z.get('success_margin_y10'), 0)} owner margin and "
                f"{nm(z.get('success_multiple'), 0)}x exit). The company grows <b>{pc(z.get('growth_now'), 0)}</b> today; our success case assumes "
                f"{pc(z.get('growth_success_case'), 0)} a year. A multibagger pays {nm(z.get('upside_x'), 1)}x today's price; failure loses "
                f"{pc(z.get('downside_loss'), 0)}.</p><details class='adv'><summary>How to read this</summary><div class='small'>{_opt_explain()}</div></details>")
    return (lens + "<div class='grid g4'>"
            f"<div class='card kpi'><div class='l'>10y prob-weighted (EUR)</div><div class='v {ret_cls(x['cagr_10y_eur'])}'>{pc(x['cagr_10y_eur'])}</div><div class='small mut'>expected payoff {nm(x['expected_payoff'], 2)}x · median: {esc(x['median_outcome'])}"
            + (f" · without options {nm(x['expected_payoff_core'], 2)}x" if x.get('options') else "") + "</div></div>"
            f"<div class='card kpi'><div class='l'>Multibagger payoff</div><div class='v'>{nm(x['multibagger_payoff'], 1)}x</div><div class='small mut'>at P {pc(x['multibagger_probability'], 0)}</div></div>"
            f"<div class='card kpi'><div class='l'>Price-implied P(multibagger)</div><div class='v'>{pc(ib, 0) if ib is not None else 'n/a'}</div><div class='small mut'>for 15%/yr · break-even {pc(ie, 0) if ie is not None else 'n/a'}</div></div>"
            f"<div class='card kpi'><div class='l'>P(loss &gt; 50%)</div><div class='v'>{pc(x['p_loss_gt_50'], 0)}</div><div class='small mut'>P(any loss) {pc(x['p_loss'], 0)} · evidence {esc(x.get('evidence_score'))}/5 · thesis {esc(x.get('thesis_health'))}</div></div></div>"
            "<table style='margin-top:12px'><thead><tr><th>Outcome</th><th class='n'>P</th><th class='n'>Revenue y10</th><th class='n'>Margin y10</th><th class='n'>Multiple</th><th class='n'>Value/sh y10</th><th class='n'>Payoff</th><th class='n'>10y CAGR</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>"
            + ("".join(f"<div class='flag'>{esc(f)}</div>" for f in x["flags"]))
            + f"<h3>Evidence</h3>{ev}" + (f"<h3>Signposts</h3><ul>{sp}</ul>" if sp else "")
            + f"<p class='small mut'>Run {esc(x['as_of'])} · inputs companies/{esc(t)}/outcomes.yaml · the Valuation tab (unified DCF) is reference, not decision, for this sleeve.</p>")



def build_holdings_editor(D: dict) -> str:
    from .holdings_io import load
    h = load()
    rows = "".join(
        f"<tr data-t='{esc(p['ticker'])}'><td><b>{esc(p['ticker'])}</b> <span class='small mut'>{esc(p.get('name'))}</span></td>"
        f"<td><span class='pill {esc(p.get('sleeve'))}'>{esc(p.get('sleeve'))}</span></td>"
        f"<td class='n mut'>{pc(p.get('weight_snapshot', p['weight']))}</td><td class='n'>{pc(p['weight'])}</td>"
        f"<td class='n'><input class='hw' type='number' step='0.1' min='0' max='100' value='{float(p.get('weight_snapshot', p['weight'])) * 100:.1f}' data-t='{esc(p['ticker'])}'> %</td>"
        f"<td class='n'><input class='hpx' type='number' step='any' placeholder='price' style='width:80px' data-t='{esc(p['ticker'])}' title='trade price (optional, for the trades log and the Portfolio Corner)'>"
        f" <input class='havg' type='number' step='any' placeholder='avg cost' style='width:80px' data-t='{esc(p['ticker'])}' title='your average purchase price (optional; for sells and trims)'></td>"
        f"<td><button onclick=\"hRemove('{esc(p['ticker'])}',this)\" title='remove: the name moves to the watchlist (research kept)'>Remove</button></td></tr>"
        for p in h["positions"])
    wl = "".join(f"<option value='{esc(r['ticker'])}'>{esc(r['ticker'])} · {esc(r.get('name'))}</option>" for r in h.get("watchlist") or [])
    dr = h.get("drift") or {}
    body = f"""<h1>Edit holdings <span class='small mut'>snapshot {esc(h.get('as_of'))}{(' · drifted to ' + esc(dr.get('prices_as_of'))) if dr.get('prices_as_of') else ''}</span></h1>
{help_text("Tell Expanse what you hold after a trade. Three ways: edit the table, paste a list, or upload a screenshot of your broker. "
           "Every change is shown as a preview first; saving writes portfolio/holdings.yaml, keeps a dated copy in portfolio/history/, adds a journal line, "
           "then recomputes drift, performance, stress and the pages. Weights you enter are your actual weights today (they become the new snapshot).")}
<div class='nosrv card'>Editing needs the dashboard server (it is normally always on: <code>uv run expanse ui --install-service</code>). Terminal: <code>uv run expanse holdings set EXMP=6.5% …</code>, <code>add</code>, <code>remove</code>, <code>import file.png|txt</code>.</div>
<div class='srvonly'>
<div class='tabwrap'><div class='tabs'><button class='on' data-t='h-edit' onclick="tab('h-edit',this)">1 · Edit positions</button>
<button data-t='h-paste' onclick="tab('h-paste',this)">2 · Paste a list (weights or trades)</button><button data-t='h-img' onclick="tab('h-img',this)">3 · Upload a screenshot</button></div>
<div class='tab on' id='h-edit'>
 <p class='help'>Change the weight (your actual % today), remove a name, or add one. 'Today (drifted)' is what prices alone did to your last snapshot.</p>
 <table id='htab'><thead><tr><th>Name</th><th>Sleeve</th><th class='n'>Snapshot</th><th class='n'>Today (drifted)</th><th class='n'>New weight</th><th class='n'>Trade price · avg cost <span class='mut'>(optional)</span></th><th></th></tr></thead><tbody>{rows}</tbody></table>
 <div class='card' style='margin-top:10px'><b>Add a name</b>
  <div style='display:flex;gap:6px;flex-wrap:wrap;margin-top:6px'>
   <input id='nT' placeholder='ticker (e.g. __EX_T2__)' list='wl' style='width:140px'><datalist id='wl'>{wl}</datalist>
   <input id='nW' type='number' step='0.1' placeholder='weight %' style='width:90px'>
   <select id='nS'><option>satellite</option><option>core</option><option>speculative</option></select>
   <input id='nN' placeholder='name (new names)' style='width:180px'><input id='nC' placeholder='country' style='width:120px'>
   <input id='nY' placeholder='Yahoo symbol if not US (e.g. __EX_Y__)' style='width:220px'>
   <input id='nP' type='number' step='any' placeholder='buy price' style='width:90px'>
   <button onclick='hAdd()'>Add</button></div>
  <div class='small mut' style='margin-top:4px'>Watchlist names keep their research. A brand-new name gets a company page after a Full due diligence.</div></div>
 <div style='margin-top:10px'>Cash <input id='hCash' type='number' step='0.1' value='{float(h.get('cash_snapshot', h.get('cash')) or 0) * 100:.1f}' style='width:80px'> %
  · date of these weights <input id='hDate' type='date' value='{dt.date.today()}'>
  · <label><input type='checkbox' id='hNorm' checked> scale to 100%</label></div>
</div>
<div class='tab' id='h-paste'>
 <p class='help'>One position per line, name or ticker plus weight: <code>__EX_P1__</code>, <code>__EX_P2__</code>, <code>cash 2%</code>. Or paste your broker's table (ticker + weight columns; other columns are ignored). The list is the <b>whole portfolio</b>.
 Then choose: <b>weights only</b> (nothing traded: exact weights, no trades logged; refused if the names differ) or <b>as trades</b> (names you don't list move to the watchlist).</p>
 <textarea id='hText' rows='14' style='width:100%;max-width:640px;background:var(--panel2);color:var(--fg);border:1px solid var(--line);border-radius:8px;padding:8px'></textarea>
 <div><button onclick='hParse()'>Read list</button></div>
</div>
<div class='tab' id='h-img'>
 <p class='help'>A screenshot of your broker's allocation (name + %). It is read on this Mac (Apple Vision OCR), never uploaded anywhere. Treated as the <b>whole portfolio</b>.</p>
 <input type='file' id='hFile' accept='image/png,image/jpeg,image/heic'> <button onclick='hUpload()'>Read screenshot</button> <span id='hUpMsg' class='small mut'></span>
</div></div>
<div style='margin-top:14px'><button onclick='hPreview()'>Preview changes</button> <span class='small mut'>nothing is saved until you confirm</span></div>
<div id='hPrev' class='card' style='display:none;margin-top:10px'></div>
</div>"""
    return page("Edit holdings", body, "holdings.html")


def build_models(D: dict) -> str:
    """DCF models (Muse Part E, 2026-12-22): ui_pages.build_models."""
    from .ui_pages import build_models as _bm
    return _bm(D)


def build_models_v1(D: dict) -> str:
    rows = []
    for r in sorted(D["rows"], key=lambda r: (not r["held"], r["ticker"])):
        t, v = r["ticker"], r["views"]
        if not company_dir(t).exists():
            continue
        uy = load_yaml(company_dir(t) / "unified.yaml") or {}
        src = "holdco NAV (engine)" if not uy else (f"{uy.get('main')} · " + ("your sheet" if uy.get("main_source", "user") == "user" else "Expanse-built")
                                                   + (f" + {uy['cross_check']['model']} cross-check" if uy.get("cross_check") else ""))
        rows.append(f"<tr><td><a href='c/{t}.html#valuation'><b>{esc(t)}</b></a> <span class='small mut'>{esc(r.get('name'))}</span></td>"
                    f"<td>{'held' if r['held'] else 'watchlist'}</td><td class='small'>{esc(src)}</td>"
                    f"{td_ret(v.get('user5'))}{td_ret(v.get('cio5') if v.get('has_cio') else None) if v.get('has_cio') else '<td class=\'n mut\'>=</td>'}{td_ret(v.get('eng5'))}"
                    f"<td class='n'>{nm(v.get('value'), 1)}</td><td class='n'>{nm(v.get('price'), 2)}</td><td class='small'><a href='c/{t}.html#valuation'>open DCF →</a></td></tr>")
    th = ("<div class='tw'><table class='sort'><thead><tr><th>Name</th><th></th><th>Model structure</th><th class='n'>Your model 5y</th><th class='n'>CIO 5y</th>"
          "<th class='n'>Engine 5y</th><th class='n'>Value / share</th><th class='n'>Price</th><th></th></tr></thead><tbody>")
    hr = [x for x in rows if "<td>held</td>" in x]
    wr = [x for x in rows if "<td>held</td>" not in x]
    body = ("<h1>DCF models</h1>" + help_text("Every name's model in one place. Open a DCF to see the full year-by-year build for your model (today's facts), "
            "the CIO view and the Expanse engine, with the terminal value, the bridge to value per share, the WACC and your five cases.")
            + section("Holdings", len(hr), th + "".join(hr) + "</tbody></table></div>")
            + (section("Watchlist (researched)", len(wr), th + "".join(wr) + "</tbody></table></div>", open_=False) if wr else ""))
    return page("DCF models", body, "models.html")


def _news_row(x: dict, show_ticker: bool = True, pre: str = "") -> str:
    lvl = x["level"]
    cls = {"High": "b", "Medium": "w", "Noise": "mut"}[lvl]
    th = (" <span class='pill' title='touches a thesis test: " + esc(", ".join(x["thesis"])) + "'>thesis</span>") if x.get("thesis") else ""
    link = f"<a href='{esc(x['url'])}' target='_blank' rel='noopener'>{esc(x['title'])}</a>" if x.get("url") else esc(x["title"])
    exp = ""
    if lvl == "High":
        note = (x["title"][:180]).replace("'", " ").replace('"', " ").replace("\\\\", " ")
        exp = (f"<button class='srvonly small' onclick=\"act('agent_news',{{ticker:'{esc(x['ticker'])}',note:'{esc(note)} ({esc(x.get('source'))} {esc(x.get('date'))})'}})\" "
               "title='an agent writes what this means for the thesis (minutes, model credits)'>Explain</button>")
    return (f"<tr data-lvl='{lvl}' data-held='{1 if x.get('held') else 0}' data-t='{esc(x['ticker'])}' data-d='{esc(x.get('date'))}'>"
            f"<td class='small' style='white-space:nowrap'>{esc(x.get('date'))}</td>"
            + (f"<td><a href='{pre}c/{esc(x['ticker'])}.html'><b>{esc(x['ticker'])}</b></a></td>" if show_ticker else "")
            + f"<td class='{cls} small'><b>{esc(lvl)}</b></td><td class='small'>{esc(x.get('event') or '')}{th}</td>"
            f"<td>{link}{('<div class=small mut>' + esc(x['summary'][:200]) + '</div>') if x.get('summary') and lvl != 'Noise' else ''}</td>"
            f"<td class='small mut'>{esc(x.get('source'))}</td><td>{exp}</td></tr>")


def build_news(D: dict) -> str:
    """News (Muse Part I, 2026-12-22): ui_sections.build_news."""
    from .ui_sections import build_news as _bn
    return _bn(D)


def build_news_old(D: dict) -> str:
    from .news import load
    d = load()
    items = d.get("items") or []
    from collections import Counter
    c = Counter(x["level"] for x in items)
    no_feed = ", ".join(d.get("no_feed") or [])
    body = [f"<h1>News <span class='small mut'>{('updated ' + esc(d.get('fetched', '')).replace('T', ' ')) if d.get('fetched') else 'not fetched yet'}</span></h1>",
            help_text("The latest meaningful news per name: SEC filings (8-K / 6-K / late-filing notices, labelled by item), company press releases "
                      "(configured per name in research/news_sources.yaml) and Yahoo headlines that name the company and match a material event "
                      "(results, guidance, M&amp;A, management, investigations, regulation…). <b>High</b> = official material event or a headline that touches a "
                      "thesis test; <b>Medium</b> = other relevant; noise (commentary, lists, market wraps) is hidden. Act only at earnings / quarterly reviews: "
                      "use <b>Explain</b> on a High item to have an agent write what it means for the thesis."),
            action_bar([("news",)], "Update"),
            "<details class='adv srvonly'><summary>Refresh selected names</summary><div class='small' style='margin:6px 0'>"
            "<button onclick=\"nPick('held')\">holdings</button> <button onclick=\"nPick('wl')\">watchlist</button> "
            "<button onclick=\"nPick('none')\">clear</button> <span class='mut'>tick names, then</span> "
            "<button class='ok' onclick='nRefreshSel()'>Refresh selected</button></div><div id='nPicker' style='columns:6;font-size:12px'>"
            + "".join(f"<label style='display:block'><input type='checkbox' class='npk' value='{esc(r['ticker'])}' data-held='{1 if r['held'] else 0}'> "
                      f"{'<b>' if r['held'] else ''}{esc(r['ticker'])}{'</b>' if r['held'] else ''}{'' if r['held'] or r.get('researched') else ' <span class=mut>·new</span>'}</label>"
                      for r in sorted(D["rows"], key=lambda r: (not r["held"], not r.get("researched"), r["ticker"])))
            + "</div></details>",
            f"<div class='segs' style='margin:6px 0'><label class='small'><input type='checkbox' id='nHigh' checked onchange='nFilt()'> High only</label>"
            "<label class='small'><input type='checkbox' id='nHeld' onchange='nFilt()'> held only</label>"
            "<label class='small'><input type='checkbox' id='nNoise' onchange='nFilt()'> show noise</label>"
            "<select id='nDays' onchange='nFilt()'><option value='7'>last 7 days</option><option value='30' selected>last 30 days</option><option value='90'>last 90 days</option></select>"
            "<input class='search' id='nQ' placeholder='filter by name / text…' oninput='nFilt()'>"
            f"<span class='sp'></span><span class='small mut'>High {c.get('High', 0)} · Medium {c.get('Medium', 0)} · noise {c.get('Noise', 0)}</span></div>",
            "<div class='tw'><table id='news'><thead><tr><th>Date</th><th>Name</th><th>Level</th><th>Event</th><th>Headline</th><th>Source</th><th></th></tr></thead><tbody>"
            + "".join(_news_row(x) for x in items) + "</tbody></table></div>",
            (f"<p class='small mut'>No free press-release feed for: {esc(no_feed)} (Yahoo headlines and, where US-listed, SEC filings only).</p>" if no_feed else ""),
            "<script>function nFilt(){const h=document.getElementById('nHigh').checked,he=document.getElementById('nHeld').checked,no=document.getElementById('nNoise').checked,"
            "d=+document.getElementById('nDays').value,q=document.getElementById('nQ').value.toLowerCase(),cut=new Date(Date.now()-d*864e5).toISOString().slice(0,10);"
            "document.querySelectorAll('#news tbody tr').forEach(r=>{const l=r.dataset.lvl;let ok=(no||l!=='Noise')&&(!h||l==='High')&&(!he||r.dataset.held==='1')&&(!r.dataset.d||r.dataset.d>=cut)"
            "&&(!q||r.innerText.toLowerCase().includes(q));r.style.display=ok?'':'none'})}onReady(nFilt);"
            "function nPick(w){document.querySelectorAll('.npk').forEach(c=>c.checked=w==='held'?c.dataset.held==='1':w==='wl'?c.dataset.held==='0':false)}"
            "function nRefreshSel(){const t=[...document.querySelectorAll('.npk:checked')].map(c=>c.value);if(!t.length){alert('tick at least one name');return}act('news_some',{tickers:t})}</script>"]
    return page("News", "".join(body), "news.html")


def news_strip() -> str:
    from .news import load
    d = load()
    hi = [x for x in d.get("items") or [] if x["level"] == "High"]
    if not d.get("items"):
        return ""
    js = json.dumps([x.get("date") for x in hi])
    return (f"<div class='card' style='margin-top:14px' id='newsStrip'><b><a href='news.html'>News</a></b> "
            f"<span class='small' id='newsNew'></span> <span class='small mut'>· {len(hi)} high-importance items in the last 90 days · updated "
            f"{esc((d.get('fetched') or '').replace('T', ' ')[:16])}</span>"
            "<div class='small' style='margin-top:4px'>" + " · ".join(
                f"<a href='c/{esc(x['ticker'])}.html#overview'><b>{esc(x['ticker'])}</b></a> {esc(x['title'][:70])}" for x in hi[:4]) + "</div></div>"
            f"<script>(function(){{const ds={js};const k='xf-news-seen';const last=localStorage.getItem(k)||'0000';const n=ds.filter(d=>d&&d>last).length;"
            "document.getElementById('newsNew').innerHTML=n?`<b class=\"b\">${n} new since your last visit</b>`:'no new important items since your last visit';"
            "window.addEventListener('beforeunload',()=>localStorage.setItem(k,new Date().toISOString().slice(0,10)))})()</script>")


def build_corner_page(D: dict, out: Path) -> str:
    """Latest Portfolio Corner draft (Substack): rendered preview, copy-to-clipboard markdown, chart downloads."""
    base = root() / "portfolio" / "corner"
    months = sorted([p.name for p in base.iterdir() if p.is_dir() and (p / "corner.md").exists()], reverse=True) if base.exists() else []
    head = ("<h1>Portfolio Corner <span class='small mut'>Substack monthly draft</span></h1>"
            + help_text("A ready-to-paste draft of your monthly Portfolio Corner: holdings in your groups, trades of the month (from the editor's trade log), "
                        "watchlist changes, weighted quality metrics with coverage, approximate performance, and what changed in the models. "
                        "Write the narrative and podcast picks, copy the markdown into Substack, and upload the chart images. "
                        "Groups and labels: <code>portfolio/corner_groups.yaml</code>.")
            + action_bar([("corner",)], "Update"))
    if not months:
        return page("Portfolio Corner", head + "<div class='card'>No draft yet: press Build this month's draft (or <code>uv run expanse corner</code>).</div>", "corner.html")
    m = months[0]
    md = (base / m / "corner.md").read_text()
    cdir = out / "corner" / m
    cdir.mkdir(parents=True, exist_ok=True)
    imgs = []
    for f in sorted((base / m / "charts").glob("*.png")):
        shutil.copy(f, cdir / f.name)
        imgs.append(f.name)
    gallery = "".join(f"<div class='card' style='padding:8px'><img src='corner/{esc(m)}/{esc(f)}' style='width:100%;border-radius:8px'>"
                      f"<div class='small'><a href='corner/{esc(m)}/{esc(f)}' download>download {esc(f)}</a></div></div>" for f in imgs)
    hist = " · ".join(f"<span class='pill'>{esc(x)}</span>" for x in months[:12])
    body = (head + f"<div class='small mut'>Drafts: {hist} · showing <b>{esc(m)}</b> · file <code>portfolio/corner/{esc(m)}/corner.md</code></div>"
            "<div class='segs' style='margin:10px 0'><button class='seg on' onclick=\"navigator.clipboard.writeText(document.getElementById('cornerMd').value);efBanner('Markdown copied: paste it into Substack','g')\">Copy markdown</button></div>"
            f"<textarea id='cornerMd' style='display:none'>{esc(md)}</textarea>"
            f"<div class='grid g2'><div class='md fw card'>{md_to_html(md)}</div><div class='grid' style='align-content:start'>{gallery}</div></div>")
    return page("Portfolio Corner", body, "corner.html")


def build_framework(D: dict) -> str:
    """The investing framework (frameworks/investing_framework.md), rendered; single source of truth for the Guide."""
    fp = root() / "frameworks" / "investing_framework.md"
    if not fp.exists():
        return page("Framework", "<h1>Investing framework</h1><div class='card'>frameworks/investing_framework.md not found.</div>", "framework.html")
    txt = fp.read_text()
    if READER:
        # reader edition: drop internal source references, the open-points log and the file map
        txt = re.sub(r"(?m)^\*Source:.*\*\s*$", "", txt)
        txt = re.split(r"(?m)^## Appendix A", txt)[0]
        txt = re.sub(r"(?m)^- \[Appendix [AB].*$", "", txt)
        txt = re.sub(r"> \*\*What this document is\.\*\*.*?(?=\n\n\*\*Contents)", "> A plain-language summary of the investing framework behind every number in this edition.", txt, flags=re.S)
    html_ = md_to_html(txt)
    upd = dt.datetime.fromtimestamp(fp.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
    meta = ("" if READER else f"<div class='small mut' style='margin-bottom:6px'>Source: <code>frameworks/investing_framework.md</code> · "
            f"last edited {esc(upd)} · edit the file and the dashboard shows it at the next rebuild</div>")
    return page("Framework", f"{meta}<div class='md fw card'>{html_}</div>", "framework.html")


def _views_guide() -> str:
    from .ui_copy import views_box, views_example
    return views_box("You" if READER else "your", open_=True, example=views_example(), title="your model, the CIO view and the engine")


def build_guide(D: dict) -> str:
    """How-to and reference: what each button does, where it lives, when to use it; what every number means."""
    howto = [
        ("Buttons are always on", "A small local server runs in the background from login (<code>uv run expanse ui --install-service</code>, done once; "
         "<code>--uninstall-service</code> removes it). Bookmark <a href='http://127.0.0.1:8765'>http://127.0.0.1:8765</a>; opening <code>ui/index.html</code> as a file also "
         "switches to it automatically. A browser page cannot run programs on your Mac by itself, so the server is what runs the jobs; it only listens on this Mac, "
         "only runs the listed actions and only accepts clicks from its own pages (secret token). If the buttons are missing, the server is not running."),
        ("Before a quarterly review", "Portfolio → <b>Refresh prices &amp; models</b> (≈3–5 min). Then read Monitors (anything at BREAK?), Changes "
         "(what moved and why), Decisions (proposals waiting for you) and the Portfolio ranking."),
        ("After a company reports", "Open the company → <b>Update</b> → <b>Earnings review</b> with the quarter (e.g. Q3-2026). The agent fills the "
         "monitors, updates the facts and model, and writes an act / no-act note. This is the only time the rules allow acting."),
        ("You changed your Google sheet", "Freshness &amp; calendar → <b>Re-read your sheets</b>, or on one company → Research jobs → <b>DCF-only refresh</b>."),
        ("Agree or disagree with a proposal", "Decisions (or the company's Proposals section) → <b>Accept</b> / <b>Reject</b>. Accepted items become "
         "overrides of your input, with your ruling; the model reruns. Undo is under 'Decided'."),
        ("You traded (bought, sold, trimmed, added)", "Portfolio → <b>✎ Edit holdings</b> (or More → Edit holdings): change the weights, remove or add a name, "
         "or paste a list / upload a broker screenshot of the whole portfolio. You always see a preview first. Saving keeps a dated copy and a journal line; "
         "removed names move to the watchlist with their research."),
        ("Update weights, nothing traded (exact)", "Copy the weights from your broker (list or table), then in a terminal <code>uv run expanse weights</code> "
         "(reads the clipboard; or pass a screenshot / file). Or Edit holdings → Paste / Screenshot → <b>Save as weights only</b>. Same names as your "
         "holdings: exact weights saved, no trades logged, drift / performance / stress updated. Different names or a total more than 1% from 100%: "
         "nothing is saved and it tells you why (a different list is a trade: use the full import)."),
        ("Why weights move without trades", "Between your snapshots, weights drift with prices (a name that rose 10% has a bigger weight). "
         "Refresh prices &amp; models and Update performance recompute this; the holdings table shows the change vs your snapshot. "
         "Performance links the periods between your snapshots, so trades don't distort it."),
        ("Find your way around", "Left sidebar: Portfolio, Analysis, Research and System pages (⟨ collapses it). Top bar: type a ticker or name in the "
         "search box (or press /) and Enter to jump to it; Jobs shows running jobs; ◐ switches dark / light. In the holdings table, click the column "
         "chips to show or hide columns and drag rows to reorder (both remembered by your browser; 'reset' restores them). On a company page the "
         "price chart has range buttons and shows your 15%-return buy price and the model value."),
        ("Write the monthly Portfolio Corner", "Research → <b>Portfolio Corner</b> → Build this month's draft. It writes holdings in your Substack groups, "
         "trades of the month (record trade prices in Edit holdings), watchlist changes, weighted quality metrics, performance and model changes, "
         "plus chart images. Add your narrative and podcast picks, Copy markdown into Substack, upload the charts."),
        ("Publish the Expanse Navigator Edition", "<code>uv run expanse reader --password \"…\" --publish</code> builds a read-only copy of the dashboard for "
         "paid subscribers (no buttons, no decisions, no private notes; a privacy scan blocks the build otherwise), encrypts every page and uploads "
         "it to Cloudflare Pages. Preview without a password: <code>uv run expanse reader</code> and open reader/index.html. See README."),
        ("Follow the news", "<b>News</b> page (and 'Latest news' on each company): SEC filings, company press releases and headlines that name the "
         "company, ranked High / Medium with noise hidden. Refresh news updates it (≈30 s; also part of Refresh prices &amp; models). "
         "On a High item, <b>Explain</b> asks an agent what it means for the thesis; decisions still wait for earnings."),
        ("Know your work is backed up", "Everything is pushed to your private GitHub repository after every commit, at login, every 6 hours and at 22:30 "
         "while the Mac is on. Freshness &amp; calendar shows the last backup (red after 2 days) and has a Back up now button."),
        ("See a full DCF", "Open any company → <b>DCF model</b> tab (or the <b>DCF models</b> page): your model with today's facts, the CIO view "
         "and the engine, each year by year, with the terminal value, the bridge to value per share, the WACC and your five cases. "
         "The Excel link has live formulas for your model and the CIO view."),
        ("Read the monitors", "Monitors page: tests written in advance. Break signal = conclusive and due (confirm at earnings); Watch = early warning; "
         "Not comparable = the reading is a different period than the test. A switch needs a confirmed break and a ≥3-pt better idea."),
        ("Consider a new name", "Watchlist → triage score; open the name → <b>Fit memo</b>; More → Fit shows what adding it does to the portfolio."),
        ("Follow a running job", "Header → <b>Jobs</b>: status, live log and duration. The page reloads by itself when a job finishes. "
         "Agent jobs (minutes, use model credits) ask for confirmation and run one at a time; fast jobs run immediately."),
    ]
    H = "".join(f"<div class='card' style='margin-bottom:8px'><b>{t}</b><div class='small' style='margin-top:4px'>{d}</div></div>" for t, d in howto)
    order = ["refresh_all", "perf", "gsheet_all", "calendar", "stress", "outcomes_all", "rebuild", "refresh", "engine_run", "agent_earnings",
             "agent_dcf", "agent_rerun", "agent_dd", "agent_fit"]
    A = "".join(f"<tr id='a-{k}'><td><b>{esc(ACTIONS[k]['label'])}</b><div class='small mut'>{esc(ACTIONS[k]['where'])}</div></td>"
                f"<td class='small'>{esc(ACTIONS[k]['does'])}</td><td class='small'>{esc(ACTIONS[k]['when'])}</td><td class='small'>{esc(ACTIONS[k]['time'])}</td>"
                f"<td class='small mut'>{esc(ACTIONS[k]['writes'])}<div><code>{esc(ACTIONS[k]['cli'])}</code></div></td></tr>" for k in order)
    G = "".join(f"<dt>{esc(k)}</dt><dd>{esc(v)}</dd>" for k, v in GLOSSARY)
    rules = ("<ul class='small'><li>Act only at earnings or quarterly reviews, not on headlines.</li>"
             "<li>Switch only if the expected-return gap is ≥ 3 pts a year <b>and</b> a thesis-break monitor has hit.</li>"
             "<li>Fund new ideas from the lowest-ranked plain satellites first, then near-core satellites, then core. Never from speculative unless its thesis broke.</li>"
             "<li>Speculative: buy in steps (ideally after 30%+ drawdowns); adds only if the add test passes (evidence multiple &gt; 1.0x, first on asymmetry, milestones met); no valuation trims; exit only on a thesis break.</li>"
             "<li>Sizing references (guidance, not limits): core up to 7% initially (alert 10%, or 12% if Q ≥ 80); near-core satellite 7% (alert 9%); other satellites ~5% (alert 6%).</li>"
             "<li>Buttons never edit your Google sheets; every model change is a dated run, so nothing is overwritten.</li></ul>")
    body = ("<h1>Guide</h1><p class='lead'>What each button does, where to find it, and what the numbers mean. Buttons sit in the section they "
            "affect: prices on Portfolio, performance on Performance, sheets and calendar on Freshness, company jobs on each company page.</p>"
            "<div class='card' style='margin:10px 0'><b>Your investing framework</b> — objectives, quality, valuation, speculative, portfolio construction, "
            "when to act, research and risk, in one reference: <a href='framework.html'><b>open the Investing framework →</b></a> "
            "<span class='small mut'>(rendered from frameworks/investing_framework.md)</span></div>"
            "<div class='toc small'><a href='#views'>The three views</a><a href='#howto'>How to…</a><a href='#actions'>Every button</a><a href='#glossary'>What the numbers mean</a><a href='#rules'>Decision rules</a>"
            "<a href='framework.html'>Investing framework</a></div>"
            f"<h2 id='views'>The three valuation views and the decision blend</h2>{_views_guide()}"
            f"<h2 id='howto'>How to…</h2>{H}"
            f"<h2 id='actions'>Every button</h2><div class='tw'><table><thead><tr><th>Button · where</th><th>What it does</th><th>When to use it</th><th>Time</th>"
            f"<th>What it writes · terminal equivalent</th></tr></thead><tbody>{A}</tbody></table></div>"
            f"<h2 id='glossary'>What the numbers mean</h2><dl class='gl'>{G}</dl><h2 id='rules'>Decision rules (short)</h2>{rules}"
            "<p class='small'>Full detail: <a href='framework.html#5-speculative-a-different-way-to-judge-new-market-creators'>speculative</a> · "
            "<a href='framework.html#6-portfolio-construction'>portfolio construction</a> · <a href='framework.html#7-when-and-how-to-act'>when and how to act</a> · "
            "<a href='framework.html#appendix-a-open-points-for-user'>open points for you</a></p>")
    return page("Guide", body, "guide.html")


# ------------------------------------------------------------------ extras pages (A, B, E, G, H)

def earnings_strip(days: int = 14) -> str:
    from .extras import calendar_path, upcoming
    up = upcoming(days)
    if not calendar_path().exists():
        return ("<div class='card small mut' style='margin-top:14px'>Earnings calendar not fetched yet: <code>uv run expanse calendar</code> "
                "(or ⟳ Prices when served).</div>")
    if not up:
        return f"<div class='card small mut' style='margin-top:14px'>No results expected in the next {days} days (yfinance calendar; verify on IR pages).</div>"
    chips = "".join(f"<a class='pill {'w' if x['in_days'] <= 3 else ''}' href='c/{x['ticker']}.html' style='margin-right:6px'>{esc(x['ticker'])} · {esc(x['date'][5:])}"
                    f"{' (today)' if x['in_days'] == 0 else (' (' + str(x['in_days']) + 'd)' if x['in_days'] > 0 else ' (just reported)')}</a>" for x in up)
    return (f"<div class='card' style='margin-top:14px'><b>Earnings in the next {days} days</b> <span class='small mut'>act only at earnings: "
            f"run the earnings review from each name's Actions menu</span><div style='margin-top:6px'>{chips}</div></div>")


MON_HELP = ("<b>What this is for.</b> Each name carries tests written in advance by the red team: <i>the thesis is wrong if X happens by date Y</i>. "
            "The decision rules allow a switch or an exit only when one of them has failed <b>and</b> a better idea (≥ 3 pts a year) exists. "
            "This is the checklist for each earnings review, and it should almost always show no break signals.<br>"
            "<b>Statuses.</b> <b class='b'>Break signal</b>: the test is due, the reading has the same period type as the test, it is strictly past the "
            "break line and every required reading failed (e.g. two quarters in a row) — confirm it at the earnings review; nothing changes until you do. "
            "<b class='w'>Watch</b>: an early warning — past the line before the test date, only one of two required quarters, exactly on the line, "
            "or within a third of the gap to it. <b>Neutral</b>: between the support and break lines. <b class='g'>On track</b>: at or better than "
            "the support line. <b class='mut'>Not comparable</b>: the reading is a different kind of number than the test (a quarter against a "
            "full-year line, nine months against a full year). <b class='mut'>Not measured</b>: no reading yet; the earnings review fills it. "
            "<b>Unclear test</b>: the test's period or date could not be read reliably from its text; it is never shown as a break and is listed for review.")


def build_monitors(D: dict) -> str:
    """Monitors (Muse Part G, 2026-12-22): ui_sections.build_monitors."""
    from .ui_sections import build_monitors as _bm
    return _bm(D)


def build_monitors_table(D: dict) -> str:
    """The previous flat table (kept for reference; not linked)."""
    from collections import Counter

    from .extras import monitors
    from .monitor_spec import STATUS_CLS, STATUS_LABEL
    ms = monitors()
    c = Counter(m["status"] for m in ms)
    unc = [m for m in ms if m.get("unclear")]
    body = [f"<h1>Thesis monitors <span class='small mut'>{len(ms)} tests across {len({m['ticker'] for m in ms})} names</span></h1>",
            f"<div class='card small' style='max-width:1100px'>{MON_HELP}</div>",
            "<div class='grid g4' style='margin-top:12px'>" + "".join(
                f"<div class='card kpi'><div class='l'>{STATUS_LABEL[k]}</div><div class='v {STATUS_CLS[k]}'>{c.get(k, 0)}</div></div>"
                for k in ("break_signal", "watch", "on_track", "not_measured")) + "</div>",
            "<input class='search' placeholder='filter…' oninput=\"filt(this,'mon')\" style='margin-top:12px'> "
            "<label class='small'><input type='checkbox' onchange=\"document.querySelectorAll('#mon tbody tr').forEach(r=>r.style.display=(!this.checked||['break_signal','watch'].includes(r.dataset.s))?'':'none')\"> only break signals and watch</label>",
            "<div class='tw'><table class='sort' id='mon'><thead><tr><th>Status</th><th>Ticker</th><th>Test</th><th>Breaks if</th><th>Supports if</th>"
            "<th class='n'>Latest</th><th>Period</th><th>Test</th><th>Due</th><th>Why this status</th></tr></thead><tbody>"]
    for m in ms:
        last = m["last"]
        thr = [x for x in (m.get("sup_v"), m.get("brk_v")) if isinstance(x, (int, float))]
        as_pct = bool(thr) and all(abs(x) <= 1.5 for x in thr) and not all(float(x).is_integer() for x in thr)
        lv = (pc(last) if as_pct else nm(last, 2)) if isinstance(last, (int, float)) else (esc(last) if last not in (None, "") else "—")
        rule = {"single": "one reading", "consecutive_2": "2 in a row", "level_by_date": "by the date"}.get(m.get("rule"), m.get("rule"))
        body.append(f"<tr data-s='{m['status']}'><td class='{STATUS_CLS[m['status']]}'><b>{esc(m['label'])}</b>{'<div class=small>unclear test</div>' if m.get('unclear') else ''}</td>"
                    f"<td><a href='c/{m['ticker']}.html#thesis'>{esc(m['ticker'])}</a></td><td>{esc(m['name'])}</td>"
                    f"<td class='small'>{esc(m['breaks'])}</td><td class='small'>{esc(m['supports'])}</td><td class='n'>{lv}</td>"
                    f"<td class='small'>{esc(m['last_period'])}</td><td class='small'>{esc(m.get('period'))} · {esc(rule)}</td>"
                    f"<td class='small'>{esc(m['visible_by'])}</td><td class='small mut'>{esc(m['reason'])}</td></tr>")
    body.append("</tbody></table></div>")
    if unc:
        body.append(f"<h2>Unclear tests ({len(unc)})</h2>" + help_text("The period type or test date could not be read reliably from the test's text. "
                    "They are never shown as a break. The monitor agent fixes them at the next earnings review (or edit the <code>test:</code> line in monitors.yaml).")
                    + "<table class='sort'><thead><tr><th>Ticker</th><th>Test</th><th>What is unclear</th><th>Assumed</th></tr></thead><tbody>"
                    + "".join(f"<tr><td>{esc(m['ticker'])}</td><td>{esc(m['name'])}</td><td class='small'>{esc(m['unclear'])}</td>"
                              f"<td class='small mut'>{esc(m.get('period'))} · {esc(m.get('rule'))}</td></tr>" for m in unc) + "</tbody></table>")
    return page("Monitors", "".join(body), "monitors.html")

def build_changes(D: dict) -> str:
    from .extras import what_changed
    xs = what_changed(since_days=21)
    body = ["<h1>What changed <span class='small mut'>runs in the last 21 days vs the previous run of the same kind</span></h1>",
            "<p class='mut'>Highlighted: return moves of ≥ 1 pt. Price moves are separated from value moves (value moves = facts, "
            "corrections or assumptions; see each name's change log for the five categories).</p>",
            "<label class='small'><input type='checkbox' id='bigOnly' onchange=\"document.querySelectorAll('#chg tbody tr').forEach(r=>r.style.display=(!this.checked||r.dataset.big==='1')?'':'none')\"> only ≥ 1 pt moves</label>",
            "<div class='tw'><table class='sort' id='chg'><thead><tr><th>Run</th><th>Ticker</th><th>Model</th><th class='n'>Return now</th><th class='n'>Δ pts</th>"
            "<th class='n'>Price move</th><th class='n'>Value move</th><th>Previous</th><th>Change log</th></tr></thead><tbody>"]
    for x in xs:
        d = x["delta_pts"]
        body.append(f"<tr data-big='{1 if x['big'] or x['new'] else 0}'><td class='small'>{esc(x['run'])}</td><td><a href='c/{x['ticker']}.html'><b>{esc(x['ticker'])}</b></a></td>"
                    f"<td class='small'>{esc(x['label'])}</td>{td_ret(x['ret'])}"
                    f"<td class='n {'g' if (d or 0) >= 1 else 'b' if (d or 0) <= -1 else 'mut'}'>{'new' if x['new'] else ('—' if d is None else f'{d:+.1f}')}</td>"
                    f"<td class='n'>{pc(x['price_move'], 1, True)}</td><td class='n'>{pc(x['value_move'], 1, True)}</td><td class='small mut'>{esc(x['prev'])}</td>"
                    f"<td class='small'>{'<a href=\'c/' + x['ticker'] + '.html#changelog\'>yes</a>' if x['changelog'] else '—'}</td></tr>")
    body.append("</tbody></table></div>")
    return page("Changes", "".join(body), "changes.html")


def build_stress(D: dict) -> str:
    """Stress (Muse Part H, 2026-12-22): ui_sections.build_stress; the previous page body is 'Value move by name' (folded)."""
    from .ui_sections import build_stress as _bs
    return _bs(D)


def build_stress_old(D: dict, parts_only: bool = False) -> str:
    p = root() / "portfolio" / "stress.json"
    if not p.exists():
        return page("Stress", "<h1>Portfolio stress</h1><div class='card'>Not computed yet" + ("" if READER else ": <code>uv run expanse pstress</code> (a few seconds)") + ".</div>", "stress.html")
    S = json.loads(p.read_text())
    clean = (lambda s: s.replace("portfolio/ai_exposure.yaml", "the AI exposure list below")) if READER else (lambda s: s)  # noqa: E731
    body = [f"<h1>Portfolio stress <span class='small mut'>computed {esc(S['date'])} · weights fixed · core + satellite (speculative uses its outcome tree)</span></h1>",
            "<p class='mut'>Each scenario reruns the unified models in memory (your structure + the scenario overrides); nothing is written. "
            "Value move = change in the weighted model value; 5y = your unified 5y return at today's price. These are sensitivities, not forecasts.</p>",
            action_bar([("stress",)], "Update"),
            "<table><thead><tr><th>Scenario</th><th class='n'>Value move</th><th class='n'>5y now</th><th class='n'>5y stressed</th><th class='n'>Δ pts</th>"
            "<th class='n'>Core</th><th class='n'>Satellite</th><th>Worst names (Δ 5y pts)</th></tr></thead><tbody>"]
    for k, sc in S["scenarios"].items():
        bs = sc.get("by_sleeve") or {}
        worst = sorted([x for x in sc["rows"] if "d5_1" in x and x["d5_1"] != x["d5_0"]], key=lambda x: x["d5_1"] - x["d5_0"])[:5]
        wl = ", ".join(f"{x['ticker']} {100 * (x['d5_1'] - x['d5_0']):+.1f}" for x in worst)
        dd = (sc["d5_1"] - sc["d5_0"]) * 100 if sc.get("d5_0") is not None else None
        body.append(f"<tr><td><b>{esc(sc['label'])}</b><div class='small mut'>{esc(clean(sc['note']))}</div></td><td class='n b'>{pc(sc['value_move'], 1, True)}</td>"
                    f"{td_ret(sc['d5_0'])}{td_ret(sc['d5_1'])}<td class='n'>{'' if dd is None else f'{dd:+.1f}'}</td>"
                    f"<td class='n small'>{pc((bs.get('core') or {}).get('value_move'), 1, True)}</td><td class='n small'>{pc((bs.get('satellite') or {}).get('value_move'), 1, True)}</td>"
                    f"<td class='small'>{esc(wl)}</td></tr>")
    body.append("</tbody></table>")
    if parts_only:
        body = []
    # per-name matrix
    names = [x["ticker"] for x in next(iter(S["scenarios"].values()))["rows"] if not x.get("skipped")]
    short = {"ai_disruption": "AI disruption"}
    head = "<tr><th>Ticker</th>" + "".join(f"<th class='n'>{esc(short.get(k) or sc['label'].split(' (')[0])}</th>" for k, sc in S["scenarios"].items()) + "</tr>"
    rows = []
    for t in names:
        cells = []
        for sc in S["scenarios"].values():
            x = next((y for y in sc["rows"] if y["ticker"] == t), {})
            vmv = x.get("value_move")
            cells.append(f"<td class='n {'b' if (vmv or 0) < -0.15 else 'w' if (vmv or 0) < -0.05 else 'mut'}'>{pc(vmv, 0, True) if vmv else '—'}</td>")
        rows.append(f"<tr><td><a href='c/{t}.html'>{esc(t)}</a></td>{''.join(cells)}</tr>")
    body.append(f"<h2>Value move by name</h2><div class='tw'><table class='sort'><thead>{head}</thead><tbody>{''.join(rows)}</tbody></table></div>")
    ai = S["scenarios"].get("ai_disruption")
    if ai:
        from .extras import ai_exposure
        AX = ai_exposure()["names"]
        order = {"high": 0, "medium": 1, "low": 2, "none": 3}
        tr_ = []
        for x in sorted(ai["rows"], key=lambda x: (order.get((AX.get(x["ticker"]) or {}).get("tier", "none"), 3), (x.get("d5_1") or 0) - (x.get("d5_0") or 0))):
            a = AX.get(x["ticker"]) or {"tier": "none", "growth": 0, "margin": 0, "why": ""}
            dd = 100 * (x["d5_1"] - x["d5_0"]) if x.get("d5_1") is not None and x.get("d5_0") is not None else None
            shock = "—" if not (a["growth"] or a["margin"]) else f"{100 * a['growth']:+.1f} / {100 * a['margin']:+.1f}"
            note = "speculative (outcome tree, not stressed here)" if x.get("skipped") else a["why"]
            tr_.append(f"<tr><td><a href='c/{x['ticker']}.html'>{esc(x['ticker'])}</a></td><td>{esc(a['tier'])}</td><td class='n small'>{shock}</td>"
                       f"{td_ret(x.get('d5_0')) if x.get('d5_0') is not None else '<td></td>'}{td_ret(x.get('d5_1')) if x.get('d5_1') is not None else '<td></td>'}"
                       f"<td class='n'>{'' if dd is None or abs(dd) < 0.05 else f'{dd:+.1f}'}</td>"
                       f"<td class='n'>{pc(x.get('value_move'), 0, True) if x.get('value_move') else '—'}</td><td class='small mut'>{esc(note)}</td></tr>")
        body.append("<h2>AI disruption: exposure by name</h2>" + help_text(
            "Judgement tiers for permanent AI damage to the moat. Shock = pts of growth / margin a year at full effect, phased in over 5 years, "
            "in every case of the model. Serial acquirers take it as organic growth of the acquired base. Downside only: AI winners are not modelled. "
            "A stress, not a forecast: no model is changed.")
            + "<div class='tw'><table class='sort'><thead><tr><th>Ticker</th><th>Tier</th><th class='n'>Shock g / m (pts)</th><th class='n'>5y now</th>"
              "<th class='n'>5y stressed</th><th class='n'>Δ pts</th><th class='n'>Value move</th><th>Why</th></tr></thead><tbody>" + "".join(tr_) + "</tbody></table></div>")
    if parts_only:
        return "".join(body)
    return page("Stress", "".join(body), "stress.html")


def triage_block() -> str:
    from .extras import triage
    xs = triage()
    if not xs:
        return ""
    rows = "".join(f"<tr><td><a href='c/{x['ticker']}.html'><b>{esc(x['ticker'])}</b></a> <span class='mut small'>{esc(x['name'])}</span></td>"
                   f"<td class='n'><b>{nm(x['score'], 0)}</b></td><td class='{'g' if x['verdict'].startswith('clears') else 'w' if x['verdict'].startswith(('close', 'watch')) else 'mut'}'>{esc(x['verdict'])}</td>"
                   f"<td class='n'>{nm(x['q'], 0)}</td>{td_ret(x['user5'])}{td_ret(x['cio5'])}<td class='n'>{nm(x['price'], 1)}</td><td class='n'>{nm(x['buy15'], 1)}</td>"
                   f"<td class='n'>{pc(x['gap'], 0, True)}</td><td class='n'>{pc(x['overlap'], 0)}</td><td class='small mut'>{esc(' · '.join(x['why']))}</td></tr>" for x in xs)
    return ("<h2>Triage: worth a DD / an add?</h2><p class='small mut'>Score = quality 35% + price vs the 15%-return buy price 25% + "
            "lower of the user/CIO 5y 25% + diversification 15% (driver/sector overlap with holdings, revenue-geography overlap). A screen to decide where "
            "to spend research time, not a valuation.</p><div class='tw'><table class='sort'><thead><tr><th>Name</th><th class='n'>Score</th><th>Verdict</th>"
            "<th class='n'>Q</th><th class='n'>the user 5y</th><th class='n'>CIO 5y</th><th class='n'>Price</th><th class='n'>Buy &lt; (15%)</th><th class='n'>vs buy</th>"
            f"<th class='n'>Overlap</th><th>Why</th></tr></thead><tbody>{rows}</tbody></table></div>")


SLEEVE_ORDER = {"core": 0, "satellite": 1, "speculative": 2}


def split_rows(rows: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """(holdings, researched watchlist, watchlist not yet researched)."""
    return ([r for r in rows if r["held"]], [r for r in rows if not r["held"] and r.get("researched")],
            [r for r in rows if not r["held"] and not r.get("researched")])


def section(title: str, n: int, inner: str, open_: bool = True, note: str = "") -> str:
    """Collapsible section with a count: keeps long pages readable."""
    return (f"<details class='sec'{' open' if open_ else ''}><summary><b>{title}</b> <span class='pill'>{n}</span>"
            + (f" <span class='small mut'>{note}</span>" if note else "") + f"</summary>{inner}</details>")


_SCREEN = None


def _screen_cells(t: str) -> str:
    global _SCREEN
    if _SCREEN is None:
        from .screen import latest
        x = latest() or {}
        _SCREEN = {r["ticker"]: r for r in x.get("rows") or []}
    r = _SCREEN.get(t)
    if not r:
        return "<td class='mut small'>—</td><td></td><td></td>"
    tri = r.get("triage") or "error"
    cls = {"DD candidate": "core", "watch": "watch", "low priority": "satellite"}.get(tri, "")
    short = tri.split(":")[0]
    fl = "; ".join(r.get("flags") or [])
    return (f"<td><span class='pill {cls}' title='{esc(tri + (" · " + fl if fl else ""))}'>{esc(short)}</span></td>"
            f"<td class='n {ret_cls(r.get('return_proxy'))}' data-v='{r.get('return_proxy') or -9}'>{pc(r.get('return_proxy'))}</td>"
            f"<td class='n'>{nm(r.get('screen_q'), 0)}</td>")


def unresearched_table(rows: list[dict]) -> str:
    """Compact list of watchlist names without DD: no model columns, grouped by where they came from."""
    if not rows:
        return ""
    def grp(r):
        rs = str(r.get("reason") or "")
        return "2026 watchlist" if "2026 list" in rs else ("2025 watchlist" if "2025 list" in rs else "other")
    out = []
    for g in ("2026 watchlist", "2025 watchlist", "other"):
        xs = sorted([r for r in rows if grp(r) == g], key=lambda r: (r.get("sector") or "", r["ticker"]))
        if not xs:
            continue
        body = "".join(f"<tr><td><b>{esc(r['ticker'])}</b></td><td>{esc(r.get('name'))}</td><td class='small'>{esc(r.get('sector'))}</td>"
                       f"<td class='small'>{esc(r.get('country'))}</td>{_screen_cells(r['ticker'])}<td class='small mut'>{esc(r.get('description'))}</td>"
                       + ("" if READER else f"<td><button class='small' onclick=\"cp('/dd {esc(r['ticker'])}')\" title='copy the DD command for OpenCode'>/dd</button></td>")
                       + "</tr>" for r in xs)
        out.append(f"<h3>{g} <span class='small mut'>{len(xs)}</span></h3><div class='tw'><table class='sort small'><thead><tr><th>Ticker</th><th>Name</th>"
                   f"<th>Sector</th><th>Country</th>"
                   f"<th title='quick screen triage (light pass, not a model)'>Screen</th><th class='n' title='5-year return proxy: owner-FCF yield + growth at a constant margin, multiple normalised to 20-25x, minus dilution'>Return proxy</th>"
                   f"<th class='n' title='screen quality proxy from 6 measurable factors (not the 9-factor score)'>Screen Q</th><th>What it does</th>{'' if READER else '<th></th>'}</tr></thead><tbody>{body}</tbody></table></div>")
    return "".join(out) + ("" if READER else "<p class='small mut'>No research or model yet. The <b>Screen</b> columns come from <code>uv run expanse screen</code> "
                           "(annual statements from Yahoo Finance, SBC as a cost): a triage aid, not a model. Request a DD when you want one (copy the command with /dd). <span id='cpok'></span></p>")


def build_watchlist(D: dict) -> str:
    """Watchlist (Muse Part C, 2026-12-22): ui_pages.build_watchlist."""
    from .ui_pages import build_watchlist as _bw
    return _bw(D)


def build_watchlist_v1(D: dict) -> str:
    """Reader-first watchlist (2026-12-21): decision cards grouped by status (answer first: action, ONE decision number,
    price vs buy-below, why / why not, next gate), then the names without research, then the old model table (private)."""
    from .ui_verdict import watchlist_cards, recent_decisions, tip
    _, res, new = split_rows(D["rows"])
    body = [f"<h1>Watchlist <span class='mut small'>{len(res)} researched"
            + ("" if READER else f" · {len(new)} not yet researched") + "</span></h1>",
            help_text(f"One card per researched name, grouped by what to do. The big number is the {tip('decision number')} "
                      f"(the {tip('CIO view')} where it has proposals, otherwise {tip('your model')}; speculative names use the "
                      f"{tip('scenario model')}). The bar shows today's price against the {tip('buy below')} price (green zone). "
                      "Open a card for the full Summary, valuation and research."),
            watchlist_cards(res)]
    if not READER:
        body.append(recent_decisions({r["ticker"] for r in res}))
        body.append(section("Not yet researched", len(new), unresearched_table(new), open_=False, note="price and news only; no model"))
        body.append(section("Model details (all three views)", len(res), rank_table(res, "wl", False)
                            + "<details class='adv'><summary>Why each is on the list</summary><table><tbody>" + "".join(
                                f"<tr><td><b>{esc(r['ticker'])}</b></td><td class='small'>{esc(r.get('reason'))}</td></tr>" for r in res) + "</tbody></table></details>",
                            open_=False, note="the wide table: your model, CIO view and engine side by side"))
        body.append(section("Triage (worth a DD refresh / an add?)", len(res), triage_block(), open_=False))
    else:
        body.append(section("Model details (all three views)", len(res), rank_table(res, "wl", False), open_=False,
                            note="your model, CIO view and engine side by side"))
        if new:
            body.append(section("Also on the list (no research yet)", len(new),
                                "<div class='tw'><table class='sort small'><thead><tr><th>Ticker</th><th>Name</th><th>Sector</th><th>Country</th></tr></thead><tbody>"
                                + "".join(f"<tr><td><b>{esc(r['ticker'])}</b></td><td>{esc(r.get('name'))}</td><td>{esc(r.get('sector'))}</td><td>{esc(r.get('country'))}</td></tr>"
                                          for r in sorted(new, key=lambda r: r['ticker'])) + "</tbody></table></div>", open_=False,
                                note="tracked for price and news; no model yet"))
    return page("Watchlist", "".join(body), "watchlist.html")


def quality_doc(t: str) -> dict | None:
    q = load_yaml(company_dir(t) / "quality.yaml")
    if not q or not q.get("factors"):
        return None
    if all((q["factors"].get(f) or {}).get("evidence", [{}])[0].get("text") in ("", None) for f in FACTORS if f in q["factors"]):
        return None
    return q


def _q_from_doc(q: dict) -> float | None:
    from .quality import scale
    fs = q.get("factors") or {}
    xs = [(float((fs.get(f) or {}).get("weight") or 1), float((fs.get(f) or {}).get("score"))) for f in FACTORS if (fs.get(f) or {}).get("score") is not None]
    if len(xs) < len(FACTORS):
        return None
    return scale(sum(w * x for w, x in xs) / sum(w for w, _ in xs))


def q_previous(t: str, cur_asof: str | None) -> tuple[float | None, str | None]:
    """Q of the newest earlier quality snapshot (runs/*/quality.yaml with an older as_of)."""
    rd = company_dir(t) / "runs"
    if not rd.exists() or not cur_asof:
        return None, None
    for p in sorted(rd.glob("*/quality.yaml"), reverse=True):
        q = load_yaml(p) or {}
        a = str(q.get("as_of") or p.parent.name[:10])
        fs = q.get("factors") or {}
        if not any(((fs.get(f) or {}).get("evidence") or [{}])[0].get("text") for f in FACTORS if isinstance(fs.get(f), dict)):
            continue                      # template / empty snapshot
        if a < str(cur_asof):
            return _q_from_doc(q), a
    return None, None


def weakest_factor(q: dict) -> tuple[str | None, float | None, str]:
    fs = q.get("factors") or {}
    xs = [(float((fs.get(f) or {}).get("score")), i, f) for i, f in enumerate(FACTORS) if (fs.get(f) or {}).get("score") is not None]
    if not xs:
        return None, None, ""
    sc, _, f = min(xs)
    why = str((fs.get(f) or {}).get("why_not_higher") or "").strip()
    why = re.split(r"(?<=[.;])\s", why)[0] if why else ""
    return f, sc, (why[:157] + "…") if len(why) > 160 else why


def svg_scatter(pts: list[dict], w: int = 640, h: int = 340, hx: float = 80, hy: float = HURDLE) -> str:
    """Quality (x) vs 5y return (y). pts: {t, q, r, held}. Quadrant lines at Q hx and return hy."""
    if not pts:
        return ""
    L, R, T_, B = 46, 14, 16, 34
    x0, x1 = min(40, min(p["q"] for p in pts) - 2), 100
    ys = [p["r"] for p in pts]
    y0, y1 = min(-0.05, min(ys) - 0.02), max(0.35, max(ys) + 0.02)
    X = lambda v: L + (v - x0) / (x1 - x0) * (w - L - R)  # noqa: E731
    Y = lambda v: T_ + (y1 - v) / (y1 - y0) * (h - T_ - B)  # noqa: E731
    g = [f"<rect x='{X(hx):.1f}' y='{T_}' width='{X(x1) - X(hx):.1f}' height='{Y(hy) - T_:.1f}' fill='var(--good)' opacity='.07'/>",
         f"<line x1='{X(hx):.1f}' x2='{X(hx):.1f}' y1='{T_}' y2='{h - B}' stroke='var(--mut)' stroke-dasharray='4 4'/>",
         f"<line x1='{L}' x2='{w - R}' y1='{Y(hy):.1f}' y2='{Y(hy):.1f}' stroke='var(--mut)' stroke-dasharray='4 4'/>",
         f"<line x1='{L}' x2='{w - R}' y1='{Y(0):.1f}' y2='{Y(0):.1f}' stroke='var(--line)'/>"]
    for v in (0, 0.1, 0.2, 0.3):
        if y0 <= v <= y1:
            g.append(f"<text x='{L - 6}' y='{Y(v) + 4:.1f}' text-anchor='end' font-size='10' fill='var(--mut)'>{v:.0%}</text>")
    for v in range(int(x0 // 10 * 10 + 10), 101, 10):
        g.append(f"<text x='{X(v):.1f}' y='{h - B + 14}' text-anchor='middle' font-size='10' fill='var(--mut)'>{v}</text>")
    lab = [("Great business, good price", X(x1) - 4, T_ + 12, "end"), ("Great business, wrong price", X(x1) - 4, h - B - 6, "end"),
           ("Cheaper, lower quality", L + 4, T_ + 12, "start"), ("Neither", L + 4, h - B - 6, "start")]
    g += [f"<text x='{x:.1f}' y='{y:.1f}' text-anchor='{a}' font-size='10.5' fill='var(--mut)' font-weight='600'>{esc(s_)}</text>" for s_, x, y, a in lab]
    for p in pts:
        cx, cy = X(p["q"]), Y(max(y0, min(y1, p["r"])))
        fill = "var(--acc)" if p["held"] else "none"
        g.append(f"<g><title>{esc(p['t'])}: Q {p['q']:.0f}, 5y {p['r'] * 100:.1f}%</title><circle cx='{cx:.1f}' cy='{cy:.1f}' r='4.5' fill='{fill}' stroke='var(--acc)' stroke-width='1.5'/>"
                 f"<text x='{cx + 6:.1f}' y='{cy - 5:.1f}' font-size='9.5' fill='var(--fg)'>{esc(p['t'])}</text></g>")
    g.append(f"<text x='{(L + w - R) / 2:.0f}' y='{h - 4}' text-anchor='middle' font-size='10.5' fill='var(--mut)'>Quality Q (business)</text>")
    g.append(f"<text x='12' y='{(T_ + h - B) / 2:.0f}' text-anchor='middle' font-size='10.5' fill='var(--mut)' transform='rotate(-90 12 {(T_ + h - B) / 2:.0f})'>5y return a year (price)</text>")
    return f"<svg class='qscatter' viewBox='0 0 {w} {h}' width='100%' style='max-width:{w}px'>{''.join(g)}</svg>"


def build_quality(D: dict) -> str:
    """Quality (Muse Part J, 2026-12-22): ui_sections.build_quality; the previous sleeve tables stay folded (private)."""
    from .ui_sections import build_quality as _bq
    return _bq(D)


def build_quality_old(D: dict, parts_only: bool = False) -> str:
    from .ui_verdict import tip
    rows = []
    for r in D["rows"]:
        q = quality_doc(r["ticker"])
        if q:
            rows.append((r, q))
    meta = {}
    for r, q in rows:
        qp, qd = q_previous(r["ticker"], q.get("as_of"))
        wf = weakest_factor(q)
        meta[r["ticker"]] = {"prev": qp, "prev_date": qd, "weak": wf}
    def cell(s_):
        if s_ is None:
            return "<td class='s mut'>—</td>"
        hue = max(0, min(120, (s_ - 1) / 4 * 120))
        return f"<td class='s' style='background:hsla({hue:.0f},60%,45%,.28)'>{s_:g}</td>"
    head = ("<tr><th>Ticker</th><th class='n'>" + tip("Q") + "</th>"
            + ("" if READER else "<th class='n' title='change in Q since the previous score'>Δ Q</th>")
            + "".join(f"<th>{tip('moat_f' if f == 'moat' else f, FACTOR_LABEL[f])}</th>" for f in FACTORS)
            + f"<th>{tip('weakest factor', 'Weakest factor · why not higher')}</th><th>Moat trend</th><th>Scored</th></tr>")

    def tbl(xs):
        xs = sorted(xs, key=lambda x: -(x[0]["views"]["q"] or 0))
        out = []
        for r, q in xs:
            m = meta[r["ticker"]]
            qn, qp = r["views"]["q"], m["prev"]
            dq = (qn - qp) if (qn is not None and qp is not None) else None
            arrow = "" if dq is None or abs(dq) < 0.5 else (" <span class='g' title='up since the previous score'>↑</span>" if dq > 0 else " <span class='b' title='down since the previous score'>↓</span>")
            f, sc, why = m["weak"]
            out.append(f"<tr><td><a href='c/{r['ticker']}.html#quality'><b>{esc(r['ticker'])}</b></a> <span class='small mut'>{esc(r.get('name'))}</span></td>"
                       f"<td class='n' data-v='{qn or 0}'><b>{nm(qn, 0)}</b>{arrow if READER else ''}</td>"
                       + ("" if READER else (f"<td class='n {'g' if (dq or 0) >= 0.5 else 'b' if (dq or 0) <= -0.5 else 'mut'}' data-v='{dq or 0}' title='vs {esc(m['prev_date'])}'>{nm(dq, 1) if dq is not None else '—'}</td>"))
                       + "".join(cell((q['factors'].get(x) or {}).get('score')) for x in FACTORS)
                       + (f"<td class='small' style='min-width:220px'><b>{esc(FACTOR_LABEL.get(f, f))} {sc:g}</b> · {esc(why)}</td>" if f else "<td></td>")
                       + f"<td class='small'>{esc(q.get('moat_trend'))}</td><td class='small mut'>{esc(q.get('as_of'))}</td></tr>")
        return f"<div class='tw'><table class='sort heat'><thead>{head}</thead><tbody>{''.join(out)}</tbody></table></div>"
    held = [x for x in rows if x[0]["held"]]
    wl = [x for x in rows if not x[0]["held"]]
    # answer first
    avgs = []
    for sl in ("core", "satellite", "speculative"):
        xs = [x for x in held if x[0].get("sleeve") == sl and x[0]["views"]["q"] is not None]
        if xs:
            avgs.append((sl, sum(x[0]["views"]["q"] * float(x[0].get("weight") or 0) for x in xs) / (sum(float(x[0].get("weight") or 0) for x in xs) or 1)))
    low = sorted((x for x in held if x[0].get("sleeve") != "speculative" and x[0]["views"]["q"] is not None), key=lambda x: x[0]["views"]["q"])[:3]
    moves = sorted(((r["views"]["q"] - meta[r["ticker"]]["prev"], r["ticker"]) for r, _ in rows
                    if r["views"]["q"] is not None and meta[r["ticker"]]["prev"] is not None and abs(r["views"]["q"] - meta[r["ticker"]]["prev"]) >= 0.5),
                   key=lambda z: -abs(z[0]))[:3]
    dates = sorted(str(q.get("as_of")) for _, q in rows if q.get("as_of"))
    low_txt = ", ".join(f"{x[0]['ticker']} {x[0]['views']['q']:.0f}" for x in low)
    concl = ("<b>Weighted quality by sleeve:</b> " + " · ".join(f"{esc(s_)} <b>{a:.0f}</b>" for s_, a in avgs)
             + ". <span class='small mut'>(70 = solid all-round business, 80 = proven compounder, 90 = exceptional.)</span> "
             + (f"Lowest-quality core and satellite holdings: <b>{esc(low_txt)}</b>. " if low else "")
             + (f"Changed since the previous score: {esc(', '.join(f'{t} {d:+.1f}' for d, t in moves))}. " if moves else "")
             + (f"<span class='small mut'>Scores dated {esc(dates[0])} to {esc(dates[-1])}.</span>" if dates else ""))
    legend = ("<div class='small mut' style='margin:6px 0 10px'>Factor scores 1–5: "
              + "".join(f"<span style='display:inline-block;padding:0 7px;margin:0 2px;border-radius:4px;background:hsla({max(0, min(120, (v - 1) / 4 * 120)):.0f},60%,45%,.28)'>{v}</span>" for v in (1, 2, 3, 4, 5))
              + " · 3 = average listed company, 4 = clearly better than peers, 5 = best in class. Hover a column name for its meaning.</div>")
    pts = [{"t": r["ticker"], "q": r["views"]["q"], "r": r["views"]["user5"] if r["views"]["user5"] is not None else r["views"]["eng5"], "held": r["held"]}
           for r, _ in rows if r.get("sleeve") != "speculative" and r["views"]["q"] is not None
           and (r["views"]["user5"] is not None or r["views"]["eng5"] is not None)]
    if parts_only:
        parts = [legend]
        for sl in ("core", "satellite", "speculative"):
            xs = [x for x in held if x[0].get("sleeve") == sl]
            if xs:
                parts.append(section(f"Holdings · {sl}", len(xs), tbl(xs), note=f"weighted Q {dict(avgs).get(sl, 0):.0f}", open_=False))
        if wl:
            parts.append(section("Watchlist (researched)", len(wl), tbl(wl), open_=False))
        return "".join(parts)
    parts = ["<h1>Quality matrix</h1>", _concl(concl),
             help_text("Business quality only (not price): nine factors scored 1–5 with evidence; Q = weighted score 0–100 (average 3.5 → 70, 4.0 → 80, 4.5 → 90). "
                       "Holdings are grouped by sleeve; researched watchlist names below. Click a column to sort."), legend,
             "<details class='adv' open><summary>Quality vs expected return: is the great business at a good price?</summary>"
             "<div class='small mut'>Each dot is a core or satellite name (filled = held, ring = watchlist). Dashed lines: Q 80 and the 15% hurdle. "
             "Speculative names are left out (judged on their scenario model).</div>" + svg_scatter(pts) + "</details>"]
    for sl in ("core", "satellite", "speculative"):
        xs = [x for x in held if x[0].get("sleeve") == sl]
        if xs:
            avg = dict(avgs).get(sl, 0)
            parts.append(section(f"Holdings · {sl}", len(xs), tbl(xs), note=f"weighted Q {avg:.0f}"))
    if wl:
        parts.append(section("Watchlist (researched)", len(wl), tbl(wl), open_=False))
    n_new = sum(1 for r in D["rows"] if not r["held"] and not r.get("researched"))
    if n_new:
        parts.append(f"<p class='small mut'>{n_new} watchlist names have no full research yet and no quality score (<a href='watchlist.html'>Watchlist</a>).</p>")
    return page("Quality", "".join(parts), "quality.html")


def build_decisions(D: dict) -> str:
    """CIO proposals, read-only (the user 2026-12-15: no inbox; he asks for changes in a session). One row per name:
    your 5y -> CIO view 5y, the largest proposals with their measured effect, the rest counted."""
    rows = []
    for r in D["rows"]:
        u = r["u"]
        if not u:
            continue
        ps = [c for c in u.get("contrast") or [] if c.get("proposed") and c.get("cio") is not False and "error" not in c]
        if not ps:
            continue
        ps.sort(key=lambda c: -abs(c.get("delta_5y_pts") or 0))
        v = r["views"]
        rows.append((abs((v.get("cio5") or 0) - (v.get("user5") or 0)), r, ps, v))
    rows.sort(key=lambda x: -x[0])
    body = [f"<h1>CIO proposals <span class='small mut'>read-only · {sum(len(x[2]) for x in rows)} items on {len(rows)} names</span></h1>",
            help_text("What the CIO view changes in your model, each item measured alone (effect on your 5y return). Nothing here changes your "
                      "model: ask for a change in a session (\"apply X to EXMP\") and it is applied, measured and logged then. "
                      "Items under 0.5pt are not shown one by one; a name shows its 3 largest items.")]
    body.append("<div class='tw'><table class='sort'><thead><tr><th>Name</th><th class='n'>Your 5y</th><th class='n'>CIO 5y</th>"
                "<th>Largest items (5y pts)</th></tr></thead><tbody>")
    for _, r, ps, v in rows:
        big = [c for c in ps if abs(c.get("delta_5y_pts") or 0) >= 0.5][:3]
        rest = len(ps) - len(big)
        items = "; ".join(f"{esc(c.get('name'))} <b>{nm(c.get('delta_5y_pts'), 1)}</b>" for c in big)
        if rest:
            items += f" <span class='mut'>(+{rest} smaller)</span>"
        t = r["ticker"]
        body.append(f"<tr><td><a href='c/{esc(t)}.html#valuation'><b>{esc(t)}</b></a></td><td class='n'>{pc(v.get('user5'))}</td>"
                    f"<td class='n'>{pc(v.get('cio5'))}</td><td class='small'>{items or '<span class=mut>only small items</span>'}</td></tr>")
    body.append("</tbody></table></div>")
    return page("CIO proposals", "".join(body), "decisions.html")


def backup_line() -> str:
    try:
        from .backup import STALE_DAYS, last_push
        lp = last_push()
    except Exception as e:  # noqa: BLE001
        return f"<div class='card small'>GitHub backup status unavailable: {esc(e)}</div>"
    at = lp["at"].replace("T", " ") if lp["at"] else "never"
    age = f"{lp['age_days']:.1f} days ago" if lp["age_days"] is not None else ""
    cls = "b" if lp["stale"] else "g"
    pend = []
    if lp.get("ahead"):
        pend.append(f"{lp['ahead']} commit(s) not yet on GitHub")
    if lp.get("dirty"):
        pend.append(f"{lp['dirty']} unsaved file(s)")
    return (f"<div class='card' style='margin:10px 0'><b>Last GitHub backup:</b> <span class='{cls}'><b>{esc(at)}</b></span> "
            f"<span class='small mut'>{esc(age)}{' · ' + esc(', '.join(pend)) if pend else ' · everything is on GitHub'}</span>"
            + (f"<div class='flag b'>More than {STALE_DAYS} days without a backup: check your GitHub sign-in "
               f"(<code>gh auth status</code>) or press Back up now. {esc(lp.get('last_error') or '')}</div>" if lp["stale"] else "")
            + "<div class='small mut'>Runs by itself at login (after ~2 min), every 6 hours and at 22:30 while the Mac is on, and after every commit; "
              "a run with nothing to do does nothing. The Mac must be on: changes are backed up within minutes of your next login.</div>"
            + action_bar([("backup",)], None) + "</div>")


def build_freshness(D: dict) -> str:
    rows = []
    today = dt.date.today()
    for r in [r for r in D["rows"] if r.get("researched")]:
        v = r["views"]
        u = r["u"] or {}
        pdate = (u.get("market") or {}).get("price_date") or ((r["e"] or {}).get("market") or {}).get("price_date")
        age = None
        try:
            age = (today - dt.date.fromisoformat(str(pdate)[:10])).days
        except Exception:  # noqa: BLE001
            pass
        stale = [f for f in v["flags"] if f.startswith(("STALE", "ERROR"))]
        est = [f for f in v["flags"] if "replace with the reported figure" in f]
        rows.append((r, pdate, age, stale, est))
    from .extras import next_dates
    nd = next_dates()
    body = ["<h1>Data freshness &amp; calendar</h1>",
            help_text("Is every model on recent data? Price age, stale facts, Q4 estimates that should now be replaced by reported figures, and the next results date for each name."),
            action_bar([("refresh_all",), ("calendar",), ("gsheet_all",), ("rebuild",)], "Update"), backup_line(), earnings_strip(30),
            "<p class='small mut' style='margin-top:10px'>Earnings dates: Yahoo Finance calendar via <code>uv run expanse calendar</code> (third-party, verify on IR pages). "
            "Estimates past their replace-by date are red: replace the Q4 estimate with the reported figure and rerun.</p>",
            ]
    FH = ("<table class='sort'><thead><tr><th>Ticker</th><th>Next results</th><th>Model run</th><th>Price date</th><th class='n'>Age (d)</th>"
          "<th>Stale / errors</th><th>Estimates to replace</th></tr></thead><tbody>")
    trs = {True: [], False: []}
    for r, pdate, age, stale, est in rows:
        cls = "b" if (age or 0) > 30 else ("w" if (age or 0) > 7 else "")
        ests = []
        for x in est:
            m = re.search(r"by (\d{4}-\d{2}-\d{2})", x)
            late = bool(m and m.group(1) < str(today))
            ests.append(f"<span class='{'b' if late else ''}'>{esc(x)}{' — OVERDUE' if late else ''}</span>")
        n = nd.get(r["ticker"])
        nds = ""
        if n:
            dd_ = (dt.date.fromisoformat(n) - today).days
            nds = f"<span class='{'w' if dd_ <= 14 else ''}'>{esc(n)}</span> <span class='small mut'>({dd_:+d}d)</span>"
        trs[bool(r["held"])].append(f"<tr><td><a href='c/{r['ticker']}.html'>{esc(r['ticker'])}</a></td><td>{nds}</td><td class='small'>{esc(r['urun'] or r['erun'] or 'none')}</td>"
                    f"<td>{esc(pdate)}</td><td class='n {cls}'>{'' if age is None else age}</td>"
                    f"<td class='small'>{'<br>'.join(esc(x) for x in stale)}</td><td class='small'>{'<br>'.join(ests)}</td></tr>")
    body.append(section("Holdings", len(trs[True]), FH + "".join(trs[True]) + "</tbody></table>"))
    body.append(section("Watchlist (researched)", len(trs[False]), FH + "".join(trs[False]) + "</tbody></table>", open_=False))
    n_new = sum(1 for r in D["rows"] if not r["held"] and not r.get("researched"))
    if n_new:
        body.append(f"<p class='small mut'>{n_new} watchlist names without DD are not listed (no model to keep fresh).</p>")
    return page("Freshness", "".join(body), "freshness.html")


def build_dd(D: dict) -> str:
    from .cli import STEPS
    steps = [s for s, _ in STEPS] + ["sheet_tab", "unified"]
    head = "<tr><th>Ticker</th><th>Held</th>" + "".join(f"<th title='{s}'>{s.replace('_', ' ')[:9]}</th>" for s in steps) + "<th>Next</th></tr>"
    body = []
    for r in [r for r in D["rows"] if r.get("researched") or r["held"]]:
        st = r["status"]
        if not st:
            body.append(f"<tr><td><b>{esc(r['ticker'])}</b></td><td>{'yes' if r['held'] else 'WL'}</td>" + "<td class='mut'>·</td>" * len(steps) + "<td>new</td></tr>")
            continue
        nxt = next((s for s in steps if not st.get(s)), "done")
        body.append(f"<tr><td><a href='c/{r['ticker']}.html'><b>{esc(r['ticker'])}</b></a></td><td>{'yes' if r['held'] else 'WL'}</td>"
                    + "".join(f"<td class='{'g' if st.get(s) else 'mut'}'>{'✓' if st.get(s) else '·'}</td>" for s in steps) + f"<td>{esc(nxt)}</td></tr>")
    _new = [r for r in D["rows"] if not r["held"] and not r.get("researched")]
    tick = " ".join(r["ticker"] for r in D["rows"] if r["views"]["model"] is None and (r["held"] or r.get("researched")))
    acts = [
        ("Research (agents, paste into OpenCode)", [
            ("Full due diligence", "/dd {T} {N}", "New names or full refresh: analyst, red team, bull, models, rulings, report."),
            ("Re-model on current conventions", "/rerun {T}", "Keeps research; rebuilds models and rulings."),
            ("Earnings review", "/earnings {T} Q4-2026", "After results: monitors vs thresholds, new facts, rerun, act/no-act."),
            ("DCF only", "/dcf {T} {N}", "Model-only refresh with a note on what changed."),
            ("Quarterly portfolio review", "/review", "Whole-portfolio review at the quarter."),
            ("Switch test", "/switch {T}", "Candidate vs holding under the switch rule."),
            ("Portfolio deployment", "/portfolio", "Exposures, guidance flags, next euro."),
        ]),
        ("Decisions (agents)", [
            ("Adopt a CIO proposal", "Apply to my {T} model: <proposal name>", "Applied in the session: override with your ruling, rerun, journal line."),
            ("Fit memo for a watchlist name", "Write a fit memo for {T}: compare with the lowest-ranked holdings using quality, three-view returns, qualitative thesis, diversification and speculative; recommend size and funding source.", "Qualitative wrap-up of the Fit page."),
            ("Build an alternative portfolio", "Build portfolio/builds/<name>.yaml: {N}", "e.g. 'max CIO-view return with Q ≥ 78, ≤ 20% AI hardware'."),
            ("Stress the portfolio", "Stress the portfolio for: {N}", "Scenario e.g. 'AI capex pause 2027', 'USD −10%', 'LatAm crisis'."),
        ]),
        ("Engine (terminal, seconds)", [
            ("Refresh prices + unified", "{REFRESH}", "Re-prices and reruns the unified model for the names above."),
            ("Re-read your sheets", "uv run expanse gsheet --all && uv run expanse ui", "Picks up edits in your Google DCF sheets."),
            ("Fit assessment", "uv run expanse fit {T1} --weight 0.03", "Measurable portfolio deltas (see Fit page)."),
            ("Portfolio builds", "uv run expanse builds --suggest && uv run expanse ui", "Create/compare reference builds (see Builds page)."),
            ("Performance", "uv run expanse perf && uv run expanse ui", "Approximate performance vs S&P 500 / NDX."),
            ("Ranking", "uv run expanse rank", "Forced ranking with three views."),
            ("What-if on a model", "uv run expanse ustress {T1} \"wacc.value=0.09;terminal_growth=0.03\"", "In-memory stress; nothing saved."),
            ("Change log", "uv run expanse changelog {T1}", "Five-category diff of the last two runs."),
            ("Rebuild dashboard", "uv run expanse ui --open", "≈2 s."),
        ]),
    ]
    rows_html = []
    for grp, items in acts:
        rows_html.append(f"<h3>{esc(grp)}</h3><table><tbody>")
        for lab, tpl, desc in items:
            rows_html.append(f"<tr><td style='width:22%'><b>{esc(lab)}</b><div class='small mut'>{esc(desc)}</div></td>"
                             f"<td><code class='tpl' data-t='{esc(tpl)}'></code></td>"
                             f"<td style='width:90px'><button onclick=\"cp(fill(this.closest('tr').querySelector('.tpl').dataset.t))\">Copy</button></td></tr>")
        rows_html.append("</tbody></table>")
    cmds = f"""<div class='card'><h3>Actions</h3>
<p class='small mut'>Fill tickers and notes once; every command below updates live. Agent commands go into OpenCode; engine commands into a terminal in expanse-navigator-kit.</p>
<input class='search' id='ddt' style='width:420px' value='{esc(tick)}' placeholder='TICKER TICKER …' oninput='renderTpl()'>
<input class='search' id='ddn' style='width:520px' placeholder='notes (e.g. take into account the Jefferies conference …)' oninput='renderTpl()'>
<div id='cpok' class='small g' style='margin-top:6px'></div>{''.join(rows_html)}</div>
<script>onReady(renderTpl)</script>"""
    reminder = ("<div class='card flag w' style='margin-bottom:12px'><b>Reminder — Phase 6 (phone access) not built yet.</b> Planned: "
                "<code>expanse ui --serve --lan</code> with a PIN for the Samsung S10 at home, and <code>expanse ui --export</code> to a "
                "Google-Drive snapshot for when away. See HOWTO.md → Backlog / reminders.</div>")
    queue = section("DD queue: watchlist names not yet researched", len(_new), unresearched_table(_new), open_=False,
                    note="copy /dd TICKER into OpenCode when you want one")
    return page("DD centre", f"<h1>DD centre</h1>{reminder}{cmds}<h2>Pipeline status</h2><div class='tw'><table class='sort'><thead>{head}</thead><tbody>{''.join(body)}</tbody></table></div>"
                + queue, "dd.html")


def build_reports(D: dict, out: Path) -> str:
    rv = sorted((root() / "portfolio" / "reviews").glob("*.md"), reverse=True)
    (out / "r").mkdir(exist_ok=True)
    links = []
    for p in rv:
        (out / "r" / (p.stem + ".html")).write_text(page(p.stem, f"<div class='md'>{md_to_html(p.read_text())}</div>", "reports.html", 1))
        links.append(f"<tr><td>{esc(p.stem[:10])}</td><td><a href='r/{p.stem}.html'>{esc(p.stem[11:].replace('_', ' '))}</a></td></tr>")
    jp = root() / "portfolio" / "journal.md"
    if jp.exists():
        (out / "r" / "journal.html").write_text(page("Journal", f"<div class='md'>{md_to_html(jp.read_text())}</div>", "reports.html", 1))
    return page("Reports", "<h1>Reports & journal</h1><p><a href='r/journal.html'>Decision journal</a></p>"
                f"<table class='sort'><thead><tr><th>Date</th><th>Review</th></tr></thead><tbody>{''.join(links)}</tbody></table>", "reports.html")


STAT_KEYS = [  # (key, label, kind) shared by Fit and Builds; kind: ret = return (coloured), pc = share, n = number
    ("b5", "5y · Blended (decision)", "ret"), ("bLR", "Long-run · Blended", "ret"), ("user5", "5y · the user", "ret"), ("userLR", "Long-run · the user", "ret"), ("cio5", "5y · CIO view", "ret"), ("cioLR", "Long-run · CIO", "ret"),
    ("eng5", "5y · Engine", "ret"), ("p15", "P(>15%) · weighted avg of names", "pc"), ("q", "Quality Q", "n"),
    ("user5_coverage", "Modelled weight", "pc"), ("share_above_hurdle", "Weight with blended 5y ≥ hurdle", "pc"),
    ("share_below_10_cio", "Weight with 5y < low line (CIO)", "pc"), ("top5", "Top-5 weight", "pc"), ("top10", "Top-10 weight", "pc"),
    ("hhi_eff_n", "Effective # names", "n"), ("n", "# names", "n0"),
    ("exposure.ai_hardware", "AI hardware", "pc"), ("exposure.mag7", "Magnificent 7", "pc"), ("exposure.nordic", "Nordic", "pc"),
    ("exposure.us_listed", "US-listed", "pc"), ("stale_weight", "Weight on stale prices", "pc"),
]
_SECTION = {"exposure.ai_hardware": "Exposures (reported, not capped)", "b5": "Expected return", "top5": "Concentration"}


def _sv(s: dict, k: str):
    if "." in k:
        a, b = k.split(".", 1)
        return (s.get(a) or {}).get(b)
    return s.get(k)


def _fmt(k: str, kind: str, x, delta=False) -> str:
    if x is None:
        return "—"
    if kind in ("n", "n0"):
        return ("+" if delta and x > 0 else "") + nm(x, 0 if kind == "n0" else 1)
    return pc(x, 1, sign=delta)


def _dcell(k: str, kind: str, dv) -> str:
    if dv is None:
        return "<td class='n mut'>—</td>"
    good = -dv if k in ("top5", "top10", "share_below_10_cio", "stale_weight") else dv
    if k.startswith("exposure.") or k in ("n", "user5_coverage"):
        good = 0                                          # reported, no good/bad direction
    return f"<td class='n {'g' if good > 1e-9 else 'b' if good < -1e-9 else 'mut'}'>{_fmt(k, kind, dv, True)}</td>"


def _stats_rows(s0: dict, s1: dict | None = None, extra: list | None = None) -> str:
    """Now / After / Δ rows (Fit), with the shared STAT_KEYS plus sleeves and sector groups."""
    keys = list(STAT_KEYS) + (extra or [])
    out = []
    for k, lab, kind in keys:
        a, b = _sv(s0, k), (_sv(s1, k) if s1 else None)
        d = ""
        if s1 is not None:
            d = _dcell(k, kind, (b - a) if a is not None and b is not None else None)
        out.append(f"<tr><td>{esc(lab)}</td><td class='n'>{_fmt(k, kind, a)}</td>" + (f"<td class='n'>{_fmt(k, kind, b)}</td>{d}" if s1 is not None else "") + "</tr>")
    return "".join(out)


def _mix_keys(stats: list[dict], field: str) -> list:
    ks = []
    for s in stats:
        for k in (s.get(field) or {}):
            if k not in ks:
                ks.append(k)
    return [(f"{field}.{k}", f"{'Sleeve' if field == 'sleeves' else 'Sector'}: {k}", "pc") for k in ks]


def build_fit(D: dict) -> str:
    from .analytics import REGION_LABEL, fit_all, thresholds
    th = thresholds()
    fits = fit_all()
    body = ["<h1>Portfolio fit — watchlist names</h1><p class='mut'>What adding each watchlist name would do, at the suggested weight, "
            "funded in the decision-rule order: plain satellites first (lowest-ranked first), then near-core satellites, then core (decision rules: never from speculative unless its thesis is broken; "
            f"a switch needs a ≥{th['switch_gap'] * 100:.0f}-pt expected-return gap AND a thesis-break signal). Run any variant with "
            "<code>uv run expanse fit TICKER --weight 0.03 --fund TICKER</code>. Thresholds come from <code>profile.yaml</code> "
            f"(hurdle {th['hurdle']:.0%}, low line {th['low_line']:.0%}, stale price &gt; {th['stale_days']} days).</p>"]
    # forced ranking summary (no ties)
    tr = []
    for f in fits:
        c = f["candidate"]
        if "error" in f:
            tr.append(f"<tr><td class='n'>{f.get('rank', '')}</td><td>{esc(c['ticker'])}</td><td colspan='9' class='mut'>{esc(f['error'])}</td></tr>")
            continue
        m, dl = f["metrics"], f.get("delta") or {}
        nb = sum(1 for k, _ in f["signals"] if k == "bad")
        nw = sum(1 for k, _ in f["signals"] if k == "warn")
        fresh = (f"<span class='{'b' if (m.get('age') or 0) > th['stale_days'] else ''}'>{esc(m.get('price_date') or '—')}</span>")
        tr.append(f"<tr><td class='n'>{f['rank']}</td><td><a href='#fit-{esc(c['ticker'])}'>{esc(c['ticker'])}</a> <span class='pill {esc(c.get('sleeve'))}'>{esc(c.get('sleeve'))}</span></td>"
                  f"<td class='n'>{pc(f['weight'])}</td>{td_ret(m.get('user5'))}{td_ret(m.get('cio5'))}"
                  f"{_dcell('b5', 'ret', dl.get('b5'))}{_dcell('cio5', 'ret', dl.get('cio5'))}{_dcell('p15', 'pc', dl.get('p15'))}{_dcell('q', 'n', dl.get('q'))}"
                  f"<td class='n'>{'<span class=b>' + str(nb) + '</span>' if nb else '0'} / {'<span class=w>' + str(nw) + '</span>' if nw else '0'}</td><td class='small'>{fresh}</td></tr>")
    body.append("<h2>Ranking</h2><p class='small mut'>Forced ranking, no ties: portfolio Δ blended 5y (the decision number), then Δ CIO 5y, then Δ Q. "
                "Red / amber = count of bad / warning signals. P(&gt;15%) is a weighted average of names, not a joint portfolio probability.</p>"
                "<div class='tw'><table class='sort'><thead><tr><th class='n'>#</th><th>Candidate</th><th class='n'>Add</th><th class='n'>5y the user</th><th class='n'>5y CIO</th>"
                "<th class='n'>Δ port. blended 5y</th><th class='n'>Δ port. 5y CIO</th><th class='n'>Δ P(&gt;15%)</th><th class='n'>Δ Q</th>"
                f"<th class='n'>Bad / warn</th><th>Price date</th></tr></thead><tbody>{''.join(tr)}</tbody></table></div>")
    for f in fits:
        c = f["candidate"]
        if "error" in f:
            continue
        m = f["metrics"]
        sig = "".join(f"<div class='flag {'g' if k == 'good' else 'w' if k == 'warn' else 'b' if k == 'bad' else 'mut'}'>{esc(t)}</div>" for k, t in f["signals"])
        if (m.get("age") or 0) > th["stale_days"]:
            sig += f"<div class='flag w'>model price {esc(m.get('price_date'))} is {m['age']} days old: refresh before acting</div>"
        g0, g1 = f["before"].get("geography") or {}, f["after"].get("geography") or {}
        geo = "".join(f"<tr><td>{REGION_LABEL[k]}</td><td class='n'>{pc(g0.get(k))}</td><td class='n'>{pc(g1.get(k))}</td></tr>" for k in g0)
        extra = _mix_keys([f["before"], f["after"]], "sleeves") + _mix_keys([f["before"], f["after"]], "sector_groups")
        body.append(f"<div class='card' id='fit-{esc(c['ticker'])}' style='margin-bottom:14px'><h2 style='margin-top:0'>#{f['rank']} <a href='c/{c['ticker']}.html'>{esc(c['ticker'])}</a> "
                    f"<span class='mut'>{esc(c.get('name'))}</span> <span class='pill {esc(c.get('sleeve'))}'>{esc(c.get('sleeve'))}</span></h2>"
                    f"<p>Add at <b>{pc(f['weight'])}</b>, funded from <b>{esc(f['fund'])}</b> "
                    f"(its 5y: the user {pc((f['fund_metrics'] or {}).get('user5'))}, CIO {pc((f['fund_metrics'] or {}).get('cio5'))}). "
                    f"Candidate: the user 5y {pc(m.get('user5'))} / LR {pc(m.get('userLR'))} · CIO {pc(m.get('cio5'))} / {pc(m.get('cioLR'))} · engine {pc(m.get('eng5'))} · "
                    f"P(&gt;15%) {pc(m.get('p15'), 0)} · Q {nm(m.get('q'))} · confidence {esc(m.get('conf'))} · "
                    f"<span class='small mut'>run {esc(m.get('run') or '—')}, price {esc(m.get('price_date') or '—')}</span></p>"
                    f"<div class='grid g3'><div>{sig}</div><div><table><thead><tr><th>Portfolio</th><th class='n'>Now</th><th class='n'>After</th><th class='n'>Δ</th></tr></thead>"
                    f"<tbody>{_stats_rows(f['before'], f['after'], extra)}</tbody></table></div>"
                    f"<div><table><thead><tr><th>Revenue geography</th><th class='n'>Now</th><th class='n'>After</th></tr></thead><tbody>{geo}</tbody></table>"
                    f"<div class='small mut'>Same driver: {esc(', '.join(f['overlap']) or 'none')} · same sector: {esc(', '.join(f['same_sector']) or 'none')}</div></div></div></div>")
    return page("Fit", "".join(body), "fit.html")


def build_builds(D: dict) -> str:
    """Reference builds (Muse Part F, 2026-12-22): ui_pages.build_builds; the previous table is 'All metrics'."""
    from .ui_pages import build_builds as _bb
    return _bb(D)


def build_builds_table(D: dict) -> str:
    """Builds: Current vs reference builds, each metric with its Δ vs Current, turnover, and weights with Δ.
    Reader edition: comparison only (no sizing alerts, file names or commands)."""
    from .analytics import REGION_LABEL, builds, thresholds
    th = thresholds()
    bs = builds()
    if not bs:
        return "<p class='mut'>No holdings.</p>"
    cur, alts = bs[0], bs[1:]
    s0 = cur["stats"]
    head = ("<tr><th>Metric</th><th class='n'>Current</th>" + "".join(f"<th class='n'>{esc(b['name'])}</th><th class='n mut'>Δ</th>" for b in alts) + "</tr>")
    keys = (list(STAT_KEYS) + [(f"geography.{g}", REGION_LABEL.get(g, g), "pc") for g in (s0.get("geography") or {})]
            + _mix_keys([b["stats"] for b in bs], "sleeves") + _mix_keys([b["stats"] for b in bs], "sector_groups"))
    sec = dict(_SECTION)
    for pre, lab in (("geography.", "Revenue geography"), ("sleeves.", "Sleeves and sector groups")):
        first = next((k for k, _, _ in keys if k.startswith(pre)), None)
        if first:
            sec[first] = lab
    rows = []
    for k, lab, kind in keys:
        if k in sec:
            rows.append(f"<tr><td colspan='{2 + 2 * len(alts)}' class='small mut' style='padding-top:10px'><b>{esc(sec[k])}</b></td></tr>")
        a = _sv(s0, k)
        cells = (td_ret(a) if kind == "ret" else f"<td class='n'>{_fmt(k, kind, a)}</td>")
        for b in alts:
            x = _sv(b["stats"], k)
            cells += (td_ret(x) if kind == "ret" else f"<td class='n'>{_fmt(k, kind, x)}</td>")
            cells += _dcell(k, kind, (x or 0) - (a or 0) if (x is not None or a is not None) else None)
        rows.append(f"<tr><td>{esc(lab)}</td>{cells}</tr>")
    rows.append(f"<tr><td colspan='{2 + 2 * len(alts)}' class='small mut' style='padding-top:10px'><b>Change</b></td></tr>")
    rows.append("<tr><td>Turnover vs Current <span class='mut small'>(one-way)</span></td><td class='n mut'>—</td>"
                + "".join(f"<td class='n'>{pc(b['turnover'])}</td><td></td>" for b in alts) + "</tr>")
    rows.append("<tr><td>Current names left out</td><td class='n mut'>—</td>"
                + "".join(f"<td class='n {'w' if b['missing'] else ''}' title='{esc(', '.join(b['missing']))}'>{len(b['missing'])}</td><td class='small mut'>{esc(', '.join(b['missing'][:4]))}</td>" for b in alts) + "</tr>")
    if not READER:
        rows.append("<tr><td>Sizing alerts <span class='mut small'>(reference)</span></td>" + "".join(
            (f"<td class='n {'w' if b.get('sizing_flags') else 'g'}' title='{esc(chr(10).join(b.get('sizing_flags') or []))}'>{len(b.get('sizing_flags') or [])}</td>"
             + ("" if b is cur else "<td></td>")) for b in bs) + "</tr>")
    if READER:
        rule = {"return_tilted_cio": "the same names, weights tilted toward the CIO-view 5y return (speculative and unmodelled names unchanged)",
                "quality_tilted": "the same names, weights tilted toward quality Q (speculative and unmodelled names unchanged)"}
        notes = "".join(f"<li><b>{esc(b['name'])}</b>: {esc('current weights' if b is cur else rule.get((b.get('file') or '').removesuffix('.yaml'), 'an alternative weighting'))}</li>" for b in bs)
        intro = ("<p class='mut'>The current portfolio next to mechanical reference builds: the same names reweighted by one rule each "
                 "(for example toward the CIO-view return, or toward quality). They show how much return, quality and concentration a different "
                 "weighting would trade, measured on the same models. <b>They are comparisons, not planned trades or recommendations.</b> "
                 "P(&gt;15%) is a weighted average of names, not a joint portfolio probability.</p>")
    else:
        notes = "".join(f"<li><b>{esc(b['name'])}</b>: {esc(b.get('note'))} {('(' + esc(b['file']) + ')') if b.get('file') else ''}"
                        + (f"<br><span class='small w'>{esc(' · '.join(b['sizing_flags']))}</span>" if b.get('sizing_flags') else "") + "</li>" for b in bs)
        intro = ("<p class='mut'>Compare the current portfolio with alternative builds in <code>portfolio/builds/*.yaml</code> "
                 "({name, note, weights: {TICKER: weight}}). Create reference builds with <code>uv run expanse builds --suggest</code> "
                 "(<code>--force</code> rewrites them from today's holdings); edit or add your own. Δ = build − Current; green = better on the "
                 f"metric, exposures uncoloured. Thresholds from <code>profile.yaml</code> (hurdle {th['hurdle']:.0%}, low line {th['low_line']:.0%}, "
                 f"stale &gt; {th['stale_days']} days). P(&gt;15%) is a weighted average of names, not a joint portfolio probability.</p>")
    stale = s0.get("stale") or []
    if stale:
        intro += f"<p class='small w'>Stale model prices (&gt; {th['stale_days']} days): {esc(', '.join(stale))}.</p>"
    # weights side by side, with Δ vs Current, sorted by the largest absolute change in any build
    w0 = cur["weights"]
    tick = sorted({t for b in bs for t in b["weights"]},
                  key=lambda t: (-max([abs(b["weights"].get(t, 0) - w0.get(t, 0)) for b in alts] or [0]), -w0.get(t, 0), t))
    wt = ("<thead><tr><th>Ticker</th><th class='n'>Current</th>" + "".join(f"<th class='n'>{esc(b['name'])}</th><th class='n mut'>Δ</th>" for b in alts) + "</tr></thead><tbody>"
          + "".join(f"<tr><td>{esc(t)}</td><td class='n'>{pc(w0.get(t)) if w0.get(t) else '—'}</td>" + "".join(
              f"<td class='n'>{pc(b['weights'].get(t)) if b['weights'].get(t) else '—'}</td>{_dcell('n_w', 'pc', b['weights'].get(t, 0) - w0.get(t, 0))}" for b in alts) + "</tr>" for t in tick)
          + "</tbody>")
    return (f"{intro}<div class='tw'><table><thead>{head}</thead><tbody>{''.join(rows)}</tbody></table></div><ul class='small'>{notes}</ul>"
            f"<details><summary>Weights by build (sorted by largest change)</summary><div class='tw'><table class='sort'>{wt}</table></div></details>")


def build_perf(D: dict) -> str:
    """Performance (Muse Part D, 2026-12-22): ui_pages.build_perf."""
    from .ui_pages import build_perf as _bp
    return _bp(D)


def build_perf_v1(D: dict) -> str:
    p = root() / "portfolio" / "perf.json"
    if not p.exists():
        return page("Performance", "<h1>Performance</h1>" + action_bar([("perf",)], "Update") + "<div class='card'>Not computed yet. Run <code>uv run expanse perf</code> (≈15 s, cached daily), "
                    "then <code>uv run expanse ui</code>.</div>", "perf.html")
    d = json.loads(p.read_text())
    rows = "".join(f"<tr><td>{k}</td><td class='n {'g' if (w['portfolio'] or 0) >= max(w['S&P 500'], w['Nasdaq-100']) else 'b'}'>{pc(w['portfolio'])}</td>"
                   f"<td class='n'>{pc(w['S&P 500'])}</td><td class='n'>{pc(w['Nasdaq-100'])}</td><td class='n'>{pc((w['portfolio'] or 0) - w['S&P 500'], 1, True)}</td>"
                   f"<td class='n mut'>{pc(w['coverage'], 0)}</td></tr>" for k, w in d["windows"].items())
    k1 = "1Y" if "1Y" in d["contrib"] else next(iter(d["contrib"]))
    con = d["contrib"][k1]
    top = list(con.items())
    best = bars([(t, v) for t, v in top[:8] if v > 0], fmt=lambda v: pc(v, 2)) if top else ""
    worst = bars([(t, -v) for t, v in top[::-1][:8] if v < 0], fmt=lambda v: pc(-v, 2)) if top else ""
    return page("Performance", f"<h1>Performance <span class='small mut'>prices to {esc(d['as_of_prices'])}</span></h1>" + action_bar([("perf",)], "Update") +
                f"<p class='mut'>{esc(d['note'])}</p><table><thead><tr><th>Window</th><th class='n'>Portfolio</th><th class='n'>S&amp;P 500</th><th class='n'>Nasdaq-100</th>"
                f"<th class='n'>vs S&amp;P</th><th class='n'>Coverage</th></tr></thead><tbody>{rows}</tbody></table>"
                f"<div class='grid g2' style='margin-top:14px'><div class='card'><h3>Top contributors ({k1}, pts)</h3>{best}</div>"
                f"<div class='card'><h3>Top detractors ({k1}, pts)</h3>{worst}</div></div>"
                + (f"<p class='small mut'>No price history: {esc(', '.join(d['missing']))}</p>" if d.get("missing") else ""), "perf.html")

# ------------------------------------------------------------------ company page

def _thesis_summary(cd: Path) -> dict:
    """Latest verdict line + original thesis bullets from thesis.md (no fabrication: text as written)."""
    out = {"verdict": None, "verdict_date": None, "thesis": [], "risks": None, "change": None, "implies": None}
    p = cd / "thesis.md"
    if not p.exists():
        return out
    txt = p.read_text()
    # dated entries: '## 2026-12-07 — ...' followed by bullet lines; take the latest whose first bullet is a verdict-like line
    ents = re.findall(r"^##+ (20\d\d-\d\d-\d\d)[^\n]*\n((?:[ \t]*-[^\n]*\n?|[ \t]+[^\n]*\n?)+)", txt, re.M)
    for d, block in sorted(ents, key=lambda x: x[0], reverse=True):
        first = next((l.strip()[2:] for l in block.splitlines() if l.strip().startswith("- ")), "")
        vtxt = re.sub(r"^\*\*Verdict:\*\*\s*", "", first).strip()
        if vtxt and (re.match(r"\*\*(Hold|Add|Buy|Trim|Sell|Watch|Do not|Don't|Exit|Keep|Initiate|Avoid|No )", first) or first.startswith("**Verdict")):
            out["verdict"], out["verdict_date"] = vtxt, d
            break
    m = re.search(r"\*\*Verdict:\*\*[ \t]*(\S.+)", txt)
    if not out["verdict"] and m:
        out["verdict"] = m.group(1)
    m = re.search(r"\*\*Thesis[^*]*:\*\*\s*\n((?:\s+\d\.[^\n]+\n?)+)", txt)
    if m:
        out["thesis"] = [re.sub(r"^\s*\d\.\s*", "", l) for l in m.group(1).splitlines() if l.strip()]
    else:
        m = re.search(r"\*\*Thesis[^*]*:\*\*[ \t]*(\S[^\n]+)", txt)
        if m:
            out["thesis"] = [m.group(1)]
    for k, pat in (("risks", r"\*\*Main risks?[^*]*:\*\*[ \t]*(\S[^\n]+)"), ("change", r"\*\*What would change our mind:\*\*[ \t]*(\S[^\n]+)"),
                   ("implies", r"\*\*What the price implies:\*\*[ \t]*(\S[^\n]+)|\*\*Price implies:\*\*[ \t]*(\S[^\n]+)")):
        m = re.search(pat, txt)
        if m:
            out[k] = next(g for g in m.groups() if g)
    return out


def _md_section(p: Path, heads: tuple[str, ...], max_chars: int = 1800) -> str | None:
    """First matching '## ...' section of a markdown file (for short summaries)."""
    if not p.exists():
        return None
    txt = p.read_text()
    for h in heads:
        m = re.search(rf"^##+ [^\n]*{h}[^\n]*\n(.*?)(?=^##+ |\Z)", txt, re.M | re.S | re.I)
        if m and m.group(1).strip():
            body = m.group(1).strip()
            return body[:max_chars] + (" …" if len(body) > max_chars else "")
    return None


def _conclusion(p: Path, max_chars: int = 900) -> str | None:
    """'**Conclusion:** …' paragraph (bold-label form) or a '## Conclusion' section; else the strongest-case section."""
    if not p.exists():
        return None
    txt = p.read_text()
    m = re.search(r"\*\*Conclusion[.:]?\*\*[.:]?\s*(.+?)(?=\n\s*\n(?!\s*[-*] )|\Z)", txt, re.S)
    body = m.group(1).strip() if m else _md_section(p, ("Conclusion", "Strongest bull", "Strongest bear"), max_chars)
    if not body:
        return None
    return body[:max_chars] + (" …" if len(body) > max_chars else "")


def _strip_md(x: str | None) -> str:
    return re.sub(r"\*\*|`", "", x or "")


def _kv(label, value, sub="", cls="") -> str:
    return f"<div><div class='l'>{label}</div><div class='v {cls}'>{value}</div><div class='s'>{sub}</div></div>"


_LOCAL_PATH = re.compile(r"`?(?:\.\./)?notes folder/[^`\n)\]]*`?|`?(?:\.\./)?(?:sources|companies|research|frameworks|portfolio)/[^\s`)\],;]+`?"
                         r"|`?[\w.-]+\.(?:pdf|docx|webp|png|jpe?g|txt|json|yaml|xlsx|csv|md)`?")
_LOCAL_NAME = re.compile(r"(?:the user|You)(?:'s|’s|')? notes folder(?: folder)?|\bnotes folder\b")


def _local_mask(txt: str) -> str:
    return _LOCAL_NAME.sub("own files", _LOCAL_PATH.sub("[source file]", txt))


def _research_text(txt: str) -> str:
    """Research markdown for display. In the Reader edition, local file names and paths (your source folders, the
    repo's sources/ files) become '[source file]' so the citations stay but nothing local leaks."""
    if not READER:
        return txt
    return _local_mask(txt)


def _live_view(t: str, view: str) -> dict:
    """Current unified tables for one view: {'price', 'vectors'} for the browser's live recalculation (empty if none)."""
    try:
        from .dcf_tables import unified_tables
        return (unified_tables(t)["views"].get(view) or {}).get("returns") or {}
    except Exception:  # noqa: BLE001
        return {}


def company_page(r: dict, out: Path) -> str:
    t = r["ticker"]
    cd = company_dir(t)
    u, e, v = r["u"], r["e"], r["views"]
    opt = r.get("sleeve") == "speculative"
    tabs = []
    TS = _thesis_summary(cd)
    q = quality_doc(t)
    from .outcomes import latest as _olatest
    OT = _olatest(t) if opt else None

    # ---------------------------------------------------------------- Overview
    from .ui_verdict import summary_tab as _summary_tab, research_tab as _research_tab
    SUM = _summary_tab(r)          # reader-first Summary (verdict.yaml); None -> the old Overview stays first
    O = []
    if TS["verdict"] and not SUM:
        O.append(f"<div class='verdict'><div class='small mut'>Latest verdict{(' · ' + esc(TS['verdict_date'])) if TS['verdict_date'] else ''}</div>"
                 f"<div style='font-size:15px;margin-top:2px'>{md_inline(TS['verdict'])}</div></div>")
    if u or e:
        bz = (u or {}).get("buyzone") or {}
        price, ccy = v.get("price"), v.get("ccy") or ""
        hurdle_note = "clears the 15% hurdle" if (v.get("user5") or -1) >= HURDLE else "below the 15% hurdle"
        cio5 = v["cio5"] if v.get("has_cio") else None
        cards = []
        _lv_ov = _live_view(t, "user") if company_dir(t).exists() else {}
        ms_ = (load_yaml(cd / "unified.yaml") or {}).get("main_source") if u else None
        src = "engine" if not u else (ms_ if ms_ in ("expanse", "broker", "bank", "holdco") else "user")
        if u and str(u.get("variant", "")) in ("bank_distributable", "broker_owner_earnings", "holdco_de", "holdco_nav_compounding"):
            src = u["variant"]
        mlabel = {"user": "your model", "expanse": "Expanse-built model", "broker": "broker model", "bank": "digital-bank model",
                  "holdco": "holding-company model", "engine": "Expanse engine", "bank_distributable": "bank model (distributable earnings)",
                  "broker_owner_earnings": "broker model (owner earnings)", "holdco_de": "holding company (distributable earnings)",
                  "holdco_nav_compounding": "holding company (NAV compounding)"}[src]
        if opt and OT:
            ie = OT["implied_multibagger_p_for_breakeven"]
            z = OT.get("lens") or {}
            gn, gb, gh = z.get("growth_now"), z.get("growth_needed_breakeven"), z.get("growth_needed_hurdle")
            cards += [_kv("Growth the price needs", f"{pc(gb, 0)} / {pc(gh, 0)}", "revenue per year for 10 years: to break even / for 15% a year"),
                      _kv("Growth delivered now", pc(gn, 0), "above the need = the market is not asking for a miracle",
                          "g" if gn is not None and gh is not None and gn >= gh else ("w" if gn is not None and gb is not None and gn >= gb else "b")),
                      _kv("Multibagger odds: ours vs needed", f"{pc(OT['multibagger_probability'], 0)} vs {pc(ie, 0) if ie is not None else 'n/a'}",
                          "our probability vs what the price needs to break even"),
                      _kv("Upside / downside", f"{nm(z.get('upside_x'), 1)}x / −{pc(z.get('downside_loss'), 0)}", "multibagger payoff vs failure loss (10 years)"),
                      _kv("Scenario model, 10y/yr", pc(OT["cagr_10y_eur"]), "probability-weighted, EUR (the basket carries the sleeve)", ret_cls(OT["cagr_10y_eur"]))]
        else:
            _lwrap = (f"<span data-k='c5'>" + "{}" + "</span>")
            cards += [_kv(f"Expected return · {mlabel}", _lwrap.format(pc(v.get("user5") if v.get("user5") is not None else v.get("eng5"))), f"per year over 5 years, EUR · {hurdle_note}", ret_cls(v.get("user5"))),
                      (_kv("Method", {"bank_distributable": "bank", "broker_owner_earnings": "broker", "holdco_de": "holdco DE",
                                       "holdco_nav_compounding": "NAV"}[src], "one decision model fitted to the business; alternatives in the contrast table")
                       if src in ("bank_distributable", "broker_owner_earnings", "holdco_de", "holdco_nav_compounding") else
                       _kv("With CIO proposals", pc(cio5) if cio5 is not None else "= yours", "your model with the CIO proposals (read-only)" if cio5 is not None else "no changes proposed", ret_cls(cio5) if cio5 is not None else "")),
                      _kv("Value per share", f"{nm(v.get('value'), 1)}", f"vs price <span data-k='px'>{nm(price, 2)}</span> {esc(ccy)} → <span data-k='up'>{pc(v.get('upside'), 0, True)}</span>"),
                      _kv("Buy below (for 15%)", nm(bz.get("price_for_15pct"), 1), "price where your model returns 15% a year")]
        if (_lv_ov or {}).get("vectors"):
            cards.insert(0, f"<span data-live data-t='{esc(t)}' data-run='{_lv_ov.get('price') or 0}' data-val='{v.get('value') or 0}' data-vec='{esc(json.dumps(_lv_ov.get('vectors') or {}))}' style='display:none'></span>")
        cards += [_kv("Quality", nm(v.get("q"), 0) + "<span class='small mut'>/100</span>", (esc(q.get("moat_trend")) + " moat") if q else "", ""),
                  _kv("Confidence", esc(v.get("conf") or "—"), "how much to trust the model", {"high": "g", "medium": "w", "low": "b"}.get(v.get("conf") or "", ""))]
        if r["held"]:
            sg = r.get("sleeve_sug") or {}
            ref = (sg.get("size_ref") or {}).get("initial_max")
            cards.append(_kv("Position", pc(r.get("weight")), ("no size reference (speculative: your call)" if opt else f"sizing reference {pc(ref, 1)} initial") + (f" · <span class='w'>{esc(r.get('size_flag'))}</span>" if r.get("size_flag") else "")))
        O.append(f"<div class='kv'>{''.join(cards)}</div>")
        if not READER:
            O.append(price_chart_block(t, r, v, u))
        O.append(stats_grid(t, r, v, u, e, q, OT))
        if opt:
            O.append(help_text("Speculative name: judged on the speculative playbook (five 2036 scenarios, evidence / conviction / reference "
                               "weights), not on the DCF. Rules: buy in steps; " + ("" if READER else "adds only if the add test passes; ")
                               + "no valuation trims; exit only on a thesis break."))
        else:
            O.append(help_text({"user": "Your model = your Google-sheet DCF updated to today's facts (price, shares, debt, cash, actual 2026 base); your judgement inputs are kept. It is 40% of the decision blend (with the CIO view 40% and the engine 20%).",
                                "expanse": "You have no sheet tab for this name, so Expanse built the model in your structure (30-year growth × margin or serial). It takes the place of your model: 40% of the decision blend.",
                                "broker": "A broker is not valued like an industrial company: revenue comes from client balances × the interest spread (which moves with rates), commissions per account and fees; costs grow with the franchise; growth in required regulatory capital is retained, not paid out. Expanse built this broker model (broker.yaml) and shows it in your 30-year structure. It takes the place of your model in the decision blend.",
                                "bank": "A digital bank is not valued like an industrial company: revenue comes from customers × credit book and deposits per customer, the credit yield and the float on deposits (both move with the policy rate) and fees; funding cost, credit losses (cost of risk) and cost to serve are the costs; the equity required to grow the credit book is retained, not paid out. Expanse built this bank model (bank.yaml) and shows it in your 30-year structure. It takes the place of your model in the decision blend.",
                                "holdco": "A holding company is valued on the look-through owner earnings of what it owns, segment by segment (listed stakes, unlisted subsidiaries, an insurer's spread on its assets, realised carried interest), less central costs; growth in each segment needs reinvestment at that segment's return (and the insurer needs capital), which is retained. Debt and preferreds stay in the equity bridge. Expanse built this holding-company model (holdco.yaml) in your 30-year structure; the market-NAV engine is the cross-check. It takes the place of your model in the decision blend.",
                                "bank_distributable": "One decision model fitted to a bank: net income less the equity the bank must hold as its risk-weighted assets grow (CET1 target), discounted at the cost of equity, with the terminal value on a normalised return on equity. Deposits are funding and the loan book is the product, so there is no working capital and no WACC. A residual-income version must give the same value. It is 80% of the decision blend (the engine is the other 20%).",
                                "broker_owner_earnings": "One decision model fitted to a broker: fully taxed net income less the regulatory capital consumed by balance growth, discounted at the cost of equity; all excess capital above the buffer counts as value today. Client cash and margin balances are not working capital. It is 80% of the decision blend (the engine is the other 20%).",
                                "holdco_de": "One decision model fitted to this holding company: distributable earnings by segment (fees, insurance spread, partnership distributions, carry over a cycle) after central costs, corporate interest, preferred dividends and tax, discounted at the cost of equity, with the structural discount as its own line. The net-asset-value engine is the cross-check. It is 80% of the decision blend (the engine is the other 20%).",
                                "holdco_nav_compounding": "One decision model fitted to an investment company: the return is NAV-per-share growth (look-through earnings growth at a constant multiple, dividends received, less costs, interest and the dividend paid) plus dividends plus the change in the discount; value today = NAV × (1 − assumed discount). It is 80% of the decision blend (the engine is the other 20%).",
                                "engine": "Valued with the Expanse engine only (e.g. a holding company valued on net asset value); there is no unified DCF."}[src]
                               + " <a href='../guide.html#glossary'>What these numbers mean</a>."))
    else:
        O.append("<div class='card'>No model yet. Use <b>Research jobs → Full due diligence</b> (Update menu).</div>")
    O_NUM = len(O)                  # O[:O_NUM] = numbers (cards, chart, stats); the rest = story, news, proposals
    # business + moat
    biz = []
    if r.get("description"):
        biz.append(f"<p><b>What it does.</b> {esc(r['description'])}</p>")
    what = _md_section(cd / "research.md", ("Business model", "Business", "What it does", "Company"), 4000)
    if what:
        paras = [x.strip() for x in re.split(r"\n\s*\n", what) if x.strip()]
        prose = [x for x in paras if not x.lstrip().startswith(("|", "#", "```")) and len(re.sub(r"\[[^\]]*\]", "", x)) > 80]
        if prose:
            w_ = re.sub(r"\s*\[(S\d+|calc)[^\]]*\]", "", prose[0])
            w_ = w_[:600] + (" …" if len(w_) > 600 else "")
            biz.append(f"<details><summary class='small'>From the analyst's research</summary><div class='md small'>{md_to_html(w_)}</div></details>")
    if q and q.get("moat_sentence"):
        biz.append(f"<p><b>Moat.</b> {esc(q.get('moat_sentence'))}</p>")
    if TS["thesis"]:
        biz.append("<p><b>Why we own it (thesis).</b></p><ul>" + "".join(f"<li>{md_inline(x)}</li>" for x in TS["thesis"][:4]) + "</ul>")
    if TS["implies"]:
        biz.append(f"<p><b>What the price implies.</b> {md_inline(TS['implies'])}</p>")
    if biz:
        O.append("<div class='sec'><h2>The business in brief</h2>" + "".join(biz) + "</div>")
    # bull / bear in one line each
    bb = []
    bull = _conclusion(cd / "bullcase.md")
    bear = _conclusion(cd / "redteam.md")
    if bull:
        bb.append(f"<div class='card bull'><div class='bbh g'>▲ Bulls say</div><div class='small md'>{md_to_html(bull)}</div><div class='small'><a href='#research' onclick=\"tab('research',document.querySelector('[data-t=research]'))\">full bull case →</a></div></div>")
    if bear:
        bb.append(f"<div class='card bear'><div class='bbh b'>▼ Bears say <span class='small mut'>(red team)</span></div><div class='small md'>{md_to_html(bear)}</div><div class='small'><a href='#research' onclick=\"tab('research',document.querySelector('[data-t=research]'))\">full red team →</a></div></div>")
    if bb:
        O.append("<div class='sec'><h2>Bulls say · Bears say</h2><div class='grid g2'>" + "".join(bb) + "</div></div>")
    # what to watch: monitors summary
    from .extras import monitor_rows
    mr = monitor_rows(t, r)
    if mr:
        from .monitor_spec import ORDER, STATUS_CLS
        top = sorted(mr, key=lambda m: ORDER[m["status"]])[:6]
        cnt = {k: sum(1 for m in mr if m["status"] == k) for k in ORDER}
        O.append("<div class='sec'><h2>What to watch</h2>"
                 + help_text(f"Tests written in advance: the thesis is wrong if one fails. {cnt['break_signal']} break signals · {cnt['watch']} on watch · "
                             f"{cnt['on_track']} on track · {cnt['not_measured']} not measured yet · {cnt['not_comparable']} not comparable. "
                             "A switch needs a confirmed break AND a ≥3-pt better alternative. <a href='../monitors.html'>How statuses work</a>.")
                 + "<table><tbody>" + "".join(f"<tr><td class='{STATUS_CLS[m['status']]}' style='width:130px'><b>{esc(m['label'])}</b></td><td>{esc(m['name'])}</td>"
                                               f"<td class='small mut'>breaks if {esc(m['breaks'])} · latest {esc(m['last'] if m['last'] is not None else '—')} {esc(m['last_period'] or '')} · {esc(m['reason'])}</td></tr>" for m in top)
                 + "</tbody></table><div class='small'><a href='#thesis' onclick=\"tab('thesis',document.querySelector('[data-t=thesis]'))\">all tests and the thesis log →</a></div></div>")
    if TS["change"]:
        O.append(f"<p class='small'><b>What would change our mind:</b> {md_inline(TS['change'])}</p>")
    try:
        from .news import for_ticker, updated_at
        nw, nupd = (for_ticker(t, 5), updated_at(t)) if not READER else ([], None)
    except Exception:  # noqa: BLE001
        nw, nupd = [], None
    if not READER:
        O.append("<div class='sec'><h2>Latest news <button class='srvonly small' onclick=\"act('news_some',{ticker:'" + esc(t) + "'})\" "
             "title='refresh news for this name only (seconds)'>⟳</button> <span class='small mut'>"
             + (f"updated {esc(nupd.replace('T', ' ')[:16])}" if nupd else "not fetched yet") + "</span></h2>"
             + help_text("SEC filings, company releases and headlines that name the company and match a material event; "
                         "noise hidden. <a href='../news.html'>All news</a>. Explain asks an agent what it means for the thesis.")
             + ("<table><tbody>" + "".join(_news_row(x, show_ticker=False, pre="../") for x in nw) + "</tbody></table>" if nw
                else "<p class='small mut'>No material news in the window.</p>") + "</div>")
    # CIO proposals (read-only; the user asks for changes in a session)
    props = sorted([c for c in ((u or {}).get("contrast") or []) if c.get("proposed") and c.get("cio") is not False and "error" not in c],
                   key=lambda c: -abs(c.get("delta_5y_pts") or 0)) if not READER else []
    if props:
        big = [c for c in props if abs(c.get("delta_5y_pts") or 0) >= 0.5][:3]
        rest = len(props) - len(big)
        O.append("<div class='sec'><h2>CIO proposals</h2>"
                 + help_text("In the CIO view, not in your model. Each measured alone against your model. To adopt one, ask in a session.")
                 + "<table><thead><tr><th>Proposal</th><th>Your input</th><th>CIO</th><th class='n'>Effect on 5y</th></tr></thead><tbody>"
                 + "".join(f"<tr><td><b>{esc(c.get('name'))}</b></td><td class='small'>{esc(c.get('user'))}</td><td class='small'>{esc(c.get('expanse'))}</td>"
                           f"<td class='n'>{nm(c.get('delta_5y_pts'), 1)} pts</td></tr>" for c in big)
                 + "</tbody></table>"
                 + (f"<p class='small mut'>+{rest} smaller items (under 0.5pt each, or beyond the top 3): Valuation → All proposals and comparisons.</p>" if rest else "")
                 + "</div>")
    if SUM:
        nums = "".join(O[:O_NUM])
        rest_ = [x for x in O[O_NUM:] if "Latest news" in x or "CIO proposals" in x]
        tabs.append(("summary", "Summary", SUM + (f"<details class='adv'><summary>Key numbers, price chart and statistics</summary>{nums}</details>" if nums else "")
                     + "".join(rest_)))
    else:
        tabs.append(("overview", "Overview", "".join(O)))

    # ---------------------------------------------------------------- Valuation
    V = []
    from .verdict import decision as _decision
    _dc = _decision(t, u, e, r.get("sleeve"))
    if _dc.get("view"):
        _vt = {"blend": ("The decision number is the blended return: " + esc(_dc.get("label") or "") + ". All three views are shown below; "
                         + (esc(_dc.get("note")) + ". " if _dc.get("note") else "") + "Ranking, verdict and buy price use the blend (rule since 2026-12-22)."),
               "playbook": "The scenario model decides for this speculative name; the DCF below is reference only.",
               "cio": "The CIO view decides for this name (no blend could be formed).",
               "unified": "Your model decides (no CIO proposals on this name)." if _dc.get("label") == "your model" else
                          "The Expanse-built model in your structure decides (you have no sheet tab for this name).",
               "engine": "Only the Expanse engine exists for this name."}[_dc["view"]]
        _big = (f"{_dc['multiple']:.2f}x expected multiple" if _dc.get("multiple") is not None else
                (f"{pc(_dc.get('ret5'))} a year over 5 years" if _dc.get("ret5") is not None else ""))
        V.append(f"<div class='verdict'><div class='small mut'>Which number decides</div><div style='font-size:15px;margin-top:2px'><b>{esc(_dc.get('label'))}: {_big}</b>"
                 + ((f" · price for 1.0x {nm(_dc.get('buy_below'), 2)} {esc(_dc.get('ccy') or '')}" if _dc.get("multiple") is not None else
                     f" · buy below {nm(_dc.get('buy_below'), 2)} {esc(_dc.get('ccy') or '')}") if _dc.get("buy_below") else "") + f"</div><div class='small'>{_vt}</div></div>")
    _V_SPEC_DCF = None
    if opt:
        ot = outcomes_tab(t)
        V.append("<h2>Scenario model (decision model)</h2>" + help_text("Five ways the next ten years could go, valued in 2036, each with its own revenue, margin, exit multiple, dilution and "
                 "cash, weighted three ways (evidence, conviction, reference). 'Payoff' = value per share in 2036 ÷ today's price.") + (ot or "<div class='card'>No scenario model yet.</div>"))
    if u:
        m = u["market"]
        w = u["weighted"]["central"]
        cio = u.get("cio_view") or (u.get("three_way") or {}).get("cio_view") or {}
        eng = (u.get("three_way") or {}).get("expanse_engine") or {}
        if opt:
            _V_SPEC_DCF = sum(1 for _ in V)
        _tv_d = _live_view(t, 'user')
        from .ui_copy import views_box as _vbox
        V.append("<h3>Three views of the same company</h3>" + _vbox("You" if READER else "your", pre="../"))
        V.append("<div class='tw'><table><thead><tr><th>View</th><th class='n'>5y return / yr</th><th class='n'>Long-run</th><th class='n'>Value / share</th><th class='n'>vs price</th><th>What it is</th></tr></thead><tbody>"
                 f"<tr data-live data-t='{esc(t)}' data-run='{(_tv_d.get('price') or 0)}' data-val='{w['value_today']}' data-vec='{esc(json.dumps(_tv_d.get('vectors') or {}))}'><td><b>Your model</b></td><td class='n' data-k='c5'>{pc(w['cagr_5y_eur'])}</td><td class='n'>{pc(u.get('irr_long_run_eur'))}</td><td class='n'>{nm(w['value_today'], 2)}</td><td class='n' data-k='up'>{pc(w['upside_to_value'], 0, True)}</td>"
                 "<td class='small mut'>your sheet + today's facts</td></tr>"
                 + (f"<tr><td><b style='color:var(--cio)'>CIO view</b></td>{td_ret(cio.get('cagr_5y_eur'))}{td_ret(cio.get('irr_long_run_eur'))}<td class='n'>{nm(cio.get('value_today'), 2)}</td>"
                    f"<td class='n'>{pc(cio.get('upside'), 0, True)}</td><td class='small mut'>with: {esc('; '.join(cio.get('items') or []))}</td></tr>"
                    + ("<tr class='small'><td>&nbsp;&nbsp;↳ two-part model</td><td colspan='5' class='small'>"
                       + " + ".join(f"{esc(k)} <b>{nm(x.get('value_ps'), 0)}</b>/share ({esc(x.get('source'))}, {pc(x.get('rate'), 1)})" for k, x in (cio.get('parts') or {}).items())
                       + f" = <b>{nm(cio.get('value_today'), 0)}</b></td></tr>" if cio.get("parts") else "") if cio and cio.get("items") else
                    "<tr><td><b>CIO view</b></td><td class='n mut' colspan='4'>= your model</td><td class='small mut'>no changes proposed</td></tr>")
                 + f"<tr><td><b>Engine</b></td>{td_ret(eng.get('central_5y_eur'))}{td_ret(eng.get('irr_long_run_eur'))}<td class='n'>{nm(eng.get('value_today'), 2)}</td><td class='n'>{pc(eng.get('upside'), 0, True)}</td>"
                   "<td class='small mut'>independent Expanse model (30-year forecast + terminal; 5y uses a blended exit)</td></tr></tbody></table></div>")
        bz = u.get("buyzone") or {}
        mc = u.get("monte_carlo") or {}
        V.append(f"<p class='small'>Price {nm(m['price'], 2)} {esc(m['currency'])} on {esc(m.get('price_date'))} · buy below <b>{nm(bz.get('price_for_15pct'), 2)}</b> for 15% a year "
                 f"({nm(bz.get('price_for_12pct'), 2)} for 12%) · chance of beating 15%: <b>{pc(mc.get('p_gt_hurdle_5y'), 0)}</b>"
                 + (f" · 5y return range (10th–90th pct) {pc(mc.get('central_5y_eur_p10'))} to {pc(mc.get('central_5y_eur_p90'))}" if mc.get("central_5y_eur_p10") is not None else "") + "</p>")
        sc = u["scenarios"]
        V.append("<h3>Scenarios</h3>" + help_text("Your Conservative / Base / Optimistic cases, weighted 25 / 50 / 25. The expected return above is their weighted result.")
                 + "<table><thead><tr><th>Case</th><th class='n'>Weight</th><th class='n'>Value / share</th><th class='n'>vs price</th><th class='n'>5y / yr</th><th class='n'>10y / yr</th></tr></thead><tbody>"
                 + "".join(f"<tr><td>{esc(k)}</td><td class='n'>{pc(s_['probability'], 0)}</td><td class='n'>{nm(s_['central']['value_today'], 2)}</td>"
                           f"<td class='n'>{pc(s_['central']['upside_to_value'], 0, True)}</td>{td_ret(s_['central']['cagr_5y_eur'])}{td_ret(s_['central']['cagr_10y_eur'])}</tr>"
                           for k, s_ in sc.items()) + "</tbody></table>")
        V.append(help_text("How the base case evolves: your path (rolled to the actual base), the CIO path if proposals were accepted, and the engine's.") + paths_html(t, u))
        # advanced
        A = []
        br = u.get("bridge") or []
        if br:
            A.append("<h3>From your sheet to the model</h3>" + help_text("Step by step, what changed between the value your sheet shows and the value here (only facts and the roll-forward unless an override is listed below).")
                     + "<table><tbody>" + "".join(
                f"<tr><td>{esc(b['step'])}</td><td class='n'>{nm(b['value_ps'], 2)}</td><td class='n'>{pc(b['value_ps'] / m['price'] - 1, 0, True) if b['value_ps'] else '—'}</td></tr>"
                for b in br) + "</tbody></table>")
        uy = load_yaml(cd / "unified.yaml") or {}
        ovs = uy.get("overrides") or []
        A.append("<h3>Changes made to your inputs</h3>" + (help_text("Only sheet mistakes or facts with clear evidence, each with its reason and ruling.")
                 + "<table><thead><tr><th>What</th><th>Value</th><th>Why</th><th>Ruling</th></tr></thead><tbody>"
                 + "".join(f"<tr><td><code>{esc(o.get('key'))}</code></td><td class='small'>{esc(o.get('value'))}</td><td class='small'>{esc(o.get('reason'))}</td><td class='small'>{esc(o.get('ruling'))}</td></tr>" for o in ovs)
                 + "</tbody></table>" if ovs else "<p class='small mut'>None: every judgement input is yours.</p>"))
        con = [c for c in (u.get("contrast") or []) if "error" not in c]
        if con:
            A.append("<h3>All proposals and comparisons</h3>" + help_text("Proposed = the CIO asks you to change this input. Comparison = Expanse evidence that differs, measured but not proposed. Effect = change in the 5y return if applied alone.")
                     + "<table class='sort'><thead><tr><th>Item</th><th>Status</th><th>Your input</th><th>Expanse / CIO</th><th class='n'>Value</th><th class='n'>5y pts</th></tr></thead><tbody>"
                     + "".join(f"<tr><td>{esc(c.get('name'))}</td><td>{('<b style=\"color:var(--cio)\">proposed</b>' + ('' if c.get('cio', True) else ' (alternative)')) if c.get('proposed') else ('<b>accepted ' + esc(c.get('accepted')) + '</b>' if c.get('accepted') else ('<b>rejected ' + esc(c.get('rejected')) + '</b>' if c.get('rejected') else '<span class=mut>comparison</span>'))}</td>"
                               f"<td class='small'>{esc(c.get('user'))}</td><td class='small'>{esc(c.get('expanse'))}</td><td class='n'>{pc(c.get('value_change'), 1, True)}</td><td class='n'>{nm(c.get('delta_5y_pts'), 1)}</td></tr>"
                               for c in con) + "</tbody></table>")
        A.append(f"<p class='small'>Discount rate (WACC) {pc(m.get('wacc'), 2)} · terminal growth {pc(m.get('terminal_growth'), 2)}</p>")
        for name, grid in (u.get("sensitivities") or {}).items():
            first = next(iter(grid.values()))
            lab = {"growth_x_margin": "Value per share if growth (rows) and margin (columns) shift", "wacc_x_tgr": "Value per share by discount rate (rows) and terminal growth (columns)"}.get(name, name.replace("_", " "))
            if isinstance(first, dict):
                cols = list(first.keys())
                A.append(f"<h3>{esc(lab)}</h3><p class='help'>Green = above today's price.</p><div class='tw'><table><thead><tr><th></th>" + "".join(f"<th class='n'>{esc(c)}</th>" for c in cols) + "</tr></thead><tbody>"
                         + "".join(f"<tr><td>{esc(k)}</td>" + "".join(f"<td class='n {('g' if (rv or 0) >= m['price'] else 'b')}'>{nm(rv)}</td>" for rv in [row[c] for c in cols]) + "</tr>" for k, row in grid.items())
                         + "</tbody></table></div>")
        if v["flags"]:
            groups = {"FLAG": "Needs attention", "REVIEW": "Worth reviewing", "STALE": "Stale data", "SHEET": "Notes on your sheet", "INFO": "Information"}
            fl = ""
            for g, lab in groups.items():
                xs = [f for f in v["flags"] if f.startswith(g)]
                if xs:
                    fl += f"<div class='small' style='margin-top:6px'><b>{lab}</b></div>" + "".join(f"<div class='flag'>{esc(f[len(g):].strip())}</div>" for f in xs)
            A.append("<h3>Model checks</h3>" + help_text("Automatic checks on the model (e.g. how much value sits far in the future, estimates to replace, unusual sheet rows).") + fl)
        if READER:
            keep = [x for x in A if x.startswith("<p class='small'>Discount rate") or "Value per share if growth" in x or "Value per share by discount rate" in x]
            V.append("<details class='adv'><summary>Sensitivities and discount rate</summary>" + "".join(keep) + "</details>")
        else:
            V.append("<details class='adv'><summary>Advanced: sheet bridge, changes to your inputs, all proposals, sensitivities, model checks</summary>" + "".join(A) + "</details>")
    elif e:
        w = e["weighted"]["central"]
        V.append(f"<div class='card'><b>Expanse engine only</b> (no unified model yet): 5y {pc(w['cagr_5y_eur'])}, value {nm(w['value_today'], 2)}.</div>")
    dt_ = dcf_tab(t, u, out)
    if dt_:
        # one Valuation tab: summary first, then the year-by-year DCF model (no separate DCF tab)
        V.append("<h2 id='dcf' style='margin-top:22px'>DCF model (year by year)</h2>" + dt_)
    if _V_SPEC_DCF is not None:
        _vs = V
        V = _vs[:_V_SPEC_DCF] + ["<details class='adv'><summary>DCF cross-check (reference only for a speculative name): three views, scenarios, year-by-year model</summary>"
                               + "".join(_vs[_V_SPEC_DCF:]) + "</details>"]
    tabs.append(("valuation", "Valuation", "".join(V) or "<div class='card'>No model run yet.</div>"))

    # ---------------------------------------------------------------- Quality
    if q:
        _sc = sorted(((f, (q['factors'].get(f) or {}).get('score')) for f in FACTORS if (q['factors'].get(f) or {}).get('score') is not None), key=lambda x: x[1])
        _weak = ", ".join(f"{FACTOR_LABEL[f]} {sc}" for f, sc in _sc[:2])
        _strong = ", ".join(f"{FACTOR_LABEL[f]} {sc}" for f, sc in _sc[::-1][:2])
        Q = [f"<p class='lead'><b>Quality {nm(v['q'], 0)}/100</b> · moat trend <b>{esc(q.get('moat_trend'))}</b></p>",
             (f"<p class='small'><b class='g'>Strongest:</b> {esc(_strong)} · <b class='b'>Weakest:</b> {esc(_weak)}</p>" if _sc else ""),
             help_text("Nine factors scored 1–5 with evidence; the score maps 3.5 → 70, 4.0 → 80, 4.5 → 90. Click a factor for its evidence and why it is not scored higher or lower.")]
        Q.append("<div class='card'>" + "".join(
            f"<div class='qbar' title='{esc(FACTOR_MEANING.get(f, ''))}'><span>{FACTOR_LABEL[f]}<div class='small mut' style='font-size:11px;line-height:1.2'>{esc(FACTOR_MEANING.get(f, ''))}</div></span><div class='bar'><i style='width:{((q['factors'].get(f) or {}).get('score') or 0) / 5 * 100:.0f}%;"
            f"background:{'var(--good)' if ((q['factors'].get(f) or {}).get('score') or 0) >= 4 else 'var(--warn)' if ((q['factors'].get(f) or {}).get('score') or 0) >= 3 else 'var(--bad)'}'></i></div>"
            f"<b class='n'>{esc((q['factors'].get(f) or {}).get('score'))}</b></div>" for f in FACTORS) + "</div>")
        for f in FACTORS:
            fx = q["factors"].get(f) or {}
            ev = "".join(f"<li>{esc(_research_text(str(x.get('text'))))} <span class='small mut'>[{esc(_research_text(str(x.get('source'))))}]</span></li>" for x in fx.get("evidence") or [])
            Q.append(f"<details class='adv'><summary>{FACTOR_LABEL[f]} — {esc(fx.get('score'))}/5</summary><ul class='small'>{ev}</ul>"
                     f"<div class='small'><b>Why not higher:</b> {esc(fx.get('why_not_higher'))}</div><div class='small'><b>Why not lower:</b> {esc(fx.get('why_not_lower'))}</div></details>")
        tabs.append(("quality", "Quality", "".join(Q)))

    # ---------------------------------------------------------------- Thesis & monitors
    TM = []
    if mr:
        from .monitor_spec import STATUS_CLS
        _mr_act = [m for m in mr if m["status"] != "not_measured"]
        _mr_wait = sorted([m for m in mr if m["status"] == "not_measured"], key=lambda m: str(m.get("visible_by") or "9999"))
        if _mr_wait:
            TM.append("<h2>Waiting for the first reading</h2>" + help_text("Tests written in advance with no reading yet; the next results fill them. Sorted by the date they become visible.")
                      + "<ul class='tests'>" + "".join(f"<li><b>{esc(m['name'])}</b> — breaks if {esc(m['breaks'])}; supports if {esc(m['supports'])}"
                                                      f" <span class='due'>· visible by {esc(m['visible_by'] or '—')}</span></li>" for m in _mr_wait) + "</ul>")
        mr = _mr_act
    if mr:
        TM.append("<h2>Thesis-break tests</h2>" + help_text("Break signal = the test is due and failed (confirm at the earnings review). Watch = early warning. "
                  "Not comparable = the reading is a different period than the test. <a href='../monitors.html'>How statuses work</a>.")
                  + "<table class='sort'><thead><tr><th>Status</th><th>Test</th><th>Breaks if</th><th>Supports if</th><th class='n'>Latest</th><th>Period</th><th>Due</th><th>Why</th></tr></thead><tbody>"
                  + "".join(f"<tr><td class='{STATUS_CLS[m['status']]}'><b>{esc(m['label'])}</b></td><td>{esc(m['name'])}</td>"
                            f"<td class='small'>{esc(m['breaks'])}</td><td class='small'>{esc(m['supports'])}</td><td class='n'>{esc(m['last'] if m['last'] is not None else '—')}</td>"
                            f"<td class='small'>{esc(m['last_period'])}</td><td class='small'>{esc(m['visible_by'])}</td><td class='small mut'>{esc(m['reason'])}</td></tr>" for m in mr) + "</tbody></table>")
    th = cd / "thesis.md"
    if th.exists():
        txt = re.sub(r"### 2026-01-01\n(- \*\*[^\n]*:\*\*\s*\n)+", "", th.read_text())
        if re.search(r"^##+ 20\d\d", txt, re.M):
            TM.append("<h2>Thesis log</h2>" + help_text("Dated entries, newest decisions at each review.") + f"<div class='md'>{md_to_html(_research_text(txt))}</div>")
    cl = cd / "changelog.md"
    if cl.exists():
        TM.append("<details class='adv' id='changelog'><summary>Change log between runs (new facts · price moves · corrections · changed / unchanged assumptions)</summary>"
                  f"<div class='md'>{md_to_html(_research_text(cl.read_text()[-20000:]))}</div></details>")
    if TM:
        tabs.append(("thesis", "Thesis & monitors", "".join(TM)))

    # ---------------------------------------------------------------- Research (one tab, sub-sections)
    R = []
    _RT = _research_tab(cd)
    for fn, label, expl in (() if _RT else (("research.md", "Analyst research", "Business model, latest results, market size, growth drivers, management, risks."),
                            ("bullcase.md", "Bull case", "The strongest evidence-based case for the stock, and an audit of the model for excess conservatism."),
                            ("redteam.md", "Red team (bear case)", "The strongest evidence-based case against, and an audit of the model for optimism."))):
        p = cd / fn
        if p.exists():
            R.append(f"<details class='adv'{' open' if fn == 'research.md' else ''}><summary>{label} <span class='small mut'>— {expl}</span></summary><div class='md'>{md_to_html(_research_text(p.read_text()))}</div></details>")
    if _RT:
        R.append(_RT)
    rul = [] if _RT else sorted(cd.glob("rulings_*.md"))
    if rul:
        R.append("<details class='adv'><summary>Rulings <span class='small mut'>— how disagreements between red team, bull case and model were settled</span></summary>"
                 + "".join(f"<div class='md'>{md_to_html(_research_text(p.read_text()))}</div>" for p in rul[::-1]) + "</details>")
    if R:      # in the Reader edition too (2026-12-16, You): research text with local file paths masked
        tabs.append(("research", "Research", "".join(R)))

    # ---------------------------------------------------------------- Files
    F = []
    for rd in (sorted((cd / "runs").glob("*"), reverse=True)[:10] if (cd / "runs").exists() and not READER else []):
        if (rd / "report.md").exists():
            name = f"{t}_{rd.name}.html"
            (out / "c" / "runs").mkdir(parents=True, exist_ok=True)
            (out / "c" / "runs" / name).write_text(page(f"{t} {rd.name}", f"<div class='md'>{md_to_html((rd / 'report.md').read_text())}</div>", "", 2))
            xl = rd / "model.xlsx"
            kind = "outcome tree" if ("_outcomes" in rd.name or "_speculative" in rd.name) else ("your model (unified)" if "_unified" in rd.name else "engine")
            F.append(f"<tr><td>{esc(rd.name)}</td><td class='small'>{kind}</td><td><a href='runs/{name}'>report</a></td><td>{xlsx_link(xl, out, t, rd.name) if xl.exists() else ''}</td></tr>")
    if F:
        if not READER:
            tabs.append(("files", "Runs & files", help_text("Every model run is kept in a dated folder (never overwritten). The Excel file has live formulas.")
                     + "<table><thead><tr><th>Run</th><th>Model</th><th>Report</th><th>Excel</th></tr></thead><tbody>" + "".join(F) + "</tbody></table>"
                     f"<p class='small mut'>Folder: <code>{esc(cd)}</code> {copy_path_btn(cd)}</p>"))

    sub = " · ".join(x for x in (esc(r.get("sector")), esc(r.get("country")), esc((r.get("driver") or "").replace("_", " "))) if x)
    sg = r.get("sleeve_sug") or {}
    from .pricehist import series as _pser
    ps = _pser(t)
    last = ps[-1][1] if ps else v.get("price")
    prev = ps[-2][1] if ps and len(ps) > 1 else None
    chg = (last / prev - 1) if (last and prev) else None
    pdate = ps[-1][0] if ps else ((u or {}).get("market") or {}).get("price_date")
    exch = {"US": "US", "SE": "Nasdaq Stockholm", "CA": "TSX / TSXV", "UK": "London", "EU": "Euronext"}.get(r.get("listing") or "", r.get("listing") or "")
    hdr = (f"<div class='chead'><div class='cname'><h1>{esc(r.get('name'))}</h1>"
           f"<div class='small mut'>{esc(exch)} · <b>{esc(t)}</b> · {esc(r.get('country'))} · {esc(r.get('sector'))}</div></div>"
           f"<div class='cprice'><div class='px'>{nm(last, 2)} <span class='small mut'>{esc(v.get('ccy') or '')}</span></div>"
           + (f"<div class='{'g' if chg >= 0 else 'b'} small'><b>{'+' if chg >= 0 else ''}{chg * 100:.2f}%</b> <span class='mut'>last close {esc(pdate)}</span></div>" if chg is not None
              else f"<div class='small mut'>{esc(pdate)}</div>")
           + "</div></div>"
           f"<div class='chips small' style='margin:8px 0 2px'><span class='pill {esc(r.get('sleeve'))}'>{esc(r.get('sleeve'))}</span>"
           f"{'<span class=pill>' + pc(r.get('weight')) + ' of portfolio</span>' if r['held'] else ('' if r.get('sleeve') == 'watchlist' else '<span class=pill>watchlist</span>')}"
           f"<span class='pill'>Q {nm(v.get('q'), 0)}</span><span class='pill {esc(v.get('conf'))}'>confidence {esc(v.get('conf') or '—')}</span>"
           + (f"<span class='pill' title='{esc('; '.join(sg.get('reasons', [])))}'>rule suggests {esc(sg.get('suggested'))}</span>" if sg.get("mismatch") else "")
           + (f"<span class='pill'>near core</span>" if sg.get("near_core") and r.get("sleeve") == "satellite" else "")
           + "</div>")
    hdr = (actions_menu(r) if not READER else "") + hdr
    tb = "".join(f"<button data-t='{k}' onclick=\"tab('{k}',this)\" class='{'on' if i == 0 else ''}'>{lab}</button>" for i, (k, lab, _) in enumerate(tabs))
    tc = "".join(f"<div class='tab {'on' if i == 0 else ''}' id='{k}'>{c}</div>" for i, (k, _, c) in enumerate(tabs))
    hdr += "<div id='pxBadge' class='small w' style='display:none;margin:4px 0 8px'></div>"
    return page(f"{t} · {r.get('name')}", f"{hdr}<div class='tabwrap'><div class='tabs'>{tb}</div>{tc}</div>", "", 1)


def price_chart_block(t: str, r: dict, v: dict, u: dict | None) -> str:
    from .pricehist import series
    ps = series(t)
    if not ps or len(ps) < 5:
        return ""
    bz = ((u or {}).get("buyzone") or {}).get("price_for_15pct")
    val = v.get("value")
    data = {"s": ps, "bz": bz, "val": val, "ccy": v.get("ccy") or ""}
    rng = "".join(f"<button class='seg{' on' if k == '1Y' else ''}' data-r='{k}' onclick=\"pcRange('{k}',this)\">{k}</button>" for k in ("1M", "3M", "6M", "YTD", "1Y", "3Y", "5Y"))
    return (f"<div class='card pchart' style='margin:12px 0'><div class='segs' style='margin-bottom:6px'>{rng}<span class='sp'></span>"
            "<span class='small' id='pcChg'></span></div><svg id='pcSvg' viewBox='0 0 1000 260' preserveAspectRatio='none' style='width:100%;height:260px'></svg>"
            "<div class='small mut' id='pcLeg'></div></div>"
            f"<script>window.PC={json.dumps(data)};</script>")


def stats_grid(t, r, v, u, e, q, OT) -> str:
    """Fiscal-style 'Company statistics' grid built only from data the models already hold."""
    m = (u or {}).get("market") or {}
    bz = (u or {}).get("buyzone") or {}
    uy = load_yaml(company_dir(t) / "unified.yaml") or {}
    f = uy.get("facts") or {}
    rf = uy.get("roll_forward") or {}
    fv = lambda k: (f.get(k) or {}).get("value") if isinstance(f.get(k), dict) else f.get(k)  # noqa: E731
    eng = ((u or {}).get("three_way") or {}).get("expanse_engine") or {}
    cio5 = v.get("cio5") if v.get("has_cio") else None
    from .extras import monitor_rows
    from collections import Counter
    mc = Counter(x["status"] for x in monitor_rows(t, r))

    def blk(title, rows):
        rows = [(a, b) for a, b in rows if b not in (None, "", "—")]
        if not rows:
            return ""
        return (f"<div class='sblk'><div class='sbt'>{title}</div>"
                + "".join(f"<div class='srow'><span>{a}</span><b>{b}</b></div>" for a, b in rows) + "</div>")
    returns = [("Your model · 5y", pc(v.get("user5"))), ("Your model · long-run", pc(v.get("userLR"))),
               ("CIO view · 5y", pc(cio5) if cio5 is not None else "= yours"), ("Engine · 5y", pc(v.get("eng5"))),
               ("Engine · long-run", pc(eng.get("irr_long_run_eur"))), ("P(5y > 15%)", pc(v.get("p15"), 0))]
    if OT:
        returns = [("Outcome tree · 10y", pc(OT.get("cagr_10y_eur"))), ("Multibagger payoff", f"{nm(OT.get('multibagger_payoff'), 1)}x"),
                   ("P(loss > 50%)", pc(OT.get("p_loss_gt_50"), 0))] + returns
    valuation = [("Value / share", f"{nm(v.get('value'), 2)} {esc(v.get('ccy') or '')}"), ("Upside to value", pc(v.get("upside"), 0, True)),
                 ("Buy below (15%)", nm(bz.get("price_for_15pct"), 2)), ("Buy below (12%)", nm(bz.get("price_for_12pct"), 2)),
                 ("Engine value", nm(eng.get("value_today"), 2))]
    capital = [("Debt (m)", nm(fv("debt"), 0)), ("Cash (m)", nm(fv("cash"), 0)), ("Other claims (m)", nm(fv("other_claims"), 0)),
               ("Diluted shares (m)", nm(fv("shares"), 1)), ("WACC", pc(m.get("wacc"), 2)), ("Terminal growth", pc(m.get("terminal_growth"), 2))]
    br = rf.get("base_revenue") or {}
    by = rf.get("base_year")
    operating = [(f"Revenue {by}E (m)" if by else "Base revenue (m)", nm(br.get("value") if isinstance(br, dict) else br, 0)),
                 ("Starting margin", pc((rf.get("margin_y1") or {}).get("value")) if isinstance(rf.get("margin_y1"), dict) else None),
                 ("Model structure", (uy.get("main") or "") + (" · your sheet" if uy.get("main_source", "user") == "user" else " · Expanse-built") if uy else "engine")]
    prof = [("Sleeve", esc(r.get("sleeve"))), ("Weight", pc(r.get("weight")) if r["held"] else "watchlist"), ("Country", esc(r.get("country"))),
            ("Sector", esc(r.get("sector"))), ("Driver", esc((r.get("driver") or "").replace("_", " ")))]
    qual = []
    if q:
        qual.append(("Quality", f"{nm(v.get('q'), 0)}/100 · {esc(q.get('moat_trend'))} moat"))
        for fk in FACTORS:
            sc = ((q.get("factors") or {}).get(fk) or {}).get("score")
            if sc is not None:
                col = "var(--good)" if sc >= 4 else "var(--warn)" if sc >= 3 else "var(--bad)"
                qual.append((FACTOR_LABEL[fk], f"<span class='qmini'><i style='width:{sc / 5 * 100:.0f}%;background:{col}'></i></span> {sc}"))
    tests = [("Break signals", str(mc.get("break_signal", 0))), ("Watch", str(mc.get("watch", 0))), ("On track", str(mc.get("on_track", 0))),
             ("Not measured", str(mc.get("not_measured", 0)))] if mc else []
    return ("<div class='sgrid'>" + blk("Returns", returns) + blk("Valuation", valuation) + blk("Quality", qual)
            + blk("Profile", prof) + blk("Capital structure", capital) + blk("Operating base", operating) + blk("Thesis tests", tests) + "</div>")


def xlsx_link(xl: Path, out: Path, t: str, run: str, label: str = "model.xlsx", depth: int = 1) -> str:
    """Copy a workbook into the dashboard folder (ui/xlsx/...) and return a relative download link. Browsers block
    file:// links from an http:// page, so the workbook must live inside the served folder."""
    import shutil
    dst = out / "xlsx" / "runs" / f"{t}_{run}.xlsx"
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        if not dst.exists() or dst.stat().st_mtime < xl.stat().st_mtime:
            shutil.copy2(xl, dst)
    except Exception:  # noqa: BLE001
        return ""
    rel = "../" * depth + f"xlsx/runs/{dst.name}"
    return f"<a href='{rel}' download='{t}_{run}.xlsx'>{esc(label)}</a>"


def copy_path_btn(p: Path, label: str = "copy folder path") -> str:
    return f"<button class='small' onclick=\"cp({json.dumps(str(p))})\" title='{esc(p)}'>{label}</button> <span id='cpok' class='small mut'></span>"


def dcf_tab(t: str, u: dict | None, out: Path | None = None) -> str | None:
    """DCF model tab: three views × three cases, year-by-year, terminal value, EV→equity bridge, WACC, inputs."""
    try:
        from .dcf_tables import latest, unified_tables
        # always the current model: a stored run file can predate newer fields (e.g. the cash vectors behind the price box)
        D_ = unified_tables(t) if (company_dir(t) / "unified.yaml").exists() else latest(t)
    except Exception as e:  # noqa: BLE001
        return f"<div class='card'>DCF tables unavailable: {esc(e)}</div>"
    if not D_:
        return None
    ccy = ((u or {}).get("market") or {}).get("currency") or ""
    runs = sorted((company_dir(t) / "runs").glob("*_unified*")) if (company_dir(t) / "runs").exists() else []
    xl = next((r / "model.xlsx" for r in reversed(runs) if (r / "model.xlsx").exists()), None)
    meth = (u or {}).get("valuation_method")
    fin = meth in ("bank_distributable", "broker_owner_earnings", "holdco_de", "holdco_nav_compounding")
    if fin and "engine" in D_["views"]:
        D_["views"]["engine"]["label"] = "Engine (different method: " + str(D_["views"]["engine"].get("variant")) + ")"
    views = [(k, v["label"]) for k, v in D_["views"].items()]
    vb = "".join(f"<button class='seg{' on' if i == 0 else ''}' data-v='{k}' onclick=\"dcfView('{k}',this)\">{esc(lab)}</button>" for i, (k, lab) in enumerate(views))
    cb = "".join(f"<button class='seg{' on' if c == 'Base' else ''}' data-c='{c}' onclick=\"dcfCase('{c}',this)\">{c}</button>" for c in ("Conservative", "Base", "Optimistic"))
    band = (((u or {}).get("equity") or {}).get("band") or {}) if fin else {}
    btab = ""
    if band:
        lab = {"conservative": "Conservative case", "optimistic": "Optimistic case", "cost_of_equity_plus_1pt": "Cost of equity +1 pt",
               "no_de_rating": "No de-rating (exit at today's discount)", "no_structural_discount": "No structural discount",
               "beta_1_with_discount": "Beta 1.0 with the structural discount", "assumed_discount_0pct": "Assumed discount 0% (value at NAV)",
                   "assumed_discount_15pct": "Assumed discount 15%"}
        rws = "".join(f"<tr><td>{esc(lab.get(k, k))}</td><td class='n'>{nm(x.get('value_ps'), 2)}</td>{td_ret(x.get('cagr_5y_eur'))}</tr>"
                      for k, x in band.items() if isinstance(x, dict) and "value_ps" in x)
        btab = ("<div class='card small'><b>Assumption band (inside the one decision model)</b><table class='small'><thead><tr><th>Variant</th>"
                "<th class='n'>Value / share</th><th class='n'>5y / yr</th></tr></thead><tbody>" + rws + "</tbody></table>"
                + (f"<div class='mut'>{esc(band['value_note'])}.</div>" if band.get("value_note") else "")
                + (f"<div class='mut'>{esc(band['de_rating_note'])}.</div>" if band.get("de_rating_note") else "")
                + (f"<div class='mut'>{esc(band['capital_schedule']['note'])}.</div>" if band.get("capital_schedule") else "") + "</div>")
    intro = ("One decision model fitted to the business (" + esc(meth or "") + "), year by year, with an assumption band. The <b>Engine</b> is a "
             "different-method cross-check: its gap is method vs method. Amounts in millions of the reporting currency; value per share in the price currency."
             if fin else
             "The full model behind each view, year by year. <b>Your model</b> = your Google-sheet DCF with today's facts (price, shares, debt, cash, "
             "actual 2026 base, latest reported starting margin). <b>CIO view</b> = the same with every proposal applied (changed cells highlighted). "
             "<b>Engine</b> = the independent Expanse model. Amounts in millions of the reporting currency; value per share in the price currency.")
    return (help_text(intro) + btab
            + f"<div class='segs'>{vb}<span class='sp'></span>{cb}</div><div id='dcfBody'></div>"
            + ((f"<p class='small'>Excel with live formulas (your model, cross-check, CIO view, engine values): {xlsx_link(xl, out, t, xl.parent.name) if out else ''} "
                f"<span class='mut'>({esc(xl.parent.name)})</span> {copy_path_btn(xl, 'copy file path')}</p>" if xl else "") if not READER else
               (f"<p class='small'><a href='../{READER_XLSX}/{esc(t)}_model.xlsx' download>Download the Excel model</a> (live formulas: your model and the CIO view)</p>"
                if xl else ""))
            + f"<script>window.DCF={json.dumps(D_, default=str)};window.DCF_CCY={json.dumps(ccy)};window.DCF_T={json.dumps(t)};</script>")


def md_inline(x: str | None) -> str:
    s_ = esc(x or "")
    s_ = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s_)
    return re.sub(r"`(.+?)`", r"<code>\1</code>", s_)


def _next_period() -> str:
    d = dt.date.today()
    q = (d.month - 1) // 3          # last completed quarter
    return f"Q{q}-{d.year}" if q else f"Q4-{d.year - 1}"


def actions_menu(r: dict) -> str:
    t = r["ticker"]
    j = lambda a, extra="": f"act('{a}',{{ticker:'{t}'{extra}}})"  # noqa: E731
    opt = r.get("sleeve") == "speculative"
    note = f",note:document.getElementById('note_{t}').value"

    def item(a, js, lab=None):
        d = ACTIONS[a]
        return (f"<button onclick=\"{js}\"><b>{esc(lab or d['label'])}</b> <span class='mut'>· {esc(d['time'])}</span>"
                f"<div class='small mut' style='white-space:normal'>{esc(d['does'].split('. ')[0].rstrip('.'))}.</div></button>")
    cmds = [ACTIONS[a]["cli"].replace("TICKER", t).replace("Q3-2026", _next_period()) for a in ("refresh", "engine_run", "agent_earnings", "agent_dcf", "agent_rerun", "agent_dd")]
    copy = "".join(f"<button onclick=\"copyCmd(this.dataset.c)\" data-c='{esc(c)}' title='copy'><code class='small'>{esc(c)}</code></button>" for c in cmds)
    return (f"<div style='float:right' class='actions'><button onclick='menu(this)' title='Refresh this company or start a research job'>Update ▾</button><div class='menu' style='min-width:380px'>"
            f"<div class='srvonly'><div class='h'>Quick updates (seconds, no agent)</div>"
            + item("refresh", j("refresh"), "Refresh price + model" + (" + outcome tree" if opt else ""))
            + item("engine_run", j("engine_run"))
            + item("news_some", j("news_some"), "Refresh news for this name")
            + "<div class='h'>Research jobs (OpenCode agents · minutes · asks to confirm · one at a time)</div>"
            f"<input id='note_{esc(t)}' placeholder='optional note for the agent (e.g. what changed)'>"
            f"<div style='display:flex;gap:4px;align-items:center'><input id='per_{esc(t)}' value='{_next_period()}' style='width:90px' title='quarter, e.g. Q3-2026'>"
            f"<div style='flex:1'>{item('agent_earnings', j('agent_earnings', f',period:document.getElementById(' + chr(39) + 'per_' + t + chr(39) + ').value' + note))}</div></div>"
            + item("agent_dcf", j("agent_dcf", note)) + item("agent_rerun", j("agent_rerun", note)) + item("agent_dd", j("agent_dd", note))
            + ("" if r["held"] else item("agent_fit", j("agent_fit", note)))
            + f"<div class='small' style='margin:6px 4px'><a href='../guide.html#actions'>What each job does →</a></div></div>"
            f"<div class='nosrv small mut' style='margin:4px'>Buttons are off: the dashboard server is not running (<code>uv run expanse ui --install-service</code> keeps it always on). Terminal commands:</div>"
            f"<details><summary class='small'>Copy a terminal command</summary>{copy}</details></div></div>")


def _permodel(s: dict) -> str:
    return "; ".join(f"{x.get('model')}/{x.get('source')} {nm(x.get('value_ps'))}" for x in s.get("per_model", []))


def paths_html(t: str, u: dict) -> str:
    """Growth and margin (or RR and ROIC) paths of the main model's Base case: the user (rolled), CIO view, plus the Expanse
    engine's base drivers where available."""
    try:
        import numpy as np

        from .unified import build_models, load_unified
        uy = load_unified(t)
        _, _, main, _ = build_models(t, uy)
        if not hasattr(main, "paths"):          # equity / NAV models: their year-by-year drivers are in the DCF model tab
            return ""
        z = np.array([0.0])
        A0, B0 = main.paths(z, z)
        props = [c for c in (uy.get("contrast") or []) if c.get("proposed") and c.get("cio") is not False]
        A1 = B1 = None
        if props:
            _, _, mc, _ = build_models(t, uy, [o for c in props for o in (c.get("apply") or [])])
            if getattr(mc, "layout", None) == "sotp":       # two-part model: plot the operating (commerce) part
                mc = next(m for _, m in mc.parts if m.layout == main.layout)
            A1, B1 = mc.paths(z, z)
        yrs = [main.base_year + i for i in range(1, main.N + 1)]
        labA, labB = ("Revenue growth", "Operating margin") if main.layout == "standard" else ("Reinvestment rate", "ROIC")
        sA = [("the user (rolled, + overrides)", list(A0[0]), "var(--user)")]
        sB = [("the user (rolled, + overrides)", list(B0[0]), "var(--user)")]
        if A1 is not None:
            sA.append(("CIO view", list(A1[0]), "var(--cio)"))
            sB.append(("CIO view", list(B1[0]), "var(--cio)"))
        if main.layout == "standard":
            try:
                from .dcf import resolve_drivers
                from .io import load_assumptions
                a = load_assumptions(t)
                dr = resolve_drivers(a, "base")
                g = list(np.asarray(dr.organic_growth + dr.acquired_growth, float)) + [None] * (main.N - 15)
                mm = list(np.asarray(dr.ebit_margin + dr.amort, float)) + [None] * (main.N - 15)
                sA.append(("Expanse engine base", g[:main.N], "var(--eng)"))
                sB.append(("Expanse engine base (EBIT+amort.)", mm[:main.N], "var(--eng)"))
            except Exception:  # noqa: BLE001
                pass
        return ("<h3>Base-case paths</h3><div class='grid g2'>" + f"<div class='card'>{svg_lines(sA, yrs, title=labA)}</div>"
                + f"<div class='card'>{svg_lines(sB, yrs, title=labB)}</div></div>")
    except Exception as ex:  # noqa: BLE001
        return f"<p class='small mut'>paths unavailable: {esc(ex)}</p>"


# ------------------------------------------------------------------ build

def build(open_browser: bool = False) -> Path:
    from . import dcf_tables as _DT
    _DT._UT_CACHE = {}          # cache unified tables for this rebuild only (inputs cannot change mid-build)
    try:
        return _build(open_browser)
    finally:
        _DT._UT_CACHE = None


def _build(open_browser: bool = False) -> Path:
    out = root() / "ui"
    out.mkdir(exist_ok=True)
    (out / "assets").mkdir(exist_ok=True)
    (out / "c").mkdir(exist_ok=True)
    (out / "assets" / "app.css").write_text(CSS)
    (out / "assets" / "app.js").write_text(examples(display(JS)))
    D = collect()
    (out / "assets" / "search.js").write_text(display(search_js(D)))
    (out / "index.html").write_text(build_index(D))
    (out / "watchlist.html").write_text(build_watchlist(D))
    (out / "speculative.html").write_text(build_speculative(D))
    (out / "guide.html").write_text(build_guide(D))
    (out / "framework.html").write_text(build_framework(D))
    try:
        (out / "corner.html").write_text(build_corner_page(D, out))
    except Exception as ex:  # noqa: BLE001
        (out / "corner.html").write_text(page("Portfolio Corner", f"<div class='card'>Corner page failed: {esc(ex)}</div>", "corner.html"))
    (out / "news.html").write_text(build_news(D))
    (out / "models.html").write_text(build_models(D))
    (out / "holdings.html").write_text(build_holdings_editor(D))
    for name, fn in (("monitors.html", build_monitors), ("changes.html", build_changes), ("stress.html", build_stress)):
        try:
            (out / name).write_text(fn(D))
        except Exception as ex:  # noqa: BLE001
            (out / name).write_text(page(name, f"<div class='card'>page failed: {esc(ex)}</div>", name))
    (out / "quality.html").write_text(build_quality(D))
    (out / "decisions.html").write_text(build_decisions(D))
    (out / "freshness.html").write_text(build_freshness(D))
    (out / "dd.html").write_text(build_dd(D))
    for name, fn in (("fit", build_fit), ("builds", build_builds), ("perf", build_perf)):
        try:
            (out / f"{name}.html").write_text(fn(D))
        except Exception as ex:  # noqa: BLE001
            (out / f"{name}.html").write_text(page(name.title(), f"<div class='card'>{esc(name)} unavailable: {esc(ex)}</div>", f"{name}.html"))
    (out / "reports.html").write_text(build_reports(D, out))
    for r in D["rows"]:
        if company_dir(r["ticker"]).exists():
            (out / "c" / f"{r['ticker']}.html").write_text(company_page(r, out))
    try:
        from . import pwa
        top = ["./"] + [h for _, items in NAV_GROUPS for h, _n, _i in items] + ["assets/app.css", "assets/app.js", "assets/search.js"]
        pwa.write(out, reader=False, precache=top)
    except Exception:  # noqa: BLE001  (home-screen app files are optional; the dashboard works without them)
        pass
    if open_browser:
        import webbrowser
        webbrowser.open((out / "index.html").as_uri())
    return out / "index.html"


def search_js(D: dict) -> str:
    """Global search index (holdings + watchlist + pages) and the dropdown logic."""
    return "window.EF_IDX=" + json.dumps(search_index(D)) + ";" + SEARCH_LOGIC


def search_index(D: dict) -> list[dict]:
    """Search entries (tickers, weights, 5y). The Navigator Edition embeds them inside each encrypted page, never in a public file."""
    idx = [{"t": r["ticker"], "n": r.get("name") or "", "s": r.get("sleeve") or "", "h": bool(r["held"]),
            "w": r.get("weight"), "d5": (r["views"] or {}).get("user5"), "u": f"c/{r['ticker']}.html"}
           for r in D["rows"] if company_dir(r["ticker"]).exists()]
    idx += [{"t": r["ticker"], "n": (r.get("name") or "") + " (watchlist, no DD yet)", "s": "", "h": False, "w": None, "d5": None,
             "u": "watchlist.html"} for r in D["rows"] if not r["held"] and not r.get("researched") and not READER]
    idx += [{"t": n, "n": "page", "s": "", "h": None, "u": h} for _, items in NAV_GROUPS for h, n, _i in items]
    return idx


SEARCH_LOGIC = r"""
let GSEL=0;
function gsSearch(q){const box=document.getElementById('gres');if(!box)return;q=(q||'').trim().toLowerCase();
 if(!q){box.classList.remove('on');box.innerHTML='';return}
 const P=window.EF_PRE||'';const hits=EF_IDX.map(x=>{const t=x.t.toLowerCase(),n=x.n.toLowerCase();let sc=t===q?0:t.startsWith(q)?1:n.startsWith(q)?2:(t.includes(q)||n.includes(q))?3:9;return [sc,x]}).filter(z=>z[0]<9).sort((a,b)=>a[0]-b[0]).slice(0,9);
 GSEL=0;box.innerHTML=hits.length?hits.map((z,i)=>{const x=z[1];const pc=v=>v==null?'':(v*100).toFixed(1)+'%';
  return `<a href="${P}${x.u}" class="${i===0?'sel':''}"><span class="tk">${x.t}</span><span class="nm">${x.h===null?'Page':x.n}</span>`+
   (x.h===null?'':`<span class="pill ${x.s}">${x.s}</span><span class="small mut">${x.h?pc(x.w)+' held':'watchlist'}</span><span class="small">${x.d5!=null?pc(x.d5)+' 5y':''}</span>`)+'</a>'}).join(''):'<div class="small mut" style="padding:10px">No match</div>';
 box.classList.add('on')}
function gsKey(e){const box=document.getElementById('gres');const as=[...box.querySelectorAll('a')];if(e.key==='Escape'){box.classList.remove('on');e.target.blur();return}
 if(!as.length)return;if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();GSEL=(GSEL+(e.key==='ArrowDown'?1:-1)+as.length)%as.length;as.forEach((a,i)=>a.classList.toggle('sel',i===GSEL))}
 if(e.key==='Enter'){e.preventDefault();location.href=as[GSEL].href}}
document.addEventListener('click',e=>{const g=document.querySelector('.gsearch');const b=document.getElementById('gres');if(g&&b&&!g.contains(e.target))b.classList.remove('on')});
"""


def rebuild_quietly():
    """Called after engine commands; never fails the calling command."""
    try:
        build(False)
    except Exception:  # noqa: BLE001
        pass
