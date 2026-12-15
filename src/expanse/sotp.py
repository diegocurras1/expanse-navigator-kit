"""Sum-of-the-parts model (2026-12-15, You: ACME two-part model = commerce as an operating business + Acme credit
valued with the bank model's logic).

unified.yaml:
    cio_parts:
      - {name: commerce, model: standard, source: expanse, file: commerce_expanse.yaml,
         facts: {debt: .., cash: .., other_claims: ..}}          # corporate debt / cash live in the operating part only
      - {name: credit, model: equity, source: bank, file: bank.yaml,
         facts: {debt: 0, cash: 0, other_claims: 0}}             # credit funding is operating (inside the bank projection)
    contrast:
      - {name: two-part model, apply: [{key: parts, value: on}], proposed: true}

value per share = Σ part equity value / shares (each part discounted at its own rate: operating part at its WACC, credit
part at the cost of equity); flows per share = Σ part flows (−price once at t0). implied_irr / long-run return = the flat
rate at which Σ parts = price. Overrides without a `model:` go to the operating (standard) part; `bank.*` keys and
overrides with `model: <part name>` go to that part.
"""
from __future__ import annotations

import copy

import numpy as np

from .io import company_dir, load_yaml


class SumModel:
    layout = "sotp"
    method = "sum_of_parts"

    def __init__(self, parts: list[tuple[str, object]], u: dict, source: str = "parts"):
        self.parts = parts
        self.u, self.source = u, source
        m0 = parts[0][1]
        self.price, self.shares, self.mult = m0.price, m0.shares, m0.mult
        self.N = max(m.N for _, m in parts)
        self.base_year = m0.base_year
        self.tgr = max(m.tgr for _, m in parts)
        self.W1 = m0.W1
        self.wacc_detail = {"wacc": m0.W1, "method": "sum of parts",
                            "parts": {n: {"rate": m.W1, "detail": m.wacc_detail} for n, m in parts}}
        self.debt = sum(m.debt for _, m in parts)
        self.cash = sum(m.cash for _, m in parts)
        self.claims = sum(m.claims for _, m in parts)
        self.d = {"layout": "sotp", "parts": [n for n, _ in parts]}

    def value(self, pa=0.0, pb=0.0, wacc: float | None = None, **_) -> dict:
        rs = [(n, m, m.value(pa, pb, wacc=wacc)) for n, m in self.parts]
        vps = sum(r["value_ps"] for _, _, r in rs)
        return {"value_ps": vps, "parts": rs,
                "parts_value_ps": {n: r["value_ps"] for n, _, r in rs},
                "ev": sum(r["ev"] for _, _, r in rs)}       # sum of part EV / equity-flow values (mixed basis; info only)

    def flows(self, r: dict, N: int, price: float) -> np.ndarray:
        cf = sum(m.flows(rr, N, 0.0) for _, m, rr in r["parts"])
        cf = np.array(cf, float)
        cf[:, 0] = -price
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


def _part_u(u: dict, p: dict) -> dict:
    ux = copy.deepcopy(u)
    for k, v in (p.get("facts") or {}).items():
        ux["facts"][k] = {**ux["facts"][k], "value": v} if isinstance(ux["facts"].get(k), dict) else {"value": v}
    for k, v in (p.get("roll_forward") or {}).items():
        ux["roll_forward"][k] = v
    return ux


def load_standard_file(t: str, fname: str) -> dict:
    """Standard-structure inputs from companies/<T>/<fname> (same schema as standard_expanse.yaml)."""
    from .unified import load_standard_expanse
    return load_standard_expanse(t, fname)


def build_sum(t: str, u: dict, ovs: list[dict]) -> SumModel:
    """Build the SumModel from u['cio_parts']. ovs: override dicts (already stripped of fact./roll. keys)."""
    from . import bank as BK
    from .equity_models import EquityModel
    from .unified import Model, apply_equity_overrides, apply_overrides
    specs = u.get("cio_parts") or []
    if not specs:
        raise ValueError("parts=on needs unified.yaml cio_parts")
    op = next((p["name"] for p in specs if p["model"] == "standard"), specs[0]["name"])
    names = {p["name"] for p in specs}
    route = {p["name"]: [] for p in specs}
    ignored = []
    for o in ovs:
        if o["key"] == "parts":
            continue
        tgt = o.get("model") if o.get("model") in names else None
        if tgt is None and o["key"].startswith("bank."):
            tgt = next(p["name"] for p in specs if p.get("source") == "bank")
        if tgt is None:
            # an override written for your single-model sheet (no part named): not applied to the parts, whose inputs
            # are built separately; reported so it is visible. Target a part with `model: <part>` (ustress: key=v@commerce).
            ignored.append(o)
            continue
        route[tgt].append(o)
    parts, std_wacc = [], None
    for p in specs:
        ux = _part_u(u, p)
        if p["model"] == "standard":
            d = load_standard_file(t, p["file"])
            d = apply_overrides(d, [o for o in route[p["name"]]])
            ux["roll_forward"]["base_revenue"] = {"value": d["base"]["revenue"]}
            m = Model(d, ux, p.get("source", "expanse"))
            std_wacc = d["wacc"]
        elif p["model"] == "equity" and p.get("source") == "bank":
            b = load_yaml(company_dir(t) / p.get("file", "bank.yaml"))
            b = BK.apply_overrides(b, [o for o in route[p["name"]] if o["key"].startswith("bank.")])
            se = {"wacc": dict(std_wacc or (b.get("valuation") or {}).get("cost_of_equity") or {})}
            d = BK.build_equity(t, b, ux, se, N=int(p.get("horizon", 30)))
            d = apply_equity_overrides(d, [o for o in route[p["name"]] if not o["key"].startswith("bank.")])
            m = EquityModel(d, ux, "bank")
        else:
            raise ValueError(f"unsupported part {p}")
        parts.append((p["name"], m))
    sm = SumModel(parts, u)
    sm.ignored = ignored
    return sm


def parts_on(ovs: list[dict]) -> bool:
    return any(o["key"] == "parts" and o.get("value") in (True, "on", 1) for o in ovs or [])


def parts_detail(sm: SumModel) -> dict:
    """Per-part base-case values (value/share, discount rate) for the report."""
    z = np.array([0.0])
    out = {}
    for n, m in sm.parts:
        r = m.value(z, z)
        out[n] = {"value_ps": float(r["value_ps"][0]), "rate": float(m.W1), "layout": m.layout, "source": m.source,
                  "debt": m.debt, "cash": m.cash}
    return out
