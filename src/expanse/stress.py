"""Stress-test assumptions without touching the saved file.

    uv run expanse stress EXMP "drivers.ebit_margin.y5=0.10" "scenarios.bear.probability=0.35,scenarios.base.probability=0.45"

Each positional argument is one test case: comma-separated `dotted.path=value` edits applied to an in-memory
copy. Every case is run on its own against the baseline, and all cases are then run together (cumulative).
Lists are indexed by position (`exit.premiums.0.value=0.05`).
"""
from __future__ import annotations

import copy

import yaml

from .io import company_dir, load_yaml
from .schema import Assumptions
from .scenarios import run_valuation


def _set(d, path: str, val):
    keys = path.split(".")
    cur = d
    for k in keys[:-1]:
        cur = cur[int(k)] if isinstance(cur, list) else cur.setdefault(k, {})
    last = keys[-1]
    if isinstance(cur, list):
        cur[int(last)] = val
    else:
        cur[last] = val


def _apply(d, case: str):
    for part in case.split(","):
        path, raw = part.split("=", 1)
        _set(d, path.strip(), yaml.safe_load(raw))


def _run(d):
    r = run_valuation(Assumptions.model_validate(d))
    return (r.weighted["central"]["cagr_5y_eur"], r.monte_carlo["p_gt_hurdle_5y"], r.monte_carlo["p_loss_5y"])


def stress(ticker: str, cases: list[str]) -> list[str]:
    base = load_yaml(company_dir(ticker) / "assumptions.yaml")
    out = []
    c, p, l = _run(base)
    out.append(f"baseline: central 5y EUR {c:.1%} | P(>15%) {p:.0%} | P(loss) {l:.0%}")
    cum = copy.deepcopy(base)
    for case in cases:
        d = copy.deepcopy(base)
        try:
            _apply(d, case)
            c2, p2, l2 = _run(d)
            out.append(f"[{case}] central {c2:.1%} ({(c2 - c) * 100:+.1f}pt) | P(>15%) {p2:.0%} | P(loss) {l2:.0%}")
            _apply(cum, case)
        except Exception as e:  # noqa: BLE001
            out.append(f"[{case}] ERROR: {str(e)[:300]}")
    if any("market.price" in c for c in cases):
        out.append("note: a price change also moves the central exit (it blends the DCF multiple 50/50 with TODAY's market "
                   "multiple, calibration v2), so the central 5y moves less than the pure DCF; see the strict case for the full repricing")
    if len(cases) > 1:
        try:
            c3, p3, l3 = _run(cum)
            out.append(f"[ALL CUMULATIVE] central {c3:.1%} ({(c3 - c) * 100:+.1f}pt) | P(>15%) {p3:.0%} | P(loss) {l3:.0%}")
        except Exception as e:  # noqa: BLE001
            out.append(f"[ALL CUMULATIVE] ERROR: {str(e)[:300]}")
    return out
