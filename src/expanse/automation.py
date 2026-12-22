"""Phase-2 automation: apply CIO rulings, buy zones, monitors, generated reports and journal entries.

rulings.yaml format (companies/<T>/rulings.yaml):
    date: 2026-11-25
    rulings:
      - id: R1
        point: "Base margin too low after GM step-up"
        ruling: accepted | partly | rejected
        edits: {drivers.ebit_margin.y5: 0.375, drivers.ebit_margin.y10: 0.365}   # applied unless rejected
        proposed: {drivers.ebit_margin.y5: 0.38}                                 # optional: red-team version (measured)
        reason: "..."
"""
from __future__ import annotations

import datetime as dt
import io
import json
import re
from pathlib import Path

import yaml
from ruamel.yaml import YAML

from .io import company_dir, load_assumptions, root
from .scenarios import run_valuation
from .schema import Assumptions
from .legacy import upgrade as _legacy_upgrade


def _ry():
    y = YAML()
    y.preserve_quotes = True
    y.width = 4096
    return y


def _set_rt(doc, path: str, val):
    keys = path.split(".")
    cur = doc
    for k in keys[:-1]:
        cur = cur[int(k)] if isinstance(cur, list) else cur[k]
    last = keys[-1]
    if isinstance(cur, list):
        old = cur[int(last)]
        cur[int(last)] = val
    else:
        old = cur.get(last)
        cur[last] = val
    return old


def _measure(base: dict, edits: dict) -> tuple[float, float]:
    import copy

    from .stress import _set
    d = copy.deepcopy(base)
    for k, v in edits.items():          # set directly (values may contain commas, e.g. text)
        _set(d, k, v)
    r = run_valuation(Assumptions.model_validate(d))
    return r.weighted["central"]["cagr_5y_eur"], r.monte_carlo["p_gt_hurdle_5y"]


def _unified_measure(ticker: str, rulings: list) -> dict:
    """{id: Δ5y} for rulings with a `unified:` key (list of {key, value} overrides, or a 'k=v;k=v' ustress string),
    measured alone against the unified decision model (fix 2026-12-22: unified rulings used to show +0.0pt)."""
    if not (company_dir(ticker) / "unified.yaml").exists() or not any(r.get("unified") for r in rulings):
        return {}
    from . import unified as U
    u, _, _, models = U.build_models(ticker)
    price = models[0][0].price
    drift = (u.get("currency") or {}).get("fx_drift_vs_eur", 0.0)
    b = U._weighted(models, price, drift)["cagr_5y_eur"]
    out = {}
    for r in rulings:
        x = r.get("unified")
        if not x:
            continue
        if isinstance(x, str):
            ovs = []
            for part in x.split(";"):
                k, v = part.split("=", 1)
                ovs.append({"key": k.strip(), "value": U.parse_ov_value(v)})
        else:
            ovs = list(x)
        _, _, _, ms = U.build_models(ticker, u, ovs)
        out[r["id"]] = U._weighted(ms, price, drift)["cagr_5y_eur"] - b
    return out


def apply_rulings(ticker: str, rulings_path: Path | None = None, run: bool = True) -> str:
    cdir = company_dir(ticker)
    rp = rulings_path or cdir / "rulings.yaml"
    R = yaml.safe_load(rp.read_text())
    ap = cdir / "assumptions.yaml"
    base = yaml.safe_load(ap.read_text())
    runs = sorted(p for p in (cdir / "runs").iterdir() if (p / "assumptions.yaml").exists()) if (cdir / "runs").exists() else []
    if runs and yaml.safe_load((runs[-1] / "assumptions.yaml").read_text()) != base:
        raise RuntimeError(f"assumptions.yaml differs from the latest saved run ({runs[-1].name}). Run `expanse run {ticker}` "
                           "first (or restore it) so the rulings are measured against the model the reviewers audited.")
    b0 = run_valuation(Assumptions.model_validate(base))
    c0, p0 = b0.weighted["central"]["cagr_5y_eur"], b0.monte_carlo["p_gt_hurdle_5y"]
    date = str(R.get("date") or dt.date.today())
    rows = []
    applied: dict = {}
    uni = _unified_measure(ticker, R["rulings"])
    for r in R["rulings"]:
        prop = r.get("proposed") or r.get("edits") or {}
        mc, mp = _measure(base, prop) if prop else (c0, p0)
        rows.append((r, mc - c0, mp, uni.get(r["id"])))
        if r["ruling"] in ("accepted", "partly") and r.get("edits"):
            applied.update({k: (v, r["id"]) for k, v in r["edits"].items()})
    # round-trip edit preserving comments/sources
    y = _ry()
    doc = y.load(ap.read_text())
    log = []
    for path, (val, rid) in applied.items():
        old = _set_rt(doc, path, val)
        log.append(f"{path}: {old} → {val} ({rid})")
    entry = f"{date}: " + "; ".join(log) if log else f"{date}: no edits applied"
    if "ruling_log" in doc:
        doc["ruling_log"].append(entry)
    else:
        doc["ruling_log"] = [entry]
    buf = io.StringIO()
    y.dump(doc, buf)
    new_text = buf.getvalue()
    Assumptions.model_validate(yaml.safe_load(new_text))
    ap.write_text(new_text)
    a1 = load_assumptions(ticker)
    r1 = run_valuation(a1)
    c1, p1 = r1.weighted["central"]["cagr_5y_eur"], r1.monte_carlo["p_gt_hurdle_5y"]
    md = [f"### {ticker} — CIO rulings {date} (net: central {c0:.1%} → **{c1:.1%}**, P(>15%) {p0:.0%} → {p1:.0%})",
          "| # | Side | Point | Engine (proposal alone) | Unified (proposal alone) | Ruling | Applied | Reason |", "|---|---|---|---|---|---|---|---|"]
    for r, dc, mp, du in rows:
        ed = ", ".join(f"`{k}`={v}" for k, v in (r.get("edits") or {}).items()) if r["ruling"] != "rejected" else "—"
        side = r.get("side") or ("bull" if str(r["id"]).upper().startswith("B") else "bear")
        eng = f"{dc*100:+.1f}pt (P>15 {mp:.0%})" if (r.get("proposed") or r.get("edits")) else "—"
        md.append(f"| {r['id']} | {side} | {r['point']} | {eng} | {('%+.1fpt' % (du * 100)) if du is not None else '—'} | **{r['ruling']}** | {ed} | {r.get('reason', '')} |")
    out = "\n".join(md) + "\n"
    (cdir / f"rulings_{date}.md").write_text(out)
    if run:
        import subprocess
        subprocess.run(["uv", "run", "expanse", "run", ticker], cwd=root(), check=True)
        subprocess.run(["uv", "run", "expanse", "changelog", ticker], cwd=root(), check=False, capture_output=True)
    return out


# ---------------------------------------------------------------- buy zone

def buyzone(ticker: str, targets=(0.12, 0.15)) -> dict:
    import copy

    from scipy.optimize import brentq

    a = load_assumptions(ticker)
    base = a.model_dump(mode="json")
    p0 = base["market"]["price"]["value"]

    def f(p, tg):
        d = copy.deepcopy(base)
        d["market"]["price"]["value"] = p
        return run_valuation(Assumptions.model_validate(d), mc=False).weighted["central"]["cagr_5y_eur"] - tg

    out = {"price": p0, "currency": base["market"]["trading_currency"]}
    for tg in targets:
        try:
            out[f"price_for_{int(tg*100)}pct"] = round(brentq(lambda p: f(p, tg), p0 * 0.05, p0 * 4, xtol=1e-3), 2)
        except ValueError:
            out[f"price_for_{int(tg*100)}pct"] = None
    return out


# ---------------------------------------------------------------- monitors from redteam table

def _tonum(s: str):
    m = re.search(r"([-−]?)\s*(?:[$€£]|SEK|USD|EUR|C\$)?\s*(\d+(?:[.,]\d+)?)", s.replace(",", ""))
    if not m:
        return None
    x = float(m.group(2)) * (-1 if m.group(1) else 1)          # '−$40bn' keeps its sign
    return x / 100 if "%" in s[m.end():m.end() + 2] else x


def monitors_from_redteam(ticker: str) -> Path:
    """Parse the falsification-test table(s) in redteam.md (columns: metric | bear/breaks | bull/supports | visible by)."""
    cdir = company_dir(ticker)
    txt = (cdir / "redteam.md").read_text()
    sec = re.split(r"(?im)^#+\s*(?:4a?\.?|\S*\s*)?\s*falsification", txt)
    tables = []
    for chunk in sec[1:]:
        chunk = re.split(r"(?m)^#+\s", chunk, maxsplit=1)[0]        # stop at the next heading
        lines, cur = [], []
        for ln in chunk.splitlines():
            if ln.strip().startswith("|"):
                cur.append(ln)
            elif cur:
                break                                                  # first table only
        if len(cur) >= 3:
            hdr0 = cur[0].lower()
            if "metric" in hdr0 and any(w in hdr0 for w in ("break", "bear", "support", "bull")):
                tables.append(cur)
    inds = []
    for lines in tables:
        hdr = [h.strip().lower() for h in lines[0].strip("|").split("|")]

        def col(*names):
            for i, h in enumerate(hdr):
                if any(n in h for n in names):
                    return i
            return None

        im = col("metric")
        ib = col("break", "bear confirmed", "bear")
        isup = col("support", "refuted", "bull", "weakened", "holds")
        iv = col("visible", "date", "by")
        for ln in lines[2:]:
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if im is None or len(cells) <= max(x for x in (im, ib, isup) if x is not None):
                continue
            metric = re.sub(r"\*\*", "", cells[im])
            if not metric or set(metric) <= set("-: "):
                continue
            brk = cells[ib] if ib is not None else ""
            sup = cells[isup] if isup is not None else ""
            low_better = bool(re.search(r"(?i)[>≥]|above|more than|rises|higher", brk)) and not re.search(r"(?i)[<≤]|below", brk)
            inds.append({"name": metric[:90], "direction": "lower_is_better" if low_better else "higher_is_better",
                         "supports": _tonum(sup), "breaks": _tonum(brk), "supports_text": sup[:200], "breaks_text": brk[:200],
                         "visible_by": cells[iv] if iv is not None and iv < len(cells) else None,
                         "source": "redteam.md falsification tests", "last": None, "last_period": None})
    p = cdir / "monitors.yaml"
    header = (f"# {ticker} — monitoring indicators generated by `expanse monitors` from redteam.md on {dt.date.today()}.\n"
              "# supports/breaks numbers are parsed from the text; check *_text and fill last/last_period each quarter.\n")
    p.write_text(header + yaml.safe_dump({"as_of": str(dt.date.today()), "indicators": inds}, sort_keys=False,
                                         allow_unicode=True, width=160))
    return p


# ---------------------------------------------------------------- report + journal

def _latest_run(t: str) -> Path:
    """Latest unified run if one exists (it drives decisions), else the latest engine run."""
    runs = sorted(p for p in (company_dir(t) / "runs").iterdir() if (p / "results.json").exists() and "_outcomes" not in p.name and "_speculative" not in p.name)
    uni = [p for p in runs if "_unified" in p.name]
    return (uni or runs)[-1]


def _pc(x, d=1):
    return "n/a" if x is None else f"{x*100:.{d}f}%"


def company_block(t: str) -> dict:
    rd = _latest_run(t)
    R = _legacy_upgrade(json.loads((rd / "results.json").read_text()))
    q = yaml.safe_load((company_dir(t) / "quality.yaml").read_text()) if (company_dir(t) / "quality.yaml").exists() else None
    bz = R.get("buyzone") or {}
    return {"t": t, "run": rd.name, "R": R, "q": q, "bz": bz}


def generate_report(tickers: list[str], title: str, out: Path | None = None) -> Path:
    from . import portfolio as P

    h = P.load_holdings()
    wt = {p["ticker"]: p for p in h["positions"]}
    blocks = [company_block(t) for t in tickers]
    L = [f"# {title} ({dt.date.today()})", "",
         "> **Generated by `expanse report`**: every table comes from engine output. "
         "Sections marked ✍️ are for the CIO to write (verdict, debate, fit).", "",
         "Engine runs: " + ", ".join(f"`companies/{b['t']}/runs/{b['run']}/`" for b in blocks) +
         " (report.md, results.json, **model.xlsx**).", "", "## 0. Verdict", "",
         "✍️ _CIO verdict: action, size and one-line reason per name._", ""]
    hdr = "| | " + " | ".join(f"**{b['t']}** ({wt[b['t']]['weight']:.1%}, {wt[b['t']]['sleeve']})" if b['t'] in wt
                                  else f"**{b['t']}** (candidate)" for b in blocks) + " |"
    L += [hdr, "|---|" + "---|" * len(blocks)]

    def row(name, fn):
        L.append(f"| {name} | " + " | ".join(fn(b) for b in blocks) + " |")

    row("Model", lambda b: ("unified (" + ("the user " if (b['R'].get('three_way') or {}).get('user_sheet', {}).get('value_ps') is not None else "Expanse-built ") + b['R']['variant'].replace('unified_', '') + ")") if b['R'].get('model') == 'unified' else f"engine ({b['R']['variant']})")
    row("Quality Q", lambda b: f"**{b['R'].get('quality_score') or 0:.1f}**")
    row("Central 5y EUR CAGR", lambda b: f"**{_pc(b['R']['weighted']['central']['cagr_5y_eur'])}** (10y {_pc(b['R']['weighted']['central']['cagr_10y_eur'])})")
    row("Value / share · upside", lambda b: f"{b['R']['weighted']['central']['value_today']:,.1f} · {_pc(b['R']['weighted']['central'].get('upside_to_value'))}")
    row("Long-run implied return (EUR)", lambda b: _pc(b['R'].get('irr_long_run_eur')))
    _cio = lambda b: ((b['R'].get('three_way') or {}).get('cio_view') or {})  # noqa: E731
    row("CIO view: 5y / long-run (with proposals)", lambda b: (f"**{_pc(_cio(b).get('cagr_5y_eur'))}** / {_pc(_cio(b).get('irr_long_run_eur'))}"
                                                          if _cio(b).get('cagr_5y_eur') is not None else "= your (no proposals)"))
    _eng = lambda b: ((b['R'].get('three_way') or {}).get('expanse_engine') or {})  # noqa: E731
    row("Expanse engine 5y: central / pure DCF", lambda b: f"{_pc(_eng(b).get('central_5y_eur'))} / {_pc(_eng(b).get('pure_dcf_5y_eur'))}")

    def _gap(b):
        g = _eng(b).get("gap") or {}
        if not g or "error" in g or b['R'].get('model') != 'unified':
            return "—"
        from .unified import gap_steps
        w = b['R']['weighted']['central']
        s = gap_steps(g, w['value_today'], w['cagr_5y_eur'])
        return " · ".join(f"{x['delta_5y_pts']:+.1f}" for x in s[1:])
    row("Engine → unified 5y gap (pts): discount rate · exit method · business", _gap)

    def _brate(b):
        br = (b['R'].get('base_rates') or {}).get('y5') or {}
        x = (br.get('required') or {}).get('unified Base case') or {}
        if x.get('share_reached') is None:
            return "—"
        from .baserates import label
        return f"{x['cagr']:.1%} → {x['share_reached']:.0%} of {br['n_peers']} peers ({label(x['share_reached'])})"
    row("Base rate: unified Base 5y revenue CAGR → share of similar companies that did it", _brate)
    row("Floor / upper 5y", lambda b: f"{_pc(b['R']['weighted']['strict']['cagr_5y_eur'])} / {_pc(b['R']['weighted']['upper']['cagr_5y_eur'])}")
    row("P(>15%) 5y", lambda b: f"**{_pc(b['R']['monte_carlo'].get('p_gt_hurdle_5y'), 0)}**")
    row("P(loss) 5y", lambda b: _pc(b['R']['monte_carlo'].get('p_loss_5y'), 0))
    row("Confidence", lambda b: b['R']['confidence']['final'])
    row("Ranking score", lambda b: f"{b['R'].get('ranking_score') or 0:.2f}")
    row("Price", lambda b: f"{b['R']['market']['price']:,.2f} {b['R']['market']['currency']} ({b['R']['market']['price_date']})")
    row("Buy zone (central 12% / 15%)", lambda b: " / ".join(f"{x:,.2f}" if isinstance(x, (int, float)) else str(x) for x in (b['bz'].get('price_for_12pct'), b['bz'].get('price_for_15pct'))) if b['bz'] else "run `expanse buyzone`")
    L += ["", "## Scenarios (central 5y EUR CAGR, probability)", "",
          "| | " + " | ".join(b["t"] for b in blocks) + " |", "|---|" + "---|" * len(blocks)]
    names = []
    for b in blocks:
        for s in b["R"]["scenarios"]:
            if s not in names:
                names.append(s)
    for s in names:
        L.append(f"| {s} | " + " | ".join(
            (f"{_pc(b['R']['scenarios'][s]['central']['cagr_5y_eur'])} ({b['R']['scenarios'][s]['probability']:.0%})"
             if s in b["R"]["scenarios"] else "—") for b in blocks) + " |")
    L += ["", "## What the price implies", ""]
    for b in blocks:
        if b["R"].get("model") == "unified":
            L.append(f"- **{b['t']}** (unified): long-run implied return at today's price "
                     f"{_pc(b['R'].get('irr_long_run_eur'))} vs WACC {_pc(b['R']['market']['wacc'])}; "
                     f"price for 15% 5y {(b['bz'].get('price_for_15pct') or 0):,.2f}.")
            continue
        rv = b["R"].get("reverse_dcf") or {}
        pi, nd = rv.get("price_implied_strict"), next((v for k, v in rv.items() if k.startswith("needed_for")), None)
        L.append(f"- **{b['t']}**: price implies Y1–5 revenue CAGR {_pc(pi['revenue_cagr_y1_5']) if isinstance(pi, dict) else pi}"
                 f"; base {_pc(rv.get('base_case', {}).get('revenue_cagr_y1_5'))}; 15% needs "
                 f"{_pc(nd['revenue_cagr_y1_5']) if isinstance(nd, dict) else nd}.")
    L += ["", "## Debate and CIO rulings (red team = bear, bull advocate = bull)", "", "✍️ _Key bull vs bear points per name._", ""]
    for b in blocks:
        rf = sorted(company_dir(b["t"]).glob("rulings_*.md"))
        L.append(rf[-1].read_text() if rf else f"_{b['t']}: no rulings file._")
    L += ["## Quality", "", "| Factor | " + " | ".join(b["t"] for b in blocks) + " |", "|---|" + "---|" * len(blocks)]
    facs = ["growth_runway", "durability", "moat", "margins_fcf", "economic_spread", "dependencies", "capital_allocation",
            "governance", "balance_sheet"]
    for f in facs:
        L.append(f"| {f} | " + " | ".join(str(b["q"]["factors"][f]["score"]) if b["q"] else "—" for b in blocks) + " |")
    L.append("| **Q** | " + " | ".join(f"**{b['R'].get('quality_score') or 0:.1f}**" for b in blocks) + " |")
    L += ["", "Moats: " + " · ".join(f"**{b['t']}** ({b['q']['moat_trend']}): {b['q']['moat_sentence']}" for b in blocks if b["q"]), ""]
    rk = P.build_rankings(h)
    ex = P.exposures(h)
    L += ["## Portfolio fit", "", "Forced ranking (core/satellite): " +
          ", ".join(f"{r['rank']}. {r['ticker']} ({r['score']:.1f})" for r in rk["core_satellite"]), "",
          f"Exposures (% portfolio): " + ", ".join(f"{k} {v:.1%}" for k, v in ex["totals_pct_portfolio"].items()) +
          f"; cash {ex['cash']:.1%}.", "", "✍️ _Fit, action, size and funding._", "",
          "## Engine flags", ""]
    for b in blocks:
        for fl in b["R"].get("flags", []):
            L.append(f"- {b['t']}: {fl[:300]}")
    p = out or root() / "portfolio" / "reviews" / f"{dt.date.today()}_{re.sub(r'[^a-z0-9]+', '_', title.lower()).strip('_')}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(L) + "\n")
    return p


def _add_word(t: str) -> str:
    try:
        from .outcomes import sleeve
        S = sleeve()
        return "passes (add candidate)" if t in (S.get("add_candidates") or []) else ("no adds (lowest evidence multiple)" if t == S.get("no_adds") else "not passed")
    except Exception:  # noqa: BLE001
        return "unknown"


def journal_entry(t: str, action: str) -> str:
    """Journal proposal stub from the DECISION number (fix 2026-12-22): speculative names -> the scenario playbook (evidence
    lens, payoff, P(loss), milestones); core / satellite -> the decision blend and its buy price (views listed beside it)."""
    from .ui import latest_runs
    from . import verdict as V
    from .holdings_io import raw
    h = raw()
    row = next((p for p in (h.get("positions") or []) + (h.get("watchlist") or []) if p["ticker"] == t), {})
    u, e, un, en = latest_runs(t)
    dc = V.decision(t, u, e, row.get("sleeve"))
    head = f"\n## {dt.date.today()} — {t} — {action} (PROPOSAL, awaiting the user)\n"
    if dc.get("view") == "playbook":
        from .playbook import latest as _pl, next_milestone
        pb = _pl(t) or {}
        ev = (pb.get("lenses") or {}).get("evidence") or {}
        cv = (pb.get("lenses") or {}).get("conviction") or {}
        w = ev.get("weights") or {}
        nm_ = next_milestone(pb) or {}
        txt = (head + f"- Decision model: speculative playbook, run {pb.get('as_of')} — evidence payoff {ev.get('expected_multiple') or 0:.2f}x "
               f"({_pc(ev.get('annual_return'))} a year over 10y), conviction {cv.get('expected_multiple') or 0:.2f}x, "
               f"P(loss) {_pc(ev.get('p_loss'), 0)}, P(−50%) {_pc(ev.get('p_loss_gt_50'), 0)}\n"
               f"- Stated probabilities (evidence): " + " / ".join(f"{(pb.get('labels') or {}).get(k, k)} {v:.0%}" for k, v in w.items()) + "\n"
               f"- Price for 1.0x: {dc.get('buy_below') and round(dc['buy_below'], 2)} {dc.get('ccy') or ''}; add test: "
               f"{_add_word(t)}\n"
               f"- Next milestone: {nm_.get('id') or '—'} by {nm_.get('by') or '—'} — {nm_.get('test') or ''}\n")
    else:
        vs = dc.get("views") or {}
        lab = {"owner": "You", "cio": "CIO view", "engine": "engine", "decision": "decision model"}
        R = u or e or {}
        probs = " / ".join(f"{k} {v['probability']:.0%}" for k, v in (R.get("scenarios") or {}).items())
        txt = (head + f"- Decision number: {dc.get('label')} — 5y EUR {_pc(dc.get('ret5'))}, long-run {_pc(dc.get('lr'))}"
               + (f" ({'; '.join(x for x in [dc.get('note')] if x)})" if dc.get("note") else "") + "\n"
               f"- Views: " + ", ".join(f"{lab.get(k, k)} {_pc(x.get('r5'))}" for k, x in vs.items()) + f" — runs {un or '—'} / {en or '—'}\n"
               f"- P(>15%) {_pc((R.get('monte_carlo') or {}).get('p_gt_hurdle_5y'), 0)}, Q {R.get('quality_score') or 0:.1f}, "
               f"confidence {(R.get('confidence') or {}).get('final')}; stated probabilities: {probs}\n"
               + (f"- Buy below (blend returns 15%): {dc['buy_below']:,.2f} {dc.get('ccy') or ''} vs price {dc.get('price')}\n" if dc.get("buy_below") else ""))
    txt += ("- Why / strongest counter-argument: ✍️\n"
            f"- Thesis-break signals: companies/{t}/monitors.yaml\n- your decision:\n")
    jp = root() / "portfolio" / "journal.md"
    jp.write_text(jp.read_text().rstrip() + "\n" + txt)
    return txt
