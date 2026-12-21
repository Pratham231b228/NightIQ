"""Reproducible DuckDB analytical database builder & validator for NightIQ.

Builds data/processed/nightiq.duckdb strictly from cleaned Parquet files and
cost_sheet.json (Session 3 outputs). Establishes canonical base tables and
reusable analytical views WITHOUT embedding unresolved contribution-margin,
refund/cancellation cost, or fixed night-store allocation assumptions.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from nightiq.data_cleaning import (
    EXPECTED_CLEAN_ORDERS,
    EXPECTED_CUSTOMERS,
    IST_TZ,
    PipelinePaths,
)

DB_FILENAME = "nightiq.duckdb"

EXPECTED_TABLE_COUNTS: dict[str, int] = {
    "orders": EXPECTED_CLEAN_ORDERS,
    "customers": EXPECTED_CUSTOMERS,
    "experiment_assignment": EXPECTED_CUSTOMERS,
    "stores": 28,
    "riders": 240,
    "cost_rider_by_hour": 24,
    "cost_parameters": 1,
}


def _sql_path(path: Path) -> str:
    return path.resolve().as_posix().replace("'", "''")


def _configure_timezone(con: duckdb.DuckDBPyConnection, tz: str = IST_TZ) -> None:
    # DuckDB ICU extension provides IANA timezone support (e.g., Asia/Kolkata).
    try:
        con.execute("LOAD icu;")
    except duckdb.Error:
        con.execute("INSTALL icu;")
        con.execute("LOAD icu;")
    con.execute(f"SET TimeZone = '{tz}';")


def build_database(project_root: Path | None = None) -> Path:
    """Create (or atomically rebuild) data/processed/nightiq.duckdb."""
    paths = PipelinePaths.from_root(project_root)
    db_path = paths.processed_dir / DB_FILENAME
    tmp_path = paths.processed_dir / f"{DB_FILENAME}.tmp"

    if tmp_path.exists():
        tmp_path.unlink()

    cost_sheet_path = paths.processed_dir / "cost_sheet.json"
    cost_sheet = json.loads(cost_sheet_path.read_text(encoding="utf-8"))

    con = duckdb.connect(str(tmp_path))
    try:
        _configure_timezone(con, IST_TZ)

        # Load base tables directly from validated Parquet files
        for table_name, parquet_name in [
            ("orders", "orders_clean.parquet"),
            ("customers", "customers_clean.parquet"),
            ("stores", "stores_clean.parquet"),
            ("riders", "riders_clean.parquet"),
            ("experiment_assignment", "experiment_assignment_clean.parquet"),
            ("cost_rider_by_hour", "cost_rider_by_hour_clean.parquet"),
        ]:
            pq = _sql_path(paths.processed_dir / parquet_name)
            con.execute(f"CREATE TABLE {table_name} AS SELECT * FROM read_parquet('{pq}');")

        # Create typed single-row cost_parameters table from cost_sheet.json
        con.execute(
            """
            CREATE TABLE cost_parameters (
                gross_margin_on_goods DOUBLE NOT NULL,
                packaging_cost_per_order DOUBLE NOT NULL,
                night_store_cost_per_store_per_night_inr DOUBLE NOT NULL,
                notes VARCHAR NOT NULL
            );
            """
        )
        con.execute(
            "INSERT INTO cost_parameters VALUES (?, ?, ?, ?);",
            [
                float(cost_sheet["gross_margin_on_goods"]),
                float(cost_sheet["packaging_cost_per_order"]),
                float(cost_sheet["night_store_cost_per_store_per_night_inr"]),
                str(cost_sheet["notes"]),
            ],
        )

        # Reusable analytical views (no unresolved unit-economics assumptions)
        con.execute(
            """
            CREATE VIEW v_orders_enriched AS
            SELECT
                o.source_row_num,
                o.order_id,
                o.customer_id,
                o.store_id,
                o.rider_id,
                o.city,
                o.city_raw,
                o.source_system,
                o.created_at_raw,
                o.created_at_utc,
                o.created_at_ist,
                o.order_date_ist,
                o.order_hour_ist,
                o.hour_band_ist,
                o.is_night_order,
                o.order_week_start_ist,
                o.order_iso_week,
                o.status,
                o.is_delivered,
                o.is_refunded,
                o.is_cancelled,
                o.gmv,
                o.discount,
                o.delivery_fee,
                o.promo_code,
                o.promised_minutes,
                o.delivered_minutes,
                o.is_test,
                c.city AS customer_city,
                c.signup_date AS customer_signup_date,
                s.city AS store_city,
                s.night_enabled AS store_night_enabled,
                r.city AS rider_city,
                e.experiment_group,
                e.assigned_at AS experiment_assigned_at,
                rc.rider_cost_per_order
            FROM orders AS o
            LEFT JOIN customers AS c ON o.customer_id = c.customer_id
            LEFT JOIN stores AS s ON o.store_id = s.store_id
            LEFT JOIN riders AS r ON o.rider_id = r.rider_id
            LEFT JOIN experiment_assignment AS e ON o.customer_id = e.customer_id
            LEFT JOIN cost_rider_by_hour AS rc ON o.order_hour_ist = rc.hour;
            """
        )

        con.execute("CREATE VIEW v_delivered_orders AS SELECT * FROM v_orders_enriched WHERE is_delivered = TRUE;")
        con.execute("CREATE VIEW v_refund_transactions AS SELECT * FROM v_orders_enriched WHERE is_refunded = TRUE;")
        con.execute("CREATE VIEW v_cancelled_orders AS SELECT * FROM v_orders_enriched WHERE is_cancelled = TRUE;")
        con.execute("CREATE VIEW v_night_orders AS SELECT * FROM v_orders_enriched WHERE is_night_order = TRUE;")
        con.execute("CREATE VIEW v_day_orders AS SELECT * FROM v_orders_enriched WHERE is_night_order = FALSE;")

        con.execute(
            """
            CREATE VIEW v_experiment_customers AS
            WITH cust_orders AS (
                SELECT
                    customer_id,
                    COUNT(*) AS total_orders,
                    SUM(CASE WHEN is_delivered THEN 1 ELSE 0 END) AS delivered_orders,
                    SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refund_orders,
                    SUM(CASE WHEN is_cancelled THEN 1 ELSE 0 END) AS cancelled_orders,
                    SUM(CASE WHEN is_night_order THEN 1 ELSE 0 END) AS night_orders,
                    SUM(CASE WHEN order_date_ist >= '2026-09-28' THEN 1 ELSE 0 END) AS orders_on_or_after_assign,
                    SUM(CASE WHEN order_date_ist < '2026-09-28' THEN 1 ELSE 0 END) AS orders_before_assign,
                    MIN(created_at_ist) AS first_order_at_ist,
                    MAX(created_at_ist) AS last_order_at_ist
                FROM orders
                GROUP BY customer_id
            )
            SELECT
                e.customer_id,
                e.experiment_group,
                e.assigned_at,
                c.city,
                c.signup_date,
                COALESCE(co.total_orders, 0) AS total_orders,
                COALESCE(co.delivered_orders, 0) AS delivered_orders,
                COALESCE(co.refund_orders, 0) AS refund_orders,
                COALESCE(co.cancelled_orders, 0) AS cancelled_orders,
                COALESCE(co.night_orders, 0) AS night_orders,
                COALESCE(co.orders_on_or_after_assign, 0) AS orders_on_or_after_assign,
                COALESCE(co.orders_before_assign, 0) AS orders_before_assign,
                (COALESCE(co.total_orders, 0) > 0) AS has_any_order,
                co.first_order_at_ist,
                co.last_order_at_ist
            FROM experiment_assignment AS e
            LEFT JOIN customers AS c ON e.customer_id = c.customer_id
            LEFT JOIN cust_orders AS co ON e.customer_id = co.customer_id;
            """
        )

        con.execute("CHECKPOINT;")
    finally:
        con.close()

    if db_path.exists():
        db_path.unlink()
    tmp_path.rename(db_path)
    return db_path


def validate_database(project_root: Path | None = None, strict: bool = False) -> pd.DataFrame:
    """Validate DuckDB table/view counts, joins, IST timezone parity, and totals vs Parquet."""
    paths = PipelinePaths.from_root(project_root)
    db_path = paths.processed_dir / DB_FILENAME
    orders_pq = pd.read_parquet(paths.processed_dir / "orders_clean.parquet")

    con = duckdb.connect(str(db_path), read_only=True)
    checks: list[dict[str, Any]] = []
    try:
        _configure_timezone(con, IST_TZ)

        def add(name: str, passed: bool, detail: str) -> None:
            checks.append({"check_name": name, "passed": bool(passed), "detail": detail})

        # 1. Base table row counts
        for tbl, expected in EXPECTED_TABLE_COUNTS.items():
            actual = int(con.execute(f"SELECT COUNT(*) FROM {tbl};").fetchone()[0])
            add(f"table_count_{tbl}", actual == expected, f"actual={actual}, expected={expected}")

        # 2. Key uniqueness on base tables
        for tbl, key_col in [
            ("orders", "order_id"),
            ("customers", "customer_id"),
            ("experiment_assignment", "customer_id"),
            ("stores", "store_id"),
            ("riders", "rider_id"),
            ("cost_rider_by_hour", "hour"),
        ]:
            total, uniq = con.execute(f"SELECT COUNT(*), COUNT(DISTINCT {key_col}) FROM {tbl};").fetchone()
            add(f"unique_key_{tbl}_{key_col}", total == uniq, f"rows={total}, distinct={uniq}")

        # 3. View row counts & grain preservation
        n_enriched, n_enriched_uniq = con.execute(
            "SELECT COUNT(*), COUNT(DISTINCT order_id) FROM v_orders_enriched;"
        ).fetchone()
        add(
            "view_v_orders_enriched_grain",
            n_enriched == EXPECTED_CLEAN_ORDERS and n_enriched_uniq == EXPECTED_CLEAN_ORDERS,
            f"rows={n_enriched}, distinct_order_id={n_enriched_uniq}",
        )

        n_deliv = int(con.execute("SELECT COUNT(*) FROM v_delivered_orders;").fetchone()[0])
        n_ref = int(con.execute("SELECT COUNT(*) FROM v_refund_transactions;").fetchone()[0])
        n_canc = int(con.execute("SELECT COUNT(*) FROM v_cancelled_orders;").fetchone()[0])
        add(
            "view_status_partition_sum",
            (n_deliv + n_ref + n_canc) == EXPECTED_CLEAN_ORDERS,
            f"delivered={n_deliv}, refunded={n_ref}, cancelled={n_canc}, sum={n_deliv + n_ref + n_canc}",
        )

        n_night = int(con.execute("SELECT COUNT(*) FROM v_night_orders;").fetchone()[0])
        n_day = int(con.execute("SELECT COUNT(*) FROM v_day_orders;").fetchone()[0])
        add(
            "view_night_day_partition_sum",
            (n_night + n_day) == EXPECTED_CLEAN_ORDERS,
            f"night={n_night}, day={n_day}, sum={n_night + n_day}",
        )

        n_exp_c, n_exp_c_uniq, n_zero_ord = con.execute(
            """
            SELECT
                COUNT(*),
                COUNT(DISTINCT customer_id),
                SUM(CASE WHEN NOT has_any_order THEN 1 ELSE 0 END)
            FROM v_experiment_customers;
            """
        ).fetchone()
        add(
            "view_v_experiment_customers_retention",
            n_exp_c == EXPECTED_CUSTOMERS and n_exp_c_uniq == EXPECTED_CUSTOMERS,
            f"rows={n_exp_c}, distinct={n_exp_c_uniq}, zero_order_customers={int(n_zero_ord)}",
        )

        # 4. Null-free joins in v_orders_enriched (confirm 0 unmatched dimension joins)
        join_nulls = con.execute(
            """
            SELECT
                SUM(CASE WHEN customer_city IS NULL THEN 1 ELSE 0 END),
                SUM(CASE WHEN store_city IS NULL THEN 1 ELSE 0 END),
                SUM(CASE WHEN rider_city IS NULL THEN 1 ELSE 0 END),
                SUM(CASE WHEN experiment_group IS NULL THEN 1 ELSE 0 END),
                SUM(CASE WHEN rider_cost_per_order IS NULL THEN 1 ELSE 0 END)
            FROM v_orders_enriched;
            """
        ).fetchone()
        add(
            "enriched_join_completeness",
            all(int(x) == 0 for x in join_nulls),
            f"nulls(cust={join_nulls[0]}, store={join_nulls[1]}, rider={join_nulls[2]}, exp={join_nulls[3]}, rider_cost={join_nulls[4]})",
        )

        # 5. DuckDB Asia/Kolkata timezone derivation parity against Parquet columns
        tz_mismatch = con.execute(
            """
            SELECT
                SUM(CASE WHEN strftime(created_at_utc AT TIME ZONE 'Asia/Kolkata', '%Y-%m-%d') <> order_date_ist THEN 1 ELSE 0 END),
                SUM(CASE WHEN EXTRACT(HOUR FROM (created_at_utc AT TIME ZONE 'Asia/Kolkata')) <> order_hour_ist THEN 1 ELSE 0 END),
                SUM(CASE WHEN CAST(created_at_utc AT TIME ZONE 'Asia/Kolkata' AS DATE) <> CAST(order_date_ist AS DATE) THEN 1 ELSE 0 END)
            FROM orders;
            """
        ).fetchone()
        session_tz = con.execute("SELECT current_setting('TimeZone');").fetchone()[0]
        add(
            "duckdb_ist_timezone_parity",
            session_tz == IST_TZ and all(int(x) == 0 for x in tz_mismatch),
            f"session_tz={session_tz}, date_str_mismatch={tz_mismatch[0]}, hour_mismatch={tz_mismatch[1]}, date_mismatch={tz_mismatch[2]}",
        )

        # 6. Financial source totals match cleaned Parquet exactly
        db_gmv, db_disc, db_fee = con.execute(
            "SELECT SUM(gmv), SUM(discount), SUM(delivery_fee) FROM orders;"
        ).fetchone()
        pq_gmv = float(orders_pq["gmv"].sum())
        pq_disc = float(orders_pq["discount"].sum())
        pq_fee = float(orders_pq["delivery_fee"].sum())
        fin_ok = (
            math.isclose(db_gmv, pq_gmv, rel_tol=0.0, abs_tol=1e-4)
            and math.isclose(db_disc, pq_disc, rel_tol=0.0, abs_tol=1e-4)
            and math.isclose(db_fee, pq_fee, rel_tol=0.0, abs_tol=1e-4)
        )
        add(
            "financial_source_totals_match_parquet",
            fin_ok,
            f"gmv(db={db_gmv:.2f}, pq={pq_gmv:.2f}), disc(db={db_disc:.2f}, pq={pq_disc:.2f}), fee(db={db_fee:.2f}, pq={pq_fee:.2f})",
        )

        # 7. Status counts match Parquet
        db_status = dict(con.execute("SELECT status, COUNT(*) FROM orders GROUP BY status;").fetchall())
        pq_status = {str(k): int(v) for k, v in orders_pq["status"].value_counts().items()}
        add(
            "status_counts_match_parquet",
            db_status == pq_status,
            f"db={db_status}, pq={pq_status}",
        )

        # 8. Cross-city equality inside DuckDB enriched view
        city_mm = int(
            con.execute(
                """
                SELECT COUNT(*) FROM v_orders_enriched
                WHERE city <> customer_city OR city <> store_city OR city <> rider_city;
                """
            ).fetchone()[0]
        )
        add("enriched_city_consistency", city_mm == 0, f"mismatches={city_mm}")
    finally:
        con.close()

    report_df = pd.DataFrame(checks)
    if strict and not report_df["passed"].all():
        failed = report_df.loc[~report_df["passed"]]
        raise AssertionError(f"DuckDB validation failed:\n{failed.to_string(index=False)}")
    return report_df


def run_investigations_and_export_docs(project_root: Path | None = None) -> dict[str, Any]:
    """Run aggregate boundary/night-order/early-hour investigations and export docs."""
    paths = PipelinePaths.from_root(project_root)
    db_path = paths.processed_dir / DB_FILENAME

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        _configure_timezone(con, IST_TZ)

        # Daily series across all 113 dates (Discovery A)
        daily_df = con.execute(
            """
            SELECT
                order_date_ist,
                COUNT(*) AS total_orders,
                SUM(CASE WHEN is_night_order THEN 1 ELSE 0 END) AS night_orders,
                SUM(CASE WHEN is_night_order AND store_night_enabled THEN 1 ELSE 0 END) AS night_orders_enabled_stores,
                SUM(CASE WHEN is_night_order AND NOT store_night_enabled THEN 1 ELSE 0 END) AS night_orders_disabled_stores,
                SUM(CASE WHEN promo_code = 'NIGHT15' THEN 1 ELSE 0 END) AS night15_orders,
                SUM(CASE WHEN is_night_order AND delivery_fee = 0 THEN 1 ELSE 0 END) AS night_zero_fee_orders,
                SUM(CASE WHEN is_night_order AND delivery_fee = 25 THEN 1 ELSE 0 END) AS night_25_fee_orders,
                COUNT(DISTINCT CASE WHEN is_night_order AND store_night_enabled THEN store_id END) AS active_enabled_night_stores,
                MIN(order_hour_ist) AS min_hour_ist,
                MAX(order_hour_ist) AS max_hour_ist
            FROM v_orders_enriched
            GROUP BY order_date_ist
            ORDER BY order_date_ist;
            """
        ).df()
        daily_df.to_csv(paths.reports_dir / "night_launch_daily_series.csv", index=False)

        # Discovery A window around 2026-09-28
        window_df = daily_df.loc[
            (daily_df["order_date_ist"] >= "2026-09-24") & (daily_df["order_date_ist"] <= "2026-10-02")
        ]
        pre_launch_summary = con.execute(
            """
            SELECT
                CASE WHEN order_date_ist < '2026-09-28' THEN 'pre_2026_09_28' ELSE 'on_or_after_2026_09_28' END AS period,
                COUNT(DISTINCT order_date_ist) AS distinct_dates,
                COUNT(*) AS total_orders,
                SUM(CASE WHEN is_night_order THEN 1 ELSE 0 END) AS night_orders,
                SUM(CASE WHEN is_night_order AND store_night_enabled THEN 1 ELSE 0 END) AS night_enabled_store_orders,
                SUM(CASE WHEN is_night_order AND NOT store_night_enabled THEN 1 ELSE 0 END) AS night_disabled_store_orders,
                SUM(CASE WHEN promo_code = 'NIGHT15' THEN 1 ELSE 0 END) AS night15_orders,
                SUM(CASE WHEN is_night_order AND delivery_fee = 25 THEN 1 ELSE 0 END) AS night_25_fee_orders,
                SUM(CASE WHEN is_night_order AND delivery_fee = 0 THEN 1 ELSE 0 END) AS night_0_fee_orders
            FROM v_orders_enriched
            GROUP BY 1
            ORDER BY 1;
            """
        ).df()

        # Discovery B: 1,251 night orders at night_enabled=False stores
        disabled_night_by_period = con.execute(
            """
            SELECT
                CASE WHEN order_date_ist < '2026-09-28' THEN 'pre_2026_09_28' ELSE 'on_or_after_2026_09_28' END AS period,
                COUNT(*) AS orders,
                COUNT(DISTINCT order_date_ist) AS dates,
                MIN(order_date_ist) AS min_date,
                MAX(order_date_ist) AS max_date
            FROM v_orders_enriched
            WHERE is_night_order AND NOT store_night_enabled
            GROUP BY 1
            ORDER BY 1;
            """
        ).df()

        disabled_night_by_city = con.execute(
            """
            SELECT
                city,
                COUNT(*) AS orders,
                COUNT(DISTINCT store_id) AS distinct_stores,
                ROUND(AVG(CASE WHEN is_delivered THEN gmv END), 2) AS avg_delivered_gmv,
                ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee
            FROM v_orders_enriched
            WHERE is_night_order AND NOT store_night_enabled
            GROUP BY city
            ORDER BY orders DESC;
            """
        ).df()

        disabled_night_by_store = con.execute(
            """
            SELECT
                city,
                store_id,
                COUNT(*) AS orders,
                SUM(CASE WHEN is_delivered THEN 1 ELSE 0 END) AS delivered,
                SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refunded,
                SUM(CASE WHEN is_cancelled THEN 1 ELSE 0 END) AS cancelled
            FROM v_orders_enriched
            WHERE is_night_order AND NOT store_night_enabled
            GROUP BY city, store_id
            ORDER BY orders DESC;
            """
        ).df()

        night_compare_enabled_vs_disabled = con.execute(
            """
            SELECT
                store_night_enabled,
                COUNT(*) AS orders,
                SUM(CASE WHEN is_delivered THEN 1 ELSE 0 END) AS delivered,
                SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refunded,
                SUM(CASE WHEN is_cancelled THEN 1 ELSE 0 END) AS cancelled,
                ROUND(AVG(CASE WHEN is_delivered THEN gmv END), 2) AS avg_delivered_gmv,
                ROUND(AVG(discount), 2) AS avg_discount,
                ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
                ROUND(AVG(delivered_minutes), 2) AS avg_delivered_min,
                SUM(CASE WHEN promised_minutes = 15 THEN 1 ELSE 0 END) AS promised_15_orders,
                SUM(CASE WHEN promo_code = 'NIGHT15' THEN 1 ELSE 0 END) AS night15_orders,
                SUM(CASE WHEN delivery_fee = 25 THEN 1 ELSE 0 END) AS fee_25_orders,
                SUM(CASE WHEN delivery_fee = 0 THEN 1 ELSE 0 END) AS fee_0_orders
            FROM v_night_orders
            GROUP BY store_night_enabled
            ORDER BY store_night_enabled DESC;
            """
        ).df()

        # Early-morning 899 zero-fee records (hour 04:00-05:59 IST)
        early_summary = con.execute(
            """
            SELECT
                order_hour_ist,
                store_night_enabled,
                promised_minutes,
                delivery_fee,
                COUNT(*) AS orders,
                SUM(CASE WHEN is_delivered THEN 1 ELSE 0 END) AS delivered,
                SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refunded,
                SUM(CASE WHEN is_cancelled THEN 1 ELSE 0 END) AS cancelled,
                SUM(CASE WHEN promo_code IS NOT NULL THEN 1 ELSE 0 END) AS with_promo
            FROM v_orders_enriched
            WHERE hour_band_ist = 'early_04_05'
            GROUP BY 1, 2, 3, 4
            ORDER BY 1, 2, 3, 4;
            """
        ).df()
        early_by_period = con.execute(
            """
            SELECT
                CASE WHEN order_date_ist < '2026-09-28' THEN 'pre_2026_09_28' ELSE 'on_or_after_2026_09_28' END AS period,
                COUNT(*) AS orders,
                MIN(order_hour_ist) AS min_hour,
                MAX(order_hour_ist) AS max_hour,
                COUNT(DISTINCT order_date_ist) AS distinct_dates
            FROM v_orders_enriched
            WHERE hour_band_ist = 'early_04_05'
            GROUP BY 1
            ORDER BY 1;
            """
        ).df()

        # Boundary days (format explicitly in IST to avoid pandas naive-UTC rendering)
        boundary_days = con.execute(
            """
            SELECT
                order_date_ist,
                COUNT(*) AS orders,
                SUM(CASE WHEN is_delivered THEN 1 ELSE 0 END) AS delivered,
                SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refunded,
                SUM(CASE WHEN is_cancelled THEN 1 ELSE 0 END) AS cancelled,
                SUM(CASE WHEN is_night_order THEN 1 ELSE 0 END) AS night_orders,
                MIN(strftime(created_at_utc AT TIME ZONE 'Asia/Kolkata', '%Y-%m-%d %H:%M:%S+05:30')) AS first_ts_ist,
                MAX(strftime(created_at_utc AT TIME ZONE 'Asia/Kolkata', '%Y-%m-%d %H:%M:%S+05:30')) AS last_ts_ist
            FROM v_orders_enriched
            WHERE order_date_ist IN ('2026-08-03', '2026-08-04', '2026-11-22', '2026-11-23')
            GROUP BY order_date_ist
            ORDER BY order_date_ist;
            """
        ).df()

        # Refund-timestamp spillover forensic tables
        pre_launch_night_status = con.execute(
            """
            SELECT status, COUNT(*) AS orders
            FROM v_night_orders
            WHERE order_date_ist < '2026-09-28'
            GROUP BY status
            ORDER BY orders DESC;
            """
        ).df()

        launch_window_enabled_night = con.execute(
            """
            SELECT
                status,
                COUNT(*) AS orders,
                COUNT(DISTINCT order_date_ist) AS distinct_dates,
                COUNT(DISTINCT store_id || '|' || order_date_ist) AS store_nights
            FROM v_night_orders
            WHERE order_date_ist BETWEEN '2026-09-28' AND '2026-11-22'
              AND store_night_enabled
            GROUP BY status
            ORDER BY orders DESC;
            """
        ).df()

        last_day_breakdown = con.execute(
            """
            SELECT status, order_hour_ist, COUNT(*) AS orders
            FROM v_orders_enriched
            WHERE order_date_ist = '2026-11-23'
            GROUP BY status, order_hour_ist
            ORDER BY order_hour_ist, status;
            """
        ).df()

        delivered_by_period_band = con.execute(
            """
            SELECT
                CASE
                    WHEN order_date_ist < '2026-09-28' THEN 'pre_2026_09_28'
                    WHEN order_date_ist <= '2026-11-22' THEN 'launch_2026_09_28_to_11_22'
                    ELSE 'post_2026_11_22'
                END AS period,
                hour_band_ist,
                store_night_enabled,
                COUNT(*) AS delivered_orders
            FROM v_delivered_orders
            GROUP BY 1, 2, 3
            ORDER BY 1, 2, 3;
            """
        ).df()

        # Discovery C: Distinct store-nights for night-enabled stores
        store_night_counts = con.execute(
            """
            SELECT
                CASE WHEN order_date_ist < '2026-09-28' THEN 'pre_2026_09_28' ELSE 'on_or_after_2026_09_28' END AS period,
                COUNT(DISTINCT order_date_ist) AS calendar_dates_with_night_orders,
                COUNT(DISTINCT store_id || '|' || order_date_ist) AS active_enabled_store_nights,
                COUNT(*) AS orders
            FROM v_orders_enriched
            WHERE is_night_order AND store_night_enabled
            GROUP BY 1
            ORDER BY 1;
            """
        ).df()

        # Collect actual schema metadata for all tables & views
        schema_rows: list[dict[str, str]] = []
        objects = con.execute(
            """
            SELECT table_name, table_type
            FROM information_schema.tables
            WHERE table_schema = 'main'
            ORDER BY table_type, table_name;
            """
        ).fetchall()
        for obj_name, obj_type in objects:
            cols = con.execute(f"DESCRIBE {obj_name};").fetchall()
            for col_name, col_type, nullable, key, default, extra in cols:
                schema_rows.append(
                    {
                        "object_name": obj_name,
                        "object_type": obj_type,
                        "column_name": col_name,
                        "duckdb_type": col_type,
                        "nullable": str(nullable),
                    }
                )
        schema_df = pd.DataFrame(schema_rows)
        schema_df.to_csv(paths.reports_dir / "database_schema.csv", index=False)
    finally:
        con.close()

    # Write schema markdown
    schema_md_lines = [
        "# NightIQ — Verified DuckDB Schema (`data/processed/nightiq.duckdb`)",
        "",
        "Database session timezone: **`Asia/Kolkata`** (ICU extension loaded). Base tables are built from cleaned Parquet files + `cost_sheet.json`. Analytical views contain **no** unresolved contribution-margin assumptions.",
        "",
        "## Entity Relationship Diagram",
        "",
        "```mermaid",
        "erDiagram",
        "    customers ||--o{ orders : places",
        "    stores ||--o{ orders : fulfills",
        "    riders ||--o{ orders : delivers",
        "    customers ||--|| experiment_assignment : assigned_to",
        "    cost_rider_by_hour ||--o{ orders : priced_by_hour",
        "    cost_parameters {",
        "        DOUBLE gross_margin_on_goods",
        "        DOUBLE packaging_cost_per_order",
        "        DOUBLE night_store_cost_per_store_per_night_inr",
        "        VARCHAR notes",
        "    }",
        "```",
        "",
        "## Base Tables",
        "",
        "| Table | Rows | Primary Key | Notes |",
        "|---|---:|---|---|",
        "| `orders` | 335,647 | `order_id` | Cleaned real transactions (deduped, QA test orders removed, refunds preserved) |",
        "| `customers` | 42,000 | `customer_id` | All registered customers (1,598 with 0 clean orders) |",
        "| `experiment_assignment` | 42,000 | `customer_id` | Complete randomized cohort (`control` / `free_delivery`, `assigned_at=2026-09-28`) |",
        "| `stores` | 28 | `store_id` | 7 per city (4 `night_enabled=TRUE`, 3 `FALSE`) |",
        "| `riders` | 240 | `rider_id` | 60 per city |",
        "| `cost_rider_by_hour` | 24 | `hour` | IST hour 0–23 rider payout schedule |",
        "| `cost_parameters` | 1 | — | Global parameters from `cost_sheet.json` |",
        "",
        "## Analytical Views",
        "",
        "| View | Grain / Filter | Purpose |",
        "|---|---|---|",
        "| `v_orders_enriched` | 335,647 (1 per `order_id`) | `orders` joined with `customers`, `stores`, `riders`, `experiment_assignment`, `cost_rider_by_hour` |",
        "| `v_delivered_orders` | `is_delivered = TRUE` | Successfully delivered orders |",
        "| `v_refund_transactions` | `is_refunded = TRUE` | Negative-GMV refund transactions |",
        "| `v_cancelled_orders` | `is_cancelled = TRUE` | Cancelled transactions |",
        "| `v_night_orders` | `is_night_order = TRUE` | Orders placed 00:00–03:59 IST |",
        "| `v_day_orders` | `is_night_order = FALSE` | Orders placed outside 00:00–03:59 IST |",
        "| `v_experiment_customers` | 42,000 (1 per `customer_id`) | All assigned users including non-buyers with order-count summaries |",
        "",
        "## Full Column Catalog (Base Tables)",
        "",
    ]
    for tname in EXPECTED_TABLE_COUNTS:
        sub = schema_df.loc[(schema_df["object_name"] == tname) & (schema_df["object_type"] == "BASE TABLE")]
        schema_md_lines.append(f"### `{tname}`")
        schema_md_lines.append("| Column | DuckDB Type | Nullable |")
        schema_md_lines.append("|---|---|---|")
        for _, r in sub.iterrows():
            schema_md_lines.append(f"| `{r['column_name']}` | `{r['duckdb_type']}` | `{r['nullable']}` |")
        schema_md_lines.append("")

    (paths.reports_dir / "database_schema.md").write_text("\n".join(schema_md_lines), encoding="utf-8")

    # Write aggregate boundary & anomaly investigation report
    def md_table(df: pd.DataFrame) -> str:
        cols = list(df.columns)
        lines = [
            "| " + " | ".join(cols) + " |",
            "| " + " | ".join("---" for _ in cols) + " |",
        ]
        for _, row in df.iterrows():
            lines.append("| " + " | ".join(str(row[c]) for c in cols) + " |")
        return "\n".join(lines)

    inv_lines = [
        "# NightIQ — Boundary, Launch Date & Anomaly Investigation (Day 1, Session 4)",
        "",
        "All records summarized here are **preserved** in `orders` — no rows were removed during Session 4.",
        "",
        "## Discovery A — Night Volume Change Around `2026-09-28`",
        "",
        md_table(pre_launch_summary),
        "",
        "### Daily Night Orders Window (`2026-09-24` to `2026-10-02`)",
        "",
        md_table(
            window_df[
                [
                    "order_date_ist",
                    "total_orders",
                    "night_orders",
                    "night_orders_enabled_stores",
                    "night_orders_disabled_stores",
                    "night15_orders",
                    "night_25_fee_orders",
                    "night_zero_fee_orders",
                    "active_enabled_night_stores",
                ]
            ]
        ),
        "",
        "*(Full 113-day series exported to `reports/night_launch_daily_series.csv`.)*",
        "",
        "## Discovery B — Night Orders (`00:00–03:59 IST`) at `night_enabled = FALSE` Stores",
        "",
        "### By Period (`< 2026-09-28` vs `>= 2026-09-28`)",
        "",
        md_table(disabled_night_by_period),
        "",
        "### By City",
        "",
        md_table(disabled_night_by_city),
        "",
        "### By Store & Status",
        "",
        md_table(disabled_night_by_store),
        "",
        "### Night Orders Comparison: `store_night_enabled = TRUE` vs `FALSE`",
        "",
        md_table(night_compare_enabled_vs_disabled),
        "",
        "## Discovery C — Eligible Night Store-Nights (Conditional Reference)",
        "",
        md_table(store_night_counts),
        "",
        "> Note: **No final night-store fixed-cost allocation has been applied in DuckDB.** Verify the official night launch date and whether `2026-11-23` (partial boundary day ending 05:03 IST, containing 30 night orders) counts as a full night before finalizing `16 * N * 2300`.",
        "",
        "## Early-Morning `early_04_05` (`04:00–05:59 IST`) Zero-Fee Orders",
        "",
        md_table(early_summary),
        "",
        "### By Period",
        "",
        md_table(early_by_period),
        "",
        "## Partial Dataset Boundary Days",
        "",
        md_table(boundary_days),
        "",
        "### Last Day (`2026-11-23`) by Status & Hour (IST)",
        "",
        md_table(last_day_breakdown),
        "",
        "## Refund-Timestamp Spillover Evidence",
        "",
        "### Pre-Launch (`< 2026-09-28`) Night Orders by Status",
        "",
        md_table(pre_launch_night_status),
        "",
        "### Launch Window (`2026-09-28` to `2026-11-22`) at `night_enabled = TRUE` Stores",
        "",
        md_table(launch_window_enabled_night),
        "",
        "### `DELIVERED` Orders by Period × Hour Band × `store_night_enabled`",
        "",
        md_table(delivered_by_period_band),
        "",
        "### Key Interpretation",
        "",
        "- **100%** of pre-`2026-09-28` night orders (**1,461/1,461**), **100%** of night orders at `night_enabled=FALSE` stores (**1,251/1,251**), **100%** of `early_04_05` zero-fee orders (**899/899**), and **100%** of `2026-11-23` orders (**36/36**) are `REFUNDED` transactions (`delivery_fee=0`, `discount=0`, `promised_minutes=10`, no `delivered_minutes`).",
        "- All **29,343** `DELIVERED` and **1,253** `CANCELLED` night orders occur strictly within **`2026-09-28` to `2026-11-22`** (56 calendar nights) across all **16** `night_enabled=TRUE` stores (**896** exact delivered store-nights = `16 × 56`).",
        "- This strongly indicates `2026-09-28` is the night-delivery launch date and that `REFUNDED` timestamps reflect refund posting times spilling past midnight rather than fresh orders placed during closed hours. **Rows are preserved** pending confirmation of official refund/cost accounting definitions before Day 2.",
        "",
    ]
    (paths.reports_dir / "boundary_and_anomaly_investigation.md").write_text("\n".join(inv_lines), encoding="utf-8")

    return {
        "pre_launch_summary": pre_launch_summary,
        "window_df": window_df,
        "disabled_night_by_period": disabled_night_by_period,
        "disabled_night_by_city": disabled_night_by_city,
        "disabled_night_by_store": disabled_night_by_store,
        "night_compare_enabled_vs_disabled": night_compare_enabled_vs_disabled,
        "early_summary": early_summary,
        "early_by_period": early_by_period,
        "boundary_days": boundary_days,
        "store_night_counts": store_night_counts,
    }


def build_and_validate_all(project_root: Path | None = None) -> dict[str, Any]:
    paths = PipelinePaths.from_root(project_root)
    db_path = build_database(paths.project_root)
    val_df = validate_database(paths.project_root, strict=True)
    val_df.to_csv(paths.reports_dir / "database_validation.csv", index=False)
    investigations = run_investigations_and_export_docs(paths.project_root)
    return {"db_path": db_path, "validation_df": val_df, "investigations": investigations}


if __name__ == "__main__":
    out = build_and_validate_all()
    print(f"Database built: {out['db_path']}")
    print(out["validation_df"].to_string(index=False))
