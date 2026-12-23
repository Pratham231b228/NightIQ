"""Interactive CFO Decision Simulator tab for NightIQ (Day 4, Session 3).

Reuses src/nightiq/simulator.py directly (zero duplicated financial formulas).
Distinguishes avoidable incremental night-store costs from unmodeled daytime
overhead and clearly flags scenario assumptions vs causal RCT evidence.
"""

from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.charts import BLUE, GREEN, RED, SLATE, _apply_theme
from components.metrics import fmt_inr, fmt_inr_compact
from nightiq.simulator import SimulationParams, simulate_night_profitability

PRESETS: dict[str, dict] = {
    "Baseline (actual 56 nights)": {
        "fee_delta_mode": "actual",
        "delivery_fee": 11.58,
        "demand_pct": 0,
        "var_cm_delta": 0.0,
        "store_cost": 2300.0,
        "transfer_pct": 0,
        "store_frac": 1.0,
    },
    "Revert Free Delivery → ₹25 Fee (RCT-calibrated −6.5% demand)": {
        "fee_delta_mode": "override",
        "delivery_fee": 25.0,
        "demand_pct": -6.5,
        "var_cm_delta": 0.0,
        "store_cost": 2300.0,
        "transfer_pct": 0,
        "store_frac": 1.0,
    },
    "Consolidate 50% Stores (50% demand transfer)": {
        "fee_delta_mode": "actual",
        "delivery_fee": 11.58,
        "demand_pct": 0.0,
        "var_cm_delta": 0.0,
        "store_cost": 2300.0,
        "transfer_pct": 50,
        "store_frac": 0.5,
    },
    "Turnaround Combo (₹25 fee + 75% stores, 50% transfer, −6.5% demand)": {
        "fee_delta_mode": "override",
        "delivery_fee": 25.0,
        "demand_pct": -6.5,
        "var_cm_delta": 0.0,
        "store_cost": 2300.0,
        "transfer_pct": 50,
        "store_frac": 0.75,
    },
    "Raise AOV +₹100 (+₹22 variable CM/order)": {
        "fee_delta_mode": "actual",
        "delivery_fee": 11.58,
        "demand_pct": 0.0,
        "var_cm_delta": 22.0,
        "store_cost": 2300.0,
        "transfer_pct": 0,
        "store_frac": 1.0,
    },
}


def _baseline_for_scope(q7_df: pd.DataFrame, scope: str) -> dict:
    if scope == "ALL":
        orders = int(q7_df["night_delivered_orders"].sum())
        stores = int(q7_df["enabled_stores"].sum())
        nights = int(q7_df["store_nights"].iloc[0] // q7_df["enabled_stores"].iloc[0])
        var_cm = float(q7_df["total_variable_cm_inr"].sum() / orders)
        avg_fee = float((q7_df["avg_delivery_fee"] * q7_df["night_delivered_orders"]).sum() / orders)
    else:
        r = q7_df.loc[q7_df["city"] == scope].iloc[0]
        orders = int(r["night_delivered_orders"])
        stores = int(r["enabled_stores"])
        nights = int(r["store_nights"] // r["enabled_stores"])
        var_cm = float(r["variable_cm_per_order"])
        avg_fee = float(r["avg_delivery_fee"])
    return {
        "city": scope,
        "orders": orders,
        "stores": stores,
        "nights": nights,
        "var_cm_per_order": var_cm,
        "avg_fee": avg_fee,
    }


def _build_sensitivity_grid(base: dict, store_cost: float, nights: int, var_cm_delta: float, transfer_pct: float) -> go.Figure:
    fees = [0, 10, 15, 20, 25, 30, 35]
    store_counts = list(range(max(1, int(round(base["stores"] * 0.25))), base["stores"] + 1))
    z = []
    for sc in store_counts:
        row_vals = []
        for fee in fees:
            res = simulate_night_profitability(
                SimulationParams(
                    label="grid",
                    city=base["city"],
                    baseline_stores=base["stores"],
                    active_stores=sc,
                    nights=nights,
                    baseline_orders=base["orders"],
                    baseline_avg_fee_inr=base["avg_fee"],
                    delivery_fee_override_inr=float(fee),
                    baseline_variable_cm_per_order=base["var_cm_per_order"],
                    variable_cm_delta_inr=var_cm_delta,
                    store_night_cost_inr=store_cost,
                    retain_closed_store_demand_share=transfer_pct / 100.0,
                )
            )
            row_vals.append(res["total_allocated_cm_inr"] / 1e5)  # Rs Lakhs
        z.append(row_vals)

    fig = go.Figure(
        go.Heatmap(
            z=z,
            x=[f"₹{f}" for f in fees],
            y=[f"{sc} stores" for sc in store_counts],
            colorscale=[[0.0, RED], [0.5, "#1E293B"], [1.0, GREEN]],
            zmid=0,
            text=[[f"{v:+.2f}L" for v in row] for row in z],
            texttemplate="%{text}",
            colorbar=dict(title="CM (₹L)"),
            hovertemplate="Stores: %{y}<br>Fee: %{x}<br>Total CM: ₹%{z:.2f}L<extra></extra>",
        )
    )
    fig.update_xaxes(title_text="Delivery Fee per Night Order (₹)")
    fig.update_yaxes(title_text="Active Night-Enabled Stores")
    return _apply_theme(
        fig,
        f"Total Operating CM Sensitivity (₹ Lakhs) — {base['city']} ({nights} nights, {transfer_pct:.0f}% transfer)",
        360,
    )


def render_cfo_simulator_tab(load_csv: Callable[[str], pd.DataFrame]) -> None:
    st.markdown(
        '<div class="niq-scope"><strong>Scope — Conditional Scenario Simulator:</strong> '
        'Built directly on canonical Q7 baselines and <code>src/nightiq/simulator.py</code>. '
        'Closing a night store avoids the incremental <strong>₹2,300/store/night</strong> cost (<em>avoidable</em>), '
        'not daytime rent/overhead. Intermediate fees and demand transfer rates are <strong>assumptions</strong> — '
        'only the binary ₹0 vs ₹25 fee difference was tested causally in the RCT.</div>',
        unsafe_allow_html=True,
    )

    q7_df = load_csv("q7_canonical_city_night.csv")
    if q7_df.empty:
        st.warning("Canonical Q7 baseline CSV not found. Run `python -m nightiq.financials`.")
        return

    c_top1, c_top2 = st.columns([1, 1.6])
    with c_top1:
        scope = st.selectbox(
            "Market Scope",
            options=["ALL"] + q7_df["city"].tolist(),
            index=0,
            key="sim_scope",
        )
    with c_top2:
        preset_name = st.selectbox(
            "Load Scenario Preset",
            options=list(PRESETS.keys()),
            index=0,
            key="sim_preset",
        )

    base = _baseline_for_scope(q7_df, scope)
    preset = PRESETS[preset_name]
    default_fee = base["avg_fee"] if preset["fee_delta_mode"] == "actual" else float(preset["delivery_fee"])
    default_stores = max(0, int(round(base["stores"] * preset["store_frac"])))

    st.subheader("Decision Levers")
    l1, l2, l3, l4 = st.columns(4)
    with l1:
        active_stores = st.slider(
            "Active Night Stores",
            min_value=0,
            max_value=base["stores"],
            value=default_stores,
            step=1,
            key=f"sim_stores_{scope}_{preset_name}",
            help=f"Baseline has {base['stores']} night-enabled stores in {scope}.",
        )
        transfer_pct = st.slider(
            "Closed-Store Demand Transfer (%)",
            min_value=0,
            max_value=100,
            value=int(preset["transfer_pct"]),
            step=5,
            key=f"sim_transfer_{scope}_{preset_name}",
            help="Share of closed-store orders captured by remaining open night stores (assumption).",
        )
    with l2:
        delivery_fee = st.slider(
            "Night Delivery Fee (₹/order)",
            min_value=0.0,
            max_value=60.0,
            value=round(default_fee, 2),
            step=1.0,
            key=f"sim_fee_{scope}_{preset_name}",
            help=f"Baseline blended fee is ₹{base['avg_fee']:.2f}/order.",
        )
        demand_pct = st.slider(
            "Demand Change (%)",
            min_value=-40.0,
            max_value=80.0,
            value=float(preset["demand_pct"]),
            step=0.5,
            key=f"sim_demand_{scope}_{preset_name}",
            help="RCT-calibrated reversion of free_delivery arm to ₹25 control is ~−6.5% net.",
        )
    with l3:
        var_cm_delta = st.slider(
            "Other Variable CM Delta (₹/order)",
            min_value=-30.0,
            max_value=60.0,
            value=float(preset["var_cm_delta"]),
            step=1.0,
            key=f"sim_vcm_{scope}_{preset_name}",
            help="Models AOV lift (+₹100 AOV ≈ +₹22 CM), promo cuts, or rider efficiency.",
        )
        store_cost = st.slider(
            "Night Store Cost (₹/store/night)",
            min_value=1000.0,
            max_value=3500.0,
            value=float(preset["store_cost"]),
            step=25.0,
            key=f"sim_scost_{scope}_{preset_name}",
        )
    with l4:
        nights = st.number_input(
            "Horizon (nights)",
            min_value=1,
            max_value=365,
            value=int(base["nights"]),
            step=1,
            key=f"sim_nights_{scope}",
            help="Default 56 matches the verified launch period (2026-09-28 to 2026-11-22).",
        )

    baseline_res = simulate_night_profitability(
        SimulationParams(
            label="Baseline",
            city=scope,
            baseline_stores=base["stores"],
            active_stores=base["stores"],
            nights=int(nights),
            baseline_orders=round(base["orders"] * (int(nights) / base["nights"])),
            baseline_avg_fee_inr=base["avg_fee"],
            baseline_variable_cm_per_order=base["var_cm_per_order"],
            store_night_cost_inr=2300.0,
        )
    )
    sim_res = simulate_night_profitability(
        SimulationParams(
            label=preset_name,
            city=scope,
            baseline_stores=base["stores"],
            active_stores=active_stores,
            nights=int(nights),
            baseline_orders=round(base["orders"] * (int(nights) / base["nights"])),
            demand_multiplier=1.0 + demand_pct / 100.0,
            baseline_avg_fee_inr=base["avg_fee"],
            delivery_fee_override_inr=delivery_fee,
            baseline_variable_cm_per_order=base["var_cm_per_order"],
            variable_cm_delta_inr=var_cm_delta,
            store_night_cost_inr=store_cost,
            retain_closed_store_demand_share=transfer_pct / 100.0,
        )
    )

    if active_stores == 0:
        st.info(
            f"Full night shutdown selected (0 active stores in {scope}): 0 orders can be fulfilled, "
            f"fixed night-store cost drops to ₹0, and {fmt_inr_compact(sim_res['avoidable_fixed_cost_saved_inr'])} "
            f"is avoided versus the baseline."
        )

    delta_vs_base = sim_res["total_allocated_cm_inr"] - baseline_res["total_allocated_cm_inr"]
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric(
        "Simulated Total CM",
        fmt_inr_compact(sim_res["total_allocated_cm_inr"]),
        "PROFITABLE" if sim_res["is_profitable"] else "LOSS-MAKING",
    )
    k2.metric(
        "Delta vs Baseline",
        fmt_inr_compact(delta_vs_base),
        f"Base: {fmt_inr_compact(baseline_res['total_allocated_cm_inr'])}",
    )
    k3.metric(
        "Allocated CM / Order",
        fmt_inr(sim_res["allocated_cm_per_order"]),
        f"Var CM: {fmt_inr(sim_res['sim_variable_cm_per_order'])}",
    )
    k4.metric(
        "Avoidable Cost Saved",
        fmt_inr_compact(sim_res["avoidable_fixed_cost_saved_inr"]),
        f"{sim_res['closed_stores']} store(s) closed",
    )
    be_val = sim_res["breakeven_orders_per_store_night"]
    k5.metric(
        "Break-Even Orders / SN",
        f"{be_val:.1f}" if be_val is not None else "Unreachable",
        f"Sim: {sim_res['orders_per_store_night']:.1f}/SN",
    )

    # Row: Waterfall bridge + 2D Sensitivity Heatmap
    c_left, c_right = st.columns(2)
    with c_left:
        # Decompose exact transition from Baseline CM -> Simulated CM
        base_cm = baseline_res["total_allocated_cm_inr"]
        vol_effect = (sim_res["simulated_orders"] - baseline_res["simulated_orders"]) * base["var_cm_per_order"]
        margin_effect = sim_res["simulated_orders"] * (sim_res["sim_variable_cm_per_order"] - base["var_cm_per_order"])
        fixed_effect = baseline_res["active_fixed_cost_inr"] - sim_res["active_fixed_cost_inr"]
        fig_wf = go.Figure(
            go.Waterfall(
                orientation="v",
                measure=["absolute", "relative", "relative", "relative", "total"],
                x=["Baseline CM", "Volume Change", "Fee / Var CM Lever", "Fixed Cost Change", "Simulated CM"],
                y=[base_cm, vol_effect, margin_effect, fixed_effect, sim_res["total_allocated_cm_inr"]],
                text=[
                    fmt_inr_compact(base_cm),
                    fmt_inr_compact(vol_effect),
                    fmt_inr_compact(margin_effect),
                    fmt_inr_compact(fixed_effect),
                    fmt_inr_compact(sim_res["total_allocated_cm_inr"]),
                ],
                textposition="outside",
                cliponaxis=False,
                increasing=dict(marker=dict(color=GREEN)),
                decreasing=dict(marker=dict(color=RED)),
                totals=dict(marker=dict(color=BLUE)),
            )
        )
        fig_wf.update_yaxes(title_text="Total Operating CM (₹)")
        st.plotly_chart(_apply_theme(fig_wf, f"Baseline → Simulated CM Bridge ({scope})", 360), width="stretch", key="sim_waterfall")

    with c_right:
        st.plotly_chart(
            _build_sensitivity_grid(base, store_cost, int(nights), var_cm_delta, transfer_pct),
            width="stretch",
            key="sim_heatmap",
        )

    # Export current custom scenario + preset comparison table
    sim_export_df = pd.DataFrame([baseline_res, sim_res])
    st.download_button(
        label="Download Baseline vs Simulated Scenario (CSV)",
        data=sim_export_df.to_csv(index=False).encode("utf-8"),
        file_name=f"nightiq_cfo_scenario_{scope.lower()}.csv",
        mime="text/csv",
    )

    st.subheader("Canonical Scenario Matrix (Verified Day 2 Baselines)")
    scen_df = load_csv("profitability_simulator_scenarios.csv")
    if not scen_df.empty:
        st.dataframe(scen_df, width="stretch", hide_index=True)

    st.caption(
        "Limitations: Assumes constant per-order rider cost (₹58/order at 00–03 IST) and no unmodeled cannibalization "
        "radius between consolidated dark stores. Verify any proposed fee/MOV change with a fresh pre-registered RCT."
    )
