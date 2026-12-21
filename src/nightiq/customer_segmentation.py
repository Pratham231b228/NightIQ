"""Exploratory pre-treatment customer segmentation & HTE analysis (Day 3, Session 2).

All segmentation dimensions use strictly pre-treatment attributes (< 2026-09-28):
- city (canonical)
- tenure_tertile (signup_date -> days at 2026-09-28)
- pre_freq_segment (pre-experiment delivered order count)
- pre_activity_segment (inactive vs active pre-experiment)
- pre_cm_segment (zero / low / high pre-experiment variable CM)

Computes ITT effects, 95% CIs, HC3 robust treatment-by-segment interaction tests,
and Benjamini-Hochberg (BH-FDR) adjusted q-values. Labels all targeting findings
strictly EXPLORATORY.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.formula.api as smf

from nightiq.data_cleaning import PipelinePaths
from nightiq.experiment_analysis import load_experiment_customer_frame

TARGET_METRICS: list[tuple[str, str]] = [
    ("night_orders", "Night Orders/User"),
    ("night_var_cm", "Night Var CM/User (INR)"),
    ("combined_var_cm", "Combined Var CM/User (INR)"),
]


def bh_fdr(p_values: np.ndarray) -> np.ndarray:
    """Benjamini-Hochberg FDR adjusted q-values."""
    p = np.asarray(p_values, dtype=np.float64)
    n = len(p)
    if n == 0:
        return p.copy()
    order = np.argsort(p)
    ranked = p[order]
    q_ranked = ranked * n / (np.arange(1, n + 1, dtype=np.float64))
    # Enforce monotonicity from largest to smallest
    q_ranked = np.minimum.accumulate(q_ranked[::-1])[::-1]
    q_ranked = np.clip(q_ranked, 0.0, 1.0)
    q = np.empty_like(q_ranked)
    q[order] = q_ranked
    return q


def build_pretreatment_segments(cust_df: pd.DataFrame) -> pd.DataFrame:
    """Assign strictly pre-treatment (< 2026-09-28) segments to all 42,000 customers."""
    df = cust_df.copy()
    # Guard against post-launch signup leakage
    if (df["tenure_days_at_launch"] < 0).any():
        raise ValueError("Detected customers signed up after launch date 2026-09-28.")

    # Tenure tertiles
    df["tenure_tertile"] = pd.qcut(
        df["tenure_days_at_launch"],
        q=3,
        labels=["1_Short_tenure", "2_Medium_tenure", "3_Long_tenure"],
    ).astype("string")

    # Pre-experiment order frequency bucket
    bins = [-1, 0, 2, 5, 10_000]
    labels = ["0_Zero_orders", "1_Low_1_2_orders", "2_Med_3_5_orders", "3_High_6plus_orders"]
    df["pre_freq_segment"] = pd.cut(df["pre_delivered_orders"], bins=bins, labels=labels).astype("string")

    # Pre-experiment binary activity
    df["pre_activity_segment"] = np.where(df["pre_delivered_orders"] > 0, "1_Active_pre", "0_Inactive_pre")

    # Pre-experiment variable CM segment (split active customers at median pre_var_cm)
    active_median_cm = float(df.loc[df["pre_delivered_orders"] > 0, "pre_var_cm"].median())
    df["pre_cm_segment"] = np.where(
        df["pre_delivered_orders"] == 0,
        "0_No_pre_orders",
        np.where(df["pre_var_cm"] >= active_median_cm, "2_High_pre_CM", "1_Low_pre_CM"),
    )
    return df


def run_segmentation_analysis(project_root: Path | None = None) -> dict[str, Any]:
    paths = PipelinePaths.from_root(project_root)
    cust_df, _ = load_experiment_customer_frame(paths.project_root)
    seg_df = build_pretreatment_segments(cust_df)
    seg_df["is_treat"] = (seg_df["experiment_group"] == "free_delivery").astype(int)

    dimensions = [
        ("city", "City"),
        ("tenure_tertile", "Pre-treatment tenure tertile"),
        ("pre_freq_segment", "Pre-treatment order frequency"),
        ("pre_activity_segment", "Pre-treatment activity"),
        ("pre_cm_segment", "Pre-treatment variable CM"),
    ]

    eff_rows: list[dict[str, Any]] = []
    inter_rows: list[dict[str, Any]] = []

    for dim_col, dim_label in dimensions:
        for metric_col, metric_label in TARGET_METRICS:
            # Segment-level ITT estimates
            for seg_val in sorted(seg_df[dim_col].unique()):
                sub = seg_df.loc[seg_df[dim_col] == seg_val]
                vt = sub.loc[sub["is_treat"] == 1, metric_col].to_numpy(dtype=np.float64)
                vc = sub.loc[sub["is_treat"] == 0, metric_col].to_numpy(dtype=np.float64)
                mt, mc = float(vt.mean()), float(vc.mean())
                diff = mt - mc
                se = math.sqrt(vt.var(ddof=1) / len(vt) + vc.var(ddof=1) / len(vc))
                _, p_val = stats.ttest_ind(vt, vc, equal_var=False)
                eff_rows.append(
                    {
                        "dimension": dim_col,
                        "dimension_label": dim_label,
                        "segment": str(seg_val),
                        "metric": metric_col,
                        "metric_label": metric_label,
                        "n_free_delivery": int(len(vt)),
                        "n_control": int(len(vc)),
                        "n_total": int(len(vt) + len(vc)),
                        "free_delivery_mean": round(mt, 4),
                        "control_mean": round(mc, 4),
                        "abs_diff": round(diff, 4),
                        "ci95_low": round(diff - 1.96 * se, 4),
                        "ci95_high": round(diff + 1.96 * se, 4),
                        "pct_lift": round(diff / mc * 100.0, 2) if mc != 0 else None,
                        "p_value": float(f"{float(p_val):.4e}"),
                        "analysis_status": "EXPLORATORY",
                    }
                )

            # Omnibus treatment x segment interaction Wald test (HC3 robust SEs)
            model = smf.ols(f"{metric_col} ~ is_treat * C({dim_col})", data=seg_df).fit(cov_type="HC3")
            inter_terms = [k for k in model.params.index if k.startswith(f"is_treat:C({dim_col})")]
            r_mat = np.zeros((len(inter_terms), len(model.params)))
            for r_i, term in enumerate(inter_terms):
                r_mat[r_i, list(model.params.index).index(term)] = 1.0
            wald = model.wald_test(r_mat, scalar=True)
            inter_rows.append(
                {
                    "dimension": dim_col,
                    "metric": metric_col,
                    "dof": len(inter_terms),
                    "wald_chi2_hc3": round(float(wald.statistic), 4),
                    "p_value": float(f"{float(wald.pvalue):.4e}"),
                    "analysis_status": "EXPLORATORY",
                }
            )

    effects_df = pd.DataFrame(eff_rows)
    inter_df = pd.DataFrame(inter_rows)

    # Apply Benjamini-Hochberg FDR correction across segments within each metric
    effects_df["q_value_bh"] = np.nan
    for metric_col, _ in TARGET_METRICS:
        mask = effects_df["metric"] == metric_col
        effects_df.loc[mask, "q_value_bh"] = np.round(bh_fdr(effects_df.loc[mask, "p_value"].to_numpy()), 6)
    effects_df["sig_bh_fdr_05"] = effects_df["q_value_bh"] < 0.05

    inter_df["q_value_bh"] = np.round(bh_fdr(inter_df["p_value"].to_numpy()), 6)
    inter_df["sig_bh_fdr_05"] = inter_df["q_value_bh"] < 0.05

    effects_df.to_csv(paths.reports_dir / "customer_segment_effects.csv", index=False)
    inter_df.to_csv(paths.reports_dir / "segment_interaction_tests.csv", index=False)

    return {"seg_df": seg_df, "effects_df": effects_df, "inter_df": inter_df}


if __name__ == "__main__":
    out = run_segmentation_analysis()
    print("=== INTERACTION TESTS (EXPLORATORY, HC3 + BH-FDR) ===")
    print(out["inter_df"].to_string(index=False))
    print("\n=== COMBINED VAR CM SEGMENT EFFECTS ===")
    comb = out["effects_df"].loc[out["effects_df"]["metric"] == "combined_var_cm"]
    print(comb[["dimension", "segment", "n_total", "abs_diff", "ci95_low", "ci95_high", "p_value", "q_value_bh", "sig_bh_fdr_05"]].to_string(index=False))
