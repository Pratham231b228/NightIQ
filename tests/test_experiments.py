"""Automated tests verifying NightIQ A/B experiment analysis (Day 3, Session 1)."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from nightiq.business_questions import run_all_business_questions
from nightiq.experiment_analysis import run_experiment_analysis


@pytest.fixture(scope="module")
def exp_out() -> dict:
    # Fast deterministic run (still full 5,000 bootstrap reps to validate production output)
    return run_experiment_analysis(PROJECT_ROOT, n_boot=5_000, seed=42)


def test_randomization_integrity_srm_and_compliance(exp_out: dict) -> None:
    cust = exp_out["cust_df"]
    assert len(cust) == 42_000
    assert cust["customer_id"].is_unique
    assert int((cust["total_orders"] == 0).sum()) > 0  # Zero-order customers retained (ITT)

    rand = exp_out["rand_df"]
    assert rand["passed"].all(), f"Randomization checks failed:\n{rand.to_string(index=False)}"


def test_baseline_balance_passes_smd(exp_out: dict) -> None:
    bal = exp_out["balance_df"]
    assert len(bal) == 10
    assert bal["balanced_smd_lt_0_05"].all(), f"Imbalanced baseline features:\n{bal.to_string(index=False)}"


def test_reconciles_q12_and_night_cm_per_user(exp_out: dict) -> None:
    rec = exp_out["reconciliation"]
    q12 = run_all_business_questions(PROJECT_ROOT)["results"][12].set_index("experiment_group")

    assert math.isclose(rec["q12_free_night_orders_per_user"], float(q12.loc["free_delivery", "night_orders_per_user"]), abs_tol=1e-5)
    assert math.isclose(rec["q12_ctrl_night_orders_per_user"], float(q12.loc["control", "night_orders_per_user"]), abs_tol=1e-5)
    assert math.isclose(rec["q12_pct_lift"], 14.8550, abs_tol=0.005)

    assert math.isclose(rec["night_var_cm_free_per_user"], 27.82, abs_tol=0.01)
    assert math.isclose(rec["night_var_cm_ctrl_per_user"], 40.30, abs_tol=0.01)


def test_bootstrap_ci_brackets_point_estimates(exp_out: dict) -> None:
    eff = exp_out["effects_df"]
    assert (eff["bootstrap_reps"] == 5_000).all()
    assert (eff["ci95_low"] <= eff["abs_diff"]).all()
    assert (eff["abs_diff"] <= eff["ci95_high"]).all()
    assert (eff["pct_lift_ci95_low"] <= eff["pct_lift"]).all()
    assert (eff["pct_lift"] <= eff["pct_lift_ci95_high"]).all()


def test_primary_outcome_and_exported_reports(exp_out: dict) -> None:
    eff = exp_out["effects_df"]
    prim = eff.loc[eff["is_primary"]]
    assert len(prim) == 1
    assert prim.iloc[0]["metric"] == "combined_var_cm_per_user"

    # Ratio-of-sums AOV matches delivered night GMV / orders directly
    cust = exp_out["cust_df"]
    t = cust.loc[cust["experiment_group"] == "free_delivery"]
    expected_free_aov = t["night_gmv"].sum() / t["night_orders"].sum()
    actual_free_aov = float(eff.loc[eff["metric"] == "night_aov_gmv", "free_delivery_value"].iloc[0])
    assert math.isclose(actual_free_aov, expected_free_aov, abs_tol=1e-4)

    for rel in [
        "reports/randomization_check.csv",
        "reports/baseline_balance.csv",
        "reports/experiment_effects.csv",
        "reports/experiment_refund_sensitivity.csv",
        "reports/experiment_city_heterogeneity.csv",
        "reports/sql/experiment_analysis.sql",
        "reports/figures/experiment_forest_orders_and_conv.html",
        "reports/figures/experiment_forest_economics.html",
    ]:
        assert (PROJECT_ROOT / rel).is_file(), f"Missing artifact: {rel}"
