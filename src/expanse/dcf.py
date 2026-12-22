"""Core DCF projection and the three valuation cases.

All arrays are vectorised over Monte Carlo draws: driver arrays have shape (n, H) for years
t = 1..H (H = 30) (n = 1 for deterministic runs). See frameworks/dcf.md for the conventions.

SBC convention: `ebit_margin` is GAAP EBIT margin (SBC already expensed).
  - sbc_treatment = cash     -> SBC stays an expense; no add-back; no SBC dilution.
  - sbc_treatment = dilution -> SBC added back to FCF (cash view) AND shares grow by the SBC
                                dilution rate. Exactly one of the two always bears the cost.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .schema import ANCHOR_YEARS, Anchors, AnchorOverride, Assumptions

H = 30                                  # explicit forecast years (2026-12-08: was 15); terminal value from year H+1
EXPLICIT = 15                           # years driven by the Y1/5/10/15 anchors
YEARS = np.arange(1, H + 1)
HORIZONS = (5, 10)


def interp(vals) -> np.ndarray:
    """Anchors -> per-year path, years 1..H. vals = [y1, y5, y10, y15] or a dict with optional y20 / y30.
    Without y20 / y30 the year-15 value is held flat to year H (growth paths are faded separately)."""
    if isinstance(vals, dict):
        xs, ys = [1, 5, 10, 15], [vals["y1"], vals["y5"], vals["y10"], vals["y15"]]
        for k, x in (("y20", 20), ("y30", 30)):
            if vals.get(k) is not None:
                xs.append(x)
                ys.append(vals[k])
        return np.interp(YEARS, xs, ys)
    return np.interp(YEARS, ANCHOR_YEARS, vals)


def merge_anchor(base: Anchors | None, ov: AnchorOverride | None):
    """Merged anchors as a dict {y1,y5,y10,y15[,y20,y30]} (or None)."""
    if base is None and ov is None:
        return None
    keys = ("y1", "y5", "y10", "y15", "y20", "y30")
    b = {k: getattr(base, k, None) for k in keys} if base is not None else {"y1": 0.0, "y5": 0.0, "y10": 0.0, "y15": 0.0}
    if ov is not None:
        for k in keys:
            if getattr(ov, k, None) is not None:
                b[k] = getattr(ov, k)
    return b


def has_long_anchor(base, ov) -> bool:
    return any(getattr(x, k, None) is not None for x in (base, ov) if x is not None for k in ("y20", "y30"))


def fade_to(path: np.ndarray, target: float) -> np.ndarray:
    """Years 16..H: linear fade from the year-15 value to `target` at year H (default long-run convention)."""
    out = np.array(path, float)
    y15 = out[EXPLICIT - 1]
    n = H - EXPLICIT
    out[EXPLICIT:] = y15 + (target - y15) * np.arange(1, n + 1) / n
    return out


def total_net_debt(a: Assumptions) -> float:
    m = a.market
    nd = m.net_debt.value
    if m.include_leases_in_net_debt and m.lease_liabilities is not None:
        nd += m.lease_liabilities.value
    if m.other_claims is not None:
        nd += m.other_claims.value
    return nd


def price_reporting(a: Assumptions) -> float:
    return a.market.price.value * a.market.fx_trading_to_reporting.value


@dataclass
class Drivers:
    """Resolved per-year driver arrays (broadcastable to (n, H))."""

    organic_growth: np.ndarray
    acquired_growth: np.ndarray
    ebit_margin: np.ndarray
    da: np.ndarray
    maint_capex: np.ndarray
    growth_capex: np.ndarray
    nwc: np.ndarray
    sbc: np.ndarray
    tax: np.ndarray
    other_dilution: np.ndarray
    sbc_dilution: np.ndarray
    amort: np.ndarray
    acq_ev_sales: float
    variant: dict = field(default_factory=dict)
    terminal_growth: float = 0.025
    ronic: float = 0.15
    premium: float = 0.0


# ------------------------------------------------------------------ in-memory stress (portfolio stress on the engine view)
# Set only by `stressed()` (extras.stress, 2026-12-22): every resolve_drivers call inside the block gets these shocks on
# the RESOLVED per-year paths of every scenario. Keys: growth_first = (add, years) one-off growth loss in years 1..years;
# growth / margin = {add, ramp} permanent shock phased in over `ramp` years. Never used by a normal run.
_STRESS: dict = {}


class stressed:
    def __init__(self, **kw):
        self.kw = {k: v for k, v in kw.items() if v}

    def __enter__(self):
        _STRESS.clear()
        _STRESS.update(self.kw)
        return self

    def __exit__(self, *exc):
        _STRESS.clear()
        return False


def _apply_stress(dr: "Drivers") -> "Drivers":
    if not _STRESS:
        return dr
    yrs = np.arange(1, H + 1)
    gf = _STRESS.get("growth_first")
    if gf:
        add, n = gf
        dr.organic_growth = dr.organic_growth + np.where(yrs <= int(n), float(add), 0.0)
    for k, attr in (("growth", "organic_growth"), ("margin", "ebit_margin")):
        s = _STRESS.get(k)
        if s:
            ramp = max(int(s.get("ramp", 1)), 1)
            setattr(dr, attr, getattr(dr, attr) + float(s["add"]) * np.minimum(yrs / ramp, 1.0))
    return dr


def resolve_drivers(a: Assumptions, scenario: str = "base") -> Drivers:
    d = a.drivers
    sc = a.scenarios[scenario]
    ov = sc.overrides

    def g(name: str, default: float = 0.0) -> np.ndarray:
        base = getattr(d, name)
        vals = merge_anchor(base, ov.get(name))
        return interp(vals) if vals is not None else np.full(H, default)

    def long(name: str) -> bool:
        return has_long_anchor(getattr(d, name), ov.get(name))

    variant: dict = {}
    if a.embedded_lending is not None:
        el = a.embedded_lending
        variant["credit_book_growth"] = interp(merge_anchor(el.credit_book_growth, ov.get("credit_book_growth")))
    if a.broker_lender is not None:
        variant["capital_retention"] = interp(
            merge_anchor(a.broker_lender.capital_retention_pct_nopat, ov.get("capital_retention_pct_nopat"))
        )
    tg = sc.terminal_growth if sc.terminal_growth is not None else a.terminal.growth.value
    og, ag = g("organic_growth"), g("acquired_growth")
    # default long run (years 16..H): total growth fades linearly to terminal growth; acquired growth to 0
    if not long("organic_growth"):
        og = fade_to(og, tg)
    if not long("acquired_growth"):
        ag = fade_to(ag, 0.0)
    if a.embedded_lending is not None and not has_long_anchor(a.embedded_lending.credit_book_growth, ov.get("credit_book_growth")):
        variant["credit_book_growth"] = fade_to(variant["credit_book_growth"], tg)
    return _apply_stress(Drivers(
        organic_growth=og,
        acquired_growth=ag,
        ebit_margin=g("ebit_margin"),
        da=g("da_pct_rev"),
        maint_capex=g("maint_capex_pct_rev"),
        growth_capex=g("growth_capex_pct_rev"),
        nwc=g("nwc_pct_delta_rev"),
        sbc=g("sbc_pct_rev"),
        tax=g("cash_tax_rate"),
        other_dilution=g("other_net_dilution"),
        sbc_dilution=g("sbc_dilution_rate"),
        amort=g("amortisation_pct_rev"),
        acq_ev_sales=(sc.acquisitions_ev_sales if sc.acquisitions_ev_sales is not None
                      else d.acquisitions_ev_sales.value if d.acquisitions_ev_sales else 0.0),
        variant=variant,
        terminal_growth=tg,
        ronic=a.terminal.ronic.value,
        premium=a.exit.net_premium() + sc.premium_shift,
    ))


def project(a: Assumptions, dr: Drivers, n: int = 1) -> dict[str, np.ndarray]:
    """Project years 1..H (+ year H+1 terminal flow). Returns arrays of shape (n, H) unless noted.
    Years EXPLICIT+1..H (16..30) are the long-run fade: growth fades to terminal growth; reinvestment follows the
    value-driver rule (owner FCF = NOPAT × (1 − g / RONIC) + SBC add-back − variant reinvestment), so faster growth in the
    fade is paid for. Years 1..15 keep the explicit capex / NWC / acquisition build."""
    shape = (n, H)
    B = lambda x: np.broadcast_to(np.asarray(x, dtype=float), shape)  # noqa: E731
    g_org, g_acq, m = B(dr.organic_growth), B(dr.acquired_growth), B(dr.ebit_margin)
    rev0 = a.base_year.revenue.value
    growth = g_org + g_acq
    rev = rev0 * np.cumprod(1 + growth, axis=1)
    rev_prev = np.concatenate([np.full((n, 1), rev0), rev[:, :-1]], axis=1)
    d_rev = rev - rev_prev

    ebit = rev * m
    tax = B(dr.tax)
    nopat = ebit - np.maximum(ebit, 0) * tax
    da = rev * B(dr.da)
    maint = rev * B(dr.maint_capex)
    gcap = rev * B(dr.growth_capex)
    dnwc = d_rev * B(dr.nwc)
    acq_rev = rev_prev * g_acq
    acq_spend = acq_rev * dr.acq_ev_sales
    sbc = rev * B(dr.sbc)
    amort = rev * B(dr.amort)
    sbc_addback = sbc if a.sbc_treatment == "dilution" else np.zeros(shape)

    # variant reinvestment
    var_reinv = np.zeros(shape)
    var_growth_reinv = np.zeros(shape)
    extra: dict[str, np.ndarray] = {}
    if a.variant == "embedded_lending":
        el = a.embedded_lending
        bg = B(dr.variant["credit_book_growth"])
        book = el.credit_book_0.value * np.cumprod(1 + bg, axis=1)
        book_prev = np.concatenate([np.full((n, 1), el.credit_book_0.value), book[:, :-1]], axis=1)
        var_reinv = el.equity_ratio.value * (book - book_prev)
        var_growth_reinv = var_reinv
        extra["credit_book"] = book
    elif a.variant == "retail_rollout":
        var_reinv = a.retail_rollout.lease_capital_per_rev.value * np.maximum(d_rev, 0)
        var_growth_reinv = var_reinv
    elif a.variant == "broker_lender":
        var_reinv = np.maximum(nopat, 0) * B(dr.variant["capital_retention"])
        var_growth_reinv = var_reinv

    owner_fcf = nopat + da - maint - gcap - acq_spend - dnwc + sbc_addback - var_reinv
    harvest_fcf = owner_fcf + gcap + acq_spend + var_growth_reinv
    # long-run fade years: value-driver reinvestment at the terminal RONIC on that year's growth
    if H > EXPLICIT:
        sl = slice(EXPLICIT, H)
        g_fade = growth[:, sl]
        rr = np.clip(g_fade / dr.ronic, 0.0, 1.0)
        base_reinv = rr if a.variant != "broker_lender" else np.maximum(rr, B(dr.variant["capital_retention"])[:, sl])
        reinv = nopat[:, sl] * base_reinv
        if a.variant in ("embedded_lending", "retail_rollout"):
            # the variant's growth capital (credit-book equity / new-store lease capital) IS the growth reinvestment:
            # charge the larger of the two, never both (no double count)
            reinv = np.maximum(reinv, var_reinv[:, sl])
        lr_fcf = nopat[:, sl] - reinv + sbc_addback[:, sl]
        owner_fcf = owner_fcf.copy()
        owner_fcf[:, sl] = lr_fcf
        harvest_fcf = harvest_fcf.copy()
        harvest_fcf[:, sl] = lr_fcf + reinv

    dil = B(dr.other_dilution) + (B(dr.sbc_dilution) if a.sbc_treatment == "dilution" else 0.0)
    shares = a.market.shares_diluted.value * np.cumprod(1 + dil, axis=1)

    # terminal flow (year 16)
    g = dr.terminal_growth
    nopat16 = nopat[:, -1] * (1 + g)
    reinv_rate = g / dr.ronic
    if a.variant == "broker_lender":
        reinv_rate = np.maximum(reinv_rate, B(dr.variant["capital_retention"])[:, -1])
    fcf16 = nopat16 * (1 - reinv_rate) + sbc_addback[:, -1] * (1 + g)
    if a.variant == "embedded_lending":
        tbg = a.embedded_lending.terminal_book_growth
        tbg = g if tbg is None else tbg
        fcf16 = fcf16 - a.embedded_lending.equity_ratio.value * extra["credit_book"][:, -1] * tbg
    elif a.variant == "retail_rollout":
        fcf16 = fcf16 - a.retail_rollout.lease_capital_per_rev.value * rev[:, -1] * g
    d16 = dil[:, -1]
    shares16 = shares[:, -1] * (1 + d16)

    out = dict(
        revenue=rev, growth=growth, organic_growth=g_org + 0 * rev, acquired_growth=g_acq + 0 * rev,
        ebit=ebit, ebit_margin=m + 0 * rev, nopat=nopat, da=da, maint_capex=maint, growth_capex=gcap,
        d_nwc=dnwc, acq_revenue=acq_rev, acquisitions=acq_spend, sbc=sbc, amortisation=amort,
        variant_reinvestment=var_reinv, owner_fcf=owner_fcf, harvest_fcf=harvest_fcf, shares=shares,
        fcf_ps=owner_fcf / shares, ebita=ebit + amort, ebitda=ebit + da,
    )
    out.update(extra)
    out["fcf16"] = fcf16
    out["shares16"] = shares16
    out["terminal_g_ps"] = (1 + g) / (1 + d16) - 1
    return out


TAIL_SCALED = ("revenue", "ebit", "ebita", "ebitda", "nopat", "owner_fcf", "harvest_fcf", "fcf_ps")


def apply_tail(p: dict[str, np.ndarray], year: int, loss: float) -> dict[str, np.ndarray]:
    """Lose `loss` of the business from `year` onward (flows, exit metrics, terminal flow)."""
    k = 1 - loss
    for key in TAIL_SCALED:
        arr = p[key].copy()
        arr[:, year - 1:] *= k
        p[key] = arr
    p["fcf16"] = p["fcf16"] * k
    return p


def metric(p: dict[str, np.ndarray], name: str) -> np.ndarray:
    return p[name]


@dataclass
class Cases:
    """Per-draw outputs (arrays of shape (n,))."""

    value_today: dict[str, np.ndarray]
    exit_ps: dict[str, dict[int, np.ndarray]]
    multiple: dict[str, dict[int, np.ndarray]]
    irr: dict[str, dict[int, np.ndarray]]
    justified: dict[int, np.ndarray]
    current_multiple: np.ndarray
    cashflows: dict[str, dict[int, np.ndarray]]  # per-share flows incl. -price at t0, shape (n, N+1)


def irr_vec(cf: np.ndarray) -> np.ndarray:
    """IRR for each row of cf (shape (n, T+1)); bisection on [-0.95, 3]."""
    t = np.arange(cf.shape[1])
    lo = np.full(cf.shape[0], -0.95)
    hi = np.full(cf.shape[0], 3.0)
    npv = lambda r: (cf / (1 + r[:, None]) ** t).sum(axis=1)  # noqa: E731
    f_lo = npv(lo)
    for _ in range(52):          # interval 3.95 / 2^52 ≈ 9e-16: at double precision (80 steps added nothing)
        mid = (lo + hi) / 2
        f_mid = npv(mid)
        same = np.sign(f_mid) == np.sign(f_lo)
        lo = np.where(same, mid, lo)
        f_lo = np.where(same, f_mid, f_lo)
        hi = np.where(same, hi, mid)
    res = (lo + hi) / 2
    res[np.isclose(res, -0.95, atol=1e-6) | np.isclose(res, 3.0, atol=1e-6)] = np.nan
    return res


DEFAULT_HISTORY_WEIGHT = 0.5      # calibrated in frameworks/calibration.md (v2): weight on the market anchor
FORWARD_ADJ = 0.90                # trailing → forward multiple conversion (Y+1 metric ≈ 10% above trailing)


def market_anchor(a: Assumptions) -> float:
    """Scalar market anchor for reporting/Excel (deterministic base case). Engine computes it per draw."""
    dr = resolve_drivers(a, "base")
    p = project(a, dr)
    met = p[a.exit.metric][0, 0]
    ev = price_reporting(a) * a.market.shares_diluted.value + total_net_debt(a)
    cm = a.market.current_multiple_override.value if a.market.current_multiple_override else (ev / met if met > 0 else 0)
    cs = value_cases(a, dr, p)
    j = float(cs.justified[5][0]) if np.isfinite(cs.justified[5][0]) else 0.0
    hm = (a.history.median_multiple or 0) * FORWARD_ADJ
    rev = p["revenue"][0]
    g = (rev[4] / rev[0]) ** 0.25
    norm = max(p[a.exit.metric][0, 0], p[a.exit.metric][0, 4] / g ** 4)
    cm = ev / norm if norm > 0 else cm
    if 0 < cm < 150:
        return float(min(cm, 2 * j))
    return float((a.history.median_multiple or 0) * FORWARD_ADJ)


def history_weight(a: Assumptions) -> tuple[float, str]:
    """Weight on the company's own historical median multiple in the central exit."""
    h, e = a.history, a.exit
    if e.history_weight is not None:
        return e.history_weight, e.history_weight_reason or "set in assumptions"
    if h.reliable is False:
        return 0.0, "history and current multiple flagged unreliable (distorted EBIT): pure DCF exit"
    if e.economics_deteriorating:
        return DEFAULT_HISTORY_WEIGHT / 2, "evidence of deteriorating economics: half weight on history"
    return DEFAULT_HISTORY_WEIGHT, "convention default (calibration v2)"


def value_cases(a: Assumptions, dr: Drivers, p: dict[str, np.ndarray], mult_shock: np.ndarray | None = None) -> Cases:
    n = p["revenue"].shape[0]
    r = a.wacc.total()
    nd = total_net_debt(a)
    shares = p["shares"]
    fps = p["fcf_ps"]
    shares0 = a.market.shares_diluted.value
    price = price_reporting(a)
    met_name = a.exit.metric
    met = p[met_name]
    mult_shock = np.ones(n) if mult_shock is None else mult_shock

    fps16 = p["fcf16"] / p["shares16"]
    gps = p["terminal_g_ps"]
    if np.any(r <= gps):
        raise ValueError("WACC must exceed terminal per-share growth")
    tv15 = fps16 / (r - gps)

    def strict_value_at(N: int) -> np.ndarray:
        t = np.arange(N + 1, H + 1)
        disc = (1 + r) ** (t - N)
        pv = (fps[:, N:] / disc).sum(axis=1) + tv15 / (1 + r) ** (H - N)
        sh = shares0 if N == 0 else shares[:, N - 1]
        return pv - nd / sh

    v0 = strict_value_at(0)
    mkt_ev = price * shares0 + nd
    if a.market.current_multiple_override is not None:
        cur_mult = np.full(n, a.market.current_multiple_override.value)
    else:
        cur_mult = mkt_ev / met[:, 0]

    exits = {"strict": {}, "central": {}, "upper": {}}
    mults = {"strict": {}, "central": {}, "upper": {}}
    irrs = {"strict": {}, "central": {}, "upper": {}}
    cfs = {"strict": {}, "central": {}, "upper": {}}
    justified = {}
    for N in HORIZONS:
        shN = shares[:, N - 1]
        ndps = nd / shN
        mN1 = met[:, N]  # metric in year N+1 (index N)
        vN = strict_value_at(N)
        ev_ps = vN + ndps
        with np.errstate(divide="ignore", invalid="ignore"):
            jus = np.where(mN1 > 0, ev_ps * shN / mN1, np.nan)
        justified[N] = jus
        # premium fades linearly from full (Y0) to retention at Y10 → Y5 gets the midpoint
        ret10 = a.exit.premium_retention_y10
        retention = 1 - (1 - ret10) * (N / 10)
        w_hist, _ = history_weight(a)
        # market anchor (calibration v2): today's forward multiple (EV / Y1 metric). Backtest: blending the DCF-justified
        # multiple 50/50 with today's multiple was least biased; own-history medians were worse (stale, and lower).
        # Own history is used only as a fallback when today's multiple is not meaningful (negative / >150× / unreliable).
        hm = (a.history.median_multiple or 0) * FORWARD_ADJ
        # guard 1 (trough normalisation): if the Y1 metric is depressed vs the forecast's own Y5 level (e.g. margins in
        # an investment phase), today's multiple overstates what the market pays for normal earnings. Normalise it to
        # mid-cycle by using the metric at max(Y1, Y5 / (1+g)^4) where g = forecast Y1→Y5 revenue CAGR.
        rev = p["revenue"]
        g_rev = (rev[:, 4] / rev[:, 0]) ** 0.25
        norm_met = np.maximum(met[:, 0], met[:, 4] / g_rev ** 4)
        cur_norm = np.where(norm_met > 0, mkt_ev / norm_met, cur_mult)
        # guard 2: cap at 2× justified so a trough-earnings multiple can't dominate the central case.
        cap = 2 * np.where(np.isfinite(jus), jus, 0)
        cm = np.where(np.isfinite(cur_norm) & (cur_norm > 0) & (cur_norm < 150), np.minimum(cur_norm, cap), 0.0)
        mk = np.where(cm > 0, cm, hm)
        anchor = np.where(np.isfinite(jus) & (w_hist > 0) & (mk > 0), (1 - w_hist) * jus + w_hist * mk, jus)
        cen_mult = anchor * (1 + dr.premium * retention) * mult_shock
        cen_exit = np.where(np.isfinite(cen_mult), cen_mult * mN1 / shN - ndps, vN)
        up_exit = np.where(mN1 > 0, cur_mult * mN1 / shN - ndps, vN)
        exits["strict"][N], exits["central"][N], exits["upper"][N] = vN, cen_exit, up_exit
        with np.errstate(divide="ignore", invalid="ignore"):
            mults["strict"][N] = jus
            mults["central"][N] = cen_mult
            mults["upper"][N] = np.where(mN1 > 0, cur_mult, np.nan)
        for case in ("strict", "central", "upper"):
            cf = np.concatenate([np.full((n, 1), -price), fps[:, :N]], axis=1).copy()
            cf[:, N] += exits[case][N]
            cfs[case][N] = cf
            irrs[case][N] = irr_vec(cf)

    def pv_case(case: str, N: int = 5) -> np.ndarray:
        t = np.arange(1, N + 1)
        return (fps[:, :N] / (1 + r) ** t).sum(axis=1) + exits[case][N] / (1 + r) ** N

    value_today = {"strict": v0, "central": pv_case("central"), "upper": pv_case("upper")}
    return Cases(value_today, exits, mults, irrs, justified, cur_mult, cfs)


def to_eur(irr: np.ndarray | float, drift: float) -> np.ndarray | float:
    return (1 + irr) * (1 + drift) - 1
