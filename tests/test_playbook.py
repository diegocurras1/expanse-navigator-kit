import datetime as dt

import pytest

from expanse import playbook as P


def _example(conv=None):
    """Worked example (price 121.64, 17.8bn fully diluted shares, net cash ignored)."""
    def sc(rev, m, x, dil, xc=None, ms=None, g=None):
        ex = {"evidence": x, "conviction": xc, "milestones": ms} if xc else x
        return {"revenue_2031": rev / 2, "revenue_2036": rev, "net_margin_2036": m, "exit_multiple": ex, "dilution": dil,
                "net_cash_2036": 0, "growth_2036": g, "evidence": ["Seen: x", "Must be true: y"]}
    return {"start": {"price": {"value": 121.64, "source": "s"}, "shares_fully_diluted": {"value": 17800, "source": "s"},
                      "revenue_2026": {"value": 54700, "source": "s"}, "revenue_2027_consensus": 130000},
            "plausibility": {"largest_company_value_today": 5_000_000, "market_2036": 5_000_000},
            "plausibility_justification": "test",
            "weights": {"evidence": dict(P.CONVICTION_DEFAULT), "evidence_justification": {k: "test" for k in P.SCENARIOS},
                        "conviction": conv or dict(P.CONVICTION_DEFAULT),
                        "conviction_milestones": {"optimistic": ["M1"], "multibagger": ["M2"]}},
            "scenarios": {"severe_bear": sc(150_000, 0.05, 12, 0.45), "bear": sc(350_000, 0.12, 16, 0.25), "base": sc(800_000, 0.20, 20, 0.15),
                          "optimistic": sc(1_400_000, 0.25, 22, 0.12, 30, ["M1"], 0.18),
                          "multibagger": sc(2_500_000, 0.30, 22, 0.10, 30, ["M2"], 0.20)},
            "milestones": [{"id": "M1", "by": "2027-06-30", "test": "run-rate >= 150B", "status": "pending"},
                           {"id": "M2", "by": "2027-12-31", "test": "FY27 revenue >= 130B", "status": "pending"}]}


def test_playbook_formula_on_example_inputs():
    """Formula check on a worked example (a hand-made table rounded 1-8% above these inputs; the engine is the source of truth)."""
    r = P.run("TEST", _example(), write=False, today=dt.date(2026, 12, 14))
    E, C = r["scenarios"]["evidence"], r["scenarios"]["conviction"]
    for k, (rev, m, xe, xc, dil) in {"severe_bear": (150_000, .05, 12, 12, .45), "bear": (350_000, .12, 16, 16, .25), "base": (800_000, .20, 20, 20, .15),
                                     "optimistic": (1_400_000, .25, 22, 30, .12), "multibagger": (2_500_000, .30, 22, 30, .10)}.items():
        assert E[k]["payoff"] == pytest.approx(rev * m * xe / (17800 * (1 + dil)) / 121.64)
        assert C[k]["payoff"] == pytest.approx(rev * m * xc / (17800 * (1 + dil)) / 121.64)
    assert r["lenses"]["evidence"]["expected_multiple"] == pytest.approx(2.5, abs=0.1)     # playbook ~2.5x
    assert r["lenses"]["conviction"]["expected_multiple"] == pytest.approx(3.2, abs=0.1)   # playbook ~3.2x
    assert r["lenses"]["reference"]["expected_multiple"] == pytest.approx(1.6, abs=0.1)    # playbook ~1.6x
    assert r["has_multibagger"] and r["add_test"]["a_evidence_gt_1x"] and r["add_test"]["c_milestones_met"]


def test_lens_maths_and_implied_tail():
    r = P.run("TEST", _example(), write=False, today=dt.date(2026, 12, 14))
    z = r["lenses"]["evidence"]
    assert z["expected_multiple"] == pytest.approx(sum(z["weights"][k] * r["scenarios"]["evidence"][k]["payoff"] for k in P.SCENARIOS))
    # implied right tail for 1.0x reproduces 1.0x when applied with the same left / right mixes
    t = z["right_tail_needed_1x"]
    w = z["weights"]
    lw, rw = sum(w[k] for k in P.LEFT), sum(w[k] for k in P.RIGHT)
    pay = r["scenarios"]["evidence"]
    em = sum((1 - t) * w[k] / lw * pay[k]["payoff"] for k in P.LEFT) + sum(t * w[k] / rw * pay[k]["payoff"] for k in P.RIGHT)
    assert em == pytest.approx(1.0)
    # price-implied revenue at the base economics reproduces break-even
    b = pay["base"]
    rv = r["implied_revenue_2036"]["breakeven"]["revenue_2036"]
    assert rv * b["net_margin_2036"] * b["exit_multiple"] / b["shares_2036"] == pytest.approx(121.64)


def test_missed_milestone_reverts_conviction():
    d = _example(conv={"severe_bear": 0.05, "bear": 0.10, "base": 0.25, "optimistic": 0.35, "multibagger": 0.25})
    d["milestones"][0]["status"] = "missed"
    r = P.run("TEST", d, write=False, today=dt.date(2027, 7, 1))
    c = r["lenses"]["conviction"]
    assert c["weights"]["optimistic"] == pytest.approx(0.30)           # reverted to evidence
    assert abs(sum(c["weights"].values()) - 1) < 1e-9
    assert r["scenarios"]["conviction"]["optimistic"]["exit_multiple"] == pytest.approx(22)   # exit reverted too
    assert not r["add_test"]["c_milestones_met"]                       # M1 due and missed


def test_flags_and_label():
    d = _example()
    d["weights"]["evidence_justification"] = {}
    f = P.validate(d)
    assert any("deviates" in x for x in f)                               # 10/15/30/30/15 vs the reference needs reasons
    d = _example()
    d["scenarios"]["multibagger"]["revenue_2036"] = 900_000             # top case < 3x -> second optimistic case
    r = P.run("TEST", d, write=False, today=dt.date(2026, 12, 14))
    assert not r["has_multibagger"] and r["labels"]["multibagger"] == "Optimistic II"
    d = _example()
    d["plausibility_justification"] = None
    d["plausibility"]["largest_company_value_today"] = 4_000_000
    assert any("largest company" in x for x in P.run("TEST", d, write=False)["flags"])

