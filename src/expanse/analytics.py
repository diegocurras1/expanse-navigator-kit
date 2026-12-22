"""Portfolio analytics for the UI and CLI: exposures (sector / geography by revenue), fit assessment of a candidate,
portfolio builds and comparison, concentration, and approximate performance.

    uv run expanse fit EXMP [--weight 0.03] [--fund ACME]    # how would adding EXMP change the portfolio?
    uv run expanse builds                                    # compare portfolio/builds/*.yaml with the current portfolio
    uv run expanse perf                                      # approximate performance of current weights vs S&P 500 / NDX

All returns come from the latest engine / unified runs (your unified, CIO view and Expanse engine are kept separate).
Fit is a decision aid, not a rule: it reports the measurable deltas (expected return on the three views, quality,
concentration, driver overlap, geography, sleeve guidance) and lists the funding source the decision rules imply.
"""
from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path

import yaml

from .io import company_dir, load_profile, root

REGIONS = ["north_america", "latin_america", "europe", "asia_pacific", "rest_of_world"]
REGION_LABEL = {"north_america": "North America", "latin_america": "Latin America", "europe": "Europe",
                "asia_pacific": "Asia-Pacific", "rest_of_world": "Rest of world", "china": "of which China"}


def holdings() -> dict:
    from .holdings_io import load
    return load(drift=True)


def geography() -> dict:
    p = root() / "portfolio" / "geography.yaml"
    return (yaml.safe_load(p.read_text()) or {}).get("companies", {}) if p.exists() else {}


def thresholds() -> dict:
    """Decision thresholds used by Fit / Builds, read from profile.yaml (defaults = the 2026-12 values)."""
    p = load_profile()
    g = p.get("portfolio_guidance") or {}
    val = lambda k, d: (g.get(k) or {}).get("value", d) if isinstance(g.get(k), dict) else d  # noqa: E731
    return {"hurdle": float((p.get("objectives") or {}).get("target_cagr", 0.15)),
            "switch_gap": float((g.get("switch_rule") or {}).get("min_expected_return_gap", 0.03)),
            "low_line": float(val("low_return_line", 0.10)),
            "fallback_initial": float(val("fallback_initial", 0.07)),
            "stale_days": int(val("stale_price_days", 30))}


def metrics(t: str) -> dict:
    """Three views + quality + confidence + freshness for one ticker from the latest runs."""
    from .ui import latest_runs, views
    u, e, ur, er = latest_runs(t)
    v = views(u, e)
    pdate = ((u or {}).get("market") or {}).get("price_date") or ((e or {}).get("market") or {}).get("price_date")
    age = None
    try:
        age = (dt.date.today() - dt.date.fromisoformat(str(pdate)[:10])).days
    except Exception:  # noqa: BLE001
        pass
    return {"user5": v["user5"], "userLR": v["userLR"], "cio5": v["cio5"] if v.get("has_cio") else v["user5"],
            "cioLR": v["cioLR"] if v.get("has_cio") else v["userLR"], "eng5": v["eng5"], "q": v["q"], "conf": v["conf"],
            "p15": v["p15"], "modelled": v["model"] is not None, "run": ur or er, "b5": v.get("b5"), "bLR": v.get("bLR"),
            "price_date": str(pdate)[:10] if pdate else None, "age": age}


def _w(rows):
    return {r["ticker"]: float(r.get("weight") or 0) for r in rows}


def turnover(w0: dict[str, float], w1: dict[str, float]) -> float:
    """One-way turnover between two weight maps: half the sum of absolute weight changes."""
    return sum(abs(float(w1.get(t, 0)) - float(w0.get(t, 0))) for t in set(w0) | set(w1)) / 2


def _rows_by_ticker() -> dict:
    h = holdings()
    return {r["ticker"]: r for r in (h.get("candidates") or []) + (h.get("watchlist") or []) + h["positions"]}


def portfolio_stats(weights: dict[str, float], meta: dict[str, dict] | None = None, rows: dict | None = None) -> dict:
    """Weighted views, quality, P(>15%), concentration, exposures for a weight map {ticker: weight}.
    'p15' is the weight-average of each name's P(>15%), NOT a joint portfolio probability (no correlation model)."""
    from .sleeves import sector_group
    meta = meta if meta is not None else {}
    th = thresholds()
    rows = rows if rows is not None else _rows_by_ticker()
    geo = geography()
    tot = sum(weights.values()) or 1
    out = {"n": len([w for w in weights.values() if w > 0]), "invested": tot}
    for k in ("b5", "bLR", "user5", "userLR", "cio5", "cioLR", "eng5", "q", "p15"):
        xs = []
        for t, w in weights.items():
            m = meta.get(t) or metrics(t)
            meta[t] = m
            if m.get(k) is not None:
                xs.append((w, m[k]))
        cov = sum(w for w, _ in xs)
        out[k] = sum(w * x for w, x in xs) / cov if cov else None
        out[k + "_coverage"] = cov / tot
    # ex-speculative (Muse Part F): the build headline judges core + satellite on their DCFs; speculative names are judged on
    # the scenario model and never blended into a DCF average
    spec = {t for t in weights if (rows.get(t) or {}).get("sleeve") == "speculative"}
    for k in ("b5", "bLR", "user5", "cio5", "eng5"):
        xs = [(w, (meta.get(t) or {}).get(k)) for t, w in weights.items() if t not in spec and (meta.get(t) or {}).get(k) is not None]
        cw = sum(w for w, _ in xs)
        out[k + "_ex_spec"] = sum(w * x for w, x in xs) / cw if cw else None
    out["spec_share"] = sum(weights[t] for t in spec) / tot
    mx = max(weights.items(), key=lambda kv: kv[1]) if weights else (None, 0)
    out["largest"] = {"ticker": mx[0], "weight": mx[1] / tot if tot else 0}
    ws = sorted(weights.values(), reverse=True)
    out["top5"] = sum(ws[:5]) / tot
    out["top10"] = sum(ws[:10]) / tot
    out["hhi_eff_n"] = 1 / sum((w / tot) ** 2 for w in ws if w > 0) if ws else 0
    g = {r: 0.0 for r in REGIONS}
    g["china"] = 0.0
    cov = 0.0
    for t, w in weights.items():
        x = geo.get(t)
        if not x:
            continue
        cov += w
        for r in REGIONS:
            g[r] += w * (x.get(r) or 0)
        g["china"] += w * (x.get("china") or 0)
    out["geography"] = {k: v / cov for k, v in g.items()} if cov else {}
    out["geography_coverage"] = cov / tot
    _dec = lambda m: m.get("b5") if m.get("b5") is not None else m.get("user5")  # noqa: E731
    out["share_above_hurdle"] = sum(w for t, w in weights.items() if (_dec(meta.get(t) or {}) or -1) >= th["hurdle"]) / tot
    out["share_below_10_cio"] = sum(w for t, w in weights.items() if ((meta.get(t) or {}).get("cio5") is not None
                                                                     and meta[t]["cio5"] < th["low_line"])) / tot
    # exposures (reported, not capped): same definitions as portfolio.exposures (ETF look-through where given)
    ex = {"ai_hardware": 0.0, "mag7": 0.0, "nordic": 0.0, "us_listed": 0.0}
    sleeves, groups = {}, {}
    for t, w in weights.items():
        r = rows.get(t) or {}
        tags, lt = set(r.get("tags") or []), r.get("lookthrough") or {}
        ex["ai_hardware"] += w * lt.get("ai_hardware", 1.0 if "ai_hardware" in tags else 0.0)
        ex["mag7"] += w * lt.get("mag7", 1.0 if "mag7" in tags else 0.0)
        ex["nordic"] += w * (1.0 if "nordic" in tags else 0.0)
        ex["us_listed"] += w * (1.0 if r.get("listing") == "US" else 0.0)
        s = r.get("sleeve") or "—"
        sleeves[s] = sleeves.get(s, 0) + w
        g = sector_group(r) if r else "—"
        groups[g] = groups.get(g, 0) + w
    out["exposure"] = {k: v / tot for k, v in ex.items()}
    out["sleeves"] = {k: v / tot for k, v in sorted(sleeves.items(), key=lambda x: -x[1])}
    out["sector_groups"] = {k: v / tot for k, v in sorted(groups.items(), key=lambda x: -x[1])}
    stale = [t for t, w in weights.items() if w > 0 and ((meta.get(t) or {}).get("age") or 0) > th["stale_days"]]
    out["stale"] = sorted(stale)
    out["stale_weight"] = sum(weights[t] for t in stale) / tot
    return out


def group_weights(rows: list[dict], key: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for r in rows:
        out[r.get(key) or "—"] = out.get(r.get(key) or "—", 0) + float(r.get("weight") or 0)
    return dict(sorted(out.items(), key=lambda x: -x[1]))


# ------------------------------------------------------------------ fit assessment

def fit(candidate: str, weight: float | None = None, fund: str | None = None) -> dict:
    """Assess adding `candidate` (watchlist or existing holding) at `weight`, funded from `fund` (default: the
    lowest-ranked core/satellite holding per the decision rules; never the speculative sleeve unless broken)."""
    from . import portfolio as P
    h = holdings()
    prof = load_profile()
    pos = h["positions"]
    allrows = pos + (h.get("watchlist") or []) + (h.get("candidates") or [])
    cand = next((r for r in allrows if r["ticker"].upper() == candidate.upper()), None)
    if cand is None:
        raise KeyError(f"{candidate} not in holdings or watchlist")
    rk = P.build_rankings(h)
    th = thresholds()
    mx = th["fallback_initial"]                    # fallback initial reference (no global maximum since 2026-12-09)
    cur_w = next((float(r["weight"]) for r in pos if r["ticker"] == cand["ticker"]), 0.0)
    from .sleeves import size_flag, suggest
    sug = suggest(cand["ticker"], cand)
    ini = (sug.get("size_ref") or {}).get("initial_max") or mx
    # default: a starter position of ~half the initial reference (3% core / near-core, 2.5% satellite), or +1 pt if held
    weight = weight if weight is not None else (min(ini, cur_w + 0.01) if cur_w else round(min(ini, 0.03) if ini >= 0.07 else ini / 2, 3))
    add = weight - cur_w
    cs = rk["core_satellite"]
    w0 = _w(pos)
    w1 = dict(w0)
    w1[cand["ticker"]] = weight
    funded = []
    if add > 0:
        # fund from the named holding, else from the lowest-ranked core/satellite names in order until covered
        order = [fund] if fund else funding_order(exclude=cand["ticker"])
        need = add
        for ft in order:
            if need <= 1e-9:
                break
            take = min(need, w1.get(ft, 0))
            if take > 0:
                w1[ft] -= take
                need -= take
                funded.append((ft, take))
                if w1[ft] <= 1e-9:
                    w1.pop(ft)
        if need > 1e-9:
            funded.append(("cash (shortfall)", need))
    fund = " + ".join(f"{t} {x:.1%}" for t, x in funded) if funded else "—"
    fund_first = funded[0][0] if funded else None
    meta: dict = {}
    s0, s1 = portfolio_stats(w0, meta), portfolio_stats(w1, meta)
    m = meta.get(cand["ticker"]) or metrics(cand["ticker"])
    mf = meta.get(fund_first) or (metrics(fund_first) if fund_first and fund_first in w0 else {})
    # driver / sector overlap
    drv = cand.get("driver")
    overlap = [r["ticker"] for r in pos if r.get("driver") == drv and r["ticker"] != cand["ticker"]] if drv else []
    same_sector = [r["ticker"] for r in pos if r.get("sector") == cand.get("sector") and r["ticker"] != cand["ticker"]]
    tags = set(cand.get("tags") or [])
    # verdict signals
    sig = []
    hurdle, gap_min = th["hurdle"], th["switch_gap"]
    d5, c5 = m.get("user5"), m.get("cio5")
    if d5 is None and m.get("eng5") is None:
        sig.append(("data", "no model yet: run a /dd first"))
    else:
        if (d5 or -1) >= hurdle and (c5 or -1) >= hurdle:
            sig.append(("good", f"clears the {hurdle:.0%} hurdle on your and the CIO view ({d5:.1%} / {c5:.1%})"))
        elif (d5 or -1) >= hurdle:
            sig.append(("warn", f"clears {hurdle:.0%} only on your inputs ({d5:.1%}); CIO view {c5:.1%}"))
        else:
            sig.append(("bad", f"below the {hurdle:.0%} hurdle (the user {d5:.1%}" + (f", CIO {c5:.1%}" if c5 is not None else "") + ")"))
        if mf and mf.get("user5") is not None and d5 is not None:
            gap = d5 - mf["user5"]
            sig.append(("good" if gap >= gap_min else "warn", f"expected-return gap vs first funding source {fund_first}: {gap:+.1%} "
                        f"(switch rule needs ≥ {gap_min * 100:.0f} pts AND a thesis-break signal at {fund_first})"))
    q = m.get("q")
    if q is not None:
        sig.append(("good" if q >= 80 else "warn" if q >= 70 else "bad", f"quality Q {q:.1f} vs portfolio {s0['q']:.1f}"))
    if m.get("conf") == "low":
        sig.append(("warn", "model confidence low"))
    if overlap:
        sig.append(("warn", f"same economic driver as {', '.join(overlap)}" + (" (mark deliberate_overlap if intended)" if not cand.get("deliberate_overlap") else " (deliberate)")))
    sf = size_flag(weight, sug)
    sig.append(("warn" if sf else "info", f"sizing reference ({sug['size_key'].replace('_', ' ')}): "
                + (sf if sf else f"initial up to {ini:.0%}") + " · guidance, not a limit"))
    if sug.get("mismatch"):
        sig.append(("info", f"sleeve rule suggests {sug['suggested']} (label: {sug['label']}): {'; '.join(sug['reasons'])}"))
    if cand.get("sleeve") == "speculative":
        sig.append(("info", "speculative sleeve: buy in steps (ideally after 30%+ drawdowns); adds only if the playbook add test passes"))
    if any(any(r["ticker"] == ft and r.get("sleeve") == "speculative" for r in pos) for ft, _ in funded):
        sig.append(("bad", "funding from the speculative sleeve is not allowed unless its thesis is broken"))
    for tg in ("ai_hardware", "mag7", "nordic"):
        if tg in tags:
            sig.append(("info", f"adds {tg.replace('_', ' ')} exposure (reported, not capped)"))
    return {"candidate": cand, "weight": weight, "current_weight": cur_w, "fund": fund, "fund_metrics": mf, "metrics": m,
            "before": s0, "after": s1, "overlap": overlap, "same_sector": same_sector, "signals": sig}


def funding_order(exclude: str | None = None) -> list[str]:
    """Decision-rule funding order: plain satellites (lowest-ranked first), then near-core satellites, then core.
    Speculative is never a funding source."""
    from . import portfolio as P
    from .sleeves import suggest
    h = holdings()
    rk = P.build_rankings(h)["core_satellite"]
    byt = {r["ticker"]: r for r in h["positions"]}
    def tier(r):
        p = byt.get(r["ticker"], {})
        if p.get("sleeve") == "satellite":
            return 1 if suggest(r["ticker"], p).get("near_core") else 0
        return 2
    return [r["ticker"] for r in sorted(reversed(rk), key=lambda r: (tier(r), -r["rank"])) if r["ticker"] != exclude]


def sizing_flags(weights: dict) -> list[str]:
    """Sizing-reference alerts for a set of weights (guidance only)."""
    from .sleeves import size_flag, suggest
    h = holdings()
    rows = {r["ticker"]: r for r in (h["positions"] + (h.get("watchlist") or []))}
    out = []
    for t, w in sorted(weights.items(), key=lambda x: -float(x[1])):
        if t in rows:
            f = size_flag(float(w), suggest(t, rows[t]))
            if f and "alert" in f:
                out.append(f"{t}: {f}")
    return out


def fit_all() -> list[dict]:
    """Fit for every watchlist name with a model (UI 'Fit' page)."""
    h = holdings()
    out = []
    from .io import company_dir
    for r in (h.get("watchlist") or []) + (h.get("candidates") or []):
        if not company_dir(r["ticker"]).exists():
            continue                        # no DD yet
        try:
            out.append(fit(r["ticker"]))
        except Exception as e:  # noqa: BLE001
            out.append({"candidate": r, "error": str(e)})
    return rank_fits(out)


def rank_fits(fits: list[dict]) -> list[dict]:
    """Forced ranking of Fit results (no ties): portfolio Δ 5y on your model, then Δ CIO 5y, Δ Q, ticker.
    Names without a model (or with an error) rank last. Sets f['rank'] and f['delta']."""
    def d(f, k):
        a, b = (f.get("before") or {}).get(k), (f.get("after") or {}).get(k)
        return (b - a) if a is not None and b is not None else None
    for f in fits:
        f["delta"] = {k: d(f, k) for k in ("b5", "user5", "cio5", "eng5", "q", "p15", "top5", "hhi_eff_n")} if "error" not in f else {}
    def key(f):
        dl = f.get("delta") or {}
        lead = dl.get("b5") if dl.get("b5") is not None else dl.get("user5")
        has = "error" not in f and (f.get("metrics") or {}).get("modelled") and lead is not None
        return (0 if has else 1, -(lead or 0), -(dl.get("cio5") or 0), -(dl.get("q") or 0), f["candidate"]["ticker"])
    fits = sorted(fits, key=key)
    for i, f in enumerate(fits, 1):
        f["rank"] = i
    return fits


# ------------------------------------------------------------------ builds

def builds() -> list[dict]:
    """portfolio/builds/*.yaml: {name, note, weights: {ticker: weight}} (weights may sum to <1 = cash)."""
    d = root() / "portfolio" / "builds"
    out = [{"name": "Current", "note": "current holdings (drifted to latest prices)", "weights": _w(holdings()["positions"])}]
    if d.exists():
        for p in sorted(d.glob("*.yaml")):
            b = yaml.safe_load(p.read_text()) or {}
            b.setdefault("name", p.stem)
            b["file"] = p.name
            out.append(b)
    meta: dict = {}
    rows = _rows_by_ticker()
    w0 = out[0]["weights"]
    for b in out:
        b["weights"] = {k: float(v) for k, v in (b.get("weights") or {}).items()}
        b["stats"] = portfolio_stats(b["weights"], meta, rows)
        b["sizing_flags"] = sizing_flags(b["weights"])
        b["turnover"] = turnover(w0, b["weights"])
        b["missing"] = sorted(set(w0) - set(b["weights"]))      # current names the build omits
        b["added"] = sorted(set(b["weights"]) - set(w0))
    return out


def suggest_builds(force: bool = False) -> list[Path]:
    """Write two reference builds if none exist: 'Return-tilted' (CIO view) and 'Quality-tilted', each
    a reweighting of current holdings only (no new names), between 1% and each name's sizing alert (profile.yaml sizing)."""
    d = root() / "portfolio" / "builds"
    d.mkdir(parents=True, exist_ok=True)
    h = holdings()
    pos = h["positions"]
    meta = {r["ticker"]: metrics(r["ticker"]) for r in pos}
    from .sleeves import suggest
    caps = {}
    for r in pos:
        ref = suggest(r["ticker"], r).get("size_ref") or {}
        caps[r["ticker"]] = ref.get("alert") or ref.get("initial_max") or 0.07
    written = []

    def norm(tilt: dict, fixed: dict) -> dict:
        """Speculative and unmodelled names keep their exact weight (the user 2026-12-22); the tilted core + satellite names
        are rescaled to fill the rest, each between 1% and its sizing alert (capped names fixed, the rest rescaled again)."""
        room = 1.0 - sum(fixed.values())
        free = dict(tilt)
        out = {}
        for _ in range(20):
            s = sum(free.values())
            if not free or s <= 0:
                break
            sc = (room - sum(out.values())) / s
            hit = {k: (caps.get(k, 0.07) if v * sc > caps.get(k, 0.07) else 0.01) for k, v in free.items()
                   if v * sc > caps.get(k, 0.07) or v * sc < 0.01}
            if not hit:
                out.update({k: v * sc for k, v in free.items()})
                break
            out.update(hit)
            for k in hit:
                free.pop(k)
        ws = {**{k: round(v, 4) for k, v in fixed.items()}, **{k: round(v, 4) for k, v in out.items()}}
        return {k: ws[k] for k in tilt_order if k in ws}
    for name, key in (("return_tilted_cio", "cio5"), ("quality_tilted", "q")):
        p = d / f"{name}.yaml"
        if p.exists() and not force:
            continue
        tot = sum(float(r["weight"]) for r in pos) or 1.0
        base = {r["ticker"]: float(r["weight"]) / tot for r in pos}
        tilt_order = list(base)
        tilt, fixed = {}, {}
        for t, w in base.items():
            x = meta[t].get(key)
            if x is None or pos[[r["ticker"] for r in pos].index(t)].get("sleeve") == "speculative":
                fixed[t] = w         # unmodelled / speculative: held exactly
                continue
            ref = 0.15 if key == "cio5" else 80
            scale = 1 + (x - ref) / (0.15 if key == "cio5" else 20)
            tilt[t] = w * max(0.3, min(1.8, scale))
        ws = norm(tilt, fixed)
        p.write_text(yaml.safe_dump({"name": {"return_tilted_cio": "Return-tilted (CIO)", "quality_tilted": "Quality-tilted"}[name], "note":
                                     f"Auto reference build {dt.date.today()}: core + satellite names reweighted by the CIO-view 5y return; speculative and unmodelled names held at exactly their current weight; bounds 1% to each name's sizing alert. Edit freely." if key == "cio5" else
                                     f"Auto reference build {dt.date.today()}: core + satellite names reweighted by quality Q; speculative and unmodelled names held at exactly their current weight; bounds 1% to each name's sizing alert. Edit freely.",
                                     "weights": ws}, sort_keys=False))
        written.append(p)
    return written


# ------------------------------------------------------------------ performance (approximate)

def perf(force: bool = False) -> dict:
    """Weights-based performance (approximate: no cash flows), EUR, vs total-return benchmarks (Muse Part D, 2026-12-22).

    - Benchmarks: S&P 500 total return (^SP500TR) and Nasdaq-100 total return proxy (QQQ, net of its ~0.2% fee).
    - Windows 1M / 3M / YTD / 1Y / 3Y / 5Y. Weights from the holdings snapshots, buy-and-hold between them and chained;
      before the first snapshot its weights are held backwards (a back-test, labelled on the row).
    - Names not trading at a window's start are left out of that window and their weight spread over the rest
      (coverage on the row label). Adjusted closes (dividends included). 5y of daily prices cached per day.
    - A daily growth series (portfolio and both benchmarks) for the chart; the chart endpoints equal the table."""
    import pandas as pd
    import yfinance as yf
    cache = root() / "research" / "prices"
    cache.mkdir(parents=True, exist_ok=True)
    out_p = root() / "portfolio" / "perf.json"
    if out_p.exists() and not force:
        d = json.loads(out_p.read_text())
        if d.get("date") == str(dt.date.today()) and d.get("schema") == 2:
            return d
    from .holdings_io import HIST, ensure_first_snapshot, raw
    ensure_first_snapshot()
    h = raw()
    pos = h["positions"]
    snaps = []
    for sp in sorted(HIST().glob("holdings_*.yaml")):
        try:
            sd = __import__('expanse.legacy', fromlist=['upgrade']).upgrade(yaml.safe_load(sp.read_text()))
            snaps.append((pd.Timestamp(str(sd["as_of"])), sd))
        except Exception:  # noqa: BLE001
            pass
    snaps.sort(key=lambda x: x[0])
    allpos = {r["ticker"]: r for _, sd in snaps for r in sd.get("positions") or []} | {r["ticker"]: r for r in pos}
    sym = {t: r.get("yf_symbol") or t for t, r in allpos.items()}
    bm = {"S&P 500": "^SP500TR", "Nasdaq-100": "QQQ"}
    tickers = sorted(set(sym.values()) | set(bm.values()))
    f = cache / f"adj5y_{dt.date.today()}.csv"
    px = pd.read_csv(f, index_col=0, parse_dates=True) if f.exists() and not force else None
    if px is not None and not set(tickers) <= set(px.columns):
        px = None                                  # new symbols since the cache was written
    if px is None:
        rw = yf.download(tickers, period="5y", interval="1d", auto_adjust=True, progress=False, threads=True)
        px = rw["Close"] if isinstance(rw.columns, pd.MultiIndex) else rw
        px.to_csv(f)
        for old in cache.glob("adj5y_*.csv"):
            if old != f:
                old.unlink()
    px = px.sort_index()
    first_valid = {c: px[c].first_valid_index() for c in px.columns}
    px = px.ffill()
    # currency of each listing -> EUR via suffix rules
    ccy_of = lambda s: ("EUR" if s.endswith((".AS", ".PA", ".DE", ".MC", ".MI")) else "SEK" if s.endswith(".ST") else  # noqa: E731
                        "GBP" if s.endswith(".L") else "CAD" if s.endswith((".TO", ".V")) else "JPY" if s.endswith(".T") else "USD")
    fx_needed = ({ccy_of(s) for s in sym.values()} | {"USD"}) - {"EUR"}
    fxf = cache / f"fx5y_{dt.date.today()}.csv"
    fxd = pd.read_csv(fxf, index_col=0, parse_dates=True) if fxf.exists() and not force else None
    if fxd is not None and not {f"{c}EUR=X" for c in fx_needed} <= set(fxd.columns):
        fxd = None
    if fxd is None:
        pairs = sorted(f"{c}EUR=X" for c in fx_needed)
        r2 = yf.download(pairs, period="5y", interval="1d", auto_adjust=True, progress=False)
        fxd = r2["Close"] if isinstance(r2.columns, pd.MultiIndex) else r2.to_frame(pairs[0]) if hasattr(r2, "to_frame") else r2
        if not isinstance(fxd, pd.DataFrame):
            fxd = fxd.to_frame(pairs[0])
        fxd.to_csv(fxf)
        for old in cache.glob("fx5y_*.csv"):
            if old != fxf:
                old.unlink()
    fxd = fxd.sort_index().ffill()
    fx = {c: fxd[f"{c}EUR=X"].reindex(px.index).ffill().bfill() for c in fx_needed}
    # keep the 13-month caches that compute_drift and other readers use
    try:
        cut = px.index[-1] - pd.DateOffset(months=13)
        px.loc[cut:].to_csv(cache / f"close_{dt.date.today()}.csv")
        fxd.loc[cut:].to_csv(cache / f"fx_{dt.date.today()}.csv")
    except Exception:  # noqa: BLE001
        pass

    def eur(s):
        c = ccy_of(s)
        ser = px[s]
        if c == "GBP":            # LSE quotes in pence
            ser = ser / 100
        return ser if c == "EUR" else ser * fx[c]
    today = px.index[-1]
    starts = {"1M": today - pd.DateOffset(months=1), "3M": today - pd.DateOffset(months=3),
              "YTD": pd.Timestamp(year=today.year, month=1, day=1) - pd.Timedelta(days=1), "1Y": today - pd.DateOffset(years=1),
              "3Y": today - pd.DateOffset(years=3), "5Y": today - pd.DateOffset(years=5)}
    years = {"1M": 1 / 12, "3M": 0.25, "YTD": None, "1Y": 1.0, "3Y": 3.0, "5Y": 5.0}
    first_snap = snaps[0][0] if snaps else pd.Timestamp(str(h.get("as_of")))
    res = {"schema": 2, "date": str(dt.date.today()), "as_of_prices": str(today.date()),
           "benchmarks": {"S&P 500": "^SP500TR (total return)", "Nasdaq-100": "QQQ (total-return proxy, net of its ~0.2% fee)"},
           "basis": "total return, EUR",
           "backtest_before": str(first_snap.date()),
           "note": "Weights from your holdings snapshots (portfolio/history/), buy-and-hold between snapshots and chained across them; "
                   "before the first snapshot its weights are held backwards (a back-test, not a track record). EUR, adjusted closes "
                   "(dividends included), no cash flows. Benchmarks are total return.",
           "windows": {}, "contrib": {}, "missing": [], "series": {}}
    E = {t: eur(sym[t]) for t in sym if sym[t] in px and not px[sym[t]].dropna().empty}
    res["missing"] = sorted(t for t in allpos if t not in E)

    def listed_by(t, a):
        fv = first_valid.get(sym.get(t))
        return fv is not None and fv <= a + pd.Timedelta(days=7)

    def seg_return(sd, a, b, w0):
        """buy-and-hold return of snapshot sd's weights from a to b; names not trading at the window start w0 excluded."""
        cont, wsum, port = {}, 0.0, 0.0
        cash = float(sd.get("cash") or 0)
        for r in sd.get("positions") or []:
            t = r["ticker"]
            if t not in E or not listed_by(t, w0):
                continue
            e = E[t]
            sa, sb = e.loc[:a].dropna(), e.loc[:b].dropna()
            if sa.empty or sb.empty:
                continue
            ret = float(sb.iloc[-1] / sa.iloc[-1] - 1)
            w = float(r["weight"])
            port += w * ret
            wsum += w
            cont[t] = w * ret
        allw = sum(float(r["weight"]) for r in sd.get("positions") or []) + cash
        tot = wsum + cash
        return (port / tot if tot else 0.0), {k: v / tot for k, v in cont.items()}, (wsum / (allw - cash) if allw - cash else 0.0)
    for k, d0 in starts.items():
        idx = px.index[px.index >= d0]
        if not len(idx):
            continue
        i0 = idx[0]
        cuts = [i0] + [d for d, _ in snaps if i0 < d < today] + [today]
        port_g, cont, covs = 1.0, {}, []
        for a, b in zip(cuts[:-1], cuts[1:]):
            sd = next((x for d, x in reversed(snaps) if d <= a), snaps[0][1] if snaps else h)
            r_, c_, cv = seg_return(sd, a, b, i0)
            for t, v in c_.items():
                cont[t] = cont.get(t, 0.0) + v * port_g
            port_g *= 1 + r_
            covs.append(cv)
        port = port_g - 1
        b = {}
        for name, s in bm.items():
            e = px[s] * fx["USD"]
            b[name] = float(e.iloc[-1] / e.loc[i0:].dropna().iloc[0] - 1)
        yrs = years[k] if years[k] is not None else max((today - i0).days / 365.25, 1 / 365)
        cov = min(covs) if covs else 1.0
        bt = i0 < first_snap
        lab = k + (" · back-test" if bt and k in ("3Y", "5Y") else "")
        note = (f"back-test of today's weights before {first_snap.date()}" if bt else "")
        if cov < 0.99:
            note += (" · " if note else "") + f"{cov:.0%} of weight (names listed later left out)"
        ann = lambda x: (1 + x) ** (1 / yrs) - 1 if yrs >= 1.5 else None  # noqa: E731
        res["windows"][k] = {"label": lab, "start": str(i0.date()), "years": yrs, "backtest": bool(bt), "note": note,
                             "portfolio": port, "coverage": cov, **b, "sp": b["S&P 500"], "nq": b["Nasdaq-100"],
                             "portfolio_ann": ann(port), "sp_ann": ann(b["S&P 500"]), "nq_ann": ann(b["Nasdaq-100"])}
        res["contrib"][k] = dict(sorted(cont.items(), key=lambda x: -x[1]))
        if k == "5Y":
            # daily growth series over the longest window, same method (chained snapshots, same coverage rule)
            port_s, g, last = [], 1.0, i0
            segs = list(zip(cuts[:-1], cuts[1:]))
            dates = list(px.index[px.index >= i0])
            vals = {}
            for a, b2 in segs:
                sd = next((x for d, x in reversed(snaps) if d <= a), snaps[0][1] if snaps else h)
                ws = [(r["ticker"], float(r["weight"])) for r in sd.get("positions") or [] if r["ticker"] in E and listed_by(r["ticker"], i0)]
                tw = sum(w for _, w in ws) + float(sd.get("cash") or 0)
                base = {t: E[t].loc[:a].dropna().iloc[-1] for t, _ in ws if not E[t].loc[:a].dropna().empty}
                for d in [x for x in dates if a <= x <= b2]:
                    v = sum(w * float(E[t].loc[d] / base[t]) for t, w in ws if t in base) + float(sd.get("cash") or 0)
                    vals[d] = g * (v / tw if tw else 1.0)
                g = vals.get(b2, g)
            res["series"] = {"dates": [str(d.date()) for d in dates],
                             "portfolio": [round(vals.get(d, float("nan")), 6) for d in dates],
                             "sp": [round(float(x), 6) for x in (px[bm["S&P 500"]] * fx["USD"]).loc[dates] / float((px[bm["S&P 500"]] * fx["USD"]).loc[dates[0]])],
                             "nq": [round(float(x), 6) for x in (px[bm["Nasdaq-100"]] * fx["USD"]).loc[dates] / float((px[bm["Nasdaq-100"]] * fx["USD"]).loc[dates[0]])],
                             "coverage_note": "names listed in the last 5 years are left out of the 5-year curve; shorter windows in the table include them"}
    res["snapshots"] = [str(d.date()) for d, _ in snaps]
    res["held_now"] = sorted(r["ticker"] for r in pos)
    out_p.write_text(json.dumps(res, indent=1))
    try:
        from .pricehist import fetch as _ph
        _ph(force=force)                      # 5y history for the company-page price charts (one batch, ~2 s)
    except Exception as e:  # noqa: BLE001
        res["pricehist_error"] = str(e)
    try:
        from .holdings_io import compute_drift
        cut = px.index[-1] - pd.DateOffset(months=13)
        compute_drift(px.loc[cut:], fxd.loc[cut:].copy())
    except Exception as e:  # noqa: BLE001
        res["drift_error"] = str(e)
    return res


# ------------------------------------------------------------------ interactive exposure (UI)

# revenue currency proxy from revenue geography (USD bloc = North America; EUR/GBP/SEK split of Europe by listing)
_CCY_EU = {"SE": "SEK/Nordic", "UK": "GBP", "EU": "EUR", "CA": "EUR"}


def _currency_mix(t: str, row: dict, geo: dict) -> dict:
    g = geo.get(t)
    if not g:
        return {}
    eu = g.get("europe") or 0
    eu_ccy = _CCY_EU.get(row.get("listing"), "EUR")
    out = {"USD": (g.get("north_america") or 0), "LatAm (BRL/MXN/ARS)": g.get("latin_america") or 0,
           "Asia (TWD/CNY/JPY/KRW…)": g.get("asia_pacific") or 0, "Rest of world": g.get("rest_of_world") or 0}
    if eu_ccy == "EUR":
        out["EUR"] = eu
    else:
        out[eu_ccy] = eu * 0.6
        out["EUR"] = eu * 0.4
    return out


FACTOR_TAGS = {
    "AI hardware": lambda r: "ai_hardware" in (r.get("tags") or []),
    "Mag7": lambda r: "mag7" in (r.get("tags") or []),
    "Nordic": lambda r: "nordic" in (r.get("tags") or []),
    "Serial acquirers": lambda r: (r.get("industry") == "Serial acquirers" or "acquir" in (r.get("driver") or "")
                                   or "serial_acquirer" in (r.get("tags") or [])),
    "Rate-sensitive (financials, holdcos)": lambda r: r.get("industry") == "Financials",
    "Emerging markets (LatAm)": lambda r: (r.get("driver") or "").startswith(("latam", "mexico")),
    "US-listed": lambda r: r.get("listing") == "US",
}


def exposure_data(rows: list[dict]) -> dict:
    """JSON payload for the interactive exposure widgets."""
    from .sleeves import sector_group
    geo = geography()
    names = []
    for r in rows:
        v = r.get("views") or {}
        if r.get("sleeve") == "speculative":
            # judged on the outcome tree: its 5y DCF figures are kept out of group averages
            v = {**v, "user5": None, "userLR": None, "cio5": None, "eng5": None, "has_cio": False}
        names.append({"t": r["ticker"], "n": r.get("name"), "w": float(r.get("weight") or 0),
                      "sleeve": r.get("sleeve"), "sector": r.get("sector") or "—", "group": sector_group(r),
                      "driver": (r.get("driver") or "—").replace("_", " "), "listing": r.get("listing") or "—",
                      "country": r.get("country") or "—",
                      "d5": v.get("user5"), "dlr": v.get("userLR"), "c5": v.get("cio5") if v.get("has_cio") else v.get("user5"),
                      "e5": v.get("eng5"), "q": v.get("q"),
                      "geo": {k: (geo.get(r["ticker"]) or {}).get(k) for k in REGIONS},
                      "china": (geo.get(r["ticker"]) or {}).get("china"),
                      "ccy": _currency_mix(r["ticker"], r, geo),
                      "factors": [k for k, f in FACTOR_TAGS.items() if f(r)]})
    return {"names": names, "regions": {k: REGION_LABEL[k] for k in REGIONS}}


def exposure_groups(rows: list[dict]) -> str:
    """Interactive exposure section (SVG donuts rendered client-side from the JSON payload)."""
    import json as _j
    data = exposure_data(rows)
    views = [("group", "Sector group"), ("geo", "Geography (revenue)"), ("country", "Country of origin"), ("ccy", "Revenue currency"),
             ("driver", "Economic driver"), ("top", "Top positions")]
    btns = "".join(f"<button class='seg{' on' if i == 0 else ''}' data-v='{k}' onclick=\"xpView('{k}',this)\">{lab}</button>"
                   for i, (k, lab) in enumerate(views))
    return f"""<h2>Exposure</h2>
<div class='card xp'>
  <div class='segs'>{btns}<span class='sp'></span><span class='small mut' id='xpHint'>click a slice, legend row or group row to filter the holdings · click again or Reset to restore</span></div>
  <div class='xpgrid'>
    <div><svg id='xpPie' viewBox='0 0 300 300' width='300' height='300'></svg><div id='xpCrumb' class='small mut'></div></div>
    <div><table class='small' id='xpTable'></table></div>
    <div id='xpPanel' class='xppanel'><div class='mut small'>Select a slice to see the names inside.</div></div>
  </div>
  <h3 style='margin-top:14px'>Factor exposures <span class='small mut'>(% of portfolio; reported, not capped)</span></h3>
  <div id='xpFactors'></div>
  <div class='small mut' style='margin-top:8px'>Geography and currency are look-through by revenue (portfolio/geography.yaml); ship-to / booking-entity bases overstate Asia for semis and the US for some financials. Currency is a proxy derived from revenue geography. Each view sums to 100% of the portfolio; any look-through remainder is shown as Unallocated.</div>
</div>
<script>window.XP={_j.dumps(data)};</script>"""


# ------------------------------------------------------------------ three-view reconciliation (Dashboard, 2026-12-22)

BLEND_INFO = {"owner": 0.4, "cio": 0.4, "engine": 0.2}     # information only (Muse proposal); never a decision input


def reconcile(rows: list[dict]) -> dict:
    """Core + satellite reconciliation of the three views from the latest runs (held rows from ui.collect()).
    Returns weighted 5y / long-run per view, agreement (weight clearing the hurdle on 3/2/1/0 views), the weighted
    engine-to-You gap split, the 40/40/20 blend (information only) and coverage."""
    from .ui import latest_runs
    th = thresholds()
    hurdle = th["hurdle"]
    xs = []
    for r in rows:
        if r.get("sleeve") == "speculative" or not r.get("held"):
            continue
        v = r.get("views") or {}
        n5 = v.get("user5")
        if n5 is None:
            continue
        c5 = v.get("cio5") if v.get("has_cio") else n5
        e5 = v.get("eng5")
        nl = v.get("userLR")
        cl = v.get("cioLR") if v.get("has_cio") else nl
        u, _, _, _ = latest_runs(r["ticker"])
        eng = ((u or {}).get("three_way") or {}).get("expanse_engine") or {}
        el = eng.get("irr_long_run_eur")
        g = eng.get("gap") if isinstance(eng.get("gap"), dict) and "error" not in eng.get("gap") else None
        xs.append({"t": r["ticker"], "w": float(r.get("weight") or 0), "n5": n5, "c5": c5, "e5": e5, "nl": nl, "cl": cl, "el": el, "gap": g,
                   "b5": v.get("b5"), "bl": v.get("bLR"), "notes": v.get("bnotes") or []})
    W = sum(x["w"] for x in xs)
    out = {"n": len(xs), "weight": W, "hurdle": hurdle}
    if not W:
        return out

    def wavg(k):
        ys = [(x["w"], x[k]) for x in xs if x[k] is not None]
        cw = sum(w for w, _ in ys)
        return sum(w * y for w, y in ys) / cw if cw else None
    out["views_5y"] = {"owner": wavg("n5"), "cio": wavg("c5"), "engine": wavg("e5")}
    out["views_lr"] = {"owner": wavg("nl"), "cio": wavg("cl"), "engine": wavg("el")}
    agree = {3: 0.0, 2: 0.0, 1: 0.0, 0: 0.0}
    for x in xs:
        k = sum(1 for y in (x["n5"], x["c5"], x["e5"]) if y is not None and y >= hurdle)
        agree[k] += x["w"] / W
    out["agreement"] = agree

    def blend(a, b, c):
        parts = [(BLEND_INFO["owner"], a), (BLEND_INFO["cio"], b), (BLEND_INFO["engine"], c)]
        parts = [(w, y) for w, y in parts if y is not None]
        s = sum(w for w, _ in parts)
        return sum(w * y for w, y in parts) / s if s else None
    out["flat_blend_5y"] = blend(*(out["views_5y"][k] for k in ("owner", "cio", "engine")))   # 40/40/20 of the averages (reference)
    # the decision blend: per name (confidence-weighted, exclusions), then weight-averaged (blend.py, the user 2026-12-22)
    out["blend_5y"] = wavg("b5")
    out["blend_lr"] = wavg("bl")
    out["n_adjusted"] = sum(1 for x in xs if x["notes"])
    gs = {"discount rate": 0.0, "exit method": 0.0, "business forecast": 0.0}
    gw = 0.0
    for x in xs:
        g = x["gap"]
        if not g:
            continue
        s0, s1, s2 = (g["engine_central"]["cagr_5y_eur"], g["engine_central_at_unified_wacc"]["cagr_5y_eur"],
                      g["engine_pure_dcf_at_unified_wacc"]["cagr_5y_eur"])
        gs["discount rate"] += x["w"] * (s1 - s0)
        gs["exit method"] += x["w"] * (s2 - s1)
        gs["business forecast"] += x["w"] * (x["n5"] - s2)
        gw += x["w"]
    out["gap_split"] = {k: v / gw for k, v in gs.items()} if gw else {}
    out["gap_coverage"] = gw / W
    out["names"] = xs
    return out
