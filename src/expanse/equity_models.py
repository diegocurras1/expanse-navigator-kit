"""Equity-valuation models for financial companies (2026-12-14, You + Muse note "financial holdings valuation formulas").

For banks, brokers and holding companies, debt / deposits / client balances / holdings are raw material, not financing, so
the operating template (revenue x margin x (1-t) + D&A - capex - ΔNWC at a WACC) does not apply. Two formula families:

EquityModel  (method: bank_distributable | broker_owner_earnings | holdco_de)
    distributable_t = net income_t (after funding cost, credit losses, tax, SBC, corporate interest, preferred dividends)
                      - equity required for growth_t (CET1 x RWA growth / regulatory capital / segment retention)
    value = sum distributable_t / (1+ke)^t + terminal + excess capital today (cash fact) - other claims
            terminal (Gordon on normalised ROE):  book_N x (ROE_T - g) / (ke - g)       when a book-equity path exists
                                                  E_N x (1+g) x (1 - g/ROE_T) / (ke - g) otherwise
            ke = cost of equity (CAPM: rf + beta x (market - rf)); no WACC, no debt in the bridge (funding is operating).
    optional structural discount (holding companies): a stated line applied to the value of the flows (today and at exit).
    residual-income cross-check (bank / broker): book_0 + sum (ROE_t - ke) x book_{t-1} / (1+ke)^t + terminal RI; equals
    the distributable value when the book path is clean-surplus (book_t - book_{t-1} = retained_t).

NavModel     (method: holdco_nav_compounding)
    NAV/share_t grows with the look-through value of each segment (value growth = earnings growth at a constant multiple,
    no re-rating), plus cash distributions received, minus holdco costs, interest on net debt, tax leakage and the dividend
    paid; value today = NAV_0 x (1 - assumed discount); returns = dividends received + exit at NAV_N x (1 - exit discount).
    Long-run return = IRR of holding 30 years with the exit at the central discount.

Both expose the interface of unified.Model (value(pa, pb, wacc) -> dict with value_ps / pv / pv_tv / ev / fcf / disc / W;
flows(r, N, price); implied_irr; attributes price, shares, debt, cash, claims, mult, W1, wacc_detail, tgr, N, base_year,
layout, source), so scenarios 25/50/25, Monte Carlo, 5y / 10y / long-run returns, the buy zone, contrast items and the tables
work unchanged. Case positions: one axis (pa); pb is ignored (earnings and the equity they need move together).
"""
from __future__ import annotations

import numpy as np

CASES = ["Highly Conservative", "Conservative", "Base", "Optimistic", "Highly Optimistic"]
POS = {c: i - 2 for i, c in enumerate(CASES)}
METHOD_LABEL = {
    "bank_distributable": "bank: distributable earnings at the cost of equity (CET1 x RWA growth retained; residual-income check)",
    "broker_owner_earnings": "broker: owner earnings at the cost of equity (regulatory capital growth retained; excess capital as value)",
    "holdco_de": "holding company: distributable earnings by segment at the cost of equity (structural discount as a line)",
    "holdco_nav_compounding": "holding company: NAV compounding (NAV growth + dividends + discount change)",
}


def _v(x):
    return x["value"] if isinstance(x, dict) and "value" in x else x


def _interp_cases(tab: dict, pos) -> np.ndarray:
    """tab: case -> 1D array (N,) or scalar; returns (n, N) or (n,) for fractional positions."""
    keys = [c for c in CASES if c in tab]
    xs = np.array([POS[c] for c in keys], float)
    Y = np.stack([np.atleast_1d(np.asarray(tab[c], float)) for c in keys])
    pos = np.clip(np.atleast_1d(np.asarray(pos, float)), xs[0], xs[-1])
    j = np.clip(np.searchsorted(xs, pos, side="right") - 1, 0, len(xs) - 2)
    w = (pos - xs[j]) / (xs[j + 1] - xs[j])
    out = Y[j] * (1 - w)[:, None] + Y[j + 1] * w[:, None]
    return out[:, 0] if Y.shape[1] == 1 else out


def cost_of_equity(w: dict) -> dict:
    if w.get("value") is not None and w.get("method") == "override":
        return {"wacc": float(w["value"]), "cost_of_equity": float(w["value"]), "method": "override"}
    ke = float(w["rf"]) + float(w["beta"]) * (float(w["market_return"]) - float(w["rf"]))
    return {"wacc": ke, "cost_of_equity": ke, "rf": float(w["rf"]), "beta": float(w["beta"]),
            "market_return": float(w["market_return"]), "e_weight": 1.0, "method": "cost_of_equity"}


class _Base:
    def _facts(self, u: dict):
        fx = u["facts"]
        self.debt = float(_v(fx.get("debt") or 0.0) or 0.0)
        self.cash = float(_v(fx.get("cash") or 0.0) or 0.0)
        self.claims = float(_v(fx.get("other_claims") or 0.0) or 0.0)
        self.shares = float(_v(fx["shares"]))
        self.mult = float(_v(fx.get("reporting_to_price") or 1.0) or 1.0)
        self.price = float(_v(fx["price"]))

    def implied_irr(self, pa=0.0, pb=0.0, price=None, weight_fn=None) -> float:
        price = self.price if price is None else price
        lo, hi = self.tgr + 0.003, 0.6
        f = lambda r: float(self.value(pa, pb, wacc=r)["value_ps"][0]) - price  # noqa: E731
        if f(lo) < 0:
            return float("nan")
        if f(hi) > 0:
            return hi
        for _ in range(70):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if f(mid) > 0 else (lo, mid)
        return (lo + hi) / 2

    def nearest_case(self, pos: float) -> str:
        return min(CASES, key=lambda c: abs(POS[c] - pos))


class EquityModel(_Base):
    """d: {method, horizon, base {year}, cases {case: {earnings[N], retained[N], book[N] (optional), roe_terminal, rows{...}}},
    cost_of_equity (CAPM dict), terminal_growth, structural_discount (optional), sheet {value_ps: None}, flags, calibration}"""

    def __init__(self, d: dict, u: dict, source: str):
        self.d, self.u, self.source = d, u, source
        self.layout = "equity"
        self.method = d["method"]
        self.N = int(d["horizon"])
        self.base_year = int(u["roll_forward"]["base_year"])
        self._facts(u)
        w = {**d["cost_of_equity"], **d.get("_wacc_ov", {})}
        self.wacc_detail = cost_of_equity(w)
        self.W1 = self.wacc_detail["wacc"]
        self.tgr = float(d["terminal_growth"])
        self.sdisc = float(d.get("structural_discount") or 0.0)
        C = d["cases"]
        self.E = {c: np.asarray(C[c]["earnings"], float) for c in CASES}
        self.R = {c: np.asarray(C[c]["retained"], float) for c in CASES}
        self.B = {c: np.asarray(C[c]["book"], float) for c in CASES} if all(C[c].get("book") is not None for c in CASES) else None
        self.roeT = {c: float(C[c]["roe_terminal"]) for c in CASES}
        self.book0 = float(d.get("book_0") or 0.0)
        self.base = float(np.asarray(C["Base"]["earnings"], float)[0])

    def value(self, pa=0.0, pb=0.0, wacc: float | None = None, **_) -> dict:
        ke = self.W1 if wacc is None else wacc
        E = _interp_cases(self.E, pa)
        R = _interp_cases(self.R, pa)
        roeT = _interp_cases({c: np.array([v]) for c, v in self.roeT.items()}, pa)
        roeT = np.atleast_1d(roeT)
        n, N = E.shape
        t = np.arange(1, N + 1)
        fcfe = E - R
        disc = (1 + ke) ** t
        g = self.tgr
        if self.B is not None:
            B = _interp_cases(self.B, pa)
            tv = B[:, -1] * (roeT - g) / (ke - g)
        else:
            B = None
            tv = E[:, -1] * (1 + g) * (1 - g / np.maximum(roeT, 1e-6)) / (ke - g)
        pv = fcfe / disc
        pv_tv = tv / disc[-1]
        flows_value = pv.sum(axis=1) + pv_tv
        ev = flows_value * (1 - self.sdisc)          # "ev" = value of the distributable flows after the structural discount
        eq = ev - self.debt + self.cash - self.claims
        vps = eq / self.shares * self.mult
        out = {"ev": ev, "pv": pv * (1 - self.sdisc), "pv_tv": pv_tv * (1 - self.sdisc), "fcf": fcfe * (1 - self.sdisc),
               "disc": np.broadcast_to(disc, pv.shape), "value_ps": vps, "W": np.full(N, ke), "earnings": E, "retained": R,
               "flows_value_before_discount": flows_value, "roe_terminal": roeT}
        if B is not None:
            out["book"] = B
            B_prev = np.concatenate([np.full((n, 1), self.book0), B[:, :-1]], axis=1)
            roe = E / np.where(B_prev > 0, B_prev, np.nan)
            ri = (roe - ke) * B_prev
            ri_tv = (roeT - ke) * B[:, -1] / (ke - g)
            out["residual_income_value"] = (self.book0 + (ri / disc).sum(axis=1) + ri_tv / disc[-1]) * (1 - self.sdisc)
            out["roe"] = roe
        return out

    def flows(self, r: dict, N: int, price: float) -> np.ndarray:
        evN = (r["ev"] - r["pv"][:, :N].sum(axis=1)) * r["disc"][:, N - 1]
        vN = (evN - self.debt + self.cash - self.claims) / self.shares * self.mult
        fps = r["fcf"][:, :N] / self.shares * self.mult
        cf = np.concatenate([np.full((fps.shape[0], 1), -price), fps], axis=1)
        cf[:, -1] += vN
        return cf

    def rows(self, pos: float) -> dict:
        c = self.nearest_case(pos)
        rows = {k: list(map(float, v)) for k, v in (self.d["cases"][c].get("rows") or {}).items()}
        r = self.value(np.array([float(POS[c])]))
        rows.update(distributable=list(map(float, r["earnings"][0] - r["retained"][0])),
                    discount_factor=list(map(float, 1 / r["disc"][0])), pv=list(map(float, r["pv"][0])))
        return rows


class NavModel(_Base):
    """d: {method, horizon, cases {case: {nav_ps[N], div_ps[N], exit_discount}}, nav_0, value_discount, terminal_growth (unused),
    cost_of_equity (CAPM, for the value-today PV check), sheet {value_ps: None}}"""

    def __init__(self, d: dict, u: dict, source: str):
        self.d, self.u, self.source = d, u, source
        self.layout = "nav"
        self.method = d["method"]
        self.N = int(d["horizon"])
        self.base_year = int(u["roll_forward"]["base_year"])
        self._facts(u)
        w = {**d["cost_of_equity"], **d.get("_wacc_ov", {})}
        self.wacc_detail = cost_of_equity(w)
        self.W1 = self.wacc_detail["wacc"]
        self.tgr = float(d.get("terminal_growth") or 0.02)
        C = d["cases"]
        self.NAV = {c: np.asarray(C[c]["nav_ps"], float) for c in CASES}
        self.DIV = {c: np.asarray(C[c]["div_ps"], float) for c in CASES}
        self.XD = {c: float(C[c]["exit_discount"]) for c in CASES}
        self.nav0 = float(d["nav_0"])
        self.vdisc = float(d["value_discount"])
        self.base = self.nav0
        # these models carry no debt / cash in the per-share bridge: NAV is already net of them
        self.debt = self.cash = self.claims = 0.0

    def _paths(self, pa):
        nav = _interp_cases(self.NAV, pa)
        div = _interp_cases(self.DIV, pa)
        xd = np.atleast_1d(_interp_cases({c: np.array([v]) for c, v in self.XD.items()}, pa))
        return nav, div, xd

    def value(self, pa=0.0, pb=0.0, wacc: float | None = None, **_) -> dict:
        nav, div, xd = self._paths(pa)
        n, N = nav.shape
        t = np.arange(1, N + 1)
        r = self.W1 if wacc is None else wacc
        disc = (1 + r) ** t
        exit_v = nav[:, -1] * (1 - xd)
        pv = div / disc
        pv_tv = exit_v / disc[-1]
        if wacc is None:
            vps = np.full(n, self.nav0 * (1 - self.vdisc))       # NAV method: value = NAV x (1 - assumed discount)
        else:
            vps = pv.sum(axis=1) + pv_tv                            # used by implied_irr: 30-year hold, exit at the discount
        return {"ev": pv.sum(axis=1) + pv_tv, "pv": pv, "pv_tv": pv_tv, "fcf": div, "disc": np.broadcast_to(disc, pv.shape),
                "value_ps": vps, "W": np.full(N, r), "nav_ps": nav, "div_ps": div, "exit_discount": xd}

    def flows(self, r: dict, N: int, price: float) -> np.ndarray:
        nav, div, xd = r["nav_ps"], r["div_ps"], r["exit_discount"]
        cf = np.concatenate([np.full((nav.shape[0], 1), -price), div[:, :N]], axis=1)
        cf[:, -1] += nav[:, N - 1] * (1 - xd)
        return cf

    def rows(self, pos: float) -> dict:
        c = self.nearest_case(pos)
        rows = {k: list(map(float, v)) for k, v in (self.d["cases"][c].get("rows") or {}).items()}
        rows.update(nav_ps=list(map(float, self.NAV[c])), dividend_ps=list(map(float, self.DIV[c])))
        return rows
