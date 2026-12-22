"""Tests verifying NightIQ 4-week night demand forecasting (Day 5, Session 1)."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from nightiq.forecasting import (
    FORECAST_END,
    FORECAST_HORIZON,
    FORECAST_START,
    _build_lag_features_row,
    run_forecasting_pipeline,
)


@pytest.fixture(scope="module")
def fc_out() -> dict:
    return run_forecasting_pipeline(PROJECT_ROOT)


def test_history_uses_only_delivered_56_days_no_refunds(fc_out: dict) -> None:
    daily = fc_out["daily_df"]
    assert len(daily) == 56 * 4 == 224
    assert daily["order_date_ist"].min() == "2026-09-28"
    assert daily["order_date_ist"].max() == "2026-11-22"
    assert int(daily["delivered_orders"].sum()) == 29_343


def test_forecast_horizon_nonnegativity_and_reconciliation(fc_out: dict) -> None:
    fc = fc_out["forecast_daily_df"]
    all_fc = fc.loc[fc["city"] == "ALL"].sort_values("order_date_ist")
    city_fc = fc.loc[fc["city"] != "ALL"]

    # Exact 28-day horizon: 2026-11-23 to 2026-12-20
    assert len(all_fc) == FORECAST_HORIZON
    assert all_fc["order_date_ist"].min() == FORECAST_START
    assert all_fc["order_date_ist"].max() == FORECAST_END

    # Nonnegative forecasts & valid PI ordering
    assert (fc["forecast_orders"] >= 0).all()
    assert (fc["p025"] >= 0).all()
    assert (fc["p025"] <= fc["p10"]).all()
    assert (fc["p10"] <= fc["forecast_orders"]).all()
    assert (fc["forecast_orders"] <= fc["p90"]).all()
    assert (fc["p90"] <= fc["p975"]).all()

    # City -> network ALL daily reconciliation
    city_sum = city_fc.groupby("order_date_ist")["forecast_orders"].sum().sort_index()
    assert np.allclose(city_sum.to_numpy(), all_fc["forecast_orders"].to_numpy(), atol=0.05)

    # Weekly -> daily reconciliation
    wk = fc_out["weekly_fc_df"]
    for city in ["ALL", "Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
        assert math.isclose(
            float(wk.loc[wk["city"] == city, "forecast_orders"].sum()),
            float(fc.loc[fc["city"] == city, "forecast_orders"].sum()),
            abs_tol=0.1,
        )


def test_lag_features_strictly_past_only_and_reproducible(fc_out: dict) -> None:
    hist = [10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0]
    row = _build_lag_features_row(hist, dow=0)
    assert row[0] == 70.0   # lag1
    assert row[1] == 10.0   # lag7
    assert math.isclose(row[2], 40.0)  # rolling 7 mean

    rerun = run_forecasting_pipeline(PROJECT_ROOT)
    assert rerun["best_model"] == fc_out["best_model"]
    assert rerun["forecast_daily_df"]["forecast_orders"].tolist() == fc_out["forecast_daily_df"]["forecast_orders"].tolist()


def test_artifacts_exist(fc_out: dict) -> None:
    assert len(fc_out["bt_summary_df"]) == 3 * 4 * 5  # 3 horizons x 4 models x 5 series
    for rel in [
        "reports/forecast_model_comparison.csv",
        "reports/forecast_daily_28d.csv",
        "reports/forecast_weekly_summary.csv",
        "reports/forecast_diagnostics.csv",
        "reports/forecast_interval_coverage.csv",
        "reports/figures/night_demand_forecast_28d.html",
    ]:
        assert (PROJECT_ROOT / rel).is_file(), f"Missing artifact: {rel}"
