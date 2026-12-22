"""Interactive 28-Day Night Demand Forecast tab for NightIQ (Day 5, Session 1)."""

from __future__ import annotations

from typing import Callable

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.charts import BLUE, RED, SLATE, _apply_theme


def render_forecast_tab(load_csv: Callable[[str], pd.DataFrame]) -> None:
    st.markdown(
        '<div class="niq-scope"><strong>Scope — Official 4-Week Night Demand Forecast:</strong> '
        'Trained on <strong>56 complete post-launch days</strong> (<code>2026-09-28</code> to <code>2026-11-22</code>) '
        'using strictly <code>DELIVERED</code> orders (<code>00:00–03:59 IST</code>); refund postings excluded. '
        'Forecast horizon is <strong><code>2026-11-23</code> to <code>2026-12-20</code></strong> (28 days), assuming '
        'continuation of observed policy without extrapolating Week 1–2 launch novelty uplift.</div>',
        unsafe_allow_html=True,
    )

    fc_df = load_csv("forecast_daily_28d.csv")
    wk_df = load_csv("forecast_weekly_summary.csv")
    bt_df = load_csv("forecast_model_comparison.csv")
    cov_df = load_csv("forecast_interval_coverage.csv")
    diag_df = load_csv("forecast_diagnostics.csv")

    if fc_df.empty or bt_df.empty:
        st.warning("Forecast report CSVs not found. Run `python -m nightiq.forecasting`.")
        return

    best_model = str(fc_df["model"].iloc[0])
    all_fc = fc_df.loc[fc_df["city"] == "ALL"]
    total_28d = float(all_fc["forecast_orders"].sum())
    avg_daily_all = float(all_fc["forecast_orders"].mean())
    avg_opsn_all = float(all_fc["orders_per_store_night"].mean())
    be_all = float(all_fc["breakeven_orders_per_sn"].iloc[0])
    all_wape_14 = bt_df.loc[(bt_df["city"] == "ALL") & (bt_df["model"] == best_model) & (bt_df["horizon_days"] == 14), "wape_pct"]
    wape_str = f"{float(all_wape_14.iloc[0]):.2f}%" if not all_wape_14.empty else "—"

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Selected Model", best_model, f"14d ALL WAPE: {wape_str}")
    k2.metric("28-Day Network Forecast", f"{total_28d:,.0f}", f"Avg {avg_daily_all:.1f} orders/day")
    k3.metric("Forecast Orders / Store-Night", f"{avg_opsn_all:.2f}", f"BE target: {be_all:.2f}/SN")
    k4.metric("Gap vs Break-Even", f"{avg_opsn_all - be_all:+.2f}/SN", "Policy continuation baseline")

    selected_city = st.selectbox(
        "Inspect Forecast Series",
        options=["ALL", "Bengaluru", "Mumbai", "Gurugram", "Hyderabad"],
        index=0,
        key="fc_city_select",
    )

    sub_fc = fc_df.loc[fc_df["city"] == selected_city].sort_values("order_date_ist")
    be_daily = float(sub_fc["breakeven_orders_per_sn"].iloc[0]) * int(sub_fc["enabled_stores"].iloc[0])

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=sub_fc["order_date_ist"].tolist() + sub_fc["order_date_ist"].tolist()[::-1],
            y=sub_fc["p975"].tolist() + sub_fc["p025"].tolist()[::-1],
            fill="toself",
            fillcolor="rgba(59,130,246,0.16)",
            line=dict(color="rgba(0,0,0,0)"),
            name="95% Prediction Interval",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=sub_fc["order_date_ist"].tolist() + sub_fc["order_date_ist"].tolist()[::-1],
            y=sub_fc["p90"].tolist() + sub_fc["p10"].tolist()[::-1],
            fill="toself",
            fillcolor="rgba(59,130,246,0.32)",
            line=dict(color="rgba(0,0,0,0)"),
            name="80% Prediction Interval",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=sub_fc["order_date_ist"],
            y=sub_fc["forecast_orders"],
            mode="lines+markers",
            name=f"Forecast ({best_model})",
            line=dict(color=BLUE, width=2.2),
        )
    )
    fig.add_hline(
        y=be_daily,
        line_dash="dash",
        line_color=RED,
        annotation_text=f"Break-even: {be_daily:.0f}/day",
    )
    fig.update_xaxes(title_text="Forecast Date (IST)")
    fig.update_yaxes(title_text="Delivered Night Orders / Day")
    st.plotly_chart(
        _apply_theme(fig, f"28-Day Forecast (2026-11-23 to 2026-12-20) — {selected_city}", 400),
        width="stretch",
        key="fc_main_chart",
    )

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Weekly Forecast vs Break-Even (Reconciled)")
        st.dataframe(wk_df.loc[wk_df["city"] == selected_city], width="stretch", hide_index=True)
    with c2:
        st.subheader("Prediction Interval Coverage Check (Backtest)")
        st.dataframe(cov_df, width="stretch", hide_index=True)

    st.subheader("Rolling-Origin Backtest Comparison (7 / 14 / 28-Day Horizons)")
    st.dataframe(bt_df.loc[bt_df["city"] == selected_city], width="stretch", hide_index=True)
    st.caption(
        "Limitations: Only 56 days of post-launch history exist; 28-day backtest has only 1 feasible rolling fold. "
        "Intervals assume stationary homoscedastic residuals and may understate tail risk from holidays or policy changes."
    )

    with st.expander("View Historical Series Diagnostics (ADF Stationarity & Weekday Range)"):
        st.dataframe(diag_df, width="stretch", hide_index=True)
