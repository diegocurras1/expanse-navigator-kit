"""Section pages rebuilt from the Muse briefs (2026-12-22, Parts B–F): Speculative, Watchlist, Performance, DCF models,
Reference builds. Shared by the local dashboard, the private online copy and the Navigator Edition (ui.READER).

Rules kept on every page:
- one dominant as-of date; colour marks exceptions only;
- the decision number is the decision blend (blend.py, the user 2026-12-22) with the three views beside it;
- speculative names are judged on the scenario model (playbook), never a DCF headline;
- the Navigator never shows the owner's trading rules (add test, steps, drawdown, sizing, funding, sold names).
Numbers come from the engine runs; nothing here computes a valuation.
"""
from __future__ import annotations

import datetime as dt
import json
import math

from .io import company_dir, root

CSS = """
/* section pages (Muse briefs B–F, 2026-12-22) */
.phead{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap;margin:0 0 12px}
.phead h1{margin:0}.phead .meta{color:var(--mut);font-size:12px;margin-top:3px}
.stance{border:1px solid var(--line);border-left:3px solid var(--acc);background:var(--panel);border-radius:10px;padding:9px 12px;max-width:620px;font-size:13px;line-height:1.45}
.kstrip{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:0 0 12px}
.kstrip .card{margin:0}.kstrip .l{font-size:10.5px;letter-spacing:.1em;text-transform:uppercase;color:var(--mut)}
.kstrip .v{font-size:24px;font-weight:740;letter-spacing:-.4px;margin:2px 0;font-variant-numeric:tabular-nums}.kstrip .s{font-size:12px;color:var(--mut)}
.x-g{color:var(--good)}.x-w{color:var(--warn)}.x-b{color:var(--bad)}
.sgrid2{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:0 0 12px}
.ctrls{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:0 0 10px}
.ctrls input,.ctrls select{background:var(--panel2);border:1px solid var(--line);color:var(--fg);border-radius:8px;padding:6px 9px;font:inherit;min-height:34px}
.ctrls .cnt{margin-left:auto;color:var(--mut);font-size:12px}
.tl{list-style:none;margin:0;padding:0}.tl li{display:grid;grid-template-columns:96px 14px 1fr auto;gap:10px;padding:8px 0;border-bottom:1px solid var(--line);align-items:start}
.tl time{color:var(--mut);font-variant-numeric:tabular-nums}.tl .d{width:9px;height:9px;border-radius:50%;background:var(--mut);margin-top:5px}
.tl .d.w{background:var(--warn)}.tl .d.b{background:var(--bad)}.tl .d.g{background:var(--good)}.tl p{margin:2px 0 0;color:var(--mut);font-size:12px}
.rbar{display:grid;grid-template-columns:62px 1fr 92px;gap:10px;align-items:center;padding:5px 0}
.rbar .tr{position:relative;height:12px;background:var(--panel2);border-radius:4px}
.rbar .tr i{position:absolute;top:2px;height:8px;border-radius:3px;background:var(--acc)}
.rbar .tr em{position:absolute;top:-2px;width:2px;height:16px;background:var(--fg);opacity:.7}
.rbar .tr u{position:absolute;top:4px;width:8px;height:8px;margin-left:-4px;border-radius:50%;border:2px solid var(--cio);background:var(--panel)}
.dv{position:relative;height:14px;min-width:120px}.dv::before{content:'';position:absolute;left:50%;top:0;bottom:0;width:1px;background:var(--line)}
.dv i{position:absolute;top:3px;height:8px;border-radius:2px}.dv i.p{left:50%;background:var(--good)}.dv i.n{right:50%;background:var(--bad)}
.dv i.add{left:50%;background:var(--acc)}.dv i.trim{right:50%;background:var(--warn)}
.dv i.cap{background:repeating-linear-gradient(45deg,var(--good) 0 5px,color-mix(in srgb,var(--good) 45%,transparent) 5px 10px)}
.scard{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin:0 0 12px;scroll-margin-top:16px}
.scard.flash{outline:2px solid var(--acc)}
.scard .sh{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;align-items:baseline}
.scard .sh .tk{font-size:18px;font-weight:760}.scard .sh .nm{color:var(--mut)}
.smet{display:grid;grid-template-columns:repeat(5,1fr);gap:8px;margin:10px 0}
.smet div{background:var(--panel2);border:1px solid var(--line);border-radius:9px;padding:8px}.smet span{display:block;color:var(--mut);font-size:10.5px;text-transform:uppercase;letter-spacing:.05em}
.smet b{font-size:16px}.smet small{display:block;color:var(--mut);font-size:11px}
.odds{position:relative;height:10px;background:var(--panel2);border-radius:99px;margin:6px 0 2px}.odds i{position:absolute;left:0;top:0;bottom:0;border-radius:99px;background:var(--acc)}
.odds em{position:absolute;top:-3px;width:2px;height:16px;background:var(--fg)}
.scen{display:grid;grid-template-columns:1fr 70px 90px;gap:4px 12px;padding:7px 0;border-bottom:1px solid var(--line);font-size:12.5px}
.scen .sd{color:var(--mut);grid-column:1/-1}.scen .sb{grid-column:1/-1;height:4px;background:var(--panel2);border-radius:99px}.scen .sb i{display:block;height:100%;border-radius:99px;background:var(--acc)}
.chipx{display:inline-block;border:1px solid var(--line);border-radius:99px;padding:2px 9px;margin:2px;font-size:12px;color:var(--mut);background:var(--panel2)}
.chipx.g{color:var(--good);border-color:color-mix(in srgb,var(--good) 45%,transparent)}.chipx.w{color:var(--warn);border-color:color-mix(in srgb,var(--warn) 45%,transparent)}
.chipx.b{color:var(--bad);border-color:color-mix(in srgb,var(--bad) 45%,transparent)}
.gban{background:color-mix(in srgb,var(--bad) 14%,transparent);border:1px solid color-mix(in srgb,var(--bad) 50%,transparent);color:var(--bad);border-radius:8px;padding:6px 9px;font-weight:650;font-size:12.5px}
.wbar{position:relative;height:8px;border-radius:99px;background:var(--panel2);margin:8px 0 2px}
.wbar em{position:absolute;top:-4px;width:2px;height:16px;background:var(--fg);opacity:.8}
.wbar i{position:absolute;top:-3px;width:14px;height:14px;margin-left:-7px;border-radius:50%;background:var(--mut);border:2px solid var(--panel)}
.wbar i.in{background:var(--good)}.wbar i.near{background:var(--warn)}
.wscale{display:flex;justify-content:space-between;font-size:10px;color:var(--mut)}
.wgrid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:6px 0 14px}
.wc{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 13px;display:flex;flex-direction:column;gap:5px}
.wc.buy{border-color:color-mix(in srgb,var(--good) 55%,var(--line))}
.wc .ch{display:flex;justify-content:space-between;gap:8px}.wc .ch a{font-weight:740;font-size:15px}.wc .big{font-size:22px;font-weight:740}
.bcards{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:0 0 12px}
.bcard{cursor:pointer;text-align:left;font:inherit;color:inherit;background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.bcard.sel{border-color:var(--acc);box-shadow:inset 0 0 0 1px var(--acc)}
.kvr{display:flex;justify-content:space-between;padding:3px 0;border-top:1px solid var(--line);font-size:12.5px}.kvr b{font-weight:650}
.dl{display:inline-block;border:1px solid var(--line);border-radius:7px;padding:2px 8px;font-weight:650;white-space:nowrap}
table.mt td,table.mt th{white-space:nowrap}table.mt td.sticky,table.mt th.sticky{position:sticky;left:0;background:var(--panel);z-index:1}
table.mt td.sticky2,table.mt th.sticky2{position:sticky;left:var(--stk,120px);background:var(--panel);z-index:1}
table.mt tr.det td{white-space:normal;background:var(--panel2)}
.mgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px}.mbox{border:1px solid var(--line);border-radius:10px;padding:9px;font-size:12.5px}
.ptab{display:flex;gap:6px;flex-wrap:wrap}.ptab button{background:var(--panel2);border:1px solid var(--line);color:var(--mut);border-radius:8px;padding:6px 14px;cursor:pointer;font:inherit;font-weight:650;min-height:34px}
.ptab button.on{color:var(--fg);border-color:var(--acc)}
table.pt tr{cursor:pointer}table.pt tr.sel td{background:var(--panel2);font-weight:650}table.pt tr.bt td{opacity:.78}
.recon{display:flex;flex-wrap:wrap;gap:8px;align-items:center}.recon .chipx b{color:var(--fg)}
@media(max-width:1000px){.kstrip{grid-template-columns:1fr 1fr}.sgrid2,.bcards{grid-template-columns:1fr}.wgrid{grid-template-columns:1fr 1fr}.smet{grid-template-columns:1fr 1fr}}
@media(max-width:700px){.wgrid{grid-template-columns:1fr}.tl li{grid-template-columns:78px 10px 1fr}.tl li>:nth-child(4){grid-column:3}
 table.pt td,table.pt th{padding:6px 3px;font-size:11.5px}.rbar{grid-template-columns:50px 1fr 80px}}
"""

JS = r"""
/* section pages (2026-12-22) */
function spJump(t){const c=document.getElementById('sc-'+t);if(!c)return;const b=document.querySelector(`.ptab button[data-t="${t}"]`);if(b)spTab(t,b);
 c.scrollIntoView({behavior:'smooth',block:'start'});c.classList.add('flash');setTimeout(()=>c.classList.remove('flash'),1200)}
function spTab(t,btn){document.querySelectorAll('#spTabs button').forEach(x=>x.classList.toggle('on',x===btn));
 document.querySelectorAll('.scard[data-t]').forEach(c=>c.style.display=(t==='all'||c.dataset.t===t)?'':'none')}
function wlApply(){const q=(document.getElementById('wlQ')||{}).value||'';const g=(document.getElementById('wlG')||{}).value||'';const s=(document.getElementById('wlS')||{}).value||'';
 const ql=q.toLowerCase();let shown=0;
 document.querySelectorAll('.wgroup').forEach(sec=>{const grid=sec.querySelector('.wgrid');if(!grid)return;const cards=[...grid.querySelectorAll('.wc')];
  if(s){cards.sort((a,b)=>{const k={ret:x=>-(+x.dataset.r||-9),q:x=>-(+x.dataset.q||0),gap:x=>(+x.dataset.gap||99)}[s];return k(a)-k(b)});cards.forEach(c=>grid.appendChild(c))}
  let n=0;cards.forEach(c=>{const ok=(!ql||c.dataset.s.includes(ql))&&(!g||sec.dataset.g===g);c.style.display=ok?'':'none';if(ok)n++});
  sec.style.display=n?'':'none';shown+=n});
 const c=document.getElementById('wlCnt');if(c)c.textContent=shown+' shown'}
function mtApply(){const q=((document.getElementById('mtQ')||{}).value||'').toLowerCase();const f=window.MTF||'all';const s=(document.getElementById('mtS')||{}).value||'r';
 const tb=document.querySelector('#mt tbody');if(!tb)return;const rows=[...tb.querySelectorAll('tr.mr')];
 const key={r:x=>-(x.dataset.r===''?-99:+x.dataset.r),sp:x=>-(+x.dataset.sp||0),w:x=>-(+x.dataset.w||0),q:x=>-(+x.dataset.q||0),t:x=>x.dataset.t}[s];
 rows.sort((a,b)=>{const A=key(a),B=key(b);return typeof A==='string'?A.localeCompare(B):A-B});
 document.querySelectorAll('#mt tr.det').forEach(x=>x.remove());rows.forEach(r=>tb.appendChild(r));let n=0;
 rows.forEach(r=>{const ok=(!q||r.dataset.s.includes(q))&&(f==='all'||(f==='wide'?r.dataset.wide==='1':f==='spec'?r.dataset.spec==='1':r.dataset.k===f));r.style.display=ok?'':'none';if(ok)n++});
 const c=document.getElementById('mtCnt');if(c)c.textContent=n+' of '+rows.length}
function mtFilter(f,btn){window.MTF=f;document.querySelectorAll('#mtF button').forEach(x=>x.classList.toggle('on',x===btn));mtApply()}
function mtRow(tr){const n=tr.nextElementSibling;if(n&&n.classList.contains('det')){n.remove();return}document.querySelectorAll('#mt tr.det').forEach(x=>x.remove());
 const t=document.getElementById('mtd-'+tr.dataset.t);if(!t)return;const d=document.createElement('tr');d.className='det';d.innerHTML='<td colspan="11">'+t.innerHTML+'</td>';tr.after(d)}
function pfSel(k){if(!window.PF)return;window.PFK=k;const P=window.PF,w=P.windows[k];if(!w)return;
 document.querySelectorAll('#pfSeg button').forEach(b=>b.classList.toggle('on',b.dataset.k===k));
 document.querySelectorAll('#pfT tbody tr').forEach(r=>r.classList.toggle('sel',r.dataset.k===k));
 const ann=w.years>1.5,f=v=>v==null?'—':((v>0?'+':'')+(v*100).toFixed(1)+'%'),pp=v=>v==null?'—':((v>0?'+':'')+(v*100).toFixed(1)+'pp');
 const P0=ann?w.portfolio_ann:w.portfolio,S=ann?w.sp_ann:w.sp,N=ann?w.nq_ann:w.nq,u=ann?' a year':'';
 const st=Math.max(S,N),sn=S>=N?'S&P 500':'Nasdaq-100',c=v=>v>=0?'x-g':'x-b';
 const K=[['Portfolio · '+w.label,f(P0)+u,'',w.note||('prices to '+P.as_of_prices)],['vs S&P 500 (total return)',pp(P0-S),c(P0-S),'S&P 500 '+f(S)+u],
  ['vs Nasdaq-100 (total return)',pp(P0-N),c(P0-N),'Nasdaq-100 '+f(N)+u],['Margin over the stronger index',pp(P0-st),c(P0-st),'vs '+sn]];
 document.getElementById('pfK').innerHTML=K.map(x=>`<div class="card"><div class="l">${x[0]}</div><div class="v ${x[2]}">${x[1]}</div><div class="s">${x[3]}</div></div>`).join('');
 pfCurve(k);pfContrib(k)}
function pfCurve(k){const P=window.PF,el=document.getElementById('pfC');if(!el)return;const s=P.series;if(!s||!s.dates||!s.dates.length){el.innerHTML='<div class="mut">No daily series in perf.json yet: run <i>Update performance</i>.</div>';return}
 const w=P.windows[k],i0=Math.max(0,s.dates.findIndex(d=>d>=w.start)),D=s.dates.slice(i0);const L=[['Portfolio',s.portfolio,'var(--acc)'],['S&P 500 TR',s.sp,'#d29922'],['Nasdaq-100 TR',s.nq,'var(--cio)']];
 const ys=L.map(([n,a,c])=>{const b=a[i0];return a.slice(i0).map(v=>v==null||!b?null:100*v/b)});const all=ys.flat().filter(v=>v!=null);if(!all.length){el.innerHTML='';return}
 const lo=Math.min(...all),hi=Math.max(...all),W=1000,H=260,pl=44,pb=22,X=i=>pl+(W-pl-8)*i/Math.max(1,D.length-1),Y=v=>8+(H-pb-8)*(1-(v-lo)/((hi-lo)||1));
 let g='';const bt=P.backtest_before,ib=D.findIndex(d=>d>=bt);if(bt&&ib!==0){const xe=ib<0?X(D.length-1):X(ib);g+=`<rect x="${pl}" y="8" width="${xe-pl}" height="${H-pb-8}" fill="var(--panel2)"/><text x="${pl+6}" y="22" fill="var(--mut)" font-size="11">back-test of the weights held on ${bt}</text>`}
 for(let j=0;j<5;j++){const v=lo+(hi-lo)*j/4;g+=`<line x1="${pl}" x2="${W-8}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--line)"/><text x="4" y="${Y(v)+4}" fill="var(--mut)" font-size="10">${v.toFixed(0)}</text>`}
 [0,Math.floor(D.length/2),D.length-1].forEach(i=>{g+=`<text x="${Math.min(X(i),W-70)}" y="${H-4}" fill="var(--mut)" font-size="10">${D[i]}</text>`});
 ys.forEach((a,j)=>{const pts=a.map((v,i)=>v==null?'':X(i).toFixed(1)+','+Y(v).toFixed(1)).filter(Boolean).join(' ');g+=`<polyline fill="none" stroke="${L[j][2]}" stroke-width="${j?1.6:2.4}" points="${pts}"/>`});
 el.innerHTML=`<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" style="width:100%;height:260px">${g}</svg><div class="legend small">`+L.map(x=>`<span><i style="background:${x[2]}"></i>${x[0]}</span>`).join('')+'</div>';
 const lab=document.getElementById('pfCP');if(lab)lab.textContent=w.label}
function pfContrib(k){const P=window.PF,c=(P.contrib||{})[k];const el1=document.getElementById('pfUp'),el2=document.getElementById('pfDn'),rc=document.getElementById('pfRec');if(!c||!el1)return;
 const n=P.n_listed||8,items=Object.entries(c).sort((a,b)=>b[1]-a[1]),up=items.filter(x=>x[1]>0).slice(0,n),dn=items.filter(x=>x[1]<0).slice(-n).reverse();
 const listed=new Set([...up,...dn].map(x=>x[0])),tot=P.windows[k].portfolio,su=up.reduce((s,x)=>s+x[1],0),sd=dn.reduce((s,x)=>s+x[1],0),oth=tot-su-sd;
 const sc=Math.max(...[...up,...dn].map(x=>Math.abs(x[1])),0.005),scale=Math.ceil(sc*100)/100;
 const bar=(t,v,cap)=>{const w=Math.min(50,Math.abs(v)/scale*50),capd=Math.abs(v)>scale;return `<div class="rbar"><b>${t}</b><div class="dv"><i class="${v>=0?'p':'n'}${capd?' cap':''}" style="width:${w}%"${capd?' title="capped at the shared scale"':''}></i></div><span class="n ${v>=0?'x-g':'x-b'}">${(v>0?'+':'')+(v*100).toFixed(2)}pp${capd?' <small class=mut>capped</small>':''}</span></div>`};
 const ax=`<div class="wscale" style="margin:2px 98px 0 70px"><span>−${(scale*100).toFixed(0)}</span><span>0</span><span>+${(scale*100).toFixed(0)}</span></div>`;
 el1.innerHTML=up.map(x=>bar(x[0],x[1])).join('')+ax+`<div class="kvr"><span>Listed contributors</span><b class="x-g">${(su*100>0?'+':'')+(su*100).toFixed(2)}pp</b></div>`;
 el2.innerHTML=dn.map(x=>bar(x[0],x[1])).join('')+bar('Other',oth)+ax+`<div class="kvr"><span>Listed detractors</span><b class="x-b">${(sd*100).toFixed(2)}pp</b></div>`;
 const f=v=>(v>0?'+':'')+(v*100).toFixed(2);rc.innerHTML=`<span class="chipx">Contributors <b>${f(su)}</b></span>+<span class="chipx">Detractors <b>${f(sd)}</b></span>+<span class="chipx">Other (unlisted names${P.reader?', incl. names sold':''}) <b>${f(oth)}</b></span>=<span class="chipx">${P.windows[k].label} <b>${f(tot)}%</b></span>`;
 document.querySelectorAll('.pfCL').forEach(x=>x.textContent=P.windows[k].label)}
onReady(()=>{if(matchMedia('(max-width:760px)').matches&&!/guide\.html/.test(location.pathname))document.querySelectorAll('details.views-box[open],details.mobclose[open]').forEach(d=>d.removeAttribute('open'));
 if(window.PF)pfSel(window.PF.default||'YTD');if(document.getElementById('mt'))mtApply();if(document.getElementById('wlQ'))wlApply();if(window.BD)bdSel(window.BD.default)});
function bdSel(k){const B=window.BD;if(!B)return;window.BDK=k;document.querySelectorAll('.bcard').forEach(c=>c.classList.toggle('sel',c.dataset.b===k));
 document.querySelectorAll('#bdScatter circle[data-b]').forEach(c=>c.setAttribute('stroke-width',c.dataset.b===k?3:1.2));bdDonut();bdTable()}
function bdPart(p,btn){window.BDP=p;document.querySelectorAll('#bdP button').forEach(x=>x.classList.toggle('on',x===btn));bdDonut()}
function bdDonut(){const B=window.BD,k=window.BDK,p=window.BDP||'sleeve',agg={};B.rows.forEach(r=>{const g=p==='sleeve'?r.sleeve:r.group;agg[g]=(agg[g]||0)+(r.w[k]||0)});
 const it=Object.entries(agg).filter(x=>x[1]>0).sort((a,b)=>b[1]-a[1]),tot=it.reduce((s,x)=>s+x[1],0),C=['#5aa9ff','#d29922','#c084fc','#3fb950','#f85149','#39c5cf','#f778ba','#a5d6ff','#ffa657','#7ee787','#8b949e'];
 let a0=-Math.PI/2,ps='';it.forEach((x,i)=>{const a1=a0+x[1]/tot*2*Math.PI,R=86,r=54,P=(q,a)=>`${100+q*Math.cos(a)},${100+q*Math.sin(a)}`,L=a1-a0>Math.PI?1:0,e=a1-a0>=2*Math.PI-1e-6?1e-4:0;
  ps+=`<path d="M${P(R,a0)} A${R},${R} 0 ${L} 1 ${P(R,a1-e)} L${P(r,a1-e)} A${r},${r} 0 ${L} 0 ${P(r,a0)} Z" fill="${C[i%C.length]}"><title>${x[0]} ${(100*x[1]/tot).toFixed(1)}%</title></path>`;a0=a1});
 document.getElementById('bdD').innerHTML=`<svg viewBox="0 0 200 200" width="190" height="190">${ps}<text x="100" y="98" fill="var(--fg)" font-size="15" font-weight="700" text-anchor="middle">${(100*tot).toFixed(1)}%</text><text x="100" y="114" fill="var(--mut)" font-size="10" text-anchor="middle">${p}</text></svg>`;
 document.getElementById('bdL').innerHTML=it.map((x,i)=>`<div class="kvr"><span><i style="display:inline-block;width:9px;height:9px;border-radius:2px;background:${C[i%C.length]};margin-right:6px"></i>${x[0]}</span><b>${(100*x[1]/tot).toFixed(1)}%</b></div>`).join('');
 document.getElementById('bdDT').textContent=B.names[k]}
function bdTable(){const B=window.BD,k=window.BDK,q=((document.getElementById('bdQ')||{}).value||'').toLowerCase(),s=(document.getElementById('bdS')||{}).value||'chg';
 let rs=B.rows.filter(r=>(r.t+' '+r.n).toLowerCase().includes(q));const key={chg:r=>-Math.abs((r.w[k]||0)-(r.w.current||0)),cur:r=>-(r.w.current||0),q:r=>-(r.q||0),r:r=>-(r.r5==null?-9:r.r5)}[s];
 rs.sort((a,b)=>key(a)-key(b));const sc=B.scale;document.getElementById('bdTh').textContent=B.names[k];
 document.getElementById('bdCnt').textContent=rs.length+' of '+B.rows.length+' names · blue = add, amber = trim';
 document.getElementById('bdTb').innerHTML=rs.map(r=>{const ch=(r.w[k]||0)-(r.w.current||0),w=Math.min(50,Math.abs(ch)/sc*50);
  return `<tr><td><b>${r.t}</b> <span class="small mut">${r.n}</span></td><td class="small">${r.sleeve}</td><td class="n">${r.q==null?'—':r.q.toFixed(0)}</td>`+
  `<td class="n">${r.spec?'<span class="mut">scen.</span>':(r.r5==null?'—':(r.r5*100).toFixed(1)+'%')}</td><td class="n">${(100*(r.w.current||0)).toFixed(1)}%</td>`+
  `<td class="n"><b>${(100*(r.w[k]||0)).toFixed(1)}%</b></td><td class="n">${k==='current'?'<span class=mut>—</span>':((ch>0?'+':'')+(100*ch).toFixed(1)+'pp')}</td>`+
  `<td><div class="dv"><i class="${ch>=0?'add':'trim'}" style="width:${w}%"></i></div></td></tr>`}).join('')}
"""


def _views_box(ui, open_: bool = False) -> str:
    from .ui_copy import views_box, views_example
    return views_box("You" if ui.READER else "your", open_=open_, example=views_example())


def _ui():
    from . import ui
    return ui


def _esc(x) -> str:
    return _ui().esc(x)


def _pc(x, d=1, sign=False):
    return _ui().pc(x, d, sign)


def phead(title: str, meta: str, stance: str = "") -> str:
    return (f"<div class='phead'><div><h1>{_esc(title)}</h1><div class='meta'>{meta}</div></div>"
            + (f"<div class='stance'>{stance}</div>" if stance else "") + "</div>")


def kstrip(items: list[tuple[str, str, str, str]]) -> str:
    """[(label, value_html, cls, sub_html)] -> four KPI cards."""
    return "<div class='kstrip'>" + "".join(
        f"<div class='card'><div class='l'>{_esc(lab)}</div><div class='v {cls}'>{v}</div><div class='s'>{sub}</div></div>" for lab, v, cls, sub in items) + "</div>"


def svg_donut(items: list[tuple[str, float]], size: int = 190, center: str = "", sub: str = "", onclick: str = "") -> tuple[str, str]:
    """(svg, legend_html); slices sum to the total shown; `onclick` gets the item label substituted for {k}."""
    ui = _ui()
    items = [(k, v) for k, v in items if v and v > 0]
    tot = sum(v for _, v in items) or 1
    cx = cy = size / 2
    R, r = size / 2 - 4, size / 2 - 36
    a0 = -math.pi / 2
    segs = []
    for i, (k, v) in enumerate(items):
        a1 = a0 + 2 * math.pi * v / tot - (1e-4 if v / tot > 0.9999 else 0)
        L = 1 if a1 - a0 > math.pi else 0
        p = lambda q, a: f"{cx + q * math.cos(a):.2f},{cy + q * math.sin(a):.2f}"  # noqa: E731
        oc = f" onclick=\"{onclick.format(k=k)}\" style='cursor:pointer'" if onclick else ""
        segs.append(f"<path d='M{p(R, a0)} A{R},{R} 0 {L} 1 {p(R, a1)} L{p(r, a1)} A{r},{r} 0 {L} 0 {p(r, a0)} Z' fill='{ui.PALETTE[i % len(ui.PALETTE)]}'{oc}>"
                    f"<title>{_esc(k)}: {v / tot:.1%}</title></path>")
        a0 = a1
    txt = (f"<text x='{cx}' y='{cy - 2}' fill='var(--fg)' font-size='15' font-weight='700' text-anchor='middle'>{_esc(center)}</text>"
           f"<text x='{cx}' y='{cy + 14}' fill='var(--mut)' font-size='10' text-anchor='middle'>{_esc(sub)}</text>") if center else ""
    svg = f"<svg viewBox='0 0 {size} {size}' width='{size}' height='{size}'>{''.join(segs)}{txt}</svg>"
    return svg, ""


def timeline(items: list[dict]) -> str:
    """[{date, cls, title, sub, tag}] in the given order."""
    if not items:
        return "<div class='mut small'>Nothing dated.</div>"
    return "<ul class='tl'>" + "".join(
        f"<li><time>{_esc(x.get('date') or '—')}</time><span class='d {x.get('cls') or ''}'></span>"
        f"<div><b>{x.get('title') or ''}</b>" + (f"<p>{x['sub']}</p>" if x.get("sub") else "") + "</div>"
        f"<span class='small mut'>{x.get('tag') or ''}</span></li>" for x in items) + "</ul>"


# ====================================================================== B. Speculative

def top_case_label(x: dict) -> str:
    """Top case labelled by the >=3x rule (playbook MB_MIN_PAYOFF, the user decision #7, 2026-12-14) with today's payoff."""
    lab = (x.get("labels") or {}).get("multibagger") or ("Multibagger" if x.get("has_multibagger") else "Optimistic II")
    pay = ((x.get("outcomes") or {}).get("multibagger") or {}).get("payoff")
    return f"{lab} {pay:.2f}×" if pay is not None else lab


def spec_timeline(names: list[dict]) -> list[dict]:
    """Every dated, not-yet-met milestone in the speculative runs, in date order."""
    from .outcomes import latest as _ol
    out = []
    today = dt.date.today()
    for n in names:
        x = n.get("res") or _ol(n["ticker"])
        for k, m in ((x or {}).get("milestones") or {}).items():
            if not m.get("by") or m.get("status") == "met":
                continue
            d = (dt.date.fromisoformat(m["by"]) - today).days
            cls = "b" if m.get("status") == "missed" or m.get("overdue_unassessed") else ("w" if d <= 60 else "")
            out.append({"date": m["by"], "ticker": n["ticker"], "id": k, "cls": cls, "status": m.get("status") or "pending",
                        "title": f"{n['ticker']} {k}", "sub": _esc(m.get("test")), "tag": _esc(m.get("status") or "pending") + (f" · in {d} days" if d >= 0 else " · overdue")})
    out.sort(key=lambda z: (z["date"], z["ticker"]))
    return out


def build_speculative(D: dict) -> str:
    ui = _ui()
    from .outcomes import latest as _ol
    from .outcomes import sleeve
    from .playbook import tranche_status
    from .ui_verdict import tip
    from . import verdict as V
    R = ui.READER
    S = sleeve()
    names = sorted(S.get("names") or [], key=lambda n: n.get("rank") or 99)
    sw = S.get("total_weight") or 0
    xs = {n["ticker"]: (n.get("res") or _ol(n["ticker"])) for n in names}
    asof = max((str((x or {}).get("as_of") or "") for x in xs.values()), default="—")
    c10 = S.get("cagr_10y_eur")
    stance = (f"<b>your conviction:</b> these become category leaders. The {tip('conviction view')} sizes each position; the "
              f"{tip('evidence view')} — what the facts support today — decides any add. Missed milestones revert the conviction weights.")
    body = [phead("Speculative sleeve", f"{len(names)} names · scenario runs as of <b>{_esc(asof)}</b> · 10-year scenario model, EUR · no DCF headline (<a href='guide.html#views'>why the three DCF views don't decide here</a>)", stance)]
    k4 = ("Next milestone", "—", "", "")
    tl = spec_timeline(names)
    if R:
        if tl:
            k4 = ("Next milestone", _esc(tl[0]["title"]), "", f"by {_esc(tl[0]['date'])}")
        adds = ("Milestones due ≤ 90 days", str(sum(1 for z in tl if (dt.date.fromisoformat(z["date"]) - dt.date.today()).days <= 90)), "", "dated tests written in advance")
    else:
        ac = S.get("add_candidates") or []
        adds = ("Add candidates", _esc(", ".join(ac) or "none"), "x-g" if ac else "", "pass the add test (evidence &gt; 1.0×, first on asymmetry, milestones met)")
        k4 = ("No adds", _esc(S.get("no_adds") or "—"), "x-w" if S.get("no_adds") else "", "lowest evidence multiple in the sleeve")
    body.append(kstrip([
        ("Sleeve weight", _pc(sw), "", f"{len(names)} names of the portfolio"),
        ("Basket · evidence payoff", f"{ui.nm(S.get('expected_payoff'), 2)}×", "x-b" if (S.get("expected_payoff") or 1) < 1 else "",
         f"{_pc(c10, 1, True)} a year over 10y · P(≥15%) {_pc(S.get('p_basket_ge_hurdle'), 0)} · P(−50%) {_pc(S.get('p_basket_loss_gt_50'), 0)}"),
        adds, k4]))
    # donut + asymmetry ranking
    svg, _ = svg_donut([(n["ticker"], n["weight"]) for n in names], center=_pc(sw), sub="of portfolio", onclick="spJump('{k}')")
    leg = "".join(f"<div class='kvr' style='cursor:pointer' onclick=\"spJump('{_esc(n['ticker'])}')\"><span><i style='display:inline-block;width:9px;height:9px;border-radius:2px;"
                  f"background:{ui.PALETTE[i % len(ui.PALETTE)]};margin-right:6px'></i>{_esc(n['ticker'])}</span>"
                  f"<span>{_pc(n['weight'])} <span class='mut'>· {_pc(n['weight'] / sw if sw else None, 0)} of sleeve</span></span></div>" for i, n in enumerate(names))
    order = S.get("asymmetry_order") or [n["ticker"] for n in names]
    mx = max([((xs.get(t) or {}).get("lenses") or {}).get("conviction", {}).get("expected_multiple") or 0 for t in order]
             + [((xs.get(t) or {}).get("lenses") or {}).get("evidence", {}).get("expected_multiple") or 0 for t in order] + [1.2])
    sc = math.ceil(mx * 2) / 2
    rb = []
    for t in order:
        L = (xs.get(t) or {}).get("lenses") or {}
        ev, cv = (L.get("evidence") or {}).get("expected_multiple"), (L.get("conviction") or {}).get("expected_multiple")
        if ev is None:
            continue
        rb.append(f"<div class='rbar'><b>{_esc(t)}</b><div class='tr'><i style='width:{100 * ev / sc:.1f}%'></i><em style='left:{100 / sc:.1f}%' title='1.0× = money back'></em>"
                  + (f"<u style='left:{100 * cv / sc:.1f}%' title='conviction {cv:.2f}×'></u>" if cv is not None else "")
                  + f"</div><span class='n'>{ev:.2f}× <span class='small mut'>conv. {ui.nm(cv, 2)}×</span></span></div>")
    body.append("<div class='sgrid2'>"
                f"<div class='card'><h3>Basket weights</h3><div style='display:flex;gap:16px;align-items:center;flex-wrap:wrap'>{svg}<div style='flex:1;min-width:200px'>{leg}</div></div>"
                "<div class='small mut'>Click a slice or a name to open its card. Sleeve shares sum to 100%.</div></div>"
                f"<div class='card'><h3>Asymmetry ranking · evidence payoff</h3>{''.join(rb)}"
                f"<div class='small mut'>Bar = evidence-lens expected payoff (decides adds); ring = conviction lens (sizes, <b>does not decide adds</b>); tick = 1.0× money back. Scale 0–{sc:.1f}×.</div></div></div>")
    # tabs + cards
    body.append("<div class='ptab' id='spTabs' style='margin:4px 0 10px'><button class='on' onclick=\"spTab('all',this)\">All</button>"
                + "".join(f"<button data-t='{_esc(n['ticker'])}' onclick=\"spTab('{_esc(n['ticker'])}',this)\">{_esc(n['ticker'])}</button>" for n in names) + "</div>")
    adds_ok = set(S.get("add_candidates") or [])
    for n in names:
        t, x = n["ticker"], xs.get(n["ticker"])
        if not x:
            body.append(f"<div class='scard' id='sc-{_esc(t)}' data-t='{_esc(t)}'><b>{_esc(t)}</b> <span class='mut'>no scenario model yet</span></div>")
            continue
        L = x.get("lenses") or {}
        ev, cv = L.get("evidence") or {}, L.get("conviction") or {}
        need = ev.get("right_tail_needed_1x")
        rt = ev.get("right_tail_weight") or 0
        odds = (f"<div class='odds'><i style='width:{100 * rt:.1f}%'></i>" + (f"<em style='left:{100 * need:.1f}%' title='right-tail weight needed for 1× expected'></em>" if need is not None else "")
                + "</div><div class='small mut'>Right tail (optimistic + top case) on the evidence view <b>" + _pc(rt, 0) + "</b> · needed for 1× expected: <b>"
                + (_pc(need, 0) if need is not None else "unreachable") + "</b></div>")
        excl = ""
        if not R:
            if t in adds_ok:
                excl = "<span class='chipx g'>add candidate</span>"
            elif t == S.get("no_adds"):
                excl = "<span class='chipx w'>no adds</span>"
        mh = V.monitor_health(t)
        th = x.get("thesis_health")
        thc = {"broken": "b", "strained": "w", "watch": "w"}.get(th, "")
        scen = []
        evw = (x.get("scenarios") or {}).get("evidence") or {}
        desc = ((x.get("inputs") or {}).get("scenarios") or {})
        pmax = max([(evw.get(k) or {}).get("payoff") or 0 for k in x.get("scenario_keys") or []] + [1])
        for k in x.get("scenario_keys") or []:
            s = evw.get(k) or {}
            lab = (x.get("labels") or {}).get(k, k)
            if k == "multibagger":
                lab = top_case_label(x)
            scen.append(f"<div class='scen'><b>{_esc(lab)}</b><span class='n'>P {_pc(s.get('probability'), 0)}</span><span class='n'><b>{ui.nm(s.get('payoff'), 2)}×</b></span>"
                        f"<span class='sd'>{_esc((desc.get(k) or {}).get('description') or '')}</span><span class='sb'><i style='width:{100 * (s.get('payoff') or 0) / pmax:.1f}%'></i></span></div>")
        tests = []
        try:
            from .extras import monitor_rows
            for m in monitor_rows(t):
                c = {"break_signal": "b", "watch": "w"}.get(m["status"], "")
                tests.append(f"<div class='kvr'><span>{_esc(m['name'])}</span><b class='{('x-' + c) if c else 'mut'}'>{_esc(m['label'])}</b></div>")
        except Exception:  # noqa: BLE001
            pass
        tests += [f"<div class='kvr'><span>{_esc(b)}</span><b class='mut'>break line</b></div>" for b in (x.get("thesis_breaks") or [])]
        priv = ""
        if not R:
            dd_ = ui._drawdown(t)
            trs = tranche_status(t)
            a = x.get("add_test") or {}
            f = lambda v: "✓" if v else "✗"  # noqa: E731
            priv = (f"<div class='small' style='margin-top:6px'>From 5y high <b class='{'x-g' if dd_ is not None and dd_ <= -0.30 else ''}'>{_pc(dd_, 0)}</b> · Steps "
                    + (f"{trs['done']} of {trs['n']} done" + (f" (next: {_esc(trs['next'])})" if trs.get("next") else "") if trs else "no plan")
                    + (f" · Add test a/b/c {f(a.get('a_evidence_gt_1x'))}{f(a.get('b_first_on_asymmetry'))}{f(a.get('c_milestones_met'))}" if a else "") + "</div>")
        body.append(
            f"<div class='scard' id='sc-{_esc(t)}' data-t='{_esc(t)}'><div class='sh'><div><span class='tk'><a href='c/{_esc(t)}.html'>{_esc(t)}</a></span> "
            f"<span class='nm'>{_esc(n.get('name'))}</span> {excl}</div><div class='small'>top case <b>{_esc(top_case_label(x))}</b>"
            f"{' · thesis <b class=x-' + thc + '>' + _esc(th) + '</b>' if thc else ''}</div></div>"
            f"<div class='smet'><div><span>Weight</span><b>{_pc(n['weight'])}</b><small>{_pc(n['weight'] / sw if sw else None, 0)} of sleeve</small></div>"
            f"<div><span>Evidence payoff</span><b class='{'x-b' if (ev.get('expected_multiple') or 1) < 1 else ''}'>{ui.nm(ev.get('expected_multiple'), 2)}×</b><small>{_pc(ev.get('annual_return'), 1, True)} a year, 10y</small></div>"
            f"<div><span>Conviction payoff</span><b>{ui.nm(cv.get('expected_multiple'), 2)}×</b><small>sizes, does not decide adds</small></div>"
            f"<div><span>P(loss)</span><b>{_pc(ev.get('p_loss'), 0)}</b><small>evidence view</small></div>"
            f"<div><span>P(−50%)</span><b>{_pc(ev.get('p_loss_gt_50'), 0)}</b><small>evidence view</small></div></div>{odds}"
            f"<details><summary>What each scenario means (evidence view)</summary>{''.join(scen)}</details>"
            f"<details><summary>Thesis tests{' · ' + _esc(mh['status']) if mh.get('status') in ('watch', 'broken') else ''}</summary>{''.join(tests) or '<div class=mut>none written</div>'}</details>"
            f"{priv}</div>")
    # timeline
    fals = "A missed milestone reverts the conviction weights for that name to the evidence weights; a falsification line cuts the base case."
    body.append(f"<div class='card'><h3>Milestone timeline</h3><div class='small mut' style='margin-bottom:6px'>{fals}</div>{timeline(tl)}</div>")
    # all numbers (the old table, collapsed)
    old = ui.build_speculative_table(D)
    body.append(f"<details class='adv'><summary>All numbers</summary>{old}</details>")
    body.append(f"<details class='adv'><summary>How to read a speculative name</summary><div class='small'>{ui._opt_explain()}</div></details>")
    return ui.page("Speculative", "".join(body), "speculative.html")


# ====================================================================== C. Watchlist

W_LO, W_HI = -0.60, 0.80          # one shared bar scale: price vs buy-below (Muse brief)
SOLD_KINDS = ("sold", "exited", "closed")


def _sold() -> dict:
    """{ticker: date} of names fully sold (trades.yaml); private apps only."""
    import yaml
    p = root() / "portfolio" / "trades.yaml"
    out = {}
    try:
        for x in (yaml.safe_load(p.read_text()) or {}).get("trades") or []:
            if str(x.get("kind")) in SOLD_KINDS or (x.get("weight_after") in (0, 0.0) and x.get("weight_before")):
                out[x["ticker"]] = str(x.get("date"))
    except Exception:  # noqa: BLE001
        pass
    return out


def wl_group(st: str) -> str:
    return "ready" if st == "add" else ("pass" if st in ("hold", "trim") else st)


def gated(t: str, I: dict) -> str | None:
    """Gate banner text: a pass / gate name with an open governance or break-signal item. Read from the verdict and
    monitors, never from the ticker."""
    from . import verdict as V
    st = I["status"]
    if st not in ("pass", "gate"):
        return None
    v = I.get("v") or {}
    mh = V.monitor_health(t)
    txt = " ".join(str(x) for x in (v.get("why_against") or []) + [v.get("action") or ""]).lower()
    gov = any(w in txt for w in ("governance", "investigation", "material weakness", "fraud", "restatement"))
    if mh.get("status") == "broken" or (st == "pass" and gov):
        g = v.get("gate") or {}
        return ("Blocked: " + (v.get("action") or "open governance item")
                + (f" · next: {g.get('event')} {g.get('date')}" if g.get("event") else "") + ". Not buyable whatever the model says.")
    return None


def wbar(p, b) -> tuple[str, float | None]:
    """Shared-scale price-vs-buy-below bar (−60%..+80%, marker fixed). Returns (html, gap)."""
    if not (p and b):
        return "<div class='small mut'>buy price not available</div>", None
    gap = p / b - 1
    pos = (min(max(gap, W_LO), W_HI) - W_LO) / (W_HI - W_LO) * 100
    zero = (0 - W_LO) / (W_HI - W_LO) * 100
    cls = "in" if gap <= 0 else ("near" if gap <= 0.15 else "")
    return (f"<div class='wbar' title='price vs buy price, shared scale −60% to +80%'><em style='left:{zero:.1f}%'></em><i class='{cls}' style='left:{pos:.1f}%'></i></div>"
            "<div class='wscale'><span>−60%</span><span>buy price</span><span>+80%</span></div>"), gap


def wl_card(r: dict, gate_txt: str | None, sold: dict) -> tuple[str, dict]:
    ui = _ui()
    from .ui_verdict import info, _status_pill, _gate_txt
    I = info(r)
    t, v, dc = I["t"], I["v"] or {}, I["dc"]
    vw = r["views"]
    ccy = dc.get("ccy") or vw.get("ccy") or ""
    spec = dc.get("multiple") is not None
    if spec:
        big = f"{dc['multiple']:.2f}×"
        sub = "evidence payoff by 2036 · scenario model (no DCF headline)"
        rr = dc.get("lr")
    else:
        big = _pc(dc.get("ret5"))
        sub = f"a year over 5y · {_esc(dc.get('label') or '')}"
        rr = dc.get("ret5")
    n5, c5, e5 = vw.get("user5"), (vw.get("cio5") if vw.get("has_cio") else None), vw.get("eng5")
    band = "" if spec else ui.view_band(n5, c5 if c5 is not None else n5, e5, title=f"You {_pc(n5)} · CIO {_pc(c5)} · Engine {_pc(e5)}")
    bar, gap = wbar(dc.get("price"), dc.get("buy_below"))
    if gate_txt:
        bar = bar.replace("class='in'", "class=''").replace("class='near'", "class=''")
    fr = I["fresh"]
    vdate = (f"verdict {_esc(v.get('as_of'))}" + (" · <b class='x-w'>stale</b>" if fr.get("stale") else (" · <span class='x-w'>model newer</span>" if fr.get("behind_run") else ""))) if v else "no written verdict"
    priv = ""
    if not ui.READER:
        bits = []
        if v.get("private_note"):
            bits.append(_esc(v["private_note"]))
        if t in sold:
            bits.append(f"Sold {_esc(sold[t])}")
        if bits:
            priv = f"<div class='small mut'>{' · '.join(bits)}</div>"
    flags = list(vw.get("bnotes") or [])
    try:
        from .blend import exclusions
        flags += [f"{x.get('view')} excluded: {x.get('reason')}" for x in exclusions(t)]
    except Exception:  # noqa: BLE001
        pass
    oi = _open_items(t)
    flags += oi
    blendw = vw.get("bw") or {}
    det = ("<details><summary class='small'>Model details</summary><div class='small' style='line-height:1.6'>"
           + (f"You {_pc(n5)} · CIO {_pc(c5) if c5 is not None else '= You'} · Engine {_pc(e5)} (5y, EUR)<br>" if not spec else "")
           + (f"Value / share: You {ui.nm(vw.get('value'), 2)} {_esc(ccy)}<br>" if vw.get("value") and not spec else "")
           + (f"Blend weights: {' / '.join(f'{k} {100 * x:.0f}' for k, x in blendw.items())}<br>" if blendw else "")
           + (f"Long-run {_pc(dc.get('lr'))}<br>" if dc.get("lr") is not None else "")
           + (f"Next results: {ui._date_y(ui._hold_ctx()['nd'].get(t))}<br>" if ui._hold_ctx()["nd"].get(t) else "")
           + "".join(f"<span class='x-w'>{_esc(f)}</span><br>" for f in flags) + "</div></details>")
    q = vw.get("q")
    note = v.get("action") or ""
    html_ = (f"<div class='wc{' buy' if wl_group(I['status']) == 'ready' and not gate_txt else ''}' data-s='{_esc((t + ' ' + str(r.get('name')) + ' ' + str(r.get('sector'))).lower())}' "
             f"data-r='{rr if rr is not None else ''}' data-q='{q or 0}' data-gap='{gap if gap is not None else 99}'>"
             f"<div class='ch'><div><a href='c/{_esc(t)}.html'>{_esc(t)}</a> <span class='small mut'>{_esc(r.get('name'))}</span>"
             f"<div class='small mut'>{_esc(r.get('sector'))} · {_esc(r.get('country'))}</div></div>"
             f"<span class='chipx'>Q {ui.nm(q, 0)}</span></div>"
             + (f"<div class='gban'>{_esc(gate_txt)}</div>" if gate_txt else "")
             + f"<div><span class='big'>{big}</span> <span class='small mut'>{sub}</span></div>{band}"
             f"<div class='small'>price {ui.nm(dc.get('price'), 2)} {_esc(ccy)} · {'1.0× at' if spec else 'buy below'} {ui.nm(dc.get('buy_below'), 2) if dc.get('buy_below') else '—'} {_esc(ccy)}"
             + (f" · <b>{ui._gap_words(gap)}</b>" if gap is not None else "") + f"</div>{bar}"
             + (f"<div class='small'>{_esc(note)}</div>" if note else "")
             + f"<div class='small mut'>{_gate_txt(I['v'], t) or ''}{' · ' if _gate_txt(I['v'], t) else ''}{vdate}</div>{priv}{det}</div>")
    return html_, {"t": t, "gap": gap, "status": I["status"], "gate": (v.get("gate") or {}), "I": I}


def _open_items(t: str) -> list[str]:
    """Open judgement items for a name from state.md (e.g. EXMP case selection) — shown as a flag, never applied."""
    p = root() / "portfolio" / "state.md"
    try:
        txt = p.read_text()
    except Exception:  # noqa: BLE001
        return []
    out = []
    for ln in txt.splitlines():
        if ln.startswith("- [ ]") and "judgement" in ln and f"({t}:" in ln:
            out.append("Open item: " + ln.split("·")[-1].strip()[:140])
    return out


def build_watchlist(D: dict) -> str:
    ui = _ui()
    from .ui_verdict import info
    from . import verdict as V
    R = ui.READER
    _, res, new = ui.split_rows(D["rows"])
    sold = {} if R else _sold()
    groups: dict[str, list] = {}
    meta = []
    for r in res:
        I = info(r)
        g = gated(r["ticker"], I)
        h, m = wl_card(r, g, sold)
        m["gated"] = g
        groups.setdefault(wl_group(I["status"]), []).append((m, h))
        meta.append(m)
    cnt = {k: [m["t"] for m, _ in v] for k, v in groups.items()}
    asof = ui._as_of(res)
    nb, ng, np_ = cnt.get("ready", []), cnt.get("gate", []), cnt.get("pass", []) + cnt.get("broken", [])
    gl = [m["t"] for m in meta if m.get("gated")]
    stance = (f"{len(nb)} name{'s' if len(nb) != 1 else ''} in the buy zone" + (f" ({', '.join(nb)})" if nb else "")
              + f"; {len(ng)} wait on a dated gate; {len(cnt.get('wrong_price', []))} are good businesses at the wrong price"
              + (f"; {', '.join(gl)} blocked whatever the model says" if gl else "") + ".")
    body = [phead("Watchlist", f"{len(res) + len(new)} names · {len(res)} researched · {len(new)} triage · as of <b>{asof}</b> · decision number = the blend (You 40 / CIO 40 / Engine 20) · <a href='guide.html#views'>what the three views are</a>", stance),
            kstrip([("Watchlist", str(len(res) + len(new)), "", f"{len(res)} researched · {len(new)} triage"),
                    ("Buy zone", str(len(nb)), "x-g" if nb else "", _esc(", ".join(nb)) or "none"),
                    ("Waiting on a gate", str(len(ng)), "", _esc(", ".join(ng)) or "none"),
                    ("Pass / blocked", str(len(np_)), "", _esc(", ".join(np_)) or "none")])]
    # trigger timeline: buy zone -> gates by date -> wrong price by distance (speculative and pass excluded)
    nd = ui._hold_ctx()["nd"]
    tl = []
    for m in meta:
        g = wl_group(m["status"])
        if g in ("speculative", "pass", "broken") or m.get("gated"):
            continue
        gt = m["gate"] or V.next_gate(m["t"]) or {}
        date, src = (gt.get("date"), "verdict gate" if m["gate"] else "monitor") if gt.get("date") else (nd.get(m["t"]), "results calendar")
        k = (0, 0, "") if g == "ready" else ((1, 0, str(date or "9999")) if g == "gate" else (2, m["gap"] if m["gap"] is not None else 9, ""))
        tl.append((k, {"date": _esc(date) if date else "—", "cls": "g" if g == "ready" else "", "title": f"{m['t']} · {V.STATUS.get(m['status'], (m['status'],))[0]}",
                       "sub": ("in zone" if (m["gap"] is not None and m["gap"] <= 0) else (f"needs a {m['gap'] / (1 + m['gap']) * 100:.0f}% fall to the buy price" if m["gap"] is not None else "no buy price"))
                       + (f" · {_esc(gt.get('event'))}" if gt.get("event") else ""), "tag": f"date: {src}" if date else ""}))
    tl.sort(key=lambda z: z[0])
    body.append(f"<div class='card'><h3>Trigger timeline</h3><div class='small mut' style='margin-bottom:6px'>Closest to actionable first: buy zone, then gates by date, "
                f"then wrong-price names by the fall needed. Speculative and blocked names are left out.</div>{timeline([x for _, x in tl])}</div>")
    body.append("<div class='ctrls'><input id='wlQ' type='search' placeholder='Search ticker, name, sector' oninput='wlApply()'>"
                "<select id='wlG' onchange='wlApply()'><option value=''>All groups</option>"
                + "".join(f"<option value='{k}'>{_esc(lab)}</option>" for k, lab, _ in _groups() if k in groups)
                + "</select><select id='wlS' onchange='wlApply()'><option value=''>Sort: group order</option><option value='ret'>Decision return</option>"
                "<option value='q'>Quality</option><option value='gap'>Closest to buy price</option></select><span class='cnt' id='wlCnt'></span></div>")
    for k, lab, why in _groups():
        xs = groups.get(k) or []
        if not xs:
            continue
        if k == "gate":
            xs.sort(key=lambda z: str((z[0]["gate"] or {}).get("date") or "9999"))
        else:
            xs.sort(key=lambda z: z[0]["gap"] if z[0]["gap"] is not None else 9)
        body.append(f"<section class='wgroup' data-g='{k}'><h2>{_esc(lab)} <span class='small mut'>{len(xs)} · {_esc(why)}</span></h2>"
                    f"<div class='wgrid'>{''.join(h for _, h in xs)}</div></section>")
    # triage chips
    if new:
        body.append(f"<details class='adv'><summary>Triage queue · {len(new)} names without research</summary>"
                    "<div class='small mut' style='margin:4px 0'>Tracked for price and news only: no model, no return. A name moves up once it has been researched and modelled.</div>"
                    + "".join(f"<span class='chipx' title='{_esc(r.get('name'))} · {_esc(r.get('sector'))}'>{_esc(r['ticker'])}</span>" for r in sorted(new, key=lambda r: r["ticker"]))
                    + "</details>")
    if not R:
        from .ui_verdict import recent_decisions
        body.append(recent_decisions({r["ticker"] for r in res}))
        body.append(ui.section("Not yet researched (table)", len(new), ui.unresearched_table(new), open_=False, note="price and news only; no model"))
        body.append(ui.section("Triage (worth a DD refresh / an add?)", len(res), ui.triage_block(), open_=False))
    body.append(ui.section("Model details (all three views)", len(res), ui.rank_table(res, "wl", False), open_=False, note="You, CIO view and engine side by side"))
    return ui.page("Watchlist", "".join(body), "watchlist.html")


def _groups():
    from .ui_verdict import GROUPS
    return GROUPS


# ====================================================================== D. Performance

PERIODS = ["1M", "3M", "YTD", "1Y", "3Y", "5Y"]
SHORT = ("1M", "3M", "YTD", "1Y")          # the stance line and headline claims use these only


def perf_data(reader: bool) -> dict | None:
    """perf.json shaped for the page. Reader: names no longer held are folded into 'Other' (no trade history)."""
    p = root() / "portfolio" / "perf.json"
    if not p.exists():
        return None
    d = json.loads(p.read_text())
    if d.get("schema") != 2:
        return None
    held = set(d.get("held_now") or [])
    con = d.get("contrib") or {}
    if reader:
        con = {k: {t: v for t, v in c.items() if t in held} for k, c in con.items()}
    return {"as_of_prices": d["as_of_prices"], "backtest_before": d.get("backtest_before"), "windows": {k: d["windows"][k] for k in PERIODS if k in d["windows"]},
            "contrib": con, "series": d.get("series") or {}, "reader": reader, "default": "YTD", "n_listed": 8, "note": d.get("note"),
            "benchmarks": d.get("benchmarks") or {}}


def build_perf(D: dict) -> str:
    ui = _ui()
    P = perf_data(ui.READER)
    if not P:
        return ui.page("Performance", "<h1>Performance</h1>" + ui.action_bar([("perf",)], "Update")
                       + "<div class='card'>Not computed on the current basis yet. Run <code>uv run expanse perf --force</code>, then rebuild.</div>", "perf.html")
    W = P["windows"]
    f = lambda v: _pc(v, 1, True)  # noqa: E731
    pp = lambda v: "—" if v is None else f"{v * 100:+.1f}pp"  # noqa: E731
    sh = [k for k in SHORT if k in W]
    ahead = all(W[k]["portfolio"] > max(W[k]["sp"], W[k]["nq"]) for k in sh)
    behind = all(W[k]["portfolio"] < min(W[k]["sp"], W[k]["nq"]) for k in sh)
    close = min(((W[k]["portfolio"] - max(W[k]["sp"], W[k]["nq"]), k, "S&P 500" if W[k]["sp"] >= W[k]["nq"] else "Nasdaq-100") for k in sh), key=lambda z: abs(z[0]))
    stance = (("Ahead of <b>both</b> benchmarks" if ahead else "Behind <b>both</b> benchmarks" if behind else "Mixed against the two benchmarks")
              + f" in every period from 1M to 1Y. Closest race: {close[1]} vs {close[2]}, <b class='{'x-g' if close[0] >= 0 else 'x-b'}'>{pp(close[0])}</b>. "
              "Approximate and weights-based; most of each window is a back-test of the weights held on "
              f"{_esc(P['backtest_before'])}. 3Y and 5Y are back-tests and never feed a claim.")
    rows = []
    for k, w in W.items():
        ann = w["years"] >= 1.5
        P0, S, N = (w["portfolio_ann"], w["sp_ann"], w["nq_ann"]) if ann else (w["portfolio"], w["sp"], w["nq"])
        u = " /yr" if ann else ""
        cum = f"<div class='small mut'>{f(w['portfolio'])} cum.</div>" if ann else ""
        rows.append(f"<tr data-k='{k}' class='{'bt' if k in ('3Y', '5Y') else ''}' onclick=\"pfSel('{k}')\"><td><b>{_esc(k)}</b><span class='pnote'>{_esc(w['label'][len(k):])}</span>"
                    + (f"<div class='small mut pnote'>{_esc(w['note'])}</div>" if w.get("note") else "") + "</td>"
                    f"<td class='n'>{f(P0)}{u}{cum}</td><td class='n'>{f(S)}{u}</td><td class='n {'x-g' if P0 >= S else 'x-b'}'>{pp(P0 - S)}</td>"
                    f"<td class='n'>{f(N)}{u}</td><td class='n {'x-g' if P0 >= N else 'x-b'}'>{pp(P0 - N)}</td></tr>")
    body = [phead("Performance", f"Prices to <b>{_esc(P['as_of_prices'])}</b> · vs S&amp;P 500 and Nasdaq-100, both total return · EUR · You", stance),
            ("" if ui.READER else ui.action_bar([("perf",)], "Update")),
            "<div class='kstrip' id='pfK'></div>",
            "<div class='card'><div style='display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;align-items:center'><h3 style='margin:0'>Portfolio vs benchmarks</h3>"
            "<div class='ptab' id='pfSeg'>" + "".join(f"<button data-k='{k}' onclick=\"pfSel('{k}')\">{k}</button>" for k in W) + "</div></div>"
            "<div class='tw'><table class='pt' id='pfT'><thead><tr><th>Period</th><th class='n'>Portfolio</th><th class='n'>S&amp;P 500</th><th class='n'>vs S&amp;P</th>"
            f"<th class='n'>Nasdaq-100</th><th class='n'>vs Nasdaq</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>"
            "<p class='small mut mobonly'>On a phone the table shows the gap to each index; the index returns are in the cards above. Windows starting before " + _esc(P['backtest_before']) + " are back-tests of today's weights; "
            + "; ".join(f"{_esc(k)}: {_esc(w['note'].split(' · ')[-1])}" for k, w in W.items() if w.get('coverage', 1) < 0.99) + ".</p>"
            "<p class='small mut'>Excess in percentage points against <b>both</b> indices. 3Y and 5Y are a year (cumulative below). "
            "Rows say when a window is a back-test or leaves out names listed later.</p></div>",
            "<div class='card'><h3>Growth of 100 · <span id='pfCP'></span></h3><div id='pfC'></div>"
            "<div class='small mut'>Rebased at the start of the selected period. Shaded = back-test of the first snapshot's weights. "
            f"{_esc((P['series'] or {}).get('coverage_note') or '')}.</div></div>",
            "<div class='sgrid2'><div class='card'><h3>Top contributors · <span class='pfCL'></span> · pp</h3><div id='pfUp'></div></div>"
            "<div class='card'><h3>Detractors and the rest · <span class='pfCL'></span> · pp</h3><div id='pfDn'></div></div></div>",
            "<div class='card'><h3>Reconciliation</h3><div class='recon' id='pfRec'></div><div class='small mut' style='margin-top:6px'>Both panels share one scale "
            "(the largest listed name), so a small detractor never looks as large as a big contributor. 'Other' is every name not listed"
            + (" (including names no longer held)" if ui.READER else "") + "; a bar beyond the scale is capped and hatched, with its true value printed.</div></div>",
            "<details class='adv'><summary>Methodology and caveats</summary><ul class='small'>"
            f"<li>{_esc(P['note'])}</li>"
            f"<li>Benchmarks: S&amp;P 500 {_esc(P['benchmarks'].get('S&P 500'))}; Nasdaq-100 {_esc(P['benchmarks'].get('Nasdaq-100'))}; both converted to EUR.</li>"
            "<li>Contribution = weight × return of each name over the window, in points of the portfolio return; the listed names plus Other add up to the period return.</li>"
            "<li>3Y and 5Y hold today's weights backwards: today's portfolio is partly made of the winners of those years, so they flatter it. They are context, not a track record.</li>"
            "<li>Past performance is context, not a thesis test. Expected returns: Portfolio page.</li></ul></details>",
            f"<script>window.PF={json.dumps(P, default=str)};</script>"]
    return ui.page("Performance", "".join(body), "perf.html")


# ====================================================================== E. DCF models

STRUCT = {"operating_dcf": "Operating DCF", "acquirer_dcf": "Acquirer", "bank_distributable": "Bank · distributable", "holdco_de": "Holdco · DE",
          "holdco_nav_compounding": "Holdco · NAV", "broker_owner_earnings": "Broker · owner earnings"}
SAME_METHOD = (None, "operating_dcf", "acquirer_dcf")
SAME_ENGINE = ("standard", "serial_acquirer", "heico_type", None)
M_LO, M_HI = -0.35, 0.50
WIDE = 0.15


def model_row(r: dict) -> dict:
    """Everything one DCF-models row needs, from the runs already loaded in ui.collect()."""
    from .ui_verdict import info
    from . import verdict as V
    t, v, u, e = r["ticker"], r["views"], r.get("u"), r.get("e")
    spec = r.get("sleeve") == "speculative"
    meth = (u or {}).get("valuation_method")
    evar = (e or {}).get("variant")
    same = meth in SAME_METHOD and evar in SAME_ENGINE
    views = []
    if u:
        lab = "Decision model" if meth in ("bank_distributable", "broker_owner_earnings", "holdco_de", "holdco_nav_compounding") else "You"
        views.append(("n", lab, v.get("user5"), v.get("userLR"), v.get("value")))
        if v.get("has_cio"):
            cio = u.get("cio_view") or (u.get("three_way") or {}).get("cio_view") or {}
            views.append(("c", "CIO view", v.get("cio5"), v.get("cioLR"), cio.get("value_today")))
    if v.get("eng5") is not None:
        eng = ((u or {}).get("three_way") or {}).get("expanse_engine") or {}
        views.append(("e", "Engine", v.get("eng5"), eng.get("irr_long_run_eur"), eng.get("value_today")))
    like = [x[2] for x in views if x[2] is not None and (same or x[0] != "e")]
    spread = (max(like) - min(like)) if len(like) > 1 else 0.0
    allv = [x[2] for x in views if x[2] is not None]
    I = info(r) if r.get("researched") else {"status": None, "v": None}
    g = gated(t, I) if I.get("status") else None
    pm = (u or {}).get("per_model") or []
    run = (r.get("urun") or r.get("erun") or "")[:10]
    age = (dt.date.today() - dt.date.fromisoformat(run)).days if run else None
    nu = _ui().needs_update(t, v)
    return {"t": t, "r": r, "spec": spec, "meth": meth, "evar": evar, "same": same, "views": views, "spread": spread,
            "spread_all": (max(allv) - min(allv)) if len(allv) > 1 else 0.0, "b5": None if spec else v.get("b5"), "bLR": None if spec else v.get("bLR"),
            "gated": g, "pm": pm, "run": run, "age": age, "stale": nu, "unified": bool(u),
            "cases": {k: (s.get("central") or {}) | {"probability": s.get("probability")} for k, s in ((u or {}).get("scenarios") or {}).items()}}


def _dots(views, lo=M_LO, hi=M_HI) -> str:
    pos = lambda x: (min(max(x, lo), hi) - lo) / (hi - lo) * 100  # noqa: E731
    out = []
    for k, lab, r5, _, _ in views:
        if r5 is None:
            continue
        edge = " ◂" if r5 < lo else (" ▸" if r5 > hi else "")
        out.append(f"<i class='vb {k}' style='left:{pos(r5):.1f}%' title='{_esc(lab)}: {_pc(r5)}{edge}'></i>")
    hz = f"<s class='hz' style='left:{pos(0.15):.1f}%'></s>"
    return f"<div class='vband' style='min-width:130px'>{hz}{''.join(out)}</div>"


def build_models(D: dict) -> str:
    ui = _ui()
    R = ui.READER
    rows = [r for r in D["rows"] if company_dir(r["ticker"]).exists() and (r.get("u") or r.get("e"))]
    rows = [r for r in rows if r["held"] or r.get("researched")]
    sold = {} if R else _sold()
    M = [model_row(r) for r in rows]
    nh = sum(1 for m in M if m["r"]["held"])
    nspec = sum(1 for m in M if m["spec"])
    nwide = sum(1 for m in M if not m["spec"] and m["spread"] > WIDE)
    nst = sum(1 for m in M if m["stale"])
    th = ui._hold_ctx()["th"]
    body = [phead("DCF models", f"{len(M)} models · {nh} holdings + {len(M) - nh} researched watchlist · as of <b>{ui._as_of(rows)}</b> · returns in EUR",
                  "<b>The decision number is the blend</b> (You 40 / CIO 40 / Engine 20; 80/20 with one fitted model; confidence-weighted). "
                  "The dots show where the three views disagree; colour only where it needs you. Speculative DCFs are cross-checks only: the scenario model decides."),
            kstrip([("Models", str(len(M)), "", f"{nh} holdings · {len(M) - nh} watchlist"),
                    ("Decision-grade", str(len(M) - nspec), "", f"{nspec} speculative = cross-check only"),
                    ("Wide spread > 15pp", str(nwide), "x-w" if nwide else "", "like-for-like views disagree: look first"),
                    ("Need an update", str(nst), "x-w" if nst else "", "stale run or missing facts")]),
            _views_box(ui, open_=True),
            "<div class='small mut' style='margin:-4px 0 8px'><span class='vk n'></span>You / decision model <span class='vk c'></span>CIO view "
            "<span class='vk e'></span>Engine · dot = 5y a year, one shared scale −35% to +50% (◂ ▸ = beyond the edge), tick = 15% hurdle</div>",
            "<div class='ctrls'><input id='mtQ' type='search' placeholder='Search ticker, name, sector' oninput='mtApply()'>"
            "<span class='ptab' id='mtF'>" + "".join(f"<button class='{'on' if k == 'all' else ''}' onclick=\"mtFilter('{k}',this)\">{lab}</button>"
                                                    for k, lab in (("all", f"All {len(M)}"), ("holding", "Holdings"), ("watchlist", "Watchlist"), ("wide", "Wide spread"), ("spec", "Speculative")))
            + "</span><select id='mtS' onchange='mtApply()'><option value='r'>Sort: decision 5y</option><option value='sp'>Disagreement</option>"
            "<option value='w'>Weight</option><option value='q'>Quality</option><option value='t'>Ticker</option></select><span class='cnt' id='mtCnt'></span></div>"]
    tr, det = [], []
    for m in M:
        r, v, t = m["r"], m["r"]["views"], m["t"]
        ccy = v.get("ccy") or ""
        kind = "holding" if r["held"] else "watchlist"
        if m["spec"]:
            head = "<span class='mut'>n/a · scenario model decides</span>"
        else:
            bcls = "x-b" if m["b5"] is not None and m["b5"] < th["low_line"] else ""
            head = f"<b class='{bcls}'>{_pc(m['b5'])}</b> <span class='small mut'>LR {_pc(m['bLR'])}</span>"
        if m["gated"]:
            sig = "<span class='x-b'>Gated</span>"
        elif m["spec"]:
            sig = "<span class='x-w'>Cross-check only</span>"
        elif not m["same"] and m["spread_all"] > WIDE:
            sig = "<span class='mut'>Different method</span>"
        elif m["spread"] > 0.25:
            sig = "<span class='x-b'>Disagree &gt; 25pp</span>"
        elif m["spread"] > WIDE:
            sig = "<span class='x-w'>Wide spread</span>"
        elif m["b5"] is not None and m["b5"] < th["low_line"]:
            sig = f"<span class='x-w'>Below {th['low_line']:.0%}</span>"
        else:
            sig = "<span class='mut'>—</span>"
        txt = " · ".join(f"{lab[:3]} {_pc(r5)}" for _, lab, r5, _, _ in m["views"] if r5 is not None) + f" · Δ {m['spread_all'] * 100:.1f}pp" + ("" if m["same"] else " (method)")
        stc = f"<span class='x-w'>{_esc(m['stale'])}</span>" if m["stale"] else ("fresh" if m["age"] is not None and m["age"] <= th["stale_days"] else "—")
        tag = STRUCT.get(m["meth"], "Engine only" if not m["unified"] else (m["meth"] or "—"))
        tr.append(f"<tr class='mr' data-t='{_esc(t)}' data-k='{kind}' data-spec='{1 if m['spec'] else 0}' data-wide='{1 if (not m['spec'] and m['spread'] > WIDE) else 0}' "
                  f"data-r='{'' if m['b5'] is None else m['b5']}' data-sp='{m['spread']:.4f}' data-w='{r.get('weight') or 0 if r['held'] else 0}' data-q='{v.get('q') or 0}' "
                  f"data-s='{_esc((t + ' ' + str(r.get('name')) + ' ' + str(r.get('sector'))).lower())}' onclick='mtRow(this)' style='cursor:pointer'>"
                  f"<td class='sticky'><b>{_esc(t)}</b> <a class='mdl' href='c/{_esc(t)}.html#valuation' onclick='event.stopPropagation()' title='open DCF'>DCF →</a> <span class='small mut'>{_esc(r.get('name'))}</span><div class='small mut'>{kind} · {_esc(r.get('sleeve'))} · {_esc(r.get('sector'))}"
                  + (f" · sold {_esc(sold[t])}" if t in sold else "") + "</div></td>"
                  f"<td><a class='dl' href='c/{_esc(t)}.html#valuation' onclick='event.stopPropagation()'>open DCF →</a></td>"
                  f"<td><span class='chipx{' w' if m['spec'] else ''}'>{_esc(tag)}</span></td>"
                  f"<td class='n'>{ui.nm(v.get('price'), 2)} <span class='small mut'>{_esc(ccy)}</span></td><td class='n'>{head}</td>"
                  f"<td>{_dots(m['views'])}<div class='small mut'>{_esc(txt)}</div></td><td class='n'>{ui.nm(v.get('q'), 0)}</td>"
                  f"<td class='n'>{_pc(r.get('weight')) if r['held'] else '—'}</td><td class='small'>{_esc(m['run'] or '—')}<div class='mut'>{'unified' if m['unified'] else 'engine only'} · {stc}</div></td>"
                  f"<td class='small'>{sig}</td></tr>")
        boxes = "".join(f"<div class='mbox'><b><span class='vk {k}'></span>{_esc(lab)}</b><br>Value {ui.nm(val, 2)} {_esc(ccy)} · 5y {_pc(r5)}"
                        + (f" · long-run {_pc(lr)}" if lr is not None else "") + "</div>" for k, lab, r5, lr, val in m["views"])
        bw = v.get("bw") or {}
        blend_box = ("" if m["spec"] else f"<div class='mbox'><b>Blend (decision number)</b><br>5y {_pc(m['b5'])} · weights "
                     + " / ".join(f"{k} {100 * x:.0f}" for k, x in bw.items()) + "".join(f"<br><span class='x-w'>{_esc(n)}</span>" for n in v.get("bnotes") or [])
                     + f"<br>buy below {ui.nm(v.get('bbz'), 2)} {_esc(ccy)}</div>")
        pmb = ""
        if m["pm"]:
            pmb = ("<div class='mbox'><b>Discount rate · terminal growth</b>" + "".join(
                f"<br>{_esc(x.get('model'))}{(' ' + format(x.get('weight') or 0, '.0%')) if len(m['pm']) > 1 else ''}: WACC {_pc(x.get('wacc'), 2)} · terminal growth {_pc(x.get('tgr'), 2)}"
                + (f" · TV {_pc(x.get('pv_tv_share'), 0)} of value" if x.get("pv_tv_share") is not None else "") for x in m["pm"])
                + (f"<br><span class='mut'>engine WACC {_pc(((r.get('e') or {}).get('market') or {}).get('wacc'), 2)}</span>" if r.get("e") else "") + "</div>")
        cb = ""
        if m["cases"]:
            cb = ("<div class='mbox'><b>Cases (your model)</b>" + "".join(
                f"<br>{_esc(k)} {_pc(c.get('probability'), 0)}: {ui.nm(c.get('value_today'), 2)} {_esc(ccy)} · 5y {_pc(c.get('cagr_5y_eur'))}" for k, c in m["cases"].items()) + "</div>")
        meth = f"<div class='mbox'><b>Method</b><br>{_esc(m['meth'] or 'engine')} · engine {_esc(m['evar'])}" + ("" if m["same"] else "<br><span class='mut'>engine uses a different method: the gap is method vs method</span>") + "</div>"
        det.append(f"<template id='mtd-{_esc(t)}'><div class='mgrid'>{boxes}{blend_box}{pmb}{cb}{meth}</div></template>")
    body.append("<div class='tw'><table class='mt' id='mt'><thead><tr><th class='sticky'>Name</th><th>DCF</th><th>Structure</th><th class='n'>Price</th>"
                "<th class='n'>Decision 5y</th><th>Model spread · 5y</th><th class='n'>Q</th><th class='n'>Weight</th><th>Run · staleness</th><th>Signal</th></tr></thead><tbody>"
                + "".join(tr) + "</tbody></table></div>" + "".join(det)
                + "<p class='small mut'>Click a row for each view's value, the blend, the discount rate and terminal growth, and the case values. "
                "Wide spread counts like-for-like views only; where the engine uses a different method (holdco, bank, broker, lending, roll-out) the spread is "
                "shown but tagged 'Different method'. Gated comes from the written verdict and the thesis tests, not from the model.</p>")
    return ui.page("DCF models", "".join(body), "models.html")


# ====================================================================== F. Reference builds

def builds_data() -> dict:
    from .analytics import builds
    from .sleeves import sector_group
    from .analytics import _rows_by_ticker, metrics
    bs = builds()
    rows = _rows_by_ticker()
    keys = ["current"] + [(b.get("file") or b["name"]).removesuffix(".yaml") for b in bs[1:]]
    names = {k: b["name"] for k, b in zip(keys, bs)}
    allt = sorted({t for b in bs for t in b["weights"]}, key=lambda t: -bs[0]["weights"].get(t, 0))
    tot = {k: sum(b["weights"].values()) or 1 for k, b in zip(keys, bs)}
    R = []
    for t in allt:
        r = rows.get(t) or {}
        m = metrics(t)
        R.append({"t": t, "n": r.get("name") or "", "sleeve": r.get("sleeve") or "—", "group": sector_group(r) if r else "—", "q": m.get("q"),
                  "r5": m.get("b5") if m.get("b5") is not None else m.get("user5"), "spec": r.get("sleeve") == "speculative",
                  "w": {k: b["weights"].get(t, 0) / tot[k] for k, b in zip(keys, bs)}})
    mx = max([abs(x["w"][k] - x["w"]["current"]) for x in R for k in keys] + [0.01])
    scale = math.ceil(mx * 100) / 100
    return {"keys": keys, "names": names, "rows": R, "scale": scale, "default": keys[1] if len(keys) > 1 else "current", "bs": bs}


def build_builds(D: dict) -> str:
    ui = _ui()
    R = ui.READER
    from .analytics import thresholds
    th = thresholds()
    X = builds_data()
    bs, keys = X.pop("bs"), X["keys"]
    s0 = bs[0]["stats"]
    rules = {"current": "As held today, drifted to the latest prices.",
             "quality_tilted": "Core + satellite weight shifted toward high-quality names. Speculative and unmodelled names held at exactly their current weight.",
             "return_tilted_cio": "Core + satellite weight shifted toward the CIO-view 5y return. Speculative and unmodelled names held at exactly their current weight."}
    sl = s0.get("sleeves") or {}
    defs = "".join(f"<div class='card'><b>{_esc(X['names'][k])}</b><div class='small mut' style='margin-top:4px'>{_esc(rules.get(k, b.get('note') or 'An alternative weighting'))}"
                   + (f" Core {_pc(sl.get('core'))} · satellite {_pc(sl.get('satellite'))} · speculative {_pc(sl.get('speculative'))}." if k == "current" else "")
                   + "</div></div>" for k, b in zip(keys, bs))

    def dl(x, base, good_up=True, unit="pp", scale=100, d=1):
        if x is None or base is None:
            return ""
        dv = (x - base) * scale
        if abs(dv) < 0.05:
            return f" <span class='small mut'>±0.0{unit}</span>"
        good = (dv > 0) == good_up
        return f" <span class='small {'x-g' if good else 'x-b'}'>{dv:+.{d}f}{unit}</span>"
    cards = []
    for k, b in zip(keys, bs):
        s = b["stats"]
        cur = k == "current"
        lg = s.get("largest") or {}
        lgt = lg.get("ticker")
        alert = None
        if not R and lgt:
            from .sleeves import suggest
            try:
                from .analytics import holdings
                pr = next((p for p in holdings()["positions"] if p["ticker"] == lgt), None)
                alert = ((suggest(lgt, pr).get("size_ref") or {}).get("alert")) if pr else None
            except Exception:  # noqa: BLE001
                alert = None
        over = alert is not None and lg.get("weight", 0) > alert
        cards.append(f"<button class='bcard' data-b='{k}' onclick=\"bdSel('{k}')\"><div class='l small mut'>{_esc(X['names'][k])}</div>"
                     f"<div style='font-size:24px;font-weight:740'>{_pc(s.get('b5_ex_spec'))} <span class='small mut'>blended 5y ex-speculative</span></div>"
                     + ("" if cur else dl(s.get("b5_ex_spec"), s0.get("b5_ex_spec")))
                     + f"<div class='kvr'><span>Weighted quality (all names)</span><b>{ui.nm(s.get('q'), 1)}{'' if cur else dl(s.get('q'), s0.get('q'), True, ' pts', 1)}</b></div>"
                     f"<div class='kvr'><span>Top 5 / Top 10</span><b>{_pc(s.get('top5'), 1)} / {_pc(s.get('top10'), 1)}{'' if cur else ' <span class=small>top10</span>' + dl(s.get('top10'), s0.get('top10'), False)}</b></div>"
                     f"<div class='kvr'><span>Effective names</span><b>{ui.nm(s.get('hhi_eff_n'), 1)}{'' if cur else dl(s.get('hhi_eff_n'), s0.get('hhi_eff_n'), True, ' names', 1)}</b></div>"
                     f"<div class='kvr'><span>Speculative share</span><b>{_pc(s.get('spec_share'))}{'' if cur else dl(s.get('spec_share'), s0.get('spec_share'), False)}</b></div>"
                     f"<div class='kvr'><span>Largest name</span><b class='{'x-w' if over else ''}'>{_esc(lgt)} {_pc(lg.get('weight'))}{' · over its ' + _pc(alert, 0) + ' alert' if over else ''}</b></div>"
                     f"<div class='kvr'><span>One-way turnover</span><b>{'—' if cur else ui.nm(b['turnover'] * 100, 1) + 'pp'}</b></div></button>")
    # scatter: x = weighted Q, y = blended 5y ex-spec, size = top-10
    pts = [(k, b["stats"].get("q"), b["stats"].get("b5_ex_spec"), b["stats"].get("top10")) for k, b in zip(keys, bs) if b["stats"].get("q") is not None and b["stats"].get("b5_ex_spec") is not None]
    sc = ""
    if pts:
        W, H, P = 520, 280, 48
        qx = [p[1] for p in pts]
        ry = [p[2] for p in pts]
        x0, x1 = math.floor(min(qx) - 0.5), math.ceil(max(qx) + 0.5)
        y0, y1 = math.floor(min(ry) * 100 - 0.5) / 100, math.ceil(max(ry) * 100 + 0.5) / 100
        Xf = lambda v: P + (v - x0) / ((x1 - x0) or 1) * (W - P - 16)  # noqa: E731
        Yf = lambda v: H - 36 - (v - y0) / ((y1 - y0) or 1) * (H - 70)  # noqa: E731
        g = []
        for gx in range(int(x0), int(x1) + 1):
            g.append(f"<line x1='{Xf(gx):.1f}' y1='18' x2='{Xf(gx):.1f}' y2='{H - 36}' stroke='var(--line)'/><text x='{Xf(gx):.1f}' y='{H - 20}' fill='var(--mut)' font-size='10' text-anchor='middle'>{gx}</text>")
        yy = y0
        while yy <= y1 + 1e-9:
            g.append(f"<line x1='{P}' y1='{Yf(yy):.1f}' x2='{W - 16}' y2='{Yf(yy):.1f}' stroke='var(--line)'/><text x='{P - 6}' y='{Yf(yy) + 3:.1f}' fill='var(--mut)' font-size='10' text-anchor='end'>{yy * 100:.0f}%</text>")
            yy += 0.01
        cols = ["#8b949e", "#3fb950", "#5aa9ff", "#c084fc", "#d29922"]
        for i, (k, q, r5, t10) in enumerate(pts):
            rad = 7 + max(0, (t10 or 0) * 100 - 45) * 0.6
            g.append(f"<circle data-b='{k}' cx='{Xf(q):.1f}' cy='{Yf(r5):.1f}' r='{rad:.1f}' fill='{cols[i % 5]}' fill-opacity='.28' stroke='{cols[i % 5]}' stroke-width='1.2'/>"
                     f"<text x='{Xf(q):.1f}' y='{Yf(r5) - rad - 5:.1f}' fill='var(--fg)' font-size='11' text-anchor='middle'>{_esc(X['names'][k])}</text>"
                     f"<text x='{Xf(q):.1f}' y='{Yf(r5) + rad + 13:.1f}' fill='var(--mut)' font-size='10' text-anchor='middle'>top10 {(t10 or 0) * 100:.1f}%</text>")
        g.append(f"<text x='{W / 2}' y='{H - 4}' fill='var(--mut)' font-size='11' text-anchor='middle'>Weighted quality (pts) →</text>"
                 f"<text x='12' y='{H / 2}' fill='var(--mut)' font-size='11' text-anchor='middle' transform='rotate(-90 12 {H / 2})'>Blended 5y ex-spec →</text>")
        sc = f"<svg id='bdScatter' viewBox='0 0 {W} {H}' width='100%'>{''.join(g)}</svg>"
    th_ = ("<thead><tr><th>Name</th><th>Sleeve</th><th class='n'>Q</th><th class='n'>Blended 5y</th><th class='n'>Current</th><th class='n' id='bdTh'></th>"
           f"<th class='n'>Change</th><th>Weight change (shared ±{X['scale'] * 100:.0f}pp scale)</th></tr></thead>")
    # the full metric table (today's page), collapsed
    old = ui.build_builds_table(D)
    body = [phead("Reference builds", f"{len(X['rows'])} names · as of <b>{ui._as_of([r for r in D['rows'] if r['held']])}</b> · reference only, not planned trades",
                  "<b>What this answers:</b> what the same names look like tilted toward quality or toward expected return, and what each tilt costs in "
                  "concentration and turnover. Speculative weights never move. Comparisons on the same models, not recommendations."),
            f"<div class='bcards'>{defs}</div>", f"<div class='bcards'>{''.join(cards)}</div>",
            "<div class='sgrid2'><div class='card'><h3>Trade-off: return vs quality</h3><div class='small mut'>Bubble size = top-10 concentration. Up and right is better; bigger is more concentrated.</div>"
            f"{sc}</div><div class='card'><h3>Allocation · <span id='bdDT'></span></h3><div class='ptab' id='bdP' style='margin:4px 0 8px'><button class='on' onclick=\"bdPart('sleeve',this)\">Sleeve</button>"
            "<button onclick=\"bdPart('group',this)\">Sector group</button></div><div style='display:flex;gap:16px;align-items:center;flex-wrap:wrap'><div id='bdD'></div><div id='bdL' style='flex:1;min-width:180px'></div></div></div></div>",
            "<div class='ctrls'><input id='bdQ' type='search' placeholder='Filter ticker or name' oninput='bdTable()'><select id='bdS' onchange='bdTable()'>"
            "<option value='chg'>Sort: biggest change</option><option value='cur'>Current weight</option><option value='q'>Quality</option><option value='r'>Blended 5y</option></select>"
            "<span class='cnt' id='bdCnt'></span></div>",
            f"<div class='tw'><table>{th_}<tbody id='bdTb'></tbody></table></div>",
            "<p class='small mut'>Blended 5y = You 40 / CIO 40 / Engine 20 (80/20 with one fitted model), confidence-weighted; the build headline excludes "
            "speculative names, which show “scen.” (their scenario model is their lens). Turnover = one-way = half the sum of absolute weight changes. "
            "Delta colour means better or worse, not up or down: higher return, quality and effective names are green; higher concentration and "
            "speculative share are red. Adds (blue) and trims (amber) are neutral.</p>",
            f"<details class='adv'><summary>All metrics</summary>{old}</details>",
            f"<script>window.BD={json.dumps(X, default=str)};</script>"]
    return ui.page("Builds", "".join(body), "builds.html")
