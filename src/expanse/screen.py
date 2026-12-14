"""Watchlist quick screen (the user 2026-12-14): a light pass for names with no due diligence. NOT a model and NOT a decision.

    uv run expanse screen                 # every watchlist name without a research folder
    uv run expanse screen TICKER1 TICKER2 # selected names

Per name, from the latest annual statements (Yahoo Finance via yfinance, labelled third_party) and today's price:
  - 5-year history: revenue CAGR, operating-margin level and trend, FCF margin, ROIC proxy, SBC % revenue, share-count trend,
    net debt / EBITDA;
  - owner FCF = CFO - capex - SBC (SBC as a cost, your framework) and the owner-FCF yield on the enterprise value;
  - a mechanical 5-year return proxy: owner-FCF yield (parent share, after minorities) + earnings growth at a constant
    margin (75% of the historical revenue CAGR, 0-25%) with the EV/EBIT multiple normalised to a mature cap (25x for screen
    Q >= 80, 20x otherwise; never re-rated upward) - share dilution:
        r = yield + ((1+g)^5 x min(1, cap / EV/EBIT))^(1/5) - 1 - dilution
    It is a coarse triage number, deliberately harsh on very high multiples and blind to margin expansion;
  - quick quality proxies on your factor scale (growth, margins/FCF, economic spread, balance sheet, dilution) -> a
    screen Q (0-100), shown as a proxy, never as the framework's quality score;
  - a triage call: "DD candidate" if proxy return >= 12% and screen Q >= 70, "watch" if one of the two, else "low priority";
    EBIT <= 0 is "pre-profit: needs a speculative or scenario model"; EBIT > 0 with owner FCF <= 0 is "investing phase" (the
    proxy does not apply); inconsistent or missing statements are "data check".

Output: research/screen/<date>.json + .md, and the watchlist page shows the screen table for unresearched names.
"""
from __future__ import annotations

import datetime as dt
import json
import math

from .io import company_dir, root

HURDLE = 0.15


def _row(df, *names):
    for n in names:
        if df is not None and n in df.index:
            return df.loc[n]
    return None


def _num(x):
    try:
        x = float(x)
        return None if math.isnan(x) else x
    except Exception:  # noqa: BLE001
        return None


def _series(df, *names) -> list[float | None]:
    r = _row(df, *names)
    if r is None:
        return []
    return [_num(v) for v in r.values]          # newest first


def _cagr(newest, oldest, years):
    if newest is None or oldest is None or oldest <= 0 or newest <= 0 or years <= 0:
        return None
    return (newest / oldest) ** (1 / years) - 1


def screen_one(t: str, sym: str) -> dict:
    import yfinance as yf
    tk = yf.Ticker(sym)
    out = {"ticker": t, "symbol": sym, "source": "Yahoo Finance via yfinance (annual statements, third_party)",
           "date": str(dt.date.today())}
    try:
        info = tk.info or {}
    except Exception:  # noqa: BLE001
        info = {}
    inc, cf, bs = tk.income_stmt, tk.cashflow, tk.balance_sheet
    if inc is None or inc.empty:
        out["error"] = "no statements"
        return out
    rev = _series(inc, "Total Revenue", "Operating Revenue")
    ebit = _series(inc, "Operating Income", "EBIT", "Total Operating Income As Reported")
    ni = _series(inc, "Net Income Common Stockholders", "Net Income")
    ni_all = _series(inc, "Net Income Including Noncontrolling Interests", "Net Income")
    shares = _series(inc, "Diluted Average Shares", "Basic Average Shares")
    cfo = _series(cf, "Operating Cash Flow", "Cash Flow From Continuing Operating Activities")
    capex = _series(cf, "Capital Expenditure")
    sbc = _series(cf, "Stock Based Compensation")
    da = _series(cf, "Depreciation And Amortization", "Depreciation Amortization Depletion")
    debt = _series(bs, "Total Debt")
    cash = _series(bs, "Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents")
    eq = _series(bs, "Stockholders Equity", "Common Stock Equity")
    n = len([x for x in rev if x is not None])
    yrs = n - 1
    r0 = rev[0] if rev else None
    out["fiscal_year_end"] = str(inc.columns[0].date())
    out["currency_reporting"] = info.get("financialCurrency")
    out["currency_price"] = info.get("currency")
    out["price"] = _num(info.get("currentPrice") or info.get("regularMarketPrice"))
    mcap = _num(info.get("marketCap"))
    out["market_cap"] = mcap
    out["revenue"] = r0
    out["revenue_cagr"] = _cagr(r0, rev[yrs] if yrs > 0 else None, yrs)
    out["history_years"] = yrs
    margins = [e / r for e, r in zip(ebit, rev) if e is not None and r]
    out["ebit_margin"] = margins[0] if margins else None
    out["ebit_margin_avg"] = sum(margins) / len(margins) if margins else None
    out["ebit_margin_trend"] = (margins[0] - margins[-1]) if len(margins) >= 2 else None
    c0, k0, s0 = (cfo[0] if cfo else None), (capex[0] if capex else None), (sbc[0] if sbc else 0.0)
    fcf = (c0 + k0) if c0 is not None and k0 is not None else None          # capex is negative in yfinance
    owner = (fcf - (s0 or 0.0)) if fcf is not None else None
    out["fcf"] = fcf
    out["sbc_pct_rev"] = (s0 / r0) if s0 and r0 else (0.0 if r0 else None)
    parent = (ni[0] / ni_all[0]) if ni and ni_all and ni[0] and ni_all[0] and ni_all[0] > 0 and 0 < ni[0] / ni_all[0] <= 1 else 1.0
    out["parent_share"] = parent
    owner = owner * parent if owner is not None else None
    out["owner_fcf"] = owner
    out["owner_fcf_margin"] = owner / r0 if owner is not None and r0 else None
    nd = ((debt[0] if debt else 0.0) or 0.0) - ((cash[0] if cash else 0.0) or 0.0)
    out["net_debt"] = nd
    ebitda = (ebit[0] or 0.0) + ((da[0] if da else 0.0) or 0.0) if ebit else None
    out["net_debt_ebitda"] = nd / ebitda if ebitda and ebitda > 0 else None
    # ROIC proxy: EBIT x (1-21%) / (equity + net debt)
    ic = ((eq[0] if eq else None) or 0.0) + nd
    out["roic_proxy"] = (ebit[0] * 0.79 / ic) if ebit and ebit[0] is not None and ic > 0 else None
    sh = [x for x in shares if x]
    out["share_cagr"] = _cagr(sh[0], sh[-1], len(sh) - 1) if len(sh) >= 2 else None
    # FX between reporting and price currency for the yield (market cap is in price currency)
    fx = 1.0
    rc, pc = out["currency_reporting"], out["currency_price"]
    if rc and pc and rc != pc:
        try:
            import yfinance as yf2
            q = yf2.Ticker(f"{rc}{pc}=X").fast_info["last_price"]
            fx = float(q)
        except Exception:  # noqa: BLE001
            fx = None
    if pc == "GBp":           # LSE: price in pence, but Yahoo's market cap is in pounds
        fx = 1.0 if rc == "GBP" else fx
    out["fx_reporting_to_price"] = fx
    ev = (mcap + nd * fx) if mcap and fx else None
    out["enterprise_value"] = ev
    out["owner_fcf_yield"] = (owner * fx / ev) if owner is not None and ev and ev > 0 else None
    out["pe"] = (mcap / (ni[0] * fx)) if mcap and ni and ni[0] and ni[0] > 0 and fx else None
    out["ev_ebit"] = (ev / (ebit[0] * fx)) if ev and ebit and ebit[0] and ebit[0] > 0 and fx else None
    # data-quality flags
    flags = []
    yoy = [rev[i] / rev[i + 1] - 1 for i in range(len(rev) - 1) if rev[i] and rev[i + 1]]
    if any(x < -0.35 or x > 1.5 for x in yoy):
        flags.append("revenue series jumps (definition change or M&A): check before reading growth")
    if parent < 0.85:
        flags.append(f"minorities: parent owns ~{parent:.0%} of group earnings (yield adjusted)")
    if out["share_cagr"] is None:
        flags.append("no share-count history from the provider: dilution not measured (SBC is already charged in owner FCF)")
    if yrs < 3:
        flags.append(f"only {yrs} years of history")
    out["flags"] = flags
    g = out["revenue_cagr"]
    # screen quality proxy on a 1-5 scale per factor (5 = best)
    def sc(x, cuts):              # cuts ascending -> score 1..5
        if x is None:
            return None
        return 1 + sum(x >= c for c in cuts)
    f = {"growth": sc(g, [0.03, 0.07, 0.12, 0.18]),
         "margins_fcf": sc(out["owner_fcf_margin"], [0.03, 0.08, 0.15, 0.25]),
         "economic_spread": sc(out["roic_proxy"], [0.06, 0.10, 0.15, 0.25]),
         "balance_sheet": (None if out["net_debt_ebitda"] is None and nd > 0 else
                           5 if nd <= 0 else sc(-(out["net_debt_ebitda"] or 9), [-4, -3, -2, -1])),
         "dilution": sc(-out["share_cagr"], [-0.04, -0.02, -0.005, 0.005]) if out["share_cagr"] is not None else None,
         "margin_trend": sc(out["ebit_margin_trend"], [-0.05, -0.01, 0.01, 0.05])}
    vals = [v for v in f.values() if v is not None]
    out["factors_proxy"] = f
    out["screen_q"] = round(20 * sum(vals) / len(vals), 1) if vals else None
    # mechanical 5y return proxy (see module docstring)
    g_e = max(0.0, min(0.25, 0.75 * g)) if g is not None and not any("jumps" in x for x in flags) else None
    cap = 25.0 if (out["screen_q"] or 0) >= 80 else 20.0
    m = out["ev_ebit"]
    rerate = min(1.0, cap / m) if m and m > 0 else None
    dil = max(0.0, out["share_cagr"] or 0.0)
    y = out["owner_fcf_yield"]
    out.update(growth_used=g_e, multiple_cap=cap, rerate_5y=rerate)
    out["return_proxy"] = (y + ((1 + g_e) ** 5 * rerate) ** 0.2 - 1 - dil) if y is not None and y > 0 and g_e is not None and rerate else None
    # triage
    if ebit and (ebit[0] or 0) <= 0:
        out["triage"] = "pre-profit: needs a speculative or scenario model"
    elif owner is not None and owner <= 0:
        out["triage"] = "investing phase: owner FCF negative"
    elif owner is None or out["return_proxy"] is None:
        out["triage"] = "data check"
    else:
        a = (out["return_proxy"] or 0) >= 0.12
        b = (out["screen_q"] or 0) >= 70
        out["triage"] = "DD candidate" if a and b else ("watch" if a or b else "low priority")
    return out


def run(tickers: list[str] | None = None) -> dict:
    import yaml
    h = yaml.safe_load((root() / "portfolio" / "holdings.yaml").read_text())
    wl = {r["ticker"]: r for r in h.get("watchlist") or []}
    names = tickers or [t for t in wl if not company_dir(t).exists()]
    rows = []
    for t in names:
        r = wl.get(t, {"ticker": t})
        try:
            x = screen_one(t, r.get("yf_symbol") or t)
        except Exception as e:  # noqa: BLE001
            x = {"ticker": t, "error": str(e)[:200]}
        x.update(name=r.get("name"), sector=r.get("sector"), country=r.get("country"))
        rows.append(x)
    order = {"DD candidate": 0, "watch": 1, "low priority": 2, "investing phase: owner FCF negative": 3,
             "pre-profit: needs a speculative or scenario model": 4, "data check": 5}
    rows.sort(key=lambda x: (order.get(x.get("triage"), 3), -(x.get("return_proxy") or -1)))
    res = {"date": str(dt.date.today()), "method": __doc__.split("\n\n")[1].strip() if __doc__ else "", "rows": rows}
    d = root() / "research" / "screen"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{dt.date.today()}.json").write_text(json.dumps(res, indent=1, default=str))
    (d / f"{dt.date.today()}.md").write_text(report_md(res))
    return res


def latest() -> dict | None:
    d = root() / "research" / "screen"
    fs = sorted(d.glob("*.json")) if d.exists() else []
    return json.loads(fs[-1].read_text()) if fs else None


def report_md(res: dict) -> str:
    p = lambda x, n=0: f"{x:.{n}%}" if isinstance(x, (int, float)) else "n/a"  # noqa: E731
    L = [f"# Watchlist quick screen — {res['date']}", "",
         "*Light pass, not a model and not a decision. Annual statements from Yahoo Finance (third party), SBC charged as a cost. "
         "Return proxy (5y) = owner-FCF yield (after minorities) + EBIT growth at a constant margin (75% of the revenue CAGR, 0–25%) "
         "with EV/EBIT normalised to 25x (screen Q ≥ 80) or 20x, never re-rated up, − dilution. Harsh on very high multiples, blind to margin expansion. "
         "Screen Q is a proxy from 6 measurable factors, not the 9-factor quality score.*", "",
         "| Triage | Ticker | Name | Sector | Return proxy | Owner-FCF yield | Rev CAGR | EBIT margin | ROIC proxy | ND/EBITDA | SBC % rev | Shares/yr | Screen Q | EV/EBIT |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in res["rows"]:
        if r.get("error"):
            L.append(f"| error | {r['ticker']} | {r.get('name')} | {r.get('sector')} | {r['error']} |||||||||| ")
            continue
        L.append(f"| {r['triage']} | {r['ticker']} | {r.get('name')} | {r.get('sector')} | **{p(r.get('return_proxy'), 1)}** | {p(r.get('owner_fcf_yield'), 1)} | "
                 f"{p(r.get('revenue_cagr'))} ({r.get('history_years')}y) | {p(r.get('ebit_margin'))} | {p(r.get('roic_proxy'))} | "
                 f"{('%.1fx' % r['net_debt_ebitda']) if isinstance(r.get('net_debt_ebitda'), (int, float)) else ('net cash' if (r.get('net_debt') or 0) <= 0 else 'n/a')} | "
                 f"{p(r.get('sbc_pct_rev'), 1)} | {p(r.get('share_cagr'), 1)} | {r.get('screen_q') or 'n/a'} | "
                 f"{('%.0fx' % r['ev_ebit']) if isinstance(r.get('ev_ebit'), (int, float)) else 'n/a'} |"
                 + (f" ⚠ {'; '.join(r['flags'])}" if r.get("flags") else ""))
    return "\n".join(L) + "\n"
