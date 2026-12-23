"""Tab rendering helpers for NightIQ 6-tab Executive Dashboard (Day 4, Session 2)."""

from __future__ import annotations

from typing import Callable

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from components.charts import (
    BG,
    BLUE,
    GREEN,
    GRID,
    PAPER,
    RED,
    SLATE,
    TEXT,
    _apply_theme,
    chart_breakeven_vs_demand,
    chart_city_profitability,
    chart_day_night_waterfall,
    chart_hourly_heatmap,
    chart_weekly_trends,
)
from components.metrics import fmt_inr, fmt_inr_compact, render_kpi_strip


def render_executive_overview(
    kpis: dict,
    city_df: pd.DataFrame,
    weekly_df: pd.DataFrame,
    bridge_df: pd.DataFrame,
    be_df: pd.DataFrame,
    recommendation: str,
) -> None:
    st.markdown(
        f'<div class="niq-callout"><strong>Executive Insight &amp; Recommendation:</strong> {recommendation}</div>',
        unsafe_allow_html=True,
    )
    render_kpi_strip(kpis)
    if kpis["fixed_cost_applicable"]:
        st.caption(
            f"Ledger reconciliation: **{kpis['store_nights']}** store-nights × ₹2,300 = "
            f"**{fmt_inr_compact(kpis['fixed_cost_inr'])}** "
            f"(includes **{kpis['zero_order_store_nights']}** zero-order store-nights = "
            f"**{fmt_inr_compact(kpis['zero_order_fixed_cost_inr'])}**)."
        )
    else:
        st.info(kpis["fixed_cost_reason"])

    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(chart_city_profitability(city_df, kpis["fixed_cost_applicable"]), width="stretch", key="exec_city_cm")
    with c2:
        st.plotly_chart(chart_weekly_trends(weekly_df), width="stretch", key="exec_weekly")

    c3, c4 = st.columns(2)
    with c3:
        st.plotly_chart(chart_day_night_waterfall(bridge_df), width="stretch", key="exec_waterfall")
    with c4:
        st.plotly_chart(chart_breakeven_vs_demand(be_df), width="stretch", key="exec_breakeven")

    st.caption(
        "Scope: Interactive sidebar filters apply above (ratios recomputed directly from filtered numerators/denominators). "
        "Non-randomized differences across cities/hours/stores are observational associations, not causal claims."
    )


def render_profitability_tab(
    kpis: dict,
    city_df: pd.DataFrame,
    heat_df: pd.DataFrame,
    bridge_df: pd.DataFrame,
    store_df: pd.DataFrame,
    be_df: pd.DataFrame,
    load_csv: Callable[[str], pd.DataFrame],
) -> None:
    st.markdown(
        '<div class="niq-scope"><strong>Scope:</strong> Drill-down charts and store table respond to sidebar filters. '
        'Basket economics and refund-posting sensitivity reflect the canonical post-launch 56-day baseline (<code>2026-09-28</code> to <code>2026-11-22</code>). '
        'CFO scenario modeling is available in the <strong>CFO Simulator</strong> tab.</div>',
        unsafe_allow_html=True,
    )
    if kpis["delivered_orders"] == 0:
        st.warning("No delivered orders match the selected filters. Adjust sidebar filters to inspect profitability.")
        return

    # 1. City & store loss ranking (pre/post fixed cost)
    st.subheader("Store Loss Ranking — Pre- vs Post-Fixed-Cost CM (₹/Order)")
    if store_df.empty:
        st.info("No store rows match the current filters.")
    else:
        s_plot = store_df.copy()
        has_alloc = kpis["fixed_cost_applicable"] and s_plot["allocated_cm_per_order"].notna().any()
        s_plot = s_plot.sort_values(
            "allocated_cm_per_order" if has_alloc else "variable_cm_per_order", ascending=True
        )
        fig_st = go.Figure()
        fig_st.add_trace(
            go.Bar(
                name="Variable CM / Order (pre-fixed)",
                x=s_plot["store_id"],
                y=s_plot["variable_cm_per_order"],
                marker_color=GREEN,
            )
        )
        if has_alloc:
            fig_st.add_trace(
                go.Bar(
                    name="Allocated CM / Order (post-fixed)",
                    x=s_plot["store_id"],
                    y=s_plot["allocated_cm_per_order"],
                    marker_color=[GREEN if v >= 0 else RED for v in s_plot["allocated_cm_per_order"]],
                )
            )
        fig_st.add_hline(y=0, line_dash="dash", line_color=SLATE)
        fig_st.update_layout(barmode="group")
        fig_st.update_yaxes(title_text="₹ / Delivered Order")
        fig_st.update_xaxes(title_text="Store ID")
        st.plotly_chart(_apply_theme(fig_st, "Store-Level Variable vs Allocated CM per Order (₹)", 380), width="stretch", key="prof_store_rank")

        fmt_cols = [
            "store_id", "city", "night_enabled", "delivered_orders", "orders_per_store_night",
            "breakeven_orders_per_sn", "aov", "variable_cm_per_order", "allocated_cm_per_order",
            "total_allocated_cm", "on_time_pct", "repeat_rate_pct", "zero_order_sn",
        ]
        disp = s_plot[[c for c in fmt_cols if c in s_plot.columns]]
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

    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(chart_breakeven_vs_demand(be_df), width="stretch", key="prof_breakeven")
    with c2:
        st.plotly_chart(chart_hourly_heatmap(heat_df), width="stretch", key="prof_heatmap")

    c3, c4 = st.columns(2)
    with c3:
        st.plotly_chart(chart_day_night_waterfall(bridge_df), width="stretch", key="prof_waterfall")
    with c4:
        basket_df = load_csv("basket_segment_economics.csv")
        if not basket_df.empty:
            fig_b = go.Figure()
            for seg, color in (("night", BLUE), ("day", SLATE)):
                sub = basket_df.loc[basket_df["segment"] == seg]
                fig_b.add_trace(
                    go.Bar(
                        name=f"{seg.title()} Var CM/Order",
                        x=sub["basket_segment"],
                        y=sub["variable_cm_per_order"],
                        marker_color=color,
                        text=[f"₹{v:.1f}" for v in sub["variable_cm_per_order"]],
                        textposition="outside",
                        cliponaxis=False,
                    )
                )
            fig_b.add_hline(y=0, line_dash="dash", line_color=RED)
            fig_b.update_layout(barmode="group")
            fig_b.update_yaxes(title_text="Variable CM / Order (₹)")
            fig_b.update_xaxes(title_text="Basket GMV Segment (₹)")
            st.plotly_chart(_apply_theme(fig_b, "Basket-Value Segment Variable CM (Canonical 56-Day)", 380), width="stretch", key="prof_basket")

    st.subheader("City Economics & SLA Threshold Comparison (Canonical 56-Day)")
    q7 = load_csv("q7_canonical_city_night.csv")
    sla = load_csv("sla_comparison.csv")
    sc1, sc2 = st.columns(2)
    with sc1:
        if not q7.empty:
            st.dataframe(
                q7.style.format(
                    {
                        "night_delivered_orders": "{:,.0f}",
                        "orders_per_store_night": "{:.2f}",
                        "aov_gmv": "₹{:,.2f}",
                        "avg_discount": "₹{:,.2f}",
                        "avg_delivery_fee": "₹{:,.2f}",
                        "total_variable_cm_inr": "₹{:,.2f}",
                        "total_fixed_cost_inr": "₹{:,.2f}",
                        "total_allocated_cm_inr": "₹{:,.2f}",
                        "variable_cm_per_order": "₹{:,.2f}",
                        "allocated_cm_per_order": "₹{:,.2f}",
                        "breakeven_orders_per_store_night": "{:.2f}",
                        "extra_orders_needed_per_store_night": "{:.2f}",
                        "pct_positive_variable_cm_orders": "{:.2f}%",
                    },
                    na_rep="—",
                ),
                width="stretch",
                hide_index=True,
            )
    with sc2:
        if not sla.empty:
            st.dataframe(
                sla.style.format(
                    {
                        "delivered_orders": "{:,.0f}",
                        "avg_promised_min": "{:.1f}m",
                        "avg_delivered_min": "{:.2f}m",
                        "p50_delivered_min": "{:.1f}m",
                        "p90_delivered_min": "{:.1f}m",
                        "p95_delivered_min": "{:.1f}m",
                        "on_time_actual_sla_pct": "{:.2f}%",
                        "on_time_10m_pct": "{:.2f}%",
                        "on_time_12m_pct": "{:.2f}%",
                        "on_time_15m_pct": "{:.2f}%",
                    },
                    na_rep="—",
                ),
                width="stretch",
                hide_index=True,
            )
            st.caption("Night uses a 15m promised SLA vs 10m day SLA. At a common 10m threshold, Night = 28.35% vs Day = 66.58%.")

    st.subheader("Refund-Posting Sensitivity (56-Day vs Trailing 2026-11-23)")
    ref_sens = load_csv("refund_sensitivity_56d_vs_trailing.csv")
    if not ref_sens.empty:
        st.dataframe(
            ref_sens.style.format(
                {
                    "delivered_orders": "{:,.0f}",
                    "delivered_gmv_inr": "₹{:,.2f}",
                    "ref_count_56": "{:,.0f}",
                    "ref_gmv_56_inr": "₹{:,.2f}",
                    "ref_rate_56_pct": "{:.2f}%",
                    "ref_count_incl_trail": "{:,.0f}",
                    "ref_gmv_incl_trail_inr": "₹{:,.2f}",
                    "ref_rate_incl_trail_pct": "{:.2f}%",
                    "gm_impact_per_delivered_order_inr": "₹{:,.2f}",
                },
                na_rep="—",
            ),
            width="stretch",
            hide_index=True,
        )
        st.caption(
            "Note: Refund posting timestamps spill past midnight into closed hours and 2026-11-23; "
            "they do NOT identify original fulfillment hour."
        )


def render_experiment_lab(load_csv: Callable[[str], pd.DataFrame]) -> None:
    st.markdown(
        '<div class="niq-scope"><strong>Scope — Full Randomized Experiment (All 42,000 Assigned Users):</strong> '
        'Order-only sidebar filters (Hour Band, Store, Week, Experiment Group) do <strong>NOT</strong> apply to the RCT denominator. '
        'Retains all 21,098 <code>free_delivery</code> and 20,902 <code>control</code> users including zero-order non-buyers. '
        'Fixed night-store costs (₹20,60,800) are kept separate from customer-level variable CM.</div>',
        unsafe_allow_html=True,
    )

    rand_df = load_csv("randomization_check.csv")
    bal_df = load_csv("baseline_balance.csv")
    eff_df = load_csv("experiment_effects.csv")
    wk_df = load_csv("weekly_treatment_effects.csv")
    nov_df = load_csv("novelty_effect_test.csv")
    hte_df = load_csv("customer_segment_effects.csv")
    inter_df = load_csv("segment_interaction_tests.csv")
    ref_df = load_csv("experiment_refund_sensitivity.csv")

    if rand_df.empty or eff_df.empty:
        st.warning("Experiment report CSVs not found. Run `python -m nightiq.experiment_analysis`.")
        return

    prim = eff_df.loc[eff_df["is_primary"]].iloc[0]
    q12 = eff_df.loc[eff_df["metric"] == "night_orders_per_user"].iloc[0]
    ncm = eff_df.loc[eff_df["metric"] == "night_var_cm_per_user"].iloc[0]
    srm_row = rand_df.loc[rand_df["check_name"] == "srm_50_50_chisquare"].iloc[0]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Assigned Users (SRM Check)", "42,000", f"p = {srm_row['p_value']} (No SRM)")
    c2.metric("Night Orders / User Lift (Q12)", f"+{q12['pct_lift']:.2f}%", f"p = {q12['p_value']:.2e}")
    c3.metric("Night Var CM / User", f"₹{ncm['free_delivery_value']:.2f} vs ₹{ncm['control_value']:.2f}", f"{fmt_inr(ncm['abs_diff'])}/user")
    c4.metric("Primary: Combined Var CM/User", fmt_inr(prim["abs_diff"]), f"p = {prim['p_value']:.4f} (95% CI [{prim['ci95_low']:.2f}, {prim['ci95_high']:.2f}])")

    st.subheader("1. Randomization, SRM, Fee Compliance & Baseline Balance (SMD)")
    rc1, rc2 = st.columns([1.2, 1])
    with rc1:
        st.dataframe(rand_df, width="stretch", hide_index=True)
    with rc2:
        if not bal_df.empty:
            b_rev = bal_df.iloc[::-1]
            fig_smd = go.Figure(
                go.Scatter(
                    x=b_rev["smd"],
                    y=b_rev["feature"],
                    mode="markers",
                    marker=dict(size=9, color=[GREEN if abs(v) < 0.05 else RED for v in b_rev["smd"]]),
                )
            )
            fig_smd.add_vline(x=0, line_color=SLATE)
            fig_smd.add_vline(x=0.05, line_dash="dash", line_color=RED)
            fig_smd.add_vline(x=-0.05, line_dash="dash", line_color=RED)
            fig_smd.update_xaxes(title_text="Standardized Mean Difference (SMD)")
            st.plotly_chart(_apply_theme(fig_smd, "Baseline Balance (|SMD| < 0.05 threshold)", 320), width="stretch", key="exp_smd")

    with st.expander("View Full Pre-Experiment Baseline Balance Table"):
        st.dataframe(bal_df, width="stretch", hide_index=True)

    st.subheader("2. Intent-to-Treat Effects & Forest Plots (5,000 Cluster Bootstrap Reps)")
    fc1, fc2 = st.columns(2)
    for col_obj, cats, title, fkey in [
        (fc1, ["Conversion", "Frequency"], "Conversion & Frequency (% Lift vs Control, 95% CI)", "exp_forest_conv"),
        (fc2, ["Economics (Primary)", "Economics", "Basket / Ratio"], "Economic & Basket (% Lift vs Control, 95% CI)", "exp_forest_econ"),
    ]:
        sub = eff_df.loc[eff_df["category"].isin(cats)].iloc[::-1]
        fig_f = go.Figure(
            go.Scatter(
                x=sub["pct_lift"],
                y=sub["metric"],
                mode="markers",
                marker=dict(size=9, color=[RED if v < 0 else GREEN for v in sub["pct_lift"]]),
                error_x=dict(
                    type="data",
                    symmetric=False,
                    array=(sub["pct_lift_ci95_high"] - sub["pct_lift"]).tolist(),
                    arrayminus=(sub["pct_lift"] - sub["pct_lift_ci95_low"]).tolist(),
                ),
            )
        )
        fig_f.add_vline(x=0, line_dash="dash", line_color=SLATE)
        fig_f.update_xaxes(title_text="Relative Lift (%)")
        col_obj.plotly_chart(_apply_theme(fig_f, title, 360), width="stretch", key=fkey)

    st.dataframe(eff_df, width="stretch", hide_index=True)

    st.subheader("3. Weekly Novelty Decay (Balanced 42,000 × 8 Weeks Panel)")
    if not wk_df.empty:
        fig_nov = make_subplots(
            rows=1,
            cols=3,
            subplot_titles=["Night Orders / User ITT", "Night Var CM / User ITT (₹)", "Combined Var CM / User ITT (₹)"],
            horizontal_spacing=0.08,
        )
        for i, m in enumerate(["night_orders", "night_var_cm", "combined_var_cm"], start=1):
            sub = wk_df.loc[wk_df["metric"] == m].sort_values("launch_week")
            fig_nov.add_trace(
                go.Scatter(
                    x=sub["launch_week"],
                    y=sub["abs_diff"],
                    mode="lines+markers",
                    line=dict(color=BLUE, width=2),
                    error_y=dict(
                        type="data",
                        symmetric=False,
                        array=(sub["ci95_high"] - sub["abs_diff"]).tolist(),
                        arrayminus=(sub["abs_diff"] - sub["ci95_low"]).tolist(),
                    ),
                    showlegend=False,
                ),
                row=1,
                col=i,
            )
            fig_nov.add_hline(y=0, line_dash="dash", line_color=SLATE, row=1, col=i)
            fig_nov.update_xaxes(title_text="Launch Week", dtick=1, row=1, col=i)
        fig_nov.update_layout(
            paper_bgcolor=PAPER,
            plot_bgcolor=BG,
            font=dict(color=TEXT, size=11),
            height=360,
            margin=dict(l=48, r=24, t=56, b=54),
        )
        fig_nov.update_annotations(font_size=12, yshift=8)
        fig_nov.update_xaxes(gridcolor=GRID, automargin=True)
        fig_nov.update_yaxes(gridcolor=GRID, automargin=True)
        st.plotly_chart(fig_nov, width="stretch", key="exp_novelty")

    if not nov_df.empty:
        st.dataframe(nov_df, width="stretch", hide_index=True)

    st.subheader("4. Exploratory Treatment Heterogeneity & Refund Sensitivity")
    st.caption("All subgroup targeting checks below are strictly EXPLORATORY (pre-treatment attributes < 2026-09-28; HC3 Wald tests + BH-FDR). Valid randomized city subgroups are distinguished from exploratory cuts.")
    st.dataframe(inter_df, width="stretch", hide_index=True)
    with st.expander("View Full Segment-Level ITT Effects (48 rows)"):
        st.dataframe(hte_df, width="stretch", hide_index=True)
    with st.expander("View Refund-Posting Sensitivity by Experiment Arm"):
        st.dataframe(ref_df, width="stretch", hide_index=True)


def render_customer_intelligence(load_csv: Callable[[str], pd.DataFrame]) -> None:
    st.markdown(
        '<div class="niq-scope"><strong>Scope Distinction:</strong> '
        'Section 1 (<strong>Daytime Spillover</strong>) is a <strong>pure causal ITT</strong> on all 42,000 randomized users. '
        'Section 2 (<strong>W1–2 Fixed-Landmark Cohort</strong>) and Section 3 (<strong>Repeat Profile</strong>) are <strong>OBSERVATIONAL</strong> — '
        'conditioning on post-treatment purchase introduces selection risk and must not be interpreted causally.</div>',
        unsafe_allow_html=True,
    )

    spill_df = load_csv("daytime_spillover_itt.csv")
    cohort_df = load_csv("customer_landmark_cohort.csv")
    base_df = load_csv("customer_landmark_baseline.csv")
    rep_df = load_csv("customer_repeat_profile.csv")

    if spill_df.empty or cohort_df.empty:
        st.warning("Customer intelligence reports not found. Run `python -m nightiq.customer_intelligence`.")
        return

    st.subheader("1. Randomized Daytime Spillover (Causal ITT — All 42,000 Users)")
    st.dataframe(spill_df, width="stretch", hide_index=True)
    st.caption(
        "No statistically significant daytime halo or cannibalization detected (all 95% CIs cross zero; full 8-week day orders p=0.2752, day CM p=0.1062). "
        "Nonsignificance is not proof of zero effect — the 95% CIs still allow modest positive or slightly negative effects."
    )

    st.subheader("2. Fixed-Landmark Habit Cohort (W1–2 Night Buyers Followed W3–W8 — Observational)")
    fig_ret = go.Figure()
    for grp, color in (("free_delivery", BLUE), ("control", GREEN)):
        sub = cohort_df.loc[cohort_df["experiment_group"] == grp].sort_values("launch_week")
        fig_ret.add_trace(
            go.Scatter(
                x=sub["launch_week"],
                y=sub["night_retention_pct"],
                name=f"{grp} (n={int(sub['cohort_size'].iloc[0]):,})",
                mode="lines+markers",
                line=dict(color=color, width=2),
                error_y=dict(
                    type="data",
                    symmetric=False,
                    array=(sub["night_retention_ci95_high"] - sub["night_retention_pct"]).tolist(),
                    arrayminus=(sub["night_retention_pct"] - sub["night_retention_ci95_low"]).tolist(),
                ),
            )
        )
    fig_ret.update_xaxes(title_text="Launch Week (W3–W8)", dtick=1)
    fig_ret.update_yaxes(title_text="Night Retention (%)")
    st.plotly_chart(_apply_theme(fig_ret, "Weekly Night Retention (%) — W1–2 Landmark Cohort (95% Wilson CI, Non-Causal)", 360), width="stretch", key="cust_retention")

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Baseline Selection Check on W1–2 Landmark Buyers (`< 2026-09-28`)**")
        st.dataframe(base_df, width="stretch", hide_index=True)
    with c2:
        st.markdown("**Night Frequency & Daytime Cross-Shop Profile (Observational)**")
        st.dataframe(rep_df, width="stretch", hide_index=True)


def render_data_quality_tab(load_csv: Callable[[str], pd.DataFrame]) -> None:
    st.markdown(
        '<div class="niq-scope"><strong>Scope:</strong> Complete pipeline audit from untouched raw archives (<code>v1</code> &amp; <code>v1.1</code>) '
        'through cleaned Parquet and canonical DuckDB tables. Unaffected by sidebar filters.</div>',
        unsafe_allow_html=True,
    )

    audit_df = load_csv("data_quality_audit.csv")
    inv_df = load_csv("data_quality_inventory.csv")
    val_df = load_csv("database_validation.csv")
    ver_df = load_csv("dataset_version_comparison.csv")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Raw Orders", "340,249", "UTC rows: 102,224 (Q11)")
    c2.metric("Duplicates Removed (Q10)", "−3,702", "1,133 exact + 2,569 cross-format")
    c3.metric("QA Test Orders Removed", "−900", "C_TEST_QA, gmv = ₹1")
    c4.metric("Clean Orders in DuckDB", "335,647", "316,981 deliv | 10,005 ref | 8,661 canc")

    fig_fun = go.Figure(
        go.Bar(
            x=["Raw Orders", "After Deduplication", "Clean Real Orders", "Delivered Orders"],
            y=[340249, 336547, 335647, 316981],
            marker_color=[SLATE, BLUE, BLUE, GREEN],
            text=["340,249", "336,547", "335,647", "316,981"],
            textposition="outside",
            cliponaxis=False,
        )
    )
    fig_fun.update_yaxes(title_text="Order Rows", range=[290000, 355000])
    st.plotly_chart(_apply_theme(fig_fun, "Raw-to-Clean Orders Reconciliation Funnel", 320), width="stretch", key="dq_funnel")

    st.subheader("Stage-by-Stage Cleaning Audit (`rows_affected` vs `rows_removed`)")
    st.dataframe(audit_df, width="stretch", hide_index=True)

    st.subheader("Data Quality Issue Inventory (DQ01–DQ08)")
    st.dataframe(inv_df, width="stretch", hide_index=True)

    st.subheader("DuckDB Database Validations (22/22 Passed)")
    st.dataframe(val_df, width="stretch", hide_index=True)

    st.subheader("Dataset Version Verification (`v1` vs `v1.1` SHA-256 Parity)")
    st.dataframe(ver_df, width="stretch", hide_index=True)
    st.caption(
        "All 7 underlying data & cost files are byte-for-byte identical between v1 and v1.1; "
        "v1.1 adds questions.md and README.md. Empirical note: REFUNDED rows have standalone order_ids."
    )


def render_business_questions_tab(load_csv: Callable[[str], pd.DataFrame]) -> None:
    st.markdown(
        '<div class="niq-scope"><strong>Fixed Official Scope:</strong> Verified answers to all 12 official '
        '<code>v1.1 questions.md</code> questions on canonical definitions (Night = 00:00–04:00 IST; '
        'Since launch = &ge; 2026-09-28 00:00 IST; delivered orders). <strong>Unrelated sidebar filters do not alter these official results.</strong></div>',
        unsafe_allow_html=True,
    )
    bq_df = load_csv("answer_table.csv")
    if bq_df.empty:
        st.warning("Official answer table not found. Run `python -m nightiq.business_questions`.")
        return

    st.dataframe(bq_df[["question_num", "question", "answer", "notes"]], width="stretch", hide_index=True)
    st.subheader("Reproducible DuckDB SQL Queries")
    for _, row in bq_df.iterrows():
        with st.expander(f"Q{int(row['question_num'])} — {row['question']}  →  {row['answer']}"):
            st.code(str(row["sql_query"]), language="sql")
            st.caption(str(row["notes"]))
