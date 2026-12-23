"""Read-only DuckDB query layer for the NightIQ Streamlit Executive Dashboard.

Every metric is recomputed directly from underlying numerators and denominators
on the canonical financial definitions (never averaging subgroup ratios).
Shared fixed night-store costs (Rs 2,300/store/night on night-enabled stores
during 2026-09-28..2026-11-22) are NEVER arbitrarily assigned to individual
experiment arms.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from nightiq.data_cleaning import IST_TZ, PipelinePaths
from nightiq.database import DB_FILENAME, _configure_timezone
from nightiq.financials import LAUNCH_END, LAUNCH_START

HOUR_BAND_LABELS: dict[str, str] = {
    "night_00_03": "Night 00–03 IST",
    "early_04_05": "Early 04–05 IST",
    "day_06_21": "Day 06–21 IST",
    "late_22_23": "Late 22–23 IST",
}

PERIOD_OPTIONS: dict[str, tuple[str, str]] = {
    "Since launch (Sep 28–Nov 22)": (LAUNCH_START, LAUNCH_END),
    "Pre-launch (Aug 3–Sep 27)": ("2026-08-03", "2026-09-27"),
    "All dates (Aug 3–Nov 22)": ("2026-08-03", LAUNCH_END),
}


@dataclass(frozen=True)
class DashboardFilters:
    cities: tuple[str, ...] = ()
    hour_bands: tuple[str, ...] = ()
    weeks: tuple[str, ...] = ()
    experiment_groups: tuple[str, ...] = ()
    stores: tuple[str, ...] = ()
    date_start: str = LAUNCH_START
    date_end: str = LAUNCH_END

    @property
    def is_single_experiment_arm(self) -> bool:
        return len(self.experiment_groups) == 1

    @property
    def includes_night_band(self) -> bool:
        return len(self.hour_bands) == 0 or ("night_00_03" in self.hour_bands)

    @property
    def includes_launch_dates(self) -> bool:
        start = self.date_start or "2026-08-03"
        end = self.date_end or LAUNCH_END
        return end >= LAUNCH_START and start <= LAUNCH_END


def open_readonly_connection(project_root: Path | None = None) -> duckdb.DuckDBPyConnection:
    paths = PipelinePaths.from_root(project_root)
    db_path = paths.processed_dir / DB_FILENAME
    con = duckdb.connect(str(db_path), read_only=True)
    _configure_timezone(con, IST_TZ)
    return con


def get_filter_options(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    cities = [r[0] for r in con.execute("SELECT DISTINCT city FROM stores ORDER BY city;").fetchall()]
    weeks = [
        r[0]
        for r in con.execute(
            "SELECT DISTINCT order_iso_week FROM v_delivered_orders ORDER BY order_iso_week;"
        ).fetchall()
    ]
    week_dates_df = con.execute(
        """
        SELECT order_iso_week, MIN(order_date_ist) AS min_date, MAX(order_date_ist) AS max_date
        FROM v_delivered_orders
        GROUP BY order_iso_week
        ORDER BY order_iso_week;
        """
    ).df()
    stores_df = con.execute(
        "SELECT store_id, city, night_enabled FROM stores ORDER BY city, store_id;"
    ).df()
    exp_groups = [
        r[0]
        for r in con.execute(
            "SELECT DISTINCT experiment_group FROM experiment_assignment ORDER BY experiment_group;"
        ).fetchall()
    ]
    hour_bands = ["night_00_03", "day_06_21", "late_22_23", "early_04_05"]
    return {
        "cities": cities,
        "weeks": weeks,
        "week_dates_df": week_dates_df,
        "stores_df": stores_df,
        "experiment_groups": exp_groups,
        "hour_bands": hour_bands,
    }


def _in_clause(col: str, values: tuple[str, ...], params: list[Any]) -> str:
    placeholders = ", ".join("?" for _ in values)
    params.extend(values)
    return f"{col} IN ({placeholders})"


def _build_order_where(f: DashboardFilters, alias: str = "o") -> tuple[str, list[Any]]:
    clauses: list[str] = [f"{alias}.order_date_ist BETWEEN ? AND ?"]
    params: list[Any] = [f.date_start or "2026-08-03", f.date_end or LAUNCH_END]
    if f.cities:
        clauses.append(_in_clause(f"{alias}.city", f.cities, params))
    if f.hour_bands:
        clauses.append(_in_clause(f"{alias}.hour_band_ist", f.hour_bands, params))
    if f.weeks:
        clauses.append(_in_clause(f"{alias}.order_iso_week", f.weeks, params))
    if f.experiment_groups:
        clauses.append(_in_clause(f"{alias}.experiment_group", f.experiment_groups, params))
    if f.stores:
        clauses.append(_in_clause(f"{alias}.store_id", f.stores, params))
    return " AND ".join(clauses), params


def _build_ledger_where(f: DashboardFilters) -> tuple[str, list[Any]]:
    """Build filter SQL for store-night ledger (city, store, date, week only)."""
    clauses: list[str] = ["l.order_date_ist BETWEEN ? AND ?"]
    params: list[Any] = [f.date_start or "2026-08-03", f.date_end or LAUNCH_END]
    if f.cities:
        clauses.append(_in_clause("l.city", f.cities, params))
    if f.stores:
        clauses.append(_in_clause("l.store_id", f.stores, params))
    if f.weeks:
        clauses.append(
            _in_clause(
                "strftime(CAST(l.order_date_ist AS DATE), '%G-W%V')",
                f.weeks,
                params,
            )
        )
    return " AND ".join(clauses), params


def query_fixed_cost_reconciliation(
    con: duckdb.DuckDBPyConnection,
    f: DashboardFilters,
) -> dict[str, Any]:
    """Reconcile canonical night store-night fixed cost & zero-order store-nights."""
    if not f.includes_night_band or not f.includes_launch_dates:
        return {
            "fixed_cost_applicable": False,
            "reason": "Fixed night-store cost applies only when night hours (00:00–03:59 IST) and launch dates (2026-09-28–2026-11-22) are included.",
            "store_nights": 0,
            "zero_order_store_nights": 0,
            "total_fixed_cost_inr": 0.0,
            "zero_order_fixed_cost_inr": 0.0,
            "allocated_to_active_sn_inr": 0.0,
        }
    if f.is_single_experiment_arm:
        return {
            "fixed_cost_applicable": False,
            "reason": "Shared fixed store-night costs are not arbitrarily assigned to an individual experiment arm.",
            "store_nights": 0,
            "zero_order_store_nights": 0,
            "total_fixed_cost_inr": 0.0,
            "zero_order_fixed_cost_inr": 0.0,
            "allocated_to_active_sn_inr": 0.0,
        }

    where_sql, params = _build_ledger_where(f)
    row = con.execute(
        f"""
        SELECT
            COUNT(*) AS store_nights,
            SUM(CASE WHEN l.night_delivered_orders = 0 THEN 1 ELSE 0 END) AS zero_order_sn,
            COALESCE(SUM(l.fixed_store_night_cost_inr), 0.0) AS total_fixed,
            COALESCE(SUM(CASE WHEN l.night_delivered_orders = 0 THEN l.fixed_store_night_cost_inr ELSE 0.0 END), 0.0) AS zero_order_fixed,
            COALESCE(SUM(CASE WHEN l.night_delivered_orders > 0 THEN l.fixed_store_night_cost_inr ELSE 0.0 END), 0.0) AS active_fixed
        FROM v_store_night_ledger AS l
        WHERE {where_sql};
        """,
        params,
    ).fetchone()

    sn = int(row[0] or 0)
    return {
        "fixed_cost_applicable": sn > 0,
        "reason": "" if sn > 0 else "No night-enabled store-nights match the selected city/store/date filters.",
        "store_nights": sn,
        "zero_order_store_nights": int(row[1] or 0),
        "total_fixed_cost_inr": float(row[2] or 0.0),
        "zero_order_fixed_cost_inr": float(row[3] or 0.0),
        "allocated_to_active_sn_inr": float(row[4] or 0.0),
    }


def query_kpis(con: duckdb.DuckDBPyConnection, f: DashboardFilters) -> dict[str, Any]:
    where_sql, params = _build_order_where(f, alias="o")
    row = con.execute(
        f"""
        WITH filtered AS (
            SELECT
                o.order_id,
                o.customer_id,
                o.gmv,
                o.discount,
                o.delivery_fee,
                o.rider_cost_per_order AS rider_cost_inr,
                p.packaging_cost_per_order AS pkg_cost_inr,
                (p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue_inr,
                (
                    p.gross_margin_on_goods * (o.gmv - o.discount)
                    + o.delivery_fee
                    - o.rider_cost_per_order
                    - p.packaging_cost_per_order
                ) AS var_cm_inr,
                (o.delivered_minutes <= o.promised_minutes) AS on_time_actual,
                (o.delivered_minutes <= 10) AS on_time_10m
            FROM v_delivered_orders AS o
            CROSS JOIN cost_parameters AS p
            WHERE {where_sql}
        ),
        cust_counts AS (
            SELECT customer_id, COUNT(DISTINCT order_id) AS n_orders
            FROM filtered
            GROUP BY customer_id
        )
        SELECT
            (SELECT COUNT(DISTINCT order_id) FROM filtered) AS delivered_orders,
            (SELECT COALESCE(SUM(gmv), 0.0) FROM filtered) AS delivered_gmv,
            (SELECT COALESCE(SUM(discount), 0.0) FROM filtered) AS total_discount,
            (SELECT COALESCE(SUM(net_revenue_inr), 0.0) FROM filtered) AS net_revenue,
            (SELECT COALESCE(SUM(var_cm_inr), 0.0) FROM filtered) AS total_variable_cm,
            (SELECT COALESCE(SUM(CASE WHEN on_time_actual THEN 1 ELSE 0 END), 0) FROM filtered) AS on_time_orders,
            (SELECT COALESCE(SUM(CASE WHEN on_time_10m THEN 1 ELSE 0 END), 0) FROM filtered) AS on_time_10m_orders,
            (SELECT COUNT(*) FROM cust_counts) AS unique_customers,
            (SELECT COALESCE(SUM(CASE WHEN n_orders >= 2 THEN 1 ELSE 0 END), 0) FROM cust_counts) AS repeat_customers;
        """,
        params,
    ).fetchone()

    # Refund GMV matching filter slice (posting-date basis, separately labeled)
    ref_where, ref_params = _build_order_where(f, alias="o")
    ref_row = con.execute(
        f"""
        SELECT COUNT(DISTINCT o.order_id), COALESCE(SUM(ABS(o.gmv)), 0.0)
        FROM v_refund_transactions AS o
        WHERE {ref_where};
        """,
        ref_params,
    ).fetchone()

    orders = int(row[0] or 0)
    gmv = float(row[1] or 0.0)
    total_disc = float(row[2] or 0.0)
    net_rev = float(row[3] or 0.0)
    total_var_cm = float(row[4] or 0.0)
    on_time_orders = int(row[5] or 0)
    on_time_10m_orders = int(row[6] or 0)
    unique_cust = int(row[7] or 0)
    repeat_cust = int(row[8] or 0)
    ref_count = int(ref_row[0] or 0)
    ref_gmv = float(ref_row[1] or 0.0)

    fixed_info = query_fixed_cost_reconciliation(con, f)
    fixed_cost = fixed_info["total_fixed_cost_inr"] if fixed_info["fixed_cost_applicable"] else None
    total_alloc_cm = (total_var_cm - fixed_cost) if fixed_cost is not None else None

    return {
        "delivered_orders": orders,
        "delivered_gmv": gmv,
        "refund_postings": ref_count,
        "refunded_gmv": ref_gmv,
        "net_gmv": gmv - ref_gmv,
        "total_discount": total_disc,
        "net_revenue": net_rev,
        "aov": (gmv / orders) if orders > 0 else None,
        "total_variable_cm": total_var_cm,
        "variable_cm_per_order": (total_var_cm / orders) if orders > 0 else None,
        "fixed_cost_applicable": fixed_info["fixed_cost_applicable"],
        "fixed_cost_reason": fixed_info["reason"],
        "store_nights": fixed_info["store_nights"],
        "zero_order_store_nights": fixed_info["zero_order_store_nights"],
        "fixed_cost_inr": fixed_cost,
        "zero_order_fixed_cost_inr": fixed_info["zero_order_fixed_cost_inr"],
        "total_allocated_cm": total_alloc_cm,
        "allocated_cm_per_order": (total_alloc_cm / orders) if (total_alloc_cm is not None and orders > 0) else None,
        "unique_customers": unique_cust,
        "repeat_customers": repeat_cust,
        "repeat_rate_pct": (100.0 * repeat_cust / unique_cust) if unique_cust > 0 else None,
        "on_time_orders": on_time_orders,
        "on_time_pct": (100.0 * on_time_orders / orders) if orders > 0 else None,
        "on_time_10m_pct": (100.0 * on_time_10m_orders / orders) if orders > 0 else None,
    }


def query_weekly_trends(con: duckdb.DuckDBPyConnection, f: DashboardFilters) -> pd.DataFrame:
    where_sql, params = _build_order_where(f, alias="o")
    return con.execute(
        f"""
        SELECT
            o.order_iso_week,
            MIN(o.order_week_start_ist) AS week_start_ist,
            CASE WHEN o.is_night_order THEN 'Night' ELSE 'Day' END AS segment,
            COUNT(DISTINCT o.order_id) AS delivered_orders,
            ROUND(SUM(o.gmv), 2) AS gmv,
            ROUND(SUM(p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee - o.rider_cost_per_order - p.packaging_cost_per_order), 2) AS variable_cm
        FROM v_delivered_orders AS o
        CROSS JOIN cost_parameters AS p
        WHERE {where_sql}
        GROUP BY o.order_iso_week, segment
        ORDER BY o.order_iso_week, segment DESC;
        """,
        params,
    ).df()


def query_city_profitability(con: duckdb.DuckDBPyConnection, f: DashboardFilters) -> pd.DataFrame:
    where_sql, params = _build_order_where(f, alias="o")
    city_orders = con.execute(
        f"""
        SELECT
            o.city,
            COUNT(DISTINCT o.order_id) AS delivered_orders,
            SUM(o.gmv) AS gmv,
            SUM(p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee - o.rider_cost_per_order - p.packaging_cost_per_order) AS total_variable_cm
        FROM v_delivered_orders AS o
        CROSS JOIN cost_parameters AS p
        WHERE {where_sql}
        GROUP BY o.city
        ORDER BY o.city;
        """,
        params,
    ).df()
    if city_orders.empty:
        return city_orders

    city_orders["variable_cm_per_order"] = city_orders["total_variable_cm"] / city_orders["delivered_orders"]
    fixed_info = query_fixed_cost_reconciliation(con, f)
    if fixed_info["fixed_cost_applicable"]:
        l_where, l_params = _build_ledger_where(f)
        city_fixed = con.execute(
            f"""
            SELECT l.city, COUNT(*) AS store_nights, SUM(l.fixed_store_night_cost_inr) AS fixed_cost_inr
            FROM v_store_night_ledger AS l
            WHERE {l_where}
            GROUP BY l.city;
            """,
            l_params,
        ).df()
        merged = city_orders.merge(city_fixed, on="city", how="left")
        merged["fixed_cost_inr"] = merged["fixed_cost_inr"].fillna(0.0)
        merged["store_nights"] = merged["store_nights"].fillna(0).astype(int)
        merged["total_allocated_cm"] = merged["total_variable_cm"] - merged["fixed_cost_inr"]
        merged["allocated_cm_per_order"] = merged["total_allocated_cm"] / merged["delivered_orders"]
        return merged.sort_values("allocated_cm_per_order", ascending=True).reset_index(drop=True)

    city_orders["store_nights"] = 0
    city_orders["fixed_cost_inr"] = None
    city_orders["total_allocated_cm"] = None
    city_orders["allocated_cm_per_order"] = None
    return city_orders.sort_values("variable_cm_per_order", ascending=True).reset_index(drop=True)


def query_hourly_heatmap(con: duckdb.DuckDBPyConnection, f: DashboardFilters) -> pd.DataFrame:
    where_sql, params = _build_order_where(f, alias="o")
    return con.execute(
        f"""
        SELECT
            o.city,
            o.order_hour_ist,
            COUNT(DISTINCT o.order_id) AS delivered_orders,
            ROUND(AVG(p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee - o.rider_cost_per_order - p.packaging_cost_per_order), 2) AS variable_cm_per_order
        FROM v_delivered_orders AS o
        CROSS JOIN cost_parameters AS p
        WHERE {where_sql}
        GROUP BY o.city, o.order_hour_ist
        ORDER BY o.city, o.order_hour_ist;
        """,
        params,
    ).df()


def query_day_night_bridge(con: duckdb.DuckDBPyConnection, f: DashboardFilters) -> pd.DataFrame:
    """Waterfall components comparing Day vs Night within the selected city/store/week/date/exp slice."""
    # Intentionally ignore hour_bands filter so Day vs Night comparison remains meaningful
    slice_f = DashboardFilters(
        cities=f.cities,
        hour_bands=(),
        weeks=f.weeks,
        experiment_groups=f.experiment_groups,
        stores=f.stores,
        date_start=f.date_start,
        date_end=f.date_end,
    )
    where_sql, params = _build_order_where(slice_f, alias="o")
    df = con.execute(
        f"""
        SELECT
            CASE WHEN o.is_night_order THEN 'night' ELSE 'day' END AS segment,
            COUNT(DISTINCT o.order_id) AS orders,
            AVG(p.gross_margin_on_goods * o.gmv) AS gm_pre_disc,
            AVG(-p.gross_margin_on_goods * o.discount) AS disc_drag,
            AVG(o.delivery_fee) AS delivery_fee,
            AVG(-o.rider_cost_per_order) AS rider_drag,
            AVG(-p.packaging_cost_per_order) AS pkg_drag,
            AVG(p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee - o.rider_cost_per_order - p.packaging_cost_per_order) AS var_cm_per_order
        FROM v_delivered_orders AS o
        CROSS JOIN cost_parameters AS p
        WHERE {where_sql}
        GROUP BY segment;
        """,
        params,
    ).df()
    if df.empty or set(df["segment"]) != {"day", "night"}:
        return df

    fixed_info = query_fixed_cost_reconciliation(con, slice_f)
    night_orders = float(df.loc[df["segment"] == "night", "orders"].iloc[0])
    night_fixed_po = (
        (-fixed_info["total_fixed_cost_inr"] / night_orders)
        if (fixed_info["fixed_cost_applicable"] and night_orders > 0)
        else 0.0
    )
    df["fixed_cost_drag"] = df["segment"].map({"night": night_fixed_po, "day": 0.0})
    df["final_cm_per_order"] = df["var_cm_per_order"] + df["fixed_cost_drag"]
    return df


def query_store_performance(con: duckdb.DuckDBPyConnection, f: DashboardFilters) -> pd.DataFrame:
    where_sql, params = _build_order_where(f, alias="o")
    st_df = con.execute(
        f"""
        WITH filt AS (
            SELECT
                o.store_id,
                o.city,
                o.store_night_enabled,
                o.order_id,
                o.customer_id,
                o.gmv,
                o.discount,
                o.delivery_fee,
                (p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee - o.rider_cost_per_order - p.packaging_cost_per_order) AS var_cm_inr,
                (o.delivered_minutes <= o.promised_minutes) AS on_time
            FROM v_delivered_orders AS o
            CROSS JOIN cost_parameters AS p
            WHERE {where_sql}
        ),
        cust_st AS (
            SELECT store_id, customer_id, COUNT(DISTINCT order_id) AS n_ord
            FROM filt
            GROUP BY store_id, customer_id
        ),
        rep AS (
            SELECT
                store_id,
                COUNT(*) AS unique_customers,
                SUM(CASE WHEN n_ord >= 2 THEN 1 ELSE 0 END) AS repeat_customers
            FROM cust_st
            GROUP BY store_id
        )
        SELECT
            f.store_id,
            MAX(f.city) AS city,
            MAX(f.store_night_enabled) AS night_enabled,
            COUNT(DISTINCT f.order_id) AS delivered_orders,
            SUM(f.gmv) AS gmv,
            SUM(f.gmv) / COUNT(DISTINCT f.order_id) AS aov,
            SUM(f.var_cm_inr) AS total_variable_cm,
            SUM(f.var_cm_inr) / COUNT(DISTINCT f.order_id) AS variable_cm_per_order,
            100.0 * AVG(CASE WHEN f.on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct,
            100.0 * MAX(r.repeat_customers) / MAX(r.unique_customers) AS repeat_rate_pct
        FROM filt AS f
        LEFT JOIN rep AS r ON f.store_id = r.store_id
        GROUP BY f.store_id
        ORDER BY f.store_id;
        """,
        params,
    ).df()
    if st_df.empty:
        return st_df

    fixed_info = query_fixed_cost_reconciliation(con, f)
    if fixed_info["fixed_cost_applicable"]:
        l_where, l_params = _build_ledger_where(f)
        l_df = con.execute(
            f"""
            SELECT
                l.store_id,
                COUNT(*) AS store_nights,
                SUM(l.fixed_store_night_cost_inr) AS fixed_cost_inr,
                SUM(CASE WHEN l.night_delivered_orders = 0 THEN 1 ELSE 0 END) AS zero_order_sn
            FROM v_store_night_ledger AS l
            WHERE {l_where}
            GROUP BY l.store_id;
            """,
            l_params,
        ).df()
        out = st_df.merge(l_df, on="store_id", how="left")
        out["store_nights"] = out["store_nights"].fillna(0).astype(int)
        out["fixed_cost_inr"] = out["fixed_cost_inr"].fillna(0.0)
        out["zero_order_sn"] = out["zero_order_sn"].fillna(0).astype(int)
        out["orders_per_store_night"] = out.apply(
            lambda r: (r["delivered_orders"] / r["store_nights"]) if r["store_nights"] > 0 else None, axis=1
        )
        out["breakeven_orders_per_sn"] = out.apply(
            lambda r: (2300.0 / r["variable_cm_per_order"])
            if (r["store_nights"] > 0 and r["variable_cm_per_order"] > 0)
            else None,
            axis=1,
        )
        out["total_allocated_cm"] = out["total_variable_cm"] - out["fixed_cost_inr"]
        out["allocated_cm_per_order"] = out["total_allocated_cm"] / out["delivered_orders"]
        return out.sort_values("total_allocated_cm", ascending=True).reset_index(drop=True)

    st_df["store_nights"] = 0
    st_df["fixed_cost_inr"] = None
    st_df["zero_order_sn"] = 0
    st_df["orders_per_store_night"] = None
    st_df["breakeven_orders_per_sn"] = None
    st_df["total_allocated_cm"] = None
    st_df["allocated_cm_per_order"] = None
    return st_df.sort_values("variable_cm_per_order", ascending=True).reset_index(drop=True)


def query_night_breakeven_by_store(con: duckdb.DuckDBPyConnection, f: DashboardFilters) -> pd.DataFrame:
    """Actual orders/store-night vs break-even strictly on night-enabled launch store-nights."""
    if not f.includes_launch_dates or not f.includes_night_band or f.is_single_experiment_arm:
        return pd.DataFrame()
    l_where, l_params = _build_ledger_where(f)
    return con.execute(
        f"""
        SELECT
            l.store_id,
            l.city,
            COUNT(*) AS store_nights,
            SUM(l.night_delivered_orders) AS night_orders,
            SUM(l.night_delivered_orders) * 1.0 / COUNT(*) AS orders_per_store_night,
            CASE
                WHEN SUM(l.night_delivered_orders) > 0 AND (SUM(l.night_variable_cm_inr) / SUM(l.night_delivered_orders)) > 0
                THEN 2300.0 / (SUM(l.night_variable_cm_inr) / SUM(l.night_delivered_orders))
                ELSE NULL
            END AS breakeven_orders_per_sn,
            SUM(l.allocated_cm_inr) AS total_allocated_cm
        FROM v_store_night_ledger AS l
        WHERE {l_where}
        GROUP BY l.store_id, l.city
        ORDER BY orders_per_store_night ASC;
        """,
        l_params,
    ).df()
