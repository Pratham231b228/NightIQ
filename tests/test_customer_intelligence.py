"""Tests verifying customer habit landmark cohort & daytime spillover (Day 4, Session 2)."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from nightiq.customer_intelligence import run_customer_intelligence


@pytest.fixture(scope="module")
def ci_out() -> dict:
    return run_customer_intelligence(PROJECT_ROOT)


def test_landmark_cohort_structure_and_labeling(ci_out: dict) -> None:
    cohort = ci_out["cohort_df"]
    assert len(cohort) == 12  # 6 weeks (W3-W8) x 2 arms
    assert sorted(cohort["launch_week"].unique().tolist()) == [3, 4, 5, 6, 7, 8]
    assert (cohort["causal_status"] == "OBSERVATIONAL_POST_TREATMENT_CONDITIONED").all()
    assert ((cohort["night_retention_pct"] >= 0) & (cohort["night_retention_pct"] <= 100)).all()
    assert (cohort["night_retention_ci95_low"] <= cohort["night_retention_pct"] + 0.05).all()
    assert (cohort["night_retention_pct"] <= cohort["night_retention_ci95_high"] + 0.05).all()

    sizes = ci_out["landmark_sizes"]
    assert sizes["total"] == sizes["free_delivery"] + sizes["control"]


def test_daytime_spillover_retains_all_42k_and_reconciles(ci_out: dict) -> None:
    spill = ci_out["spillover_df"]
    assert (spill["n_free_delivery"] == 21_098).all()
    assert (spill["n_control"] == 20_902).all()
    assert (spill["causal_status"] == "CAUSAL_ITT_ALL_42000").all()

    # Reconcile Full 8 Weeks day_orders & day_var_cm to experiment_effects.csv
    exp8 = pd.read_csv(PROJECT_ROOT / "reports" / "experiment_effects.csv").set_index("metric")
    full = spill.loc[spill["window"] == "Full 8 Weeks (W1-W8)"].set_index("metric")
    assert math.isclose(full.loc["day_orders", "abs_diff"], float(exp8.loc["day_orders_per_user", "abs_diff"]), abs_tol=1e-3)
    assert math.isclose(full.loc["day_var_cm", "abs_diff"], float(exp8.loc["day_var_cm_per_user", "abs_diff"]), abs_tol=0.02)


def test_repeat_profile_sums_to_42k(ci_out: dict) -> None:
    rp = ci_out["repeat_profile_df"]
    assert int(rp["customers"].sum()) == 42_000
    assert math.isclose(float(rp["pct_of_all_42k"].sum()), 100.0, abs_tol=0.1)
