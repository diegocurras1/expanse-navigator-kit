"""Base rates (outside view, 2026-12-21): how often did companies like this one actually grow as fast as the price needs?

Data: SEC XBRL "frames" (every US-GAAP filer's annual revenue per calendar year, USD), CY2009..last complete year.
For each company and start year s we record:
  - size        = revenue in year s (USD m, nominal)
  - trailing    = revenue CAGR over the 3 years before s
  - cagr_5y     = revenue CAGR s -> s+5;  cagr_10y = s -> s+10
A query (size, trailing growth, required CAGR) selects peers of similar size (×/÷ 2.5) and similar trailing growth
(±5 pts, widened until at least MIN_N peers) and reports the share that reached the required CAGR.

No analyst input goes in, so the check can catch optimism in both the engine and the unified model.
Known limits (shown in every output):
  - survivorship: companies that stopped filing (bankrupt OR acquired) have no end value and are excluded;
  - total revenue growth (acquisitions included), nominal USD;
  - US-GAAP SEC filers only (no IFRS 20-F filers, no Nordic/Japanese local filers): an outside view, not a local one;
  - no sector filter (frames carry no SIC code).
"""
from __future__ import annotations

import datetime as dt
import json
import time
from pathlib import Path

import numpy as np

from .io import root

TAGS = ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
        "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet")
FIRST_YEAR = 2009
MIN_REVENUE_M = 50.0          # ignore shells and tiny filers at the start year
MIN_N = 150
SIZE_BAND = 2.5               # peers within size / 2.5 .. size × 2.5
GROWTH_BAND = 0.05            # peers within ±5 pts of trailing growth (widened if too few)


def data_dir() -> Path:
    return root() / "research" / "baserates"


def dataset_path() -> Path:
    return data_dir() / "revenue_frames.json"


# ------------------------------------------------------------------ build

def build(last_year: int | None = None, sleep: float = 0.15) -> Path:
    """Download SEC frames and write research/baserates/revenue_frames.json ({cik: {year: revenue_usd_m}})."""
    import requests

    from .data import _HEAD

    last_year = last_year or dt.date.today().year - 1
    H = dict(_HEAD.items())
    rev: dict[str, dict[str, float]] = {}
    names: dict[str, str] = {}
    log = []
    for y in range(FIRST_YEAR, last_year + 1):
        for tag in TAGS:
            url = f"https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/USD/CY{y}.json"
            r = requests.get(url, headers=H, timeout=90)
            time.sleep(sleep)
            if r.status_code != 200:
                log.append(f"{tag} CY{y}: HTTP {r.status_code}")
                continue
            d = r.json().get("data", [])
            log.append(f"{tag} CY{y}: {len(d)}")
            for row in d:
                c = str(row["cik"])
                v = float(row["val"]) / 1e6
                names.setdefault(c, row.get("entityName", ""))
                cur = rev.setdefault(c, {}).get(str(y))
                # max across tags: total revenue >= any sub-line, and robust to the ASC 606 tag switch
                if cur is None or v > cur:
                    rev[c][str(y)] = v
    out = {"built": str(dt.date.today()), "source": "SEC XBRL frames API (us-gaap, USD, calendar-year annual)",
           "tags": list(TAGS), "years": [FIRST_YEAR, last_year], "n_companies": len(rev), "log": log,
           "names": names, "revenue_usd_m": rev}
    data_dir().mkdir(parents=True, exist_ok=True)
    p = dataset_path()
    p.write_text(json.dumps(out, separators=(",", ":")))
    return p


# ------------------------------------------------------------------ observations

_OBS_CACHE: dict | None = None


def observations(ds: dict | None = None) -> dict[str, np.ndarray]:
    """Arrays of (size, trailing 3y CAGR, 5y CAGR, 10y CAGR) per company-start-year (NaN where unknown)."""
    global _OBS_CACHE
    if ds is None and _OBS_CACHE is not None:
        return _OBS_CACHE
    src = ds if ds is not None else json.loads(dataset_path().read_text())
    size, trail, c5, c10, start = [], [], [], [], []
    for cik, yr in src["revenue_usd_m"].items():
        R = {int(k): v for k, v in yr.items()}
        for s, v in R.items():
            if v is None or v < MIN_REVENUE_M:
                continue
            p3 = R.get(s - 3)
            if not p3 or p3 <= 0:
                continue
            e5, e10 = R.get(s + 5), R.get(s + 10)
            if e5 is None and e10 is None:
                continue
            size.append(v)
            trail.append((v / p3) ** (1 / 3) - 1)
            c5.append((e5 / v) ** 0.2 - 1 if e5 and e5 > 0 else (-1.0 if e5 is not None else np.nan))
            c10.append((e10 / v) ** 0.1 - 1 if e10 and e10 > 0 else (-1.0 if e10 is not None else np.nan))
            start.append(s)
    out = {"size": np.array(size), "trailing": np.array(trail), "cagr_5y": np.array(c5), "cagr_10y": np.array(c10),
           "start": np.array(start)}
    if ds is None:
        _OBS_CACHE = out
    return out


def available() -> bool:
    return dataset_path().exists()


# ------------------------------------------------------------------ query

def base_rate(revenue_usd_m: float | None, trailing_growth: float | None, required: dict[str, float],
              horizon: int = 5, obs: dict | None = None) -> dict:
    """Share of similar companies whose revenue CAGR over `horizon` years reached each required CAGR.

    required: {label: cagr}. Returns peers n, the filters used, percentiles and, per label, the share >= required and
    the percentile the requirement sits at."""
    O = obs if obs is not None else observations()
    y = O[f"cagr_{horizon}y"]
    ok = np.isfinite(y)
    filt = []
    if revenue_usd_m and revenue_usd_m > 0:
        sm = (O["size"] >= revenue_usd_m / SIZE_BAND) & (O["size"] <= revenue_usd_m * SIZE_BAND)
        filt.append(f"revenue {revenue_usd_m / SIZE_BAND:,.0f}–{revenue_usd_m * SIZE_BAND:,.0f} USD m")
    else:
        sm = np.ones_like(ok)
        filt.append("all sizes (revenue in USD unknown)")
    sel = ok & sm
    band = None
    if trailing_growth is not None and np.isfinite(trailing_growth):
        for band in (GROWTH_BAND, 0.075, 0.10, 0.15, 0.25):
            gm = np.abs(O["trailing"] - trailing_growth) <= band
            if (sel & gm).sum() >= MIN_N:
                break
        sel = sel & gm
        filt.append(f"trailing 3y revenue growth {trailing_growth - band:+.0%} to {trailing_growth + band:+.0%}")
    v = y[sel]
    n = int(v.size)
    res = {"horizon_years": horizon, "n_peers": n, "filters": filt,
           "peer_cagr_p10_p25_p50_p75_p90": [float(np.percentile(v, q)) for q in (10, 25, 50, 75, 90)] if n else None,
           "required": {}}
    for lab, r in required.items():
        if r is None or not np.isfinite(r) or n == 0:
            res["required"][lab] = {"cagr": r, "share_reached": None}
            continue
        sh = float((v >= r).mean())
        res["required"][lab] = {"cagr": float(r), "share_reached": sh, "percentile": float(1 - sh)}
    res["warning"] = ("fewer than 50 peers: weak evidence" if n < 50 else None)
    return res


def label(share: float | None) -> str:
    """Plain-English reading of a base rate."""
    if share is None:
        return "n/a"
    if share >= 0.5:
        return "common"
    if share >= 0.25:
        return "plausible"
    if share >= 0.10:
        return "demanding"
    if share >= 0.03:
        return "rare"
    return "very rare"


# ------------------------------------------------------------------ helpers for runs

def usd_per(ccy: str) -> float | None:
    """USD per unit of `ccy` (yfinance), cached per day in research/baserates/fx.json."""
    if ccy == "USD":
        return 1.0
    p = data_dir() / "fx.json"
    cache = json.loads(p.read_text()) if p.exists() else {}
    key = f"{ccy}_{dt.date.today()}"
    if key in cache:
        return cache[key]
    try:
        import yfinance as yf
        h = yf.Ticker(f"{ccy}USD=X").history(period="5d")["Close"].dropna()
        v = float(h.iloc[-1]) if len(h) else None
    except Exception:  # noqa: BLE001
        v = None
    if v is None:  # fall back to the latest cached rate for this currency
        old = sorted(k for k in cache if k.startswith(ccy + "_"))
        return cache[old[-1]] if old else None
    cache[key] = v
    data_dir().mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cache, indent=1))
    return v


def trailing_growth(a) -> float | None:
    gh = getattr(a, "growth_hint", None) or {}
    v = gh.get("revenue_cagr_3y") if isinstance(gh, dict) else None
    return float(v) if v is not None else None


def for_engine(a, rev: dict) -> dict | None:
    """Base rates for the engine's reverse DCF: price-implied and 15%-needed Y1–5 CAGR, and the price-implied Y10."""
    if not available() or not isinstance(rev, dict) or "base_case" not in rev:
        return None
    fx = usd_per(a.reporting_currency)
    r0 = a.base_year.revenue.value
    size = r0 * fx if fx else None
    tg = trailing_growth(a)
    req5 = {"base case": rev["base_case"]["revenue_cagr_y1_5"]}
    req10 = {"base case": (rev["base_case"]["revenue_y10"] / r0) ** 0.1 - 1}
    pi = rev.get("price_implied_strict")
    if isinstance(pi, dict):
        req5["price-implied"] = pi["revenue_cagr_y1_5"]
        req10["price-implied"] = (pi["revenue_y10"] / r0) ** 0.1 - 1
    nd = next((v for k, v in rev.items() if k.startswith("needed_for")), None)
    if isinstance(nd, dict):
        req5["needed for 15%"] = nd["revenue_cagr_y1_5"]
    return {"y5": base_rate(size, tg, req5, 5), "y10": base_rate(size, tg, req10, 10),
            "revenue_usd_m": size, "trailing_growth": tg, "limits": LIMITS}


def for_unified(t: str, main, a=None) -> dict | None:
    """Base rates for the unified decision model: the Base and weighted-case Y1–5 / Y1–10 revenue CAGR it assumes."""
    if not available() or main.layout != "standard":
        return None
    try:
        r = main.value(np.array([0.0]), np.array([0.0]))
        rev = r["revenue"][0]
        b0 = float(main.base)
        req5 = {"unified Base case": float((rev[4] / b0) ** 0.2 - 1)}
        req10 = {"unified Base case": float((rev[9] / b0) ** 0.1 - 1)}
        for lab, pos in (("unified Optimistic", 1.0), ("unified Conservative", -1.0)):
            rv = main.value(np.array([pos]), np.array([pos]))["revenue"][0]
            req5[lab] = float((rv[4] / b0) ** 0.2 - 1)
            req10[lab] = float((rv[9] / b0) ** 0.1 - 1)
        if a is None:
            from .io import load_assumptions
            try:
                a = load_assumptions(t)
            except Exception:  # noqa: BLE001
                a = None
        ccy = getattr(a, "reporting_currency", None) if a is not None else None
        fx = usd_per(ccy) if ccy else None
        size = b0 * fx if fx else None
        tg = trailing_growth(a) if a is not None else None
        return {"y5": base_rate(size, tg, req5, 5), "y10": base_rate(size, tg, req10, 10),
                "revenue_usd_m": size, "trailing_growth": tg, "limits": LIMITS}
    except Exception as ex:  # noqa: BLE001
        return {"error": f"{type(ex).__name__}: {ex}"}


LIMITS = ("US-GAAP SEC filers, total revenue in nominal USD (acquisitions included), no sector filter; companies that "
          "stopped filing (bankrupt or acquired) are excluded (survivorship bias: true base rates are somewhat lower)")


def render(br: dict, title: str = "Base rates (outside view)") -> list[str]:
    """Markdown lines for a base-rate block."""
    if not br or "error" in br:
        return [f"_base rates unavailable: {br.get('error') if br else 'no dataset (run `expanse baserates --build`)'}_"]
    L = [f"## {title}",
         "How often companies of similar size and trailing growth actually reached each revenue CAGR "
         "(SEC XBRL, CY2009 onward). No analyst input: a check on both models.", "",
         "| Horizon | Requirement | Revenue CAGR | Share of peers that did it | Reading | Peers (n) |", "|---|---|---|---|---|---|"]
    for k in ("y5", "y10"):
        b = br.get(k) or {}
        for lab, x in (b.get("required") or {}).items():
            sh = x.get("share_reached")
            L.append(f"| {b['horizon_years']}y | {lab} | {x['cagr']:.1%} | "
                     f"{'n/a' if sh is None else f'{sh:.0%}'} | {label(sh)} | {b['n_peers']} |")
    b5 = br.get("y5") or {}
    if b5.get("peer_cagr_p10_p25_p50_p75_p90"):
        p = b5["peer_cagr_p10_p25_p50_p75_p90"]
        L.append(f"\nPeer 5y revenue CAGR P10 / P25 / median / P75 / P90: {p[0]:.1%} / {p[1]:.1%} / {p[2]:.1%} / {p[3]:.1%} / {p[4]:.1%}. "
                 f"Filters: {'; '.join(b5['filters'])}.")
    if b5.get("warning"):
        L.append(f"_Warning: {b5['warning']}._")
    L.append(f"_Limits: {br['limits']}._")
    return L
