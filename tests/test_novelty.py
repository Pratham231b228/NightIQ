"""Automated pytest suite verifying novelty panel & segmentation HTE (Day 3, Session 2)."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from nightiq.customer_segmentation import bh_fdr, run_segmentation_analysis
from nightiq.novelty_analysis import run_novelty_pipeline


@pytest.fixture(scope="module")
def nov_out() -> dict:
    return run_novelty_pipeline(PROJECT_ROOT, n_boot=2_000, seed=42)


@pytest.fixture(scope="module")
def seg_out() -> dict:
    return run_segmentation_analysis(PROJECT_ROOT)


def test_panel_completeness_and_zero_order_retention(nov_out: dict) -> None:
    panel = nov_out["panel_df"]
    assert len(panel) == 42_000 * 8 == 336_000
    assert panel["customer_id"].nunique() == 42_000
    assert sorted(panel["launch_week"].unique().tolist()) == list(range(1, 9))
    assert not panel.duplicated(subset=["customer_id", "launch_week"]).any()
    assert int((panel["night_orders"] == 0).sum()) > 0
    assert int((panel["combined_var_cm"] == 0).sum()) > 0


def test_weekly_effects_reconcile_to_8_week_totals(nov_out: dict) -> None:
    wk = nov_out["weekly_df"]
    exp8 = pd.read_csv(PROJECT_ROOT / "reports" / "experiment_effects.csv").set_index("metric")

    for metric, exp_name in [
        ("night_orders", "night_orders_per_user"),
        ("day_orders", "day_orders_per_user"),
        ("night_var_cm", "night_var_cm_per_user"),
        ("day_var_cm", "day_var_cm_per_user"),
        ("combined_var_cm", "combined_var_cm_per_user"),
    ]:
        sub = wk.loc[wk["metric"] == metric]
        assert math.isclose(sub["free_delivery_mean"].sum(), float(exp8.loc[exp_name, "free_delivery_value"]), abs_tol=1e-4)
        assert math.isclose(sub["control_mean"].sum(), float(exp8.loc[exp_name, "control_value"]), abs_tol=1e-4)
        assert math.isclose(sub["abs_diff"].sum(), float(exp8.loc[exp_name, "abs_diff"]), abs_tol=1e-4)


def test_novelty_ci_bracketing_and_reproducibility(nov_out: dict) -> None:
    nov = nov_out["novelty_df"]
    assert len(nov) == 6
    assert (nov["did_boot95_low"] <= nov["did_late_minus_early"]).all()
    assert (nov["did_late_minus_early"] <= nov["did_boot95_high"]).all()

    wk = nov_out["weekly_df"]
    assert (wk["ci95_low"] <= wk["abs_diff"]).all()
    assert (wk["abs_diff"] <= wk["ci95_high"]).all()

    # Verify deterministic reproducibility on a small bootstrap call
    nov_rerun = run_novelty_pipeline(PROJECT_ROOT, n_boot=2_000, seed=42)["novelty_df"]
    assert nov["did_boot95_low"].tolist() == nov_rerun["did_boot95_low"].tolist()
    assert nov["did_boot95_high"].tolist() == nov_rerun["did_boot95_high"].tolist()


def test_pretreatment_segments_no_leakage_and_fdr(seg_out: dict) -> None:
    seg_df = seg_out["seg_df"]
    assert len(seg_df) == 42_000
    assert (seg_df["tenure_days_at_launch"] >= 0).all()
    assert (seg_df["pre_delivered_orders"] >= 0).all()

    eff = seg_out["effects_df"]
    assert (eff["analysis_status"] == "EXPLORATORY").all()
    assert (eff["ci95_low"] <= eff["abs_diff"]).all()
    assert (eff["abs_diff"] <= eff["ci95_high"]).all()
    assert (eff["q_value_bh"] >= eff["p_value"] - 1e-6).all()
    assert ((eff["q_value_bh"] >= 0.0) & (eff["q_value_bh"] <= 1.0)).all()

    # Unit check BH-FDR helper
    q = bh_fdr(np.array([0.001, 0.02, 0.04, 0.5]))
    assert np.all(np.diff(q) >= 0)
    assert np.all((q >= 0) & (q <= 1))


def test_expected_artifacts_exist() -> None:
    for rel in [
        "reports/weekly_treatment_effects.csv",
        "reports/novelty_effect_test.csv",
        "reports/customer_segment_effects.csv",
        "reports/segment_interaction_tests.csv",
        "reports/figures/weekly_experiment_effects.html",
    ]:
        assert (PROJECT_ROOT / rel).is_file(), f"Missing artifact: {rel}"
