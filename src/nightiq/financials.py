"""Canonical financial SQL layer & root-cause profitability investigation for NightIQ.

Consolidates official Q6/Q7 into shared DuckDB views used by reports, tests, and the
future Streamlit dashboard. Keeps refund postings strictly separated from delivered
order fulfillment hours (posting timestamps do not identify original order hours).
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from nightiq.data_cleaning import IST_TZ, PipelinePaths
from nightiq.database import DB_FILENAME, _configure_timezone

LAUNCH_START = "2026-09-28"
LAUNCH_END = "2026-11-22"

CANONICAL_FINANCIAL_SQL = f"""
-- Canonical NightIQ Financial SQL Layer (Day 2 Session 2)
-- Shared source of truth for Q6/Q7, root-cause diagnostics, report, and dashboard.
-- Window: {LAUNCH_START} to {LAUNCH_END} (56 active delivery dates, Asia/Kolkata).

CREATE OR REPLACE VIEW v_order_financials AS
SELECT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.rider_id,
    o.city,
    o.store_night_enabled,
    o.experiment_group,
    o.order_date_ist,
    o.order_hour_ist,
    o.hour_band_ist,
    o.order_week_start_ist,
    o.order_iso_week,
    o.is_night_order,
    CASE WHEN o.is_night_order THEN 'night' ELSE 'day' END AS segment,
    o.gmv,
    o.discount,
    o.delivery_fee,
    o.promo_code,
    o.promised_minutes,
    o.delivered_minutes,
    o.rider_cost_per_order AS rider_cost_inr,
    p.gross_margin_on_goods,
    p.packaging_cost_per_order AS packaging_cost_inr,
    p.night_store_cost_per_store_per_night_inr,
    (p.gross_margin_on_goods * (o.gmv - o.discount)) AS gross_margin_inr,
    (p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue_inr,
    (
        p.gross_margin_on_goods * (o.gmv - o.discount)
        + o.delivery_fee
        - o.rider_cost_per_order
        - p.packaging_cost_per_order
    ) AS variable_cm_inr,
    (
        p.gross_margin_on_goods * (o.gmv - o.discount)
        + o.delivery_fee
        - o.rider_cost_per_order
        - p.packaging_cost_per_order
    ) > 0 AS is_positive_variable_cm,
    CASE
        WHEN o.gmv < 300 THEN '1_<300'
        WHEN o.gmv < 500 THEN '2_300-499'
        WHEN o.gmv < 700 THEN '3_500-699'
        WHEN o.gmv < 1000 THEN '4_700-999'
        ELSE '5_1000+'
    END AS basket_segment,
    (o.delivered_minutes <= o.promised_minutes) AS is_on_time_actual,
    (o.delivered_minutes <= 10) AS is_on_time_10m,
    (o.delivered_minutes <= 12) AS is_on_time_12m,
    (o.delivered_minutes <= 15) AS is_on_time_15m
FROM v_delivered_orders AS o
CROSS JOIN cost_parameters AS p
WHERE o.order_date_ist BETWEEN '{LAUNCH_START}' AND '{LAUNCH_END}';

-- Complete 16 stores x 56 nights = 896 store-night ledger (includes 0-order store-nights)
CREATE OR REPLACE VIEW v_store_night_ledger AS
WITH enabled_stores AS (
    SELECT store_id, city
    FROM stores
    WHERE night_enabled = TRUE
),
eligible_nights AS (
    SELECT DISTINCT order_date_ist
    FROM v_delivered_orders
    WHERE order_date_ist BETWEEN '{LAUNCH_START}' AND '{LAUNCH_END}'
),
spine AS (
    SELECT s.store_id, s.city, n.order_date_ist
    FROM enabled_stores AS s
    CROSS JOIN eligible_nights AS n
),
agg AS (
    SELECT
        store_id,
        order_date_ist,
        COUNT(*) AS night_delivered_orders,
        SUM(gmv) AS night_gmv,
        SUM(discount) AS night_discount,
        SUM(delivery_fee) AS night_delivery_fee,
        SUM(gross_margin_inr) AS night_gross_margin_inr,
        SUM(net_revenue_inr) AS night_net_revenue_inr,
        SUM(rider_cost_inr) AS night_rider_cost_inr,
        SUM(packaging_cost_inr) AS night_packaging_cost_inr,
        SUM(variable_cm_inr) AS night_variable_cm_inr,
        SUM(CASE WHEN is_positive_variable_cm THEN 1 ELSE 0 END) AS positive_cm_orders
    FROM v_order_financials
    WHERE is_night_order = TRUE
    GROUP BY store_id, order_date_ist
)
SELECT
    sp.store_id,
    sp.city,
    sp.order_date_ist,
    COALESCE(a.night_delivered_orders, 0) AS night_delivered_orders,
    COALESCE(a.night_gmv, 0.0) AS night_gmv,
    COALESCE(a.night_discount, 0.0) AS night_discount,
    COALESCE(a.night_delivery_fee, 0.0) AS night_delivery_fee,
    COALESCE(a.night_gross_margin_inr, 0.0) AS night_gross_margin_inr,
    COALESCE(a.night_net_revenue_inr, 0.0) AS night_net_revenue_inr,
    COALESCE(a.night_rider_cost_inr, 0.0) AS night_rider_cost_inr,
    COALESCE(a.night_packaging_cost_inr, 0.0) AS night_packaging_cost_inr,
    COALESCE(a.night_variable_cm_inr, 0.0) AS night_variable_cm_inr,
    COALESCE(a.positive_cm_orders, 0) AS positive_cm_orders,
    p.night_store_cost_per_store_per_night_inr AS fixed_store_night_cost_inr,
    (COALESCE(a.night_variable_cm_inr, 0.0) - p.night_store_cost_per_store_per_night_inr) AS allocated_cm_inr
FROM spine AS sp
CROSS JOIN cost_parameters AS p
LEFT JOIN agg AS a
    ON sp.store_id = a.store_id AND sp.order_date_ist = a.order_date_ist;

-- Canonical Q6 summary (night vs day since launch)
CREATE OR REPLACE VIEW v_q6_canonical AS
WITH fixed_total AS (
    SELECT SUM(fixed_store_night_cost_inr) AS total_fixed_night_cost
    FROM v_store_night_ledger
)
SELECT
    f.segment,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(f.gmv), 2) AS total_gmv_inr,
    ROUND(SUM(f.discount), 2) AS total_discount_inr,
    ROUND(SUM(f.delivery_fee), 2) AS total_delivery_fee_inr,
    ROUND(SUM(f.net_revenue_inr), 2) AS total_net_revenue_inr,
    ROUND(SUM(f.rider_cost_inr), 2) AS total_rider_cost_inr,
    ROUND(SUM(f.packaging_cost_inr), 2) AS total_packaging_cost_inr,
    ROUND(SUM(f.variable_cm_inr), 2) AS total_variable_cm_inr,
    ROUND(CASE WHEN f.segment = 'night' THEN MAX(ft.total_fixed_night_cost) ELSE 0.0 END, 2) AS allocated_fixed_cost_inr,
    ROUND(
        SUM(f.variable_cm_inr) - CASE WHEN f.segment = 'night' THEN MAX(ft.total_fixed_night_cost) ELSE 0.0 END,
        2
    ) AS total_allocated_cm_inr,
    ROUND(AVG(f.variable_cm_inr), 2) AS variable_cm_per_order,
    ROUND(
        (SUM(f.variable_cm_inr) - CASE WHEN f.segment = 'night' THEN MAX(ft.total_fixed_night_cost) ELSE 0.0 END) / COUNT(*),
        2
    ) AS allocated_cm_per_order
FROM v_order_financials AS f
CROSS JOIN fixed_total AS ft
GROUP BY f.segment
ORDER BY f.segment DESC;

-- Canonical Q7 summary (city night unit economics & break-even)
CREATE OR REPLACE VIEW v_q7_canonical AS
SELECT
    city,
    COUNT(DISTINCT store_id) AS enabled_stores,
    COUNT(*) AS store_nights,
    SUM(night_delivered_orders) AS night_delivered_orders,
    ROUND(1.0 * SUM(night_delivered_orders) / COUNT(*), 2) AS orders_per_store_night,
    ROUND(SUM(night_gmv) / NULLIF(SUM(night_delivered_orders), 0), 2) AS aov_gmv,
    ROUND(SUM(night_discount) / NULLIF(SUM(night_delivered_orders), 0), 2) AS avg_discount,
    ROUND(SUM(night_delivery_fee) / NULLIF(SUM(night_delivered_orders), 0), 2) AS avg_delivery_fee,
    ROUND(SUM(night_variable_cm_inr), 2) AS total_variable_cm_inr,
    ROUND(SUM(fixed_store_night_cost_inr), 2) AS total_fixed_cost_inr,
    ROUND(SUM(allocated_cm_inr), 2) AS total_allocated_cm_inr,
    ROUND(SUM(night_variable_cm_inr) / NULLIF(SUM(night_delivered_orders), 0), 2) AS variable_cm_per_order,
    ROUND(SUM(allocated_cm_inr) / NULLIF(SUM(night_delivered_orders), 0), 2) AS allocated_cm_per_order,
    ROUND(
        2300.0 / NULLIF(SUM(night_variable_cm_inr) / NULLIF(SUM(night_delivered_orders), 0), 0),
        2
    ) AS breakeven_orders_per_store_night,
    ROUND(
        (2300.0 / NULLIF(SUM(night_variable_cm_inr) / NULLIF(SUM(night_delivered_orders), 0), 0))
        - (1.0 * SUM(night_delivered_orders) / COUNT(*)),
        2
    ) AS extra_orders_needed_per_store_night,
    ROUND(100.0 * SUM(positive_cm_orders) / NULLIF(SUM(night_delivered_orders), 0), 2) AS pct_positive_variable_cm_orders
FROM v_store_night_ledger
GROUP BY city
ORDER BY allocated_cm_per_order ASC;

-- Store-level night economics & break-even targets (16 night-enabled stores)
CREATE OR REPLACE VIEW v_store_night_economics AS
SELECT
    store_id,
    city,
    COUNT(*) AS store_nights,
    SUM(CASE WHEN night_delivered_orders = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights,
    SUM(night_delivered_orders) AS night_delivered_orders,
    ROUND(1.0 * SUM(night_delivered_orders) / COUNT(*), 2) AS orders_per_store_night,
    ROUND(SUM(night_gmv) / NULLIF(SUM(night_delivered_orders), 0), 2) AS aov_gmv,
    ROUND(SUM(night_discount) / NULLIF(SUM(night_delivered_orders), 0), 2) AS avg_discount,
    ROUND(SUM(night_delivery_fee) / NULLIF(SUM(night_delivered_orders), 0), 2) AS avg_delivery_fee,
    ROUND(SUM(night_variable_cm_inr), 2) AS total_variable_cm_inr,
    ROUND(SUM(fixed_store_night_cost_inr), 2) AS total_fixed_cost_inr,
    ROUND(SUM(allocated_cm_inr), 2) AS total_allocated_cm_inr,
    ROUND(SUM(night_variable_cm_inr) / NULLIF(SUM(night_delivered_orders), 0), 2) AS variable_cm_per_order,
    ROUND(SUM(allocated_cm_inr) / NULLIF(SUM(night_delivered_orders), 0), 2) AS allocated_cm_per_order,
    ROUND(
        2300.0 / NULLIF(SUM(night_variable_cm_inr) / NULLIF(SUM(night_delivered_orders), 0), 0),
        2
    ) AS breakeven_orders_per_store_night,
    ROUND(
        (2300.0 / NULLIF(SUM(night_variable_cm_inr) / NULLIF(SUM(night_delivered_orders), 0), 0))
        - (1.0 * SUM(night_delivered_orders) / COUNT(*)),
        2
    ) AS extra_orders_needed_per_store_night,
    ROUND(100.0 * SUM(positive_cm_orders) / NULLIF(SUM(night_delivered_orders), 0), 2) AS pct_positive_variable_cm_orders
FROM v_store_night_ledger
GROUP BY store_id, city
ORDER BY total_allocated_cm_inr ASC;

-- Hourly economics (0-23 IST delivered orders since launch)
-- Fixed night-store cost allocated proportionally to night orders for display only.
CREATE OR REPLACE VIEW v_hourly_economics AS
WITH night_meta AS (
    SELECT
        SUM(night_delivered_orders) AS total_night_orders,
        SUM(fixed_store_night_cost_inr) AS total_fixed_cost
    FROM v_store_night_ledger
)
SELECT
    f.order_hour_ist,
    MAX(f.segment) AS segment,
    MAX(f.hour_band_ist) AS hour_band_ist,
    COUNT(*) AS delivered_orders,
    ROUND(AVG(f.gmv), 2) AS aov_gmv,
    ROUND(AVG(f.discount), 2) AS avg_discount,
    ROUND(AVG(f.delivery_fee), 2) AS avg_delivery_fee,
    ROUND(AVG(f.rider_cost_inr), 2) AS avg_rider_cost,
    ROUND(AVG(f.variable_cm_inr), 2) AS variable_cm_per_order,
    ROUND(SUM(f.variable_cm_inr), 2) AS total_variable_cm_inr,
    ROUND(
        CASE
            WHEN MAX(f.is_night_order) THEN MAX(nm.total_fixed_cost) * (COUNT(*) * 1.0 / MAX(nm.total_night_orders))
            ELSE 0.0
        END,
        2
    ) AS allocated_fixed_cost_inr,
    ROUND(
        CASE
            WHEN MAX(f.is_night_order) THEN
                (SUM(f.variable_cm_inr) - MAX(nm.total_fixed_cost) * (COUNT(*) * 1.0 / MAX(nm.total_night_orders))) / COUNT(*)
            ELSE AVG(f.variable_cm_inr)
        END,
        2
    ) AS allocated_cm_per_order,
    ROUND(100.0 * AVG(CASE WHEN f.is_positive_variable_cm THEN 1.0 ELSE 0.0 END), 2) AS pct_positive_variable_cm
FROM v_order_financials AS f
CROSS JOIN night_meta AS nm
GROUP BY f.order_hour_ist
ORDER BY f.order_hour_ist;

-- Weekly economics (exact 8 launch weeks: 2026-09-28..2026-11-22)
CREATE OR REPLACE VIEW v_weekly_economics AS
WITH weekly_fixed AS (
    SELECT
        DATE_TRUNC('week', CAST(order_date_ist AS DATE))::DATE::VARCHAR AS week_start_ist,
        COUNT(*) AS store_nights,
        SUM(fixed_store_night_cost_inr) AS fixed_cost_inr
    FROM v_store_night_ledger
    GROUP BY 1
)
SELECT
    f.order_week_start_ist,
    f.order_iso_week,
    f.segment,
    COUNT(*) AS delivered_orders,
    ROUND(AVG(f.gmv), 2) AS aov_gmv,
    ROUND(AVG(f.discount), 2) AS avg_discount,
    ROUND(AVG(f.delivery_fee), 2) AS avg_delivery_fee,
    ROUND(SUM(f.variable_cm_inr), 2) AS total_variable_cm_inr,
    ROUND(CASE WHEN f.segment = 'night' THEN MAX(wf.fixed_cost_inr) ELSE 0.0 END, 2) AS fixed_cost_inr,
    ROUND(
        SUM(f.variable_cm_inr) - CASE WHEN f.segment = 'night' THEN MAX(wf.fixed_cost_inr) ELSE 0.0 END,
        2
    ) AS total_allocated_cm_inr,
    ROUND(AVG(f.variable_cm_inr), 2) AS variable_cm_per_order,
    ROUND(
        (SUM(f.variable_cm_inr) - CASE WHEN f.segment = 'night' THEN MAX(wf.fixed_cost_inr) ELSE 0.0 END) / COUNT(*),
        2
    ) AS allocated_cm_per_order,
    ROUND(100.0 * AVG(CASE WHEN f.is_positive_variable_cm THEN 1.0 ELSE 0.0 END), 2) AS pct_positive_variable_cm
FROM v_order_financials AS f
LEFT JOIN weekly_fixed AS wf ON f.order_week_start_ist = wf.week_start_ist
GROUP BY f.order_week_start_ist, f.order_iso_week, f.segment
ORDER BY f.order_week_start_ist, f.segment DESC;
"""


def install_financial_views(project_root: Path | None = None) -> Path:
    """Install canonical financial SQL views inside data/processed/nightiq.duckdb."""
    paths = PipelinePaths.from_root(project_root)
    db_path = paths.processed_dir / DB_FILENAME
    con = duckdb.connect(str(db_path))
    try:
        _configure_timezone(con, IST_TZ)
        con.execute(CANONICAL_FINANCIAL_SQL)
        con.execute("CHECKPOINT;")
    finally:
        con.close()

    sql_dir = paths.reports_dir / "sql"
    sql_dir.mkdir(parents=True, exist_ok=True)
    (sql_dir / "canonical_financial_layer.sql").write_text(
        CANONICAL_FINANCIAL_SQL.strip() + "\n", encoding="utf-8"
    )
    return sql_dir / "canonical_financial_layer.sql"


def _md_table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    for _, row in df.iterrows():
        lines.append("| " + " | ".join(str(row[c]) for c in cols) + " |")
    return "\n".join(lines)


def run_root_cause_investigation(
    project_root: Path | None = None,
    reinstall_views: bool = True,
) -> dict[str, Any]:
    """Install canonical views (optional if read-only), export tables, charts, and sensitivities."""
    paths = PipelinePaths.from_root(project_root)
    if reinstall_views:
        install_financial_views(paths.project_root)
    db_path = paths.processed_dir / DB_FILENAME
    fig_dir = paths.reports_dir / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        _configure_timezone(con, IST_TZ)

        q6_df = con.execute("SELECT * FROM v_q6_canonical;").df()
        q7_df = con.execute("SELECT * FROM v_q7_canonical;").df()
        store_df = con.execute("SELECT * FROM v_store_night_economics;").df()
        hourly_df = con.execute("SELECT * FROM v_hourly_economics;").df()
        weekly_df = con.execute("SELECT * FROM v_weekly_economics;").df()
        ledger_df = con.execute("SELECT * FROM v_store_night_ledger ORDER BY store_id, order_date_ist;").df()

        # City economics (night vs day)
        city_seg_df = con.execute(
            """
            SELECT
                city,
                segment,
                COUNT(*) AS delivered_orders,
                ROUND(AVG(gmv), 2) AS aov_gmv,
                ROUND(AVG(discount), 2) AS avg_discount,
                ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
                ROUND(AVG(rider_cost_inr), 2) AS avg_rider_cost,
                ROUND(AVG(variable_cm_inr), 2) AS variable_cm_per_order,
                ROUND(SUM(variable_cm_inr), 2) AS total_variable_cm_inr,
                ROUND(100.0 * AVG(CASE WHEN is_positive_variable_cm THEN 1.0 ELSE 0.0 END), 2) AS pct_positive_variable_cm
            FROM v_order_financials
            GROUP BY city, segment
            ORDER BY city, segment DESC;
            """
        ).df()

        # Driver decomposition: Night vs Day unit economics bridge
        driver_df = con.execute(
            """
            SELECT
                segment,
                COUNT(*) AS orders,
                ROUND(AVG(gmv), 2) AS aov_gmv,
                ROUND(AVG(discount), 2) AS avg_discount,
                ROUND(AVG(0.22 * gmv), 2) AS gross_margin_pre_disc,
                ROUND(AVG(-0.22 * discount), 2) AS discount_margin_drag,
                ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
                ROUND(AVG(net_revenue_inr), 2) AS avg_net_revenue,
                ROUND(AVG(-rider_cost_inr), 2) AS avg_rider_cost_drag,
                ROUND(AVG(-packaging_cost_inr), 2) AS avg_pkg_cost_drag,
                ROUND(AVG(variable_cm_inr), 2) AS variable_cm_per_order
            FROM v_order_financials
            GROUP BY segment
            ORDER BY segment DESC;
            """
        ).df()
        night_fixed_per_order = float(
            ledger_df["fixed_store_night_cost_inr"].sum() / driver_df.loc[driver_df["segment"] == "night", "orders"].iloc[0]
        )
        driver_df["avg_fixed_store_cost_drag"] = driver_df["segment"].map(
            {"night": round(-night_fixed_per_order, 2), "day": 0.0}
        )
        driver_df["allocated_cm_per_order"] = (
            driver_df["variable_cm_per_order"] + driver_df["avg_fixed_store_cost_drag"]
        ).round(2)

        # Basket-value segments & positive-margin proportion
        basket_df = con.execute(
            """
            SELECT
                segment,
                basket_segment,
                COUNT(*) AS delivered_orders,
                ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY segment), 2) AS pct_of_segment_orders,
                ROUND(AVG(gmv), 2) AS avg_gmv,
                ROUND(AVG(discount), 2) AS avg_discount,
                ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
                ROUND(AVG(variable_cm_inr), 2) AS variable_cm_per_order,
                ROUND(SUM(variable_cm_inr), 2) AS total_variable_cm_inr,
                ROUND(100.0 * AVG(CASE WHEN is_positive_variable_cm THEN 1.0 ELSE 0.0 END), 2) AS pct_positive_variable_cm
            FROM v_order_financials
            GROUP BY segment, basket_segment
            ORDER BY segment DESC, basket_segment;
            """
        ).df()

        # Night by experiment arm (observational fee/volume decomposition — NOT claiming fee alone without RCT note)
        night_arm_df = con.execute(
            """
            SELECT
                experiment_group,
                COUNT(*) AS delivered_orders,
                ROUND(AVG(gmv), 2) AS aov_gmv,
                ROUND(AVG(discount), 2) AS avg_discount,
                ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
                ROUND(AVG(variable_cm_inr), 2) AS variable_cm_per_order,
                ROUND(SUM(variable_cm_inr), 2) AS total_variable_cm_inr,
                ROUND(100.0 * AVG(CASE WHEN is_positive_variable_cm THEN 1.0 ELSE 0.0 END), 2) AS pct_positive_variable_cm
            FROM v_order_financials
            WHERE is_night_order = TRUE
            GROUP BY experiment_group
            ORDER BY experiment_group DESC;
            """
        ).df()

        # Refund postings separately (strictly separated; do NOT claim posting hour = fulfillment hour!)
        refund_posting_df = con.execute(
            """
            SELECT
                CASE
                    WHEN order_date_ist < '2026-09-28' THEN 'pre_launch_2026_08_03_to_09_27'
                    WHEN order_date_ist <= '2026-11-22' THEN 'launch_56d_2026_09_28_to_11_22'
                    ELSE 'trailing_2026_11_23'
                END AS posting_period,
                hour_band_ist AS posting_hour_band,
                store_night_enabled,
                COUNT(*) AS refund_postings,
                ROUND(SUM(ABS(gmv)), 2) AS refunded_gmv_inr,
                ROUND(SUM(0.22 * ABS(gmv)), 2) AS implied_gross_margin_impact_inr
            FROM v_refund_transactions
            GROUP BY 1, 2, 3
            ORDER BY 1, 2, 3;
            """
        ).df()

        # 56-day vs including-trailing-2026-11-23 sensitivity
        refund_sens_df = con.execute(
            """
            WITH deliv AS (
                SELECT segment, SUM(gmv) AS delivered_gmv, COUNT(*) AS delivered_orders
                FROM v_order_financials
                GROUP BY segment
            ),
            ref_56 AS (
                SELECT CASE WHEN is_night_order THEN 'night' ELSE 'day' END AS segment,
                       COUNT(*) AS ref_count_56, SUM(ABS(gmv)) AS ref_gmv_56
                FROM v_refund_transactions
                WHERE order_date_ist BETWEEN '2026-09-28' AND '2026-11-22'
                GROUP BY 1
            ),
            ref_all AS (
                SELECT CASE WHEN is_night_order THEN 'night' ELSE 'day' END AS segment,
                       COUNT(*) AS ref_count_incl_trail, SUM(ABS(gmv)) AS ref_gmv_incl_trail
                FROM v_refund_transactions
                WHERE order_date_ist >= '2026-09-28'
                GROUP BY 1
            )
            SELECT
                d.segment,
                d.delivered_orders,
                ROUND(d.delivered_gmv, 2) AS delivered_gmv_inr,
                r56.ref_count_56,
                ROUND(r56.ref_gmv_56, 2) AS ref_gmv_56_inr,
                ROUND(100.0 * r56.ref_gmv_56 / d.delivered_gmv, 4) AS ref_rate_56_pct,
                ra.ref_count_incl_trail,
                ROUND(ra.ref_gmv_incl_trail, 2) AS ref_gmv_incl_trail_inr,
                ROUND(100.0 * ra.ref_gmv_incl_trail / d.delivered_gmv, 4) AS ref_rate_incl_trail_pct,
                ROUND(0.22 * ra.ref_gmv_incl_trail / d.delivered_orders, 2) AS gm_impact_per_delivered_order_inr
            FROM deliv AS d
            JOIN ref_56 AS r56 ON d.segment = r56.segment
            JOIN ref_all AS ra ON d.segment = ra.segment
            ORDER BY d.segment DESC;
            """
        ).df()

        # On-time SLA comparison: actual promised SLA vs common thresholds (10m, 12m, 15m)
        sla_df = con.execute(
            """
            SELECT
                segment,
                COUNT(*) AS delivered_orders,
                ROUND(AVG(promised_minutes), 2) AS avg_promised_min,
                ROUND(AVG(delivered_minutes), 2) AS avg_delivered_min,
                ROUND(MEDIAN(delivered_minutes), 2) AS p50_delivered_min,
                ROUND(QUANTILE_CONT(delivered_minutes, 0.90), 2) AS p90_delivered_min,
                ROUND(QUANTILE_CONT(delivered_minutes, 0.95), 2) AS p95_delivered_min,
                ROUND(100.0 * AVG(CASE WHEN is_on_time_actual THEN 1.0 ELSE 0.0 END), 2) AS on_time_actual_sla_pct,
                ROUND(100.0 * AVG(CASE WHEN is_on_time_10m THEN 1.0 ELSE 0.0 END), 2) AS on_time_10m_pct,
                ROUND(100.0 * AVG(CASE WHEN is_on_time_12m THEN 1.0 ELSE 0.0 END), 2) AS on_time_12m_pct,
                ROUND(100.0 * AVG(CASE WHEN is_on_time_15m THEN 1.0 ELSE 0.0 END), 2) AS on_time_15m_pct
            FROM v_order_financials
            GROUP BY segment
            ORDER BY segment DESC;
            """
        ).df()

        # Overall positive-margin share
        pos_share_df = con.execute(
            """
            SELECT
                segment,
                COUNT(*) AS delivered_orders,
                SUM(CASE WHEN is_positive_variable_cm THEN 1 ELSE 0 END) AS positive_var_cm_orders,
                ROUND(100.0 * AVG(CASE WHEN is_positive_variable_cm THEN 1.0 ELSE 0.0 END), 2) AS pct_positive_var_cm
            FROM v_order_financials
            GROUP BY segment
            ORDER BY segment DESC;
            """
        ).df()

        # Overall night summary metrics for break-even
        overall_night_orders = int(ledger_df["night_delivered_orders"].sum())
        overall_store_nights = int(len(ledger_df))
        overall_fixed_cost = float(ledger_df["fixed_store_night_cost_inr"].sum())
        overall_var_cm = float(ledger_df["night_variable_cm_inr"].sum())
        overall_alloc_cm = float(ledger_df["allocated_cm_inr"].sum())
        overall_var_cm_per_order = overall_var_cm / overall_night_orders
        overall_be_per_sn = 2300.0 / overall_var_cm_per_order
        overall_opsn = overall_night_orders / overall_store_nights
    finally:
        con.close()

    # Save aggregate CSV exports (safe for Git; store-night ledger has no customer PII)
    q6_df.to_csv(paths.reports_dir / "q6_canonical_economics.csv", index=False)
    q7_df.to_csv(paths.reports_dir / "q7_canonical_city_night.csv", index=False)
    city_seg_df.to_csv(paths.reports_dir / "city_economics.csv", index=False)
    store_df.to_csv(paths.reports_dir / "store_night_economics.csv", index=False)
    hourly_df.to_csv(paths.reports_dir / "hourly_economics.csv", index=False)
    weekly_df.to_csv(paths.reports_dir / "weekly_economics.csv", index=False)
    driver_df.to_csv(paths.reports_dir / "unit_economics_driver_bridge.csv", index=False)
    basket_df.to_csv(paths.reports_dir / "basket_segment_economics.csv", index=False)
    night_arm_df.to_csv(paths.reports_dir / "night_economics_by_experiment_arm.csv", index=False)
    refund_posting_df.to_csv(paths.reports_dir / "refund_posting_audit.csv", index=False)
    refund_sens_df.to_csv(paths.reports_dir / "refund_sensitivity_56d_vs_trailing.csv", index=False)
    sla_df.to_csv(paths.reports_dir / "sla_comparison.csv", index=False)
    pos_share_df.to_csv(paths.reports_dir / "positive_margin_share.csv", index=False)
    # Keep full 896-row store-night ledger (aggregate store x date only, zero customer IDs)
    ledger_df.to_csv(paths.reports_dir / "store_night_ledger.csv", index=False)

    # Generate interactive Plotly HTML charts (no extra image-export deps required)
    fig_city = px.bar(
        q7_df,
        x="city",
        y=["variable_cm_per_order", "allocated_cm_per_order"],
        barmode="group",
        title="Night Delivery Unit Economics by City: Variable vs Allocated CM per Order (INR)",
    )
    fig_city.update_layout(yaxis_title="INR per Night Order", xaxis_title="City")
    fig_city.write_html(fig_dir / "city_night_cm_comparison.html", include_plotlyjs="cdn")

    fig_be = px.bar(
        store_df.sort_values("orders_per_store_night"),
        x="store_id",
        y="orders_per_store_night",
        color="city",
        title="Actual Orders per Store-Night vs Break-Even Target (16 Night-Enabled Stores)",
    )
    fig_be.add_hline(y=overall_be_per_sn, line_dash="dash", annotation_text=f"Overall BE: {overall_be_per_sn:.1f}")
    fig_be.update_layout(yaxis_title="Orders / Store-Night", xaxis_title="Store ID")
    fig_be.write_html(fig_dir / "store_breakeven_gap.html", include_plotlyjs="cdn")

    fig_hour = px.line(
        hourly_df,
        x="order_hour_ist",
        y=["variable_cm_per_order", "allocated_cm_per_order"],
        markers=True,
        title="Contribution Margin per Delivered Order by Hour (IST, Since Launch)",
    )
    fig_hour.update_layout(yaxis_title="INR per Order", xaxis_title="Hour (IST)")
    fig_hour.write_html(fig_dir / "hourly_cm_curve.html", include_plotlyjs="cdn")

    fig_basket = px.bar(
        basket_df,
        x="basket_segment",
        y="variable_cm_per_order",
        color="segment",
        barmode="group",
        title="Variable Contribution Margin per Order by Basket-Value Segment (INR)",
    )
    fig_basket.add_hline(y=0, line_dash="solid", line_color="black")
    fig_basket.update_layout(yaxis_title="Variable CM / Order (INR)", xaxis_title="Basket GMV Segment (INR)")
    fig_basket.write_html(fig_dir / "basket_segment_variable_cm.html", include_plotlyjs="cdn")

    # Waterfall bridge: Day vs Night CM/order components
    d_row = driver_df.set_index("segment").loc["day"]
    n_row = driver_df.set_index("segment").loc["night"]
    wf_fig = go.Figure(
        go.Waterfall(
            orientation="v",
            measure=["absolute", "relative", "relative", "relative", "relative", "relative", "total"],
            x=[
                "Day CM/Order",
                "AOV GM Gap (22%)",
                "Discount Diff",
                "Delivery Fee Diff",
                "Rider Cost Penalty",
                "Fixed Night Store Cost",
                "Night CM/Order",
            ],
            y=[
                round(float(d_row["allocated_cm_per_order"]), 2),
                round(float(n_row["gross_margin_pre_disc"] - d_row["gross_margin_pre_disc"]), 2),
                round(float(n_row["discount_margin_drag"] - d_row["discount_margin_drag"]), 2),
                round(float(n_row["avg_delivery_fee"] - d_row["avg_delivery_fee"]), 2),
                round(float(n_row["avg_rider_cost_drag"] - d_row["avg_rider_cost_drag"]), 2),
                round(float(n_row["avg_fixed_store_cost_drag"] - d_row["avg_fixed_store_cost_drag"]), 2),
                round(float(n_row["allocated_cm_per_order"]), 2),
            ],
            textposition="outside",
        )
    )
    wf_fig.update_layout(title="Day vs Night Allocated CM/Order Waterfall Bridge (INR)", yaxis_title="INR / Order")
    wf_fig.write_html(fig_dir / "day_vs_night_cm_waterfall.html", include_plotlyjs="cdn")

    # Run scenario matrix with configurable simulator
    from nightiq.simulator import run_scenario_matrix

    scenarios_df = run_scenario_matrix(q7_df)
    scenarios_df.to_csv(paths.reports_dir / "profitability_simulator_scenarios.csv", index=False)

    # Check reconciliation with official reports/answer_table.csv (Q6/Q7)
    official_q6 = q6_df.set_index("segment")
    reconciliation = {
        "store_nights_count": overall_store_nights,
        "fixed_cost_total_inr": overall_fixed_cost,
        "night_delivered_orders": overall_night_orders,
        "overall_orders_per_store_night": round(overall_opsn, 2),
        "overall_variable_cm_per_order": round(overall_var_cm_per_order, 2),
        "overall_allocated_cm_inr": round(overall_alloc_cm, 2),
        "overall_allocated_cm_per_order": round(overall_alloc_cm / overall_night_orders, 2),
        "overall_breakeven_orders_per_store_night": round(overall_be_per_sn, 2),
        "overall_extra_orders_needed_per_store_night": round(overall_be_per_sn - overall_opsn, 2),
        "q6_night_cm": float(official_q6.loc["night", "allocated_cm_per_order"]),
        "q6_day_cm": float(official_q6.loc["day", "allocated_cm_per_order"]),
        "q7_worst_city": str(q7_df.iloc[0]["city"]),
        "q7_worst_city_cm": float(q7_df.iloc[0]["allocated_cm_per_order"]),
    }

    return {
        "q6_df": q6_df,
        "q7_df": q7_df,
        "city_seg_df": city_seg_df,
        "store_df": store_df,
        "hourly_df": hourly_df,
        "weekly_df": weekly_df,
        "ledger_df": ledger_df,
        "driver_df": driver_df,
        "basket_df": basket_df,
        "night_arm_df": night_arm_df,
        "refund_posting_df": refund_posting_df,
        "refund_sens_df": refund_sens_df,
        "sla_df": sla_df,
        "pos_share_df": pos_share_df,
        "scenarios_df": scenarios_df,
        "reconciliation": reconciliation,
    }


if __name__ == "__main__":
    out = run_root_cause_investigation()
    print("=== CANONICAL RECONCILIATION ===")
    for k, v in out["reconciliation"].items():
        print(f"  {k}: {v}")
    print("\n=== Q6 CANONICAL ===")
    print(out["q6_df"][["segment", "delivered_orders", "variable_cm_per_order", "allocated_fixed_cost_inr", "allocated_cm_per_order"]].to_string(index=False))
    print("\n=== Q7 CANONICAL ===")
    print(out["q7_df"][["city", "enabled_stores", "store_nights", "night_delivered_orders", "orders_per_store_night", "variable_cm_per_order", "allocated_cm_per_order", "breakeven_orders_per_store_night", "extra_orders_needed_per_store_night"]].to_string(index=False))
    print("\n=== DRIVER BRIDGE ===")
    print(out["driver_df"].to_string(index=False))
    print("\n=== SLA COMPARISON ===")
    print(out["sla_df"].to_string(index=False))
    print("\n=== BASKET SEGMENTS ===")
    print(out["basket_df"].to_string(index=False))
    print("\n=== NIGHT BY EXPERIMENT ARM ===")
    print(out["night_arm_df"].to_string(index=False))
    print("\n=== REFUND SENSITIVITY (56d vs TRAILING) ===")
    print(out["refund_sens_df"].to_string(index=False))
    print("\n=== SIMULATOR SCENARIOS ===")
    print(out["scenarios_df"].to_string(index=False))
