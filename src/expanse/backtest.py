"""Calibration backtest: is the engine's central case systematically too low/high?

For each company and as-of date (fiscal year-end T0), build an assumptions file **by rule** from data known at T0:
  - base revenue, EBIT margin, D&A, capex, SBC, tax, NWC, shares, net debt: last FY ≤ T0 (or 3y averages)
  - organic growth Y1 = 3y trailing revenue CAGR (capped 40%), fading by convention to Y15 = 4%
  - margin path: 3y average → Y15 = 3y average (no expansion assumed), capped at historical peak ≤ T0
  - acquisitions: if 3y avg acquisitions > 2% of revenue, treated as acquired growth with EV/Sales from history
  - WACC, terminal g, RONIC, premiums, retention: CURRENT CONVENTIONS (the thing being calibrated)
  - price: actual close at T0 + 3 months (results known)
Then compare the engine's central 5y CAGR (local) with the ACTUAL 5y total return (price + dividends, adjusted close).

The rule-based inputs remove analyst judgement and hindsight; the test measures the conventions + engine, not
stock picking. Bias = mean(predicted − actual); the conventions are tuned until bias is small.
"""
from __future__ import annotations

import copy
import datetime as dt
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .scenarios import run_valuation
from .schema import Assumptions

BASELINE_MKT = 0.095   # long-run nominal equity return the WACC bands imply (rf ~4.3% + ERP ~4.7–5%)
WACC_BY_CCY = {"USD": 0.09, "EUR": 0.08, "SEK": 0.08, "TWD": 0.09, "CAD": 0.085, "GBP": 0.09}  # PRE-calibration bands (baseline for the test)


@dataclass
class Conv:
    """Convention knobs under calibration (defaults = conventions.md 2026-11-29)."""
    wacc_shift: float = 0.0          # added to the currency base
    g_compounder: float = 0.03
    g_other: float = 0.025
    ronic: float = 0.15
    premium: float = 0.10            # net central premium for compounders (evidence-based, avg)
    retention_y10: float = 0.8
    growth_fade_y15: float = 0.04
    margin_drift: float = 0.0        # Y15 margin − 3y avg margin (0 = hold)
    erp: float | None = None         # if set: WACC = risk-free AT T0 + erp (instead of today's currency band)
    history_weight: float = 0.0      # v2 central-exit blend weight on own historical median (point-in-time)
    bear_bull: tuple = (0.0, 0.0)    # if >0: add symmetric bear/bull scenarios (prob each) with ± growth shift
    compounder_hold: bool = False    # v2: compounders hold 90% of 5y CAGR at Y5 instead of the convention fade
    anchor: str = "history"          # "history" (own PIT median) or "market" (entry EV/EBIT at T0)


# approximate 10y government yields at the backtest valuation dates (t0 ≈ FY end + 3 months)
RF_AT = {("USD", 2014): 0.020, ("USD", 2016): 0.024, ("USD", 2019): 0.009,
         ("EUR", 2014): 0.003, ("EUR", 2016): 0.004, ("EUR", 2019): -0.003,
         ("SEK", 2014): 0.006, ("SEK", 2016): 0.007, ("SEK", 2019): 0.000,
         ("TWD", 2014): 0.020, ("TWD", 2016): 0.024, ("TWD", 2019): 0.009}
RF_NOW = {"USD": 0.043, "EUR": 0.027, "SEK": 0.025, "TWD": 0.043, "CAD": 0.033, "GBP": 0.045}


def _fy_before(A: dict, t0: dt.date) -> list[str]:
    return sorted(e for e in A if dt.date.fromisoformat(e) <= t0)


def _avg(xs):
    xs = [x for x in xs if x is not None and np.isfinite(x)]
    return sum(xs) / len(xs) if xs else None


def build_assumptions(f: dict, t0: dt.date, price: float, ccy: str, conv: Conv, ticker: str) -> dict | None:
    A = f["annual"]
    ends = _fy_before(A, t0)
    if len(ends) < 4:
        return None
    last, l3 = ends[-1], ends[-4:]
    r = A[last]
    rev = r.get("revenue")
    if not rev or not r.get("ebit") is not None:
        pass
    if not rev:
        return None
    pct = lambda k, e: (A[e].get(k) / A[e]["revenue"]) if A[e].get(k) is not None and A[e].get("revenue") else None  # noqa: E731
    m3 = _avg([pct("ebit", e) for e in ends[-3:]])
    if m3 is None or m3 <= 0.02:
        return None
    peak = max(x for x in (pct("ebit", e) for e in ends) if x is not None)
    g3 = (rev / A[l3[0]]["revenue"]) ** (1 / 3) - 1 if A[l3[0]].get("revenue") else 0.08
    g1 = float(np.clip(g3, -0.05, 0.40))
    da = _avg([pct("d_and_a", e) for e in ends[-3:]]) or 0.03
    cx = _avg([pct("capex", e) for e in ends[-3:]]) or da
    sbc = _avg([pct("sbc", e) for e in ends[-3:]]) or 0.0
    acq = _avg([pct("acquisitions", e) for e in ends[-3:]]) or 0.0
    tax_rates = [A[e]["income_tax"] / A[e]["pretax_income"] for e in ends[-3:]
                 if A[e].get("income_tax") is not None and A[e].get("pretax_income")]
    tax = float(np.clip(_avg(tax_rates) or 0.22, 0.10, 0.35))
    sh = r.get("diluted_shares") or r.get("shares_outstanding")
    if not sh:
        return None
    cash = (r.get("cash") or 0) + (r.get("short_term_investments") or 0)
    debt = (r.get("debt_current") or 0) + (r.get("debt_noncurrent") or 0)
    nd = debt - cash
    # EPS compounding test for compounder status (known at T0)
    eps = [(e, A[e]["net_income"] / (A[e].get("diluted_shares") or A[e].get("shares_outstanding") or np.nan))
           for e in ends if A[e].get("net_income")]
    comp = False
    if len(eps) >= 5 and eps[0][1] > 0 and eps[-1][1] > 0:
        comp = (eps[-1][1] / eps[0][1]) ** (1 / (len(eps) - 1)) - 1 > 0.10
    acquirer = acq > 0.02
    hist_med = conv.__dict__.get("_hist_med")
    a_growth = min(acq / 1.5, 0.12) if acquirer else 0.0     # acquired growth ≈ spend / EV-Sales
    org1 = max(g1 - a_growth, -0.05)
    g5_hist = None
    if len(ends) >= 6 and A[ends[-6]].get("revenue"):
        g5_hist = (rev / A[ends[-6]]["revenue"]) ** (1 / 5) - 1 - a_growth
    mY15 = min(m3 + conv.margin_drift, peak)
    src = {"source": "backtest rule", "date": str(t0), "type": "calc"}
    anch = lambda y1, y5, y10, y15: {"y1": y1, "y5": y5, "y10": y10, "y15": y15} | src  # noqa: E731
    gf = conv.growth_fade_y15
    d = {
        "ticker": ticker, "name": ticker, "as_of": str(t0), "reporting_currency": ccy, "sleeve": "core",
        "variant": "serial_acquirer" if acquirer else "standard", "sbc_treatment": "cash",
        "market": {"price": {"value": price} | src, "trading_currency": ccy, "fx_trading_to_reporting": {"value": 1.0} | src,
                   "shares_diluted": {"value": sh} | src, "net_debt": {"value": nd} | src},
        "base_year": {"label": last, "revenue": {"value": rev} | src, "peak_ebit_margin": {"value": max(peak, mY15)} | src},
        "wacc": {"base": {"value": (max(RF_AT.get((ccy, t0.year), RF_NOW.get(ccy, 0.04)), 0.0) + conv.erp + conv.wacc_shift
                                    if conv.erp is not None else WACC_BY_CCY.get(ccy, 0.09) + conv.wacc_shift)} | src},
        "drivers": {
            "organic_growth": (anch(org1, max(min(g5_hist, 0.3) * 0.9, gf), (max(min(g5_hist, 0.3) * 0.9, gf) + gf) / 2, gf)
                               if (conv.compounder_hold and comp and g5_hist is not None)
                               else anch(org1, org1 * 0.7 + gf * 0.3, org1 * 0.35 + gf * 0.65, gf)),
            "ebit_margin": anch(m3, (m3 + mY15) / 2, mY15, mY15),
            "da_pct_rev": anch(da, da, da, da),
            "maint_capex_pct_rev": anch(min(cx, da), min(cx, da), da, da),
            "growth_capex_pct_rev": anch(max(cx - da, 0), max(cx - da, 0) * 0.6, max(cx - da, 0) * 0.3, 0.0),
            "nwc_pct_delta_rev": anch(0.05, 0.05, 0.05, 0.05),
            "sbc_pct_rev": anch(0.0, 0.0, 0.0, 0.0),  # GAAP EBIT already includes SBC
            "cash_tax_rate": anch(tax, tax, tax, tax),
        },
        "terminal": {"growth": {"value": conv.g_compounder if comp else conv.g_other} | src,
                     "ronic": {"value": max(conv.ronic, (conv.g_compounder if comp else conv.g_other) + 0.02)} | src},
        "exit": {"metric": "ebit", "premiums": ([{"name": "compounder", "value": conv.premium}] if comp else []),
                 "discounts": [], "premium_retention_y10": conv.retention_y10 if comp else 0.6},
        "scenarios": ({"base": {"probability": 1 - 2 * conv.bear_bull[0], "narrative": "rule-based"},
                       "bear": {"probability": conv.bear_bull[0], "narrative": "rule", "overrides": {}},
                       "bull": {"probability": conv.bear_bull[0], "narrative": "rule", "overrides": {}}}
                      if conv.bear_bull[0] > 0 else {"base": {"probability": 1.0, "narrative": "rule-based"}}),
        "confidence": {"rating": "medium", "rationale": "backtest"},
        "monte_carlo": {"n": 200, "seed": 1},
        "terminal_margin_note": None,
    }
    d.pop("terminal_margin_note")
    if conv.bear_bull[0] > 0:
        sh_ = conv.bear_bull[1]
        g = d["drivers"]["organic_growth"]; m = d["drivers"]["ebit_margin"]
        d["scenarios"]["bear"]["overrides"] = {"organic_growth": {k: g[k] - sh_ for k in ("y1", "y5", "y10")},
                                               "ebit_margin": {k: m[k] * 0.85 for k in ("y5", "y10", "y15")}}
        d["scenarios"]["bull"]["overrides"] = {"organic_growth": {k: g[k] + sh_ for k in ("y1", "y5", "y10")},
                                               "ebit_margin": {k: min(m[k] * 1.15, peak) for k in ("y5", "y10", "y15")}}
    if conv.history_weight > 0:
        # engine v2: anchor = today's forward multiple (computed by the engine); own history only as fallback
        d["history"] = {"median_multiple": hist_med if conv.anchor == "history" else None, "clean_years": 5, "reliable": True}
        d["exit"]["history_weight"] = conv.history_weight
        d["exit"]["history_weight_reason"] = "backtest"
    else:
        d["exit"]["history_weight"] = 0.0
        d["exit"]["history_weight_reason"] = "backtest: pure DCF exit"
    if acquirer:
        d["drivers"]["acquired_growth"] = anch(a_growth, a_growth * 0.8, a_growth * 0.5, a_growth * 0.3)
        d["drivers"]["acquisitions_ev_sales"] = {"value": 1.5} | src
    if d["drivers"]["ebit_margin"]["y15"] > d["base_year"]["peak_ebit_margin"]["value"]:
        d["base_year"]["peak_ebit_margin"]["value"] = d["drivers"]["ebit_margin"]["y15"]
    return d


_PX_CACHE: dict = {}


def _load_px(symbol: str, cache_dir: Path | None = None):
    """(total-return series, split-adjusted close, splits) with an on-disk pickle cache."""
    import pickle

    import yfinance as yf
    if symbol in _PX_CACHE:
        return _PX_CACHE[symbol]
    cp = (cache_dir / f"px_{symbol}.pkl") if cache_dir else None
    if cp and cp.exists():
        _PX_CACHE[symbol] = pickle.loads(cp.read_bytes())
        return _PX_CACHE[symbol]
    tk = yf.Ticker(symbol)
    tr = tk.history(period="max", auto_adjust=True)["Close"]
    cl = tk.history(period="max", auto_adjust=False)["Close"]
    for h in (tr, cl):
        h.index = h.index.tz_localize(None) if getattr(h.index, "tz", None) else h.index
    sp = tk.splits
    out = (tr, cl, {(k.date() if hasattr(k, "date") else k): float(v) for k, v in sp.items()})
    if cp:
        cp.write_bytes(pickle.dumps(out))
    _PX_CACHE[symbol] = out
    return out


def price_series(symbol: str):
    return _load_px(symbol)[0]


def _px(h, d: dt.date):
    w = h[(h.index.date <= d) & (h.index.date >= d - dt.timedelta(days=10))]
    return float(w.iloc[-1]) if len(w) else None


def _pit_median(f: dict, close, splits: dict, fy_end: dt.date, min_years: int = 5) -> float | None:
    A = f["annual"]
    ends = [e for e in sorted(A) if dt.date.fromisoformat(e) <= fy_end]
    ms = {e: (A[e].get("ebit") or 0) / A[e]["revenue"] for e in ends if A[e].get("revenue")}
    if not ms:
        return None
    med_m = sorted(ms.values())[len(ms) // 2]
    xs = []
    for e in ends:
        r = A[e]
        ebit, rev = r.get("ebit"), r.get("revenue")
        if not ebit or ebit <= 0 or not rev or ebit / rev < 0.6 * med_m:
            continue
        ed = dt.date.fromisoformat(e)
        px = _px(close, ed)
        sh = r.get("diluted_shares") or r.get("shares_outstanding")
        if not px or not sh:
            continue
        fac = 1.0
        for wd, ratio in splits.items():
            if wd > ed and ratio:
                fac *= ratio
        sh *= fac
        cash = (r.get("cash") or 0) + (r.get("short_term_investments") or 0)
        debt = (r.get("debt_current") or 0) + (r.get("debt_noncurrent") or 0)
        ev = px * sh + debt - cash
        m = ev / ebit
        if 0 < m < 150:
            xs.append(m)
    if len(xs) < min_years:
        return None
    return sorted(xs)[len(xs) // 2]


def run_backtest(universe: dict[str, tuple[Path, str]], years=(2016, 2019), conv: Conv | None = None,
                 lag_months: int = 3, cache_dir: Path | None = None) -> dict:
    """universe: {ticker: (fundamentals_json_path, yf_symbol)}"""
    conv = conv or Conv()
    rows = []
    cache: dict = {}
    for t, (fp, sym) in universe.items():
        f = json.loads(Path(fp).read_text())
        ccy = f.get("currency") or "USD"
        try:
            h, close, splits = _load_px(sym, cache_dir)
        except Exception:  # noqa: BLE001
            continue
        for y in years:
            fy = [e for e in f["annual"] if dt.date.fromisoformat(e).year == y]
            if not fy:
                continue
            t0 = dt.date.fromisoformat(fy[-1]) + dt.timedelta(days=30 * lag_months)
            p0 = _px(h, t0)
            p5 = _px(h, t0 + dt.timedelta(days=round(365.25 * 5)))
            if not p0 or not p5:
                continue
            # point-in-time own-history median EV/EBIT from year-ends strictly before T0 (no look-ahead)
            hm = None
            if conv.history_weight > 0 and conv.anchor == "history":
                hm = _pit_median(f, close, splits, dt.date.fromisoformat(fy[-1]))
            elif conv.history_weight > 0 and conv.anchor in ("market", "hybrid"):
                r_ = f["annual"][fy[-1]]
                fac_ = 1.0
                for wd_, ra_ in splits.items():
                    if wd_ > dt.date.fromisoformat(fy[-1]) and ra_:
                        fac_ *= ra_
                sh_ = (r_.get("diluted_shares") or r_.get("shares_outstanding") or 0) * fac_
                ev_ = _px(close, t0) * sh_ + (r_.get("debt_current") or 0) + (r_.get("debt_noncurrent") or 0) - \
                    (r_.get("cash") or 0) - (r_.get("short_term_investments") or 0)
                if r_.get("ebit") and r_["ebit"] > 0 and sh_:
                    hm = ev_ / r_["ebit"]
                    hm = hm if 0 < hm < 150 else None
                    if conv.anchor == "hybrid" and hm:
                        own = _pit_median(f, close, splits, dt.date.fromisoformat(fy[-1]))
                        hm = min(hm, own) if own else hm
            conv.__dict__["_hist_med"] = hm
            d = build_assumptions(f, dt.date.fromisoformat(fy[-1]), p0, ccy, conv, t)
            if d is None:
                continue
            try:
                d["market"]["price"]["value"] = _px(close, t0)   # split-adjusted, not dividend-adjusted
                fy_end = dt.date.fromisoformat(fy[-1])
                factor = 1.0
                for wd, ratio in splits.items():
                    if wd > fy_end and ratio:
                        factor *= ratio
                d["market"]["shares_diluted"]["value"] *= factor
                a = Assumptions.model_validate(d)
                r = run_valuation(a, today=t0, mc=False)
                pred = r.weighted["central"]["cagr_5y_local"]
                strict = r.weighted["strict"]["cagr_5y_local"]
                upper = r.weighted["upper"]["cagr_5y_local"]
                jm = r.scenarios["base"]["justified_multiple"]["y5"]
                cm = r.scenarios["base"]["current_multiple"]
            except Exception as e:  # noqa: BLE001
                rows.append({"ticker": t, "year": y, "error": str(e)[:160]})
                continue
            actual = (p5 / p0) ** (1 / 5) - 1
            spy_h = _load_px("SPY", cache_dir)[0]
            s0, s5 = _px(spy_h, t0), _px(spy_h, t0 + dt.timedelta(days=round(365.25 * 5)))
            spy = (s5 / s0) ** (1 / 5) - 1 if s0 and s5 else None
            rows.append({"ticker": t, "year": y, "t0": str(t0), "pred_central": pred, "pred_strict": strict,
                         "pred_upper": upper, "justified_mult_y5": jm, "current_mult": cm,
                         "actual_5y": actual, "spy_5y": spy, "error": None, "compounder": bool(d["exit"]["premiums"]),
                         "acquirer": d["variant"] != "standard",
                         "pe_t0": round(d["market"]["price"]["value"] * d["market"]["shares_diluted"]["value"] /
                                        (f["annual"][fy[-1]].get("net_income") or np.nan), 1)})
    ok = [r for r in rows if r.get("error") is None]
    errs = np.array([r["pred_central"] - r["actual_5y"] for r in ok]) if ok else np.array([])
    ex = np.array([(r["pred_central"] - r["actual_5y"]) + (r["spy_5y"] - BASELINE_MKT) for r in ok if r.get("spy_5y") is not None])
    summ = {"n": len(ok), "bias_mean": float(errs.mean()) if len(errs) else None,
            "bias_median": float(np.median(errs)) if len(errs) else None,
            "mae": float(np.abs(errs).mean()) if len(errs) else None,
            "rank_corr": float(np.corrcoef([r["pred_central"] for r in ok], [r["actual_5y"] for r in ok])[0, 1]) if len(ok) > 2 else None,
            "bias_ex_market_rerating_median": float(np.median(ex)) if len(ex) else None,
            "note": f"ex-market: actual adjusted by (SPY 5y − {BASELINE_MKT:.0%} long-run equity return) to remove market-wide re-rating",
            "conv": conv.__dict__}
    return {"rows": rows, "summary": summ}
