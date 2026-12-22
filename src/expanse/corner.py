"""Portfolio Corner (Substack) generator: monthly draft markdown + chart images + weighted portfolio metrics.

    uv run expanse corner 2026-12            # -> portfolio/corner/2026-12/{corner.md, charts/*.png, metrics.json}

Sources: holdings (drifted to the latest prices), portfolio/history snapshots and portfolio/trades.yaml (trades of the
month), watchlist changes between snapshots, portfolio/perf.json (approximate, EUR), the Changes feed, the SEC/TIKR
fundamentals cache (portfolio metrics, with coverage), and portfolio/corner_groups.yaml (your Substack grouping).
Narrative and podcast picks are placeholders for the user. Everything is weights / percentages: no amounts, no share counts.
"""
from __future__ import annotations

import calendar
import datetime as dt
import glob
import json
from pathlib import Path

import yaml

from .alias import display
from .io import company_dir, root


def _month_bounds(month: str) -> tuple[dt.date, dt.date]:
    y, m = (int(x) for x in month.split("-"))
    return dt.date(y, m, 1), dt.date(y, m, calendar.monthrange(y, m)[1])


def _groups() -> dict:
    p = root() / "portfolio" / "corner_groups.yaml"
    return yaml.safe_load(p.read_text()) if p.exists() else {"groups": [], "labels": {}}


def _snapshots() -> list[tuple[dt.date, dict]]:
    out = []
    for p in sorted((root() / "portfolio" / "history").glob("holdings_*.yaml")):
        try:
            d = yaml.safe_load(p.read_text())
            out.append((dt.date.fromisoformat(str(d["as_of"])[:10]), d))
        except Exception:  # noqa: BLE001
            pass
    return sorted(out, key=lambda x: x[0])


def grouped_holdings(h: dict) -> tuple[list[dict], list[str]]:
    """[{group, weight, n, themes:[{name, items:[(label, weight)]}]}], unassigned tickers."""
    cfg = _groups()
    lab = cfg.get("labels") or {}
    w = {p["ticker"]: float(p["weight"]) for p in h["positions"]}
    used, out = set(), []
    for g in cfg.get("groups") or []:
        themes = []
        for th in g.get("themes") or []:
            items = [(lab.get(t, t), w[t]) for t in th.get("tickers") or [] if t in w]
            used |= {t for t in th.get("tickers") or [] if t in w}
            items.sort(key=lambda x: -x[1])
            if items:
                themes.append({"name": th["name"], "items": items})
        if themes:
            out.append({"group": g["name"], "weight": sum(x[1] for th in themes for x in th["items"]),
                        "n": sum(len(th["items"]) for th in themes), "themes": themes})
    rest = [t for t in w if t not in used]
    if rest:
        out.append({"group": "Other", "weight": sum(w[t] for t in rest), "n": len(rest),
                    "themes": [{"name": "Not yet grouped (edit portfolio/corner_groups.yaml)", "items": [(lab.get(t, t), w[t]) for t in rest]}]})
    return out, rest


def trades_in(month: str) -> list[dict]:
    a, b = _month_bounds(month)
    p = root() / "portfolio" / "trades.yaml"
    recs = (yaml.safe_load(p.read_text()) or {}).get("trades") if p.exists() else []
    out = [r for r in recs or [] if a <= dt.date.fromisoformat(str(r["date"])[:10]) <= b]
    if out:
        return out
    # fallback: derive from snapshots (no prices)
    snaps = _snapshots()
    before = [s for d, s in snaps if d < a]
    inside = [s for d, s in snaps if a <= d <= b]
    if not inside:
        return []
    old, new = (before[-1] if before else inside[0]), inside[-1]
    from .holdings_io import record_trades
    import tempfile

    import expanse.holdings_io as HI
    orig = HI.TRADES
    HI.TRADES = lambda: Path(tempfile.gettempdir()) / "corner_trades_tmp.yaml"
    try:
        (Path(tempfile.gettempdir()) / "corner_trades_tmp.yaml").unlink(missing_ok=True)
        return record_trades(old, new, [], str(b))
    finally:
        HI.TRADES = orig


def watchlist_changes(month: str) -> tuple[list[str], list[str]]:
    a, b = _month_bounds(month)
    snaps = _snapshots()
    before = [s for d, s in snaps if d < a]
    inside = [s for d, s in snaps if a <= d <= b]
    if not inside:
        return [], []
    old = {r["ticker"] for r in (before[-1] if before else inside[0]).get("watchlist") or []}
    new = {r["ticker"] for r in inside[-1].get("watchlist") or []}
    return sorted(new - old), sorted(old - new)


# ------------------------------------------------------------------ portfolio metrics (weighted, with coverage)

def _fund(t: str) -> dict | None:
    fs = sorted(glob.glob(str(company_dir(t) / "sources" / "fundamentals_*.json")))
    if not fs:
        return None
    try:
        return json.loads(Path(fs[-1]).read_text())
    except Exception:  # noqa: BLE001
        return None


def portfolio_metrics(h: dict) -> dict:
    """Weighted averages over names with data; each metric reports the weight it covers."""
    rows = []
    for p in h["positions"]:
        f = _fund(p["ticker"])
        if not f:
            continue
        d, ltm = f.get("derived") or {}, f.get("ltm") or {}
        rev = ltm.get("revenue")
        def r(x):
            return (x / rev) if (x is not None and rev) else None
        cfo, capex, sbc = ltm.get("cfo"), ltm.get("capex"), ltm.get("sbc")
        fcf = (cfo - abs(capex)) if (cfo is not None and capex is not None) else None
        nd, ebit, da = d.get("net_debt_simple"), ltm.get("ebit"), ltm.get("d_and_a")
        ebitda = (ebit + da) if (ebit is not None and da is not None) else None
        rows.append({"t": p["ticker"], "w": float(p["weight"]), "rev3": d.get("revenue_cagr_3y"), "rev5": d.get("revenue_cagr_5y"),
                     "opm": d.get("ltm_ebit_pct_rev") if d.get("ltm_ebit_pct_rev") is not None else r(ebit),
                     "fcfm": r(fcf), "sbc": r(sbc), "shares3": d.get("diluted_share_cagr_3y"),
                     "nd_ebitda": (nd / ebitda) if (nd is not None and ebitda and ebitda > 0) else None})
    tot = sum(float(p["weight"]) for p in h["positions"]) or 1
    out = {}
    labels = {"rev3": "Revenue growth, 3y CAGR", "rev5": "Revenue growth, 5y CAGR", "opm": "Operating margin (LTM)",
              "fcfm": "FCF margin (LTM, CFO − capex)", "sbc": "SBC / revenue (LTM)", "shares3": "Diluted share count, 3y CAGR",
              "nd_ebitda": "Net debt / EBITDA (LTM)"}
    for k, lab in labels.items():
        xs = [(x["w"], x[k]) for x in rows if isinstance(x[k], (int, float))]
        cov = sum(w for w, _ in xs)
        # drop / trim artefacts: share-count jumps from unit conversions (e.g. ACME Class A), pre-profit ratios
        if k == "shares3":
            xs = [(w, v) for w, v in xs if abs(v) <= 0.25]
            cov = sum(w for w, _ in xs)
        if k == "nd_ebitda":
            xs = [(w, max(-5.0, min(10.0, v))) for w, v in xs]
        out[k] = {"label": lab, "value": (sum(w * v for w, v in xs) / cov) if cov else None, "coverage": cov / tot}
    return out


# ------------------------------------------------------------------ charts

PAL = ["#4f8cff", "#b48cff", "#22c55e", "#f5a524", "#f2555a", "#39c5cf", "#f778ba", "#a5d6ff", "#ffa657", "#7ee787", "#d2a8ff", "#79c0ff"]


def _style():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"figure.facecolor": "#0b0e14", "axes.facecolor": "#0b0e14", "savefig.facecolor": "#0b0e14",
                         "text.color": "#e8ecf3", "axes.labelcolor": "#8b96a8", "xtick.color": "#8b96a8", "ytick.color": "#8b96a8",
                         "axes.edgecolor": "#222b3a", "font.size": 11, "font.family": "sans-serif"})
    return plt


def _donut(plt, items, title, path):
    items = [(k, v) for k, v in items if v > 0]
    fig, ax = plt.subplots(figsize=(8, 5.2), dpi=160)
    vals = [v for _, v in items]
    wedges, _ = ax.pie(vals, colors=PAL[:len(vals)] * 3, startangle=90, counterclock=False,
                       wedgeprops={"width": 0.38, "edgecolor": "#0b0e14", "linewidth": 2})
    ax.set_title(title, loc="left", fontsize=14, fontweight="bold", pad=12)
    ax.legend(wedges, [f"{k}  {v:.1%}" for k, v in items], loc="center left", bbox_to_anchor=(1.0, 0.5), frameon=False, fontsize=10.5)
    ax.text(0, 0, "Expanse Stocks", ha="center", va="center", fontsize=9, color="#8b96a8")
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def charts(h: dict, outdir: Path, grouped: list[dict], perf: dict | None) -> list[Path]:
    from .analytics import REGION_LABEL, geography
    plt = _style()
    outdir.mkdir(parents=True, exist_ok=True)
    files = []
    # 1 group donut
    _donut(plt, [(g["group"], g["weight"]) for g in grouped], "Allocation by group", outdir / "allocation_groups.png")
    files.append(outdir / "allocation_groups.png")
    # 2 country of origin
    cty = {}
    for p in h["positions"]:
        cty[p.get("country") or "—"] = cty.get(p.get("country") or "—", 0) + float(p["weight"])
    _donut(plt, sorted(cty.items(), key=lambda x: -x[1]), "Country of origin", outdir / "allocation_country.png")
    files.append(outdir / "allocation_country.png")
    # 3 revenue geography (look-through)
    geo = geography()
    reg, cov = {}, 0.0
    for p in h["positions"]:
        g = geo.get(p["ticker"])
        if not g:
            continue
        cov += float(p["weight"])
        for k, lab in REGION_LABEL.items():
            reg[lab] = reg.get(lab, 0) + float(p["weight"]) * float(g.get(k) or 0)
    if cov:
        _donut(plt, sorted(((k, v / cov) for k, v in reg.items()), key=lambda x: -x[1]), "Revenue geography (look-through)", outdir / "allocation_revenue_geo.png")
        files.append(outdir / "allocation_revenue_geo.png")
    # 4 top holdings bars
    lab = (_groups().get("labels") or {})
    top = sorted(h["positions"], key=lambda p: -float(p["weight"]))[:15]
    fig, ax = plt.subplots(figsize=(8, 5.6), dpi=160)
    ys = list(range(len(top)))[::-1]
    ax.barh(ys, [float(p["weight"]) * 100 for p in top], color="#4f8cff", height=0.62)
    ax.set_yticks(ys)
    ax.set_yticklabels([lab.get(p["ticker"], p["ticker"]) for p in top])
    for y, p in zip(ys, top):
        ax.text(float(p["weight"]) * 100 + 0.08, y, f"{float(p['weight']):.1%}", va="center", fontsize=9.5)
    ax.set_title("Top 15 holdings (weight)", loc="left", fontsize=14, fontweight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_xlabel("% of portfolio")
    fig.tight_layout()
    fig.savefig(outdir / "top_holdings.png", bbox_inches="tight")
    plt.close(fig)
    files.append(outdir / "top_holdings.png")
    # 5 performance bars vs benchmarks
    if perf and perf.get("windows"):
        ws = [(k, w) for k, w in perf["windows"].items() if k in ("1M", "3M", "YTD", "1Y")]   # 3Y/5Y are back-tests: not in the Corner
        fig, ax = plt.subplots(figsize=(8, 4.2), dpi=160)
        x = range(len(ws))
        series = [("Expanse Stocks", "portfolio", "#4f8cff"), ("S&P 500", "S&P 500", "#94a3b8"), ("Nasdaq-100", "Nasdaq-100", "#b48cff")]
        bw = 0.26
        for i, (name, key, col) in enumerate(series):
            vals = [(w.get(key) or 0) * 100 for _, w in ws]
            bars = ax.bar([xi + (i - 1) * bw for xi in x], vals, bw, label=name, color=col)
            for b_, v in zip(bars, vals):
                ax.text(b_.get_x() + b_.get_width() / 2, v + (0.4 if v >= 0 else -1.2), f"{v:.1f}%", ha="center", fontsize=8.5)
        ax.set_xticks(list(x))
        ax.set_xticklabels([k for k, _ in ws])
        ax.axhline(0, color="#222b3a")
        ax.legend(frameon=False, fontsize=10)
        ax.set_title("Performance in EUR (approximate, weights-based)", loc="left", fontsize=13, fontweight="bold")
        ax.spines[["top", "right"]].set_visible(False)
        fig.tight_layout()
        fig.savefig(outdir / "performance.png", bbox_inches="tight")
        plt.close(fig)
        files.append(outdir / "performance.png")
    return files


# ------------------------------------------------------------------ draft

def _pc(x, d=1, sign=False):
    return "—" if x is None else (f"{x * 100:+.{d}f}%" if sign else f"{x * 100:.{d}f}%")


def build(month: str | None = None, write: bool = True) -> dict:
    from .extras import what_changed
    from .holdings_io import load
    month = month or dt.date.today().strftime("%Y-%m")
    a, b = _month_bounds(month)
    h = load()
    lab = (_groups().get("labels") or {})
    grouped, unassigned = grouped_holdings(h)
    trades = trades_in(month)
    added, removed = watchlist_changes(month)
    perf_p = root() / "portfolio" / "perf.json"
    perf = json.loads(perf_p.read_text()) if perf_p.exists() else None
    metrics = portfolio_metrics(h)
    changes = [c for c in what_changed(since_days=max(7, (dt.date.today() - a).days + 1), threshold_pts=1.0)
               if c.get("big") and c.get("kind") == "unified"][:8]
    nm = month_name = dt.date(a.year, a.month, 1).strftime("%B %Y")
    L = [f"# {month_name} Portfolio Corner", "",
         f"*Last update: {dt.date.today():%d-%b-%Y}. Weights as of {(h.get('drift') or {}).get('prices_as_of') or h.get('as_of')}.*", "",
         "> ✍️ **[Your narrative here]** — what changed in your thinking this month, the main move, and why.", "",
         "## 💼 Portfolio holdings", ""]
    for g in grouped:
        L.append(f"**{g['group']} ({g['n']}) {g['weight'] * 100:.1f}%**")
        for th in g["themes"]:
            L.append(f"- {th['name']}: " + " | ".join(f"{w * 100:.1f}% {t}" for t, w in th["items"]))
        L.append("")
    cash = float(h.get("cash") or 0)
    if cash:
        L += [f"Cash: {cash * 100:.1f}%", ""]
    if unassigned:
        L += [f"> ⚠️ Not yet grouped: {', '.join(unassigned)} (edit `portfolio/corner_groups.yaml`).", ""]
    L += [f"## 📅 {month_name} – Portfolio trades", ""]
    kinds = [("sold", "🔻 Positions sold"), ("initiated", "🆕 Positions initiated"), ("increased", "➕ Added to"), ("trimmed", "➖ Trimmed")]
    if not trades:
        L += ["No trades recorded this month (trades are logged when you save holdings in the dashboard editor).", ""]
    for k, title in kinds:
        xs = [t for t in trades if t["kind"] == k]
        if not xs:
            continue
        L += [f"**{title} ({a:%-d %b} – {b:%-d %b})**"]
        for t in xs:
            name = lab.get(t["ticker"], t["ticker"])
            px = f" at {t['price']:g}{(' ' + t['ccy']) if t.get('ccy') else ''}" if t.get("price") is not None else ""
            vs = f", {t['vs_avg_cost'] * 100:+.1f}% vs average purchase" if t.get("vs_avg_cost") is not None else ""
            if k == "sold":
                L.append(f"- 🔹 **{name}** — sold{px}{vs} · previous weight {_pc(t.get('weight_before'))}")
            elif k == "initiated":
                L.append(f"- 🔹 **{name}** — bought{px} · weight {_pc(t.get('weight_after'))}")
            else:
                L.append(f"- 🔹 **{name}** — {_pc(t.get('weight_before'))} → {_pc(t.get('weight_after'))}{px}")
            if t.get("note"):
                L.append(f"  - {t['note']}")
        L.append("")
    L += ["## 👀 Watchlist", ""]
    L += [f"- Added: {', '.join(lab.get(x, x) for x in added) or 'none'}", f"- Removed: {', '.join(lab.get(x, x) for x in removed) or 'none'}", ""]
    L += ["## 📊 Portfolio quality metrics (weighted)", "", "| Metric | Portfolio | Coverage (weight) |", "|---|---|---|"]
    for k, m in metrics.items():
        v = m["value"]
        val = "—" if v is None else (f"{v:.2f}x" if k == "nd_ebitda" else _pc(v))
        L.append(f"| {m['label']} | {val} | {m['coverage'] * 100:.0f}% |")
    L += ["", "*Weighted over names with filings data; coverage shows the share of the portfolio included. Some names report non-adjusted "
          "earnings (serial acquirers), heavy-capex names depress FCF margins, and share-count jumps above 25% a year (unit conversions, "
          "e.g. ACME Class A) are excluded.*", ""]
    if perf:
        L += ["## 📈 Performance (approximate, EUR)", "", "| Window | Expanse Stocks | S&P 500 | Nasdaq-100 |", "|---|---|---|---|"]
        for k, w in ((k, w) for k, w in perf["windows"].items() if k in ("1M", "3M", "YTD", "1Y")):
            L.append(f"| {k} | {_pc(w.get('portfolio'))} | {_pc(w.get('S&P 500'))} | {_pc(w.get('Nasdaq-100'))} |")
        L += ["", f"*Weights-based estimate (chained between snapshots; earlier periods hold the first snapshot's weights), benchmarks total return, prices to {perf.get('as_of_prices')}. Official TWR / MWR figures come from "
              "Acme.*", ""]
    if changes:
        L += ["## 🧮 What changed in my models", ""]
        for c in changes:
            L.append(f"- **{lab.get(c['ticker'], c['ticker'])}**: 5y return {_pc(c.get('ret'))} ({c['delta_pts']:+.1f} pts vs the previous run"
                     + (f"; price {_pc(c.get('price_move'), 0, True)}" if c.get("price_move") else "") + ")")
        L.append("")
    L += ["## 🎧 Podcast picks", "", "> ✍️ **[Your podcast picks]**", "",
          "---", "*Research and education, not investment advice. I hold the positions discussed. Data as of the dates shown.*"]
    md = "\n".join(L)
    out = {"month": month, "markdown": md, "metrics": metrics, "trades": trades, "watch_added": added, "watch_removed": removed}
    if write:
        d = root() / "portfolio" / "corner" / month
        d.mkdir(parents=True, exist_ok=True)
        (d / "corner.md").write_text(display(md))
        (d / "metrics.json").write_text(json.dumps({"metrics": metrics, "trades": trades}, indent=1, default=str))
        out["charts"] = [str(p.relative_to(root())) for p in charts(h, d / "charts", grouped, perf)]
        out["dir"] = str(d.relative_to(root()))
    return out
