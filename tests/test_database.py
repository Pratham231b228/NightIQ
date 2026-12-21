"""Automated pytest suite verifying NightIQ DuckDB database (Day 1, Session 4)."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import duckdb
import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from nightiq.data_cleaning import EXPECTED_CLEAN_ORDERS, EXPECTED_CUSTOMERS, IST_TZ, PipelinePaths
from nightiq.database import DB_FILENAME, EXPECTED_TABLE_COUNTS, _configure_timezone, validate_database


@pytest.fixture(scope="module")
def paths() -> PipelinePaths:
    return PipelinePaths.from_root(PROJECT_ROOT)


@pytest.fixture(scope="module")
def con(paths: PipelinePaths):
    db_path = paths.processed_dir / DB_FILENAME
    assert db_path.is_file(), f"Missing DuckDB file: {db_path}. Run python -m nightiq.database first."
    conn = duckdb.connect(str(db_path), read_only=True)
    _configure_timezone(conn, IST_TZ)
    try:
        yield conn
    finally:
        conn.close()


def test_all_database_validations_pass(paths: PipelinePaths) -> None:
    report = validate_database(paths.project_root, strict=False)
    failed = report.loc[~report["passed"]]
    assert failed.empty, f"Database validation failures:\n{failed.to_string(index=False)}"


def test_base_table_counts_and_cost_parameters(con: duckdb.DuckDBPyConnection) -> None:
    for table_name, expected in EXPECTED_TABLE_COUNTS.items():
        actual = int(con.execute(f"SELECT COUNT(*) FROM {table_name};").fetchone()[0])
        assert actual == expected, f"{table_name}: expected {expected}, got {actual}"

    gm, pkg, night_cost = con.execute(
        "SELECT gross_margin_on_goods, packaging_cost_per_order, night_store_cost_per_store_per_night_inr FROM cost_parameters;"
    ).fetchone()
    assert math.isclose(gm, 0.22)
    assert math.isclose(pkg, 7.0)
    assert math.isclose(night_cost, 2300.0)


def test_enriched_view_preserves_one_row_per_order(con: duckdb.DuckDBPyConnection) -> None:
    total, uniq = con.execute("SELECT COUNT(*), COUNT(DISTINCT order_id) FROM v_orders_enriched;").fetchone()
    assert total == EXPECTED_CLEAN_ORDERS
    assert uniq == EXPECTED_CLEAN_ORDERS


def test_analytical_views_partition_cleanly(con: duckdb.DuckDBPyConnection) -> None:
    n_deliv = int(con.execute("SELECT COUNT(*) FROM v_delivered_orders;").fetchone()[0])
    n_ref = int(con.execute("SELECT COUNT(*) FROM v_refund_transactions;").fetchone()[0])
    n_canc = int(con.execute("SELECT COUNT(*) FROM v_cancelled_orders;").fetchone()[0])
    assert n_deliv + n_ref + n_canc == EXPECTED_CLEAN_ORDERS
    assert n_ref == 10_005

    n_night = int(con.execute("SELECT COUNT(*) FROM v_night_orders;").fetchone()[0])
    n_day = int(con.execute("SELECT COUNT(*) FROM v_day_orders;").fetchone()[0])
    assert n_night + n_day == EXPECTED_CLEAN_ORDERS

    # Verify views do not alter refund GMV sign
    assert int(con.execute("SELECT COUNT(*) FROM v_refund_transactions WHERE gmv >= 0;").fetchone()[0]) == 0
    assert int(con.execute("SELECT COUNT(*) FROM v_delivered_orders WHERE gmv <= 0;").fetchone()[0]) == 0


def test_experiment_customers_retains_non_buyers(con: duckdb.DuckDBPyConnection) -> None:
    total, uniq, non_buyers = con.execute(
        """
        SELECT
            COUNT(*),
            COUNT(DISTINCT customer_id),
            SUM(CASE WHEN NOT has_any_order THEN 1 ELSE 0 END)
        FROM v_experiment_customers;
        """
    ).fetchone()
    assert total == EXPECTED_CUSTOMERS
    assert uniq == EXPECTED_CUSTOMERS
    assert int(non_buyers) == 1_598


def test_duckdb_ist_timezone_matches_parquet(con: duckdb.DuckDBPyConnection) -> None:
    tz = con.execute("SELECT current_setting('TimeZone');").fetchone()[0]
    assert tz == IST_TZ

    mismatches = con.execute(
        """
        SELECT COUNT(*) FROM orders
        WHERE strftime(created_at_utc AT TIME ZONE 'Asia/Kolkata', '%Y-%m-%d') <> order_date_ist
           OR EXTRACT(HOUR FROM (created_at_utc AT TIME ZONE 'Asia/Kolkata')) <> order_hour_ist;
        """
    ).fetchone()[0]
    assert int(mismatches) == 0


def test_financial_totals_match_parquet(con: duckdb.DuckDBPyConnection, paths: PipelinePaths) -> None:
    orders_pq = pd.read_parquet(paths.processed_dir / "orders_clean.parquet")
    db_gmv, db_disc, db_fee = con.execute("SELECT SUM(gmv), SUM(discount), SUM(delivery_fee) FROM orders;").fetchone()
    assert math.isclose(db_gmv, float(orders_pq["gmv"].sum()), rel_tol=0.0, abs_tol=1e-4)
    assert math.isclose(db_disc, float(orders_pq["discount"].sum()), rel_tol=0.0, abs_tol=1e-4)
    assert math.isclose(db_fee, float(orders_pq["delivery_fee"].sum()), rel_tol=0.0, abs_tol=1e-4)
