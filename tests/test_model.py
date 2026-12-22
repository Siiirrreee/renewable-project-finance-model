import subprocess
import sys
from pathlib import Path

import numpy as np
import numpy_financial as npf
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from pfmodel.analysis import solve  # noqa: E402
from pfmodel.model import MACRS_5, run_model  # noqa: E402


def test_macrs_sums_to_one():
    assert sum(MACRS_5) == pytest.approx(1.0)


def test_debt_is_sculpted_to_target_dscr_and_fully_repaid():
    r = run_model()
    t = r.assumptions["debt_tenor"]
    assert np.allclose(r.table["dscr"][1:t + 1], r.assumptions["target_dscr"])
    assert abs(r.table["debt_balance"][t]) < 1.0


def test_debt_equals_pv_of_debt_service():
    r = run_model()
    a = r.assumptions
    ds = r.table["debt_service"]
    pv = sum(ds[y] / (1 + a["debt_rate"]) ** y for y in range(1, len(ds)))
    assert pv / 1e6 == pytest.approx(r.metrics["debt_$m"], rel=1e-9)


def test_sources_equal_uses():
    m = run_model().metrics
    fee = run_model().assumptions["upfront_fee"] * m["debt_$m"]
    assert m["debt_$m"] + m["equity_$m"] == pytest.approx(m["capex_$m"] + fee)


def test_no_itc_lowers_returns():
    assert run_model({"itc_rate": 0}).metrics["equity_irr_%"] < run_model().metrics["equity_irr_%"]


def test_breakeven_ppa_hits_hurdle():
    p = solve("ppa_price", "equity_irr_%", 9.0, 45, 90)
    assert run_model({"ppa_price": p}).metrics["equity_irr_%"] == pytest.approx(9.0, abs=1e-3)


def test_irr_matches_cash_flows():
    r = run_model()
    assert 100 * npf.irr(r.table["levered_cf"]) == pytest.approx(r.metrics["equity_irr_%"])
