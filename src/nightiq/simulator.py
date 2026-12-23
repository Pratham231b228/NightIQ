"""Configurable night-delivery profitability simulator for NightIQ.

Shared by Day 2 root-cause scenario analysis and Day 4 Streamlit Decision Simulator.
Explicitly distinguishes *avoidable* store-night costs (eliminated when closing a
store's night shift) from baseline *allocated* fixed costs.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

import pandas as pd


@dataclass(frozen=True)
class SimulationParams:
    label: str
    city: str = "ALL"
    baseline_stores: int = 16
    active_stores: int = 16
    nights: int = 56
    baseline_orders: int = 29_343
    demand_multiplier: float = 1.0
    baseline_avg_fee_inr: float = 11.57
    delivery_fee_override_inr: float | None = None
    baseline_variable_cm_per_order: float = 48.71
    variable_cm_delta_inr: float = 0.0
    store_night_cost_inr: float = 2300.0
    retain_closed_store_demand_share: float = 0.0  # Conservative default: 0% demand transfer


def simulate_night_profitability(params: SimulationParams) -> dict[str, Any]:
    """Evaluate a scenario and separate avoidable fixed-cost savings from allocated cost."""
    if params.active_stores < 0 or params.active_stores > params.baseline_stores:
        raise ValueError("active_stores must be between 0 and baseline_stores.")
    if params.nights <= 0:
        raise ValueError("nights must be positive.")
    if params.demand_multiplier < 0:
        raise ValueError("demand_multiplier must be non-negative.")
    if not (0.0 <= params.retain_closed_store_demand_share <= 1.0):
        raise ValueError("retain_closed_store_demand_share must be in [0, 1].")

    if params.baseline_stores == 0:
        raise ValueError("baseline_stores must be positive.")

    active_fraction = params.active_stores / params.baseline_stores
    closed_stores = params.baseline_stores - params.active_stores

    # Retained volume under store consolidation + demand multiplier.
    # If all night stores are closed (active_stores == 0), zero orders can be fulfilled —
    # closed-store demand cannot transfer to non-existent open stores.
    volume_retention = (
        0.0
        if params.active_stores == 0
        else active_fraction + (1.0 - active_fraction) * params.retain_closed_store_demand_share
    )
    sim_orders = params.baseline_orders * volume_retention * params.demand_multiplier

    fee_delta = (
        (params.delivery_fee_override_inr - params.baseline_avg_fee_inr)
        if params.delivery_fee_override_inr is not None
        else 0.0
    )
    sim_var_cm_per_order = params.baseline_variable_cm_per_order + fee_delta + params.variable_cm_delta_inr
    sim_total_var_cm = sim_orders * sim_var_cm_per_order

    baseline_fixed_cost = params.baseline_stores * params.nights * params.store_night_cost_inr
    sim_fixed_cost = params.active_stores * params.nights * params.store_night_cost_inr
    avoidable_cost_saved = baseline_fixed_cost - sim_fixed_cost

    sim_total_cm = sim_total_var_cm - sim_fixed_cost
    sim_cm_per_order = (sim_total_cm / sim_orders) if sim_orders > 0 else float("nan")
    sim_opsn = (sim_orders / (params.active_stores * params.nights)) if params.active_stores > 0 else 0.0
    breakeven_opsn = (
        (params.store_night_cost_inr / sim_var_cm_per_order)
        if sim_var_cm_per_order > 0
        else float("inf")
    )

    baseline_total_cm = (params.baseline_orders * params.baseline_variable_cm_per_order) - baseline_fixed_cost
    incremental_profit_vs_base = sim_total_cm - baseline_total_cm

    return {
        "scenario": params.label,
        "city": params.city,
        "baseline_stores": params.baseline_stores,
        "active_stores": params.active_stores,
        "closed_stores": closed_stores,
        "nights": params.nights,
        "simulated_orders": round(sim_orders, 1),
        "orders_per_store_night": round(sim_opsn, 2),
        "sim_variable_cm_per_order": round(sim_var_cm_per_order, 2),
        "total_variable_cm_inr": round(sim_total_var_cm, 2),
        "baseline_fixed_cost_inr": round(baseline_fixed_cost, 2),
        "active_fixed_cost_inr": round(sim_fixed_cost, 2),
        "avoidable_fixed_cost_saved_inr": round(avoidable_cost_saved, 2),
        "total_allocated_cm_inr": round(sim_total_cm, 2),
        "allocated_cm_per_order": round(sim_cm_per_order, 2) if not math.isnan(sim_cm_per_order) else None,
        "breakeven_orders_per_store_night": round(breakeven_opsn, 2) if math.isfinite(breakeven_opsn) else None,
        "delta_profit_vs_baseline_inr": round(incremental_profit_vs_base, 2),
        "is_profitable": bool(sim_total_cm >= 0),
    }


def run_scenario_matrix(q7_df: pd.DataFrame) -> pd.DataFrame:
    """Run conditional illustrative scenarios on verified Q7 city baselines."""
    total_orders = int(q7_df["night_delivered_orders"].sum())
    total_stores = int(q7_df["enabled_stores"].sum())
    nights = int(q7_df["store_nights"].iloc[0] // q7_df["enabled_stores"].iloc[0])
    weighted_var_cm = float(q7_df["total_variable_cm_inr"].sum() / total_orders)
    weighted_avg_fee = float(
        (q7_df["avg_delivery_fee"] * q7_df["night_delivered_orders"]).sum() / total_orders
    )

    scenarios = [
        SimulationParams(
            label="Baseline (actual 16 stores)",
            city="ALL",
            baseline_stores=total_stores,
            active_stores=total_stores,
            nights=nights,
            baseline_orders=total_orders,
            baseline_avg_fee_inr=weighted_avg_fee,
            baseline_variable_cm_per_order=weighted_var_cm,
        ),
        SimulationParams(
            label="Flat Rs25 fee (no demand loss - upper bound)",
            city="ALL",
            baseline_stores=total_stores,
            active_stores=total_stores,
            nights=nights,
            baseline_orders=total_orders,
            baseline_avg_fee_inr=weighted_avg_fee,
            delivery_fee_override_inr=25.0,
            baseline_variable_cm_per_order=weighted_var_cm,
        ),
        SimulationParams(
            label="Flat Rs25 fee (-12.9% demand, RCT-calibrated)",
            city="ALL",
            baseline_stores=total_stores,
            active_stores=total_stores,
            nights=nights,
            baseline_orders=total_orders,
            # Inverse of +14.855% lift: 1 / 1.14855 = 0.87066 -> -12.93% if all free users revert to control
            demand_multiplier=1.0 - (0.5 * (1.0 - 1.0 / 1.14855)),
            baseline_avg_fee_inr=weighted_avg_fee,
            delivery_fee_override_inr=25.0,
            baseline_variable_cm_per_order=weighted_var_cm,
        ),
        SimulationParams(
            label="Consolidate 16->8 stores (0% demand transfer)",
            city="ALL",
            baseline_stores=total_stores,
            active_stores=8,
            nights=nights,
            baseline_orders=total_orders,
            baseline_avg_fee_inr=weighted_avg_fee,
            baseline_variable_cm_per_order=weighted_var_cm,
            retain_closed_store_demand_share=0.0,
        ),
        SimulationParams(
            label="Consolidate 16->8 stores (60% demand transfer)",
            city="ALL",
            baseline_stores=total_stores,
            active_stores=8,
            nights=nights,
            baseline_orders=total_orders,
            baseline_avg_fee_inr=weighted_avg_fee,
            baseline_variable_cm_per_order=weighted_var_cm,
            retain_closed_store_demand_share=0.60,
        ),
        SimulationParams(
            label="Combine: Rs25 fee + 12 stores (50% transfer, -6.5% demand)",
            city="ALL",
            baseline_stores=total_stores,
            active_stores=12,
            nights=nights,
            baseline_orders=total_orders,
            demand_multiplier=1.0 - (0.5 * (1.0 - 1.0 / 1.14855)),
            baseline_avg_fee_inr=weighted_avg_fee,
            delivery_fee_override_inr=25.0,
            baseline_variable_cm_per_order=weighted_var_cm,
            retain_closed_store_demand_share=0.50,
        ),
        SimulationParams(
            label="Store cost cut (-25% to Rs1,725/night) + +20% demand",
            city="ALL",
            baseline_stores=total_stores,
            active_stores=total_stores,
            nights=nights,
            baseline_orders=total_orders,
            demand_multiplier=1.20,
            baseline_avg_fee_inr=weighted_avg_fee,
            baseline_variable_cm_per_order=weighted_var_cm,
            store_night_cost_inr=1725.0,
        ),
        SimulationParams(
            label="AOV +Rs100 (+Rs22 variable CM/order) at current volume",
            city="ALL",
            baseline_stores=total_stores,
            active_stores=total_stores,
            nights=nights,
            baseline_orders=total_orders,
            baseline_avg_fee_inr=weighted_avg_fee,
            baseline_variable_cm_per_order=weighted_var_cm,
            variable_cm_delta_inr=22.0,
        ),
    ]

    # Add city-specific 4 -> 2 store consolidation scenarios (0% vs 50% demand transfer)
    for _, row in q7_df.iterrows():
        city = str(row["city"])
        orders = int(row["night_delivered_orders"])
        var_cm = float(row["variable_cm_per_order"])
        avg_fee = float(row["avg_delivery_fee"])
        scenarios.append(
            SimulationParams(
                label=f"{city}: 4->2 stores (50% demand transfer)",
                city=city,
                baseline_stores=4,
                active_stores=2,
                nights=nights,
                baseline_orders=orders,
                baseline_avg_fee_inr=avg_fee,
                baseline_variable_cm_per_order=var_cm,
                retain_closed_store_demand_share=0.50,
            )
        )

    return pd.DataFrame([simulate_night_profitability(s) for s in scenarios])
