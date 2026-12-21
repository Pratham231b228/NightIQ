"""Tests verifying Streamlit dashboard query metrics match independent DuckDB SQL."""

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

from nightiq.dashboard_queries import (
    DashboardFilters,
    get_filter_options,
    open_readonly_connection,
    query_city_profitability,
    query_day_night_bridge,
    query_hourly_heatmap,
    query_kpis,
    query_night_breakeven_by_store,
    query_store_performance,
    query_weekly_trends,
)


@pytest.fixture(scope="module")
def con() -> duckdb.DuckDBPyConnection:
    conn = open_readonly_connection(PROJECT_ROOT)
    try:
        yield conn
    finally:
        conn.close()


def test_overall_night_post_launch_matches_canonical_q6_q8_q5(con: duckdb.DuckDBPyConnection) -> None:
    f = DashboardFilters(hour_bands=("night_00_03",), date_start="2026-09-28", date_end="2026-11-22")
    kpis = query_kpis(con, f)

    assert kpis["delivered_orders"] == 29_343
    assert math.isclose(kpis["aov"], 475.08, abs_tol=0.01)
    assert math.isclose(kpis["variable_cm_per_order"], 48.71, abs_tol=0.01)
    assert math.isclose(kpis["allocated_cm_per_order"], -21.52, abs_tol=0.01)
    assert math.isclose(kpis["fixed_cost_inr"], 2_060_800.0, abs_tol=0.01)
    assert math.isclose(kpis["total_allocated_cm"], -631_513.43, abs_tol=0.5)
    assert math.isclose(kpis["repeat_rate_pct"], 85.72, abs_tol=0.01)
    assert math.isclose(kpis["on_time_pct"], 80.31, abs_tol=0.01)
    assert math.isclose(kpis["on_time_10m_pct"], 28.35, abs_tol=0.01)


def test_city_filter_reconciles_independent_sql(con: duckdb.DuckDBPyConnection) -> None:
    for city, expected_cm, expected_orders in [
        ("Hyderabad", -52.14, 5_061),
        ("Gurugram", -50.65, 5_239),
        ("Mumbai", -9.41, 8_973),
        ("Bengaluru", -1.77, 10_070),
    ]:
        f = DashboardFilters(cities=(city,), hour_bands=("night_00_03",))
        kpis = query_kpis(con, f)
        assert kpis["delivered_orders"] == expected_orders
        assert math.isclose(kpis["allocated_cm_per_order"], expected_cm, abs_tol=0.01)
        assert math.isclose(kpis["fixed_cost_inr"], 515_200.0, abs_tol=0.01)

    # Confirm repeat rate is recomputed from distinct customers, NOT averaged across stores
    f_hyd = DashboardFilters(cities=("Hyderabad",), hour_bands=("night_00_03",))
    hyd_kpis = query_kpis(con, f_hyd)
    ind_rep = con.execute(
        """
        WITH cc AS (
            SELECT customer_id, COUNT(DISTINCT order_id) AS n
            FROM v_delivered_orders
            WHERE city = 'Hyderabad' AND is_night_order AND order_date_ist BETWEEN '2026-09-28' AND '2026-11-22'
            GROUP BY customer_id
        )
        SELECT 100.0 * SUM(CASE WHEN n >= 2 THEN 1 ELSE 0 END) / COUNT(*) FROM cc;
        """
    ).fetchone()[0]
    assert math.isclose(hyd_kpis["repeat_rate_pct"], float(ind_rep), abs_tol=1e-6)


def test_single_experiment_arm_does_not_allocate_shared_fixed_cost(con: duckdb.DuckDBPyConnection) -> None:
    f = DashboardFilters(hour_bands=("night_00_03",), experiment_groups=("free_delivery",))
    kpis = query_kpis(con, f)
    assert kpis["delivered_orders"] == 15_754
    assert not kpis["fixed_cost_applicable"]
    assert kpis["fixed_cost_inr"] is None
    assert kpis["allocated_cm_per_order"] is None
    assert math.isclose(kpis["variable_cm_per_order"], 37.26, abs_tol=0.01)
    assert query_night_breakeven_by_store(con, f).empty


def test_empty_filter_result_handled_gracefully(con: duckdb.DuckDBPyConnection) -> None:
    # Pre-launch dates have 0 delivered night orders
    f = DashboardFilters(hour_bands=("night_00_03",), date_start="2026-08-03", date_end="2026-09-27")
    kpis = query_kpis(con, f)
    assert kpis["delivered_orders"] == 0
    assert kpis["aov"] is None
    assert kpis["repeat_rate_pct"] is None
    assert kpis["on_time_pct"] is None
    assert not kpis["fixed_cost_applicable"]
    assert query_city_profitability(con, f).empty
    assert query_store_performance(con, f).empty
    assert query_weekly_trends(con, f).empty
    assert query_hourly_heatmap(con, f).empty


def test_week_and_store_drilldown_and_bridge(con: duckdb.DuckDBPyConnection) -> None:
    opts = get_filter_options(con)
    assert len(opts["cities"]) == 4
    assert len(opts["weeks"]) == 16

    f_wk = DashboardFilters(cities=("Bengaluru",), hour_bands=("night_00_03",), weeks=("2026-W40",))
    kpis_wk = query_kpis(con, f_wk)
    assert kpis_wk["store_nights"] == 4 * 7  # 4 night stores x 7 nights
    assert math.isclose(kpis_wk["fixed_cost_inr"], 4 * 7 * 2300.0, abs_tol=0.01)

    bridge = query_day_night_bridge(con, DashboardFilters(hour_bands=("night_00_03",)))
    assert set(bridge["segment"]) == {"day", "night"}
    b_idx = bridge.set_index("segment")
    assert math.isclose(b_idx.loc["night", "final_cm_per_order"], -21.52, abs_tol=0.02)
    assert math.isclose(b_idx.loc["day", "final_cm_per_order"], 97.17, abs_tol=0.02)
