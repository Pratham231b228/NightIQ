"""NightIQ — Executive Analytics Dashboard (Streamlit entry point, Day 4 Session 2).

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

from components.ai_analyst_tab import render_ai_analyst_tab
from components.filters import render_sidebar_filters
from components.forecast_tab import render_forecast_tab
from components.metrics import fmt_inr, fmt_inr_compact
from components.simulator_tab import render_cfo_simulator_tab
from components.tabs import (
    render_business_questions_tab,
    render_customer_intelligence,
    render_data_quality_tab,
    render_executive_overview,
    render_experiment_lab,
    render_profitability_tab,
)
from nightiq.bootstrap import ensure_database_ready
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
    [data-testid="stSidebar"] { min-width: 280px; }
    [data-testid="stSidebar"] span[data-baseweb="tag"] {
        max-width: 100% !important; white-space: normal !important; height: auto !important;
        line-height: 1.25 !important; padding: 3px 8px !important;
    }
    [data-testid="stSidebar"] span[data-baseweb="tag"] span {
        white-space: normal !important; overflow: visible !important; text-overflow: clip !important;
    }
    div[data-baseweb="tab-list"] {
        overflow-x: auto; flex-wrap: nowrap; gap: 4px; padding-bottom: 2px;
        scrollbar-width: thin;
    }
    div[data-baseweb="tab-list"] button { white-space: nowrap; flex-shrink: 0; }
    .niq-header {
        display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline;
        gap: 6px 16px; border-bottom: 1px solid #1F2E47; padding-bottom: 10px; margin-bottom: 14px;
    }
    .niq-title { font-size: 1.75rem; font-weight: 700; color: #E6EDF7; margin: 0; }
    .niq-subtitle { font-size: 0.9rem; color: #94A3B8; margin: 0; }
    .niq-kpi-grid {
        display: grid; grid-template-columns: repeat(6, minmax(0, 1fr));
        gap: 12px; margin-bottom: 10px;
    }
    @media (max-width: 1320px) {
        .niq-kpi-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    }
    @media (max-width: 760px) {
        .niq-kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }
    @media (max-width: 480px) {
        .niq-kpi-grid { grid-template-columns: 1fr; }
    }
    .niq-card {
        background: #121C2E; border: 1px solid #1F2E47; border-radius: 10px;
        padding: 14px 16px; min-height: 112px; display: flex; flex-direction: column;
        justify-content: space-between; word-wrap: break-word; overflow-wrap: anywhere;
    }
    .niq-label { font-size: 0.74rem; color: #94A3B8; text-transform: uppercase; letter-spacing: 0.04em; line-height: 1.25; }
    .niq-value { font-size: 1.48rem; font-weight: 700; margin: 6px 0 4px 0; line-height: 1.15; }
    .niq-sub { font-size: 0.74rem; color: #94A3B8; line-height: 1.3; }
    .niq-callout {
        background: #121C2E; border-left: 4px solid #3B82F6; border-radius: 6px;
        padding: 12px 16px; margin: 12px 0; color: #E6EDF7; font-size: 0.9rem; line-height: 1.5;
    }
    .niq-callout code {
        background: rgba(59, 130, 246, 0.16); color: #BFDBFE;
        padding: 1px 5px; border-radius: 4px; font-size: 0.85em;
    }
    .niq-scope {
        background: #121C2E; border: 1px solid #1F2E47; border-radius: 6px;
        padding: 9px 14px; margin-bottom: 12px; color: #CBD5E1; font-size: 0.84rem; line-height: 1.45;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def get_db_connection():
    ensure_database_ready(ROOT)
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
    path = ROOT / "reports" / Path(name).name
    return pd.read_csv(path) if path.is_file() else pd.DataFrame()


@st.cache_data(ttl=300)
def load_eval_csv(name: str) -> pd.DataFrame:
    path = ROOT / "evaluations" / Path(name).name
    return pd.read_csv(path) if path.is_file() else pd.DataFrame()


def _build_dynamic_recommendation(kpis: dict, city_df: pd.DataFrame) -> str:
    """Return safe HTML (no raw Markdown syntax) for rendering inside .niq-callout."""
    import html as _html

    if kpis["delivered_orders"] == 0:
        return "No orders match the current selection."
    parts: list[str] = []
    if kpis["fixed_cost_applicable"] and kpis["total_allocated_cm"] is not None:
        if kpis["total_allocated_cm"] < 0:
            parts.append(
                f"Selected slice records <strong>{_html.escape(fmt_inr_compact(kpis['total_allocated_cm']))}</strong> "
                f"operating contribution (variable CM <strong>{_html.escape(fmt_inr(kpis['variable_cm_per_order']))}/order</strong> "
                f"minus <strong>{_html.escape(fmt_inr_compact(kpis['fixed_cost_inr']))}</strong> fixed night-store cost "
                f"across <strong>{kpis['store_nights']}</strong> store-nights)."
            )
        else:
            parts.append(
                f"Selected slice is contribution-positive at <strong>{_html.escape(fmt_inr_compact(kpis['total_allocated_cm']))}</strong> "
                f"(<strong>{_html.escape(fmt_inr(kpis['allocated_cm_per_order']))}/order</strong> after fixed night-store costs)."
            )
        if not city_df.empty and "total_allocated_cm" in city_df.columns and city_df["total_allocated_cm"].notna().any():
            worst = city_df.sort_values("allocated_cm_per_order", ascending=True).iloc[0]
            neg_sum = float(city_df.loc[city_df["total_allocated_cm"] < 0, "total_allocated_cm"].sum())
            if neg_sum < 0:
                share = float(worst["total_allocated_cm"]) / neg_sum * 100.0
                parts.append(
                    f"Weakest unit economics: <strong>{_html.escape(str(worst['city']))}</strong> "
                    f"(<strong>{_html.escape(fmt_inr(worst['allocated_cm_per_order']))}/order</strong>, "
                    f"{share:.1f}% of negative city losses)."
                )
    else:
        parts.append(
            f"Showing variable contribution only (<strong>{_html.escape(fmt_inr(kpis['variable_cm_per_order']))}/order</strong>, "
            f"total <strong>{_html.escape(fmt_inr_compact(kpis['total_variable_cm']))}</strong>). "
            f"{_html.escape(str(kpis['fixed_cost_reason']))}"
        )
    parts.append(
        "Validated RCT evidence (42,000 users, 8 weeks): blanket free night delivery lifted night orders "
        "<strong>+14.86%</strong> on average (decaying to <strong>−0.03%</strong> in Week 8, <code>p=0.994</code>), "
        "while lowering combined day+night variable CM by <strong>−₹7.47/user</strong> (<code>p=0.0204</code>). "
        "Revert blanket free delivery and focus night capacity on high-density cities."
    )
    return " ".join(parts)


def main() -> None:
    db_file = ROOT / "data" / "processed" / "nightiq.duckdb"
    if not db_file.is_file():
        with st.spinner("Initializing verified Zippto Night Owl v1.1 dataset and DuckDB database (first boot only)..."):
            try:
                get_db_connection()
            except Exception as exc:
                st.error(f"Failed to initialize NightIQ database automatically: {exc}")
                st.stop()

    options = load_options()
    filters, period_label = render_sidebar_filters(options)

    st.markdown(
        '<div class="niq-header">'
        '<div>'
        '<p class="niq-title">NightIQ</p>'
        '<p class="niq-subtitle">Profitability &amp; Growth Intelligence · Quick Commerce (v1.1 Verified · Asia/Kolkata)</p>'
        '</div>'
        f'<p class="niq-subtitle">Window: {period_label}</p>'
        '</div>',
        unsafe_allow_html=True,
    )

    kpis = load_kpis(filters)
    city_df = load_city(filters)
    weekly_df = load_weekly(filters)
    heat_df = load_heatmap(filters)
    bridge_df = load_bridge(filters)
    store_df = load_stores(filters)
    be_df = load_breakeven(filters)

    tab_exec, tab_prof, tab_sim, tab_exp, tab_cust, tab_fc, tab_ai, tab_dq, tab_bq = st.tabs(
        [
            "Executive Overview",
            "Profitability Intelligence",
            "CFO Simulator",
            "Experiment Lab",
            "Customer Intelligence",
            "Demand Forecast",
            "AI Analyst",
            "Data Quality",
            "12 Business Questions",
        ]
    )

    with tab_exec:
        render_executive_overview(
            kpis, city_df, weekly_df, bridge_df, be_df, _build_dynamic_recommendation(kpis, city_df)
        )

    with tab_prof:
        render_profitability_tab(kpis, city_df, heat_df, bridge_df, store_df, be_df, load_report_csv)

    with tab_sim:
        render_cfo_simulator_tab(load_report_csv)

    with tab_exp:
        render_experiment_lab(load_report_csv)

    with tab_cust:
        render_customer_intelligence(load_report_csv)

    with tab_fc:
        render_forecast_tab(load_report_csv)

    with tab_ai:
        render_ai_analyst_tab(ROOT, load_report_csv, load_eval_csv)

    with tab_dq:
        render_data_quality_tab(load_report_csv)

    with tab_bq:
        render_business_questions_tab(load_report_csv)


if __name__ == "__main__":
    main()
