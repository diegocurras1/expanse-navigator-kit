"""Quality score (0–100) and ranking scores."""
from __future__ import annotations

from .schema import FACTORS, Quality


# v2 (2026-12-01): map the weighted average factor score onto a compounder-relative 0–100 scale.
# Anchors: 1 → 0, 2 → 25, 3 → 55, 3.5 → 70, 4 → 80, 4.5 → 90, 5 → 100. A solid all-round business (3.5 everywhere) ≈ 70;
# proven compounders (≈4.0–4.4) ≈ 80–88. Ranking formula (central + 0.1 × (Q − 80)) unchanged.
Q_ANCHORS = [(1.0, 0.0), (2.0, 25.0), (3.0, 55.0), (3.5, 70.0), (4.0, 80.0), (4.5, 90.0), (5.0, 100.0)]


def raw_average(q: Quality) -> float:
    w = sum(q.factors[f].weight for f in FACTORS)
    return sum(q.factors[f].weight * q.factors[f].score for f in FACTORS) / w


def scale(avg: float) -> float:
    for (x0, y0), (x1, y1) in zip(Q_ANCHORS, Q_ANCHORS[1:]):
        if avg <= x1:
            return y0 + (y1 - y0) * (avg - x0) / (x1 - x0)
    return 100.0


def quality_score(q: Quality) -> float:
    return scale(raw_average(q))


def quality_score_v1(q: Quality) -> float:
    """Legacy linear mapping (kept for comparison)."""
    return 100 * (raw_average(q) - 1) / 4


def ranking_score(central_cagr: float, Q: float) -> float:
    """Core/satellite: central CAGR in percentage points + 0.1 × (Q − 80)."""
    return 100 * central_cagr + 0.1 * (Q - 80)


def speculative_score(pw_cagr_incl_multibagger: float, evidence_strength: float, thesis_health: float) -> float:
    """Speculative sleeve: prob-weighted CAGR incl. multibagger (pp) + 5×evidence + 3×thesis health."""
    if not (0 <= evidence_strength <= 1 and 0 <= thesis_health <= 1):
        raise ValueError("evidence_strength and thesis_health must be in [0, 1]")
    return 100 * pw_cagr_incl_multibagger + 5 * evidence_strength + 3 * thesis_health


def quality_table(q: Quality) -> list[dict]:
    return [{"factor": f, "score": q.factors[f].score, "weight": q.factors[f].weight,
             "evidence": "; ".join(e.text for e in q.factors[f].evidence)} for f in FACTORS]
