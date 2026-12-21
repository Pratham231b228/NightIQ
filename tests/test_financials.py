"""Tests verifying NightIQ canonical financial SQL layer, ledger, and simulator."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import duckdb
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from nightiq.business_questions import run_all_business_questions
from nightiq.data_cleaning import IST_TZ, PipelinePaths
from nightiq.database import DB_FILENAME, _configure_timezone
from nightiq.financials import install_financial_views, run_root_cause_investigation
from nightiq.simulator import SimulationParams, simulate_night_profitability


@pytest.fixture(scope="module")
def fin_out() -> dict:
    # Read canonical views without opening a read-write handle alongside AppTest's cached read-only connection
    return run_root_cause_investigation(PROJECT_ROOT, reinstall_views=False)


def test_store_night_ledger_exact_reconciliation(fin_out: dict) -> None:
    ledger = fin_out["ledger_df"]
    assert len(ledger) == 16 * 56 == 896
    assert ledger["store_id"].nunique() == 16
    assert ledger["order_date_ist"].nunique() == 56
    assert math.isclose(ledger["fixed_store_night_cost_inr"].sum(), 2_060_800.0, abs_tol=1e-2)
    assert int(ledger["night_delivered_orders"].sum()) == 29_343


def test_canonical_q6_q7_reconcile_with_official_answers(fin_out: dict) -> None:
    official = run_all_business_questions(PROJECT_ROOT)["results"]
    off_q6 = official[6].set_index("segment")
    can_q6 = fin_out["q6_df"].set_index("segment")

    for seg in ("night", "day"):
        assert int(can_q6.loc[seg, "delivered_orders"]) == int(off_q6.loc[seg, "delivered_orders"])
        assert math.isclose(can_q6.loc[seg, "variable_cm_per_order"], off_q6.loc[seg, "cm_before_store_cost"], abs_tol=0.01)
        assert math.isclose(can_q6.loc[seg, "allocated_cm_per_order"], off_q6.loc[seg, "cm_per_order"], abs_tol=0.01)
        assert math.isclose(can_q6.loc[seg, "allocated_fixed_cost_inr"], off_q6.loc[seg, "night_store_cost"], abs_tol=0.01)

    off_q7 = official[7].set_index("city")
    can_q7 = fin_out["q7_df"].set_index("city")
    for city in off_q7.index:
        assert int(can_q7.loc[city, "night_delivered_orders"]) == int(off_q7.loc[city, "night_delivered_orders"])
        assert math.isclose(can_q7.loc[city, "allocated_cm_per_order"], off_q7.loc[city, "cm_per_night_order"], abs_tol=0.01)
        assert math.isclose(can_q7.loc[city, "variable_cm_per_order"], off_q7.loc[city, "cm_before_store_cost"], abs_tol=0.01)


def test_breakdowns_sum_to_canonical_totals(fin_out: dict) -> None:
    can_q6 = fin_out["q6_df"].set_index("segment")
    total_orders = int(can_q6["delivered_orders"].sum())
    total_var_cm = float(can_q6["total_variable_cm_inr"].sum())

    # Store-level sums to night totals
    store_df = fin_out["store_df"]
    assert len(store_df) == 16
    assert int(store_df["night_delivered_orders"].sum()) == int(can_q6.loc["night", "delivered_orders"])
    assert math.isclose(store_df["total_fixed_cost_inr"].sum(), 2_060_800.0, abs_tol=1e-2)
    assert math.isclose(store_df["total_variable_cm_inr"].sum(), float(can_q6.loc["night", "total_variable_cm_inr"]), abs_tol=0.5)

    # Hourly sums to total orders & variable CM
    hourly_df = fin_out["hourly_df"]
    assert int(hourly_df["delivered_orders"].sum()) == total_orders
    assert math.isclose(hourly_df["total_variable_cm_inr"].sum(), total_var_cm, abs_tol=0.5)

    # Weekly sums to total orders & exact 2,060,800 fixed night cost
    weekly_df = fin_out["weekly_df"]
    assert int(weekly_df["delivered_orders"].sum()) == total_orders
    assert math.isclose(weekly_df["fixed_cost_inr"].sum(), 2_060_800.0, abs_tol=1e-2)

    # Basket segments sum to total orders
    assert int(fin_out["basket_df"]["delivered_orders"].sum()) == total_orders


def test_breakeven_math_and_refund_separation(fin_out: dict) -> None:
    rec = fin_out["reconciliation"]
    expected_be = 2300.0 / rec["overall_variable_cm_per_order"]
    assert math.isclose(rec["overall_breakeven_orders_per_store_night"], expected_be, abs_tol=0.1)

    # Refund sensitivity strictly distinguishes 56-day vs trailing 2026-11-23
    rs = fin_out["refund_sens_df"].set_index("segment")
    assert rs.loc["night", "ref_count_incl_trail"] > rs.loc["night", "ref_count_56"]
    assert rs.loc["day", "ref_count_incl_trail"] > rs.loc["day", "ref_count_56"]


def test_simulator_avoidable_cost_and_monotonicity() -> None:
    base = simulate_night_profitability(SimulationParams(label="base"))
    cheaper = simulate_night_profitability(
        SimulationParams(label="half_stores", active_stores=8, retain_closed_store_demand_share=0.5)
    )
    assert math.isclose(base["avoidable_fixed_cost_saved_inr"], 0.0)
    assert math.isclose(cheaper["avoidable_fixed_cost_saved_inr"], 8 * 56 * 2300.0)
    assert cheaper["active_fixed_cost_inr"] < base["active_fixed_cost_inr"]

    higher_fee = simulate_night_profitability(
        SimulationParams(label="fee25", delivery_fee_override_inr=25.0)
    )
    assert higher_fee["total_allocated_cm_inr"] > base["total_allocated_cm_inr"]

    with pytest.raises(ValueError):
        simulate_night_profitability(SimulationParams(label="bad", active_stores=20))
