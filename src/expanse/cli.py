"""`expanse` command-line interface (agents call this; all maths lives here)."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import sys
from pathlib import Path

import yaml

from . import changelog as cl
from . import data, portfolio
from .excel import write_workbook
from .io import company_dir, load_assumptions, load_quality, root
from .quality import speculative_score, quality_score, ranking_score
from .report import pct, render
from .reverse_dcf import reverse_dcf
from .scenarios import run_valuation


def _p(obj):
    print(json.dumps(obj, indent=2, default=str))


def cmd_validate(args):
    a = load_assumptions(args.ticker)
    q = load_quality(args.ticker)
    print(f"OK assumptions.yaml ({a.variant}, {len(a.scenarios)} scenarios, {len(a.risks)} risks)")
    print("OK quality.yaml" if q else "WARN no quality.yaml")


def _run_dir(ticker: str) -> Path:
    base = company_dir(ticker) / "runs"
    d = base / str(dt.date.today())
    i = 2
    while d.exists():
        d = base / f"{dt.date.today()}_{i}"
        i += 1
    return d


def cmd_run(args):
    t = args.ticker
    a = load_assumptions(t)
    q = load_quality(t)
    r = run_valuation(a)
    rev = reverse_dcf(a) if a.variant != "holdco_nav" else None
    if rev and "base_case" in rev:
        try:
            from .baserates import for_engine
            br = for_engine(a, rev)
            if br:
                rev["base_rates"] = br
        except Exception as e:  # noqa: BLE001
            rev["base_rates"] = {"error": f"{type(e).__name__}: {e}"}
    Q = quality_score(q) if q else None
    central = r.weighted["central"]["cagr_5y_eur"]
    rank = None
    opt = None
    if q is not None:
        if a.sleeve == "speculative":
            if q.speculative:
                opt = q.speculative.model_dump()
                rank = speculative_score(central, q.speculative.evidence_strength, q.speculative.thesis_health)
        else:
            rank = ranking_score(central, Q)
    out = _run_dir(t)
    if args.dry:
        print(render(a, r, Q, rank, rev, q))
        return
    out.mkdir(parents=True)
    shutil.copy(company_dir(t) / "assumptions.yaml", out / "assumptions.yaml")
    if q:
        shutil.copy(company_dir(t) / "quality.yaml", out / "quality.yaml")
    res = {"ticker": t, "as_of": str(a.as_of), "run_date": str(dt.date.today()), "variant": a.variant,
           "sleeve": a.sleeve, "scenarios": r.scenarios, "weighted": r.weighted, "monte_carlo": r.monte_carlo,
           "confidence": r.confidence, "market": r.market, "flags": r.flags, "variant_report": r.variant_report,
           "reverse_dcf": rev, "quality_score": Q, "ranking_score": rank, "speculative": opt}
    try:
        from .automation import buyzone
        res["buyzone"] = buyzone(t)
    except Exception as e:  # noqa: BLE001
        res["buyzone"] = {"error": str(e)[:200]}
    (out / "results.json").write_text(json.dumps(res, indent=2, default=str))
    (out / "report.md").write_text(render(a, r, Q, rank, rev, q))
    write_workbook(out / "model.xlsx", a, r, q, Q, rev)
    print(f"run saved → {out.relative_to(root())}")
    bz = res.get("buyzone") or {}
    if "price_for_15pct" in bz:
        print(f"buy zone: central 12% at {bz.get('price_for_12pct')} | 15% at {bz.get('price_for_15pct')} {bz.get('currency')} (price {bz.get('price')})")
    print(f"central 5y EUR {pct(central)} | P(>15%) {pct(r.monte_carlo.get('p_gt_hurdle_5y'), 0)} | "
          f"Q {Q if Q is None else round(Q, 1)} | rank score {rank if rank is None else round(rank, 2)} | "
          f"confidence {r.confidence['final']}")
    for f in r.flags:
        print("  " + f)


def cmd_reverse(args):
    a = load_assumptions(args.ticker)
    rev = reverse_dcf(a)
    try:
        from .baserates import for_engine
        br = for_engine(a, rev)
        if br:
            rev["base_rates"] = br
    except Exception as e:  # noqa: BLE001
        rev["base_rates"] = {"error": str(e)}
    _p(rev)


def cmd_baserates(args):
    from . import baserates as B
    if args.build:
        p = B.build()
        print(f"dataset → {p.relative_to(root())}")
    if not B.available():
        sys.exit("no dataset: run `expanse baserates --build`")
    if args.ticker:
        a = load_assumptions(args.ticker)
        rev = reverse_dcf(a)
        print("\n".join(B.render(B.for_engine(a, rev), f"{args.ticker}: base rates for the engine's reverse DCF")))
        try:
            from .unified import build_models
            _, _, main, _ = build_models(args.ticker)
            ub = B.for_unified(args.ticker, main, a)
            if ub:
                print()
                print("\n".join(B.render(ub, f"{args.ticker}: base rates for the unified decision model")))
        except FileNotFoundError:
            pass
    elif args.revenue is not None:
        req = {f"{x:.1%}": x for x in args.cagr}
        print(json.dumps(B.base_rate(args.revenue, args.trailing, req, args.horizon), indent=2))


def cmd_quality(args):
    q = load_quality(args.ticker)
    if q is None:
        sys.exit("no quality.yaml")
    Q = quality_score(q)
    print(f"{args.ticker}: Q = {Q:.1f}")
    for f, s in q.factors.items():
        print(f"  {f:20s} {s.score}")


def cmd_edgar(args):
    print(data.edgar_snapshot(args.ticker, company_dir(args.ticker) / "sources"))


def cmd_price(args):
    sym = args.symbol
    if not sym:
        try:
            h = portfolio.load_holdings()
            sym = next((p.get("yf_symbol") for p in h["positions"] + (h.get("watchlist") or []) + (h.get("candidates") or [])
                        if p["ticker"].upper() == args.ticker.upper()), None)
        except Exception:  # noqa: BLE001
            sym = None
    print(data.price_snapshot(args.ticker, company_dir(args.ticker) / "sources", sym))


def cmd_extract(args):
    print(data.extract_text(Path(args.file), company_dir(args.ticker) / "sources"))


def cmd_import(args):
    print(data.import_export(Path(args.file), company_dir(args.ticker) / "sources", args.provider))


def cmd_changelog(args):
    """Diff the last two runs of the same kind (unified vs unified; engine vs engine)."""
    allr = sorted(p for p in (company_dir(args.ticker) / "runs").iterdir() if p.is_dir() and (p / "results.json").exists())
    uni = [p for p in allr if (p / "unified.yaml").exists()]
    eng = [p for p in allr if not (p / "unified.yaml").exists() and "_outcomes" not in p.name and "_speculative" not in p.name]
    runs = uni if (args.engine is False and len(uni) >= 2) else eng
    if len(runs) < 2:
        sys.exit("need at least two runs of the same kind")
    d = cl.diff_runs(runs[-2], runs[-1])
    md = cl.render_changelog(d)
    p = company_dir(args.ticker) / "changelog.md"
    prev = p.read_text() if p.exists() else f"# {args.ticker} change log\n"
    p.write_text(prev + "\n" + md)
    print(md)


def cmd_stress(args):
    from .stress import stress
    print("\n".join(stress(args.ticker, args.cases)))


def cmd_fundamentals(args):
    from . import fundamentals as F
    p = F.build(args.ticker, company_dir(args.ticker) / "sources", Path(args.export) if args.export else None,
                args.provider, args.scale, args.currency)
    print(p)
    print(F.summary(json.loads(p.read_text())))


def cmd_draft(args):
    from .draft import write_draft
    p, notes, todos = write_draft(args.ticker, force=args.force, variant=args.variant, sleeve=args.sleeve,
                                  name=args.name, reporting_currency=args.currency)
    print(f"draft → {p.relative_to(root())}")
    for n in notes:
        print("  note:", n)
    print(f"  {len(todos)} TODO judgement fields: {', '.join(todos)}")


def cmd_apply(args):
    from .automation import apply_rulings
    print(apply_rulings(args.ticker, Path(args.file) if args.file else None, run=not args.no_run))


def cmd_buyzone(args):
    from .portfolio import latest_result
    r = latest_result(args.ticker)
    if r and r.get("model") == "unified":
        _p({**r["buyzone"], "model": "unified", "run": r["run"]})
        return
    from .automation import buyzone
    _p(buyzone(args.ticker))


def cmd_monitors(args):
    from .automation import monitors_from_redteam
    p = monitors_from_redteam(args.ticker)
    n = len((yaml.safe_load(p.read_text()) or {}).get("indicators", []))
    print(f"{p.relative_to(root())}: {n} indicators")


def cmd_report(args):
    from .automation import generate_report
    print(generate_report(args.tickers, args.title).relative_to(root()))


def cmd_journal(args):
    from .automation import journal_entry
    print(journal_entry(args.ticker, args.action))


def cmd_sources(args):
    from .sources import build_sources
    p = build_sources(args.ticker, sec=not args.no_sec)
    m = json.loads(p.read_text())
    docs = [i for i in m["local"] if i["kind"] == "doc"]
    print(f"{p.relative_to(root())}: {len(docs)} local docs, {len(m['images_needing_text'])} images (need OCR/text), "
          f"{len([f for f in m['sec_filings'] if f.get('text')])} SEC filings; latest local period {m['latest_local_period']}")
    for f in m["sec_filings"]:
        print("  sec:", f.get("form"), f.get("date"), f.get("text") or f.get("error") or f.get("note"))
    from .pack import pack
    print(f"  research pack: {pack(args.ticker).relative_to(root())}  (agents: read this first)")


def cmd_transcripts(args):
    from .pack import pack
    from .transcripts import gather
    for t in args.tickers:
        r = gather(t, n=args.n, web=not args.no_web)
        print(f"{r['ticker']}: {len([c for c in r['calls'] if c.get('kind') != 'event'])}/{r['wanted']} calls"
              + (f" + {len([c for c in r['calls'] if c.get('kind') == 'event'])} event" if any(c.get('kind') == 'event' for c in r['calls']) else ""))
        for c in r["calls"]:
            print(f"  {c['period']:12} {c['source']:5} {c['date']}  {c['text']}  ({c['lines']} lines, Q&A from L{c['qa_line']})")
        for m in r["missing"] + r["errors"]:
            print("  !", m)
        pack(t, reflow=False)          # never re-line existing texts (file:line citations)


def cmd_ui(args):
    if args.install_service or args.uninstall_service:
        from .server import install_service, uninstall_service
        print(install_service(args.port) if args.install_service else uninstall_service())
        return
    if args.serve:
        from .server import serve
        serve(port=args.port, open_browser=not args.no_open)
        return
    from .ui import build
    p = build(open_browser=args.open)
    print(f"UI: {p}  (open in a browser; rebuilt automatically after unified/run/rank/report/journal)")


def cmd_online(args):
    from . import online as O
    if args.show_password:
        print(O.keychain_get() or "no password yet (the first --publish creates one)")
        return
    if args.publish:
        r = O.publish(rotate=args.new_password)
        print(f"private online copy: {r['url']} ({r['pages']} pages · deployment {r['deployment']} · old deployments removed: {r['pruned']})")
        print(f"  live check: encrypted = {r['encrypted']} · password opens = {r['opens']} · wrong password rejected = {r['wrong_rejected']}")
        if r["new_password"]:
            print(f"  NEW PASSWORD (type it once per device; stored in the Keychain as '{O.KEYCHAIN}'): {r['new_password']}")
        if not (r["encrypted"] and r["opens"] and r["wrong_rejected"]):
            sys.exit("live check FAILED: look at the site before using it")
        return
    out = O.build()
    print(f"online copy built: {out} ({len(list(out.rglob('*.html')))} pages, privacy scan clean) · not uploaded (use --publish)")


def cmd_holdings(args):
    from . import holdings_io as H
    old = H.raw()
    if args.op == "show":
        h = H.load()
        for p in h["positions"]:
            print(f"{p['ticker']:9} {p['weight']:.1%}" + (f"  (snapshot {p['weight_snapshot']:.1%})" if p.get("weight_snapshot") is not None else ""))
        print(f"cash {float(h.get('cash') or 0):.1%} · snapshot {h.get('as_of')}" + (f" · drifted to {h['drift']['prices_as_of']}" if h.get("drift") else ""))
        return
    full = False
    if args.op == "set":
        edits = [{"ticker": t, "weight": float(w.rstrip("%")) / (100 if w.endswith("%") or float(w.rstrip("%")) > 1 else 1)}
                 for t, w in (x.split("=", 1) for x in args.items)]
    elif args.op == "add":
        t, w = args.items[0], args.items[1]
        edits = [{"ticker": t, "weight": float(w.rstrip("%")) / (100 if w.endswith("%") or float(w.rstrip("%")) > 1 else 1),
                  "sleeve": args.sleeve, "name": args.name, "country": args.country}]
    elif args.op == "remove":
        edits = [{"ticker": t, "op": "remove"} for t in args.items]
    if args.op in ("set", "add", "remove") and (args.price is not None or args.avg is not None or args.trade_note):
        if len(edits) != 1:
            sys.exit("--price / --avg / --trade-note apply to one name at a time")
        edits[0].update({k: v for k, v in (("price", args.price), ("avg_cost", args.avg), ("ccy", args.ccy), ("note", args.trade_note)) if v is not None})
    else:  # import
        f = Path(args.items[0])
        if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".heic"):
            edits, bad, cash, _ = H.parse_image(f)
        else:
            edits, bad, cash = H.parse_any(f.read_text())
        full = True
        if bad:
            print("UNMATCHED lines (fix and re-run):\n  " + "\n  ".join(bad))
        if cash is not None and args.cash is None:
            args.cash = cash
    new, warn, notes = H.apply_edits(edits, as_of=args.as_of, cash=args.cash, full=full)
    if args.normalise:
        new = H.normalise(new)
        warn = [w for w in warn if "sum to" not in w]
    ch = H.diff(old, new)
    print("Changes:\n  " + ("\n  ".join(ch) if ch else "none"))
    for w in warn + notes:
        print("  ! " + w)
    if args.dry or not ch:
        print("(dry run: nothing written)" if args.dry else "")
        return
    sp = H.write(new, args.reason or f"expanse holdings {args.op}", ch, edits=edits, old=old)
    print(f"wrote portfolio/holdings.yaml + {sp.relative_to(root())}; journal and portfolio/trades.yaml updated")
    print("  " + " · ".join(H.after_change()))


def _read_weights_input(src: str | None) -> tuple[list, list, float | None, str]:
    """src: None = macOS clipboard (text), '-' = stdin, a .png/.jpg/.heic = screenshot (OCR), else a text file."""
    from . import holdings_io as H
    if src and Path(src).expanduser().suffix.lower() in (".png", ".jpg", ".jpeg", ".heic"):
        e, bad, cash, _ = H.parse_image(Path(src).expanduser())
        return e, bad, cash, f"screenshot {Path(src).name}"
    if src == "-":
        txt, what = sys.stdin.read(), "pasted text"
    elif src:
        txt, what = Path(src).expanduser().read_text(), f"file {Path(src).name}"
    else:
        import subprocess
        txt, what = subprocess.run(["pbpaste"], capture_output=True, text=True).stdout, "clipboard"
    e, bad, cash = H.parse_any(txt)
    return e, bad, cash, what


def cmd_weights(args):
    """Exact broker weights for the same names: snapshot, no trades. Refuses if names differ (= a trade)."""
    from . import holdings_io as H
    edits, bad, cash, what = _read_weights_input(args.source)
    if not edits:
        sys.exit(f"no weights found in the {what}. Copy a list like 'EXMP 6.12%' (one per line) or a broker table, or pass a screenshot.")
    if bad:
        print("ignored lines: " + "; ".join(bad[:6]))
    if args.cash is not None:
        cash = args.cash
    if args.dry:
        old = H.raw()
        have = {p["ticker"] for p in old["positions"]}
        got = {e["ticker"] for e in edits}
        tot = sum(e["weight"] for e in edits) + float(cash or 0)
        print(f"read {len(edits)} weights from the {what} (total {tot:.2%})"
              + (f"; NOT HELD: {', '.join(sorted(got - have))}" if got - have else "")
              + (f"; MISSING: {', '.join(sorted(have - got))}" if have - got else "") + " (dry run: nothing written)")
        return
    r = H.weights_refresh(edits, cash=cash, as_of=args.as_of)
    if not r["ok"]:
        sys.exit("NOT SAVED: " + r["error"])
    big = [c for c in r["changes"] if "→" in c]
    print(f"{r['n']} weights updated from the {what} (snapshot {r['as_of']}, total {r['total']:.2%} → 100%; no trades logged)")
    if big:
        print("  moved beyond the rescale: " + "; ".join(big[:8]) + (" …" if len(big) > 8 else ""))
    print("  " + " · ".join(H.after_change()))


def cmd_reader(args):
    from . import reader as RD
    if args.rotate:
        r = RD.rotate(args.project, publish_it=not args.no_publish)
        print(f"Navigator rotated: {r['pages']} pages · published {r['published']}")
        print(f"  live check: new password opens = {r['new_opens']} · old password rejected = {r['old_rejected']}")
        print(f"  NEW PASSWORD (email this to Navigator members): {r['password']}")
        print("  stored in the macOS Keychain (service 'expanse-reader'); next month: uv run expanse reader --rotate")
        return
    if args.show_password:
        print(RD.keychain_get() or "no password in the Keychain")
        return
    out = RD.build()
    n = len(list(out.rglob("*.html")))
    print(f"Navigator Edition built: {out} ({n} pages, privacy scan clean) · preview: open {out / 'index.html'}")
    pw = args.password
    if args.use_keychain and not pw:
        pw = RD.keychain_get()
        if not pw:
            sys.exit("no password in the Keychain yet: pass --password once (it is then stored)")
    if pw:
        RD.keychain_set(pw)
        enc = RD.encrypt(pw)
        print(f"encrypted copy: {enc} (password stored in the macOS Keychain as '{RD.KEYCHAIN}')")
        if args.publish:
            url = RD.publish(args.project)
            print(f"published: {url}")
    elif args.publish:
        sys.exit("--publish needs --password (or --use-keychain)")


def cmd_kit(args):
    from . import kit as K
    r = K.build(Path(args.out) if args.out else None, check_only=args.check)
    print(f"kit: {r['out']} · {r['files']} files · {r['personal_tickers']} personal tickers checked")
    if r["problems"]:
        print(f"PRIVACY SCAN FAILED ({len(r['problems'])}):")
        for p in r["problems"][:60]:
            print("  " + p)
        sys.exit(1)
    print("privacy scan clean")


def cmd_corner(args):
    from .corner import build
    r = build(args.month)
    print(f"Portfolio Corner {r['month']}: {r.get('dir')}/corner.md · {len(r.get('charts') or [])} charts · "
          f"{len(r['trades'])} trades · watchlist +{len(r['watch_added'])}/-{len(r['watch_removed'])}")
    for c in r.get("charts") or []:
        print("  " + c)


def cmd_news(args):
    if getattr(args, "audit", False):
        from .news import audit
        a = audit()
        print(f"news audit (cached feed, no fetch): {a['raw']} raw items")
        print(f"  before: High {a['before'].get('High', 0)} · Medium {a['before'].get('Medium', 0)} · noise {a['before'].get('Noise', 0)}")
        print(f"  after : High {a['after'].get('High', 0)} · Medium {a['after'].get('Medium', 0)} · noise {a['after'].get('Noise', 0)} (items)")
        print(f"  events: {a['events']} (High {a['events_high']} · Medium {a['events_medium']}) after grouping by ticker + event type ± 3 days")
        print(f"  High resting only on an aggregator: {len(a['high_from_aggregator_only'])} · analyst items labelled M&A: {len(a['analyst_as_mna'])}")
        for t, ti in a["high_from_aggregator_only"] + a["analyst_as_mna"]:
            print(f"    CLASSIFIER BUG {t}: {ti}")
        return
    from .news import fetch
    d = fetch(force=args.force, tickers=[company_dir(t).name for t in args.tickers] or None)
    from collections import Counter
    c = Counter(x["level"] for x in d["items"])
    print(f"news {d['date']}: {len(d['items'])} items (High {c.get('High', 0)}, Medium {c.get('Medium', 0)}, noise {c.get('Noise', 0)})"
          + (f"; source errors: {len(d['errors'])}" if d.get("errors") else ""))
    for x in [x for x in d["items"] if x["level"] == "High" and (not args.tickers or x["ticker"] in {company_dir(t).name for t in args.tickers})][:args.n]:
        print(f"  {x['date']}  {x['ticker']:8} {x['event'][:30]:30} {x['title'][:90]}")


def cmd_backup(args):
    from . import backup as B
    if args.install:
        print(B.install())
    elif args.uninstall:
        print(B.uninstall())
    elif args.now:
        B.now(scheduled=args.scheduled)
    elif args.tag:
        print(B.tag(args.tag))
    else:
        print(B.status())


def cmd_calendar(args):
    from .extras import fetch_calendar, upcoming
    d = fetch_calendar(force=args.force)
    print(f"calendar {d['date']}: {sum(1 for x in d['names'].values() if x.get('earnings'))}/{len(d['names'])} names with a date")
    for x in upcoming(args.days):
        print(f"  {x['date']}  {x['ticker']}  ({x['in_days']:+d}d)")


def cmd_pstress(args_):
    from .extras import stress_all
    r = stress_all()
    for k, sc in r["scenarios"].items():
        print(f"{sc['label']:42} value {sc['value_move']:+.1%} | 5y {sc['d5_0']:.1%} -> {sc['d5_1']:.1%} (core+satellite, {sc['covered_weight']:.0%} of portfolio)")


def cmd_estress(args):
    """Event stress (/event): one case per name, 'T:key=value;key=value'; weighted by holdings."""
    from .extras import event_stress
    cases = {}
    for a in args.cases:
        t, c = a.split(":", 1)
        cases[t.upper()] = c
    r = event_stress(cases, args.prob)
    for x in r["rows"]:
        if "error" in x:
            print(f"  {x['ticker']:9} ERROR {x['error']}")
            continue
        print(f"  {x['ticker']:9} weight {x['weight']:5.1%} | value {x['value_move']:+.1%} | 5y {x['d5_0']:.1%} -> {x['d5_1']:.1%} "
              f"({100 * (x['d5_1'] - x['d5_0']):+.1f} pts) | {x['case']}")
    line = f"portfolio (held {r['held_weight']:.1%}): value {r['portfolio_value_move']:+.2%} | 5y {100 * r['portfolio_d5_pts']:+.2f} pts"
    if "prob" in r:
        line += f" | at p={r['prob']:.0%}: 5y {100 * r['portfolio_d5_pts_expected']:+.2f} pts"
    print(line)


def cmd_refresh(args):
    """Latest price -> model facts -> rerun unified (+ outcomes, + engine with --engine). One UI rebuild at the end."""
    from . import refresh as R
    ts = R.tickers_all() if args.all or not args.tickers else [company_dir(t).name for t in args.tickers]
    for t in ts:
        try:
            lg = R.refresh_price(t)
        except Exception as e:  # noqa: BLE001
            print(f"{t}: price refresh failed: {e}"); continue
        print(f"{t}: {lg.get('price')} ({lg.get('date')}) " + "; ".join(lg["written"]) + ("" if not lg["skipped"] else "  SKIPPED: " + "; ".join(lg["skipped"])))
        if lg["written"] and not args.no_rerun:
            for line in R.rerun(t, engine=args.engine):
                print("  " + line)
        sys.stdout.flush()
    if args.all or not args.tickers:
        from .extras import fetch_calendar, stress_all
        try:
            from .analytics import perf
            perf(force=True)
            from .holdings_io import load
            d = (load().get("drift") or {})
            print(f"weights drifted to prices of {d.get('prices_as_of')} (snapshot {d.get('snapshot_as_of')}); performance updated")
        except Exception as e:  # noqa: BLE001
            print(f"drift/performance failed: {e}")
        try:
            from .news import fetch as _nf
            _nf(force=True); print("news updated")
        except Exception as e:  # noqa: BLE001
            print(f"news failed: {e}")
        try:
            fetch_calendar(force=True); print("calendar updated")
        except Exception as e:  # noqa: BLE001
            print(f"calendar failed: {e}")
        stress_all(); print("stress updated")


def cmd_outcomes(args):
    from . import outcomes as O
    if args.sleeve:
        r = O.sleeve()
        if "expected_payoff" not in r:
            print("no outcome trees yet"); return
        print(f"Speculative basket ({r['covered_weight']:.1%} of {r['total_weight']:.1%} modelled): prob-weighted 10y {r['cagr_10y_eur']:.1%}/yr, "
              f"P(basket >= 15%/yr) {r['p_basket_ge_hurdle']:.0%}, P(loss > 50%) {r['p_basket_loss_gt_50']:.0%}, "
              f"multibaggers needed {r['multibaggers_needed']} {r.get('multibaggers_needed_names') or ''}")
        for n in sorted([n for n in r["names"] if n.get("res")], key=lambda n: n["rank"]):
            x = n["res"]
            print(f"  {n['rank']}. {n['ticker']:6} score {n['rank_score']:5.1f}  10y {x['cagr_10y_eur']:6.1%}  {'multibagger' if x.get('has_multibagger', True) else 'top case (<3x)'} {x['multibagger_payoff']:5.1f}x @ {x['multibagger_probability']:.0%}"
                  f"  implied-for-15% {('%.0f%%' % (100 * x['implied_multibagger_p_for_hurdle'])) if x['implied_multibagger_p_for_hurdle'] is not None else 'n/a'}"
                  f"  P(-50%) {x['p_loss_gt_50']:.0%}" + (f"  add test a/b/c {'✓' if x['add_test']['a_evidence_gt_1x'] else '✗'}"
                  f"{'✓' if x['add_test']['b_first_on_asymmetry'] else '✗'}{'✓' if x['add_test']['c_milestones_met'] else '✗'}" if x.get("add_test") else ""))
        if r.get("asymmetry_order"):
            print(f"  asymmetry order (evidence lens): {', '.join(r['asymmetry_order'])} · no adds to {r['no_adds']} · "
                  f"add candidates: {', '.join(r['add_candidates']) or 'none'}")
        return
    for t in args.tickers:
        name = company_dir(t).name
        if (company_dir(t) / "speculative.yaml").exists() and not getattr(args, "tree", False):
            from . import playbook as PB
            r = PB.run(name, write=not args.dry)
            print(PB.report_md(r).split("## Plausibility")[0])
        else:
            r = O.run(name, write=not args.dry)
            print(O.report_md(r).split("## multibagger")[0])
        if r.get("run_dir"):
            print(f"-> {r['run_dir']}")


def cmd_check(args):
    from .check import run
    probs = run()
    for lvl, msg in probs:
        print(f"{lvl:5} {msg}")
    n_err = sum(1 for lvl, _ in probs if lvl == "ERROR")
    print(f"check: {n_err} errors, {len(probs) - n_err} warnings")
    if n_err:
        sys.exit(1)


def cmd_verdict(args):
    from . import verdict as V
    if args.draft:
        print(V.draft(args.ticker.upper(), write=True, force=args.force))
        print(f"wrote {V.path(args.ticker.upper())} — fill the TODO lines (plain words; sizing goes in private_note)")
    else:
        print(V.show(args.ticker.upper()))


def cmd_screen(args):
    from .screen import run
    r = run(args.tickers or None)
    from collections import Counter
    c = Counter(x.get("triage", "error") for x in r["rows"])
    print(f"screen: {len(r['rows'])} names -> research/screen/{r['date']}.md · " + ", ".join(f"{k} {v}" for k, v in c.items()))
    for x in r["rows"][:15]:
        rp = x.get("return_proxy")
        print(f"  {x.get('triage', 'error'):14} {x['ticker']:8} return proxy {('%.1f%%' % (100 * rp)) if rp is not None else '  n/a'}  screen Q {x.get('screen_q')}")


def cmd_export(args):
    from .export import export
    from pathlib import Path as _P
    r = export(_P(args.out) if args.out else None, push=not args.no_push)
    print(f"export: {r['rows']} rows, {r['names']} name files -> {r['out']}"
          + (f" · pushed" if r.get("pushed") else (f" · not pushed ({r.get('note') or r.get('push_error') or 'push off'})")))


def cmd_fit(args):
    from .analytics import fit
    f = fit(args.ticker, args.weight, args.fund)
    m, b, a = f["metrics"], f["before"], f["after"]
    print(f"{f['candidate']['ticker']}: add at {f['weight']:.1%} (now {f['current_weight']:.1%}), funded from {f['fund']}")
    print(f"  candidate: the user 5y {pct(m.get('user5'))} / LR {pct(m.get('userLR'))} | CIO {pct(m.get('cio5'))} / {pct(m.get('cioLR'))} | engine {pct(m.get('eng5'))} | Q {m.get('q')}")
    for k in ("user5", "cio5", "eng5", "q", "top5", "hhi_eff_n"):
        x0, x1 = b.get(k), a.get(k)
        fmt = (lambda v: f"{v:.1f}") if k in ("q", "hhi_eff_n") else pct
        print(f"  portfolio {k:10}: {fmt(x0) if x0 is not None else 'n/a'} -> {fmt(x1) if x1 is not None else 'n/a'}")
    for kind, t in f["signals"]:
        print(f"  [{kind}] {t}")


def cmd_builds(args):
    from .analytics import builds, suggest_builds
    if args.suggest:
        for p in suggest_builds(force=getattr(args, "force", False)):
            print("wrote", p.relative_to(root()))
    for b in builds():
        s = b["stats"]
        print(f"{b['name']:28} the user 5y {pct(s.get('user5'))} | CIO {pct(s.get('cio5'))} | engine {pct(s.get('eng5'))} | Q {s.get('q') or 0:.1f} | P15 avg {pct(s.get('p15'))} | top-5 {pct(s.get('top5'))} | eff-N {s.get('hhi_eff_n'):.1f} | turnover {pct(b.get('turnover'))}")


def cmd_perf(args):
    from .analytics import perf
    d = perf(force=args.force)
    for k, w in d["windows"].items():
        print(f"{k:4} portfolio {pct(w['portfolio'])} | S&P 500 {pct(w['S&P 500'])} | NDX {pct(w['Nasdaq-100'])} | coverage {pct(w['coverage'], 0)}")
    if d.get("missing"):
        print("no history:", ", ".join(d["missing"]))


def cmd_pack(args):
    from .pack import pack
    for t in args.tickers:
        print(pack(t).relative_to(root()))


def cmd_screenshot(args):
    from . import fundamentals as F
    from .screens import folder_images, mark_imported, screenshot_folder, screenshots_to_csv
    imgs = [Path(x).expanduser() for x in args.images] if args.images else folder_images(args.ticker)
    if not imgs:
        sys.exit(f"no images: put screenshots in {screenshot_folder(args.ticker).relative_to(root())}/ or pass file paths")
    print(f"{len(imgs)} screenshot(s) from {screenshot_folder(args.ticker).relative_to(root()) if not args.images else 'arguments'}")
    out, qa, issues = screenshots_to_csv(args.ticker, imgs, args.provider)
    if not args.images:
        mark_imported(args.ticker, imgs, out)
    print(f"table → {out.relative_to(root())}\nQA    → {qa.relative_to(root())} ({len(issues)} cross-check issues)")
    print(qa.read_text().split("## Canonical")[1][:600])
    if not args.no_fundamentals:
        p = F.build(args.ticker, company_dir(args.ticker) / "sources", out, args.provider, 1.0, args.currency)
        print(F.summary(json.loads(p.read_text())))


def cmd_fetch(args):
    from .sources import fetch
    for u in args.urls:
        try:
            p = fetch(u, args.ticker, args.name if len(args.urls) == 1 else None)
            print(f"{p.relative_to(root())}  ({p.stat().st_size // 1024} KB text)")
        except Exception as e:  # noqa: BLE001
            print(f"FAILED {u}: {str(e)[:160]} → drop the file into your local notes folder or companies/<T>/screenshots/")


def cmd_ocr(args):
    from .sources import ocr
    print(ocr(Path(args.image), args.ticker))


def cmd_rank(args):
    h = portfolio.load_holdings()
    rk = portfolio.build_rankings(h)
    if args.json:
        _p(rk)
        return
    print("## Core / satellite (ranking score = blended 5y EUR + 0.1×(Q−80); blend = You 40 / CIO 40 / Engine 20, confidence-weighted; the user 2026-12-22)")
    print("| # | Ticker | Sleeve | Wt | **Blended 5y** | Blended long-run | You 5y | CIO 5y | Engine 5y | Weights N/C/E | P(>15%) | Q | Score | Conf |\n"
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in rk["core_satellite"]:
        cio5 = pct(r.get('cio_5y_eur')) if r.get('cio_5y_eur') is not None else "="
        bw = r.get("blend_weights") or {}
        ws = "/".join(f"{100 * bw.get(k, 0):.0f}" for k in (("decision", "engine") if "decision" in bw else ("owner", "cio", "engine")))
        print(f"| {r['rank']} | {r['ticker']} | {r['sleeve']} | {r['weight']:.1%} | **{pct(r['central_5y_eur'])}** | "
              f"{pct(r.get('long_run_eur'))} | {pct(r.get('owner_5y_eur'))} | {cio5} | {pct(r.get('engine_5y_eur'))} | {ws} | "
              f"{pct(r['p_gt_15'], 0)} | {r['quality']:.0f} | {r['score']:.2f} | {r['confidence']} |")
    print("\nRanking uses the decision blend (profile.yaml decision_blend). A low-confidence view gets half weight; a view whose Base case needs "
          "growth above the 90th percentile of peers is one confidence level down. '=' = no CIO proposals (its weight goes to You).")
    print("\n## Speculative (ranked separately; never a funding source unless thesis broken)")
    print("Decision model = playbook (evidence lens, 10y) where speculative.yaml exists, else the outcome tree. Score = evidence 40% + thesis health 30% + payoff 30%. Columns: 10y = evidence-lens annual return; implied = right-tail weight (Opt+MB) the price needs for 15%.")
    print("| # | Ticker | Wt | Outcome-tree 10y | Multibagger payoff | Implied P(multibagger) for 15% | P(-50%) | Thesis | Score | DCF 5y (ref) |\n|---|---|---|---|---|---|---|---|---|---|")
    for r in rk["speculative"]:
        ib = r.get("implied_multibagger_p")
        print(f"| {r['rank']} | {r['ticker']} | {r['weight']:.1%} | {pct(r.get('outcome_10y_eur'))} | "
              f"{(str(round(r['multibagger_payoff'], 1)) + 'x') if r.get('multibagger_payoff') else '—'} | {pct(ib, 0) if ib is not None else 'n/a'} | "
              f"{pct(r.get('p_loss_gt_50'), 0)} | {r.get('thesis_health') or r['thesis_status']} | {r['score']:.1f} | {pct(r.get("dcf_5y_eur"))} |")
    if rk.get("speculative_watch"):
        print("\nWatchlist speculative (not held; placed against the sleeve, never ranked into it):")
        print("| Ticker | Would rank | 10y (evidence) | Multibagger payoff | P(-50%) | Thesis | Score |\n|---|---|---|---|---|---|---|")
        for r in rk["speculative_watch"]:
            print(f"| {r['ticker']} | #{r['would_rank']} of {len(rk['speculative']) + 1} | {pct(r.get('outcome_10y_eur'))} | "
                  f"{r.get('multibagger_payoff') or 0:.2f}x | {pct(r.get('p_loss_gt_50'), 0)} | {r.get('thesis_health')} | {r['score']:.1f} |")
    if rk["unranked"]:
        print(f"\nUnranked (no engine run yet): {', '.join(rk['unranked'])}")


def cmd_portfolio(args):
    h = portfolio.load_holdings()
    rk = portfolio.build_rankings(h)
    _p({"exposures": portfolio.exposures(h), "guidance_flags": portfolio.guidance_flags(h, rk),
        "deployment": portfolio.deployment(h, rk)})


def cmd_switch(args):
    rk = portfolio.build_rankings(portfolio.load_holdings())
    _p(portfolio.switch_test(rk, args.holding, args.candidate_cagr, args.thesis_break))


def cmd_new(args):
    src = root() / "companies" / "_TEMPLATE"
    dst = company_dir(args.ticker)
    if dst.exists():
        print(f"{dst} exists (kept)")
    else:
        shutil.copytree(src, dst)
        for f in dst.rglob("*.*"):
            if f.suffix in (".yaml", ".md"):
                f.write_text(f.read_text().replace("TICKER", args.ticker.upper()))
        print(dst)
    # register in holdings.yaml (watchlist) if unknown, and verify the price feed. /dd asks the user whether a new name
    # is a holding; if so, move it to positions with its weight.
    hp = root() / "portfolio" / "holdings.yaml"
    h = yaml.safe_load(hp.read_text())
    known = {p["ticker"].upper() for p in h["positions"] + (h.get("watchlist") or []) + (h.get("candidates") or [])}
    if args.ticker.upper() not in known:
        if not args.sleeve:
            sys.exit("new ticker: pass --sleeve (and --symbol if not a plain US ticker) to register it on the watchlist")
        line = (f"  - {{ticker: {args.ticker.upper()}, yf_symbol: {args.symbol or args.ticker.upper()}, "
                f"name: \"{args.name or args.ticker.upper()}\", sleeve: {args.sleeve}, "
                f"reason: \"added by expanse new {dt.date.today()}\"}}\n")
        txt = hp.read_text()
        if "watchlist:" not in txt:
            txt = txt.rstrip("\n") + "\n\nwatchlist:\n"
        i = txt.find("watchlist:")
        j = txt.find("\n\n", i)
        j = len(txt) if j < 0 else j
        txt = txt[:j].rstrip("\n") + "\n" + line.rstrip("\n") + txt[j:]
        hp.write_text(txt)
        print(f"registered {args.ticker.upper()} in portfolio/holdings.yaml watchlist")
    try:
        p = data.price_snapshot(args.ticker, dst / "sources", args.symbol or next(
            (q.get("yf_symbol") for q in yaml.safe_load(hp.read_text())["positions"] + (yaml.safe_load(hp.read_text()).get("watchlist") or []) + (yaml.safe_load(hp.read_text()).get("candidates") or [])
             if q["ticker"].upper() == args.ticker.upper()), None))
        j = json.loads(p.read_text())
        print(f"price check: {j.get('price')} {j.get('currency')} ({j.get('price_date')})" if j.get("price")
              else "WARNING: no price returned: fix yf_symbol in holdings.yaml")
    except Exception as e:  # noqa: BLE001
        print("WARNING price check failed:", str(e)[:150])


def _shots_ok(d):
    from .screens import IMG_EXT
    sd = d / "screenshots"
    imgs = [p for p in sd.rglob("*") if p.suffix.lower() in IMG_EXT] if sd.exists() else []
    if not imgs:
        return True  # nothing to import
    st = sd / ".imported.json"
    if not st.exists():
        return False
    seen = json.loads(st.read_text()).get("files", {})
    return all(seen.get(str(p.relative_to(sd))) == p.stat().st_mtime for p in imgs)


STEPS = [("screenshots", _shots_ok),
         ("sources", lambda d: (d / "sources" / "manifest.json").exists()),
         ("fundamentals", lambda d: any((d / "sources").glob("fundamentals_*.json"))),
         ("price", lambda d: any((d / "sources").glob("price_*.json"))),
         ("research", lambda d: (d / "research.md").exists()),
         ("quality", lambda d: (d / "quality.yaml").exists() and "text: \"\"" not in (d / "quality.yaml").read_text()),
         ("redteam_phase1", lambda d: (d / "redteam.md").exists()),
         ("bull_phase1", lambda d: (d / "bullcase.md").exists()),
         ("assumptions", lambda d: (d / "assumptions.yaml").exists() and "TODO" not in (d / "assumptions.yaml").read_text()
          and "Company name" not in (d / "assumptions.yaml").read_text()),
         ("run", lambda d: (d / "runs").exists() and any((d / "runs").glob("*/results.json"))),
         ("redteam_phase2", lambda d: (d / "redteam.md").exists() and "Phase 2" in (d / "redteam.md").read_text()),
         ("bull_phase2", lambda d: (d / "bullcase.md").exists() and "Phase 2" in (d / "bullcase.md").read_text()),
         ("rulings", lambda d: any(d.glob("rulings_*.md"))),
         ("monitors", lambda d: (d / "monitors.yaml").exists() and "name: \"\"" not in (d / "monitors.yaml").read_text()),
         ("thesis", lambda d: (d / "thesis.md").exists() and "2026-01-01" not in (d / "thesis.md").read_text())]


def cmd_status(args):
    tickers = args.tickers or sorted(p.name for p in (root() / "companies").iterdir() if p.is_dir() and not p.name.startswith("_"))
    print("| Ticker | " + " | ".join(s for s, _ in STEPS) + " | next |")
    print("|---|" + "---|" * (len(STEPS) + 1))
    for t in tickers:
        d = company_dir(t)
        marks = [bool(fn(d)) if d.exists() else False for _, fn in STEPS]
        nxt = next((s for (s, _), m in zip(STEPS, marks) if not m), "done")
        print(f"| {t} | " + " | ".join("✓" if m else "·" for m in marks) + f" | {nxt} |")


def cmd_gsheet(args):
    from . import gsheet
    files = {}
    if args.file:
        files[args.book] = Path(args.file)
    res = gsheet.run(args.tickers, all_tabs=args.all, files=files or None, write=not args.no_write)
    print("| Ticker | Book | Tab | Sheet value | Engine replica | Gap | Flags |\n|---|---|---|---|---|---|---|")
    for t, books in sorted(res.items()):
        for b, d in books.items():
            if "error" in d:
                print(f"| {t} | {b} | {d['tab']} | ERROR {d['error']} | | | |")
                continue
            r = d.get("reproduction") or {}
            print(f"| {t} | {b} | {d['tab']} | {d['sheet'].get('value_ps')} | {r.get('engine_value_ps')} | "
                  f"{r.get('gap')} | {'; '.join(d.get('flags') or [])} |")
    if not args.no_write:
        print("\nwrote companies/<T>/sheet_dcf.yaml for tickers with a company folder; index in research/gsheet/<date>/index.yaml")
    if getattr(args, "rerun", False) and not args.no_write:
        from . import refresh as R
        for t in sorted(res):
            if (company_dir(t) / "unified.yaml").exists():
                for line in R.rerun(t)[:1]:
                    print(f"{t}: {line.strip()}")
                sys.stdout.flush()


def cmd_unified_init(args):
    from .unified import init_unified
    print(f"wrote {init_unified(args.ticker, force=args.force)} — fill the TODOs (base year fact, other_claims) with sources")


def cmd_unified(args):
    from .unified import check_todo, load_unified, results_json, run_unified
    from .unified_excel import write_unified_workbook
    from .unified_report import render_unified

    t = company_dir(args.ticker).name
    todos = check_todo(load_unified(t))
    if todos:
        sys.exit(f"unified.yaml has {len(todos)} TODO field(s): {', '.join(todos)}")
    R = run_unified(t, mc=not args.no_mc)
    res = results_json(t, R)
    md = render_unified(t, R, res)
    if args.dry:
        print(md)
        return
    base = company_dir(t) / "runs"
    out = base / f"{dt.date.today()}_unified"
    i = 2
    while out.exists():
        out = base / f"{dt.date.today()}_unified_{i}"
        i += 1
    out.mkdir(parents=True)
    for f in ("unified.yaml", "sheet_dcf.yaml", "quality.yaml"):
        if (company_dir(t) / f).exists():
            shutil.copy(company_dir(t) / f, out / f)
    (out / "results.json").write_text(json.dumps(res, indent=2, default=str))
    (out / "report.md").write_text(__import__('expanse.alias', fromlist=['display']).display(md))
    write_unified_workbook(out / "model.xlsx", t, R, res)
    try:
        from .dcf_tables import write as _wt
        _wt(t, out, R)
    except Exception as e:  # noqa: BLE001
        print(f"  (dcf tables not written: {e})")
    w = res["weighted"]["central"]
    print(f"{t}: value {w['value_today']:,.2f} {res['market']['currency']} | upside {pct(w['upside_to_value'])} | "
          f"long-run {pct(res['irr_long_run_eur'])} | 5y EUR {pct(w['cagr_5y_eur'])} | "
          f"P(>15%) {pct(res['monte_carlo'].get('p_gt_hurdle_5y'), 0)} -> {out}")
    for f in res["flags"]:
        print("  -", f)


def cmd_serial_check(args):
    """Value companies/<T>/serial_expanse.yaml standalone (your serial structure, its own balance and WACC)."""
    import numpy as np

    from . import sheet_models as M
    from .unified import POS, SCEN, load_serial_expanse
    t = company_dir(args.ticker).name
    d = load_serial_expanse(t)
    b = d["balance"]
    print(f"{t} serial_expanse.yaml — WACC {d['wacc']['value']:.2%}, TGR {d['terminal_growth']:.2%}, base NOPAT {d['base']['nopat']:,.1f}")
    vals = {}
    for c in M.CASES:
        if c in d["rr_cases"] and c in d["roic_cases"]:
            v = M.value_serial(M.serial_spec_from_sheet(d, c, c))
            vals[c] = v.value_ps
            print(f"  {c:20} value/share {v.value_ps:,.2f}  vs price {b['price']} ({v.value_ps / b['price'] - 1:+.0%})  "
                  f"value after yr 20 {v.share_after(20):.0%}  capital deployed y1→y20 ×{v.extra['reinvestment'][19] / v.extra['reinvestment'][0]:.1f}")
    w = sum(p * vals[n] for n, p in SCEN.items())
    print(f"  25/50/25 value {w:,.2f} ({w / b['price'] - 1:+.0%})")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="expanse")
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("gsheet", help="read your Google-Drive DCF workbooks -> companies/<T>/sheet_dcf.yaml")
    s.add_argument("tickers", nargs="*"); s.add_argument("--all", action="store_true")
    s.add_argument("--file"); s.add_argument("--book", default="standard", choices=["standard", "serial"])
    s.add_argument("--no-write", action="store_true"); s.add_argument("--rerun", action="store_true", help="rerun unified models after reading")
    s.set_defaults(fn=cmd_gsheet)
    s = sp.add_parser("unified-init"); s.add_argument("ticker"); s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_unified_init)
    s = sp.add_parser("unified", help="run the unified DCF (your structure) -> runs/<date>_unified/")
    s.add_argument("ticker"); s.add_argument("--dry", action="store_true"); s.add_argument("--no-mc", action="store_true")
    s.set_defaults(fn=cmd_unified)
    s = sp.add_parser("ui", help="build the local HTML dashboard (ui/index.html)")
    s.add_argument("--open", action="store_true"); s.add_argument("--serve", action="store_true")
    s.add_argument("--port", type=int, default=8765); s.add_argument("--no-open", action="store_true")
    s.add_argument("--install-service", action="store_true", help="keep the dashboard server always on (macOS, starts at login)")
    s.add_argument("--uninstall-service", action="store_true"); s.set_defaults(fn=cmd_ui)
    s = sp.add_parser("online", help="private online copy of the dashboard (Cloudflare Pages, password-encrypted, owner only)")
    s.add_argument("--publish", action="store_true"); s.add_argument("--show-password", action="store_true")
    s.add_argument("--new-password", action="store_true", help="with --publish: change the password")
    s.set_defaults(fn=cmd_online)
    s = sp.add_parser("holdings", help="show / edit holdings: show | set T=6.2%% … | add T 3%% | remove T … | import <txt|png> (full portfolio)")
    s.add_argument("op", choices=["show", "set", "add", "remove", "import"]); s.add_argument("items", nargs="*")
    s.add_argument("--cash", type=float); s.add_argument("--as-of"); s.add_argument("--sleeve"); s.add_argument("--name")
    s.add_argument("--country"); s.add_argument("--reason"); s.add_argument("--normalise", action="store_true")
    s.add_argument("--dry", action="store_true"); s.add_argument("--price", type=float, help="trade price (one name)")
    s.add_argument("--avg", type=float, help="average purchase price (for sells / trims)"); s.add_argument("--ccy")
    s.add_argument("--trade-note"); s.set_defaults(fn=cmd_holdings)
    s = sp.add_parser("weights", help="exact broker weights, no trades: expanse weights [screenshot|file|-] (default: clipboard)")
    s.add_argument("source", nargs="?", help="screenshot (.png/.jpg), text file, '-' for stdin; omitted = clipboard")
    s.add_argument("--cash", type=float); s.add_argument("--as-of"); s.add_argument("--dry", action="store_true")
    s.set_defaults(fn=cmd_weights)
    s = sp.add_parser("reader", help="build the read-only Reader edition (premium readers); --password to encrypt, --publish to upload")
    s.add_argument("--password"); s.add_argument("--use-keychain", action="store_true"); s.add_argument("--publish", action="store_true")
    s.add_argument("--project", default="expanse-reader")
    s.add_argument("--rotate", action="store_true", help="new monthly password (Expanse-MonYY-word##), rebuild, publish, verify live")
    s.add_argument("--no-publish", action="store_true", help="with --rotate: build + encrypt only")
    s.add_argument("--show-password", action="store_true", help="print the current password from the Keychain")
    s.set_defaults(fn=cmd_reader)
    s = sp.add_parser("kit", help="build the Navigator starter kit (clean copy, no personal data) outside the repo")
    s.add_argument("--out"); s.add_argument("--check", action="store_true", help="scan only, write nothing")
    s.set_defaults(fn=cmd_kit)
    s = sp.add_parser("corner", help="Portfolio Corner draft (Substack) + chart images for a month: expanse corner 2026-12")
    s.add_argument("month", nargs="?"); s.set_defaults(fn=cmd_corner)
    s = sp.add_parser("news", help="latest meaningful news per name (SEC filings, company releases, filtered headlines)")
    s.add_argument("--force", action="store_true"); s.add_argument("-n", type=int, default=20)
    s.add_argument("--tickers", nargs="+", default=[], help="refresh only these names (others kept)")
    s.add_argument("--audit", action="store_true", help="rerun the labelling rules on the cached feed: before / after counts (no fetch)"); s.set_defaults(fn=cmd_news)
    s = sp.add_parser("backup", help="GitHub backup: --status | --install | --uninstall | --now | --tag 2026Q4")
    s.add_argument("--install", action="store_true"); s.add_argument("--uninstall", action="store_true")
    s.add_argument("--now", action="store_true"); s.add_argument("--tag"); s.add_argument("--status", action="store_true")
    s.add_argument("--scheduled", action="store_true", help="(used by the scheduled job) do nothing when there is nothing to back up")
    s.set_defaults(fn=cmd_backup)
    s = sp.add_parser("calendar", help="next earnings dates (yfinance; cached daily)")
    s.add_argument("--force", action="store_true"); s.add_argument("--days", type=int, default=14); s.set_defaults(fn=cmd_calendar)
    s = sp.add_parser("pstress", help="portfolio stress scenarios -> portfolio/stress.json")
    s.set_defaults(fn=cmd_pstress)
    s = sp.add_parser("estress", help="event stress across names: 'T:key=value;...' per name, weighted by holdings (nothing written)")
    s.add_argument("cases", nargs="+", help="e.g. ACME:stress.growth={add: -0.03, ramp: 3}")
    s.add_argument("--prob", type=float, default=None, help="event probability 0-1 (adds a probability-weighted line)")
    s.set_defaults(fn=cmd_estress)
    s = sp.add_parser("refresh", help="latest price -> facts -> rerun models (all holdings + watchlist by default)")
    s.add_argument("tickers", nargs="*"); s.add_argument("--all", action="store_true"); s.add_argument("--engine", action="store_true")
    s.add_argument("--no-rerun", action="store_true"); s.set_defaults(fn=cmd_refresh)
    s = sp.add_parser("outcomes", help="speculative outcome tree (companies/<T>/outcomes.yaml) or --sleeve basket")
    s.add_argument("tickers", nargs="*"); s.add_argument("--sleeve", action="store_true"); s.add_argument("--dry", action="store_true")
    s.add_argument("--tree", action="store_true", help="run the older four-branch outcomes.yaml even when speculative.yaml exists")
    s.set_defaults(fn=cmd_outcomes)
    s = sp.add_parser("check", help="pre-export consistency check (CIO view vs rejected items, method labels, currency, stale estimates)")
    s.set_defaults(fn=cmd_check)
    s = sp.add_parser("screen", help="quick screen of watchlist names without DD (light pass, not a model)")
    s.add_argument("tickers", nargs="*"); s.set_defaults(fn=cmd_screen)
    s = sp.add_parser("export", help="machine-readable snapshot for the Muse app -> muse-investing/data/expanse (push)")
    s.add_argument("--out"); s.add_argument("--no-push", action="store_true"); s.set_defaults(fn=cmd_export)
    s = sp.add_parser("fit", help="assess adding a watchlist name to the portfolio")
    s.add_argument("ticker"); s.add_argument("--weight", type=float); s.add_argument("--fund"); s.set_defaults(fn=cmd_fit)
    s = sp.add_parser("builds", help="compare portfolio builds (portfolio/builds/*.yaml)")
    s.add_argument("--suggest", action="store_true")
    s.add_argument("--force", action="store_true", help="with --suggest: rewrite the reference builds from today's holdings"); s.set_defaults(fn=cmd_builds)
    s = sp.add_parser("perf", help="approximate performance of current weights vs S&P 500 / NDX")
    s.add_argument("--force", action="store_true"); s.set_defaults(fn=cmd_perf)
    s = sp.add_parser("pack", help="reflow filings + write sources/pack.md (compact research index)")
    s.add_argument("tickers", nargs="+"); s.set_defaults(fn=cmd_pack)
    s = sp.add_parser("serial-check", help="value companies/<T>/serial_expanse.yaml standalone")
    s.add_argument("ticker"); s.set_defaults(fn=cmd_serial_check)
    s = sp.add_parser("pbstress", help="in-memory stress of the speculative playbook: 'path=value;path=value' per case (speculative.yaml paths)")
    s.add_argument("ticker")
    s.add_argument("cases", nargs="+")
    s.set_defaults(fn=lambda a: print("\n".join(__import__("expanse.playbook", fromlist=["pbstress"]).pbstress(
        __import__("expanse.io", fromlist=["company_dir"]).company_dir(a.ticker).name, a.cases))))
    s = sp.add_parser("ustress", help="in-memory stress of the unified model: 'key=value;key=value' per case")
    s.add_argument("ticker"); s.add_argument("cases", nargs="+")
    s.set_defaults(fn=lambda a: print("\n".join(__import__("expanse.unified", fromlist=["ustress"]).ustress(
        company_dir(a.ticker).name, a.cases))))
    s = sp.add_parser("new"); s.add_argument("ticker"); s.add_argument("--sleeve", choices=["core", "satellite", "speculative", "watchlist"])
    s.add_argument("--symbol"); s.add_argument("--name"); s.set_defaults(fn=cmd_new)
    s = sp.add_parser("status"); s.add_argument("tickers", nargs="*"); s.set_defaults(fn=cmd_status)
    s = sp.add_parser("baserates", help="outside view: share of similar companies that reached a revenue CAGR (SEC XBRL frames)")
    s.add_argument("ticker", nargs="?"); s.add_argument("--build", action="store_true", help="download / refresh the dataset")
    s.add_argument("--revenue", type=float, help="ad-hoc: revenue in USD m"); s.add_argument("--trailing", type=float)
    s.add_argument("--cagr", type=float, nargs="+", default=[0.10, 0.15]); s.add_argument("--horizon", type=int, default=5)
    s.set_defaults(fn=cmd_baserates)
    for name, fn in [("validate", cmd_validate), ("reverse", cmd_reverse), ("quality", cmd_quality),
                     ("edgar", cmd_edgar)]:
        s = sp.add_parser(name)
        s.add_argument("ticker")
        s.set_defaults(fn=fn)
    s = sp.add_parser("changelog"); s.add_argument("ticker")
    s.add_argument("--engine", action="store_true", help="diff Expanse-engine runs instead of unified runs")
    s.set_defaults(fn=cmd_changelog)
    s = sp.add_parser("run"); s.add_argument("ticker"); s.add_argument("--dry", action="store_true"); s.set_defaults(fn=cmd_run)
    s = sp.add_parser("price"); s.add_argument("ticker"); s.add_argument("--symbol"); s.set_defaults(fn=cmd_price)
    s = sp.add_parser("extract"); s.add_argument("file"); s.add_argument("ticker"); s.set_defaults(fn=cmd_extract)
    s = sp.add_parser("import"); s.add_argument("file"); s.add_argument("ticker")
    s.add_argument("--provider", choices=["tikr", "koyfin", "fiscal", "stockanalysis"], required=True); s.set_defaults(fn=cmd_import)
    s = sp.add_parser("rank"); s.add_argument("--json", action="store_true"); s.set_defaults(fn=cmd_rank)
    s = sp.add_parser("stress"); s.add_argument("ticker"); s.add_argument("cases", nargs="+"); s.set_defaults(fn=cmd_stress)
    s = sp.add_parser("portfolio"); s.set_defaults(fn=cmd_portfolio)
    s = sp.add_parser("apply"); s.add_argument("ticker"); s.add_argument("--file"); s.add_argument("--no-run", action="store_true")
    s.set_defaults(fn=cmd_apply)
    s = sp.add_parser("sources"); s.add_argument("ticker"); s.add_argument("--no-sec", action="store_true"); s.set_defaults(fn=cmd_sources)
    s = sp.add_parser("transcripts", help="latest earnings calls (notes folder first, then Motley Fool) -> sources/, manifest 'calls'")
    s.add_argument("tickers", nargs="+"); s.add_argument("--n", type=int, default=4); s.add_argument("--no-web", action="store_true")
    s.set_defaults(fn=cmd_transcripts)
    s = sp.add_parser("screenshot"); s.add_argument("ticker"); s.add_argument("images", nargs="*",
                   help="image paths; default = everything in companies/<T>/screenshots/")
    s.add_argument("--provider", default="fiscal", choices=["fiscal", "tikr", "koyfin", "stockanalysis"]); s.add_argument("--currency")
    s.add_argument("--no-fundamentals", action="store_true"); s.set_defaults(fn=cmd_screenshot)
    s = sp.add_parser("fetch"); s.add_argument("ticker"); s.add_argument("urls", nargs="+"); s.add_argument("--name")
    s.set_defaults(fn=cmd_fetch)
    s = sp.add_parser("ocr"); s.add_argument("image"); s.add_argument("ticker"); s.set_defaults(fn=cmd_ocr)
    s = sp.add_parser("buyzone"); s.add_argument("ticker"); s.set_defaults(fn=cmd_buyzone)
    s = sp.add_parser("monitors"); s.add_argument("ticker"); s.set_defaults(fn=cmd_monitors)
    s = sp.add_parser("verdict", help="structured verdict (verdict.yaml) for the watchlist cards and the company Summary tab")
    s.add_argument("ticker"); s.add_argument("--draft", action="store_true", help="write a draft from the latest runs + monitors")
    s.add_argument("--force", action="store_true"); s.set_defaults(fn=cmd_verdict)
    s = sp.add_parser("report"); s.add_argument("tickers", nargs="+"); s.add_argument("--title", default="Due diligence")
    s.set_defaults(fn=cmd_report)
    s = sp.add_parser("journal"); s.add_argument("ticker"); s.add_argument("--action", required=True); s.set_defaults(fn=cmd_journal)
    s = sp.add_parser("fundamentals"); s.add_argument("ticker"); s.add_argument("--export")
    s.add_argument("--provider", choices=["tikr", "koyfin", "fiscal", "stockanalysis"]); s.add_argument("--scale", type=float, default=1.0,
                   help="multiply export values (e.g. 0.001 if the export is in thousands)")
    s.add_argument("--currency"); s.set_defaults(fn=cmd_fundamentals)
    s = sp.add_parser("draft"); s.add_argument("ticker")
    s.add_argument("--variant", default="standard", choices=["standard", "embedded_lending", "serial_acquirer", "heico_type",
                                                             "retail_rollout", "broker_lender", "holdco_nav", "private_preipo"])
    s.add_argument("--sleeve", choices=["core", "satellite", "speculative", "watchlist"]); s.add_argument("--name")
    s.add_argument("--currency"); s.add_argument("--force", action="store_true"); s.set_defaults(fn=cmd_draft)
    s = sp.add_parser("switch"); s.add_argument("holding"); s.add_argument("candidate_cagr", type=float)
    s.add_argument("--thesis-break", action="store_true"); s.set_defaults(fn=cmd_switch)
    args = ap.parse_args(argv)
    args.fn(args)
    if args.cmd in ("unified", "run", "rank", "report", "journal", "apply", "gsheet", "quality", "outcomes", "refresh", "calendar", "pstress", "holdings", "weights", "news", "corner") and not getattr(args, "dry", False) \
            and not __import__("os").environ.get("EXPANSE_NO_UI"):
        from .ui import rebuild_quietly
        rebuild_quietly()


if __name__ == "__main__":
    main()
