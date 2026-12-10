from pathlib import Path

import pytest

from expanse import fundamentals as F

FIX = Path(__file__).parent / "fixtures"


def test_parse_period():
    assert F.parse_period("Mar '17") == "2017-03-31"
    assert F.parse_period("Mar 2026") == "2026-03-31"
    assert F.parse_period("Dec '25") == "2025-12-31"
    assert F.parse_period("LTM") == "LTM"
    assert F.parse_period("12/31/24") == "2024-12-31"
    assert F.parse_period("FY2023") == "2023-12-31"
    assert F.parse_period("Total Revenues") is None


def test_num():
    assert F._num("1,234") == 1234
    assert F._num("(56)") == -56
    assert F._num("-") is None
    assert F._num("12.5%") == 12.5


def test_tikr_export_and_derived():
    f = F.export_fundamentals(FIX / "tikr_sample.csv", "tikr")
    assert f["annual"]["2026-03-31"]["revenue"] == 10609
    assert f["ltm"]["revenue"] == 11576
    d = F.derive(f)
    assert d["peak_ebit_margin"]["period"] == "2026-03-31"
    assert d["peak_ebit_margin"]["value"] == pytest.approx(1694 / 10609, abs=1e-4)
    assert "net_debt_simple" not in d  # no capital-structure rows in the sample


def _pt(val, end, start=None, form="10-K", filed="2026-02-01"):
    p = {"val": val, "end": end, "form": form, "filed": filed}
    if start:
        p["start"] = start
    return p


def test_companyfacts_ltm():
    facts = {"facts": {"us-gaap": {
        "Revenues": {"units": {"USD": [
            _pt(100e6, "2024-12-31", "2024-01-01"), _pt(120e6, "2025-12-31", "2025-01-01"),
            _pt(60e6, "2025-06-30", "2025-01-01", "10-Q", "2025-08-01"),
            _pt(80e6, "2026-06-30", "2026-01-01", "10-Q", "2026-08-01"),
        ]}},
        "OperatingIncomeLoss": {"units": {"USD": [
            _pt(10e6, "2024-12-31", "2024-01-01"), _pt(15e6, "2025-12-31", "2025-01-01"),
            _pt(7e6, "2025-06-30", "2025-01-01", "10-Q"), _pt(9e6, "2026-06-30", "2026-01-01", "10-Q"),
        ]}},
        "PaymentsToAcquirePropertyPlantAndEquipment": {"units": {"USD": [_pt(-5e6, "2025-12-31", "2025-01-01")]}},
    }}}
    f = F.parse_companyfacts(facts)
    assert f["currency"] == "USD"
    assert f["ltm"]["revenue"] == pytest.approx(140)   # 120 + 80 - 60
    assert f["ltm"]["ebit"] == pytest.approx(17)
    assert f["annual"]["2025-12-31"]["capex"] == pytest.approx(5)  # outflows stored positive
    assert f["ltm_as_of"] == "2026-06-30"


def test_draft_todo_guard(tmp_path, monkeypatch):
    import json, shutil
    from expanse import draft as D
    from expanse.io import DraftIncomplete, load_assumptions
    root = tmp_path
    (root / "profile.yaml").write_text("x: 1\n")
    src = root / "companies" / "TST" / "sources"
    src.mkdir(parents=True)
    monkeypatch.setenv("EXPANSE_ROOT", str(root))
    f = F.export_fundamentals(FIX / "tikr_sample.csv", "tikr")
    f.update(ticker="TST", currency="SEK", derived=F.derive(f), source="t")
    (src / "fundamentals_tikr_2026-01-01.json").write_text(json.dumps(f))
    (src / "price_2026-01-01.json").write_text(json.dumps({"price": 100.0, "price_date": "2026-01-01", "currency": "SEK",
                                                           "shares_outstanding": 206e6}))
    p, notes, todos = D.write_draft("TST", variant="serial_acquirer", sleeve="core", name="Test")
    assert "drivers.organic_growth" in todos and "drivers.acquisitions_ev_sales.value" in todos
    import pytest as _pt
    with _pt.raises(DraftIncomplete):
        load_assumptions("TST")
    import yaml
    a = yaml.safe_load(p.read_text())
    assert a["base_year"]["revenue"]["value"] == 11576
    assert a["market"]["shares_diluted"]["value"] == _pt.approx(206.19)  # export shares outstanding fallback
    assert a["market"]["fx_trading_to_reporting"]["value"] == 1.0


def test_screen_clean_num_and_crosscheck():
    from expanse.screens import clean_num, crosscheck
    assert clean_num("1,234") == 1234 and clean_num("(56)") == -56 and clean_num("15.5%") == 0.155
    assert clean_num("-S6") is None            # ambiguous OCR → rejected in strict mode
    assert clean_num("-S6", strict=False) == -56
    assert clean_num("Mar '17") is None
    kept, issues = crosscheck({"Total Revenues": {"2020-03-31": 999.0}, "Cost of Sales": {"2020-03-31": 2618, "2021-03-31": 2513},
                               "Gross Profit": {"2020-03-31": 1562, "2021-03-31": 1578}})
    assert "2020-03-31" not in kept["revenue"] or kept["revenue"]["2020-03-31"] == 4180  # wrong cell dropped, then derived
    assert kept["revenue"]["2021-03-31"] == 4091


def test_historical_multiples(monkeypatch):
    import pandas as pd
    import yfinance as yf

    class T:
        def __init__(self, s): pass
        def history(self, **k):
            idx = pd.to_datetime(["2024-12-30", "2025-12-31", "2026-12-31"])
            return pd.DataFrame({"Close": [10.0, 20.0, 30.0]}, index=idx)
    monkeypatch.setattr(yf, "Ticker", T)
    f = {"annual": {"2024-12-31": {"ebit": 10, "diluted_shares": 10, "cash": 20, "debt_noncurrent": 10, "net_income": 5},
                    "2025-12-31": {"ebit": 10, "diluted_shares": 10, "net_income": 5, "amortisation": 2},
                    "2026-12-31": {"ebit": 20, "diluted_shares": 10, "net_income": 10}}}
    h = F.historical_multiples(f, "X")
    assert h["by_year"]["2024-12-31"]["ev"] == 90          # 10×10 + 10 − 20
    assert h["by_year"]["2025-12-31"]["ev_ebit"] == 19.0   # (200 − 10 carried net cash) / 10
    assert h["by_year"]["2025-12-31"]["ev_ebita"] == pytest.approx(190 / 12, abs=0.05)
    assert h["ranges"]["ev_ebit"]["n"] == 3
