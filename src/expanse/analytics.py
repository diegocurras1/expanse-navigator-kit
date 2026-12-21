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
            "p15": v["p15"], "modelled": v["model"] is not None, "run": ur or er,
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
    for k in ("user5", "userLR", "cio5", "cioLR", "eng5", "q", "p15"):
        xs = []
        for t, w in weights.items():
            m = meta.get(t) or metrics(t)
            meta[t] = m
            if m.get(k) is not None:
                xs.append((w, m[k]))
        cov = sum(w for w, _ in xs)
        out[k] = sum(w * x for w, x in xs) / cov if cov else None
        out[k + "_coverage"] = cov / tot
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
    out["share_above_hurdle"] = sum(w for t, w in weights.items() if ((meta.get(t) or {}).get("user5") or -1) >= th["hurdle"]) / tot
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
        f["delta"] = {k: d(f, k) for k in ("user5", "cio5", "eng5", "q", "p15", "top5", "hhi_eff_n")} if "error" not in f else {}
    def key(f):
        dl = f.get("delta") or {}
        has = "error" not in f and (f.get("metrics") or {}).get("modelled") and dl.get("user5") is not None
        return (0 if has else 1, -(dl.get("user5") or 0), -(dl.get("cio5") or 0), -(dl.get("q") or 0), f["candidate"]["ticker"])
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

    def norm(ws: dict) -> dict:
        ws = {k: min(caps.get(k, 0.07), max(0.01, v)) for k, v in ws.items()}
        s = sum(ws.values())
        return {k: round(v / s, 4) for k, v in ws.items()}
    for name, key in (("return_tilted_cio", "cio5"), ("quality_tilted", "q")):
        p = d / f"{name}.yaml"
        if p.exists() and not force:
            continue
        base = {r["ticker"]: float(r["weight"]) for r in pos}
        tilt = {}
        for t, w in base.items():
            x = meta[t].get(key)
            if x is None or pos[[r["ticker"] for r in pos].index(t)].get("sleeve") == "speculative":
                tilt[t] = w          # unmodelled / speculative: unchanged
                continue
            ref = 0.15 if key == "cio5" else 80
            scale = 1 + (x - ref) / (0.15 if key == "cio5" else 20)
            tilt[t] = w * max(0.3, min(1.8, scale))
        ws = norm(tilt)
        p.write_text(yaml.safe_dump({"name": {"return_tilted_cio": "Return-tilted (CIO)", "quality_tilted": "Quality-tilted"}[name], "note":
                                     f"Auto reference build {dt.date.today()}: current names reweighted by {key} (speculative and unmodelled unchanged), bounds 1% to each name's sizing alert. Edit freely.",
                                     "weights": ws}, sort_keys=False))
        written.append(p)
    return written


# ------------------------------------------------------------------ performance (approximate)

def perf(force: bool = False) -> dict:
    """Current weights back-tested (approximate: ignores trades and cash flows), EUR, vs S&P 500 and NDX.
    Prices cached in research/prices/ (one yfinance download per day)."""
    import pandas as pd
    import yfinance as yf
    cache = root() / "research" / "prices"
    cache.mkdir(parents=True, exist_ok=True)
    out_p = root() / "portfolio" / "perf.json"
    if out_p.exists() and not force:
        d = json.loads(out_p.read_text())
        if d.get("date") == str(dt.date.today()):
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
    bm = {"S&P 500": "^GSPC", "Nasdaq-100": "^NDX"}
    tickers = sorted(set(sym.values()) | set(bm.values()) | {"EURUSD=X"})
    f = cache / f"close_{dt.date.today()}.csv"
    px = pd.read_csv(f, index_col=0, parse_dates=True) if f.exists() and not force else None
    if px is not None and not set(tickers) <= set(px.columns):
        px = None                                  # new symbols since the cache was written
    if px is None:
        raw = yf.download(tickers, period="13mo", interval="1d", auto_adjust=True, progress=False, threads=True)
        px = raw["Close"] if isinstance(raw.columns, pd.MultiIndex) else raw
        px.to_csv(f)
    px = px.ffill()
    # currency of each listing -> EUR via yfinance info is slow; use suffix rules
    ccy_of = lambda s: ("EUR" if s.endswith((".AS", ".PA", ".DE")) else "SEK" if s.endswith(".ST") else  # noqa: E731
                        "GBP" if s.endswith(".L") else "CAD" if s.endswith((".TO", ".V")) else "USD")
    fx_needed = {ccy_of(s) for s in sym.values()} - {"EUR"}
    fx = {}
    fxf = cache / f"fx_{dt.date.today()}.csv"
    fxd = pd.read_csv(fxf, index_col=0, parse_dates=True) if fxf.exists() and not force else None
    if fxd is not None and not {f"{c}EUR=X" for c in fx_needed} <= set(fxd.columns):
        fxd = None
    if fxd is None:
        pairs = [f"{c}EUR=X" for c in fx_needed]
        r2 = yf.download(pairs, period="13mo", interval="1d", auto_adjust=True, progress=False)
        fxd = r2["Close"] if isinstance(r2.columns, pd.MultiIndex) else r2.to_frame(pairs[0]) if hasattr(r2, "to_frame") else r2
        fxd.to_csv(fxf)
    fxd = fxd.ffill()
    for c in fx_needed:
        fx[c] = fxd[f"{c}EUR=X"]

    def eur(s):
        c = ccy_of(s)
        ser = px[s]
        if c == "GBP":            # LSE quotes in pence
            ser = ser / 100
        return ser if c == "EUR" else ser * fx[c].reindex(ser.index).ffill()
    today = px.index[-1]
    starts = {"1M": today - pd.DateOffset(months=1), "3M": today - pd.DateOffset(months=3),
              "YTD": pd.Timestamp(year=today.year, month=1, day=1), "1Y": today - pd.DateOffset(years=1)}
    res = {"date": str(dt.date.today()), "as_of_prices": str(today.date()),
           "note": "Weights from your holdings snapshots (portfolio/history/), buy-and-hold between snapshots and chained across them; "
                   "before the first snapshot its weights are assumed. EUR, adjusted closes (dividends included), no cash flows.",
           "windows": {}, "contrib": {}, "missing": []}
    E = {t: eur(sym[t]) for t in sym if sym[t] in px and not px[sym[t]].dropna().empty}
    missing = sorted(t for t in allpos if t not in E)

    def seg_return(sd, a, b):
        """buy-and-hold return of snapshot sd's weights from date a to date b; contributions per name."""
        cont, wsum, port = {}, 0.0, 0.0
        cash = float(sd.get("cash") or 0)
        for r in sd.get("positions") or []:
            t = r["ticker"]
            if t not in E:
                continue
            e = E[t]
            sa, sb = e.loc[:a].dropna(), e.loc[:b].dropna()
            if sa.empty:                     # listed inside the segment (IPO): count from its first price
                sa = e.loc[a:b].dropna()[:1]
            if sa.empty or sb.empty:
                continue
            ret = float(sb.iloc[-1] / sa.iloc[-1] - 1)
            w = float(r["weight"])
            port += w * ret
            wsum += w
            cont[t] = w * ret
        tot = wsum + cash          # names without price history over the segment are excluded (renormalised), as before
        return (port / tot if tot else 0.0), {k: v / tot for k, v in cont.items()}, wsum
    for k, d0 in starts.items():
        i0 = px.index[px.index >= d0][0]
        # chain: periods between snapshots inside [i0, today]; before the first snapshot, use the first snapshot's weights
        cuts = [i0] + [d for d, _ in snaps if i0 < d < today] + [today]
        port_g, cont, wsum = 1.0, {}, 0.0
        for a, b in zip(cuts[:-1], cuts[1:]):
            sd = next((x for d, x in reversed(snaps) if d <= a), snaps[0][1] if snaps else h)
            r_, c_, ws = seg_return(sd, a, b)
            for t, v in c_.items():
                cont[t] = cont.get(t, 0.0) + v * port_g
            port_g *= 1 + r_
            wsum = ws
        port = port_g - 1
        if k == "1Y":
            res["missing"] = missing
        res.setdefault("method", "chained between snapshots" if len(snaps) > 1 else "single snapshot (today's weights held over the window)")
        b = {}
        for name, s in bm.items():
            e = px[s] * fx["USD"].reindex(px.index).ffill()
            b[name] = float(e.iloc[-1] / e.loc[i0:].dropna().iloc[0] - 1)
        res["windows"][k] = {"portfolio": port, "coverage": wsum, **b}
        res["contrib"][k] = dict(sorted(cont.items(), key=lambda x: -x[1]))
    res["snapshots"] = [str(d.date()) for d, _ in snaps]
    out_p.write_text(json.dumps(res, indent=2))
    try:
        from .pricehist import fetch as _ph
        _ph(force=force)                      # 5y history for the company-page price charts (one batch, ~2 s)
    except Exception as e:  # noqa: BLE001
        res["pricehist_error"] = str(e)
    try:
        from .holdings_io import compute_drift
        fxd_all = fxd.copy()
        compute_drift(px, fxd_all)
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
  <div class='segs'>{btns}<span class='sp'></span><span class='small mut' id='xpHint'>click a slice to drill down · click again to reset</span></div>
  <div class='xpgrid'>
    <div><svg id='xpPie' viewBox='0 0 300 300' width='300' height='300'></svg><div id='xpCrumb' class='small mut'></div></div>
    <div><table class='small' id='xpTable'></table></div>
    <div id='xpPanel' class='xppanel'><div class='mut small'>Select a slice to see the names inside.</div></div>
  </div>
  <h3 style='margin-top:14px'>Factor exposures <span class='small mut'>(% of portfolio; reported, not capped)</span></h3>
  <div id='xpFactors'></div>
  <div class='small mut' style='margin-top:8px'>Geography and currency are look-through by revenue (portfolio/geography.yaml); ship-to / booking-entity bases overstate Asia for semis and the US for some financials. Currency is a proxy derived from revenue geography.</div>
</div>
<script>window.XP={_j.dumps(data)};</script>"""
