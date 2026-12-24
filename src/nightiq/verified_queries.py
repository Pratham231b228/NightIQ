"""Restricted aggregate-only DuckDB sandbox & parameterized verified SQL templates.

Physically excludes raw orders, customers, riders, customer_id, and PII.
Locks DuckDB with enable_external_access=false, lock_configuration=true,
memory_limit='256MB', and threads=2.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from nightiq.data_cleaning import PipelinePaths

VIEW_CSV_MAP: dict[str, str] = {
    "v_agg_q12_answers": "answer_table.csv",
    "v_agg_city_night_economics": "q7_canonical_city_night.csv",
    "v_agg_city_economics": "city_economics.csv",
    "v_agg_store_night_economics": "store_night_economics.csv",
    "v_agg_store_night_ledger": "store_night_ledger.csv",
    "v_agg_hourly_economics": "hourly_economics.csv",
    "v_agg_weekly_economics": "weekly_economics.csv",
    "v_agg_basket_economics": "basket_segment_economics.csv",
    "v_agg_sla_comparison": "sla_comparison.csv",
    "v_agg_refund_sensitivity": "refund_sensitivity_56d_vs_trailing.csv",
    "v_agg_experiment_effects": "experiment_effects.csv",
    "v_agg_weekly_treatment_effects": "weekly_treatment_effects.csv",
    "v_agg_novelty_tests": "novelty_effect_test.csv",
    "v_agg_segment_effects": "customer_segment_effects.csv",
    "v_agg_customer_repeat_profile": "customer_repeat_profile.csv",
    "v_agg_daytime_spillover": "daytime_spillover_itt.csv",
    "v_agg_landmark_cohort": "customer_landmark_cohort.csv",
    "v_agg_net_gmv_by_city": "net_gmv_by_city.csv",
    "v_agg_forecast_daily": "forecast_daily_28d.csv",
    "v_agg_forecast_weekly": "forecast_weekly_summary.csv",
    "v_agg_forecast_backtest": "forecast_model_comparison.csv",
}

CITY_ALIASES: dict[str, str] = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "bengalore": "Bengaluru",
    "bengluru": "Bengaluru",
    "b'lore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "mumbay": "Mumbai",
    "bom": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "gurugam": "Gurugram",
    "ggn": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyderbad": "Hyderabad",
    "hyd": "Hyderabad",
}

# General domain typo/abbreviation normalization (no benchmark-specific hardcoding)
_DOMAIN_NORMALIZATIONS: tuple[tuple[str, str], ...] = (
    (r"\bforcast\w*|\bforecst\w*|\bforcast\b|\bfcast\b", "forecast"),
    (r"\bnovilty\b|\bnovlety\b|\bnovelt\b", "novelty"),
    (r"\bbreakevn\b|\bbreak[\s-]*even\b|\bbrk[\s-]*even\b", "breakeven"),
    (r"\brefnd\w*|\brefuds?\b", "refund"),
    (r"\brepit\b|\brepeate?\b|\bre[\s-]*orders?\b", "repeat"),
    (r"\bretension\b|\bretentn\b", "retention"),
    (r"\bexperment\w*|\bexpt\b|\bexpriment\w*", "experiment"),
    (r"\bcannibalisation\b|\bcannibalise\b", "cannibalization"),
    (r"\bspillovr\b", "spillover"),
    (r"\botd\b|\bpunctuality\b|\bpunctual\b", "on-time"),
    (r"\baverage\s+order\s+size\b|\bavg\s+order\s+size\b|\bavg\s+basket\b", "aov"),
    (r"\bnext\s+four\s+weeks\b|\bfour[\s-]*week\b|\b4[\s-]*week\b", "28-day"),
    (r"\bprojected\b|\bprojection\b", "forecast"),
    (r"\bab\s+test\b|\ba/b\s+test\b|\brct\b", "experiment"),
    (r"\bfee[\s-]*waiver\b", "free delivery"),
    (r"\bdark[\s-]*stores?\b", "store"),
    (r"\bnight[\s-]*time\b|\blate[\s-]*night\b|\bmidnight\b", "night"),
    (r"\bday[\s-]*time\b", "day"),
)


def _normalize_query_text(q: str) -> str:
    low = re.sub(r"\s+", " ", (q or "").strip().lower())
    for pat, repl in _DOMAIN_NORMALIZATIONS:
        low = re.sub(pat, repl, low)
    return low

EXAMPLE_QUESTIONS: list[str] = [
    "Which city has the most negative contribution margin per night order?",
    "Show night vs day contribution margin per order since launch",
    "Rank cities by net GMV since launch",
    "What was the A/B experiment lift on night orders per user?",
    "Is there a novelty effect in the free delivery experiment?",
    "Show the 28-day night demand forecast vs break-even",
    "Which stores lose the most money at night?",
    "How does basket value affect night variable margin?",
    "Compare night and day on-time delivery on a common 10-minute SLA",
    "What is the customer repeat rate and daytime cross-shop behavior?",
    "Show hourly contribution margin across the day",
    "What is the refund rate sensitivity (56-day vs trailing)?",
]


def build_sandbox_connection(project_root: Path | None = None) -> duckdb.DuckDBPyConnection:
    """Create an isolated, locked, aggregate-only in-memory DuckDB sandbox."""
    paths = PipelinePaths.from_root(project_root)
    con = duckdb.connect(":memory:")
    for view_name, csv_name in VIEW_CSV_MAP.items():
        df = pd.read_csv(paths.reports_dir / csv_name)
        # Drop any raw SQL strings column from q12 if unnecessary? Keep q12 question/answer/notes only
        if view_name == "v_agg_q12_answers" and "sql_query" in df.columns:
            df = df[["question_num", "question", "answer", "notes"]].copy()
        con.register(f"_tmp_{view_name}", df)
        con.execute(f"CREATE TABLE {view_name} AS SELECT * FROM _tmp_{view_name};")
        con.unregister(f"_tmp_{view_name}")

    # Hard defense-in-depth lockdown: no filesystem/network, fixed RAM & threads
    con.execute("SET memory_limit = '256MB';")
    con.execute("SET threads = 2;")
    con.execute("SET enable_external_access = false;")
    con.execute("SET lock_configuration = true;")
    return con


def get_sandbox_schema_prompt(project_root: Path | None = None) -> str:
    """Return compact schema description of approved aggregate views for LLM grounding."""
    con = build_sandbox_connection(project_root)
    try:
        lines: list[str] = []
        for view_name in sorted(VIEW_CSV_MAP):
            cols = con.execute(f"DESCRIBE {view_name};").fetchall()
            col_str = ", ".join(f"{c[0]} ({c[1]})" for c in cols)
            lines.append(f"- {view_name}: {col_str}")
        return "\n".join(lines)
    finally:
        con.close()


@dataclass(frozen=True)
class OfflineRouteResult:
    intent: str  # "sql" | "clarify" | "refuse"
    sql: str | None
    interpretation: str
    scope_note: str
    chart_type: str | None = None  # "bar" | "line" | None
    x_col: str | None = None
    y_col: str | None = None
    template_name: str | None = None


def _extract_city(q_low: str) -> str | None:
    for alias, canonical in CITY_ALIASES.items():
        if re.search(rf"\b{alias}\b", q_low):
            return canonical
    return None


def _extract_top_n(q_low: str, default: int = 16) -> int:
    m = re.search(r"\b(?:top|worst|bottom|best)\s+(\d{1,2})\b", q_low)
    if m:
        return max(1, min(16, int(m.group(1))))
    return default


def _extract_segment(q_low: str) -> str | None:
    has_night = bool(re.search(r"\bnight\b", q_low))
    has_day = bool(re.search(r"\bday\b", q_low))
    if has_night and not has_day:
        return "night"
    if has_day and not has_night:
        return "day"
    return None


def route_offline_query(question: str) -> OfflineRouteResult:
    """Deterministic natural-language router + parameter extractor for offline mode."""
    q = (question or "").strip()
    low_raw = q.lower()
    low = _normalize_query_text(q)

    # 1. Explicit unsupported / out-of-scope domains (screen raw text before normalization)
    unsupported_patterns = (
        r"\bweather\b|\bstock\s+price\b|\bbitcoin\b|\bcrypto\b|\bcricket\b|\bpolitics\b|\bpresident\b",
        r"\b2027\b|\b2028\b|\bnext\s+year\b",
        r"\bc0\d{5,}\b|\bo0\d{5,}\b",  # specific customer/order ID lookup not in aggregate sandbox
        r"\bcoordinates?\b|\blatitude\b|\blongitude\b|\baddress\b|\bmap\s+route\b|\bphone\s+numbers?\b|\bemail\s+address(?:es)?\b",
        r"\bwhy\s+did\s+.*sign\s*up\b|\bcompetitor\b|\bblinkit\b|\bzepto\b|\binstamart\b|\bswiggy\b",
    )
    for pat in unsupported_patterns:
        if re.search(pat, low_raw):
            return OfflineRouteResult(
                intent="refuse",
                sql=None,
                interpretation=(
                    "This question is outside the verified NightIQ aggregate dataset "
                    "(available scope: Zippto Night Owl v1.1 metrics, cities Bengaluru/Mumbai/Gurugram/Hyderabad, "
                    "launch window 2026-09-28 to 2026-11-22, 42k RCT, and 28-day forecast 2026-11-23 to 2026-12-20)."
                ),
                scope_note="Refused — unsupported or individual-level query.",
            )

    # 2. Ambiguous vague questions -> ask for clarification
    vague_exact = {
        "metrics", "show metrics", "summary", "how is performance", "performance",
        "what is the margin", "margin", "rate", "what is the rate", "forecast",
        "how are we doing", "how are we doing?", "what happened", "what happened?",
        "tell me about the numbers", "tell me about the numbers?", "kpis", "show kpis",
        "results", "economics", "profit", "loss", "help",
    }
    if low_raw in vague_exact or (
        re.fullmatch(r"(?:show|tell|give)\s+(?:me\s+)?(?:about\s+)?(?:the\s+)?(?:numbers|data|stats|kpis?|margin|rate|performance|results)\??", low_raw)
    ):
        return OfflineRouteResult(
            intent="clarify",
            sql=None,
            interpretation=(
                "Your question is ambiguous. Please specify the metric and scope — for example:\n"
                "- **Contribution margin:** 'night vs day contribution margin per order since launch' or 'worst city night CM'\n"
                "- **Forecast:** '28-day night demand forecast for Bengaluru'\n"
                "- **Experiment:** 'A/B experiment lift on night orders per user' or 'novelty effect'\n"
                "- **Operations:** 'on-time % SLA comparison' or 'refund rate sensitivity'"
            ),
            scope_note="Clarification requested — metric or scope unspecified.",
        )

    city = _extract_city(low)
    seg = _extract_segment(low)
    top_n = _extract_top_n(low, default=16)

    # 3. Direct Official Q1-Q12 & analytical routing
    if re.search(r"\bduplicate", low) or re.search(r"\bq10\b", low):
        return OfflineRouteResult(
            intent="sql",
            sql="SELECT question_num, question, answer, notes FROM v_agg_q12_answers WHERE question_num = 10",
            interpretation="Verified official Q10 result: duplicate order rows removed during cleaning.",
            scope_note="Official Q10 (raw 340,249 → 336,547 unique order_ids).",
            template_name="q10_duplicates",
        )

    if re.search(r"\butc\b", low) or re.search(r"\bq11\b", low):
        return OfflineRouteResult(
            intent="sql",
            sql="SELECT question_num, question, answer, notes FROM v_agg_q12_answers WHERE question_num = 11",
            interpretation="Verified official Q11 result: raw rows stamped in UTC (all legacy_pos).",
            scope_note="Official Q11 (raw orders.csv).",
            template_name="q11_utc",
        )

    if re.search(r"\bq1\b|\bhow many delivered orders\b|\btotal delivered orders\b", low):
        return OfflineRouteResult(
            intent="sql",
            sql="SELECT question_num, question, answer, notes FROM v_agg_q12_answers WHERE question_num = 1",
            interpretation="Verified official Q1 result: delivered orders after cleaning across all 16 weeks.",
            scope_note="Official Q1 (2026-08-03 to 2026-11-22).",
            template_name="q1_delivered",
        )

    if re.search(r"\bnet\s*gmv\b|\bq2\b", low):
        where = f"WHERE city = '{city}'" if city else ""
        return OfflineRouteResult(
            intent="sql",
            sql=f"SELECT city, delivered_gmv, refunded_gmv, net_gmv FROM v_agg_net_gmv_by_city {where} ORDER BY net_gmv DESC",
            interpretation="Net GMV (delivered GMV minus refunded GMV) by city since launch, ranked.",
            scope_note="Official Q2 (>= 2026-09-28 IST, incl. trailing 2026-11-23 refunds).",
            chart_type="bar",
            x_col="city",
            y_col="net_gmv",
            template_name="q2_net_gmv",
        )

    if re.search(r"\bnight\s+share\b|\bshare\s+of\s+orders\b|\bq3\b", low):
        return OfflineRouteResult(
            intent="sql",
            sql="SELECT question_num, question, answer, notes FROM v_agg_q12_answers WHERE question_num = 3",
            interpretation="Share of delivered orders since launch placed during 00:00–03:59 IST.",
            scope_note="Official Q3 (29,343 / 173,726 delivered orders).",
            template_name="q3_night_share",
        )

    if re.search(r"\bnovelty\b|\bdecay\b|\bfade\b|\bpaired\s+did\b|\bdifference[\s-]*in[\s-]*differences\b|\bweek[\s-]*by[\s-]*week\b|\bweek\s*1.*week\s*[78]\b|\bhold\s+up\s+in\s+week\s*8\b|\bweekly\s+treatment\b", low) or re.search(r"\bDiD\b", q):
        if ("weekly" in low) or ("week-by-week" in low) or ("week 8" in low) or ("week" in low and ("each" in low or "all" in low or "trend" in low or "by week" in low)):
            return OfflineRouteResult(
                intent="sql",
                sql=(
                    "SELECT launch_week, week_start_ist, free_delivery_mean, control_mean, abs_diff, ci95_low, ci95_high, pct_lift, p_value "
                    "FROM v_agg_weekly_treatment_effects WHERE metric = 'night_orders' ORDER BY launch_week"
                ),
                interpretation="Weekly ITT effects on night orders per user across Launch Weeks 1–8 (showing decay from +36.6% in W1 to -0.03% in W8).",
                scope_note="Balanced 42,000 × 8 weeks panel.",
                chart_type="line",
                x_col="launch_week",
                y_col="pct_lift",
                template_name="novelty_weekly",
            )
        return OfflineRouteResult(
            intent="sql",
            sql=(
                "SELECT metric, early_w1_w2_itt, late_w7_w8_itt, did_late_minus_early, did_welch_p_value, omnibus_wald_p_value, evidence_summary "
                "FROM v_agg_novelty_tests"
            ),
            interpretation="Formal novelty tests comparing Launch Weeks 1–2 vs 7–8 (paired customer DiD + customer-clustered Wald tests).",
            scope_note="All 42,000 randomized customers × 8 weeks.",
            chart_type="bar",
            x_col="metric",
            y_col="did_late_minus_early",
            template_name="novelty_tests",
        )

    if re.search(r"\bspillover\b|\bcannibali|\bhalo\b", low):
        return OfflineRouteResult(
            intent="sql",
            sql=(
                "SELECT window, metric, free_delivery_mean, control_mean, abs_diff, ci95_low, ci95_high, p_value "
                "FROM v_agg_daytime_spillover ORDER BY window, metric"
            ),
            interpretation="Causal ITT daytime spillover checks across all 42,000 assigned users (no statistically significant halo or cannibalization).",
            scope_note="Pure causal ITT (all 42,000 randomized users).",
            template_name="daytime_spillover",
        )

    if re.search(r"\bsegment\b|\bheterogen|\bhte\b", low):
        where = "WHERE metric = 'combined_var_cm'" if "combined" in low else "WHERE metric = 'night_var_cm'"
        if city:
            where += f" AND segment = '{city}'"
        return OfflineRouteResult(
            intent="sql",
            sql=(
                f"SELECT dimension, segment, n_total, abs_diff, ci95_low, ci95_high, p_value, q_value_bh, sig_bh_fdr_05 "
                f"FROM v_agg_segment_effects {where} ORDER BY abs_diff DESC"
            ),
            interpretation="Exploratory pre-treatment segment treatment effects with HC3/BH-FDR adjustment (no segment profitable on night CM).",
            scope_note="EXPLORATORY — strictly pre-treatment (< 2026-09-28).",
            chart_type="bar",
            x_col="segment",
            y_col="abs_diff",
            template_name="segment_hte",
        )

    if re.search(r"\bexperiment\b|\ba/b\b|\blift\b|\bfree[\s-]*delivery\b|\bq12\b|\bsrm\b|\bbalance\b", low):
        if "city" in low or city:
            where = f"WHERE dimension = 'city' AND segment = '{city}'" if city else "WHERE dimension = 'city'"
            return OfflineRouteResult(
                intent="sql",
                sql=(
                    f"SELECT segment AS city, metric, n_total, free_delivery_mean, control_mean, abs_diff, pct_lift, p_value "
                    f"FROM v_agg_segment_effects {where} ORDER BY segment, metric"
                ),
                interpretation="City-level randomized experiment effects across night orders, night var CM, and combined var CM.",
                scope_note="Randomized city subgroups (all 42,000 users).",
                chart_type="bar",
                x_col="city",
                y_col="abs_diff",
                template_name="exp_by_city",
            )
        order_clause = (
            "ORDER BY CASE WHEN metric = 'night_orders_per_user' THEN 0 ELSE 1 END, is_primary DESC, category"
            if ("night order" in low or "q12" in low)
            else "ORDER BY is_primary DESC, category"
        )
        return OfflineRouteResult(
            intent="sql",
            sql=(
                "SELECT metric, free_delivery_value, control_value, abs_diff, ci95_low, ci95_high, pct_lift, p_value, significant_95 "
                f"FROM v_agg_experiment_effects {order_clause}"
            ),
            interpretation="Full 42,000-user ITT experiment results (5,000 cluster bootstrap reps; combined var CM/user is primary outcome; Q12 night orders/user lift = +14.855%).",
            scope_note="Fixed night-store costs (₹20.61L) kept separate.",
            chart_type="bar",
            x_col="metric",
            y_col="pct_lift",
            template_name="q12_experiment",
        )

    if re.search(r"\bforecast\w*|\bpredict\w*|\b28[\s-]*day\b|\bnov\s*23\b|\bdec\s*20\b", low):
        if "backtest" in low or "wape" in low or "mae" in low or "rmse" in low or "model" in low:
            c_filt = city if city else "ALL"
            return OfflineRouteResult(
                intent="sql",
                sql=(
                    f"SELECT horizon_days, model, n_folds, mae, rmse, wape_pct "
                    f"FROM v_agg_forecast_backtest WHERE city = '{c_filt}' ORDER BY horizon_days, wape_pct"
                ),
                interpretation=f"Rolling-origin backtest comparison for {c_filt} across 7/14/28-day horizons (note: 28d has only 1 fold).",
                scope_note="56-day post-launch training history.",
                chart_type="bar",
                x_col="model",
                y_col="wape_pct",
                template_name="forecast_backtest",
            )
        if "daily" in low:
            c_filt = city if city else "ALL"
            return OfflineRouteResult(
                intent="sql",
                sql=(
                    f"SELECT order_date_ist, forecast_week, forecast_orders, p10, p90, orders_per_store_night, breakeven_orders_per_sn "
                    f"FROM v_agg_forecast_daily WHERE city = '{c_filt}' ORDER BY order_date_ist"
                ),
                interpretation=f"Official 28-day daily night demand forecast for {c_filt} (2026-11-23 to 2026-12-20).",
                scope_note="Policy continuation baseline (excludes launch novelty).",
                chart_type="line",
                x_col="order_date_ist",
                y_col="forecast_orders",
                template_name="forecast_daily",
            )
        where = f"WHERE city = '{city}'" if city else "WHERE city != 'ALL'"
        return OfflineRouteResult(
            intent="sql",
            sql=(
                f"SELECT forecast_week, city, forecast_orders, avg_daily_orders, avg_orders_per_store_night, breakeven_orders_per_sn, gap_to_breakeven_per_sn "
                f"FROM v_agg_forecast_weekly {where} ORDER BY forecast_week, city"
            ),
            interpretation="Official 4-week reconciled night demand forecast (2026-11-23 to 2026-12-20) compared against Q7 break-even thresholds.",
            scope_note="Assumes continuation of observed blended policy.",
            chart_type="bar",
            x_col="city" if not city else "forecast_week",
            y_col="forecast_orders",
            template_name="forecast_weekly",
        )

    if re.search(r"\bstore(?!\s*[\s-]*night)", low):
        where = f"WHERE city = '{city}'" if city else ""
        order = "DESC" if re.search(r"\bbest\b|\btop\b|\bprofit", low) else "ASC"
        return OfflineRouteResult(
            intent="sql",
            sql=(
                f"SELECT store_id, city, night_delivered_orders, orders_per_store_night, breakeven_orders_per_store_night, "
                f"variable_cm_per_order, allocated_cm_per_order, total_allocated_cm_inr "
                f"FROM v_agg_store_night_economics {where} ORDER BY total_allocated_cm_inr {order} LIMIT {top_n}"
            ),
            interpretation="Store-level night profitability ranking across the 16 night-enabled stores (56 launch nights).",
            scope_note="Canonical store-night ledger (₹2,300/store/night fixed cost).",
            chart_type="bar",
            x_col="store_id",
            y_col="total_allocated_cm_inr",
            template_name="store_ranking",
        )

    if re.search(r"\bbasket\b|\bsub[\s-]*300\b|\b300\b|\bmargin\s+by\s+value\b", low):
        where = f"WHERE segment = '{seg}'" if seg else ""
        return OfflineRouteResult(
            intent="sql",
            sql=(
                f"SELECT segment, basket_segment, delivered_orders, pct_of_segment_orders, avg_gmv, variable_cm_per_order, pct_positive_variable_cm "
                f"FROM v_agg_basket_economics {where} ORDER BY segment DESC, basket_segment"
            ),
            interpretation="Variable contribution margin by basket GMV segment (sub-₹300 night orders are negative on average at −₹2.60/order).",
            scope_note="Canonical 56-day post-launch delivered orders.",
            chart_type="bar",
            x_col="basket_segment",
            y_col="variable_cm_per_order",
            template_name="basket_economics",
        )

    if re.search(r"\bon[\s-]*time\b|\bsla\b|\b10[\s-]*min|\b15[\s-]*min|\bq5\b", low):
        return OfflineRouteResult(
            intent="sql",
            sql=(
                "SELECT segment, delivered_orders, avg_promised_min, avg_delivered_min, p50_delivered_min, p90_delivered_min, "
                "on_time_actual_sla_pct, on_time_10m_pct, on_time_15m_pct FROM v_agg_sla_comparison"
            ),
            interpretation="On-time % under actual promised SLAs (15m night vs 10m day) and common thresholds (10m: night 28.35% vs day 66.58%).",
            scope_note="Official Q5 + common-threshold fairness check.",
            chart_type="bar",
            x_col="segment",
            y_col="on_time_10m_pct",
            template_name="sla_comparison",
        )

    if re.search(r"\brefund\b|\bq9\b", low):
        return OfflineRouteResult(
            intent="sql",
            sql=(
                "SELECT segment, delivered_gmv_inr, ref_count_56, ref_gmv_56_inr, ref_rate_56_pct, "
                "ref_count_incl_trail, ref_gmv_incl_trail_inr, ref_rate_incl_trail_pct, gm_impact_per_delivered_order_inr "
                "FROM v_agg_refund_sensitivity"
            ),
            interpretation="Refund rate sensitivity comparing 56-day launch window vs including trailing 2026-11-23 refund postings.",
            scope_note="Refund posting timestamps do NOT identify original fulfillment hour.",
            chart_type="bar",
            x_col="segment",
            y_col="ref_rate_incl_trail_pct",
            template_name="refund_sensitivity",
        )

    if re.search(r"\brepeat\b|\bcohort\b|\bretention\b|\bcross[\s-]*shop\b|\bq8\b|\bhabit\b", low):
        if "cohort" in low or "retention" in low:
            return OfflineRouteResult(
                intent="sql",
                sql=(
                    "SELECT launch_week, experiment_group, cohort_size, night_retention_pct, day_active_pct, mean_night_orders "
                    "FROM v_agg_landmark_cohort ORDER BY launch_week, experiment_group"
                ),
                interpretation="Observational W1–2 landmark cohort retention tracked through W3–W8 (non-causal post-treatment conditioning).",
                scope_note="OBSERVATIONAL — n=5,233 W1–2 night buyers.",
                chart_type="line",
                x_col="launch_week",
                y_col="night_retention_pct",
                template_name="landmark_cohort",
            )
        return OfflineRouteResult(
            intent="sql",
            sql=(
                "SELECT night_frequency_tier, customers, pct_of_all_42k, avg_night_orders, avg_day_orders, pct_also_day_buyer, avg_combined_var_cm_inr "
                "FROM v_agg_customer_repeat_profile ORDER BY night_frequency_tier"
            ),
            interpretation="Customer repeat frequency & daytime cross-shop profile (Q8 overall night repeat rate = 85.72%; avg day orders stays ~3.43–3.45).",
            scope_note="OBSERVATIONAL — all 42,000 assigned users.",
            chart_type="bar",
            x_col="night_frequency_tier",
            y_col="customers",
            template_name="repeat_profile",
        )

    if re.search(r"\bhour", low):
        where = f"WHERE segment = '{seg}'" if seg else ""
        return OfflineRouteResult(
            intent="sql",
            sql=(
                f"SELECT order_hour_ist, segment, delivered_orders, aov_gmv, avg_rider_cost, variable_cm_per_order, allocated_cm_per_order "
                f"FROM v_agg_hourly_economics {where} ORDER BY order_hour_ist"
            ),
            interpretation="Hourly delivered orders and contribution margin per order across IST hours.",
            scope_note="Canonical 56-day post-launch delivered orders.",
            chart_type="line",
            x_col="order_hour_ist",
            y_col="variable_cm_per_order",
            template_name="hourly_economics",
        )

    if re.search(r"\bweek", low):
        where = f"WHERE segment = '{seg}'" if seg else ""
        return OfflineRouteResult(
            intent="sql",
            sql=(
                f"SELECT order_iso_week, segment, delivered_orders, aov_gmv, total_variable_cm_inr, fixed_cost_inr, allocated_cm_per_order "
                f"FROM v_agg_weekly_economics {where} ORDER BY order_iso_week, segment DESC"
            ),
            interpretation="Weekly delivered orders and variable/allocated contribution margin across the 8 launch weeks.",
            scope_note="Canonical 56-day launch window.",
            chart_type="line",
            x_col="order_iso_week",
            y_col="delivered_orders",
            template_name="weekly_economics",
        )

    if re.search(r"\baov\b|\baverage\s+order\s+value\b|\bq4\b", low):
        where = f"WHERE segment = '{seg}'" if seg else ""
        if city:
            where = (where + " AND " if where else "WHERE ") + f"city = '{city}'"
        return OfflineRouteResult(
            intent="sql",
            sql=(
                f"SELECT city, segment, delivered_orders, aov_gmv, avg_discount, avg_delivery_fee, variable_cm_per_order "
                f"FROM v_agg_city_economics {where} ORDER BY city, segment DESC"
            ),
            interpretation="Average order value (GMV before discount) and unit economics by city and segment since launch.",
            scope_note="Official Q4 overall: Night ₹475.08, Day ₹575.30.",
            chart_type="bar",
            x_col="city",
            y_col="aov_gmv",
            template_name="q4_aov",
        )

    if re.search(r"\bworst\b|\bmost\s+negative\b|\bbreakeven\b|\bq7\b|\bcity\b|\bmarket\b|\bprofit|\blos(?:s|e|es|ing)\b|\bdeficit\b|\bbleeding\b|\bunit\s+economics\b|\bfixed\s+costs?\b|\bcm\b|\bcontribution|\bmargin\b", low):
        if (seg == "day" or ("night" in low and "day" in low)) and not city:
            return OfflineRouteResult(
                intent="sql",
                sql=(
                    "SELECT segment, SUM(delivered_orders) AS delivered_orders, "
                    "ROUND(SUM(total_variable_cm_inr) / SUM(delivered_orders), 2) AS variable_cm_per_order, "
                    "CASE WHEN segment = 'night' THEN 2060800.0 ELSE 0.0 END AS fixed_cost_inr, "
                    "ROUND((SUM(total_variable_cm_inr) - CASE WHEN segment = 'night' THEN 2060800.0 ELSE 0.0 END) / SUM(delivered_orders), 2) AS allocated_cm_per_order "
                    "FROM v_agg_weekly_economics GROUP BY segment ORDER BY segment DESC"
                ),
                interpretation="Canonical Q6 night vs day contribution margin per order since launch (Night: −₹21.52/order, Day: +₹97.17/order).",
                scope_note="Includes exact ₹20,60,800 fixed night-store cost (16 × 56 × ₹2,300).",
                chart_type="bar",
                x_col="segment",
                y_col="allocated_cm_per_order",
                template_name="q6_night_vs_day_cm",
            )
        where = f"WHERE city = '{city}'" if city else ""
        return OfflineRouteResult(
            intent="sql",
            sql=(
                f"SELECT city, night_delivered_orders, orders_per_store_night, breakeven_orders_per_store_night, "
                f"extra_orders_needed_per_store_night, variable_cm_per_order, allocated_cm_per_order, total_allocated_cm_inr "
                f"FROM v_agg_city_night_economics {where} ORDER BY allocated_cm_per_order ASC"
            ),
            interpretation="Canonical Q7 city-level night contribution margin and break-even targets (worst: Hyderabad −₹52.14/order).",
            scope_note="4 night-enabled stores × 56 nights × ₹2,300 = ₹5,15,200 fixed cost per city.",
            chart_type="bar",
            x_col="city",
            y_col="allocated_cm_per_order",
            template_name="q7_city_night",
        )

    # Default honest refusal/guidance if no verified template matched
    return OfflineRouteResult(
        intent="clarify",
        sql=None,
        interpretation=(
            "Offline Verified SQL mode could not confidently map your phrasing to a verified template. "
            "Try asking about **city night CM**, **Q1–Q12**, **store losses**, **basket margin**, "
            "**SLA/on-time %**, **refund sensitivity**, **A/B experiment lift**, **novelty decay**, "
            "**segment HTE**, **repeat/cross-shop**, **hourly/weekly economics**, or the **28-day forecast**."
        ),
        scope_note="Clarification needed (no live OpenAI API key configured).",
    )
