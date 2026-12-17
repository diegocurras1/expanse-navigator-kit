"""Home-screen app (PWA) pieces for the dashboard and the Navigator Edition (2026-12-17).

    manifest.webmanifest   app name, colours, icons; makes "Add to Home Screen" open full screen without the browser bar
    sw.js                  service worker: network first (fresh when online), saved copy when offline or slow; never caches
                           Excel files or the local server API; the cache name changes every build, so old copies are dropped
    assets/icon-*.png      app icons (blue compass = Navigator Edition, green = the owner's private dashboard)

The service worker only runs on https (Cloudflare Pages). Opened as file:// or on the local server nothing changes.
Navigator pages stay encrypted in the cache: the service worker stores what the server sends (StatiCrypt pages).
"""
from __future__ import annotations

import json
import secrets
import datetime as dt
from pathlib import Path

BG = "#0b0e14"
ACCENT = {"reader": "#4f8cff", "private": "#22c55e"}
ICON_SIZES = (180, 192, 512)


def head_tags(pre: str, reader: bool) -> str:
    """<head> tags for every page (relative paths; the Navigator login template has its own absolute copy)."""
    return (f"<link rel='manifest' href='{pre}manifest.webmanifest'><meta name='theme-color' content='{BG}'>"
            f"<link rel='apple-touch-icon' href='{pre}assets/icon-180.png'><link rel='icon' type='image/png' href='{pre}assets/icon-192.png'>"
            "<meta name='apple-mobile-web-app-capable' content='yes'><meta name='mobile-web-app-capable' content='yes'>"
            "<meta name='apple-mobile-web-app-status-bar-style' content='black-translucent'>"
            f"<meta name='apple-mobile-web-app-title' content='{'Navigator' if reader else 'Expanse'}'>")


REGISTER_JS = ("if('serviceWorker' in navigator&&location.protocol==='https:'){var xfR=function(){"
               "navigator.serviceWorker.register((window.EF_PRE||'')+'sw.js').catch(function(){})};"
               "document.readyState==='complete'?xfR():window.addEventListener('load',xfR)}")


def _icon(size: int, color: str):
    from PIL import Image, ImageDraw
    s = 4                                                     # supersample for smooth edges
    W = size * s
    im = Image.new("RGB", (W, W), BG)
    d = ImageDraw.Draw(im)
    c = W / 2
    r = W * 0.30                                              # art inside the maskable safe zone (80%)
    d.ellipse([c - r, c - r, c + r, c + r], outline=color, width=int(W * 0.035))
    # four-point compass star
    L, w = W * 0.25, W * 0.055
    d.polygon([(c, c - L), (c + w, c), (c, c + L), (c - w, c)], fill=color)
    d.polygon([(c - L * 0.62, c), (c, c - w * 0.8), (c + L * 0.62, c), (c, c + w * 0.8)], fill="#e8ecf3")
    d.ellipse([c - w * 0.55, c - w * 0.55, c + w * 0.55, c + w * 0.55], fill=BG)
    return im.resize((size, size), Image.LANCZOS)


def write(out: Path, reader: bool, precache: list[str]) -> list[str]:
    """Write manifest, icons and sw.js into a site folder. `precache` = relative URLs saved at install (no company
    pages in the Navigator: their names are tickers and sw.js is a public file). Returns the files written."""
    kind = "reader" if reader else "private"
    color = ACCENT[kind]
    (out / "assets").mkdir(parents=True, exist_ok=True)
    files = []
    for n in ICON_SIZES:
        p = out / "assets" / f"icon-{n}.png"
        _icon(n, color).save(p, optimize=True)
        files.append(str(p.relative_to(out)))
    name = "Expanse Navigator Edition" if reader else "Expanse Navigator (private)"
    man = {"name": name, "short_name": "Navigator" if reader else "Expanse", "start_url": "./", "scope": "./",
           "display": "standalone", "background_color": BG, "theme_color": BG,
           "icons": [{"src": f"assets/icon-{n}.png", "sizes": f"{n}x{n}", "type": "image/png", "purpose": "any maskable"}
                     for n in (192, 512)]}
    (out / "manifest.webmanifest").write_text(json.dumps(man, indent=1))
    version = dt.datetime.now().strftime("%Y%m%d%H%M%S") + "-" + secrets.token_hex(3)
    (out / "sw.js").write_text(SW.replace("__V__", f"xf-{kind}-{version}").replace("__SAVE__", json.dumps(precache)))
    return files + ["manifest.webmanifest", "sw.js"]


# Network first with a 3.5 s fallback to the saved copy. Cloudflare Pages redirects /x.html to /x, so cache keys are
# normalised (no .html, no index) and redirected responses are re-wrapped (a redirected response cannot answer a navigation).
SW = r"""const CACHE='__V__';const SAVE=__SAVE__;
const skip=u=>u.origin!==location.origin||/\/xlsx\/|\/api\/|\.xlsx$/i.test(u.pathname);
const key=u=>{let p=u.pathname.replace(/\/index\.html$/,'/').replace(/\.html$/,'');return new Request(u.origin+p)};
const clean=r=>r.redirected?r.blob().then(b=>new Response(b,{status:r.status,statusText:r.statusText,headers:r.headers})):Promise.resolve(r);
self.addEventListener('install',e=>{e.waitUntil(caches.open(CACHE).then(c=>Promise.all(SAVE.map(p=>{const u=new URL(p,self.location);
 return fetch(u,{credentials:'same-origin'}).then(r=>r.ok?clean(r).then(x=>c.put(key(u),x)):null).catch(()=>null)}))).then(()=>self.skipWaiting()))});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k.startsWith('xf-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim()))});
self.addEventListener('fetch',e=>{const r=e.request;if(r.method!=='GET')return;const u=new URL(r.url);if(skip(u))return;
 e.respondWith((async()=>{const c=await caches.open(CACHE);const k=key(u);
  const net=fetch(r).then(async x=>{if(x.ok&&x.type==='basic'){const y=await clean(x.clone());await c.put(k,y)}return x});
  const timer=new Promise(res=>setTimeout(()=>res(null),3500));
  try{const first=await Promise.race([net,timer]);if(first)return first;const hit=await c.match(k);return hit||await net}
  catch(_){const hit=await c.match(k);return hit||Response.error()}})())});
"""
