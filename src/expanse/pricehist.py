"""5-year daily price history for every holding and watchlist name (company-page price chart).
One yfinance batch download per day, cached in research/prices/hist5y_<date>.csv (regenerable, gitignored).
Series are shipped to each page down-sampled: daily for the last year, weekly before that (~520 points)."""
from __future__ import annotations

import datetime as dt
import json

import yaml

from .io import root


def _syms() -> dict[str, str]:
    h = yaml.safe_load((root() / "portfolio" / "holdings.yaml").read_text())
    return {r["ticker"]: r.get("yf_symbol") or r["ticker"] for r in h["positions"] + (h.get("watchlist") or [])}


def fetch(force: bool = False):
    import pandas as pd
    import yfinance as yf
    d = root() / "research" / "prices"
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"hist5y_{dt.date.today()}.csv"
    syms = _syms()
    if f.exists() and not force:
        px = pd.read_csv(f, index_col=0, parse_dates=True)
        if set(syms.values()) <= set(px.columns):
            return px
    raw = yf.download(sorted(set(syms.values())), period="5y", interval="1d", auto_adjust=False, progress=False, threads=True)
    px = raw["Close"] if isinstance(raw.columns, pd.MultiIndex) else raw
    px.to_csv(f)
    for old in d.glob("hist5y_*.csv"):
        if old != f:
            old.unlink()
    return px


def latest():
    import pandas as pd
    fs = sorted((root() / "research" / "prices").glob("hist5y_*.csv"))
    return pd.read_csv(fs[-1], index_col=0, parse_dates=True) if fs else None


def series(t: str, px=None) -> list | None:
    """[[YYYY-MM-DD, close], …] for ticker t: daily last 12 months, weekly before. Price currency as quoted."""
    px = latest() if px is None else px
    if px is None:
        return None
    sym = _syms().get(t, t)
    if sym not in px:
        return None
    s = px[sym].dropna()
    if s.empty:
        return None
    cut = s.index[-1] - dt.timedelta(days=366)
    old, new = s[s.index < cut], s[s.index >= cut]
    old = old.resample("W-FRI").last().dropna()
    out = [[i.strftime("%Y-%m-%d"), round(float(v), 4)] for i, v in list(old.items()) + list(new.items())]
    return out
