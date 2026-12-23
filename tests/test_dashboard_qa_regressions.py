"""Regression tests for bugs discovered during Production Readiness & Usability QA Audit."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP_DIR = str(PROJECT_ROOT / "app")
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from components.charts import chart_city_profitability, chart_day_night_waterfall
from nightiq.dashboard_queries import (
    DashboardFilters,
    open_readonly_connection,
    query_kpis,
)
from nightiq.simulator import SimulationParams, simulate_night_profitability

APP_FILE = str(PROJECT_ROOT / "app.py")


def test_simulator_zero_active_stores_fulfills_zero_orders() -> None:
    """Regression: active_stores=0 with transfer>0 must NOT create phantom orders or profit."""
    res = simulate_night_profitability(
        SimulationParams(
            label="Full shutdown",
            city="ALL",
            baseline_stores=16,
            active_stores=0,
            nights=56,
            baseline_orders=29343,
            delivery_fee_override_inr=25.0,
            retain_closed_store_demand_share=0.50,
        )
    )
    assert res["simulated_orders"] == 0.0
    assert res["orders_per_store_night"] == 0.0
    assert res["total_variable_cm_inr"] == 0.0
    assert res["active_fixed_cost_inr"] == 0.0
    assert res["avoidable_fixed_cost_saved_inr"] == 2_060_800.0
    assert res["total_allocated_cm_inr"] == 0.0
    assert res["allocated_cm_per_order"] is None


def test_dashboard_filters_accept_none_date_bounds() -> None:
    """Regression: None date_start/date_end must not raise TypeError."""
    con = open_readonly_connection(PROJECT_ROOT)
    try:
        f = DashboardFilters(
            cities=(),
            hour_bands=(),
            weeks=(),
            experiment_groups=(),
            stores=(),
            date_start=None,  # type: ignore[arg-type]
            date_end=None,  # type: ignore[arg-type]
        )
        kpis = query_kpis(con, f)
        assert kpis["delivered_orders"] == 316_981
    finally:
        con.close()


def test_reset_filters_and_stale_store_pruning_and_callout_order(monkeypatch) -> None:
    """Verify Reset button, stale-store pruning, above-the-fold recommendation, and no API key required."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    at = AppTest.from_file(APP_FILE, default_timeout=60)
    at.run()
    assert not at.exception

    # Recommendation callout must appear BEFORE KPI grid inside Executive Overview
    t0_md = [m.value for m in at.tabs[0].markdown]
    callout_idx = next(i for i, v in enumerate(t0_md) if 'class="niq-callout"' in v)
    kpi_idx = next(i for i, v in enumerate(t0_md) if 'class="niq-kpi-grid"' in v)
    assert callout_idx < kpi_idx, "Main business recommendation must sit above the KPI strip!"

    # Pick a Hyderabad store then filter City to Bengaluru -> stale store pruned, 0 exceptions
    at.sidebar.multiselect[4].set_value(["SHYD00"]).run()
    assert not at.exception
    at.sidebar.multiselect[0].set_value(["Bengaluru"]).run()
    assert not at.exception
    assert list(at.sidebar.multiselect[4].value) == []

    # Click Reset Filters -> restores default period & empty city
    reset_btn = next(b for b in at.sidebar.button if b.label == "Reset Filters")
    reset_btn.click().run()
    assert not at.exception
    assert list(at.sidebar.multiselect[0].value) == []
    assert list(at.sidebar.multiselect[1].value) == ["Night 00–03 IST"]
    assert at.sidebar.selectbox[0].value == "Since launch (Sep 28–Nov 22)"


def test_chart_currency_uses_proper_minus_rupee_sign() -> None:
    """Regression: negative labels must format as −₹52.14 (not ₹-52.14)."""
    city_df = pd.DataFrame(
        {
            "city": ["Hyderabad", "Bengaluru"],
            "allocated_cm_per_order": [-52.14, 1.25],
            "variable_cm_per_order": [49.65, 49.39],
        }
    )
    fig_city = chart_city_profitability(city_df, fixed_applicable=True)
    texts = list(fig_city.data[0].text)
    assert texts[0] == "−₹52.14"
    assert texts[1] == "₹1.25"

    bridge_df = pd.DataFrame(
        {
            "segment": ["day", "night"],
            "gm_pre_disc": [126.57, 104.52],
            "disc_drag": [-2.58, -2.38],
            "delivery_fee": [15.0, 11.58],
            "rider_drag": [-34.81, -58.0],
            "fixed_cost_drag": [0.0, -70.23],
            "final_cm_per_order": [97.17, -21.52],
        }
    )
    fig_wf = chart_day_night_waterfall(bridge_df)
    wf_texts = list(fig_wf.data[0].text)
    assert "−₹21.52" in wf_texts
    assert not any("₹-" in t for t in wf_texts)
