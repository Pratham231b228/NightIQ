"""Weekly panel novelty & treatment-by-week interaction analysis (Day 3, Session 2).

Builds a complete balanced 42,000 assigned customers x 8 launch weeks panel
(336,000 rows, retaining zero-order weeks) and tests novelty formally via:
1. Paired customer-level Weeks 1-2 vs Weeks 7-8 difference-in-differences
   (with Welch t-test + reproducible customer-level bootstrap 95% CIs).
2. Customer-clustered OLS treatment-by-week linear slope and omnibus Wald tests.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from scipy import stats
import statsmodels.formula.api as smf

from nightiq.data_cleaning import IST_TZ, PipelinePaths
from nightiq.database import DB_FILENAME, _configure_timezone
from nightiq.financials import LAUNCH_END, LAUNCH_START

BOOTSTRAP_REPS = 2_000
BOOTSTRAP_SEED = 42

PANEL_SQL = f"""
WITH weeks AS (
    SELECT
        seq AS launch_week,
        (DATE '{LAUNCH_START}' + ((seq - 1) * 7)::INTEGER)::DATE::VARCHAR AS week_start_ist
    FROM generate_series(1, 8) AS t(seq)
),
spine AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        w.launch_week,
        w.week_start_ist
    FROM experiment_assignment AS e
    CROSS JOIN weeks AS w
),
weekly_agg AS (
    SELECT
        customer_id,
        order_week_start_ist AS week_start_ist,
        SUM(CASE WHEN is_night_order THEN 1 ELSE 0 END) AS night_orders,
        SUM(CASE WHEN NOT is_night_order THEN 1 ELSE 0 END) AS day_orders,
        COUNT(*) AS total_orders,
        SUM(CASE WHEN is_night_order THEN variable_cm_inr ELSE 0.0 END) AS night_var_cm,
        SUM(CASE WHEN NOT is_night_order THEN variable_cm_inr ELSE 0.0 END) AS day_var_cm,
        SUM(variable_cm_inr) AS combined_var_cm
    FROM v_order_financials
    WHERE order_date_ist BETWEEN '{LAUNCH_START}' AND '{LAUNCH_END}'
    GROUP BY customer_id, order_week_start_ist
)
SELECT
    s.customer_id,
    s.experiment_group,
    (s.experiment_group = 'free_delivery')::INT AS is_treat,
    s.launch_week,
    s.week_start_ist,
    COALESCE(a.night_orders, 0) AS night_orders,
    (COALESCE(a.night_orders, 0) > 0)::INT AS night_converted,
    COALESCE(a.day_orders, 0) AS day_orders,
    COALESCE(a.night_var_cm, 0.0) AS night_var_cm,
    COALESCE(a.day_var_cm, 0.0) AS day_var_cm,
    COALESCE(a.combined_var_cm, 0.0) AS combined_var_cm
FROM spine AS s
LEFT JOIN weekly_agg AS a
    ON s.customer_id = a.customer_id AND s.week_start_ist = a.week_start_ist
ORDER BY s.customer_id, s.launch_week;
"""

NOVELTY_METRICS: list[tuple[str, str, str]] = [
    ("night_orders", "Night Orders / User", "orders/user"),
    ("night_converted", "Night Conversion Rate", "share"),
    ("day_orders", "Day Orders / User", "orders/user"),
    ("night_var_cm", "Night Variable CM / User", "INR/user"),
    ("day_var_cm", "Day Variable CM / User", "INR/user"),
    ("combined_var_cm", "Combined Variable CM / User", "INR/user"),
]


def load_weekly_panel(project_root: Path | None = None) -> pd.DataFrame:
    paths = PipelinePaths.from_root(project_root)
    con = duckdb.connect(str(paths.processed_dir / DB_FILENAME), read_only=True)
    try:
        _configure_timezone(con, IST_TZ)
        panel_df = con.execute(PANEL_SQL).df()
    finally:
        con.close()
    return panel_df


def _two_prop_ztest(x1: float, n1: int, x0: float, n0: int) -> tuple[float, float, float]:
    p1 = x1 / n1
    p0 = x0 / n0
    diff = p1 - p0
    se_wald = math.sqrt(p1 * (1.0 - p1) / n1 + p0 * (1.0 - p0) / n0)
    p_pool = (x1 + x0) / (n1 + n0)
    se_pool = math.sqrt(p_pool * (1.0 - p_pool) * (1.0 / n1 + 1.0 / n0))
    p_val = float(2.0 * (1.0 - stats.norm.cdf(abs(diff) / se_pool))) if se_pool > 0 else 1.0
    return diff - 1.96 * se_wald, diff + 1.96 * se_wald, p_val


def compute_weekly_effects(panel_df: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for week in sorted(panel_df["launch_week"].unique()):
        sub = panel_df.loc[panel_df["launch_week"] == week]
        week_start = str(sub["week_start_ist"].iloc[0])
        t = sub.loc[sub["is_treat"] == 1]
        c = sub.loc[sub["is_treat"] == 0]
        n_t, n_c = len(t), len(c)

        for col, label, unit in NOVELTY_METRICS:
            vt = t[col].to_numpy(dtype=np.float64)
            vc = c[col].to_numpy(dtype=np.float64)
            mt, mc = float(vt.mean()), float(vc.mean())
            diff = mt - mc
            if col == "night_converted":
                ci_lo, ci_hi, p_val = _two_prop_ztest(float(vt.sum()), n_t, float(vc.sum()), n_c)
            else:
                se = math.sqrt(vt.var(ddof=1) / n_t + vc.var(ddof=1) / n_c)
                ci_lo, ci_hi = diff - 1.96 * se, diff + 1.96 * se
                _, p_val = stats.ttest_ind(vt, vc, equal_var=False)
                p_val = float(p_val)
            rows.append(
                {
                    "launch_week": int(week),
                    "week_start_ist": week_start,
                    "metric": col,
                    "label": label,
                    "unit": unit,
                    "n_free_delivery": n_t,
                    "n_control": n_c,
                    "free_delivery_mean": round(mt, 6),
                    "control_mean": round(mc, 6),
                    "abs_diff": round(diff, 6),
                    "ci95_low": round(ci_lo, 6),
                    "ci95_high": round(ci_hi, 6),
                    "pct_lift": round(diff / mc * 100.0, 4) if mc != 0 else None,
                    "p_value": float(f"{p_val:.4e}"),
                    "significant_95": bool(p_val < 0.05),
                }
            )
    return pd.DataFrame(rows)


def _paired_bootstrap_ci(
    d_t: np.ndarray,
    d_c: np.ndarray,
    n_boot: int = BOOTSTRAP_REPS,
    seed: int = BOOTSTRAP_SEED,
) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    n_t, n_c = len(d_t), len(d_c)
    probs_t = np.full(n_t, 1.0 / n_t, dtype=np.float64)
    probs_c = np.full(n_c, 1.0 / n_c, dtype=np.float64)
    diffs = []
    remaining = n_boot
    while remaining > 0:
        b = min(250, remaining)
        wt = rng.multinomial(n_t, probs_t, size=b).astype(np.float64)
        wc = rng.multinomial(n_c, probs_c, size=b).astype(np.float64)
        diffs.append((wt @ d_t) / n_t - (wc @ d_c) / n_c)
        remaining -= b
    all_diffs = np.concatenate(diffs)
    lo, hi = np.percentile(all_diffs, [2.5, 97.5])
    return float(lo), float(hi)


def run_novelty_tests(
    panel_df: pd.DataFrame,
    n_boot: int = BOOTSTRAP_REPS,
    seed: int = BOOTSTRAP_SEED,
) -> pd.DataFrame:
    """Formal novelty tests: paired W7-8 vs W1-2 DiD + customer-clustered OLS interactions."""
    p = panel_df.copy()
    p["week_c"] = p["launch_week"].astype(float) - 4.5

    rows: list[dict[str, Any]] = []
    for idx, (col, label, unit) in enumerate(NOVELTY_METRICS):
        # 1. Paired customer-level Weeks 1-2 vs Weeks 7-8 (weekly average inside each window)
        early = p.loc[p["launch_week"].isin([1, 2])].groupby(["customer_id", "is_treat"], as_index=False)[col].mean()
        late = p.loc[p["launch_week"].isin([7, 8])].groupby(["customer_id", "is_treat"], as_index=False)[col].mean()
        paired = early.merge(late, on=["customer_id", "is_treat"], suffixes=("_early", "_late"))
        paired["delta_late_minus_early"] = paired[f"{col}_late"] - paired[f"{col}_early"]

        pt = paired.loc[paired["is_treat"] == 1]
        pc = paired.loc[paired["is_treat"] == 0]
        early_itt = float(pt[f"{col}_early"].mean() - pc[f"{col}_early"].mean())
        late_itt = float(pt[f"{col}_late"].mean() - pc[f"{col}_late"].mean())
        did = float(pt["delta_late_minus_early"].mean() - pc["delta_late_minus_early"].mean())
        _, paired_p = stats.ttest_ind(
            pt["delta_late_minus_early"].to_numpy(dtype=np.float64),
            pc["delta_late_minus_early"].to_numpy(dtype=np.float64),
            equal_var=False,
        )
        boot_lo, boot_hi = _paired_bootstrap_ci(
            pt["delta_late_minus_early"].to_numpy(dtype=np.float64),
            pc["delta_late_minus_early"].to_numpy(dtype=np.float64),
            n_boot=n_boot,
            seed=seed + idx,
        )

        # 2. Customer-clustered OLS linear treatment x week slope
        m_lin = smf.ols(f"{col} ~ is_treat * week_c", data=p).fit(
            cov_type="cluster", cov_kwds={"groups": p["customer_id"]}
        )
        slope = float(m_lin.params["is_treat:week_c"])
        slope_se = float(m_lin.bse["is_treat:week_c"])
        slope_p = float(m_lin.pvalues["is_treat:week_c"])

        # 3. Customer-clustered omnibus Wald test for all 7 treat x week interactions
        m_cat = smf.ols(f"{col} ~ is_treat * C(launch_week)", data=p).fit(
            cov_type="cluster", cov_kwds={"groups": p["customer_id"]}
        )
        inter_terms = [name for name in m_cat.params.index if name.startswith("is_treat:C(launch_week)")]
        r_mat = np.zeros((len(inter_terms), len(m_cat.params)))
        for r_i, term in enumerate(inter_terms):
            r_mat[r_i, list(m_cat.params.index).index(term)] = 1.0
        wald = m_cat.wald_test(r_mat, scalar=True)
        wald_stat = float(wald.statistic)
        wald_p = float(wald.pvalue)

        # Evidence label (never assume novelty without formal significance!)
        if paired_p < 0.05 and slope_p < 0.05:
            evidence = "Significant time variation (both paired & slope)"
        elif wald_p < 0.05 or paired_p < 0.05 or slope_p < 0.05:
            evidence = "Mixed / partial evidence (inspect test & sign)"
        else:
            evidence = "No significant novelty / decay detected"

        rows.append(
            {
                "metric": col,
                "label": label,
                "unit": unit,
                "early_w1_w2_itt": round(early_itt, 6),
                "late_w7_w8_itt": round(late_itt, 6),
                "did_late_minus_early": round(did, 6),
                "did_boot95_low": round(boot_lo, 6),
                "did_boot95_high": round(boot_hi, 6),
                "did_welch_p_value": round(float(paired_p), 4),
                "linear_slope_per_week": round(slope, 6),
                "linear_slope_se_cluster": round(slope_se, 6),
                "linear_slope_p_value": round(slope_p, 4),
                "omnibus_wald_chi2_7df": round(wald_stat, 4),
                "omnibus_wald_p_value": round(wald_p, 4),
                "bootstrap_reps": n_boot,
                "evidence_summary": evidence,
            }
        )
    return pd.DataFrame(rows)


def _plot_weekly_effects(weekly_df: pd.DataFrame, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig = make_subplots(
        rows=2,
        cols=3,
        subplot_titles=[label for _, label, _ in NOVELTY_METRICS],
        vertical_spacing=0.16,
        horizontal_spacing=0.07,
    )
    for i, (col, label, unit) in enumerate(NOVELTY_METRICS):
        row = i // 3 + 1
        col_idx = i % 3 + 1
        sub = weekly_df.loc[weekly_df["metric"] == col].sort_values("launch_week")
        fig.add_trace(
            go.Scatter(
                x=sub["launch_week"],
                y=sub["abs_diff"],
                mode="lines+markers",
                name=label,
                line=dict(color="#1f77b4", width=2),
                marker=dict(size=7),
                error_y=dict(
                    type="data",
                    symmetric=False,
                    array=(sub["ci95_high"] - sub["abs_diff"]).tolist(),
                    arrayminus=(sub["abs_diff"] - sub["ci95_low"]).tolist(),
                ),
                showlegend=False,
            ),
            row=row,
            col=col_idx,
        )
        fig.add_hline(y=0, line_dash="dash", line_color="black", row=row, col=col_idx)
        fig.update_xaxes(title_text="Launch Week", dtick=1, row=row, col=col_idx)
        fig.update_yaxes(title_text=f"ITT ({unit})", row=row, col=col_idx)

    fig.update_layout(
        title="Weekly ITT Effects: Free Delivery vs Control (42,000 Users × 8 Weeks, 95% CIs)",
        height=720,
        width=1180,
    )
    fig.write_html(out_path, include_plotlyjs="cdn")


def run_novelty_pipeline(
    project_root: Path | None = None,
    n_boot: int = BOOTSTRAP_REPS,
    seed: int = BOOTSTRAP_SEED,
) -> dict[str, Any]:
    paths = PipelinePaths.from_root(project_root)
    panel_df = load_weekly_panel(paths.project_root)
    weekly_df = compute_weekly_effects(panel_df)
    novelty_df = run_novelty_tests(panel_df, n_boot=n_boot, seed=seed)

    weekly_df.to_csv(paths.reports_dir / "weekly_treatment_effects.csv", index=False)
    novelty_df.to_csv(paths.reports_dir / "novelty_effect_test.csv", index=False)
    _plot_weekly_effects(weekly_df, paths.reports_dir / "figures" / "weekly_experiment_effects.html")

    return {"panel_df": panel_df, "weekly_df": weekly_df, "novelty_df": novelty_df}


if __name__ == "__main__":
    out = run_novelty_pipeline()
    print("Panel shape:", out["panel_df"].shape)
    print("\n=== NOVELTY TESTS ===")
    print(out["novelty_df"].to_string(index=False))
