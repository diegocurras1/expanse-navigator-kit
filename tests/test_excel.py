"""Excel parity: the live-formula DCF sheet must reproduce the Python engine."""
import pytest

from expanse.scenarios import run_valuation
from expanse.schema import Assumptions
from expanse.excel import write_workbook

formulas = pytest.importorskip("formulas")


def _eval(path):
    xl = formulas.ExcelModel().loads(str(path)).finish()
    sol = xl.calculate()
    out = {}
    for k, v in sol.items():
        if "!" in k and "DCF" in k.upper():
            cell = k.split("!")[1]
            try:
                out[cell] = float(v.value[0, 0])
            except Exception:
                pass
    return out


def _find(ws, label):
    for row in ws.iter_rows(min_col=1, max_col=1):
        if row[0].value == label:
            return row[0].row
    raise KeyError(label)


@pytest.mark.parametrize("variant", ["standard", "embedded_lending"])
def test_excel_matches_engine(tmp_path, base_dict, anch, inp, today, variant):
    d = base_dict
    d["exit"]["premiums"] = [{"name": "moat", "value": 0.15}]
    d["history"] = {"median_multiple": 25.0, "clean_years": 8, "reliable": True}
    d["net_debt"] = None
    d["market"]["net_debt"] = inp(-200.0)
    if variant == "embedded_lending":
        d["variant"] = "embedded_lending"
        d["embedded_lending"] = {"credit_book_0": inp(400.0), "credit_book_growth": anch(0.2, 0.1, 0.05, 0.03),
                                 "equity_ratio": inp(0.2)}
    d.pop("net_debt")
    a = Assumptions.model_validate(d)
    r = run_valuation(a, today=today, mc=False)
    p = tmp_path / "m.xlsx"
    write_workbook(p, a, r)
    vals = _eval(p)
    from openpyxl import load_workbook
    ws = load_workbook(p)["DCF"]
    strict_row = _find(ws, "Strict value / share today")
    assert vals[f"B{strict_row}"] == pytest.approx(r.scenarios["base"]["strict"]["value_today"], rel=1e-6)
    ce_row = _find(ws, "Central exit / share")
    assert vals[f"B{ce_row}"] == pytest.approx(r.scenarios["base"]["central"]["exit_ps_y5"], rel=1e-6)
    assert vals[f"C{ce_row}"] == pytest.approx(r.scenarios["base"]["central"]["exit_ps_y10"], rel=1e-6)
    irr_rows = [row[0].row for row in ws.iter_rows(min_col=1, max_col=1) if row[0].value == "central"]
    assert vals[f"S{irr_rows[0]}"] == pytest.approx(r.scenarios["base"]["central"]["cagr_5y_local"], abs=1e-5)
    assert vals[f"S{irr_rows[1]}"] == pytest.approx(r.scenarios["base"]["central"]["cagr_10y_local"], abs=1e-5)
