"""Local UI server: `uv run expanse ui --serve` -> http://127.0.0.1:8765

Standard library only. Serves the generated ui/ folder and a small JSON API that runs ONLY allowlisted actions
(no arbitrary commands; tickers validated against holdings/watchlist; free text only as an agent prompt argument).

  GET  /api/ping                     -> {"ok": true, "serve": true}
  GET  /api/jobs                     -> job list (status, duration, tail of log)
  GET  /api/jobs/<id>                -> job with full log
  POST /api/run   {action, ticker?, period?, note?, name?, decision?}  -> {"id": ...}

Engine jobs (seconds) run immediately in a worker; agent jobs (OpenCode `opencode run`) are serialised: one at a
time, queued otherwise. The page asks for confirmation before any agent job. Bound to 127.0.0.1 only.
Phase 6 (LAN / phone access with a PIN) is not implemented yet - see HOWTO.md "Backlog".
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import yaml

from .io import root

PORT = 8765
# per-process secret: every POST must carry it (X-Expanse-Token). Other websites cannot read it (no CORS headers are
# sent, so /api/ping is unreadable cross-origin) and a JSON POST with a custom header from another origin needs a
# CORS pre-flight that this server never answers. Host header is checked too (blocks DNS-rebinding).
TOKEN = uuid.uuid4().hex
_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
_LOCK = threading.Lock()
_AGENT_LOCK = threading.Lock()
JOBS: dict[str, dict] = {}
ORDER: list[str] = []


def _tickers() -> set[str]:
    h = yaml.safe_load((root() / "portfolio" / "holdings.yaml").read_text())
    return {p["ticker"] for p in h["positions"] + (h.get("watchlist") or []) + (h.get("candidates") or [])}


def _uv() -> list[str]:
    uv = shutil.which("uv") or "/opt/homebrew/bin/uv"
    return [uv, "run", "expanse"]


def _opencode() -> str:
    return shutil.which("opencode") or "/opt/homebrew/bin/opencode"


_SAFE = re.compile(r"^[\w .,:;/()+%&'\-–—?!=<>#@\"\n]{0,600}$")


def _clean(s: str | None, what: str) -> str:
    s = (s or "").strip()
    if not _SAFE.match(s):
        raise ValueError(f"{what}: unsupported characters")
    return s


# action -> (kind, builder(args) -> argv, label)
def _actions():
    E = _uv()
    oc = _opencode()

    def agent(prompt: str, title: str):
        return [oc, "run", "--auto", "--agent", "cio", "--title", title, prompt]
    return {
        # engine (fast)
        "refresh_all":   ("engine", lambda a: E + ["refresh", "--all"], "Refresh prices + models (all)"),
        "refresh":       ("engine", lambda a: E + ["refresh", a["ticker"]], "Refresh price + unified model"),
        "engine_run":    ("engine", lambda a: E + ["refresh", a["ticker"], "--engine"], "Refresh price + unified + engine rerun"),
        "perf":          ("engine", lambda a: E + ["perf", "--force"], "Update performance"),
        "gsheet_all":    ("engine", lambda a: E + ["gsheet", "--all", "--rerun"], "Re-read your sheets"),
        "rebuild":       ("engine", lambda a: E + ["ui"], "Rebuild dashboard"),
        "stress":        ("engine", lambda a: E + ["pstress"], "Recompute portfolio stress"),
        "calendar":      ("engine", lambda a: E + ["calendar", "--force"], "Update earnings calendar"),
        "backup":        ("engine", lambda a: E + ["backup", "--now"], "Back up to GitHub"),
        "news":          ("engine", lambda a: E + ["news", "--force"], "Refresh news (all)"),
        "corner":        ("engine", lambda a: E + ["corner"], "Build Portfolio Corner draft"),
        "news_some":     ("engine", lambda a: E + ["news", "--tickers", *a["tickers"]], "Refresh news"),
        "outcomes":      ("engine", lambda a: E + ["outcomes", a["ticker"]], "Rerun outcome tree"),
        "outcomes_all":  ("engine", lambda a: E + ["outcomes", *__import__("expanse.settings", fromlist=["x"]).speculative_tickers()], "Rerun outcome trees"),
        "decide":        ("engine", lambda a: E + ["decide", a["ticker"], a["decision"], a["name"]] + (["--note", a["note"]] if a.get("note") else []),
                          "Decision on proposal"),
        "decide_many":   ("engine", lambda a: E + ["decide", a["ticker"], a["decision"], *a["names"]] + (["--note", a["note"]] if a.get("note") else []),
                          "Decisions (all for this name)"),
        # agents (OpenCode), one at a time
        "agent_dcf":      ("agent", lambda a: agent(f"/dcf {a['ticker']} {a.get('note') or ''}".strip(), f"UI /dcf {a['ticker']}"), "DCF-only refresh (agent)"),
        "agent_earnings": ("agent", lambda a: agent(f"/earnings {a['ticker']} {a['period']} {a.get('note') or ''}".strip(), f"UI /earnings {a['ticker']} {a['period']}"), "Earnings review (agent)"),
        "agent_rerun":    ("agent", lambda a: agent(f"/rerun {a['ticker']} {a.get('note') or ''}".strip(), f"UI /rerun {a['ticker']}"), "Re-model (agent)"),
        "agent_dd":       ("agent", lambda a: agent(f"/dd {a['ticker']} {a.get('note') or ''}".strip(), f"UI /dd {a['ticker']}"), "Full DD (agent)"),
        "agent_news":     ("agent", lambda a: agent(
            f"News check for {a['ticker']}: {a.get('note') or ''}. Read the item (follow the link or the filing in companies/{a['ticker']}/sources), "
            f"then add a dated section '## {time.strftime('%Y-%m-%d')} news: <title>' to companies/{a['ticker']}/research.md with: what happened (facts, "
            f"cited), what it means for the thesis and which monitors.yaml tests it touches (fill a reading if it is one), and whether it changes "
            f"anything before the next earnings review (decision rules: act only at earnings / quarterly reviews). Do not change any model. "
            f"Keep it under 200 words.", f"UI news {a['ticker']}"), "Explain news (agent)"),
        "agent_fit":      ("agent", lambda a: agent(
            f"Write a fit memo for {a['ticker']}: compare with the lowest-ranked holdings using quality, three-view returns, qualitative thesis, "
            f"diversification and speculative; recommend size (profile.yaml sizing references) and funding source (funding order). Save it to "
            f"companies/{a['ticker']}/fit_memo.md with today's date. {a.get('note') or ''}".strip(), f"UI fit memo {a['ticker']}"), "Fit memo (agent)"),
    }


def _item_names(t: str) -> set[str]:
    p = root() / "companies" / t / "unified.yaml"
    if not p.exists():
        return set()
    u = yaml.safe_load(p.read_text()) or {}
    return {str(c.get("name")) for c in u.get("contrast") or [] if c.get("name")}


def _validate(a: dict) -> dict:
    acts = _actions()
    if a.get("action") not in acts:
        raise ValueError(f"unknown action {a.get('action')!r}")
    out = {"action": a["action"]}
    if a["action"] != "news_some" and ("ticker" in a or a["action"] not in ("refresh_all", "perf", "gsheet_all", "rebuild", "stress", "calendar", "outcomes_all", "backup", "news")):
        t = str(a.get("ticker") or "").upper()
        if t not in {x.upper() for x in _tickers()}:
            raise ValueError(f"unknown ticker {t!r}")
        out["ticker"] = next(x for x in _tickers() if x.upper() == t)
    if a["action"] == "agent_earnings":
        p = str(a.get("period") or "")
        if not re.match(r"^Q[1-4]-20\d\d$", p):
            raise ValueError("period must look like Q3-2026")
        out["period"] = p
    if a["action"] in ("decide", "decide_many"):
        if a.get("decision") not in ("accepted", "rejected", "reset"):
            raise ValueError("decision must be accepted|rejected|reset")
        out["decision"] = a["decision"]
        # proposal names are validated against the company's own items (exact match), not by a character filter:
        # they are passed as argv (never through a shell), and names contain ×, −, →, ~, $ …
        known_names = _item_names(out["ticker"])
        req = [a.get("name")] if a["action"] == "decide" else (a.get("names") or [])
        if not isinstance(req, list) or not 1 <= len(req) <= 20:
            raise ValueError("names: 1–20 proposals")
        missing = [str(x) for x in req if str(x) not in known_names]
        if missing:
            raise ValueError(f"{out['ticker']}: no such item(s): {'; '.join(missing)[:200]}")
        if a["action"] == "decide":
            out["name"] = str(req[0])
        else:
            out["names"] = [str(x) for x in req]
    if a["action"] == "news_some":
        tl = a.get("tickers") or ([a["ticker"]] if a.get("ticker") else [])
        if not isinstance(tl, list) or not tl or len(tl) > 60:
            raise ValueError("tickers: choose 1–60 names")
        known = {x.upper(): x for x in _tickers()}
        bad = [str(x) for x in tl if str(x).upper() not in known]
        if bad:
            raise ValueError(f"unknown ticker(s): {', '.join(bad)}")
        out["tickers"] = sorted({known[str(x).upper()] for x in tl})
        out.pop("ticker", None)
    if a.get("note"):
        out["note"] = _clean(a.get("note"), "note")
    return out


def _run_job(jid: str):
    j = JOBS[jid]
    kind, build, _ = _actions()[j["args"]["action"]]
    argv = build(j["args"])
    lock = _AGENT_LOCK if kind == "agent" else None
    if lock:
        j["status"] = "queued"
        lock.acquire()
    try:
        j["status"] = "running"
        j["started"] = time.time()
        j["cmd"] = " ".join(argv[:6]) + (" …" if len(argv) > 6 else "")
        env = {**os.environ, "PATH": "/opt/homebrew/bin:" + os.environ.get("PATH", "")}
        if j["args"]["action"] != "rebuild":
            env["EXPANSE_NO_UI"] = "1"
        p = subprocess.Popen(argv, cwd=root(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, bufsize=1)
        j["pid"] = p.pid
        for line in p.stdout:
            j["log"].append(line.rstrip("\n"))
            if len(j["log"]) > 4000:
                del j["log"][:1000]
        rc = p.wait()
        j["rc"] = rc
        j["status"] = "done" if rc == 0 else "failed"
    except Exception as e:  # noqa: BLE001
        j["log"].append(f"ERROR {e}")
        j["status"] = "failed"
    finally:
        j["ended"] = time.time()
        if lock:
            lock.release()
    # rebuild the dashboard after every job (quietly)
    if j["args"]["action"] != "rebuild":
        try:
            r = subprocess.run(_uv() + ["ui"], cwd=root(), capture_output=True, text=True,
                               env={**os.environ, "PATH": "/opt/homebrew/bin:" + os.environ.get("PATH", "")})
            j["log"].append("[dashboard rebuilt]" if r.returncode == 0 else "[dashboard rebuild failed] " + r.stderr[-300:])
        except Exception as e:  # noqa: BLE001
            j["log"].append(f"[dashboard rebuild failed] {e}")
    _persist()


def _persist():
    d = root() / "portfolio" / "jobs"
    d.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        last = [JOBS[i] for i in ORDER[-50:]]
    (d / "jobs.json").write_text(json.dumps([{k: v for k, v in j.items() if k != "log"} | {"log_tail": j["log"][-40:]} for j in last],
                                            indent=1, default=str))


def submit(a: dict) -> str:
    args = _validate(a)
    kind, _, label = _actions()[args["action"]]
    jid = time.strftime("%H%M%S") + "-" + uuid.uuid4().hex[:4]
    with _LOCK:
        JOBS[jid] = {"id": jid, "args": args, "kind": kind, "label": label + (f" · {args['ticker']}" if args.get("ticker") else (f" · {', '.join(args['tickers'][:6])}{'…' if len(args['tickers']) > 6 else ''}" if args.get("tickers") else "")),
                     "status": "queued", "log": [], "created": time.time()}
        ORDER.append(jid)
    threading.Thread(target=_run_job, args=(jid,), daemon=True).start()
    return jid


def _job_view(j: dict, full=False) -> dict:
    now = time.time()
    dur = (j.get("ended") or now) - j["started"] if j.get("started") else None
    return {k: j.get(k) for k in ("id", "label", "kind", "status", "rc", "cmd", "args")} | {
        "duration": dur, "log": j["log"] if full else j["log"][-12:]}


class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(root() / "ui"), **k)

    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        b = json.dumps(obj, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def end_headers(self):
        if self.path.endswith(".html") or self.path.endswith("/"):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _host_ok(self) -> bool:
        return (self.headers.get("Host") or "") in _HOSTS

    def do_GET(self):
        if not self._host_ok():
            return self._json({"error": "bad host"}, 403)
        if self.path == "/api/ping":
            return self._json({"ok": True, "serve": True, "agent_busy": _AGENT_LOCK.locked(), "token": TOKEN})
        if self.path == "/api/jobs":
            with _LOCK:
                js = [_job_view(JOBS[i]) for i in ORDER[-30:]][::-1]
            return self._json({"jobs": js, "agent_busy": _AGENT_LOCK.locked()})
        m = re.match(r"^/api/jobs/([\w-]+)$", self.path)
        if m:
            j = JOBS.get(m.group(1))
            return self._json(_job_view(j, True) if j else {"error": "not found"}, 200 if j else 404)
        return super().do_GET()

    def do_POST(self):
        if self.path.startswith("/api/") and _CODE_STAMP is not None and _code_stamp() > _CODE_STAMP:
            # reply first (the page retries automatically), then restart on current code
            self._json({"error": "server updated: reloading, retry in a moment", "retry": True}, 503)
            threading.Thread(target=lambda: (time.sleep(0.3), _reload_if_stale()), daemon=True).start()
            return
        if self.path not in ("/api/run", "/api/holdings/preview", "/api/holdings/save", "/api/holdings/upload", "/api/holdings/parsetext"):
            return self._json({"error": "not found"}, 404)
        # same-origin only (no CSRF from other sites): host, origin, token and JSON content type
        origin = self.headers.get("Origin") or ""
        host = self.headers.get("Host") or ""
        if not self._host_ok() or (origin and not origin.endswith("//" + host)):
            return self._json({"error": "cross-origin request refused"}, 403)
        if self.headers.get("X-Expanse-Token") != TOKEN:
            return self._json({"error": "missing or stale token: reload the page"}, 403)
        if self.path == "/api/holdings/upload":
            return self._upload()
        if not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return self._json({"error": "JSON only"}, 415)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            a = json.loads(self.rfile.read(min(n, 200000)) or b"{}")
            if self.path.startswith("/api/holdings/"):
                return self._json(_holdings_api(self.path.rsplit("/", 1)[1], a))
            jid = submit(a)
            return self._json({"id": jid})
        except Exception as e:  # noqa: BLE001
            return self._json({"error": str(e)}, 400)

    def _upload(self):
        """Raw image body (Content-Type image/*), max 15 MB -> OCR -> parsed edits (nothing is saved)."""
        ct = self.headers.get("Content-Type") or ""
        if not ct.startswith("image/"):
            return self._json({"error": "send an image (png / jpg)"}, 415)
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > 15_000_000:
            return self._json({"error": "image too large (max 15 MB)"}, 413)
        ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/heic": ".heic"}.get(ct.split(";")[0], ".png")
        d = root() / "portfolio" / "screenshots"
        d.mkdir(parents=True, exist_ok=True)
        f = d / f"holdings_upload_{time.strftime('%Y-%m-%d_%H%M%S')}{ext}"
        f.write_bytes(self.rfile.read(n))
        try:
            from .holdings_io import parse_image
            edits, bad, cash, txt = parse_image(f)
            return self._json({"edits": edits, "unmatched": bad, "cash": cash, "file": f.name, "ocr": txt[:4000]})
        except Exception as e:  # noqa: BLE001
            return self._json({"error": f"OCR failed: {e}"}, 400)


def _holdings_api(op: str, a: dict) -> dict:
    """preview: {edits, full?, cash?, as_of?, normalise?} -> diff + warnings + new table. save: same + reason -> writes."""
    from . import holdings_io as HI
    if op == "parsetext":
        txt = str(a.get("text") or "")[:20000]
        edits, bad, cash = HI.parse_text(txt)
        return {"edits": edits, "unmatched": bad, "cash": cash}
    edits = a.get("edits") or []
    for e in edits:
        e["ticker"] = _clean(str(e.get("ticker") or ""), "ticker").upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9.\-]{0,11}", e["ticker"]):
            raise ValueError(f"bad ticker {e['ticker']!r}")
        if e.get("weight") is not None:
            e["weight"] = float(e["weight"])
            if not 0 <= e["weight"] <= 1:
                raise ValueError(f"{e['ticker']}: weight must be a fraction 0–1")
        for f_ in ("name", "sleeve", "country", "sector", "yf_symbol", "listing", "note", "ccy"):
            if e.get(f_):
                e[f_] = _clean(str(e[f_]), f_)
        for f_ in ("price", "avg_cost"):
            if e.get(f_) in ("", None):
                e.pop(f_, None)
            else:
                e[f_] = float(e[f_])
        if e.get("sleeve") and e["sleeve"] not in ("core", "satellite", "speculative"):
            raise ValueError("sleeve must be core | satellite | speculative")
    cash = a.get("cash")
    as_of = a.get("as_of") or None
    if as_of and not re.fullmatch(r"20\d\d-\d\d-\d\d", as_of):
        raise ValueError("as_of must be YYYY-MM-DD")
    old = HI.raw()
    new, warn, notes = HI.apply_edits(edits, as_of=as_of, cash=None if cash in (None, "") else float(cash), full=bool(a.get("full")))
    if a.get("normalise"):
        new = HI.normalise(new)
        warn = [w for w in warn if "sum to" not in w]
    ch = HI.diff(old, new)
    tot = sum(float(p["weight"]) for p in new["positions"]) + float(new.get("cash") or 0)
    out = {"changes": ch, "warnings": warn, "notes": notes, "total": tot,
           "positions": [{"ticker": p["ticker"], "name": p.get("name"), "weight": p["weight"], "sleeve": p.get("sleeve")} for p in new["positions"]],
           "cash": new.get("cash"), "as_of": new["as_of"]}
    if op == "save":
        if not ch:
            return {**out, "saved": False, "msg": "nothing changed"}
        sp = HI.write(new, _clean(a.get("reason") or "edited in the dashboard", "reason"), ch, edits=edits, old=old)
        threading.Thread(target=_after_holdings_save, daemon=True).start()
        out.update(saved=True, snapshot=sp.name)
    return out


def _after_holdings_save():
    """Drift + performance + stress + rebuild after a holdings change (quietly, in the background)."""
    env = {**os.environ, "PATH": "/opt/homebrew/bin:" + os.environ.get("PATH", ""), "EXPANSE_NO_UI": "1"}
    for cmd in (["perf", "--force"], ["pstress"], ["ui"]):
        subprocess.run(_uv() + cmd, cwd=root(), capture_output=True, env=env if cmd != ["ui"] else {**env, "EXPANSE_NO_UI": ""})


# ------------------------------------------------------------------ self-reload when the code changes
_CODE_STAMP = None


def _code_stamp() -> float:
    d = Path(__file__).parent
    return max((p.stat().st_mtime for p in d.glob("*.py")), default=0.0)


def _reload_if_stale():
    """Restart this server process when its own code changed since it started, but only when no job is running.
    Jobs already run the CLI in a fresh subprocess (always current code); this keeps action validation and the
    argument layout in sync with that code."""
    global _CODE_STAMP
    if _CODE_STAMP is None or _code_stamp() <= _CODE_STAMP:
        return False
    with _LOCK:
        busy = any(JOBS[i]["status"] in ("queued", "running") for i in ORDER)
    if busy:
        return False
    print("code changed: restarting the dashboard server", flush=True)
    os.environ["EXPANSE_SKIP_INITIAL_BUILD"] = "1"
    os.execv(sys.executable, [sys.executable, "-m", "expanse.cli", "ui", "--serve", "--no-open", "--port", str(_PORT)])
    return True


_PORT = PORT


def serve(port: int = PORT, open_browser: bool = True):
    from .ui import build
    global _HOSTS, _CODE_STAMP, _PORT
    _HOSTS = {f"127.0.0.1:{port}", f"localhost:{port}"}
    _CODE_STAMP, _PORT = _code_stamp(), port
    if os.environ.pop("EXPANSE_SKIP_INITIAL_BUILD", None) != "1":
        try:
            build()
        except Exception as e:  # noqa: BLE001
            print(f"initial build failed ({e}); serving existing pages")
    else:
        threading.Thread(target=lambda: (time.sleep(2), subprocess.run(_uv() + ["ui"], cwd=root(), capture_output=True)), daemon=True).start()
    ThreadingHTTPServer.allow_reuse_address = True
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    url = f"http://127.0.0.1:{port}/"
    print(f"Expanse UI serving at {url}  (Ctrl-C to stop; localhost only; allowlisted actions)")
    if open_browser:
        import webbrowser
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("stopped")


# ------------------------------------------------------------------ always-on (macOS launchd)

LABEL = "com.expanseflow.ui"


def _plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def install_service(port: int = PORT) -> str:
    from .backup import _launchd_log
    """Start the dashboard server at login and keep it running (user LaunchAgent; no admin rights)."""
    uv = shutil.which("uv") or "/opt/homebrew/bin/uv"
    logd = root() / "portfolio" / "jobs"
    logd.mkdir(parents=True, exist_ok=True)
    from .backup import _launchd_log
    _ll = _launchd_log("server")
    plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>{LABEL}</string>
  <key>ProgramArguments</key><array><string>/bin/sh</string><string>-c</string>
    <string>cd "{root()}" &amp;&amp; exec "{uv}" run expanse ui --serve --no-open --port {port}</string></array>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string></dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>20</integer>
  <key>StandardOutPath</key><string>{_ll}</string>
  <key>StandardErrorPath</key><string>{_ll}</string>
</dict></plist>
"""
    p = _plist_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", str(p)], capture_output=True)
    p.write_text(plist)
    r = subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(p)], capture_output=True, text=True)
    if r.returncode != 0:
        return f"wrote {p} but launchctl failed: {r.stderr.strip()}"
    return f"installed {p}: dashboard always at http://127.0.0.1:{port}/ (starts at login, restarts if it stops). Log: {_launchd_log('server')}"


def uninstall_service() -> str:
    p = _plist_path()
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", str(p)], capture_output=True)
    if p.exists():
        p.unlink()
    return f"removed {p}; start manually with `uv run expanse ui --serve`"
