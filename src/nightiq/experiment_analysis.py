"""Rigorous A/B experiment analysis for NightIQ (Day 3 — Session 1).

Uses ALL 42,000 randomized customers (LEFT JOIN from experiment_assignment to
retain zero-order customers and avoid survivorship bias). Performs:
- 50/50 Sample Ratio Mismatch (SRM) test, assignment integrity, fee compliance
- Pre-experiment baseline balance (activity, GMV, signup recency, city)
- Intent-to-Treat (ITT) effects on conversion, order frequency, AOV, and CM/user
- Primary economic outcome: combined (day + night) variable CM per assigned user
- Customer-level inference with 5,000 reproducible, memory-efficient multinomial
  bootstrap iterations (including ratio-of-sums bootstrap for AOV & CM/order)
- City-level heterogeneity, refund-posting sensitivity, and SUTVA limitations
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from scipy import stats

from nightiq.data_cleaning import IST_TZ, PipelinePaths
from nightiq.database import DB_FILENAME, _configure_timezone
from nightiq.financials import LAUNCH_END, LAUNCH_START

BOOTSTRAP_REPS = 5_000
BOOTSTRAP_SEED = 42
ALPHA = 0.05

EXPERIMENT_SQL = f"""
-- Reproducible customer-level RCT dataset (42,000 rows, LEFT JOIN from assignment table)
-- Fixed night-store costs (Rs 20,60,800) are intentionally kept SEPARATE from customer-level variable CM.
WITH pre_exp AS (
    SELECT
        customer_id,
        COUNT(*) AS pre_delivered_orders,
        SUM(gmv) AS pre_gmv,
        SUM(discount) AS pre_discount,
        SUM(0.22 * (gmv - discount) + delivery_fee - rider_cost_per_order - 7.0) AS pre_var_cm
    FROM v_delivered_orders
    WHERE order_date_ist < '{LAUNCH_START}'
    GROUP BY customer_id
),
post_exp AS (
    SELECT
        customer_id,
        SUM(CASE WHEN is_night_order THEN 1 ELSE 0 END) AS night_orders,
        SUM(CASE WHEN NOT is_night_order THEN 1 ELSE 0 END) AS day_orders,
        COUNT(*) AS total_orders,
        SUM(CASE WHEN is_night_order THEN gmv ELSE 0.0 END) AS night_gmv,
        SUM(CASE WHEN NOT is_night_order THEN gmv ELSE 0.0 END) AS day_gmv,
        SUM(gmv) AS total_gmv,
        SUM(CASE WHEN is_night_order THEN net_revenue_inr ELSE 0.0 END) AS night_net_rev,
        SUM(CASE WHEN NOT is_night_order THEN net_revenue_inr ELSE 0.0 END) AS day_net_rev,
        SUM(net_revenue_inr) AS total_net_rev,
        SUM(CASE WHEN is_night_order THEN variable_cm_inr ELSE 0.0 END) AS night_var_cm,
        SUM(CASE WHEN NOT is_night_order THEN variable_cm_inr ELSE 0.0 END) AS day_var_cm,
        SUM(variable_cm_inr) AS combined_var_cm,
        SUM(CASE WHEN is_night_order THEN discount ELSE 0.0 END) AS night_discount,
        SUM(CASE WHEN is_night_order THEN delivery_fee ELSE 0.0 END) AS night_delivery_fee
    FROM v_order_financials
    GROUP BY customer_id
),
post_refunds AS (
    SELECT
        customer_id,
        COUNT(*) AS refund_postings,
        SUM(CASE WHEN is_night_order THEN 1 ELSE 0 END) AS night_refund_postings,
        SUM(ABS(gmv)) AS refunded_gmv,
        SUM(CASE WHEN is_night_order THEN ABS(gmv) ELSE 0.0 END) AS night_refunded_gmv
    FROM v_refund_transactions
    WHERE order_date_ist >= '{LAUNCH_START}'
    GROUP BY customer_id
)
SELECT
    e.customer_id,
    e.experiment_group,
    e.assigned_at,
    c.city,
    c.signup_date,
    DATEDIFF('day', CAST(c.signup_date AS DATE), DATE '{LAUNCH_START}') AS tenure_days_at_launch,
    COALESCE(pre.pre_delivered_orders, 0) AS pre_delivered_orders,
    (COALESCE(pre.pre_delivered_orders, 0) > 0)::INT AS pre_converted,
    COALESCE(pre.pre_gmv, 0.0) AS pre_gmv,
    COALESCE(pre.pre_discount, 0.0) AS pre_discount,
    COALESCE(pre.pre_var_cm, 0.0) AS pre_var_cm,
    COALESCE(post.night_orders, 0) AS night_orders,
    COALESCE(post.day_orders, 0) AS day_orders,
    COALESCE(post.total_orders, 0) AS total_orders,
    (COALESCE(post.night_orders, 0) > 0)::INT AS night_converted,
    (COALESCE(post.day_orders, 0) > 0)::INT AS day_converted,
    (COALESCE(post.total_orders, 0) > 0)::INT AS total_converted,
    COALESCE(post.night_gmv, 0.0) AS night_gmv,
    COALESCE(post.day_gmv, 0.0) AS day_gmv,
    COALESCE(post.total_gmv, 0.0) AS total_gmv,
    COALESCE(post.night_net_rev, 0.0) AS night_net_rev,
    COALESCE(post.day_net_rev, 0.0) AS day_net_rev,
    COALESCE(post.total_net_rev, 0.0) AS total_net_rev,
    COALESCE(post.night_var_cm, 0.0) AS night_var_cm,
    COALESCE(post.day_var_cm, 0.0) AS day_var_cm,
    COALESCE(post.combined_var_cm, 0.0) AS combined_var_cm,
    COALESCE(post.night_discount, 0.0) AS night_discount,
    COALESCE(post.night_delivery_fee, 0.0) AS night_delivery_fee,
    COALESCE(rf.refund_postings, 0) AS refund_postings,
    COALESCE(rf.night_refund_postings, 0) AS night_refund_postings,
    COALESCE(rf.refunded_gmv, 0.0) AS refunded_gmv,
    COALESCE(rf.night_refunded_gmv, 0.0) AS night_refunded_gmv
FROM experiment_assignment AS e
LEFT JOIN customers AS c ON e.customer_id = c.customer_id
LEFT JOIN pre_exp AS pre ON e.customer_id = pre.customer_id
LEFT JOIN post_exp AS post ON e.customer_id = post.customer_id
LEFT JOIN post_refunds AS rf ON e.customer_id = rf.customer_id
ORDER BY e.customer_id;
"""


def _bootstrap_weights(n: int, reps: int, rng: np.random.Generator, batch_size: int = 250) -> list[np.ndarray]:
    """Generate memory-efficient multinomial weight batches (sum per rep = n)."""
    batches: list[np.ndarray] = []
    remaining = reps
    probs = np.full(n, 1.0 / n, dtype=np.float64)
    while remaining > 0:
        b = min(batch_size, remaining)
        batches.append(rng.multinomial(n, probs, size=b).astype(np.float64))
        remaining -= b
    return batches


def _two_proportion_ztest(x1: float, n1: int, x0: float, n0: int) -> float:
    p_pool = (x1 + x0) / (n1 + n0)
    se = math.sqrt(p_pool * (1.0 - p_pool) * (1.0 / n1 + 1.0 / n0))
    if se == 0.0:
        return 1.0
    z = (x1 / n1 - x0 / n0) / se
    return float(2.0 * (1.0 - stats.norm.cdf(abs(z))))


def _bootstrap_diff_mean(
    y_t: np.ndarray,
    y_c: np.ndarray,
    w_t_batches: list[np.ndarray],
    w_c_batches: list[np.ndarray],
) -> tuple[float, float, float, float]:
    """Compute percentile 95% CI for diff-in-means and relative % lift using shared weights."""
    n_t = float(len(y_t))
    n_c = float(len(y_c))
    diffs = np.concatenate([(wt @ y_t) / n_t - (wc @ y_c) / n_c for wt, wc in zip(w_t_batches, w_c_batches)])
    ci_low, ci_high = np.percentile(diffs, [2.5, 97.5])
    mu_t = np.concatenate([(wt @ y_t) / n_t for wt in w_t_batches])
    mu_c = np.concatenate([(wc @ y_c) / n_c for wc in w_c_batches])
    with np.errstate(divide="ignore", invalid="ignore"):
        lifts = np.where(mu_c != 0, (mu_t - mu_c) / np.abs(mu_c) * 100.0, np.nan)
    lift_low, lift_high = np.nanpercentile(lifts, [2.5, 97.5])
    return float(ci_low), float(ci_high), float(lift_low), float(lift_high)


def _bootstrap_diff_ratio(
    num_t: np.ndarray,
    den_t: np.ndarray,
    num_c: np.ndarray,
    den_c: np.ndarray,
    w_t_batches: list[np.ndarray],
    w_c_batches: list[np.ndarray],
) -> tuple[float, float, float, float, float]:
    """Ratio-of-sums bootstrap: SUM(num) / SUM(den) at customer cluster level."""
    rt_list, rc_list = [], []
    for wt, wc in zip(w_t_batches, w_c_batches):
        rt_list.append((wt @ num_t) / (wt @ den_t))
        rc_list.append((wc @ num_c) / (wc @ den_c))
    rt = np.concatenate(rt_list)
    rc = np.concatenate(rc_list)
    diffs = rt - rc
    ci_low, ci_high = np.percentile(diffs, [2.5, 97.5])
    with np.errstate(divide="ignore", invalid="ignore"):
        lifts = np.where(rc != 0, (rt - rc) / np.abs(rc) * 100.0, np.nan)
    lift_low, lift_high = np.nanpercentile(lifts, [2.5, 97.5])
    # Two-sided bootstrap p-value centered at observed null
    p_boot = float(min(1.0, 2.0 * min(np.mean(diffs <= 0.0), np.mean(diffs >= 0.0))))
    return float(ci_low), float(ci_high), float(lift_low), float(lift_high), p_boot


def load_experiment_customer_frame(project_root: Path | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    paths = PipelinePaths.from_root(project_root)
    db_path = paths.processed_dir / DB_FILENAME
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        _configure_timezone(con, IST_TZ)
        cust_df = con.execute(EXPERIMENT_SQL).df()

        # Fee compliance check across delivered + cancelled night orders since launch
        compliance_df = con.execute(
            f"""
            SELECT
                status,
                experiment_group,
                delivery_fee,
                COUNT(*) AS orders
            FROM v_orders_enriched
            WHERE order_date_ist BETWEEN '{LAUNCH_START}' AND '{LAUNCH_END}'
              AND is_night_order = TRUE
              AND status IN ('DELIVERED', 'CANCELLED')
            GROUP BY 1, 2, 3
            ORDER BY 1, 2, 3;
            """
        ).df()
    finally:
        con.close()
    return cust_df, compliance_df


def run_randomization_checks(cust_df: pd.DataFrame, compliance_df: pd.DataFrame) -> pd.DataFrame:
    n_total = len(cust_df)
    n_uniq = cust_df["customer_id"].nunique()
    n_treat = int((cust_df["experiment_group"] == "free_delivery").sum())
    n_ctrl = int((cust_df["experiment_group"] == "control").sum())
    n_assign_dates = int(cust_df["assigned_at"].nunique())
    n_zero_post = int((cust_df["total_orders"] == 0).sum())
    n_zero_night = int((cust_df["night_orders"] == 0).sum())

    # 50/50 Sample Ratio Mismatch (chi-square goodness-of-fit)
    srm_stat, srm_p = stats.chisquare([n_treat, n_ctrl], f_exp=[n_total / 2.0, n_total / 2.0])
    binom_res = stats.binomtest(n_treat, n_total, p=0.5)

    # Fee compliance on delivered night orders
    deliv_comp = compliance_df.loc[compliance_df["status"] == "DELIVERED"]
    deliv_violations = int(
        deliv_comp.loc[
            ((deliv_comp["experiment_group"] == "free_delivery") & (deliv_comp["delivery_fee"] != 0.0))
            | ((deliv_comp["experiment_group"] == "control") & (deliv_comp["delivery_fee"] != 25.0)),
            "orders",
        ].sum()
    )
    deliv_total = int(deliv_comp["orders"].sum())

    canc_comp = compliance_df.loc[compliance_df["status"] == "CANCELLED"]
    canc_violations = int(
        canc_comp.loc[
            ((canc_comp["experiment_group"] == "free_delivery") & (canc_comp["delivery_fee"] != 0.0))
            | ((canc_comp["experiment_group"] == "control") & (canc_comp["delivery_fee"] != 25.0)),
            "orders",
        ].sum()
    )
    canc_total = int(canc_comp["orders"].sum())

    # City randomization chi-square independence test
    city_ct = pd.crosstab(cust_df["city"], cust_df["experiment_group"])
    city_chi2, city_p, city_dof, _ = stats.chi2_contingency(city_ct)

    rows = [
        {
            "check_name": "assignment_integrity_unique_customers",
            "free_delivery": n_treat,
            "control": n_ctrl,
            "statistic": float(n_uniq),
            "p_value": None,
            "passed": bool(n_total == 42_000 and n_uniq == 42_000 and n_assign_dates == 1),
            "detail": f"total={n_total}, unique={n_uniq}, distinct_assigned_at={n_assign_dates}, zero_post_orders={n_zero_post}, zero_night_orders={n_zero_night}",
        },
        {
            "check_name": "srm_50_50_chisquare",
            "free_delivery": n_treat,
            "control": n_ctrl,
            "statistic": round(float(srm_stat), 4),
            "p_value": round(float(srm_p), 4),
            "passed": bool(srm_p >= 0.01),
            "detail": f"share_free_delivery={n_treat / n_total:.4%}, binom_p={binom_res.pvalue:.4f}",
        },
        {
            "check_name": "city_assignment_independence_chisquare",
            "free_delivery": n_treat,
            "control": n_ctrl,
            "statistic": round(float(city_chi2), 4),
            "p_value": round(float(city_p), 4),
            "passed": bool(city_p >= 0.01),
            "detail": f"dof={city_dof}; no imbalance across 4 cities at alpha=0.01",
        },
        {
            "check_name": "fee_compliance_delivered_night_orders",
            "free_delivery": int(deliv_comp.loc[deliv_comp["experiment_group"] == "free_delivery", "orders"].sum()),
            "control": int(deliv_comp.loc[deliv_comp["experiment_group"] == "control", "orders"].sum()),
            "statistic": float(deliv_violations),
            "p_value": None,
            "passed": bool(deliv_violations == 0),
            "detail": f"violations={deliv_violations}/{deliv_total} (free_delivery=Rs0, control=Rs25)",
        },
        {
            "check_name": "fee_compliance_cancelled_night_orders",
            "free_delivery": int(canc_comp.loc[canc_comp["experiment_group"] == "free_delivery", "orders"].sum()),
            "control": int(canc_comp.loc[canc_comp["experiment_group"] == "control", "orders"].sum()),
            "statistic": float(canc_violations),
            "p_value": None,
            "passed": bool(canc_violations == 0),
            "detail": f"violations={canc_violations}/{canc_total}",
        },
    ]
    return pd.DataFrame(rows)


def run_baseline_balance(cust_df: pd.DataFrame) -> pd.DataFrame:
    t = cust_df.loc[cust_df["experiment_group"] == "free_delivery"]
    c = cust_df.loc[cust_df["experiment_group"] == "control"]

    rows: list[dict[str, Any]] = []
    continuous_metrics = [
        ("pre_delivered_orders", "Pre-experiment delivered orders/user"),
        ("pre_converted", "Pre-experiment any-order rate"),
        ("pre_gmv", "Pre-experiment GMV/user (INR)"),
        ("pre_discount", "Pre-experiment discount/user (INR)"),
        ("pre_var_cm", "Pre-experiment variable CM/user (INR)"),
        ("tenure_days_at_launch", "Customer tenure at launch (days)"),
    ]
    for col, label in continuous_metrics:
        vt = t[col].to_numpy(dtype=np.float64)
        vc = c[col].to_numpy(dtype=np.float64)
        mt, mc = float(vt.mean()), float(vc.mean())
        st, sc = float(vt.std(ddof=1)), float(vc.std(ddof=1))
        pooled_sd = math.sqrt((st ** 2 + sc ** 2) / 2.0)
        smd = (mt - mc) / pooled_sd if pooled_sd > 0 else 0.0
        t_stat, p_val = stats.ttest_ind(vt, vc, equal_var=False)
        rows.append(
            {
                "feature": col,
                "label": label,
                "free_delivery_mean": round(mt, 4),
                "control_mean": round(mc, 4),
                "diff": round(mt - mc, 4),
                "smd": round(smd, 4),
                "test_type": "Welch t-test",
                "statistic": round(float(t_stat), 4),
                "p_value": round(float(p_val), 4),
                "balanced_smd_lt_0_05": bool(abs(smd) < 0.05),
            }
        )

    # City share balance (binary indicators)
    for city in sorted(cust_df["city"].unique()):
        vt = (t["city"] == city).to_numpy(dtype=np.float64)
        vc = (c["city"] == city).to_numpy(dtype=np.float64)
        mt, mc = float(vt.mean()), float(vc.mean())
        st, sc = float(vt.std(ddof=1)), float(vc.std(ddof=1))
        pooled_sd = math.sqrt((st ** 2 + sc ** 2) / 2.0)
        smd = (mt - mc) / pooled_sd if pooled_sd > 0 else 0.0
        p_val = _two_proportion_ztest(float(vt.sum()), len(vt), float(vc.sum()), len(vc))
        rows.append(
            {
                "feature": f"city_{city.lower()}",
                "label": f"City share: {city}",
                "free_delivery_mean": round(mt, 4),
                "control_mean": round(mc, 4),
                "diff": round(mt - mc, 4),
                "smd": round(smd, 4),
                "test_type": "Two-prop z-test",
                "statistic": round(float((mt - mc) / math.sqrt((mt * (1 - mt) / len(vt)) + (mc * (1 - mc) / len(vc)))), 4),
                "p_value": round(p_val, 4),
                "balanced_smd_lt_0_05": bool(abs(smd) < 0.05),
            }
        )
    return pd.DataFrame(rows)


def run_experiment_effects(
    cust_df: pd.DataFrame,
    n_boot: int = BOOTSTRAP_REPS,
    seed: int = BOOTSTRAP_SEED,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    t = cust_df.loc[cust_df["experiment_group"] == "free_delivery"].reset_index(drop=True)
    c = cust_df.loc[cust_df["experiment_group"] == "control"].reset_index(drop=True)
    n_t, n_c = len(t), len(c)

    rng = np.random.default_rng(seed)
    w_t_batches = _bootstrap_weights(n_t, n_boot, rng, batch_size=250)
    w_c_batches = _bootstrap_weights(n_c, n_boot, rng, batch_size=250)

    effects: list[dict[str, Any]] = []

    def add_mean_metric(
        metric: str,
        category: str,
        is_primary: bool,
        col: str,
        test_kind: str = "welch",
        unit: str = "",
    ) -> None:
        yt = t[col].to_numpy(dtype=np.float64)
        yc = c[col].to_numpy(dtype=np.float64)
        mt, mc = float(yt.mean()), float(yc.mean())
        diff = mt - mc
        pct_lift = (diff / mc * 100.0) if mc != 0 else float("nan")
        ci_lo, ci_hi, lift_lo, lift_hi = _bootstrap_diff_mean(yt, yc, w_t_batches, w_c_batches)
        if test_kind == "ztest":
            p_val = _two_proportion_ztest(float(yt.sum()), n_t, float(yc.sum()), n_c)
            test_name = "Two-proportion z-test"
        else:
            _, p_val = stats.ttest_ind(yt, yc, equal_var=False)
            p_val = float(p_val)
            test_name = "Welch t-test"
        effects.append(
            {
                "metric": metric,
                "category": category,
                "is_primary": is_primary,
                "unit": unit,
                "method": "Customer-level ITT",
                "free_delivery_value": round(mt, 6),
                "control_value": round(mc, 6),
                "abs_diff": round(diff, 6),
                "ci95_low": round(ci_lo, 6),
                "ci95_high": round(ci_hi, 6),
                "pct_lift": round(pct_lift, 4),
                "pct_lift_ci95_low": round(lift_lo, 4),
                "pct_lift_ci95_high": round(lift_hi, 4),
                "test_name": test_name,
                "p_value": float(f"{p_val:.4e}"),
                "significant_95": bool(p_val < ALPHA),
                "bootstrap_reps": n_boot,
            }
        )

    def add_ratio_metric(
        metric: str,
        category: str,
        num_col: str,
        den_col: str,
        unit: str = "INR/order",
    ) -> None:
        nt = t[num_col].to_numpy(dtype=np.float64)
        dt = t[den_col].to_numpy(dtype=np.float64)
        nc = c[num_col].to_numpy(dtype=np.float64)
        dc = c[den_col].to_numpy(dtype=np.float64)
        rt = float(nt.sum() / dt.sum())
        rc = float(nc.sum() / dc.sum())
        diff = rt - rc
        pct_lift = (diff / rc * 100.0) if rc != 0 else float("nan")
        ci_lo, ci_hi, lift_lo, lift_hi, p_boot = _bootstrap_diff_ratio(
            nt, dt, nc, dc, w_t_batches, w_c_batches
        )
        effects.append(
            {
                "metric": metric,
                "category": category,
                "is_primary": False,
                "unit": unit,
                "method": "Ratio-of-sums cluster bootstrap",
                "free_delivery_value": round(rt, 6),
                "control_value": round(rc, 6),
                "abs_diff": round(diff, 6),
                "ci95_low": round(ci_lo, 6),
                "ci95_high": round(ci_hi, 6),
                "pct_lift": round(pct_lift, 4),
                "pct_lift_ci95_low": round(lift_lo, 4),
                "pct_lift_ci95_high": round(lift_hi, 4),
                "test_name": "Two-sided bootstrap",
                "p_value": float(f"{p_boot:.4e}"),
                "significant_95": bool(ci_lo > 0 or ci_hi < 0),
                "bootstrap_reps": n_boot,
            }
        )

    # Primary Economic Outcome (combined day + night variable CM per assigned user)
    add_mean_metric("combined_var_cm_per_user", "Economics (Primary)", True, "combined_var_cm", unit="INR/user")

    # Component Variable CM per assigned user (fixed store costs kept separate)
    add_mean_metric("night_var_cm_per_user", "Economics", False, "night_var_cm", unit="INR/user")
    add_mean_metric("day_var_cm_per_user", "Economics", False, "day_var_cm", unit="INR/user")
    add_mean_metric("night_net_rev_per_user", "Economics", False, "night_net_rev", unit="INR/user")
    add_mean_metric("combined_net_rev_per_user", "Economics", False, "total_net_rev", unit="INR/user")

    # Conversion (ITT binary)
    add_mean_metric("night_conversion_rate", "Conversion", False, "night_converted", test_kind="ztest", unit="share")
    add_mean_metric("day_conversion_rate", "Conversion", False, "day_converted", test_kind="ztest", unit="share")
    add_mean_metric("total_conversion_rate", "Conversion", False, "total_converted", test_kind="ztest", unit="share")

    # Order Frequency (ITT per assigned user)
    add_mean_metric("night_orders_per_user", "Frequency", False, "night_orders", unit="orders/user")
    add_mean_metric("day_orders_per_user", "Frequency", False, "day_orders", unit="orders/user")
    add_mean_metric("total_orders_per_user", "Frequency", False, "total_orders", unit="orders/user")

    # AOV & CM per Order (Ratio-of-sums cluster bootstrap)
    add_ratio_metric("night_aov_gmv", "Basket / Ratio", "night_gmv", "night_orders", unit="INR/order")
    add_ratio_metric("day_aov_gmv", "Basket / Ratio", "day_gmv", "day_orders", unit="INR/order")
    add_ratio_metric("total_aov_gmv", "Basket / Ratio", "total_gmv", "total_orders", unit="INR/order")
    add_ratio_metric("night_var_cm_per_order", "Basket / Ratio", "night_var_cm", "night_orders", unit="INR/order")

    effects_df = pd.DataFrame(effects)

    # Refund-posting sensitivity (posted >= 2026-09-28; posting hour != verified fulfillment hour)
    ref_rows = []
    for col, label in [
        ("refund_postings", "Total refund postings/user (>=2026-09-28)"),
        ("night_refund_postings", "Night-hour refund postings/user (>=2026-09-28)"),
        ("refunded_gmv", "Total refunded GMV/user (INR)"),
        ("night_refunded_gmv", "Night-hour refunded GMV/user (INR)"),
    ]:
        yt = t[col].to_numpy(dtype=np.float64)
        yc = c[col].to_numpy(dtype=np.float64)
        mt, mc = float(yt.mean()), float(yc.mean())
        _, p_val = stats.ttest_ind(yt, yc, equal_var=False)
        ci_lo, ci_hi, _, _ = _bootstrap_diff_mean(yt, yc, w_t_batches, w_c_batches)
        ref_rows.append(
            {
                "metric": col,
                "label": label,
                "free_delivery_mean": round(mt, 4),
                "control_mean": round(mc, 4),
                "abs_diff": round(mt - mc, 4),
                "ci95_low": round(ci_lo, 4),
                "ci95_high": round(ci_hi, 4),
                "p_value": round(float(p_val), 4),
                "implied_22pct_gm_diff_per_user": round(-0.22 * (mt - mc), 4) if "gmv" in col else None,
            }
        )
    refund_sens_df = pd.DataFrame(ref_rows)

    # City-level heterogeneity (exploratory)
    city_rows = []
    for city in sorted(cust_df["city"].unique()):
        ct = t.loc[t["city"] == city]
        cc = c.loc[c["city"] == city]
        for col in ("night_orders", "night_var_cm", "combined_var_cm"):
            vt = ct[col].to_numpy(dtype=np.float64)
            vc = cc[col].to_numpy(dtype=np.float64)
            mt, mc = float(vt.mean()), float(vc.mean())
            _, p_val = stats.ttest_ind(vt, vc, equal_var=False)
            se = math.sqrt(vt.var(ddof=1) / len(vt) + vc.var(ddof=1) / len(vc))
            city_rows.append(
                {
                    "city": city,
                    "metric": col,
                    "n_free_delivery": len(ct),
                    "n_control": len(cc),
                    "free_delivery_mean": round(mt, 4),
                    "control_mean": round(mc, 4),
                    "abs_diff": round(mt - mc, 4),
                    "ci95_low": round(mt - mc - 1.96 * se, 4),
                    "ci95_high": round(mt - mc + 1.96 * se, 4),
                    "pct_lift": round((mt - mc) / mc * 100.0, 2) if mc != 0 else None,
                    "p_value": round(float(p_val), 4),
                }
            )
    city_hte_df = pd.DataFrame(city_rows)

    return effects_df, refund_sens_df, city_hte_df


def _build_forest_plots(effects_df: pd.DataFrame, fig_dir: Path) -> None:
    fig_dir.mkdir(parents=True, exist_ok=True)

    def make_forest(subset: pd.DataFrame, title: str, x_label: str, filename: str) -> None:
        fig = go.Figure()
        y_labels = subset["metric"].tolist()[::-1]
        sub_rev = subset.iloc[::-1]
        fig.add_trace(
            go.Scatter(
                x=sub_rev["pct_lift"],
                y=y_labels,
                mode="markers",
                marker=dict(
                    size=10,
                    color=["#d62728" if v < 0 else "#2ca02c" for v in sub_rev["pct_lift"]],
                ),
                error_x=dict(
                    type="data",
                    symmetric=False,
                    array=(sub_rev["pct_lift_ci95_high"] - sub_rev["pct_lift"]).tolist(),
                    arrayminus=(sub_rev["pct_lift"] - sub_rev["pct_lift_ci95_low"]).tolist(),
                ),
                hovertemplate="%{y}<br>Lift: %{x:.2f}%<extra></extra>",
            )
        )
        fig.add_vline(x=0, line_dash="dash", line_color="black")
        fig.update_layout(
            title=title,
            xaxis_title=x_label,
            yaxis_title="Metric",
            height=max(380, 60 * len(subset) + 140),
        )
        fig.write_html(fig_dir / filename, include_plotlyjs="cdn")

    ord_conv = effects_df.loc[effects_df["category"].isin(["Conversion", "Frequency"])]
    make_forest(
        ord_conv,
        "A/B Experiment Forest Plot — Conversion & Order Frequency (% Lift vs Control, 95% Bootstrap CI)",
        "Relative Lift vs Control (%)",
        "experiment_forest_orders_and_conv.html",
    )

    econ = effects_df.loc[effects_df["category"].isin(["Economics (Primary)", "Economics", "Basket / Ratio"])]
    make_forest(
        econ,
        "A/B Experiment Forest Plot — Economic & Basket Outcomes (% Lift vs Control, 95% Bootstrap CI)",
        "Relative Lift vs Control (%)",
        "experiment_forest_economics.html",
    )


def run_experiment_analysis(
    project_root: Path | None = None,
    n_boot: int = BOOTSTRAP_REPS,
    seed: int = BOOTSTRAP_SEED,
) -> dict[str, Any]:
    paths = PipelinePaths.from_root(project_root)
    sql_dir = paths.reports_dir / "sql"
    sql_dir.mkdir(parents=True, exist_ok=True)
    (sql_dir / "experiment_analysis.sql").write_text(EXPERIMENT_SQL.strip() + "\n", encoding="utf-8")

    cust_df, compliance_df = load_experiment_customer_frame(paths.project_root)
    rand_df = run_randomization_checks(cust_df, compliance_df)
    balance_df = run_baseline_balance(cust_df)
    effects_df, refund_sens_df, city_hte_df = run_experiment_effects(cust_df, n_boot=n_boot, seed=seed)

    rand_df.to_csv(paths.reports_dir / "randomization_check.csv", index=False)
    balance_df.to_csv(paths.reports_dir / "baseline_balance.csv", index=False)
    effects_df.to_csv(paths.reports_dir / "experiment_effects.csv", index=False)
    refund_sens_df.to_csv(paths.reports_dir / "experiment_refund_sensitivity.csv", index=False)
    city_hte_df.to_csv(paths.reports_dir / "experiment_city_heterogeneity.csv", index=False)

    _build_forest_plots(effects_df, paths.reports_dir / "figures")

    # Key reconciliations
    eff_idx = effects_df.set_index("metric")
    reconciliation = {
        "total_customers": int(len(cust_df)),
        "free_delivery_customers": int((cust_df["experiment_group"] == "free_delivery").sum()),
        "control_customers": int((cust_df["experiment_group"] == "control").sum()),
        "zero_order_customers": int((cust_df["total_orders"] == 0).sum()),
        "q12_free_night_orders_per_user": float(eff_idx.loc["night_orders_per_user", "free_delivery_value"]),
        "q12_ctrl_night_orders_per_user": float(eff_idx.loc["night_orders_per_user", "control_value"]),
        "q12_pct_lift": float(eff_idx.loc["night_orders_per_user", "pct_lift"]),
        "night_var_cm_free_per_user": float(eff_idx.loc["night_var_cm_per_user", "free_delivery_value"]),
        "night_var_cm_ctrl_per_user": float(eff_idx.loc["night_var_cm_per_user", "control_value"]),
        "combined_var_cm_free_per_user": float(eff_idx.loc["combined_var_cm_per_user", "free_delivery_value"]),
        "combined_var_cm_ctrl_per_user": float(eff_idx.loc["combined_var_cm_per_user", "control_value"]),
        "combined_var_cm_diff_per_user": float(eff_idx.loc["combined_var_cm_per_user", "abs_diff"]),
        "combined_var_cm_total_delta_inr": round(
            float(eff_idx.loc["combined_var_cm_per_user", "abs_diff"]) * 21_098.0, 2
        ),
    }

    return {
        "cust_df": cust_df,
        "compliance_df": compliance_df,
        "rand_df": rand_df,
        "balance_df": balance_df,
        "effects_df": effects_df,
        "refund_sens_df": refund_sens_df,
        "city_hte_df": city_hte_df,
        "reconciliation": reconciliation,
    }


if __name__ == "__main__":
    out = run_experiment_analysis()
    print("=== RECONCILIATION ===")
    for k, v in out["reconciliation"].items():
        print(f"  {k}: {v}")
    print("\n=== RANDOMIZATION & COMPLIANCE ===")
    print(out["rand_df"].to_string(index=False))
    print("\n=== BASELINE BALANCE ===")
    print(out["balance_df"].to_string(index=False))
    print("\n=== EXPERIMENT ITT EFFECTS ===")
    print(out["effects_df"][["metric", "free_delivery_value", "control_value", "abs_diff", "ci95_low", "ci95_high", "pct_lift", "p_value", "significant_95"]].to_string(index=False))
    print("\n=== REFUND SENSITIVITY ===")
    print(out["refund_sens_df"].to_string(index=False))
    print("\n=== CITY HETEROGENEITY ===")
    print(out["city_hte_df"].to_string(index=False))
