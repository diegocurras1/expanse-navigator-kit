"""your two DCF structures, replicated exactly, plus the roll-forward used by the unified model.

Standard (Google sheet "DCF <T>"):
    Rev_t = Rev_{t-1}(1+g_t);  EBIT_t = Rev_t·m_t;  NOPAT_t = EBIT_t(1−tax_t)
    FCF_t = NOPAT_t + Rev_t·da_t − Rev_t·capex_t − Rev_t·nwc_t
    EV = Σ FCF_t/(1+W)^t + FCF_N(1+g)/(W−g)/(1+W)^N
Serial ("DCF <T>" in the serial-acquirer workbook):
    NOPAT_t = NOPAT_{t-1}(1 + RR_t·ROIC_t)·k_t;  FCF_t = NOPAT_t(1−RR_t)
    EV = Σ FCF_t/(1+W_t)^t + FCF_N(1+g)/(W_N−g)/(1+W_1)^N          (W_t decays ×0.995/yr after year 5)
Both: equity = EV − debt + cash − other claims; value/share = equity/shares × FX-to-price-currency.

`reproduce()` rebuilds a parsed tab from its own rows and compares with the sheet's calculated share price.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

CASES = ["Highly Conservative", "Conservative", "Base", "Optimistic", "Highly Optimistic"]


# ------------------------------------------------------------------ specs (per-year arrays, t = 1..N)

@dataclass
class StdSpec:
    base_revenue: float
    growth: np.ndarray
    margin: np.ndarray
    tax: np.ndarray
    capex: np.ndarray
    da: np.ndarray
    nwc: np.ndarray
    wacc: float
    tgr: float
    debt: float
    cash: float
    shares: float
    claims: float = 0.0
    mult: float = 1.0
    base_year: int = 0

    @property
    def N(self):
        return len(self.growth)


@dataclass
class SerialSpec:
    base_nopat: float
    rr: np.ndarray
    roic: np.ndarray
    factor: np.ndarray
    wacc: np.ndarray          # per-year W_t
    tv_disc_wacc: float       # the user discounts the TV at W_1
    tgr: float
    debt: float
    cash: float
    shares: float
    claims: float = 0.0
    mult: float = 1.0
    base_year: int = 0
    excess_end: int | None = None   # sensitivity: ROIC = W_t from this year on

    @property
    def N(self):
        return len(self.rr)


@dataclass
class Valuation:
    ev: float
    pv_fcf: np.ndarray
    pv_tv: float
    fcf: np.ndarray
    equity: float
    value_ps: float
    extra: dict = field(default_factory=dict)

    def share_after(self, year: int) -> float:
        return (self.pv_fcf[year:].sum() + self.pv_tv) / self.ev if self.ev else float("nan")


def value_standard(s: StdSpec, wacc: float | None = None) -> Valuation:
    w = s.wacc if wacc is None else wacc
    t = np.arange(1, s.N + 1)
    rev = s.base_revenue * np.cumprod(1 + s.growth)
    ebit = rev * s.margin
    nopat = ebit * (1 - s.tax)
    fcf = nopat + rev * s.da - rev * s.capex - rev * s.nwc
    disc = (1 + w) ** t
    pv = fcf / disc
    tv = fcf[-1] * (1 + s.tgr) / (w - s.tgr)
    pv_tv = tv / disc[-1]
    ev = pv.sum() + pv_tv
    eq = ev - s.debt + s.cash - s.claims
    return Valuation(ev, pv, pv_tv, fcf, eq, eq / s.shares * s.mult,
                     {"revenue": rev, "ebit": ebit, "nopat": nopat, "disc": disc, "tv": tv})


def value_serial(s: SerialSpec, wacc_flat: float | None = None) -> Valuation:
    W = np.full(s.N, wacc_flat) if wacc_flat is not None else np.asarray(s.wacc, float)
    roic = np.asarray(s.roic, float).copy()
    if s.excess_end is not None:
        roic[s.excess_end - 1:] = W[s.excess_end - 1:]
    g = s.rr * roic
    nopat = s.base_nopat * np.cumprod((1 + g) * s.factor)
    fcf = nopat * (1 - s.rr)
    t = np.arange(1, s.N + 1)
    disc = (1 + W) ** t
    pv = fcf / disc
    tv = fcf[-1] * (1 + s.tgr) / (W[-1] - s.tgr)
    w_tv = wacc_flat if wacc_flat is not None else s.tv_disc_wacc
    pv_tv = tv / (1 + w_tv) ** s.N
    ev = pv.sum() + pv_tv
    eq = ev - s.debt + s.cash - s.claims
    return Valuation(ev, pv, pv_tv, fcf, eq, eq / s.shares * s.mult,
                     {"nopat": nopat, "reinvestment": nopat * s.rr, "growth": g, "disc": disc, "tv": tv})


def value(spec, **kw) -> Valuation:
    return value_standard(spec, **kw) if isinstance(spec, StdSpec) else value_serial(spec, **kw)


# ------------------------------------------------------------------ returns

def irr(cf: np.ndarray) -> float:
    lo, hi = -0.95, 3.0
    t = np.arange(len(cf))
    f = lambda r: float((cf / (1 + r) ** t).sum())  # noqa: E731
    flo = f(lo)
    for _ in range(100):
        mid = (lo + hi) / 2
        fm = f(mid)
        if np.sign(fm) == np.sign(flo):
            lo, flo = mid, fm
        else:
            hi = mid
    r = (lo + hi) / 2
    return float("nan") if abs(r + 0.95) < 1e-6 or abs(r - 3) < 1e-6 else r


def horizon_flows(spec, v: Valuation, N: int, price: float) -> np.ndarray:
    """Per-share flows: −price, FCF/share years 1..N (distributed), + value/share at end of year N.
    Value at N = (EV_0 − PV of flows 1..N) × (1+W_1)^N (rolls forward at the first-period rate); debt, cash and
    claims are held constant. If price = value, the N-year return equals W_1."""
    w1 = spec.wacc if isinstance(spec, StdSpec) else float(spec.wacc[0])
    evN = (v.ev - v.pv_fcf[:N].sum()) * (1 + w1) ** N
    vN = (evN - spec.debt + spec.cash - spec.claims) / spec.shares * spec.mult
    fps = v.fcf[:N] / spec.shares * spec.mult
    cf = np.concatenate([[-price], fps])
    cf[-1] += vN
    return cf


def implied_irr(spec, price: float) -> float:
    """Long-run return at today's price: the flat discount rate that sets model value = price."""
    lo, hi = spec.tgr + 0.002, 0.60
    f = lambda r: value(spec, **({"wacc": r} if isinstance(spec, StdSpec) else {"wacc_flat": r})).value_ps - price  # noqa: E731
    if f(lo) < 0:
        return float("nan")
    if f(hi) > 0:
        return hi
    for _ in range(80):
        mid = (lo + hi) / 2
        if f(mid) > 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


# ------------------------------------------------------------------ parsed-tab -> spec

def _period_value(periods: list, vals: list, i: int):
    """Value for forecast year i (1-based) from a period table like [[1,5],[6,10],...]."""
    for k, p in enumerate(periods):
        if len(p) >= 2 and p[0] <= i <= p[1]:
            return vals[k]
        if len(p) == 1 and p[0] == i:
            return vals[k]
    return vals[len(periods) - 1] if vals else None


def std_case_paths(d: dict, case: str) -> tuple[np.ndarray, np.ndarray]:
    """Growth and margin per sheet year (t = 1..N, sheet calendar) for a case, including hard-coded deltas."""
    N = d["horizon"]
    explicit_g = (d.get("growth_paths") or {}).get(case)
    explicit_m = (d.get("margin_paths") or {}).get(case)
    if explicit_g is not None:
        g = np.asarray(explicit_g, float)
    else:
        gc = d["growth_cases"]
        g = np.array([_period_value(gc["periods"], gc[case], i) for i in range(1, N + 1)], float)
        g = g + np.asarray(d["paths"].get("growth_delta") or [0] * N, float)
    if explicit_m is not None:
        m = np.asarray(explicit_m, float)
    else:
        m1, mT = d["margin_y1"], d["margin_cases"][case]
        m = m1 + (mT - m1) * np.arange(N) / (N - 1)
        m = m + np.asarray(d["paths"].get("margin_delta") or [0] * N, float)
    return g, m


def std_spec_from_sheet(d: dict, case: str | None = None) -> StdSpec:
    case = case or d["selected"]["growth"]
    g, m = std_case_paths(d, case)
    p, b, w = d["paths"], d["balance"], d["wacc"]
    return StdSpec(base_revenue=d["base"]["revenue"], growth=g, margin=m, tax=np.asarray(p["tax"], float),
                   capex=np.asarray(p["capex_pct"], float), da=np.asarray(p["da_pct"], float),
                   nwc=np.asarray(p["nwc_pct"], float), wacc=w["value"], tgr=d["terminal_growth"],
                   debt=b["debt"] or 0.0, cash=b["cash"] or 0.0, shares=b["shares"], mult=b.get("price_multiplier") or 1.0,
                   base_year=d["base"]["year"])


def serial_case_paths(d: dict, rr_case: str, roic_case: str) -> tuple[np.ndarray, np.ndarray]:
    N = d["horizon"]
    er, eo = (d.get("rr_paths") or {}).get(rr_case), (d.get("roic_paths") or {}).get(roic_case)
    rc, oc = d["rr_cases"], d["roic_cases"]
    rr = np.asarray(er, float) if er is not None else np.array(
        [_period_value(rc["periods"], rc[rr_case], i) for i in range(1, N + 1)], float)
    ro = np.asarray(eo, float) if eo is not None else np.array(
        [_period_value(oc["periods"], oc[roic_case], i) for i in range(1, N + 1)], float)
    return rr, ro


def serial_spec_from_sheet(d: dict, rr_case: str | None = None, roic_case: str | None = None) -> SerialSpec:
    rr_case = rr_case or d["selected"]["rr"]
    roic_case = roic_case or d["selected"]["roic"]
    rr, ro = serial_case_paths(d, rr_case, roic_case)
    p, b, w = d["paths"], d["balance"], d["wacc"]
    W = w["value"] * np.asarray(p["wacc_rel"], float)
    go = np.asarray(p.get("g_organic") or [0] * d["horizon"], float)
    # a legacy separate organic-growth row is folded into the factor so the sheet reproduces
    k = np.asarray(p["nopat_factor"], float) * (1 + rr * ro + go) / (1 + rr * ro)
    return SerialSpec(base_nopat=d["base"]["nopat"], rr=rr, roic=ro, factor=k, wacc=W, tv_disc_wacc=w["value"],
                      tgr=d["terminal_growth"], debt=b["debt"] or 0.0, cash=b["cash"] or 0.0, shares=b["shares"],
                      mult=b.get("price_multiplier") or 1.0, base_year=d["base"]["year"])


def reproduce(d: dict) -> dict:
    """Rebuild the tab from its parsed inputs and compare with the sheet's own share price."""
    try:
        spec = serial_spec_from_sheet(d) if d["layout"] == "serial" else std_spec_from_sheet(d)
        v = value(spec)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
    sheet = d["sheet"]["value_ps"]
    vps = float(v.value_ps)
    gap = vps / sheet - 1 if sheet else None
    out = {"engine_value_ps": round(vps, 4), "sheet_value_ps": sheet,
           "gap": None if gap is None else round(float(gap), 6), "ok": bool(gap is not None and abs(gap) < 0.01)}
    # The sheet's EV formula may not sum every forecast year (e.g. =SUM(C41:V41) on a 40-year model)
    ev_sheet = d["sheet"].get("ev")
    if ev_sheet and abs(v.ev / ev_sheet - 1) > 0.01:
        out["ev_gap"] = round(float(v.ev / ev_sheet - 1), 4)
    return out
