"""Speculative Sleeve Playbook v1 (the user 2026-12-14) - explicit five-scenario model with three lenses.

Inputs: companies/<T>/speculative.yaml (template companies/_TEMPLATE/speculative.yaml). Decision rules: frameworks/speculative_playbook.md.

Per scenario (severe_bear, bear, base, optimistic, multibagger), valued in 2036 (10 years):
    equity_2036   = revenue_2036 x net_margin_2036 x exit_multiple[lens] + net_cash_2036      (or segments / margin_build)
    value_ps_2036 = equity_2036 / (fully_diluted_shares x (1 + further_dilution)) x fx_to_price
    payoff        = value_ps_2036 / price ; annual return = payoff^(1/10) - 1 (+ fx drift for EUR)

Three lenses, same scenarios and inputs; they differ only in weights and (conviction) the exit multiple of fast-growing outcomes:
    evidence   - name-specific weights that start near the reference line; each deviation > 2.5 pts carries a written reason.
                 Used for the add test (a) and the asymmetry ranking (b).
    conviction - your believer weights (default 10/15/30/30/15) and exits up to 30x for outcomes still growing >= 15% in 2036.
                 Every weight above the evidence weight and every exit above the evidence exit is tied to a dated milestone;
                 a missed milestone reverts that setting to the evidence value. Used for sizing.
    reference  - fixed 10/25/40/20/5 with evidence exits (sensitivity line only, not a decision input).

Engine outputs only (never estimated in prose): expected multiple, annual return, P(loss), P(>=3x), P(>=15%/yr), median,
price-implied right-tail weight (optimistic + multibagger) for 1.0x / 2.0x / 15%/yr, price-implied 2036 revenue (break-even,
10%, 15%) at the base case's margin / multiple / dilution, plausibility (2036 value vs the largest company today, market share,
revenue per unit), 2031 checkpoints, milestone status, add test (a)(c) per name and (b) in the sleeve, graduation status.
"""
from __future__ import annotations

import datetime as dt
import json

import yaml

from .io import company_dir
from .legacy import upgrade as _legacy_upgrade

SCENARIOS = ["severe_bear", "bear", "base", "optimistic", "multibagger"]
LEFT, RIGHT = ["severe_bear", "bear", "base"], ["optimistic", "multibagger"]
LABEL = {"severe_bear": "Severe bear", "bear": "Bear", "base": "Base", "optimistic": "Optimistic", "multibagger": "Multibagger"}
REFERENCE = {"severe_bear": 0.10, "bear": 0.25, "base": 0.40, "optimistic": 0.20, "multibagger": 0.05}
CONVICTION_DEFAULT = {"severe_bear": 0.10, "bear": 0.15, "base": 0.30, "optimistic": 0.30, "multibagger": 0.15}
LENSES = ["evidence", "conviction", "reference"]
HORIZON = 10
HURDLE = 0.15
X15 = (1 + HURDLE) ** HORIZON          # payoff equivalent to 15% a year (~4.05x)
MB_MIN_PAYOFF = 3.0                    # "Multibagger" label only when the evidence-lens payoff is >= 3x
EVIDENCE_EXIT_CAP = 22.0               # optimistic / multibagger, mature leader
CONVICTION_EXIT_CAP = 30.0             # only if still growing >= 15% in 2036
DEV_TOL = 0.025                        # evidence deviation from the reference that needs a written reason


class PlaybookError(ValueError):
    pass


def _v(x):
    return x.get("value") if isinstance(x, dict) and "value" in x else x


def load(t: str) -> dict | None:
    p = company_dir(t) / "speculative.yaml"
    return yaml.safe_load(p.read_text()) if p.exists() else None


def _exit(x, lens: str):
    """exit_multiple may be a number or {evidence, conviction, milestones}; reference uses the evidence exit."""
    if isinstance(x, dict) and ("evidence" in x or "conviction" in x):
        if lens == "conviction" and x.get("conviction") is not None:
            return float(_v(x["conviction"]))
        return float(_v(x.get("evidence")))
    return float(_v(x))


def _margin_from_build(b: dict) -> float:
    costs = sum(float(_v(c)) for c in (b.get("costs") or {}).values())
    return (1 - costs) * (1 - float(_v(b.get("tax_rate")) or 0)) - float(_v(b.get("reinvestment_pct")) or 0)


def _margin(o: dict) -> float:
    return float(_v(o["net_margin_2036"])) if o.get("net_margin_2036") is not None else _margin_from_build(o["margin_build"])


# ------------------------------------------------------------------ validation

def validate(d: dict) -> list[str]:
    errs, flags = [], []
    sc = d.get("scenarios") or {}
    miss = [k for k in SCENARIOS if k not in sc]
    if miss:
        errs.append(f"missing scenarios: {miss}")
    st = d.get("start") or {}
    for f in ("price", "shares_fully_diluted", "revenue_2026"):
        if _v(st.get(f)) is None:
            errs.append(f"start.{f} required")
        elif isinstance(st.get(f), dict) and not st[f].get("source"):
            errs.append(f"start.{f} needs a source")
    for k in SCENARIOS:
        o = sc.get(k) or {}
        if not o.get("evidence"):
            errs.append(f"{k}: evidence list required")
        if o.get("revenue_2031") is None:
            errs.append(f"{k}: revenue_2031 checkpoint required")
        if o.get("segments"):
            for sg in o["segments"]:
                if sg.get("revenue_2036") is None or (sg.get("net_margin_2036") is None and not sg.get("margin_build")) \
                        or (sg.get("exit_multiple") is None and o.get("exit_multiple") is None):
                    errs.append(f"{k}/{sg.get('name')}: segment needs revenue_2036, net_margin_2036|margin_build, exit_multiple")
        elif o.get("revenue_2036") is None or (o.get("net_margin_2036") is None and not o.get("margin_build")) or o.get("exit_multiple") is None:
            errs.append(f"{k}: needs revenue_2036 + net_margin_2036|margin_build + exit_multiple, or segments")
        if o.get("dilution") is None and o.get("dilution_pa") is None:
            errs.append(f"{k}: further dilution to 2036 required (dilution = cumulative, or dilution_pa)")
    W = d.get("weights") or {}
    ev = W.get("evidence")
    if not ev:
        errs.append("weights.evidence required (start near the reference 10/25/40/20/5 and justify each deviation)")
    for name, w in (("evidence", ev), ("conviction", W.get("conviction"))):
        if w:
            if set(w) != set(SCENARIOS):
                errs.append(f"weights.{name} must give all five scenarios")
            elif abs(sum(float(_v(x)) for x in w.values()) - 1) > 1e-6:
                errs.append(f"weights.{name} sum to {sum(float(_v(x)) for x in w.values()):.3f}, not 1")
    if errs:
        raise PlaybookError("; ".join(errs))
    # soft flags (framework discipline)
    just = W.get("evidence_justification") or {}
    for k in SCENARIOS:
        dv = float(_v(ev[k])) - REFERENCE[k]
        if abs(dv) > DEV_TOL + 1e-9 and not just.get(k):
            flags.append(f"evidence weight {k} {float(_v(ev[k])):.0%} deviates {dv:+.0%} from the reference without a written reason")
    ms = {m.get("id"): m for m in d.get("milestones") or []}
    conv = W.get("conviction") or CONVICTION_DEFAULT
    links = W.get("conviction_milestones") or {}
    for k in SCENARIOS:
        if float(_v(conv[k])) > float(_v(ev[k])) + 1e-9 and not links.get(k):
            flags.append(f"conviction weight {k} above evidence without a linked milestone (weights.conviction_milestones.{k})")
        for mid in links.get(k) or []:
            if mid not in ms:
                flags.append(f"weights.conviction_milestones.{k}: unknown milestone {mid}")
    for k in SCENARIOS:
        o = sc[k]
        xs = [o] + list(o.get("segments") or [])
        for z in xs:
            x = z.get("exit_multiple")
            if x is None:
                continue
            xe, xc = _exit(x, "evidence"), _exit(x, "conviction")
            nm_ = k + (f"/{z.get('name')}" if z is not o else "")
            if k in RIGHT and xe > EVIDENCE_EXIT_CAP + 1e-9:
                flags.append(f"{nm_}: evidence exit {xe:.0f}x above the {EVIDENCE_EXIT_CAP:.0f}x mature-leader cap")
            if xc > xe + 1e-9:
                g = _v(o.get("growth_2036"))
                if xc > CONVICTION_EXIT_CAP + 1e-9:
                    flags.append(f"{nm_}: conviction exit {xc:.0f}x above the {CONVICTION_EXIT_CAP:.0f}x cap")
                if g is None or float(g) < 0.15:
                    flags.append(f"{nm_}: conviction exit {xc:.0f}x needs growth_2036 >= 15% (given {g})")
                if not (isinstance(x, dict) and x.get("milestones")):
                    flags.append(f"{nm_}: conviction exit above evidence without linked milestones (exit_multiple.milestones)")
        m = o.get("net_margin_2036")
        m = _v(m) if m is not None else (_margin_from_build(o["margin_build"]) if o.get("margin_build") else None)
        if m is not None and m > 0.45:
            flags.append(f"{k}: 2036 net margin {m:.0%} > 45% - needs peer evidence")
    flags += tranche_flags(d.get("tranches"))
    if float(_v(ev["severe_bear"])) < 0.10 - 1e-9 and not just.get("severe_bear"):
        flags.append("severe-bear evidence weight < 10%: speculative names carry a real failure branch")
    return flags


# ------------------------------------------------------------------ step-buy plan (private; 2026-12-22)

def tranche_flags(tr) -> list[str]:
    """tranches: optional list of {planned: weight, done: date | null, trigger: text}. Private (never in the Navigator)."""
    if tr is None:
        return []
    if not isinstance(tr, list):
        return ["tranches must be a list of {planned, done, trigger}"]
    out = []
    for i, x in enumerate(tr, 1):
        if not isinstance(x, dict) or x.get("planned") is None:
            out.append(f"tranches[{i}]: needs planned (weight)")
            continue
        try:
            float(x["planned"])
        except (TypeError, ValueError):
            out.append(f"tranches[{i}]: planned must be a number")
        if x.get("done"):
            try:
                dt.date.fromisoformat(str(x["done"])[:10])
            except ValueError:
                out.append(f"tranches[{i}]: done must be a date")
        elif not x.get("trigger"):
            out.append(f"tranches[{i}]: a pending step needs a trigger")
    return out


def tranche_status(t: str) -> dict | None:
    """{'done', 'n', 'next'} from speculative.yaml tranches, or None when no plan is written."""
    d = load(t) or {}
    tr = d.get("tranches")
    if not isinstance(tr, list) or not tr:
        return None
    done = [x for x in tr if isinstance(x, dict) and x.get("done")]
    nxt = next((x for x in tr if isinstance(x, dict) and not x.get("done")), None)
    return {"done": len(done), "n": len(tr), "next": (nxt or {}).get("trigger"), "next_w": (nxt or {}).get("planned")}


def next_milestone(x: dict | None) -> dict | None:
    """First not-met milestone by date from a playbook result: {'id','by','test','status','days'}."""
    if not x or not x.get("milestones"):
        return None
    today = dt.date.today()
    ms = sorted(((k, m) for k, m in x["milestones"].items() if m.get("status") not in ("met",) and m.get("by")), key=lambda z: z[1]["by"])
    if not ms:
        return {"id": None, "by": None, "test": "all milestones met", "status": "met", "days": None}
    k, m = ms[0]
    return {"id": k, "by": m["by"], "test": m.get("test"), "status": m.get("status"),
            "days": (dt.date.fromisoformat(m["by"]) - today).days, "overdue": m.get("overdue_unassessed")}


# ------------------------------------------------------------------ scenario values

def _milestone_status(d: dict, today: dt.date) -> dict:
    out = {}
    for m in d.get("milestones") or []:
        s = (m.get("status") or "pending").lower()
        by = m.get("by")
        due = bool(by) and dt.date.fromisoformat(str(by)) <= today
        out[m.get("id")] = {"status": s, "due": due, "by": str(by) if by else None, "test": m.get("test"),
                            "supports": m.get("supports"), "overdue_unassessed": due and s == "pending"}
    return out


def _lens_weights(d: dict, lens: str, ms: dict) -> tuple[dict, list[str]]:
    W = d["weights"]
    ev = {k: float(_v(W["evidence"][k])) for k in SCENARIOS}
    if lens == "evidence":
        return ev, []
    if lens == "reference":
        return dict(REFERENCE), []
    cv = {k: float(_v((W.get("conviction") or CONVICTION_DEFAULT)[k])) for k in SCENARIOS}
    links = W.get("conviction_milestones") or {}
    reverted, rk = [], set()
    for k in SCENARIOS:
        if cv[k] > ev[k] and any(ms.get(mid, {}).get("status") == "missed" for mid in links.get(k) or []):
            cv[k] = ev[k]
            rk.add(k)
            reverted.append(f"weight {k} reverted to evidence ({', '.join(links[k])} missed)")
    s = sum(cv.values())
    if reverted and s > 0:
        # the weight freed (or needed) goes pro rata to the scenarios conviction did not raise (reverted ones stay at evidence)
        free = 1 - s
        keep = [k for k in SCENARIOS if k not in rk and cv[k] <= ev[k] + 1e-12] or [k for k in SCENARIOS if k not in rk]
        base = sum(cv[k] for k in keep) or 1
        for k in keep:
            cv[k] += free * cv[k] / base
    return cv, reverted


def _scenario_value(o: dict, st: dict, lens: str, ms: dict) -> dict:
    nc = _v(o.get("net_cash_2036"))
    nc = float(nc) if nc is not None else float(_v(st.get("net_cash")) or 0)
    reverted = []

    def ex(x):
        if lens == "conviction" and isinstance(x, dict) and any(ms.get(mid, {}).get("status") == "missed" for mid in x.get("milestones") or []):
            reverted.append("exit reverted to evidence (milestone missed)")
            return _exit(x, "evidence")
        return _exit(x, lens)
    if o.get("segments"):
        segs, rev, val, earn = [], 0.0, 0.0, 0.0
        for sg in o["segments"]:
            r_ = float(_v(sg["revenue_2036"]))
            m_ = _margin(sg)
            x_ = ex(sg.get("exit_multiple") if sg.get("exit_multiple") is not None else o["exit_multiple"])
            segs.append({"name": sg.get("name"), "revenue_2036": r_, "net_margin_2036": m_, "exit_multiple": x_, "value_2036": r_ * m_ * x_})
            rev += r_
            val += r_ * m_ * x_
            earn += r_ * m_
        return {"revenue_2036": rev, "net_margin_2036": earn / rev if rev else None, "exit_multiple": val / earn if earn else None,
                "equity_2036": val + nc, "net_cash_2036": nc, "segments": segs, "reverted": reverted}
    rev = float(_v(o["revenue_2036"]))
    m = _margin(o)
    x = ex(o["exit_multiple"])
    out = {"revenue_2036": rev, "net_margin_2036": m, "exit_multiple": x, "equity_2036": rev * m * x + nc, "net_cash_2036": nc, "reverted": reverted}
    if o.get("margin_build"):
        out["margin_build"] = o["margin_build"]
    return out


def _dilution(o: dict) -> float:
    if o.get("dilution") is not None:
        return float(_v(o["dilution"]))
    return (1 + float(_v(o["dilution_pa"]))) ** HORIZON - 1


def _right_tail_needed(rows: dict, w: dict, target: float) -> float | None:
    """combined optimistic+multibagger weight (right-tail mix and left mix kept) giving the target expected multiple."""
    lw, rw = sum(w[k] for k in LEFT), sum(w[k] for k in RIGHT)
    if lw <= 0 or rw <= 0:
        return None
    L = sum(w[k] * rows[k]["payoff"] for k in LEFT) / lw
    R = sum(w[k] * rows[k]["payoff"] for k in RIGHT) / rw
    if R <= L:
        return None
    x = (target - L) / (R - L)
    return max(0.0, x) if x <= 1 else None          # None = above 100%: even a certain right tail falls short


def _stats(rows: dict, w: dict, drift: float) -> dict:
    ep = sum(w[k] * rows[k]["payoff"] for k in SCENARIOS)
    acc, med = 0.0, None
    for k in sorted(SCENARIOS, key=lambda k: rows[k]["payoff"]):
        acc += w[k]
        if acc >= 0.5 and med is None:
            med = k
    cagr = (lambda x: (x ** (1 / HORIZON)) * (1 + drift) - 1 if x > 0 else -1.0)
    return {"weights": w, "expected_multiple": ep, "annual_return": cagr(ep), "median": med, "median_payoff": rows[med]["payoff"],
            "median_return": cagr(rows[med]["payoff"]),
            "p_loss": sum(w[k] for k in SCENARIOS if rows[k]["payoff"] < 1.0),
            "p_loss_gt_50": sum(w[k] for k in SCENARIOS if rows[k]["payoff"] < 0.5),
            "p_ge_3x": sum(w[k] for k in SCENARIOS if rows[k]["payoff"] >= 3.0),
            "p_ge_15pct": sum(w[k] for k in SCENARIOS if rows[k]["payoff"] >= X15 / (1 + drift) ** HORIZON - 1e-12),
            "right_tail_weight": sum(w[k] for k in RIGHT),
            "right_tail_needed_1x": _right_tail_needed(rows, w, 1.0), "right_tail_needed_2x": _right_tail_needed(rows, w, 2.0),
            "right_tail_needed_15pct": _right_tail_needed(rows, w, X15 / (1 + drift) ** HORIZON)}


# ------------------------------------------------------------------ run

def run(t: str, d: dict | None = None, write: bool = True, today: dt.date | None = None) -> dict:
    d = d or load(t)
    if d is None:
        raise PlaybookError(f"{t}: no speculative.yaml (copy companies/_TEMPLATE/speculative.yaml)")
    flags = validate(d)
    today = today or dt.date.today()
    st, sc = d["start"], d["scenarios"]
    price = float(_v(st["price"]))
    sh0 = float(_v(st["shares_fully_diluted"]))
    fx = float(_v(st.get("reporting_to_price")) or 1.0)
    drift = float(_v(d.get("fx_drift_vs_eur")) or 0.0)
    rev26 = float(_v(st["revenue_2026"]))
    rev27 = _v(st.get("revenue_2027_consensus"))
    ms = _milestone_status(d, today)
    lenses, by_lens_rows = {}, {}
    for lens in LENSES:
        w, rev_notes = _lens_weights(d, lens, ms)
        rows = {}
        for k in SCENARIOS:
            o = sc[k]
            v = _scenario_value(o, st, lens, ms)
            dil = _dilution(o)
            sh = sh0 * (1 + dil)
            vps = max(0.0, v["equity_2036"]) / sh * fx
            pay = vps / price
            rows[k] = {**v, "probability": w[k], "dilution": dil, "shares_2036": sh, "value_ps_2036": vps, "payoff": pay,
                       "annual_return": (pay ** (1 / HORIZON)) * (1 + drift) - 1 if pay > 0 else -1.0,
                       "revenue_2031": float(_v(o["revenue_2031"])), "growth_2036": _v(o.get("growth_2036")),
                       "revenue_cagr_2026_36": (v["revenue_2036"] / rev26) ** (1 / HORIZON) - 1 if rev26 > 0 else None,
                       "revenue_cagr_2026_31": (float(_v(o["revenue_2031"])) / rev26) ** 0.2 - 1 if rev26 > 0 else None}
        by_lens_rows[lens] = rows
        lenses[lens] = {**_stats(rows, w, drift), "reverted": rev_notes + sorted({n for r in rows.values() for n in r["reverted"]})}
    ER = by_lens_rows["evidence"]
    # price-implied 2036 revenue at the base case's margin / multiple / dilution / net cash (evidence exits)
    b = ER["base"]

    def rev_needed(target):
        if not b["net_margin_2036"] or not b["exit_multiple"]:
            return None
        tgt_ps = price * (((1 + target) / (1 + drift)) ** HORIZON)
        r = (tgt_ps * b["shares_2036"] / fx - b["net_cash_2036"]) / (b["net_margin_2036"] * b["exit_multiple"])
        return r if r > 0 else 0.0
    implied_rev = {}
    for key, tg in (("breakeven", 0.0), ("10pct", 0.10), ("15pct", 0.15)):
        r = rev_needed(tg)
        implied_rev[key] = {"revenue_2036": r,
                            "cagr_from_2026": (r / rev26) ** (1 / HORIZON) - 1 if r and rev26 > 0 else None,
                            "cagr_from_2027": (r / float(rev27)) ** (1 / (HORIZON - 1)) - 1 if r and rev27 else None}
    pricing_success = (b["payoff"] < 1.0)
    # plausibility (optimistic / multibagger, evidence and conviction values)
    P = d.get("plausibility") or {}
    big = _v(P.get("largest_company_value_today"))
    mkt = _v(P.get("market_2036"))
    units0 = _v(st.get("units_today"))
    plaus = {}
    for k in RIGHT:
        o = sc[k]
        row = {"equity_2036_evidence": ER[k]["equity_2036"], "equity_2036_conviction": by_lens_rows["conviction"][k]["equity_2036"],
               "market_share_2036": (ER[k]["revenue_2036"] / float(mkt)) if mkt else None,
               "vs_largest_company_today": (by_lens_rows["conviction"][k]["equity_2036"] / float(big)) if big else None}
        u36 = _v(o.get("units_2036"))
        if u36 and units0:
            row["revenue_per_unit_2036"] = ER[k]["revenue_2036"] / float(u36)
            row["revenue_per_unit_today"] = rev26 / float(units0)
        plaus[k] = row
        if big and row["vs_largest_company_today"] and row["vs_largest_company_today"] > 1.0 and not d.get("plausibility_justification"):
            flags.append(f"{k}: 2036 equity value is {row['vs_largest_company_today']:.1f}x the largest company today - write plausibility_justification")
    if not big:
        flags.append("plausibility.largest_company_value_today missing (needed for the plausibility check)")
    # multibagger label: only if the evidence-lens payoff is >= 3x
    has_mb = ER["multibagger"]["payoff"] >= MB_MIN_PAYOFF
    labels = dict(LABEL)
    if not has_mb:
        labels["multibagger"] = "Optimistic II"
        flags.append(f"top scenario pays {ER['multibagger']['payoff']:.2f}x (< 3x): reported as a second optimistic case, no multibagger case")
    # milestones and add test (a) + (c); (b) needs the sleeve
    due = [m for m in ms.values() if m["due"]]
    c_ok = all(m["status"] == "met" for m in due)
    overdue = [mid for mid, m in ms.items() if m["overdue_unassessed"]]
    if overdue:
        flags.append(f"milestones due but not assessed: {', '.join(overdue)}")
    ev = lenses["evidence"]
    add = {"a_evidence_gt_1x": ev["expected_multiple"] > 1.0, "c_milestones_met": c_ok,
           "c_due": [mid for mid, m in ms.items() if m["due"]], "b_first_on_asymmetry": None}
    # graduation
    G = d.get("graduation") or {}
    q = _v(G.get("owner_fcf_positive_quarters"))
    listed = G.get("listed_since")
    years_listed = (today - dt.date.fromisoformat(str(listed))).days / 365.25 if listed else None
    prev = latest(t)
    base_central_now = ev["median"] == "base"
    base_central_prev = bool(prev and (prev.get("lenses") or {}).get("evidence", {}).get("median") == "base")
    grad = {"owner_fcf_4q": (q is not None and float(q) >= 4), "base_central_two_reviews": base_central_now and base_central_prev,
            "listed_3y": (years_listed is not None and years_listed >= 3), "years_listed": years_listed}
    grad["graduates"] = all(grad[k] for k in ("owner_fcf_4q", "base_central_two_reviews", "listed_3y"))
    # compatibility block (dashboard, rank, sleeve basket): evidence lens is the decision lens
    rows_compat = {k: {"probability": ER[k]["probability"], "payoff": ER[k]["payoff"], "revenue_y10": ER[k]["revenue_2036"],
                       "equity_y10": ER[k]["equity_2036"], "value_ps_y10": ER[k]["value_ps_2036"], "cagr_10y_eur": ER[k]["annual_return"],
                       "margin_y10": ER[k]["net_margin_2036"], "exit_multiple": ER[k]["exit_multiple"]} for k in SCENARIOS}
    gn_ = _v(d.get("growth_now"))
    lens_compat = {"growth_now": float(gn_) if gn_ is not None else None,
                   "growth_needed_breakeven": implied_rev["breakeven"]["cagr_from_2026"], "growth_needed_hurdle": implied_rev["15pct"]["cagr_from_2026"],
                   "growth_success_case": ER["base"]["revenue_cagr_2026_36"], "success_margin_y10": b["net_margin_2036"], "success_multiple": b["exit_multiple"],
                   "upside_x": ER["multibagger"]["payoff"], "downside_loss": 1 - ER["severe_bear"]["payoff"],
                   "asymmetry": (ER["multibagger"]["payoff"] - 1) / max(1 - ER["severe_bear"]["payoff"], 1e-9),
                   "evidence_seen": sum(str(e).lower().startswith("seen") for k in RIGHT + ["base"] for e in sc[k].get("evidence") or []),
                   "evidence_must": sum(str(e).lower().startswith("must be true") for k in RIGHT + ["base"] for e in sc[k].get("evidence") or [])}
    lens_compat["progress"] = (lens_compat["evidence_seen"] / (lens_compat["evidence_seen"] + lens_compat["evidence_must"])
                               if lens_compat["evidence_seen"] and lens_compat["evidence_must"] else None)
    res = {"ticker": t, "as_of": str(today), "model": "playbook_v1", "horizon_years": HORIZON, "price": price,
           "currency": d.get("price_currency"), "scenario_keys": SCENARIOS, "labels": labels, "has_multibagger": has_mb,
           "lenses": lenses, "scenarios": by_lens_rows, "implied_revenue_2036": implied_rev, "price_pricing_success": pricing_success,
           "plausibility": plaus, "milestones": ms, "add_test": add, "graduation": grad,
           "falsification": d.get("falsification") or [], "thesis_breaks": d.get("thesis_breaks") or [],
           "external": d.get("external") or [], "changelog": d.get("changelog") or [],
           # compatibility (evidence lens)
           "outcomes": rows_compat, "top_key": "multibagger", "expected_payoff": ev["expected_multiple"], "cagr_10y_eur": ev["annual_return"],
           "median_outcome": ev["median"], "median_cagr_10y_eur": ev["median_return"], "multibagger_payoff": ER["multibagger"]["payoff"],
           "multibagger_probability": ER["multibagger"]["probability"], "p_loss": ev["p_loss"], "p_loss_gt_50": ev["p_loss_gt_50"],
           "implied_multibagger_p_for_hurdle": ev["right_tail_needed_15pct"], "implied_multibagger_p_for_breakeven": ev["right_tail_needed_1x"],
           "lens": lens_compat, "evidence_score": _v(d.get("evidence_score")), "thesis_health": d.get("thesis_health"),
           "flags": flags, "inputs": d}
    res["thesis_prev"] = (prev or {}).get("thesis_health")
    if write:
        rd = company_dir(t) / "runs" / f"{today}_speculative"
        i = 2
        while rd.exists():
            rd = company_dir(t) / "runs" / f"{today}_speculative_{i}"
            i += 1
        rd.mkdir(parents=True)
        (rd / "results.json").write_text(json.dumps(res, indent=2, default=str))
        (rd / "report.md").write_text(__import__("expanse.alias", fromlist=["display"]).display(report_md(res)))
        res["run_dir"] = str(rd)
    return res


def latest(t: str) -> dict | None:
    rd = company_dir(t) / "runs"
    if not rd.exists():
        return None
    ds = sorted(p for p in rd.iterdir() if "_speculative" in p.name and (p / "results.json").exists())
    return _legacy_upgrade(json.loads((ds[-1] / "results.json").read_text())) if ds else None


# ------------------------------------------------------------------ report (playbook §8 template)

def report_md(r: dict) -> str:
    f0 = lambda x: f"{x:.0%}" if x is not None else "n/a"  # noqa: E731
    f1 = lambda x: f"{x:.1%}" if x is not None else "n/a"  # noqa: E731
    fx = lambda x: f"{x:.2f}x" if x is not None else "n/a"  # noqa: E731
    L = [f"# {r['ticker']} — speculative sleeve, playbook model ({r['as_of']})", "",
         f"Price {r['price']:,.2f} {r.get('currency') or ''}. Horizon 2036 (10 years). Decision lens for adds = evidence; sizing = conviction; "
         "reference line = sensitivity only.", "",
         "## Lenses", "", "| Item | Evidence | Conviction | Reference (10/25/40/20/5) |", "|---|---|---|---|"]
    Lz = r["lenses"]
    def row(name, fn):
        L.append(f"| {name} | " + " | ".join(fn(Lz[x]) for x in LENSES) + " |")
    row("Weights (SB/B/Base/Opt/MB)", lambda z: "/".join(f"{100 * z['weights'][k]:.0f}" for k in SCENARIOS))
    row("Expected multiple", lambda z: fx(z["expected_multiple"]))
    row("Annual return", lambda z: f1(z["annual_return"]))
    row("Median scenario", lambda z: f"{r['labels'][z['median']]} ({fx(z['median_payoff'])})")
    row("P(loss)", lambda z: f0(z["p_loss"]))
    row("P(≥3x)", lambda z: f0(z["p_ge_3x"]))
    row("P(≥15%/yr)", lambda z: f0(z["p_ge_15pct"]))
    row("Right-tail weight (Opt+MB)", lambda z: f0(z["right_tail_weight"]))
    row("Right tail needed for 1.0x", lambda z: f0(z["right_tail_needed_1x"]) if z["right_tail_needed_1x"] is not None else ">100%")
    row("Right tail needed for 2.0x", lambda z: f0(z["right_tail_needed_2x"]) if z["right_tail_needed_2x"] is not None else ">100%")
    row("Right tail needed for 15%/yr", lambda z: f0(z["right_tail_needed_15pct"]) if z["right_tail_needed_15pct"] is not None else ">100%")
    rv = [x for z in Lz.values() for x in z.get("reverted") or []]
    if rv:
        L += ["", "Reverted conviction settings: " + "; ".join(rv)]
    for lens in ("evidence", "conviction"):
        L += ["", f"## Scenarios · {lens} lens", "",
              "| Scenario | P | Rev 2031 | Rev 2036 | Net margin | Exit | Dilution | Net cash 2036 | Value/sh 2036 | Payoff | Annual |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        for k in SCENARIOS:
            o = r["scenarios"][lens][k]
            L.append(f"| {r['labels'][k]} | {f0(o['probability'])} | {o['revenue_2031']:,.0f} | {o['revenue_2036']:,.0f} | {f1(o['net_margin_2036'])} | "
                     f"{o['exit_multiple']:.1f}x | +{o['dilution']:.0%} | {o['net_cash_2036']:,.0f} | {o['value_ps_2036']:,.2f} | {fx(o['payoff'])} | {f1(o['annual_return'])} |")
            for sg in o.get("segments") or []:
                L.append(f"| ↳ {sg['name']} | | | {sg['revenue_2036']:,.0f} | {f1(sg['net_margin_2036'])} | {sg['exit_multiple']:.1f}x | | | value {sg['value_2036']:,.0f} | | |")
    ir = r["implied_revenue_2036"]
    L += ["", "## What the price needs (base case margin, multiple, dilution)", ""]
    for key, nm_ in (("breakeven", "break-even"), ("10pct", "10%/yr"), ("15pct", "15%/yr")):
        z = ir[key]
        L.append(f"- {nm_}: 2036 revenue {z['revenue_2036']:,.0f} → {f1(z['cagr_from_2026'])}/yr from 2026, {f1(z['cagr_from_2027'])}/yr from 2027 consensus"
                 if z["revenue_2036"] is not None else f"- {nm_}: n/a")
    if r["price_pricing_success"]:
        L.append("- **Break-even already needs more than the base case: the price is pricing success.** The position is a bet that the "
                 "right-tail probability is higher than the price implies.")
    L += ["", "## Plausibility (optimistic / multibagger)", ""]
    for k, z in r["plausibility"].items():
        L.append(f"- {r['labels'][k]}: 2036 equity {z['equity_2036_evidence']:,.0f} (evidence) / {z['equity_2036_conviction']:,.0f} (conviction); "
                 f"vs largest company today {fx(z['vs_largest_company_today'])}; market share 2036 {f0(z['market_share_2036'])}"
                 + (f"; revenue per unit {z['revenue_per_unit_today']:,.2f} → {z['revenue_per_unit_2036']:,.2f}" if z.get("revenue_per_unit_2036") else ""))
    L += ["", "## Milestones tied to conviction settings", ""]
    for mid, m in r["milestones"].items():
        L.append(f"- **{mid}** by {m['by']}: {m['test']} → supports {m.get('supports')} · status **{m['status']}**" + (" (due)" if m["due"] else ""))
    L += ["", "## Falsification (next two quarters)", ""] + [f"- {x}" for x in r["falsification"]]
    L += ["", "## Thesis-break triggers (sell, not trim)", ""] + [f"- {x}" for x in r["thesis_breaks"]]
    a = r["add_test"]
    L += ["", "## Add test (fresh money)", "",
          f"- (a) evidence expected multiple > 1.0x: **{'pass' if a['a_evidence_gt_1x'] else 'fail'}** ({fx(Lz['evidence']['expected_multiple'])})",
          f"- (b) first on asymmetry in the sleeve: {('pass' if a['b_first_on_asymmetry'] else 'fail') if a['b_first_on_asymmetry'] is not None else 'see the sleeve run'}",
          f"- (c) milestones due so far met: **{'pass' if a['c_milestones_met'] else 'fail'}** (due: {', '.join(a['c_due']) or 'none'})"]
    g = r["graduation"]
    L += ["", "## Graduation", "", f"- owner FCF positive 4 quarters: {g['owner_fcf_4q']} · base case central two reviews: {g['base_central_two_reviews']} · "
          f"listed ~3 years: {g['listed_3y']} → **{'graduates' if g['graduates'] else 'stays in the sleeve'}**"]
    if r["external"]:
        L += ["", "## External models (inputs only)", ""] + [f"- {x}" for x in r["external"]]
    if r["flags"]:
        L += ["", "## Flags", ""] + [f"- {x}" for x in r["flags"]]
    for k in SCENARIOS:
        o = r["inputs"]["scenarios"][k]
        L += ["", f"## {r['labels'][k]}", str(o.get("description") or "")] + [f"- {e}" for e in o.get("evidence") or []]
    if r["changelog"]:
        L += ["", "## Change log", ""] + [f"- {x}" for x in r["changelog"]]
    return "\n".join(L) + "\n"


def pbstress(t: str, cases: list[str]) -> list[str]:
    """In-memory stress of the speculative playbook (2026-12-22, for the bull / red agents): each case is
    'path=value;path=value' on speculative.yaml (dotted paths, YAML values), e.g. "weights.evidence.multibagger=0.10;
    weights.evidence.base=0.30" or "scenarios.base.exit_multiple=24". Nothing is written."""
    import copy
    import yaml as _y
    d0 = load(t)
    if d0 is None:
        raise PlaybookError(f"{t}: no speculative.yaml")
    r0 = run(t, copy.deepcopy(d0), write=False)
    f = lambda r: (r["lenses"]["evidence"]["expected_multiple"], r["lenses"]["evidence"]["annual_return"], r["lenses"]["conviction"]["expected_multiple"])  # noqa: E731
    e0, a0, c0 = f(r0)
    out = [f"{t} playbook base: evidence {e0:.2f}x ({a0 * 100:+.1f}%/yr 10y) | conviction {c0:.2f}x"]
    cum = copy.deepcopy(d0)
    for case in cases:
        d = copy.deepcopy(d0)
        for part in case.split(";"):
            k, v = part.split("=", 1)
            for dd in (d, cum):
                node = dd
                ks = k.strip().split(".")
                for x in ks[:-1]:
                    node = node[int(x)] if isinstance(node, list) else node.setdefault(x, {})
                val = _y.safe_load(v)
                last = ks[-1]
                if isinstance(node, list):
                    node[int(last)] = val
                elif isinstance(node.get(last), dict) and "value" in node[last] and not isinstance(val, dict):
                    node[last]["value"] = val
                else:
                    node[last] = val
        try:
            e1, a1, c1 = f(run(t, d, write=False))
            out.append(f"  {case}: evidence {e1:.2f}x ({e1 - e0:+.2f}x; {a1 * 100:+.1f}%/yr) | conviction {c1:.2f}x ({c1 - c0:+.2f}x)")
        except Exception as ex:  # noqa: BLE001
            out.append(f"  {case}: ERROR {type(ex).__name__}: {ex}")
    if len(cases) > 1:
        e1, a1, c1 = f(run(t, cum, write=False))
        out.append(f"  ALL cumulative: evidence {e1:.2f}x ({e1 - e0:+.2f}x) | conviction {c1:.2f}x ({c1 - c0:+.2f}x)")
    return out
