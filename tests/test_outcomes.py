import pytest

from expanse import outcomes as O


def _tree(pb=0.15):
    rest = 1 - pb
    return {"start": {"price": 100, "shares": 10, "revenue": 100, "net_cash": 0},
            "dilution_pa": 0.0,
            "outcomes": {
                "breakout": {"probability": pb, "revenue_y10": 2000, "margin_y10": 0.25, "exit_multiple": 20, "evidence": ["x"]},
                "success": {"probability": rest * 0.35, "revenue_y10": 600, "margin_y10": 0.2, "exit_multiple": 20, "evidence": ["x"]},
                "muddle": {"probability": rest * 0.40, "revenue_y10": 300, "margin_y10": 0.1, "exit_multiple": 15, "evidence": ["x"]},
                "failure": {"probability": rest * 0.25, "equity_value_y10": 100, "evidence": ["x"]}}}


def test_tree_maths():
    r = O.run("TEST", _tree(), write=False)
    b = r["outcomes"]["breakout"]
    assert b["equity_y10"] == pytest.approx(2000 * 0.25 * 20)
    assert b["payoff"] == pytest.approx(10000 / 10 / 100)          # 10x
    assert r["outcomes"]["failure"]["payoff"] == pytest.approx(0.1)
    ep = sum(o["probability"] * o["payoff"] for o in r["outcomes"].values())
    assert r["expected_payoff"] == pytest.approx(ep)
    assert r["cagr_10y_eur"] == pytest.approx(ep ** 0.1 - 1)
    # implied breakout probability reproduces the hurdle
    pb = r["implied_breakout_p_for_hurdle"]
    r2 = O.run("TEST", _tree(pb), write=False)
    assert r2["cagr_10y_eur"] == pytest.approx(0.15, abs=1e-6)


def test_validation():
    t = _tree()
    t["outcomes"]["muddle"]["probability"] += 0.1
    with pytest.raises(O.OutcomeError):
        O.run("TEST", t, write=False)
    t = _tree()
    t["outcomes"]["success"]["evidence"] = []
    with pytest.raises(O.OutcomeError):
        O.run("TEST", t, write=False)
