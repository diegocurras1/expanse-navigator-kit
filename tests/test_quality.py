import pytest

from expanse.quality import speculative_score, quality_score, ranking_score
from expanse.schema import FACTORS, Quality


def _q(score):
    return Quality.model_validate({
        "ticker": "T", "as_of": "2026-11-22", "moat_sentence": "Two-sided network.", "moat_trend": "stable",
        "factors": {f: {"score": score, "evidence": [{"text": "x", "type": "reported", "source": "s"}],
                        "why_not_higher": "a", "why_not_lower": "b"} for f in FACTORS},
    })


def test_quality_anchors():
    assert quality_score(_q(1)) == 0
    assert quality_score(_q(3)) == 55
    assert quality_score(_q(3.5)) == 70
    assert quality_score(_q(4)) == 80
    assert quality_score(_q(5)) == 100
    assert quality_score(_q(4.5)) == pytest.approx(90)


def test_ranking_formula():
    assert ranking_score(0.15, 80) == pytest.approx(15.0)
    assert ranking_score(0.12, 90) == pytest.approx(13.0)


def test_speculative_score():
    assert speculative_score(0.20, 0.5, 1.0) == pytest.approx(25.5)


def test_evidence_required():
    with pytest.raises(Exception):
        Quality.model_validate({
            "ticker": "T", "as_of": "2026-11-22", "moat_sentence": "x", "moat_trend": "stable",
            "factors": {f: {"score": 3, "evidence": [], "why_not_higher": "a", "why_not_lower": "b"} for f in FACTORS},
        })
