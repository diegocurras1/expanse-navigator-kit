"""Unified DCF: your model structures (standard / serial) with current facts, rolled forward, scenario-weighted,
contrasted with the Expanse engine, and blended main/cross-check for serial acquirers.

    uv run expanse unified-init EXMP        # writes companies/EXMP/unified.yaml (facts pre-filled, base year TODO)
    uv run expanse unified EXMP [--dry]     # runs -> companies/EXMP/runs/<date>_unified/{results.json,report.md,model.xlsx}

Inputs (companies/<T>/unified.yaml):
  facts           price, shares, debt, cash, other_claims, reporting->price FX  (latest filings / price snapshot)
  roll_forward    base_year and the base-year fact (2026E revenue for standard, 2026E EBIT(A) for serial)
  overrides       changes to your judgement inputs that WERE APPLIED (each with source + reason + ruling)
  contrast        evidence-based disagreements, NOT applied; the engine reports the value/return impact of each
Judgement inputs (growth / margin / RR / ROIC cases, beta, rf, market return, cost of debt, tax, TGR, capex/D&A/NWC
paths) come from your sheet (companies/<T>/sheet_dcf.yaml) unless overridden.

Returns:
  upside              value per share today / price − 1
  irr_long_run        flat discount rate at which the model's value = today's price (long-run implied return)
  cagr_5y / 10y       IRR of: −price, FCF per share years 1..N, value per share at N (model value rolled forward at
                      the model's own discount rate). If price = value the N-year return equals the WACC.
Scenarios: Conservative / Base / Optimistic at 25/50/25 (growth and margin, or RR and ROIC, moving together), centred on the
case the sheet SELECTS (the user 2026-12-22, rule (b); the end case takes the weight beyond the edge; a re-anchored Base path is
its own centre);
Highly cases are tails used by the Monte Carlo (case position ~ N(0, 0.707) per axis, axes correlated 0.5).
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import math
from pathlib import Path

import numpy as np
import yaml

from . import sheet_models as M
from .dcf import irr_vec, to_eur
from .io import company_dir, load_yaml
from .io import root as root_dir

CASES = M.CASES
POS = {c: i - 2 for i, c in enumerate(CASES)}          # HC −2 … HO +2
SCEN = {"Conservative": 0.25, "Base": 0.50, "Optimistic": 0.25}
HORIZONS = (5, 10)
HURDLE = 0.15
def _serial_default() -> set:
    from .settings import get
    return set(get()["serial_main"] or [])


# ------------------------------------------------------------------ helpers

def _v(x):
    return x["value"] if isinstance(x, dict) else x


def _f(x):
    x = float(x)
    return None if math.isnan(x) or math.isinf(x) else x


def roll(arr: np.ndarray, k: int) -> np.ndarray:
    """Shift a per-year path k years earlier (calendar-consistent roll-forward); hold the last value."""
    if k <= 0:
        return np.asarray(arr, float)
    a = np.asarray(arr, float)
    return np.concatenate([a[k:], np.repeat(a[-1:], k)])


def load_unified(t: str) -> dict:
    u = load_yaml(company_dir(t) / "unified.yaml")
    return _drop_withdrawn(u)


def _drop_withdrawn(u: dict) -> dict:
    """Items marked `withdrawn:` stay as comparisons (measured, shown) but are never proposals."""
    for c in (u or {}).get("contrast") or []:
        if c.get("withdrawn"):
            c["proposed"] = False
    return u


def load_sheet(t: str) -> dict:
    p = company_dir(t) / "sheet_dcf.yaml"
    if not p.exists():
        raise FileNotFoundError(f"{p} missing: run `uv run expanse gsheet {t}`")
    return load_yaml(p)


def load_standard_expanse(t: str, fname: str = "standard_expanse.yaml") -> dict:
    """Standard-structure inputs built by Expanse (companies/<T>/standard_expanse.yaml), same schema as a parsed
    standard tab: growth_cases (periods + 5 cases), margin_y1, margin_cases (year-N target), paths (tax, capex_pct,
    da_pct, nwc_pct per year), terminal_growth, wacc (your CAPM inputs), base {year, revenue}. Used where the user has
    no tab. Missing per-year paths can be given as scalars and are broadcast."""
    p = company_dir(t) / fname
    if not p.exists():
        raise FileNotFoundError(f"{p} missing (build it per frameworks/dcf.md §0, 'no tab' rule)")
    d = load_yaml(p)
    N = d.setdefault("horizon", 30)
    d.setdefault("layout", "standard")
    d.setdefault("tab", f"expanse-built standard ({fname})")
    d.setdefault("selected", {"growth": "Base", "margin": "Base"})
    d.setdefault("first_year", int(d["base"]["year"]) + 1)
    pa = d.setdefault("paths", {})
    for k in ("tax", "capex_pct", "da_pct", "nwc_pct", "growth_delta", "margin_delta"):
        v = pa.get(k, 0.0)
        if not isinstance(v, list):
            pa[k] = [float(v)] * N
    d.setdefault("sheet", {"value_ps": None})
    d.setdefault("balance", {})
    d.setdefault("flags", [])
    d.setdefault("history", {})
    return d


def load_broker(t: str, broker_ovs: list | None = None) -> dict:
    """Broker model (src/expanse/broker.py) rendered in the standard structure. WACC, balance and terminal growth come
    from standard_expanse.yaml (same CAPM and capital basis); the operating forecast comes from broker.yaml."""
    from . import broker as BK
    se = load_standard_expanse(t)
    b = BK.apply_broker_overrides(BK.load(t), broker_ovs or [])
    d = BK.to_standard(t, b, int(load_unified(t)["roll_forward"]["base_year"]), se["wacc"], se["balance"],
                       float(b["params"].get("terminal_growth", se["terminal_growth"]) if not isinstance(b["params"].get("terminal_growth"), dict)
                             else b["params"]["terminal_growth"]["value"]))
    d["base"]["year"] = int(load_unified(t)["roll_forward"]["base_year"])
    return d


SECTOR_MODELS = {"broker": "broker", "bank": "bank", "holdco": "holdco"}   # main_source -> module (src/expanse/<module>.py)
SECTOR_LABEL = {"broker": "broker model", "bank": "digital-bank model", "holdco": "holding-company model"}


def load_sector(t: str, source: str, ovs: list | None = None) -> dict:
    """Sector model (bank / holdco) rendered in the standard structure. WACC, balance and terminal growth come from
    standard_expanse.yaml (same CAPM and capital basis); the operating forecast comes from <source>.yaml."""
    import importlib
    M_ = importlib.import_module(f".{SECTOR_MODELS[source]}", __package__)
    se = load_standard_expanse(t)
    b = M_.apply_overrides(M_.load(t), ovs or [])
    tg = (b.get("params") or {}).get("terminal_growth", se["terminal_growth"])
    by = int(load_unified(t)["roll_forward"]["base_year"])
    d = M_.to_standard(t, b, by, se["wacc"], se["balance"], float(tg["value"] if isinstance(tg, dict) else tg))
    d["base"]["year"] = by
    return d


def load_equity_input(t: str, source: str, ovs: list | None, u: dict) -> dict:
    """Equity-valuation inputs (bank / broker / holdco) for the EquityModel / NavModel (src/expanse/equity_models.py).
    The sector module projects the business; its build_equity() produces the distributable-earnings or NAV paths per case.
    Cost of equity = CAPM from standard_expanse.yaml (rf, beta, market return) unless <source>.yaml valuation.cost_of_equity
    overrides it."""
    import importlib
    M_ = importlib.import_module(f".{SECTOR_MODELS[source]}", __package__)
    se = load_standard_expanse(t)
    b = (M_.apply_broker_overrides if source == "broker" else M_.apply_overrides)(M_.load(t), ovs or [])
    d = M_.build_equity(t, b, u, se)
    d.setdefault("tab", source)
    return d


def apply_equity_overrides(d: dict, ovs: list[dict]) -> dict:
    """wacc.<rf|beta|market_return|value> (cost of equity), terminal_growth, structural_discount, value_discount."""
    d = copy.deepcopy(d)
    for o in ovs or []:
        k, val = o["key"], o.get("value")
        if k.startswith("wacc."):
            key = k.split(".", 1)[1]
            d.setdefault("_wacc_ov", {})[key] = val
            if key == "value":
                d["_wacc_ov"]["method"] = "override"
        elif k in ("terminal_growth", "structural_discount", "value_discount"):
            d[k] = val
        else:
            raise KeyError(f"unknown override key {k} for an equity model (use bank.* / broker.* / holdco.* for drivers)")
    return d


def load_main_input(t: str, layout: str, source: str, broker_ovs: list | None = None) -> dict:
    if source == "broker":
        return load_broker(t, broker_ovs)
    if source in ("bank", "holdco"):
        return load_sector(t, source, broker_ovs)
    if source == "user":
        return load_sheet(t)[layout]
    return load_serial_expanse(t) if layout == "serial" else load_standard_expanse(t)


def load_sheet_optional(t: str) -> dict:
    try:
        return load_sheet(t)
    except FileNotFoundError:
        return {}


def load_serial_expanse(t: str) -> dict:
    """Serial-acquirer inputs built by Expanse from filings (companies/<T>/serial_expanse.yaml), same schema as a
    parsed serial tab. Used where the user has no serial tab (e.g. names without a user tab)."""
    p = company_dir(t) / "serial_expanse.yaml"
    if not p.exists():
        raise FileNotFoundError(f"{p} missing (build it per .opencode/skills/serial-acquirer/SKILL.md)")
    d = load_yaml(p)
    N = d.get("horizon", 40)
    d.setdefault("layout", "serial")
    d.setdefault("tab", "expanse-built serial (serial_expanse.yaml)")
    d.setdefault("selected", {"rr": "Base", "roic": "Base"})
    p_ = d.setdefault("paths", {})
    if "wacc_rel" not in p_:
        dec = d.get("wacc", {}).get("decay", 0.995)
        p_["wacc_rel"] = [1.0 if i < 5 else dec ** (i - 4) for i in range(N)]
    p_.setdefault("nopat_factor", [1.0] * N)
    p_.setdefault("g_organic", [0.0] * N)
    if "rr" not in p_:
        rr, ro = M.serial_case_paths(d, "Base", "Base")
        p_["rr"], p_["roic"] = rr.tolist(), ro.tolist()
    d.setdefault("sheet", {"value_ps": None})
    d.setdefault("flags", [])
    b = d.setdefault("base", {})
    if "nopat" not in b and "ebit" in b:
        b["nopat"] = b["ebit"] * (1 - b.get("tax", 0.21))
    return d


# ------------------------------------------------------------------ overrides

def apply_overrides(d: dict, ovs: list[dict]) -> dict:
    """Return a copy of a parsed sheet with overrides applied. Override keys:
      wacc.<rf|beta|market_return|cost_of_debt|tax>   value
      wacc.value                                      direct WACC (skips CAPM rebuild)
      terminal_growth                                 value
      case.<growth_cases|margin_cases|rr_cases|roic_cases>.<Case>   list (sheet periods) or scalar (margin)
      shift.<growth|margin|rr|roic>                   additive shift to every case, list per sheet period or scalar
      zero_deltas                                     true: drop hard-coded growth/margin deltas
      excess_end / wacc_flat                          serial structural options
    """
    d = copy.deepcopy(d)
    d.setdefault("_opts", {})
    orig_mc = None
    if d.get("margin_paths"):
        orig_mc = {c: float(v[-1]) for c, v in d["margin_paths"].items()}      # targets = path ends (cases with a path)
        d["margin_cases"] = {**(d.get("margin_cases") or {}), **orig_mc}
    for o in ovs or []:
        k, val = o["key"], o.get("value")
        if k.startswith("wacc."):
            d.setdefault("_wacc_ov", {})[k.split(".", 1)[1]] = val
        elif k == "terminal_growth":
            d["terminal_growth"] = val
        elif k.startswith("case."):
            _, table, case = k.split(".", 2)
            if table == "margin_cases":
                d["margin_cases"][case] = val
            else:
                d[table][case] = list(val)
            # an explicitly set case is absolute: later path_base re-anchoring must not shift it again
            d.setdefault("_fixed_cases", set()).add((table, case))
        elif k.startswith("stress."):
            # stress.<growth|margin|organic> = {add: x, ramp: n[, years: k]}: shock on the ROLLED per-year paths of every
            # case, phased in linearly over years 1..n (full from year n on); permanent, or with years: k only in years
            # 1..k = a one-off LEVEL loss (e.g. revenue lost to an export rule, /event 2026-12-21). Applied in Model() after all path
            # overrides, so it also hits explicit growth/margin paths (engine-built cross-checks). organic = the serial
            # structure's organic growth of the acquired base. Stress scenarios only (2026-12-17, AI disruption).
            what = k.split(".", 1)[1]
            if what not in ("growth", "margin", "organic", "rr", "roic"):
                raise KeyError(f"unknown stress key {k}")
            # shocks on the same channel ADD (a CIO proposal's stress.growth + a portfolio stress scenario, 2026-12-22)
            d.setdefault("_stress", []).append((what, val if isinstance(val, dict) else {"add": float(val), "ramp": 1}))
        elif k.startswith("shift."):
            what = k.split(".", 1)[1]
            table = {"growth": "growth_cases", "margin": "margin_cases", "rr": "rr_cases", "roic": "roic_cases"}[what]
            for c in CASES:
                if c not in d[table] or (table, c) in d.get("_fixed_cases", set()):
                    continue     # an absolute case (case.<table>.<Case>) is never shifted, whatever the order
                if table == "margin_cases":
                    d[table][c] = d[table][c] + float(val)
                else:
                    sv = val if isinstance(val, list) else [val] * len(d[table][c])
                    d[table][c] = [x + s for x, s in zip(d[table][c], sv)]
            if what == "margin" and "margin_y1" in d and o.get("include_y1"):
                d["margin_y1"] += float(val)
        elif k == "zero_deltas":
            if val:
                n = d["horizon"]
                d["paths"]["growth_delta"] = [0.0] * n
                d["paths"]["margin_delta"] = [0.0] * n
        elif k in ("excess_end", "wacc_flat"):
            d["_opts"][k] = val
        elif k.startswith("path."):
            _, what, case = k.split(".", 2)
            d.setdefault("_path_ov", {})[(what, case)] = val
        elif k.startswith("path_base."):
            d.setdefault("_pathbase_ov", {})[k.split(".", 1)[1]] = val
        elif k.startswith("path_tail."):
            # path_tail.<what> = {year: value|null}: like path_base but ONLY from the first anchor year on (earlier years
            # untouched; path_base holds the first anchor flat backwards). null = the current Base value in that year.
            d.setdefault("_pathtail_ov", {})[k.split(".", 1)[1]] = val
        elif k == "cross_weight":
            d["_cross_weight"] = float(val)     # read in build_models: weight of the cross-check model (CIO contrast)
        elif k == "lease_per_drev":
            # retail roll-outs under IFRS 16: new-store lease capital per unit of revenue growth (cash-flow charge
            # lease_per_drev x Δrevenue each year; leases already signed stay in debt)
            d["_lease_per_drev"] = float(val)
        elif k == "lease_new_stores":
            # retail roll-outs under IFRS 16, store-based: lease capital only for revenue from NEW stores.
            # val = {per_store_revenue: lease liability per unit of a new store's revenue, sss: {year: same-store growth}}
            # store growth = (1 + revenue growth) / (1 + SSS) − 1 (floored at 0); charge = per_store_revenue x revenue
            # added by new stores. Same-store growth needs no new lease. Leases already signed stay in debt.
            d["_lease_new_stores"] = val
        elif k.startswith("setpath."):
            # setpath.<tax|capex_pct|da_pct|nwc_pct> = {year: value}: anchors in UNIFIED years (year 1 = base_year + 1),
            # linear between anchors, flat after the last, untouched before the first; replaces that path for every case
            d.setdefault("_setpath_ov", {})[k.split(".", 1)[1]] = val
        elif k == "capex_follows_growth":
            # {from: year, ref_growth: {year: g}} (standard model): from that year, each case's net investment
            # (capex - D&A) = the capex path's net investment x (case growth / ref growth). ref_growth = the growth
            # the capex path was sized for (here your Base). Years before 'from' keep the path. Per case, so a
            # slower case also needs less capex (2026-12-16, ACME CIO view).
            d["_capex_follow"] = val
        elif k.startswith("scale."):
            # scale.<tax|capex_pct|da_pct|nwc_pct> multiplies that standard-model path
            name = k.split(".", 1)[1]
            d["paths"][name] = [x * float(val) for x in d["paths"][name]]
        else:
            raise KeyError(f"unknown override key {k}")
    # one margin definition (fix 2026-12-22, EXMP): when explicit margin_paths exist, margin_cases (the year-N targets) are
    # derived from them, and a change to a target (shift.margin / case.margin_cases) moves that case's path by the same
    # amount, ramped linearly from 0 in year 1 to the full change at the target year (the linear rule's shape).
    mp = d.get("margin_paths")
    if mp and orig_mc is not None:
        for c, path in list(mp.items()):
            new_t, old_t = (d.get("margin_cases") or {}).get(c), orig_mc.get(c)
            if new_t is None or old_t is None or abs(float(new_t) - float(old_t)) < 1e-12:
                continue
            n = len(path)
            ramp = np.arange(n) / max(n - 1, 1)
            mp[c] = list(np.asarray(path, float) + (float(new_t) - float(old_t)) * ramp)
    if mp:
        d["margin_cases"] = {**(d.get("margin_cases") or {}), **{c: float(v[-1]) for c, v in mp.items()}}
    return d


# ------------------------------------------------------------------ model builder

class Model:
    """One structure (standard or serial) for one company, rolled forward with current facts.
    case_paths(pos_a, pos_b) -> spec; pos in [−2, 2] interpolates between the 5 cases (fractional allowed)."""

    def __init__(self, d: dict, u: dict, source: str = "user"):
        self.d, self.u, self.layout, self.source = d, u, d["layout"], source
        rf = u["roll_forward"]
        self.base_year = int(rf["base_year"])
        self.k = self.base_year - int(d["base"]["year"])
        self.N = d["horizon"]
        fx = u["facts"]
        self.debt = _v(fx["debt"])
        self.cash = _v(fx["cash"])
        self.claims = _v(fx.get("other_claims") or 0.0) or 0.0
        self.shares = _v(fx["shares"])
        self.mult = _v(fx["reporting_to_price"])
        self.price = _v(fx["price"])
        self.wacc_detail = self._wacc()
        self.W1 = self.wacc_detail["wacc"]
        if self.layout == "standard":
            self.base = _v(rf["base_revenue"])
            # fact: starting margin = latest reported margin on the sheet's own definition (the user 2026-12-08). Replaces the
            # sheet's first-year margin; the year-N targets and the case spread are kept (linear path rebuilt).
            m1 = rf.get("margin_y1")
            if m1 is not None and source == "user" and "margin_y1" in d and not d.get("margin_paths"):
                d = {**d, "margin_y1": float(_v(m1))}
                self.d = d
            self.tables = {}
            for c in CASES:
                if c in d["growth_cases"]:
                    g, m = M.std_case_paths(d, c)
                    self.tables[c] = (roll(g, self.k), roll(m, self.k))
            p = d["paths"]
            self.tax = roll(p["tax"], self.k)
            self.capex = roll(p["capex_pct"], self.k)
            self.da = roll(p["da_pct"], self.k)
            self.nwc = roll(p["nwc_pct"], self.k)
            # per-case required-capital / ΔNWC path (broker model): interpolated on the growth axis like the cases
            self.nwc_tab = ({c: roll(np.asarray(v, float), self.k) for c, v in d["nwc_paths"].items()}
                            if d.get("nwc_paths") else None)
            for name, anchors in (d.get("_setpath_ov") or {}).items():
                ys = sorted(int(y) for y in anchors)
                vals = [float(anchors[y] if y in anchors else anchors[str(y)]) for y in ys]
                attr = {"tax": "tax", "capex_pct": "capex", "da_pct": "da", "nwc_pct": "nwc"}[name]
                yrs = np.arange(1, self.N + 1)
                new = np.interp(yrs, ys, vals)
                if ys[0] > 1:   # years before the first anchor keep the existing path (2026-12-16: np.interp held the
                    cur = np.broadcast_to(np.asarray(getattr(self, attr), float), (self.N,))   # first anchor backwards)
                    new = np.where(yrs < ys[0], cur, new)
                setattr(self, attr, new)
                if attr == "nwc":
                    self.nwc_tab = None
        else:
            tax = rf.get("tax", d["base"]["tax"])
            self.base = _v(rf["base_ebit"]) * (1 - _v(tax))
            self.tables = {}
            for c in CASES:
                if c in d["rr_cases"] and c in d["roic_cases"]:
                    rr, ro = M.serial_case_paths(d, c, c)
                    self.tables[c] = (roll(rr, self.k), roll(ro, self.k))
            self.rr_tab = {c: roll(M.serial_case_paths(d, c, "Base")[0], self.k) for c in CASES if c in d["rr_cases"]}
            self.ro_tab = {c: roll(M.serial_case_paths(d, "Base", c)[1], self.k) for c in CASES if c in d["roic_cases"]}
            self.factor = roll(np.asarray(d["paths"]["nopat_factor"], float), self.k)
            go = np.asarray(d["paths"].get("g_organic") or [0] * self.N, float)
            self.g_org = roll(go, self.k)
            # your WACC path relative to year 1 (flat 5 years, then ×0.995/yr). Not rolled: it is a maturity
            # path measured from the valuation date.
            self.wrel = np.asarray(d["paths"]["wacc_rel"], float)
        self.tgr = d["terminal_growth"]
        self.opts = d.get("_opts", {})
        # path.<growth|margin|rr|roic>.<Case|all> = {year: value}: anchors in UNIFIED years (year 1 = base_year + 1),
        # linearly interpolated, held flat after the last anchor; replaces that case's rolled path.
        for (what, case), anchors in (d.get("_path_ov") or {}).items():
            path = self._anchor_path(anchors)
            if self.layout == "standard":
                cases = [c for c in CASES if c in self.tables] if case == "all" else [case]
                for c in cases:
                    g, m = self.tables[c]
                    self.tables[c] = (path, m) if what == "growth" else (g, path)
            else:
                tab = self.rr_tab if what == "rr" else self.ro_tab
                for c in ([c for c in CASES if c in tab] if case == "all" else [case]):
                    tab[c] = path
        # path_base.<what> = {year: value}: re-anchor the BASE path to these values and shift every case by the same
        # per-year difference (keeps your case spread).
        for what, anchors in (d.get("_pathbase_ov") or {}).items():
            path = self._anchor_path(anchors)
            fixed = d.get("_fixed_cases") or set()
            if self.layout == "standard":
                i = 0 if what == "growth" else 1
                delta = path - self.tables["Base"][i]
                tbl = "growth_cases" if i == 0 else "margin_cases"
                for c in list(self.tables):
                    if (tbl, c) in fixed:
                        continue
                    g, m = self.tables[c]
                    self.tables[c] = (g + delta, m) if i == 0 else (g, m + delta)
            else:
                tab = self.rr_tab if what == "rr" else self.ro_tab
                delta = path - tab["Base"]
                tbl = "rr_cases" if what == "rr" else "roic_cases"
                for c in list(tab):
                    if (tbl, c) not in fixed:
                        tab[c] = tab[c] + delta
        # path_tail.<growth|margin|rr|roic> = {year: value|null}: from the first anchor year on, EVERY case is re-anchored
        # (null = that case's own value in that year, e.g. {20: null, 30: 0.025} = each case fades linearly from its own
        # year-20 value to 2.5% in year 30, flat after). Years before the first anchor are untouched; the result is capped at
        # the existing path (a fade never raises a case already below it).
        for what, anchors in (d.get("_pathtail_ov") or {}).items():
            if self.layout == "standard":
                i = 0 if what == "growth" else 1
                cases = list(self.tables)
            else:
                tab = self.rr_tab if what == "rr" else self.ro_tab
                cases = list(tab)
            y0 = min(int(y) for y in anchors)
            for c in cases:
                p = self.tables[c][i] if self.layout == "standard" else tab[c]
                a = {int(y): (float(p[int(y) - 1]) if v is None else float(v)) for y, v in anchors.items()}
                new = np.concatenate([p[: y0 - 1], np.minimum(p, self._anchor_path(a))[y0 - 1:]])   # a fade never raises
                if self.layout == "standard":
                    g, m = self.tables[c]
                    self.tables[c] = (new, m) if i == 0 else (g, new)
                else:
                    tab[c] = new
        # stress.<growth|margin|organic> (stress scenarios only): permanent shock phased in over `ramp` years
        st_ = d.get("_stress") or []
        for what, s in (st_.items() if isinstance(st_, dict) else st_):
            n = max(int(s.get("ramp", 1)), 1)
            # years: the shock applies only in years 1..years (a one-off LEVEL loss, /event 2026-12-21); default = permanent
            yrs_ = int(s["years"]) if s.get("years") else None
            sh_ = lambda L: float(s["add"]) * np.minimum(np.arange(1, L + 1) / n, 1.0) * \
                (np.arange(1, L + 1) <= yrs_ if yrs_ else 1.0)  # noqa: E731
            if self.layout == "standard" and what in ("growth", "margin"):
                i = 0 if what == "growth" else 1
                for c in list(self.tables):
                    g, m = self.tables[c]
                    self.tables[c] = (g + sh_(len(g)), m) if i == 0 else (g, m + sh_(len(m)))
            elif self.layout == "serial" and what == "organic":
                self.g_org = self.g_org + sh_(len(self.g_org))
            elif self.layout == "serial" and what in ("rr", "roic"):
                # stressed blend (2026-12-22): applied after path overrides so a re-anchored CIO path keeps the shock
                tab = self.rr_tab if what == "rr" else self.ro_tab
                for c in list(tab):
                    tab[c] = tab[c] + sh_(len(tab[c]))
            # other combinations: not this structure's channel (the caller maps the shock per structure)

    def capex_for(self, A: np.ndarray) -> np.ndarray:
        """Capex % of revenue for growth paths A (n, N): the capex path, or (capex_follows_growth) D&A + net
        investment scaled by case growth / reference growth from the chosen year on."""
        cf = self.d.get("_capex_follow")
        if not cf:
            return self.capex
        ref = np.asarray([float(x) for x in cf["ref_growth"]], float) if isinstance(cf["ref_growth"], list) \
            else self._anchor_path(cf["ref_growth"])
        yrs = np.arange(1, self.N + 1)
        ratio = np.where(ref > 0, A / np.where(ref > 0, ref, 1.0), 1.0)
        follow = self.da + (self.capex - self.da) * ratio
        return np.where(yrs >= int(cf["from"]), follow, self.capex)

    def _anchor_path(self, anchors: dict) -> np.ndarray:
        ys = sorted(int(y) for y in anchors)
        vals = [float(anchors[y] if y in anchors else anchors[str(y)]) for y in ys]
        return np.interp(np.arange(1, self.N + 1), ys, vals)

    # WACC = your CAPM with current market value of equity and debt
    def _wacc(self) -> dict:
        w = dict(self.d["wacc"])
        w.update(self.d.get("_wacc_ov", {}))
        if "value" in self.d.get("_wacc_ov", {}):
            return {"wacc": self.d["_wacc_ov"]["value"], "method": "override"}
        E = self.price / self.mult * self.shares     # reporting ccy
        D = self.debt
        ke = w["rf"] + w["beta"] * (w["market_return"] - w["rf"])
        kd = w.get("cost_of_debt") or 0.0
        t = w.get("tax") or 0.0
        wacc = E / (D + E) * ke + D / (D + E) * kd * (1 - t)
        return {"wacc": wacc, "cost_of_equity": ke, "e_weight": E / (D + E), "equity_mv": E, "debt": D,
                "rf": w["rf"], "beta": w["beta"], "market_return": w["market_return"], "cost_of_debt": kd, "tax": t,
                "sheet_wacc": self.d["wacc"].get("value")}

    @staticmethod
    def _interp(tab: dict, pos: np.ndarray, idx: int) -> np.ndarray:
        """tab: case -> tuple of paths; returns paths for fractional positions, shape (n, N)."""
        keys = [c for c in CASES if c in tab]
        xs = np.array([POS[c] for c in keys], float)
        Y = np.stack([tab[c][idx] if isinstance(tab[c], tuple) else tab[c] for c in keys])  # (5, N)
        pos = np.clip(np.atleast_1d(pos).astype(float), xs[0], xs[-1])
        j = np.clip(np.searchsorted(xs, pos, side="right") - 1, 0, len(xs) - 2)
        w = (pos - xs[j]) / (xs[j + 1] - xs[j])
        return Y[j] * (1 - w)[:, None] + Y[j + 1] * w[:, None]

    def nwc_at(self, pa) -> np.ndarray:
        """ΔNWC / required-capital path (% of revenue) for growth-axis positions pa, shape (n, N)."""
        if getattr(self, "nwc_tab", None) is None:
            return np.broadcast_to(self.nwc, (len(np.atleast_1d(pa)), len(self.nwc)))
        return self._interp({c: (v,) for c, v in self.nwc_tab.items()}, pa, 0)

    def paths(self, pa, pb):
        # case-selection rule (the user 2026-12-22, rule (b)): positions are relative to the case the sheet SELECTS, so
        # 25/50/25 is centred on it; beyond the edge the end case takes the weight (clipped in _interp). Base-selected
        # sheets have offset 0 (no change). The CIO view keeps offset 0 when its proposals re-anchor the growth path.
        off = getattr(self, "sel_offset", (0.0, 0.0))
        pa = np.atleast_1d(np.asarray(pa, float)) + off[0]
        pb = np.atleast_1d(np.asarray(pb, float)) + off[1]
        if self.layout == "standard":
            return self._interp(self.tables, pa, 0), self._interp(self.tables, pb, 1)
        rr = self._interp({c: (v,) for c, v in self.rr_tab.items()}, pa, 0)
        ro = self._interp({c: (v,) for c, v in self.ro_tab.items()}, pb, 0)
        return rr, ro

    def value(self, pa=0.0, pb=0.0, wacc: float | None = None, excess_end=None, wacc_flat=None) -> dict:
        """Vectorised valuation; pa/pb arrays of case positions. Returns dict of arrays (n,) / (n, N)."""
        A, B = self.paths(pa, pb)
        n, N = A.shape
        t = np.arange(1, N + 1)
        W1 = self.W1 if wacc is None else wacc
        if self.layout == "standard":
            rev = self.base * np.cumprod(1 + A, axis=1)
            nopat = rev * B * (1 - self.tax)
            nwc = self.nwc_at(pa)
            fcf = nopat + rev * self.da - rev * self.capex_for(A) - rev * nwc
            lns = self.d.get("_lease_new_stores")
            if lns:
                sss = self._anchor_path(lns["sss"])
                prev = np.concatenate([np.full((rev.shape[0], 1), self.base), rev[:, :-1]], axis=1)
                sg = np.maximum((1 + A) / (1 + sss) - 1, 0.0)
                fcf = fcf - float(lns["per_store_revenue"]) * prev * (1 + sss) * sg
            lpd = self.d.get("_lease_per_drev")
            if lpd:
                drev = np.diff(np.concatenate([np.full((rev.shape[0], 1), self.base), rev], axis=1), axis=1)
                fcf = fcf - lpd * drev
            W = np.full(N, W1)
            disc = (1 + W1) ** t
            tv = fcf[:, -1] * (1 + self.tgr) / (W1 - self.tgr)
            pv_tv = tv / disc[-1]
            extra = {"revenue": rev, "nopat": nopat, "ebit": rev * B}
        else:
            ee = self.opts.get("excess_end") if excess_end is None else excess_end
            flat = self.opts.get("wacc_flat") if wacc_flat is None else wacc_flat
            W = np.full(N, W1) if (flat or wacc is not None) else W1 * self.wrel
            ro = B.copy()
            if ee:
                ro[:, ee - 1:] = W[ee - 1:]
            g = A * ro
            nopat = self.base * np.cumprod((1 + g + self.g_org) * self.factor, axis=1)
            fcf = nopat * (1 - A)
            disc = (1 + W) ** t
            tv = fcf[:, -1] * (1 + self.tgr) / (W[-1] - self.tgr)
            pv_tv = tv / (1 + (W1 if (flat or wacc is not None) else W1)) ** N
            extra = {"nopat": nopat, "reinvestment": nopat * A, "growth": g}
        pv = fcf / disc
        ev = pv.sum(axis=1) + pv_tv
        eq = ev - self.debt + self.cash - self.claims
        vps = eq / self.shares * self.mult
        return {"ev": ev, "pv": pv, "pv_tv": pv_tv, "fcf": fcf, "disc": np.broadcast_to(disc, pv.shape),
                "value_ps": vps, "W": W, **extra}

    def flows(self, r: dict, N: int, price: float) -> np.ndarray:
        """Per-share flows (n, N+1): −price, FCF/share 1..N, + value/share at N."""
        evN = (r["ev"] - r["pv"][:, :N].sum(axis=1)) * r["disc"][:, N - 1]
        vN = (evN - self.debt + self.cash - self.claims) / self.shares * self.mult
        fps = r["fcf"][:, :N] / self.shares * self.mult
        n = fps.shape[0]
        cf = np.concatenate([np.full((n, 1), -price), fps], axis=1)
        cf[:, -1] += vN
        return cf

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


# ------------------------------------------------------------------ Expanse-built standard model (cross-check)

def standard_from_engine(t: str, sheet_like: dict, N: int = 30) -> dict:
    """your standard structure filled with the Expanse engine's operating drivers (assumptions.yaml):
    growth = organic + acquired; margin = EBITA margin when amortisation is modelled (D&A ex-amortisation),
    capex = maintenance + growth capex + acquisition spend; ΔNWC; cash tax. Years 1..15 from the engine's anchors,
    16..N fade growth linearly to your terminal growth and hold the rest. Discount rate, TGR and balance sheet
    are the unified ones, so the cross-check differs only in the operating forecast.
    Cases: Base = engine base scenario; Conservative / Optimistic = engine bear / bull; Highly cases extrapolate
    the bear/bull spread by 1.5x."""
    from .dcf import project, resolve_drivers
    from .io import load_assumptions

    a = load_assumptions(t)
    tg = sheet_like["terminal_growth"]
    paths = {}
    smap = {"Conservative": "bear", "Base": "base", "Optimistic": "bull"}
    for case, sc in smap.items():
        if sc not in a.scenarios:
            sc = "base"
        dr = resolve_drivers(a, sc)
        p = project(a, dr)
        g15 = np.asarray(dr.organic_growth + dr.acquired_growth, float)
        share_acq = float(np.asarray(dr.acquired_growth, float)[-1] / max(g15[-1], 1e-9))
        m15 = np.asarray(dr.ebit_margin, float)            # EBIT after amortisation (engine convention)
        da15 = np.asarray(dr.da, float)                     # D&A incl. amortisation
        acq15 = p["acquisitions"][0] / p["revenue"][0]
        capex15 = np.asarray(dr.maint_capex + dr.growth_capex, float) + acq15
        nwc15 = np.asarray(dr.nwc, float) * g15 / (1 + g15)
        tax15 = np.asarray(dr.tax, float)
        g_tail = g15[-1] + (tg - g15[-1]) * np.arange(1, N - 14) / (N - 15)
        g = np.concatenate([g15, g_tail])
        cap_tail = (np.asarray(dr.maint_capex + dr.growth_capex, float)[-1]
                    + share_acq * g_tail / (1 + g_tail) * dr.acq_ev_sales)
        hold = lambda x: np.concatenate([x, np.repeat(x[-1], N - 15)])  # noqa: E731
        paths[case] = {"growth": g, "margin": hold(m15), "da": hold(da15),
                       "capex": np.concatenate([capex15, cap_tail]),
                       "nwc": np.concatenate([nwc15, np.asarray(dr.nwc, float)[-1] * g_tail / (1 + g_tail)]),
                       "tax": hold(tax15)}
    for hc, (lo, hi) in {"Highly Conservative": ("Base", "Conservative"), "Highly Optimistic": ("Base", "Optimistic")}.items():
        paths[hc] = {k: paths[hi][k] + 0.5 * (paths[hi][k] - paths[lo][k]) for k in ("growth", "margin")}
        paths[hc].update({k: paths[hi][k] for k in ("da", "capex", "nwc", "tax")})
    base = paths["Base"]
    d = {
        "layout": "standard", "tab": "expanse-built (assumptions.yaml)", "horizon": N,
        "first_year": int(sheet_like["roll_base_year"]) + 1, "base": {"year": int(sheet_like["roll_base_year"]), "revenue": a.base_year.revenue.value},
        "selected": {"growth": "Base", "margin": "Base"},
        "growth_cases": {"periods": [[i, i] for i in range(1, N + 1)], **{c: list(map(float, paths[c]["growth"])) for c in CASES}},
        "margin_cases": {c: float(paths[c]["margin"][-1]) for c in CASES},
        "growth_paths": {c: list(map(float, paths[c]["growth"])) for c in CASES},
        "margin_paths": {c: list(map(float, paths[c]["margin"])) for c in CASES},
        "margin_y1": float(base["margin"][0]),
        "paths": {"growth_delta": [0.0] * N, "margin_delta": [0.0] * N, "tax": list(map(float, base["tax"])),
                  "capex_pct": list(map(float, base["capex"])), "da_pct": list(map(float, base["da"])),
                  "nwc_pct": list(map(float, base["nwc"]))},
        "terminal_growth": tg, "wacc": sheet_like["wacc"],
        "balance": sheet_like["balance"], "sheet": {"value_ps": None}, "flags": [],
        "engine_base_revenue_label": a.base_year.label,
    }
    return d


# ------------------------------------------------------------------ run

def _scenario_block(models: list[tuple[Model, float]], price: float, drift: float) -> dict:
    out = {}
    for name, p in SCEN.items():
        pos = np.array([POS[name]], float)
        vals, cfs = 0.0, {N: 0.0 for N in HORIZONS}
        per_model = []
        for m, w in models:
            r = m.value(pos, pos)
            vals += w * float(r["value_ps"][0])
            for N in HORIZONS:
                cfs[N] = cfs[N] + w * m.flows(r, N, price)
            per_model.append({"model": m.layout, "source": m.source, "weight": w, "value_ps": _f(r["value_ps"][0]),
                              "cagr_5y_local": _f(irr_vec(m.flows(r, 5, price))[0])})
        row = {"probability": p, "value_today": vals, "upside_to_value": vals / price - 1, "per_model": per_model}
        for N in HORIZONS:
            ir = float(irr_vec(cfs[N])[0])
            row[f"cagr_{N}y_local"] = _f(ir)
            row[f"cagr_{N}y_eur"] = _f(to_eur(ir, drift))
        out[name] = row
    return out


def _weighted(models, price, drift) -> dict:
    out = {"value_today": 0.0}
    cfs = {N: 0.0 for N in HORIZONS}
    for name, p in SCEN.items():
        pos = np.array([POS[name]], float)
        for m, w in models:
            r = m.value(pos, pos)
            out["value_today"] += p * w * float(r["value_ps"][0])
            for N in HORIZONS:
                cfs[N] = cfs[N] + p * w * m.flows(r, N, price)
    for N in HORIZONS:
        ir = float(irr_vec(cfs[N])[0])
        if np.isnan(ir) and float(np.sum(cfs[N][0][1:])) <= 0:
            # exit value (plus any interim flows) <= 0: total loss; IRR undefined below -95% -> report -100%
            ir = -1.0
            out.setdefault("notes", []).append(f"{N}y: value at exit <= 0 (total loss), shown as -100%")
        out[f"cagr_{N}y_local"] = _f(ir)
        out[f"cagr_{N}y_eur"] = _f(to_eur(ir, drift)) if ir > -1 else -1.0
    out["upside_to_value"] = out["value_today"] / price - 1
    return out


def _implied_blend(models, price) -> float:
    """Flat rate at which the scenario-weighted, model-blended value equals the price."""
    def val(r):
        s = 0.0
        for name, p in SCEN.items():
            pos = np.array([POS[name]], float)
            for m, w in models:
                s += p * w * float(m.value(pos, pos, wacc=r)["value_ps"][0])
        return s
    lo, hi = max(m.tgr for m, _ in models) + 0.003, 0.6
    if val(lo) < price:
        return float("nan")
    if val(hi) > price:
        return hi
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if val(mid) > price else (lo, mid)
    return (lo + hi) / 2


def _mc(models, price, drift, n=4000, seed=11, sd=0.7071, rho=0.5) -> dict:
    rng = np.random.default_rng(seed)
    a = rng.normal(0, sd, n)
    b = rho * a + math.sqrt(1 - rho ** 2) * rng.normal(0, sd, n)
    cfs = {N: 0.0 for N in HORIZONS}
    v = 0.0
    for m, w in models:
        r = m.value(a, b)
        v = v + w * r["value_ps"]
        for N in HORIZONS:
            cfs[N] = cfs[N] + w * m.flows(r, N, price)
    r5 = to_eur(irr_vec(cfs[5]), drift)
    r10 = to_eur(irr_vec(cfs[10]), drift)
    ok5, ok10 = r5[np.isfinite(r5)], r10[np.isfinite(r10)]
    q = lambda x, p: _f(np.percentile(x, p)) if len(x) else None  # noqa: E731
    return {"n": n, "seed": seed, "position_sd": sd, "axis_correlation": rho, "hurdle": HURDLE,
            "p_gt_hurdle_5y": _f((ok5 > HURDLE).mean()), "p_gt_hurdle_10y": _f((ok10 > HURDLE).mean()),
            "p_loss_5y": _f((ok5 < 0).mean()), "central_5y_eur_p10": q(ok5, 10), "central_5y_eur_p50": q(ok5, 50),
            "central_5y_eur_p90": q(ok5, 90), "central_10y_eur_p50": q(ok10, 50),
            "value_p10": q(v, 10), "value_p50": q(v, 50), "value_p90": q(v, 90),
            "invalid_draws": int((~np.isfinite(r5)).sum())}


def _price_for(models, target, drift, lo=None, hi=None) -> float | None:
    """Price at which the weighted 5y EUR return equals target."""
    p0 = models[0][0].price
    def f(px):
        return _weighted(models, px, drift)["cagr_5y_eur"] - target
    lo, hi = p0 * 0.05, p0 * 20
    try:
        if f(lo) < 0 or f(hi) > 0:
            return None
    except Exception:  # noqa: BLE001
        return None
    for _ in range(60):
        mid = math.sqrt(lo * hi)
        lo, hi = (mid, hi) if f(mid) > 0 else (lo, mid)
    return math.sqrt(lo * hi)


def _grid_standard(m: Model) -> dict:
    gr = {}
    og, om = getattr(m, "sel_offset", (0.0, 0.0))        # grid rows / columns are the sheet's absolute cases
    for cg in CASES:
        gr[cg] = {cm: _f(m.value(np.array([POS[cg] - og]), np.array([POS[cm] - om]))["value_ps"][0]) for cm in CASES}
    wt = {}
    for dw in (-0.01, -0.005, 0.0, 0.005, 0.01):
        row = {}
        for dg in (-0.005, 0.0, 0.005):
            mm = copy.copy(m)
            mm.tgr = m.tgr + dg
            row[f"{m.tgr + dg:.2%}"] = _f(mm.value(np.array([0.0]), np.array([0.0]), wacc=m.W1 + dw)["value_ps"][0])
        wt[f"{m.W1 + dw:.2%}"] = row
    return {"growth_x_margin": gr, "wacc_x_tgr": wt}


def _grid_serial(m: Model) -> dict:
    gr = {}
    oa, ob = getattr(m, "sel_offset", (0.0, 0.0))
    for ca in CASES:
        gr[ca] = {cb: _f(m.value(np.array([POS[ca] - oa]), np.array([POS[cb] - ob]))["value_ps"][0]) for cb in CASES}
    z = np.array([0.0])
    ex = {str(e): _f(m.value(z, z, excess_end=e)["value_ps"][0]) for e in (15, 20, 25)}
    ex["none"] = _f(m.value(z, z, excess_end=0)["value_ps"][0])
    fl = {"decaying (sheet)": _f(m.value(z, z, wacc_flat=False)["value_ps"][0]),
          "flat": _f(m.value(z, z, wacc_flat=True)["value_ps"][0])}
    return {"rr_x_roic": gr, "excess_returns_end_year": ex, "wacc_path": fl}


def _flags(t, main: Model, models, u, d_sheet, results) -> list[str]:
    fl = []
    z = np.array([0.0])
    r = main.value(z, z)
    share20 = float((r["pv"][0, 20:].sum() + r["pv_tv"][0]) / r["ev"][0])
    if share20 > 0.5:
        fl.append(f"REVIEW {share20:.0%} of the main model's value comes after year 20 (cash flows years 21+ and terminal value)")
    if main.layout == "serial":
        reinv = r["reinvestment"][0]
        if reinv[19] / reinv[0] > 5:
            fl.append(f"REVIEW capital deployed per year rises ×{reinv[19] / reinv[0]:.1f} by year 20 "
                      f"({reinv[0]:,.0f} → {reinv[19]:,.0f}m): check the deal market can absorb it at the assumed ROIC")
        ebit0 = _v(u["roll_forward"]["base_ebit"])
        evm = float(r["ev"][0]) / ebit0
        if evm > 35:
            fl.append(f"REVIEW implied EV / base-year EBITA {evm:.0f}x > 35x")
        ro = main.ro_tab.get("Base")
        if ro is not None and ro[-1] > main.W1 + 0.02:
            fl.append(f"INFO ROIC still {ro[-1]:.1%} in year {main.N} vs WACC {main.W1:.1%}: excess returns never end "
                      "(see the excess-returns sensitivity)")
    else:
        ebit0 = main.base * float(main.tables["Base"][1][0])
        k = main.k
        rev_sheet = (d_sheet.get("sheet") or {}).get("revenue") or []
        if k >= 1 and len(rev_sheet) >= k and rev_sheet[k - 1]:
            beat = main.base / rev_sheet[k - 1] - 1
            if abs(beat) > 0.10:
                u0 = copy.deepcopy(u)
                u0["roll_forward"] = {**u["roll_forward"], "base_revenue": {"value": rev_sheet[k - 1]}}
                v_sheetbase = float(Model(d_sheet, u0).value(z, z)["value_ps"][0])
                ok = u["roll_forward"].get("growth_from_actual_base_confirmed")
                fl.append(f"{'INFO' if ok else 'REVIEW'} base-year revenue {main.base:,.0f} is {beat:+.0%} vs the sheet's own "
                          f"{main.base_year}E {rev_sheet[k - 1]:,.0f}; your growth rates compound from the new base. Base value "
                          f"{float(r['value_ps'][0]):,.1f} vs {v_sheetbase:,.1f} on the sheet's {main.base_year}E"
                          + (f" (the user confirmed {ok})" if ok else " — ask the user whether the user's year-1+ growth still holds"))
        evm = float(r["ev"][0]) / max(ebit0, 1e-9)
        if evm > 35:
            fl.append(f"INFO implied EV / year-1 EBIT {evm:.0f}x")
        hist_m = [h.get("margin") for h in (d_sheet.get("history") or {}).values()
                  if isinstance(h, dict) and h.get("margin") is not None]
        if not hist_m and d_sheet.get("history", {}).get("peak_margin") is not None:
            hist_m = [d_sheet["history"]["peak_margin"]]
        tgt = d_sheet["margin_cases"].get("Base")
        if hist_m and tgt is not None and tgt > max(hist_m) + 0.005:
            fl.append(f"INFO base terminal margin {tgt:.1%} above the best historical margin in the sheet {max(hist_m):.1%}")
        if any(abs(x) > 1e-5 for x in d_sheet["paths"].get("margin_delta") or []):
            # compare like with like: the main model's inputs (overrides included) with vs without the hard-codes
            alt = apply_overrides(main.d, [{"key": "zero_deltas", "value": True}])
            v0 = float(Model(alt, u).value(z, z)["value_ps"][0])
            fl.append(f"FLAG hard-coded margin edits in the sheet are kept (your): value {float(r['value_ps'][0]):,.1f} "
                      f"vs {v0:,.1f} without them")
    if len(models) > 1:
        v = [float(m.value(z, z)["value_ps"][0]) for m, _ in models]
        gap = v[1] / v[0] - 1
        if abs(gap) > 0.25:
            fl.append(f"REVIEW cross-check differs from the main model by {gap:+.0%} (base case {v[0]:,.1f} vs {v[1]:,.1f})")
    for k, x in u["facts"].items():
        if isinstance(x, dict) and x.get("date"):
            age = (dt.date.today() - dt.date.fromisoformat(str(x["date"]))).days
            if age > 100:
                fl.append(f"STALE fact {k} dated {x['date']} ({age} days)")
    for k, x in u["roll_forward"].items():
        if isinstance(x, dict) and x.get("replace_by"):
            due = dt.date.fromisoformat(str(x["replace_by"]))
            if dt.date.today() > due:
                fl.append(f"STALE roll_forward.{k} is an estimate past its replace_by date {due}: replace with the reported figure")
            else:
                fl.append(f"INFO roll_forward.{k} includes a Q4 estimate; replace with the reported figure by {due}")
    rep = (d_sheet.get("reproduction") or {})
    if d_sheet.get("sheet", {}).get("value_ps") is not None and not rep.get("ok", False):
        fl.append(f"ERROR the engine does not reproduce your sheet ({rep})")
    for f in d_sheet.get("flags") or []:
        fl.append(f"SHEET {f}")
    m1f = u["roll_forward"].get("margin_y1")
    if m1f is not None and main.layout == "standard" and u.get("main_source") in ("broker", "bank", "holdco"):
        fl.append(f"INFO roll_forward.margin_y1 ({_v(m1f):.1%}) is not used: the {u['main_source']} model's drivers set the year-1 margin "
                  f"({d_sheet.get('margin_y1', float('nan')):.1%})")
    elif m1f is not None and main.layout == "standard":
        fl.append(f"INFO starting margin set to the latest reported {_v(m1f):.1%} on the sheet's definition "
                  f"(sheet {d_sheet.get('margin_y1', float('nan')):.1%}); year-30 targets and case spread kept")
    if u.get("main_source") == "broker":
        fl.append("INFO main model is the EXPANSE-BUILT BROKER MODEL (broker.yaml: accounts, balances x rate spread, commissions, "
                  "costs, required capital); judgement inputs are Expanse's until the user reviews them")
        cal = (d_sheet.get("calibration") or {})
        if cal.get("revenue_gap") is not None and abs(cal["revenue_gap"]) > 0.02:
            fl.append(f"REVIEW broker calibration: drivers give year-0 revenue {cal['revenue_gap']:+.1%} vs the reported base")
        if cal.get("margin_gap") is not None and abs(cal["margin_gap"]) > 0.01:
            fl.append(f"REVIEW broker calibration: drivers give a year-0 pretax margin {cal['margin_gap']:+.1%} pts vs the reported margin")
    elif u.get("main_source") in ("bank", "holdco"):
        fl.append(f"INFO main model is the EXPANSE-BUILT {SECTOR_LABEL[u['main_source']].upper()} ({u['main_source']}.yaml) in your "
                  "30-year structure; judgement inputs are Expanse's until the user reviews them")
        cal = (d_sheet.get("calibration") or {})
        if cal.get("revenue_gap") is not None and abs(cal["revenue_gap"]) > 0.05:
            fl.append(f"REVIEW {u['main_source']} calibration: drivers give year-0 revenue {cal['revenue_gap']:+.0%} vs the reported base (level anchored; check the drivers)")
        if cal.get("margin_gap") is not None and abs(cal["margin_gap"]) > 0.02:
            fl.append(f"REVIEW {u['main_source']} calibration: drivers give a year-0 pretax margin {cal['margin_gap']:+.1%} pts vs the reported margin")
    elif u.get("main_source", "user") != "user":
        fl.append("INFO main model is EXPANSE-BUILT in your structure (no tab in your sheets); judgement inputs are "
                  "Expanse's until the user adds a tab or reviews them")
    return fl


def selection_offset(d: dict, layout: str, ovs: list | None = None) -> tuple[float, float]:
    """Positions of the sheet's SELECTED cases (growth, margin) or (rr, roic): the centre of the 25/50/25 weighting
    (rule (b), the user 2026-12-22). An axis whose Base path is re-anchored by an override (path_base.<axis>, e.g. a CIO
    growth proposal) is centred on that corrected path instead, so the selection is not counted twice."""
    sel = d.get("selected") or {}
    ax = ("growth", "margin") if layout == "standard" else ("rr", "roic")
    # proposals written against the Base-centred model (path_base / path_tail re-anchors, shift.<axis>) keep that axis on Base
    reb = {str(o.get("key", "")).split(".", 1)[1] for o in (ovs or []) if str(o.get("key", "")).startswith(("path_base.", "path_tail.", "shift."))}
    return tuple(0.0 if (a in reb or sel.get(a) not in POS) else float(POS[sel[a]]) for a in ax)


def build_models(t: str, u: dict | None = None, extra_overrides: list | None = None):
    u = copy.deepcopy(u or load_unified(t))
    allov = list(u.get("overrides") or []) + list(extra_overrides or [])
    # fact.<name> / roll.<name> overrides edit the facts or roll-forward for every model (used by contrast items)
    for o in [o for o in allov if o["key"].startswith(("fact.", "roll."))]:
        grp, name = o["key"].split(".", 1)
        tgt = u["facts" if grp == "fact" else "roll_forward"]
        if isinstance(tgt.get(name), dict):
            tgt[name] = {**tgt[name], "value": o["value"]}
        else:
            tgt[name] = o["value"]
    allov = [o for o in allov if not o["key"].startswith(("fact.", "roll."))]
    # parts=on (contrast/CIO item, 2026-12-15): the decision structure becomes the sum-of-the-parts model in
    # unified.yaml cio_parts (src/expanse/sotp.py); your single-model sheet is not used for this set
    from .sotp import build_sum, parts_on
    if parts_on(allov):
        sm = build_sum(t, u, allov)
        return u, load_sheet_optional(t), sm, [(sm, 1.0)]
    bkov = [o for o in allov if o["key"].startswith(("broker.", "bank.", "holdco."))]
    allov = [o for o in allov if not o["key"].startswith(("broker.", "bank.", "holdco."))]
    # cross_weight = x (contrast key): weight of the cross-check model in the blend (1.0 = cross-check becomes the main)
    xw = [float(o["value"]) for o in allov if o["key"] == "cross_weight"]
    allov = [o for o in allov if o["key"] != "cross_weight"]
    dd = load_sheet_optional(t)
    main_layout = u["main"]
    main_src = u.get("main_source", "user")
    if main_layout in ("equity", "nav"):
        d_main = load_equity_input(t, main_src, bkov, u)
        d_main = apply_equity_overrides(d_main, [o for o in allov if o.get("model", main_layout) == main_layout])
        from .equity_models import EquityModel, NavModel
        main = (NavModel if main_layout == "nav" else EquityModel)(d_main, u, main_src)
        return u, dd, main, [(main, 1.0)]
    d_main = load_main_input(t, main_layout, main_src, bkov)
    d_main = apply_overrides(d_main, [o for o in allov if o.get("model", main_layout) == main_layout])
    main = Model(d_main, u, main_src)
    main.sel_offset = selection_offset(d_main, main_layout, [o for o in allov if o.get("model", main_layout) == main_layout])
    models = [(main, 1.0)]
    cc = u.get("cross_check")
    if cc:
        lay, src = cc["model"], cc.get("source", "user")
        if src == "user":
            d_x = dd[lay]
        elif lay == "serial":
            d_x = load_serial_expanse(t)
        elif (company_dir(t) / "standard_expanse.yaml").exists():
            d_x = load_standard_expanse(t)
        else:
            like = {"terminal_growth": main.tgr, "wacc": {**d_main["wacc"], **d_main.get("_wacc_ov", {})},
                    "balance": d_main["balance"], "roll_base_year": u["roll_forward"]["base_year"]}
            d_x = standard_from_engine(t, like)
        d_x = apply_overrides(d_x, [o for o in allov if o.get("model") == lay])
        ux = copy.deepcopy(u)
        rf = ux["roll_forward"]
        if lay == "standard" and src != "user":
            rf["base_revenue"] = rf.get("base_revenue") or {"value": d_x["base"]["revenue"]}
        if lay == "standard" and src == "user" and "base_revenue" not in rf:
            raise ValueError("cross-check standard model needs roll_forward.base_revenue")
        if lay == "serial" and "base_ebit" not in rf:
            raise ValueError("cross-check serial model needs roll_forward.base_ebit")
        cross = Model(d_x, ux, src)
        if src != "user":       # same discount rate as the main model (your CAPM)
            cross.W1 = main.W1
            cross.wacc_detail = main.wacc_detail
        w = xw[-1] if xw else cc.get("weight", 0.3)
        models = [(main, 1 - w), (cross, w)] if w < 1 else [(main, 0.0), (cross, 1.0)]
    elif xw:
        raise ValueError("cross_weight needs a cross_check model in unified.yaml")
    return u, dd, main, models


def contrast_impacts(t: str, u: dict, base_models) -> list[dict]:
    out = []
    price = base_models[0][0].price
    drift = (u.get("currency") or {}).get("fx_drift_vs_eur", 0.0)
    w0 = _weighted(base_models, price, drift)
    for c in u.get("contrast") or []:
        if c.get("accepted"):
            out.append({**{k: c.get(k) for k in ("name", "user", "expanse", "evidence", "proposed")}, "decided": str(c["accepted"]),
                        "decision": "accepted", "value_change": None, "delta_5y_pts": None, "note": "accepted by the user: now an override (in the base)"})
            continue
        try:
            _, _, _, ms = build_models(t, u, c.get("apply") or [])
            w1 = _weighted(ms, price, drift)
            out.append({**{k: c.get(k) for k in ("name", "user", "expanse", "evidence", "proposed",
                                                  "cio", "valid_as_of", "withdrawn", "note", "refreshed")},
                        **({"decision": "rejected", "decided": str(c["rejected"])} if c.get("rejected") else {}),
                        "value_change": w1["value_today"] / w0["value_today"] - 1,
                        "value_ps": w1["value_today"], "cagr_5y_eur": w1["cagr_5y_eur"],
                        "delta_5y_pts": 100 * (w1["cagr_5y_eur"] - w0["cagr_5y_eur"])})
        except Exception as e:  # noqa: BLE001
            out.append({"name": c.get("name"), "error": f"{type(e).__name__}: {e}"})
    return out


def _override_groups(ovs: list[dict]) -> list[list[dict]]:
    """Bridge steps: overrides from one accepted proposal (same `reason`) form one step; others stand alone."""
    groups, idx = [], {}
    for o in ovs:
        r = o.get("reason") if str(o.get("reason") or "").startswith("accepted proposal:") else None
        if r is not None and r in idx:
            groups[idx[r]].append(o)
        else:
            if r is not None:
                idx[r] = len(groups)
            groups.append([o])
    return groups


def _override_label(grp: list[dict]) -> str:
    o = grp[0]
    if o.get("bridge_label"):
        return o["bridge_label"]
    if len(grp) == 1:
        return f"{o['key']} = {o.get('value')}"
    keys = ", ".join(dict.fromkeys(f"{g['key']} = {g.get('value')}" for g in grp))
    scope = " (main + cross-check)" if any(g.get("model") for g in grp) and any(not g.get("model") for g in grp) else ""
    return f"{o['reason'].removeprefix('accepted proposal: ')}: {keys}{scope}"


def bridge(t: str) -> list[dict]:
    """Main model, your selected case: sheet as built → current facts (no roll) → rolled forward → overrides →
    25/50/25 scenarios → cross-check blend. Values per share in price currency."""
    u = load_unified(t)
    lay = u["main"]
    d = load_main_input(t, lay, u.get("main_source", "user"))
    z = np.array([0.0])
    if d["sheet"].get("value_ps") is None:
        out = [{"step": "your sheet: none (main model Expanse-built in your structure)", "value_ps": None}]
        _, _, main, models = build_models(t)
        zz = np.array([0.0])
        out.append({"step": "Expanse-built Base case at current facts", "value_ps": _f(main.value(zz, zz)["value_ps"][0])})
        sc = sum(p * float(main.value(np.array([POS[n]]), np.array([POS[n]]))["value_ps"][0]) for n, p in SCEN.items())
        out.append({"step": "+ scenario weighting Conservative/Base/Optimistic 25/50/25", "value_ps": sc})
        if len(models) > 1:
            bl = sum(p * w * float(m.value(np.array([POS[n]]), np.array([POS[n]]))["value_ps"][0])
                     for n, p in SCEN.items() for m, w in models)
            out.append({"step": f"+ cross-check blend ({models[1][0].layout}/{models[1][0].source} {models[1][1]:.0%})",
                        "value_ps": bl})
        return out
    out = [{"step": "your sheet as built", "value_ps": d["sheet"]["value_ps"]}]
    sel = POS[d["selected"]["growth" if lay == "standard" else "rr"]]
    zz = np.array([float(sel)])
    u0 = copy.deepcopy(u)
    u0["roll_forward"] = {"base_year": d["base"]["year"],
                          **({"base_revenue": d["base"]["revenue"]} if lay == "standard" else
                             {"base_ebit": d["base"]["ebit"], "tax": d["base"]["tax"]})}
    u0["overrides"] = []
    # one fact at a time, from the sheet's own balance sheet to today's facts (each step's effect is visible)
    b = d.get("balance") or {}
    sheet_f = {"price": b.get("price"), "reporting_to_price": b.get("price_multiplier"), "shares": b.get("shares"),
               "debt": b.get("debt"), "cash": b.get("cash"), "other_claims": 0.0}
    if all(v is not None for v in sheet_f.values()):
        cur = {k: _v(u["facts"].get(k) or 0.0) or 0.0 for k in sheet_f}
        f = dict(sheet_f)
        names = {"price": "price (moves the WACC equity weight only)", "reporting_to_price": "FX (reporting → price currency)", "shares": "share count",
                 "debt": "debt", "cash": "cash", "other_claims": "other claims"}
        for k in ("price", "reporting_to_price", "shares", "debt", "cash", "other_claims"):
            f[k] = cur[k]
            if abs((sheet_f[k] or 0) - (cur[k] or 0)) < 1e-9:
                continue
            uf = copy.deepcopy(u0)
            uf["facts"] = {**uf["facts"], **{kk: {"value": vv} for kk, vv in f.items()}}
            fmt = (lambda x: f"{x:,.4f}") if k == "reporting_to_price" else (lambda x: f"{x:,.1f}")
            out.append({"step": f"+ {names[k]} {fmt(sheet_f[k] or 0)} → {fmt(cur[k] or 0)}",
                        "value_ps": _f(Model(d, uf).value(zz, zz)["value_ps"][0]), "fact": k})
    else:
        m0 = Model(d, u0)
        out.append({"step": "+ current price, shares, debt, cash, claims, FX (WACC weights at today's market value)",
                    "value_ps": _f(m0.value(zz, zz)["value_ps"][0])})
    u1 = copy.deepcopy(u)
    u1["overrides"] = []
    has_m1 = lay == "standard" and u1["roll_forward"].get("margin_y1") is not None
    m1y = u1["roll_forward"].pop("margin_y1", None)
    m1 = Model(d, u1)
    out.append({"step": f"+ roll forward to base year {u['roll_forward']['base_year']} (year 1 = {u['roll_forward']['base_year'] + 1})",
                "value_ps": _f(m1.value(zz, zz)["value_ps"][0])})
    if has_m1:
        u1["roll_forward"]["margin_y1"] = m1y
        m1b = Model(d, u1)
        out.append({"step": f"+ starting margin = latest reported {_v(m1y):.1%} (your sheet {d.get('margin_y1', 0):.1%}; year-30 targets kept)",
                    "value_ps": _f(m1b.value(zz, zz)["value_ps"][0])})
    _, _, main, models = build_models(t)
    if u.get("overrides"):
        # one override (or one accepted proposal = all its keys, main + cross-check) at a time, in file order
        acc = []
        for grp in _override_groups(u["overrides"]):
            acc += grp
            uo = copy.deepcopy(u)
            uo["overrides"] = list(acc)
            _, _, mo, _ = build_models(t, uo)
            zc = zz - getattr(mo, "sel_offset", (0.0, 0.0))[0]      # built models are already centred on the selected case
            out.append({"step": f"+ override: {_override_label(grp)}", "value_ps": _f(mo.value(zc, zc)["value_ps"][0])})
    # bridge_steps in unified.yaml: extra measured steps after the overrides (e.g. a lease proposal), not applied
    for b_ in u.get("bridge_steps") or []:
        _, _, mb, _ = build_models(t, u, b_["apply"])
        zc = zz - getattr(mb, "sel_offset", (0.0, 0.0))[0]
        out.append({"step": f"  (proposal, not applied) {b_['label']}", "value_ps": _f(mb.value(zc, zc)["value_ps"][0])})
    sc = sum(p * float(main.value(np.array([POS[n]]), np.array([POS[n]]))["value_ps"][0]) for n, p in SCEN.items())
    off = getattr(main, "sel_offset", (0.0, 0.0))
    lab = ("25/50/25 around your selected case (" + d["selected"].get("growth" if lay == "standard" else "rr", "Base") + "; the end case takes the weight beyond the edge)"
           if any(off) else "Conservative/Base/Optimistic 25/50/25")
    out.append({"step": f"+ scenario weighting {lab}", "value_ps": sc})
    if len(models) > 1:
        bl = sum(p * w * float(m.value(np.array([POS[n]]), np.array([POS[n]]))["value_ps"][0])
                 for n, p in SCEN.items() for m, w in models)
        out.append({"step": f"+ cross-check blend ({models[1][0].layout}/{models[1][0].source} {models[1][1]:.0%})",
                    "value_ps": bl})
    return out


def parse_ov_value(v: str):
    """YAML value of a stress / override; '{1:0.075, 5:0.06}' without spaces (which YAML reads as string keys) is
    normalised so year anchors are integers and values floats (fix 2026-12-22, PRM KeyError '60')."""
    import re as _re
    txt = v.strip()
    if txt.startswith("{"):
        txt = _re.sub(r"([{,]\s*)(-?\d+(?:\.\d+)?)\s*:\s*", r"\1\2: ", txt)
    val = yaml.safe_load(txt)
    if isinstance(val, dict):
        fixed = {}
        for k, x in val.items():
            kk = k
            if isinstance(k, str) and _re.fullmatch(r"-?\d+", k.strip()):
                kk = int(k)
            if isinstance(x, str):
                try:
                    x = float(x)
                except ValueError:
                    pass
            fixed[kk] = x
        val = fixed
    return val


def ov_warning(o: dict) -> str | None:
    """Warn on overrides that silently change much more than intended."""
    k, v = str(o.get("key", "")), o.get("value")
    if k.startswith(("path_base.", "path_tail.")) and isinstance(v, dict) and len(v) == 1:
        y = next(iter(v))
        return (f"{k} has ONE anchor ({y}): the whole path is held flat at {list(v.values())[0]} for every year. "
                "For a year-1-only change use roll.margin_y1 (margin) or give at least two anchors.")
    if k.startswith("path_base.") and isinstance(v, dict) and v:
        last = max(int(y) for y in v)
        if last < 15:
            return (f"{k}: last anchor is year {last}, so its value ({v[last] if last in v else v[str(last)]}) is held flat to the end of the "
                    "forecast (that is the rule). To change only the early years, add the existing Base value at a later year, "
                    "e.g. {..., " + str(last + 1) + ": <Base>}, or use path_tail.")
    return None


def ustress(t: str, cases: list[str]) -> list[str]:
    """In-memory stress of the unified model. Each case: 'key=value;key=value' using override keys (wacc.value,
    wacc.beta, terminal_growth, path_base.growth={1:0.2,5:0.15}, path_base.roic=..., fact.other_claims=..., roll.base_revenue=...,
    excess_end=25, wacc_flat=true, scale.nwc_pct=0.5, model=serial to target the cross-check). Values are YAML.
    Nothing is written."""
    u, _, _, models = build_models(t)
    price = models[0][0].price
    drift = (u.get("currency") or {}).get("fx_drift_vs_eur", 0.0)
    w0 = _weighted(models, price, drift)
    out = [f"{t} unified base: value {w0['value_today']:,.2f} | upside {w0['upside_to_value']:+.1%} | 5y EUR {_p1(w0['cagr_5y_eur'])}"]
    cum = []
    for case in cases:
        ovs = []
        for part in case.split(";"):
            k, v = part.split("=", 1)
            o = {"key": k.strip(), "value": parse_ov_value(v)}
            if "@" in o["key"]:
                o["key"], o["model"] = o["key"].split("@", 1)
            ovs.append(o)
            w = ov_warning(o)
            if w:
                out.append(f"  WARNING {w}")
        cum += ovs
        _, _, _, ms = build_models(t, u, ovs)
        w1 = _weighted(ms, price, drift)
        out.append(f"  {case}: value {w1['value_today']:,.2f} ({_rel(w1['value_today'], w0['value_today'])}) | "
                   f"5y EUR {_p1(w1['cagr_5y_eur'])} ({_dpts(w1['cagr_5y_eur'], w0['cagr_5y_eur'])})")
    if len(cases) > 1:
        _, _, _, ms = build_models(t, u, cum)
        w1 = _weighted(ms, price, drift)
        out.append(f"  ALL cumulative: value {w1['value_today']:,.2f} | 5y EUR {_p1(w1['cagr_5y_eur'])} "
                   f"({_dpts(w1['cagr_5y_eur'], w0['cagr_5y_eur'])})")
    return out


def _p1(x):
    return "n/a" if x is None else f"{x:.1%}"


def _dpts(a, b):
    return "n/a" if a is None or b is None else f"{100 * (a - b):+.1f} pts"


def _rel(a, b):
    return "n/a" if not b else (f"{a / b - 1:+.1%}" if b > 0 else f"{a - b:+,.2f} abs")


def run_unified(t: str, mc: bool = True) -> dict:
    u, dd, main, models = build_models(t)
    price = main.price
    drift = (u.get("currency") or {}).get("fx_drift_vs_eur", 0.0)
    scen = _scenario_block(models, price, drift)
    weighted = _weighted(models, price, drift)
    irr_lr = _implied_blend(models, price)
    mcout = _mc(models, price, drift) if mc else {}
    z = np.array([0.0])
    if main.layout in ("equity", "nav"):
        return _run_equity(t, u, main, models, scen, weighted, irr_lr, mcout, price, drift)
    # your sheet as built (no updates) for the three-way comparison; None when the main model is Expanse-built
    d_raw = load_main_input(t, u["main"], u.get("main_source", "user"))
    sheet_v = d_raw["sheet"].get("value_ps")
    sheet_price = (d_raw.get("balance") or {}).get("price")
    per_model = []
    for m, w in models:
        r = m.value(z, z)
        per_model.append({"model": m.layout, "source": m.source, "weight": w,
                          "base_value_ps": _f(r["value_ps"][0]), "wacc": m.W1, "tgr": m.tgr,
                          "share_value_after_y20": _f((r["pv"][0, 20:].sum() + r["pv_tv"][0]) / r["ev"][0]) if "pv" in r else None,
                          "pv_tv_share": _f(r["pv_tv"][0] / r["ev"][0]) if "pv" in r else None,
                          "implied_irr_base": _f(m.implied_irr(0.0, 0.0))})
    grids = _grid_standard(main) if main.layout == "standard" else _grid_serial(main)
    flags = _flags(t, main, models, u, d_raw, None)
    eng = None
    try:
        from .portfolio import latest_result
        er = latest_result(t, prefer_unified=False)
        if er:
            mk = er.get("market") or {}
            # engine values are in the reporting currency; express them per share in the price currency
            conv = (mk.get("price") / mk["price_reporting_ccy"]) if mk.get("price_reporting_ccy") else 1.0
            v = er["weighted"]["central"]["value_today"] * conv
            eng = {"run": er["run"], "central_5y_eur": er["weighted"]["central"]["cagr_5y_eur"],
                   "irr_long_run_eur": (er.get("market") or {}).get("irr_long_run_eur"),
                   "central_10y_eur": er["weighted"]["central"].get("cagr_10y_eur"),
                   "p_gt_15": (er.get("monte_carlo") or {}).get("p_gt_hurdle_5y"),
                   "value_today": v, "upside": v / mk["price"] - 1 if mk.get("price") else None,
                   "wacc": mk.get("wacc"), "price": mk.get("price"),
                   # pure DCF (strict case: 30-year forecast + terminal value, no blend with today's multiple)
                   "pure_dcf_value": er["weighted"]["strict"]["value_today"] * conv,
                   "pure_dcf_5y_eur": er["weighted"]["strict"]["cagr_5y_eur"]}
    except Exception:  # noqa: BLE001
        pass
    gap = engine_gap(t, main, eng)
    if eng is not None and gap is not None:
        eng["gap"] = gap
    try:
        from .baserates import for_unified
        brates = for_unified(t, main)
    except Exception as ex:  # noqa: BLE001
        brates = {"error": f"{type(ex).__name__}: {ex}"}
    contrast = contrast_impacts(t, u, models) if u.get("contrast") else []
    # CIO view: your unified model + every proposed change applied together (one set, no double counts by
    # construction: proposals are written as alternatives to each other only when marked `proposed: true` once)
    cio = None
    # proposals marked `cio: false` are alternatives to another proposal (shown, not stacked)
    props = [c for c in (u.get("contrast") or []) if c.get("proposed") and c.get("cio") is not False]
    if props:
        try:
            ovs = [o for c in props for o in (c.get("apply") or [])]
            _, _, _, ms = build_models(t, u, ovs)
            wc = _weighted(ms, price, drift)
            lr = _implied_blend(ms, price)
            cio = {"items": [c["name"] for c in props], "value_today": wc["value_today"],
                   "upside": wc["upside_to_value"], "cagr_5y_eur": wc["cagr_5y_eur"], "cagr_10y_eur": wc["cagr_10y_eur"],
                   "irr_long_run_eur": _f(to_eur(lr, drift)) if lr == lr else None,
                   "price_for_15pct": _price_for(ms, 0.15, drift)}
            if getattr(ms[0][0], "layout", None) == "sotp":
                from .sotp import parts_detail
                sm = ms[0][0]
                cio["parts"] = parts_detail(sm)
                cio["mc"] = {k: _mc(ms, price, drift).get(k) for k in ("p_gt_hurdle_5y", "p_loss_5y", "central_5y_eur_p50")}
                cio["scenarios"] = {k: {"value_today": v["value_today"], "cagr_5y_eur": v["cagr_5y_eur"]}
                                    for k, v in _scenario_block(ms, price, drift).items()}
                cio["not_applied_to_parts"] = [o["key"] for o in getattr(sm, "ignored", [])]
        except Exception as e:  # noqa: BLE001
            cio = {"error": f"{type(e).__name__}: {e}"}
    bz = {"price": price, "currency": u["currency"]["price"],
          "price_for_12pct": _price_for(models, 0.12, drift), "price_for_15pct": _price_for(models, 0.15, drift)}
    return {"u": u, "main": main, "models": models, "scenarios": scen, "weighted": weighted, "bridge": bridge(t),
            "irr_long_run": irr_lr, "irr_long_run_eur": _f(to_eur(irr_lr, drift)) if irr_lr == irr_lr else None,
            "monte_carlo": mcout, "per_model": per_model, "grids": grids, "flags": flags,
            "sheet": {"value_ps": sheet_v, "price": sheet_price, "upside": d_raw["sheet"].get("upside"),
                      "wacc": (d_raw.get("wacc") or {}).get("value") if sheet_v is not None else None,
                      "tab": d_raw["tab"], "main_source": u.get("main_source", "user")},
            "engine": eng, "cio_view": cio, "contrast": contrast, "buyzone": bz, "drift": drift, "base_rates": brates}


def engine_gap(t: str, main, eng: dict | None) -> dict | None:
    """Split the engine-vs-unified gap into its sources (2026-12-21).

    Steps, each measured by the engine (no estimates):
      0. engine central (its own WACC band, 50/50 DCF + today's-multiple exit)
      1. + discount rate: the same engine at the unified model's WACC          -> "discount rate"
      2. + exit method: pure DCF (strict case, no multiple blend) at that WACC
         and the unified terminal growth                                         -> "exit method"
      3. unified decision model                                                  -> "operating forecast and structure"
    The remainder in step 3 is the genuine disagreement about the business (growth, margins, reinvestment, scenarios).
    """
    if not eng or main.layout not in ("standard", "serial"):
        return None
    try:
        import copy as _c

        from .io import load_assumptions
        from .scenarios import run_valuation

        a = load_assumptions(t)
        if a.variant == "holdco_nav":
            return None
        r0 = run_valuation(a, mc=False)
        mk = r0.market
        conv = (mk["price"] / mk["price_reporting_ccy"]) if mk.get("price_reporting_ccy") else 1.0
        w_u, g_u = float(main.W1), float(main.tgr)
        b = _c.deepcopy(a)
        b.wacc.base.value = w_u - sum(x.value for x in b.wacc.adders)
        r1 = run_valuation(b, mc=False)
        c = _c.deepcopy(b)
        c.terminal.growth.value = min(g_u, w_u - 0.005)
        for sc in c.scenarios.values():
            if sc.terminal_growth is not None:
                sc.terminal_growth = c.terminal.growth.value
        r2 = run_valuation(c, mc=False)

        def pt(r, case):
            w = r.weighted[case]
            return {"value_ps": float(w["value_today"]) * conv, "cagr_5y_eur": float(w["cagr_5y_eur"])}
        s0, s1, s2 = pt(r0, "central"), pt(r1, "central"), pt(r2, "strict")
        return {"engine_wacc": float(a.wacc.total()), "unified_wacc": w_u, "unified_tgr": g_u,
                "engine_tgr": float(a.terminal.growth.value),
                "engine_central": s0, "engine_central_at_unified_wacc": s1, "engine_pure_dcf_at_unified_wacc": s2,
                "engine_pure_dcf_own_wacc": pt(r0, "strict"),
                "note": ("serial: unified WACC = year-1 rate (it fades later)" if main.layout == "serial" else "")}
    except Exception as ex:  # noqa: BLE001
        return {"error": f"{type(ex).__name__}: {ex}"}


def gap_steps(g: dict, unified_value: float, unified_5y: float) -> list[dict]:
    """Rows for the report: value/share and 5y at each step, and the change caused by each source."""
    s0, s1, s2 = g["engine_central"], g["engine_central_at_unified_wacc"], g["engine_pure_dcf_at_unified_wacc"]
    pts = [("Expanse engine, central (own WACC {:.2%}, DCF + today's-multiple exit)".format(g["engine_wacc"]), s0, None),
           ("+ discount rate: unified WACC {:.2%}".format(g["unified_wacc"]), s1, "discount rate"),
           ("+ exit method: pure DCF (no multiple blend), terminal growth {:.2%}".format(g["unified_tgr"]), s2, "exit method"),
           ("= unified decision model", {"value_ps": unified_value, "cagr_5y_eur": unified_5y}, "operating forecast and structure")]
    out, prev = [], None
    for lab, s, src in pts:
        out.append({"step": lab, "source": src, "value_ps": s["value_ps"], "cagr_5y_eur": s["cagr_5y_eur"],
                    "delta_value_pct": (s["value_ps"] / prev["value_ps"] - 1) if prev and prev["value_ps"] else None,
                    "delta_5y_pts": (s["cagr_5y_eur"] - prev["cagr_5y_eur"]) * 100 if prev else None})
        prev = s
    return out


def _engine_cross(t: str) -> dict | None:
    try:
        from .portfolio import latest_result
        er = latest_result(t, prefer_unified=False)
        if not er:
            return None
        mk = er.get("market") or {}
        conv = (mk.get("price") / mk["price_reporting_ccy"]) if mk.get("price_reporting_ccy") else 1.0
        v = er["weighted"]["central"]["value_today"] * conv
        return {"run": er["run"], "central_5y_eur": er["weighted"]["central"]["cagr_5y_eur"],
                "irr_long_run_eur": mk.get("irr_long_run_eur"), "central_10y_eur": er["weighted"]["central"].get("cagr_10y_eur"),
                "p_gt_15": (er.get("monte_carlo") or {}).get("p_gt_hurdle_5y"), "value_today": v,
                "upside": v / mk["price"] - 1 if mk.get("price") else None, "wacc": mk.get("wacc"), "price": mk.get("price"),
                "variant": er.get("variant"),
                "pure_dcf_value": er["weighted"]["strict"]["value_today"] * conv,
                "pure_dcf_5y_eur": er["weighted"]["strict"]["cagr_5y_eur"]}
    except Exception:  # noqa: BLE001
        return None


def _equity_flags(t: str, main, u: dict) -> list[str]:
    from .equity_models import METHOD_LABEL
    fl = [f"INFO valuation method: {METHOD_LABEL.get(main.method, main.method)} (Expanse-built; one decision model, alternatives as contrast)"]
    z = np.array([0.0])
    r = main.value(z, z)
    if main.layout == "equity":
        share20 = float((r["pv"][0, 20:].sum() + r["pv_tv"][0]) / r["ev"][0]) if r["ev"][0] else 0.0
        if share20 > 0.5:
            fl.append(f"REVIEW {share20:.0%} of the value comes after year 20 (flows years 21+ and terminal value)")
        if "residual_income_value" in r:
            ri = float(r["residual_income_value"][0])
            fv = float(r["ev"][0])
            gap = ri / fv - 1 if fv else 0.0
            fl.append(("INFO" if abs(gap) < 0.02 else "REVIEW") + f" residual-income check {ri:,.0f} vs distributable value {fv:,.0f} ({gap:+.1%})")
            roe = r["roe"][0]
            hi = float(np.nanmax(roe))
            if hi > 0.40:
                fl.append(f"REVIEW ROE reaches {hi:.0%} in the Base case: competition (credit yield, fees, cost to serve) must fade it")
            if float(r["retained"][0, 0]) < 0:
                fl.append("REVIEW year-1 retained equity is negative: required_equity_0 is below the model's year-1 requirement "
                          "(excess capital released in year 1; check equity_0 / required_equity_0)")
        cal = main.d.get("calibration") or {}
        if cal.get("revenue_gap") is not None and abs(cal["revenue_gap"]) > 0.05:
            fl.append(f"REVIEW calibration: drivers give year-0 revenue {cal['revenue_gap']:+.0%} vs the reported base")
        if cal.get("margin_gap") is not None and abs(cal["margin_gap"]) > 0.02:
            fl.append(f"REVIEW calibration: drivers give a year-0 pretax margin {cal['margin_gap']:+.1%} pts vs the reported margin")
    for k, x in u["facts"].items():
        if isinstance(x, dict) and x.get("date"):
            age = (dt.date.today() - dt.date.fromisoformat(str(x["date"]))).days
            if age > 100:
                fl.append(f"STALE fact {k} dated {x['date']} ({age} days)")
    for k, x in u["roll_forward"].items():
        if isinstance(x, dict) and x.get("replace_by"):
            due = dt.date.fromisoformat(str(x["replace_by"]))
            fl.append((f"STALE roll_forward.{k} is an estimate past its replace_by date {due}" if dt.date.today() > due
                       else f"INFO roll_forward.{k} includes a Q4 estimate; replace with the reported figure by {due}"))
    return fl


def _equity_extras(main) -> dict:
    """Method-specific cross-checks (P/B vs ROE, ROE the price implies, NAV / discount, through-cycle P/E)."""
    z = np.array([0.0])
    r = main.value(z, z)
    ke, g = main.W1, main.tgr
    out = {"method": main.method, "cost_of_equity": ke}
    if main.layout == "equity":
        E1 = float(r["earnings"][0, 0])
        mcap = main.price * main.shares / main.mult
        out.update(pe_year1=mcap / E1 if E1 > 0 else None, flows_value=float(r["flows_value_before_discount"][0]),
                   structural_discount=main.sdisc)
        if "book" in r:
            b0 = main.book0
            out["price_to_book"] = mcap / b0 if b0 else None
            roe1 = float(r["roe"][0, 0])
            out["roe_year1"] = roe1
            # Gordon: P/B = (ROE - g) / (ke - g) -> ROE the price implies (steady state)
            if b0:
                out["roe_implied_by_price"] = (mcap / b0) * (ke - g) + g
            yrs = [main.base_year + 1 + i for i in (0, 4, 9, 19, 29)]
            out["roe_path_base"] = {str(y): float(x) for y, x in zip(yrs, r["roe"][0][[0, 4, 9, 19, 29]])}
            out["roe_path_note"] = "ROE in forecast years 1, 5, 10, 20 and 30 (Base case)"
            out["residual_income_value"] = float(r["residual_income_value"][0])
    else:
        out.update(nav_0_ps=main.nav0, value_discount=main.vdisc, price_to_nav=main.price / main.nav0 if main.nav0 else None,
                   current_discount=1 - main.price / main.nav0 if main.nav0 else None,
                   nav_ps_y5=float(r["nav_ps"][0, 4]), nav_ps_y10=float(r["nav_ps"][0, 9]),
                   nav_growth_5y=float((r["nav_ps"][0, 4] / main.nav0) ** 0.2 - 1),
                   dividend_yield_y1=float(r["div_ps"][0, 0] / main.price), exit_discount_base=float(r["exit_discount"][0]))
    return out


def _equity_band(t: str, u: dict, main, models, price, drift) -> dict:
    """Assumption range INSIDE the one decision model (Muse review 2026-12-15): scenarios, cost of equity +1pt, and a
    method-specific stress (bank: ROE fade 5 years faster / slower; NAV: no de-rating; holdco DE: no structural discount
    and beta 1.0 with the discount; broker: required capital schedule). Values from the engine, nothing estimated."""
    sc = _scenario_block(models, price, drift)
    band = {"conservative": {"value_ps": sc["Conservative"]["value_today"], "cagr_5y_eur": sc["Conservative"]["cagr_5y_eur"]},
            "optimistic": {"value_ps": sc["Optimistic"]["value_today"], "cagr_5y_eur": sc["Optimistic"]["cagr_5y_eur"]}}
    def meas(ovs):
        try:
            _, _, _, ms = build_models(t, u, ovs)
            w = _weighted(ms, price, drift)
            return {"value_ps": w["value_today"], "cagr_5y_eur": w["cagr_5y_eur"]}
        except Exception as e:  # noqa: BLE001
            return {"error": f"{type(e).__name__}: {e}"}
    band["cost_of_equity_plus_1pt"] = meas([{"key": "wacc.value", "value": round(main.W1 + 0.01, 5)}])
    if main.method == "holdco_nav_compounding":
        z = np.array([0.0])
        cur = 1 - price / main.nav0 if main.nav0 else 0.0
        band["no_de_rating"] = {**meas([{"key": f"holdco.valuation.exit_discount_cases.{c}", "value": round(cur, 4)} for c in CASES]),
                                "exit_discount": cur, "note": f"exit at today's level ({cur:+.1%}) instead of the assumed discount"}
        band["de_rating_note"] = (f"The 5y return includes a de-rating from today's {(-cur):+.1%} premium/discount to the assumed "
                                  f"{float(main.value(z, z)['exit_discount'][0]):.1%} exit discount")
        band["value_note"] = ("NAV method: value today = NAV x (1 - assumed discount), so scenario, growth and cost-of-equity variants "
                              "move only the return; the assumed-discount variants move the value")
        for dsc in (0.0, 0.15):
            band[f"assumed_discount_{int(dsc * 100)}pct"] = meas([{"key": "value_discount", "value": dsc}])
    if main.method == "holdco_de":
        band["no_structural_discount"] = meas([{"key": "structural_discount", "value": 0.0}])
        band["beta_1_with_discount"] = meas([{"key": "wacc.beta", "value": 1.0}])
    if main.method == "bank_distributable":
        V = (main.d or {})
        band["roe_fade_note"] = "ROE fade ±5 years: measure with the yield_drift path shifted (see contrast); terminal ROE ±3pt in contrast"
    if main.method == "broker_owner_earnings":
        z = np.array([0.0])
        r = main.value(z, z)
        band["capital_schedule"] = {"net_income_y1_5": [float(x) for x in r["earnings"][0][:5]],
                                    "capital_retained_y1_5": [float(x) for x in r["retained"][0][:5]],
                                    "excess_capital_today": main.cash,
                                    "note": "retention = 3x the regulatory requirement on NEW margin-loan growth (+1% on client cash); the "
                                            "capital already above the 3x buffer is counted once as value today (cash), not released again"}
    return band


def _run_equity(t, u, main, models, scen, weighted, irr_lr, mcout, price, drift) -> dict:
    z = np.array([0.0])
    r = main.value(z, z)
    per_model = [{"model": main.layout, "source": main.source, "weight": 1.0, "base_value_ps": _f(r["value_ps"][0]),
                  "wacc": main.W1, "tgr": main.tgr,
                  "share_value_after_y20": _f((r["pv"][0, 20:].sum() + r["pv_tv"][0]) / r["ev"][0]) if r["ev"][0] else None,
                  "pv_tv_share": _f(r["pv_tv"][0] / r["ev"][0]) if r["ev"][0] else None, "implied_irr_base": _f(main.implied_irr(0.0, 0.0))}]
    grids = {"case_values": {c: _f(main.value(np.array([float(POS[c])]))["value_ps"][0]) for c in CASES}}
    if main.layout == "equity":
        grids["ke_x_tgr"] = {f"{main.W1 + dw:.2%}": {f"{main.tgr + dg:.2%}": _f(_eq_value(main, main.W1 + dw, main.tgr + dg))
                                                      for dg in (-0.005, 0.0, 0.005)} for dw in (-0.01, -0.005, 0.0, 0.005, 0.01)}
    contrast = contrast_impacts(t, u, models) if u.get("contrast") else []
    bz = {"price": price, "currency": u["currency"]["price"],
          "price_for_12pct": _price_for(models, 0.12, drift), "price_for_15pct": _price_for(models, 0.15, drift)}
    return {"u": u, "main": main, "models": models, "scenarios": scen, "weighted": weighted,
            "bridge": [{"step": f"Expanse-built {main.method} model, Base case", "value_ps": _f(r["value_ps"][0])},
                       {"step": "+ scenario weighting Conservative/Base/Optimistic 25/50/25", "value_ps": weighted["value_today"]}],
            "irr_long_run": irr_lr, "irr_long_run_eur": _f(to_eur(irr_lr, drift)) if irr_lr == irr_lr else None,
            "monte_carlo": mcout, "per_model": per_model, "grids": grids, "flags": _equity_flags(t, main, u),
            "sheet": {"value_ps": None, "price": None, "upside": None, "wacc": None, "tab": main.d.get("tab"),
                      "main_source": u.get("main_source")},
            "engine": _engine_cross(t), "cio_view": None, "contrast": contrast, "buyzone": bz, "drift": drift,
            "equity": {**_equity_extras(main), "band": _equity_band(t, u, main, models, price, drift)}}


def _eq_value(m, ke, g):
    old = m.tgr
    m.tgr = g
    try:
        return float(m.value(np.array([0.0]), wacc=ke)["value_ps"][0])
    finally:
        m.tgr = old


# ------------------------------------------------------------------ results.json (portfolio-compatible)

def results_json(t: str, R: dict) -> dict:
    from .io import load_assumptions, load_quality
    from .quality import speculative_score, quality_score, ranking_score

    u, main = R["u"], R["main"]
    try:
        a = load_assumptions(t)
        sleeve = a.sleeve
    except Exception:  # noqa: BLE001
        a, sleeve = None, u.get("sleeve", "core")
    # confidence: the analyst's rating from assumptions.yaml, capped by the latest engine run's caps (same evidence)
    conf = {"analyst": "medium", "final": "medium", "rationale": "", "caps": []}
    if a is not None:
        conf = {"analyst": a.confidence.rating, "final": a.confidence.rating, "rationale": a.confidence.rationale, "caps": []}
    try:
        from .portfolio import latest_result
        er = latest_result(t, prefer_unified=False)
        if er and er.get("confidence"):
            conf["final"], conf["caps"] = er["confidence"].get("final", conf["final"]), er["confidence"].get("caps", [])
    except Exception:  # noqa: BLE001
        pass
    if u.get("confidence"):
        conf = {**conf, **u["confidence"]}
    q = load_quality(t)
    Q = quality_score(q) if q else None
    central = R["weighted"]["cagr_5y_eur"]
    rank, opt = None, None
    if q is not None:
        if sleeve == "speculative" and q.speculative:
            opt = q.speculative.model_dump()
            rank = speculative_score(central, q.speculative.evidence_strength, q.speculative.thesis_health)
        elif sleeve != "speculative":
            rank = ranking_score(central, Q)
    sc = R["scenarios"]
    case = lambda s: {k: v for k, v in s.items() if k != "per_model"}  # noqa: E731
    return {
        "ticker": t, "model": "unified", "as_of": str(u.get("as_of")), "run_date": str(dt.date.today()),
        "variant": (main.method if main.layout in ("equity", "nav") else f"unified_{main.layout}"), "sleeve": sleeve,
        "valuation_method": (main.method if main.layout in ("equity", "nav") else
                             {"standard": "operating_dcf", "serial": "acquirer_dcf"}.get(main.layout, main.layout)),
        "equity": R.get("equity"),
        "scenarios": {k: {"probability": v["probability"], "central": case(v), "per_model": v["per_model"]}
                      for k, v in sc.items()},
        "weighted": {"central": R["weighted"], "strict": case(sc["Conservative"]), "upper": case(sc["Optimistic"])},
        "irr_long_run": R["irr_long_run"], "irr_long_run_eur": R["irr_long_run_eur"],
        "monte_carlo": R["monte_carlo"], "confidence": conf,
        "market": {"price": main.price, "currency": u["currency"]["price"], "price_date": str(u["facts"]["price"].get("date")),
                   "shares_diluted_m": main.shares, "debt_m": main.debt, "cash_m": main.cash, "other_claims_m": main.claims,
                   "wacc": main.W1, "wacc_detail": main.wacc_detail, "terminal_growth": main.tgr,
                   "discount_rate_basis": ("cost of equity" if main.layout in ("equity", "nav") else "WACC"),
                   "reporting_to_price": main.mult},
        "per_model": R["per_model"], "sensitivities": R["grids"], "flags": R["flags"],
        "three_way": {"user_sheet": R["sheet"], "expanse_engine": R["engine"],
                      "unified": {"value_today": R["weighted"]["value_today"], "upside": R["weighted"]["upside_to_value"],
                                  "cagr_5y_eur": central, "irr_long_run_eur": R["irr_long_run_eur"]},
                      "cio_view": R.get("cio_view")},
        "cio_view": R.get("cio_view"),
        "contrast": R["contrast"], "bridge": R["bridge"], "quality_score": Q, "ranking_score": rank, "speculative": opt,
        "buyzone": R["buyzone"], "base_rates": R.get("base_rates"),
    }


# ------------------------------------------------------------------ init

def init_unified(t: str, force: bool = False) -> Path:
    """Write companies/<T>/unified.yaml with facts pre-filled from assumptions.yaml and the latest price snapshot.
    The base-year fact (2026E) is left TODO for the modeler (9M reported + Q4 estimate, with source)."""
    cd = company_dir(t)
    p = cd / "unified.yaml"
    if p.exists() and not force:
        raise FileExistsError(f"{p} exists (use --force)")
    dd = load_sheet_optional(t)
    books = [b for b in ("serial", "standard") if b in dd and isinstance(dd[b], dict) and "error" not in dd[b]]
    main_source = "user"
    if not books:
        # no tab in your sheets: main model Expanse-built in your structure
        main_source = "expanse"
        has_serial = (cd / "serial_expanse.yaml").exists() and _serial_filled(cd / "serial_expanse.yaml")
        has_std = (cd / "standard_expanse.yaml").exists()
        if not (has_serial or has_std):
            tpl = root_dir() / "companies" / "_TEMPLATE" / "standard_expanse.yaml"
            (cd / "standard_expanse.yaml").write_text(tpl.read_text().replace("TICKER", cd.name))
            has_std = True
        main = "serial" if (cd.name in _serial_default() and has_serial) or not has_std else "standard"
        cross = None
        if main == "standard" and has_serial:
            cross = {"model": "serial", "source": "expanse", "weight": 0.3}
        elif main == "serial":
            cross = {"model": "standard", "source": "expanse", "weight": 0.3}
        d = load_serial_expanse(t) if main == "serial" else load_standard_expanse(t)
        bal = d.get("balance") or {}
        bal = {"price": bal.get("price"), "shares": bal.get("shares"), "debt": bal.get("debt"), "cash": bal.get("cash"),
               "price_multiplier": bal.get("price_multiplier", 1.0)}
        dd = {main: {**d, "balance": bal}}
        books = [main]
    else:
        main = "serial" if (cd.name in _serial_default() and "serial" in books) else ("standard" if "standard" in books else books[0])
        cross = None
        if "serial" in books and "standard" in books:
            cross = {"model": "standard" if main == "serial" else "serial", "source": "user", "weight": 0.3}
        elif main == "serial":
            cross = {"model": "standard", "source": "expanse", "weight": 0.3}
        elif (cd / "serial_expanse.yaml").exists() and _serial_filled(cd / "serial_expanse.yaml"):
            cross = {"model": "serial", "source": "expanse", "weight": 0.3}
    d = dd[main]
    bal = d["balance"]
    facts = {
        "price": {"value": bal["price"], "source": "your sheet (STALE until refreshed)", "date": None, "type": "reported"},
        "shares": {"value": bal["shares"], "source": "your sheet", "date": None, "type": "reported"},
        "debt": {"value": bal["debt"], "source": "your sheet", "date": None, "type": "reported"},
        "cash": {"value": bal["cash"], "source": "your sheet", "date": None, "type": "reported"},
        "other_claims": {"value": 0.0, "source": "TODO minorities at market, earn-outs, holdbacks", "date": None, "type": "calc"},
        "reporting_to_price": {"value": bal.get("price_multiplier") or 1.0, "source": "your sheet", "date": None, "type": "reported"},
    }
    ccy = {"reporting": None, "price": None, "fx_drift_vs_eur": 0.0}
    try:
        a = yaml.safe_load((cd / "assumptions.yaml").read_text())
        m = a["market"]
        facts["price"] = {**m["price"], "user": bal["price"]}
        facts["shares"] = {**m["shares_diluted"], "user": bal["shares"]}
        if m.get("other_claims"):
            facts["other_claims"] = {k: m["other_claims"][k] for k in ("value", "source", "date", "type")}
        ccy = {"reporting": a["reporting_currency"], "price": m["trading_currency"],
               "fx_drift_vs_eur": (a.get("fx") or {}).get("drift_reporting_vs_eur", (a.get("fx") or {}).get("drift_trading_vs_eur", 0.0))}
        fx = m["fx_trading_to_reporting"]["value"]
        facts["reporting_to_price"] = {"value": round(1 / fx, 6), "source": f"1 / fx_trading_to_reporting ({m['fx_trading_to_reporting'].get('source')})",
                                       "date": m["fx_trading_to_reporting"].get("date"), "type": "calc", "user": bal.get("price_multiplier")}
    except FileNotFoundError:
        pass
    facts["debt"]["user"] = bal["debt"]
    facts["cash"]["user"] = bal["cash"]
    rf = {"base_year": 2026}
    if main == "standard":
        rf["base_revenue"] = "TODO"
    else:
        rf["base_ebit"] = "TODO"
        rf["tax"] = d["base"].get("tax", 0.21)
    if main_source != "user":
        for k in ("price", "shares", "debt", "cash", "reporting_to_price"):
            if isinstance(facts.get(k), dict):
                facts[k].pop("user", None)
    doc = {"ticker": cd.name, "as_of": str(dt.date.today()), "main": main, "main_source": main_source, "cross_check": cross,
           "currency": ccy, "facts": facts, "roll_forward": rf, "overrides": [], "contrast": []}
    p.write_text("# Unified DCF inputs (frameworks/dcf.md §Unified). your judgement inputs come from sheet_dcf.yaml;\n"
                 "# only facts, the roll-forward base and explicit overrides live here. contrast = reported, not applied.\n"
                 + yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=120))
    return p


def _serial_filled(p) -> bool:
    """A serial_expanse.yaml copied from the template (zero placeholders) is not a cross-check model."""
    try:
        d = yaml.safe_load(p.read_text()) or {}
        return bool((d.get("base") or {}).get("ebit") or (d.get("base") or {}).get("nopat") or (d.get("base") or {}).get("revenue"))
    except Exception:  # noqa: BLE001
        return False


def check_todo(u: dict) -> list[str]:
    from .draft import count_todos
    return count_todos(u)
