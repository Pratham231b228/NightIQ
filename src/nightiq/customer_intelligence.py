"""Customer intelligence: fixed-landmark habit cohort & randomized daytime spillover.

Distinguishes strictly between:
1. CAUSAL ITT Daytime Spillover: evaluates ALL 42,000 randomized customers
   (zero post-treatment conditioning) for halo vs cannibalization on day orders/CM.
2. OBSERVATIONAL Fixed-Landmark Cohort: conditions on customers who placed >=1
   delivered night order in Launch Weeks 1-2 (2026-09-28..2026-10-11) and tracks
   their retention and order frequency in Weeks 3-8. Because conditioning on W1-2
   purchase selects post-treatment behavior, baseline differences are explicitly
   reported and retention comparisons are labeled NON-CAUSAL / OBSERVATIONAL.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
from scipy import stats

from nightiq.data_cleaning import IST_TZ, PipelinePaths
from nightiq.database import DB_FILENAME, _configure_timezone
from nightiq.financials import LAUNCH_END, LAUNCH_START
from nightiq.novelty_analysis import load_weekly_panel


def _wilson_ci(k: float, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1.0 + z ** 2 / n
    center = (p + z ** 2 / (2.0 * n)) / denom
    half = z * math.sqrt((p * (1.0 - p) + z ** 2 / (4.0 * n)) / n) / denom
    return max(0.0, center - half), min(1.0, center + half)


def run_customer_intelligence(project_root: Path | None = None) -> dict[str, Any]:
    paths = PipelinePaths.from_root(project_root)
    panel = load_weekly_panel(paths.project_root)

    # 1. Fixed-landmark cohort: >=1 delivered night order in Weeks 1-2
    w12 = (
        panel.loc[panel["launch_week"].isin([1, 2])]
        .groupby(["customer_id", "experiment_group", "is_treat"], as_index=False)["night_orders"]
        .sum()
    )
    cohort_ids = w12.loc[w12["night_orders"] >= 1, ["customer_id", "experiment_group", "is_treat"]].copy()
    cohort_panel = panel.loc[panel["launch_week"] >= 3].merge(
        cohort_ids[["customer_id"]], on="customer_id", how="inner"
    )

    cohort_rows: list[dict[str, Any]] = []
    for wk in range(3, 9):
        sub_wk = cohort_panel.loc[cohort_panel["launch_week"] == wk]
        wk_start = str(sub_wk["week_start_ist"].iloc[0])
        for grp in ("free_delivery", "control"):
            g = sub_wk.loc[sub_wk["experiment_group"] == grp]
            n = len(g)
            n_ret = int((g["night_orders"] >= 1).sum())
            d_ret = int((g["day_orders"] >= 1).sum())
            n_lo, n_hi = _wilson_ci(n_ret, n)
            d_lo, d_hi = _wilson_ci(d_ret, n)
            no_mean = float(g["night_orders"].mean())
            no_se = float(g["night_orders"].std(ddof=1) / math.sqrt(n)) if n > 1 else 0.0
            do_mean = float(g["day_orders"].mean())
            do_se = float(g["day_orders"].std(ddof=1) / math.sqrt(n)) if n > 1 else 0.0
            cohort_rows.append(
                {
                    "launch_week": wk,
                    "week_start_ist": wk_start,
                    "experiment_group": grp,
                    "cohort_size": n,
                    "night_retained_users": n_ret,
                    "night_retention_pct": round(100.0 * n_ret / n, 2),
                    "night_retention_ci95_low": round(100.0 * n_lo, 2),
                    "night_retention_ci95_high": round(100.0 * n_hi, 2),
                    "day_active_pct": round(100.0 * d_ret / n, 2),
                    "day_active_ci95_low": round(100.0 * d_lo, 2),
                    "day_active_ci95_high": round(100.0 * d_hi, 2),
                    "mean_night_orders": round(no_mean, 4),
                    "mean_night_orders_ci95_low": round(no_mean - 1.96 * no_se, 4),
                    "mean_night_orders_ci95_high": round(no_mean + 1.96 * no_se, 4),
                    "mean_day_orders": round(do_mean, 4),
                    "mean_day_orders_ci95_low": round(do_mean - 1.96 * do_se, 4),
                    "mean_day_orders_ci95_high": round(do_mean + 1.96 * do_se, 4),
                    "causal_status": "OBSERVATIONAL_POST_TREATMENT_CONDITIONED",
                }
            )
    cohort_df = pd.DataFrame(cohort_rows)

    # 2. Baseline pre-experiment differences inside the W1-2 landmark cohort + repeat cross-shop profile
    con = duckdb.connect(str(paths.processed_dir / DB_FILENAME), read_only=True)
    try:
        _configure_timezone(con, IST_TZ)
        pre_df = con.execute(
            f"""
            WITH pre AS (
                SELECT
                    customer_id,
                    COUNT(*) AS pre_orders,
                    SUM(gmv) AS pre_gmv,
                    SUM(0.22 * (gmv - discount) + delivery_fee - rider_cost_per_order - 7.0) AS pre_var_cm
                FROM v_delivered_orders
                WHERE order_date_ist < '{LAUNCH_START}'
                GROUP BY customer_id
            )
            SELECT
                e.customer_id,
                e.experiment_group,
                c.city,
                DATEDIFF('day', CAST(c.signup_date AS DATE), DATE '{LAUNCH_START}') AS tenure_days,
                COALESCE(p.pre_orders, 0) AS pre_orders,
                COALESCE(p.pre_gmv, 0.0) AS pre_gmv,
                COALESCE(p.pre_var_cm, 0.0) AS pre_var_cm
            FROM experiment_assignment AS e
            LEFT JOIN customers AS c ON e.customer_id = c.customer_id
            LEFT JOIN pre AS p ON e.customer_id = p.customer_id;
            """
        ).df()

        # Observational repeat & daytime cross-shop profile (since launch)
        repeat_profile_df = con.execute(
            f"""
            WITH cust_post AS (
                SELECT
                    customer_id,
                    SUM(CASE WHEN is_night_order THEN 1 ELSE 0 END) AS night_orders,
                    SUM(CASE WHEN NOT is_night_order THEN 1 ELSE 0 END) AS day_orders,
                    SUM(gmv) AS total_gmv,
                    SUM(variable_cm_inr) AS total_var_cm
                FROM v_order_financials
                WHERE order_date_ist BETWEEN '{LAUNCH_START}' AND '{LAUNCH_END}'
                GROUP BY customer_id
            )
            SELECT
                CASE
                    WHEN COALESCE(cp.night_orders, 0) = 0 THEN '0_No_night_orders'
                    WHEN cp.night_orders = 1 THEN '1_One_night_order'
                    WHEN cp.night_orders BETWEEN 2 AND 3 THEN '2_Two_to_three_night'
                    ELSE '3_Four_plus_night'
                END AS night_frequency_tier,
                COUNT(*) AS customers,
                ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_of_all_42k,
                ROUND(AVG(COALESCE(cp.night_orders, 0)), 2) AS avg_night_orders,
                ROUND(AVG(COALESCE(cp.day_orders, 0)), 2) AS avg_day_orders,
                ROUND(100.0 * AVG(CASE WHEN COALESCE(cp.day_orders, 0) > 0 THEN 1.0 ELSE 0.0 END), 2) AS pct_also_day_buyer,
                ROUND(AVG(COALESCE(cp.total_gmv, 0.0)), 2) AS avg_combined_gmv_inr,
                ROUND(AVG(COALESCE(cp.total_var_cm, 0.0)), 2) AS avg_combined_var_cm_inr
            FROM experiment_assignment AS e
            LEFT JOIN cust_post AS cp ON e.customer_id = cp.customer_id
            GROUP BY 1
            ORDER BY 1;
            """
        ).df()
    finally:
        con.close()

    lm_pre = cohort_ids[["customer_id"]].merge(pre_df, on="customer_id", how="inner")
    lm_t = lm_pre.loc[lm_pre["experiment_group"] == "free_delivery"]
    lm_c = lm_pre.loc[lm_pre["experiment_group"] == "control"]
    baseline_rows = []
    for col, label in [
        ("pre_orders", "Pre-experiment delivered orders/user"),
        ("pre_gmv", "Pre-experiment GMV/user (INR)"),
        ("pre_var_cm", "Pre-experiment variable CM/user (INR)"),
        ("tenure_days", "Customer tenure at launch (days)"),
    ]:
        vt = lm_t[col].to_numpy(dtype=np.float64)
        vc = lm_c[col].to_numpy(dtype=np.float64)
        mt, mc = float(vt.mean()), float(vc.mean())
        sd = math.sqrt((vt.var(ddof=1) + vc.var(ddof=1)) / 2.0)
        smd = (mt - mc) / sd if sd > 0 else 0.0
        _, p_val = stats.ttest_ind(vt, vc, equal_var=False)
        baseline_rows.append(
            {
                "metric": col,
                "label": label,
                "n_free_delivery": len(vt),
                "n_control": len(vc),
                "free_delivery_mean": round(mt, 4),
                "control_mean": round(mc, 4),
                "diff": round(mt - mc, 4),
                "smd": round(smd, 4),
                "p_value": round(float(p_val), 4),
                "note": "Post-treatment selection check on W1-2 night buyers",
            }
        )
    landmark_baseline_df = pd.DataFrame(baseline_rows)

    # 3. Randomized Daytime Spillover (PURE CAUSAL ITT across all 42,000 assigned users)
    spill_rows: list[dict[str, Any]] = []
    for win_label, weeks in [
        ("Full 8 Weeks (W1-W8)", list(range(1, 9))),
        ("Early Launch (W1-W2)", [1, 2]),
        ("Late Launch (W7-W8)", [7, 8]),
    ]:
        agg = (
            panel.loc[panel["launch_week"].isin(weeks)]
            .groupby(["customer_id", "experiment_group"], as_index=False)
            .agg(day_orders=("day_orders", "sum"), day_var_cm=("day_var_cm", "sum"))
        )
        agg["day_converted"] = (agg["day_orders"] > 0).astype(float)
        t_df = agg.loc[agg["experiment_group"] == "free_delivery"]
        c_df = agg.loc[agg["experiment_group"] == "control"]
        for col, mlabel, unit in [
            ("day_orders", "Day orders / assigned user", "orders/user"),
            ("day_converted", "Day conversion rate", "share"),
            ("day_var_cm", "Day variable CM / assigned user", "INR/user"),
        ]:
            vt = t_df[col].to_numpy(dtype=np.float64)
            vc = c_df[col].to_numpy(dtype=np.float64)
            mt, mc = float(vt.mean()), float(vc.mean())
            diff = mt - mc
            se = math.sqrt(vt.var(ddof=1) / len(vt) + vc.var(ddof=1) / len(vc))
            _, p_val = stats.ttest_ind(vt, vc, equal_var=False)
            spill_rows.append(
                {
                    "window": win_label,
                    "metric": col,
                    "label": mlabel,
                    "unit": unit,
                    "n_free_delivery": len(vt),
                    "n_control": len(vc),
                    "free_delivery_mean": round(mt, 4),
                    "control_mean": round(mc, 4),
                    "abs_diff": round(diff, 4),
                    "ci95_low": round(diff - 1.96 * se, 4),
                    "ci95_high": round(diff + 1.96 * se, 4),
                    "pct_lift": round(diff / mc * 100.0, 2) if mc != 0 else None,
                    "p_value": round(float(p_val), 4),
                    "significant_95": bool(p_val < 0.05),
                    "causal_status": "CAUSAL_ITT_ALL_42000",
                }
            )
    spillover_df = pd.DataFrame(spill_rows)

    cohort_df.to_csv(paths.reports_dir / "customer_landmark_cohort.csv", index=False)
    landmark_baseline_df.to_csv(paths.reports_dir / "customer_landmark_baseline.csv", index=False)
    spillover_df.to_csv(paths.reports_dir / "daytime_spillover_itt.csv", index=False)
    repeat_profile_df.to_csv(paths.reports_dir / "customer_repeat_profile.csv", index=False)

    return {
        "cohort_df": cohort_df,
        "landmark_baseline_df": landmark_baseline_df,
        "spillover_df": spillover_df,
        "repeat_profile_df": repeat_profile_df,
        "landmark_sizes": {
            "total": int(len(cohort_ids)),
            "free_delivery": int((cohort_ids["experiment_group"] == "free_delivery").sum()),
            "control": int((cohort_ids["experiment_group"] == "control").sum()),
        },
    }


if __name__ == "__main__":
    out = run_customer_intelligence()
    print("Landmark cohort sizes (W1-2 night buyers):", out["landmark_sizes"])
    print("\n=== LANDMARK BASELINE DIFFERENCES (SELECTION CHECK) ===")
    print(out["landmark_baseline_df"].to_string(index=False))
    print("\n=== LANDMARK COHORT RETENTION (W3-W8, OBSERVATIONAL) ===")
    print(out["cohort_df"][["launch_week", "experiment_group", "cohort_size", "night_retention_pct", "day_active_pct", "mean_night_orders"]].to_string(index=False))
    print("\n=== RANDOMIZED DAYTIME SPILLOVER (CAUSAL ITT, ALL 42,000) ===")
    print(out["spillover_df"].to_string(index=False))
    print("\n=== REPEAT & DAYTIME CROSS-SHOP PROFILE (OBSERVATIONAL) ===")
    print(out["repeat_profile_df"].to_string(index=False))
