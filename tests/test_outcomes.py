import pytest

from expanse import outcomes as O


def _tree(pb=0.15):
    rest = 1 - pb
    return {"start": {"price": 100, "shares": 10, "revenue": 100, "net_cash": 0},
            "dilution_pa": 0.0,
            "outcomes": {
                "multibagger": {"probability": pb, "revenue_y10": 2000, "margin_y10": 0.25, "exit_multiple": 20, "evidence": ["x"]},
                "success": {"probability": rest * 0.35, "revenue_y10": 600, "margin_y10": 0.2, "exit_multiple": 20, "evidence": ["x"]},
                "muddle": {"probability": rest * 0.40, "revenue_y10": 300, "margin_y10": 0.1, "exit_multiple": 15, "evidence": ["x"]},
                "failure": {"probability": rest * 0.25, "equity_value_y10": 100, "evidence": ["x"]}}}


def test_tree_maths():
    r = O.run("TEST", _tree(), write=False)
    b = r["outcomes"]["multibagger"]
    assert b["equity_y10"] == pytest.approx(2000 * 0.25 * 20)
    assert b["payoff"] == pytest.approx(10000 / 10 / 100)          # 10x
    assert r["outcomes"]["failure"]["payoff"] == pytest.approx(0.1)
    ep = sum(o["probability"] * o["payoff"] for o in r["outcomes"].values())
    assert r["expected_payoff"] == pytest.approx(ep)
    assert r["cagr_10y_eur"] == pytest.approx(ep ** 0.1 - 1)
    # implied multibagger probability reproduces the hurdle
    pb = r["implied_multibagger_p_for_hurdle"]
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


def test_legacy_keys_upgrade():
    """Runs written before the 2026-12-14 rename read with the new keys (dated runs are never rewritten)."""
    from expanse.legacy import upgrade
    old = {"breakout_payoff": 2.0, "implied_breakout_p_for_hurdle": 0.4, "median_outcome": "breakout",
           "outcomes": {"breakout": {"payoff": 2.0}, "success": {"payoff": 1.0}},
           "inputs": {"breakout_probability_justification": None}, "positions": [{"ticker": "X", "sleeve": "optionality"}]}
    new = upgrade(old)
    assert new["multibagger_payoff"] == 2.0 and new["implied_multibagger_p_for_hurdle"] == 0.4
    assert new["median_outcome"] == "multibagger" and "multibagger" in new["outcomes"]
    assert "multibagger_probability_justification" in new["inputs"] and new["positions"][0]["sleeve"] == "speculative"
    assert upgrade(new) == new


def test_segments_margin_build_and_options():
    """2026-12-14 extensions: segment sum, margin build, independent add-on option (with/without views)."""
    t = _tree(0.12)
    t["multibagger_probability_justification"] = None
    # segments: 1500 @ 30% x 20 + 500 @ 10% x 10 = 9000 + 500
    t["outcomes"]["multibagger"] = {"probability": 0.12, "evidence": ["x"], "segments": [
        {"name": "owned", "revenue_y10": 1500, "margin_y10": 0.30, "exit_multiple": 20},
        {"name": "rental", "revenue_y10": 500, "margin_build": {"costs": {"cogs": 0.6, "opex": 0.2}, "tax_rate": 0.25, "reinvestment_pct": 0.05},
         "exit_multiple": 10}]}
    r = O.run("TEST", t, write=False)
    b = r["outcomes"]["multibagger"]
    assert b["segments"][1]["margin_y10"] == pytest.approx(0.2 * 0.75 - 0.05)
    assert b["equity_y10"] == pytest.approx(1500 * 0.3 * 20 + 500 * 0.10 * 10)
    assert b["revenue_y10"] == pytest.approx(2000)
    # margin_build on a plain branch equals the same margin given directly
    t2 = _tree()
    t2["outcomes"]["success"].pop("margin_y10")
    t2["outcomes"]["success"]["margin_build"] = {"costs": {"cogs": 0.5, "opex": 0.25}, "tax_rate": 0.2}
    assert O.run("TEST", t2, write=False)["outcomes"]["success"]["payoff"] == pytest.approx(600 * 0.2 * 20 / 10 / 100)
    # option: worth 1000 equity if it works in success / multibagger, P 25%
    t3 = _tree()
    base = O.run("TEST", t3, write=False)
    t3["options"] = [{"name": "FIND", "probability": 0.25, "value_y10": {"success": 1000, "multibagger": 1000}, "evidence": ["x"]}]
    r3 = O.run("TEST", t3, write=False)
    pk = {k: t3["outcomes"][k]["probability"] for k in ("multibagger", "success")}
    assert r3["expected_payoff_core"] == pytest.approx(base["expected_payoff"])
    assert r3["expected_payoff"] == pytest.approx(base["expected_payoff"] + 0.25 * 1.0 * (pk["multibagger"] + pk["success"]))
    assert r3["outcomes"]["success"]["payoff_if_options_work"] == pytest.approx(base["outcomes"]["success"]["payoff"] + 1.0)
    assert r3["options"][0]["expected_payoff_contribution"] == pytest.approx(r3["expected_payoff"] - base["expected_payoff"])
    assert 0 <= r3["p_loss"] <= 1 and r3["median_outcome"] in O.OUTCOMES


def test_multibagger_probability_flags():
    assert not O.validate(_tree(0.12))
    f = O.validate(_tree(0.20))
    assert any("outside the 10-15%" in x for x in f)
    t = _tree(0.20)
    t["multibagger_probability_justification"] = "trend: growth accelerating 3 quarters"
    assert not any("10-15%" in x for x in O.validate(t))
    assert any("> 30%" in x for x in O.validate(_tree(0.35)))
