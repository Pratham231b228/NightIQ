"""NightIQ — Executive Analytics Dashboard (Streamlit entry point).

Run locally:
    streamlit run app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
SRC_DIR = ROOT / "src"
APP_DIR = ROOT / "app"
# Keep app/ on sys.path so imports avoid collision between app.py and app/ directory
for p in (str(SRC_DIR), str(APP_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from components.charts import (
    chart_breakeven_vs_demand,
    chart_city_profitability,
    chart_day_night_waterfall,
    chart_hourly_heatmap,
    chart_weekly_trends,
)
from components.filters import render_sidebar_filters
from components.metrics import fmt_inr, fmt_inr_compact, render_kpi_strip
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

st.set_page_config(
    page_title="NightIQ — Profitability & Growth Intelligence",
    page_icon="🌙",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .stApp { background-color: #0B1220; color: #E6EDF7; }
    .niq-header {
        display: flex; justify-content: space-between; align-items: baseline;
        border-bottom: 1px solid #1F2E47; padding-bottom: 10px; margin-bottom: 14px;
    }
    .niq-title { font-size: 1.75rem; font-weight: 700; color: #E6EDF7; margin: 0; }
    .niq-subtitle { font-size: 0.9rem; color: #94A3B8; margin: 0; }
    .niq-card {
        background: #121C2E; border: 1px solid #1F2E47; border-radius: 10px;
        padding: 14px 16px; min-height: 112px;
    }
    .niq-label { font-size: 0.76rem; color: #94A3B8; text-transform: uppercase; letter-spacing: 0.04em; }
    .niq-value { font-size: 1.55rem; font-weight: 700; margin: 6px 0 4px 0; }
    .niq-sub { font-size: 0.75rem; color: #94A3B8; line-height: 1.3; }
    .niq-callout {
        background: #121C2E; border-left: 4px solid #3B82F6; border-radius: 6px;
        padding: 12px 16px; margin: 12px 0; color: #E6EDF7; font-size: 0.9rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def get_db_connection():
    return open_readonly_connection(ROOT)


@st.cache_data(ttl=300)
def load_options() -> dict:
    return get_filter_options(get_db_connection())


@st.cache_data(ttl=300)
def load_kpis(f: DashboardFilters) -> dict:
    return query_kpis(get_db_connection(), f)


@st.cache_data(ttl=300)
def load_weekly(f: DashboardFilters) -> pd.DataFrame:
    return query_weekly_trends(get_db_connection(), f)


@st.cache_data(ttl=300)
def load_city(f: DashboardFilters) -> pd.DataFrame:
    return query_city_profitability(get_db_connection(), f)


@st.cache_data(ttl=300)
def load_heatmap(f: DashboardFilters) -> pd.DataFrame:
    return query_hourly_heatmap(get_db_connection(), f)


@st.cache_data(ttl=300)
def load_bridge(f: DashboardFilters) -> pd.DataFrame:
    return query_day_night_bridge(get_db_connection(), f)


@st.cache_data(ttl=300)
def load_stores(f: DashboardFilters) -> pd.DataFrame:
    return query_store_performance(get_db_connection(), f)


@st.cache_data(ttl=300)
def load_breakeven(f: DashboardFilters) -> pd.DataFrame:
    return query_night_breakeven_by_store(get_db_connection(), f)


@st.cache_data(ttl=300)
def load_report_csv(name: str) -> pd.DataFrame:
    path = ROOT / "reports" / name
    return pd.read_csv(path) if path.is_file() else pd.DataFrame()


def _build_dynamic_recommendation(kpis: dict, city_df: pd.DataFrame) -> str:
    if kpis["delivered_orders"] == 0:
        return "No orders match the current selection."
    parts: list[str] = []
    if kpis["fixed_cost_applicable"] and kpis["total_allocated_cm"] is not None:
        if kpis["total_allocated_cm"] < 0:
            parts.append(
                f"Selected slice records **{fmt_inr_compact(kpis['total_allocated_cm'])}** operating contribution "
                f"(variable CM **{fmt_inr(kpis['variable_cm_per_order'])}/order** minus **{fmt_inr_compact(kpis['fixed_cost_inr'])}** "
                f"fixed night-store cost across **{kpis['store_nights']}** store-nights)."
            )
        else:
            parts.append(
                f"Selected slice is contribution-positive at **{fmt_inr_compact(kpis['total_allocated_cm'])}** "
                f"(**{fmt_inr(kpis['allocated_cm_per_order'])}/order** after fixed night-store costs)."
            )
        if not city_df.empty and "total_allocated_cm" in city_df.columns and city_df["total_allocated_cm"].notna().any():
            worst = city_df.sort_values("allocated_cm_per_order", ascending=True).iloc[0]
            neg_sum = float(city_df.loc[city_df["total_allocated_cm"] < 0, "total_allocated_cm"].sum())
            if neg_sum < 0:
                share = float(worst["total_allocated_cm"]) / neg_sum * 100.0
                parts.append(
                    f"Weakest unit economics: **{worst['city']}** (**{fmt_inr(worst['allocated_cm_per_order'])}/order**, "
                    f"{share:.1f}% of negative city losses)."
                )
    else:
        parts.append(
            f"Showing variable contribution only (**{fmt_inr(kpis['variable_cm_per_order'])}/order**, "
            f"total **{fmt_inr_compact(kpis['total_variable_cm'])}**). {kpis['fixed_cost_reason']}"
        )
    parts.append(
        "Validated RCT evidence (42,000 users, 8 weeks): blanket free night delivery lifted night orders **+14.86%** "
        "on average (decaying to **−0.03%** in Week 8, `p=0.994`), while lowering combined day+night variable CM by "
        "**−₹7.47/user** (`p=0.0204`). Revert blanket free delivery and focus night capacity on high-density cities."
    )
    return " ".join(parts)


def main() -> None:
    if not (ROOT / "data" / "processed" / "nightiq.duckdb").is_file():
        st.error("Canonical DuckDB database (`data/processed/nightiq.duckdb`) not found. Run `python -m nightiq.data_cleaning && python -m nightiq.database`.")
        st.stop()

    options = load_options()
    filters, period_label = render_sidebar_filters(options)

    st.markdown(
        f"""
        <div class="niq-header">
            <div>
                <p class="niq-title">NightIQ</p>
                <p class="niq-subtitle">Profitability &amp; Growth Intelligence · Quick Commerce (v1.1 Verified · Asia/Kolkata)</p>
            </div>
            <p class="niq-subtitle">Window: {period_label}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    tab_exec, tab_exp, tab_dq, tab_bq = st.tabs(
        ["Executive Overview", "Experiments & Novelty", "Data Quality Audit", "12 Business Questions"]
    )

    with tab_exec:
        kpis = load_kpis(filters)
        city_df = load_city(filters)
        weekly_df = load_weekly(filters)
        heat_df = load_heatmap(filters)
        bridge_df = load_bridge(filters)
        store_df = load_stores(filters)
        be_df = load_breakeven(filters)

        render_kpi_strip(kpis)

        # Fixed-cost reconciliation note (explicitly distinguishes zero-order store-nights & experiment filter rule)
        if kpis["fixed_cost_applicable"]:
            st.caption(
                f"Fixed night-store ledger reconciliation: **{kpis['store_nights']}** store-nights × ₹2,300 = "
                f"**{fmt_inr_compact(kpis['fixed_cost_inr'])}** "
                f"(including **{kpis['zero_order_store_nights']}** zero-order store-nights = "
                f"**{fmt_inr_compact(kpis['zero_order_fixed_cost_inr'])}**)."
            )
        else:
            st.info(kpis["fixed_cost_reason"])

        st.markdown(
            f'<div class="niq-callout"><strong>Executive Insight &amp; Recommendation:</strong> '
            f'{_build_dynamic_recommendation(kpis, city_df)}</div>',
            unsafe_allow_html=True,
        )

        # Row 1: City profitability + Weekly trends
        c1, c2 = st.columns(2)
        with c1:
            st.plotly_chart(chart_city_profitability(city_df, kpis["fixed_cost_applicable"]), width="stretch")
        with c2:
            st.plotly_chart(chart_weekly_trends(weekly_df), width="stretch")

        # Row 2: Waterfall bridge + Hourly heatmap
        c3, c4 = st.columns(2)
        with c3:
            st.plotly_chart(chart_day_night_waterfall(bridge_df), width="stretch")
        with c4:
            st.plotly_chart(chart_hourly_heatmap(heat_df), width="stretch")

        # Row 3: Demand vs break-even
        st.plotly_chart(chart_breakeven_vs_demand(be_df), width="stretch")

        # Row 4: Store-level performance table
        st.subheader("Store-Level Performance")
        if store_df.empty:
            st.info("No store rows match the current filters.")
        else:
            disp = store_df.copy()
            fmt_cols = [
                "store_id", "city", "night_enabled", "delivered_orders", "orders_per_store_night",
                "breakeven_orders_per_sn", "aov", "variable_cm_per_order", "allocated_cm_per_order",
                "total_allocated_cm", "on_time_pct", "repeat_rate_pct", "zero_order_sn",
            ]
            disp = disp[[c for c in fmt_cols if c in disp.columns]]
            st.dataframe(
                disp.style.format(
                    {
                        "delivered_orders": "{:,.0f}",
                        "orders_per_store_night": "{:.2f}",
                        "breakeven_orders_per_sn": "{:.2f}",
                        "aov": "₹{:,.2f}",
                        "variable_cm_per_order": "₹{:,.2f}",
                        "allocated_cm_per_order": "₹{:,.2f}",
                        "total_allocated_cm": "₹{:,.2f}",
                        "on_time_pct": "{:.2f}%",
                        "repeat_rate_pct": "{:.2f}%",
                    },
                    na_rep="—",
                ),
                width="stretch",
                hide_index=True,
            )

        st.caption(
            "Source: Verified Zippto Night Owl v1.1 dataset via read-only DuckDB (`data/processed/nightiq.duckdb`). "
            "Refund postings are separated because posting timestamps do not identify original fulfillment hours. "
            "Non-randomized city/hour/store differences are observational associations, not causal claims."
        )

    with tab_exp:
        st.subheader("A/B Experiment Summary (All 42,000 Assigned Users, 5,000 Bootstrap Reps)")
        st.dataframe(load_report_csv("experiment_effects.csv"), width="stretch", hide_index=True)
        st.subheader("Novelty Effect Tests (Weeks 1–2 vs 7–8 & Customer-Clustered OLS)")
        st.dataframe(load_report_csv("novelty_effect_test.csv"), width="stretch", hide_index=True)
        st.subheader("Exploratory Pre-Treatment Segment Interaction Tests (HC3 + BH-FDR)")
        st.dataframe(load_report_csv("segment_interaction_tests.csv"), width="stretch", hide_index=True)

    with tab_dq:
        st.subheader("Stage-by-Stage Data Cleaning Audit")
        st.dataframe(load_report_csv("data_quality_audit.csv"), width="stretch", hide_index=True)
        st.subheader("DuckDB Database Validation Results")
        st.dataframe(load_report_csv("database_validation.csv"), width="stretch", hide_index=True)

    with tab_bq:
        st.subheader("Official 12 Business Questions & Verified DuckDB SQL")
        bq_df = load_report_csv("answer_table.csv")
        if not bq_df.empty:
            st.dataframe(bq_df[["question_num", "question", "answer", "notes"]], width="stretch", hide_index=True)
            with st.expander("View Exact DuckDB SQL Queries"):
                for _, row in bq_df.iterrows():
                    st.markdown(f"**Q{int(row['question_num'])} — {row['question']}**")
                    st.code(str(row["sql_query"]), language="sql")


if __name__ == "__main__":
    main()
