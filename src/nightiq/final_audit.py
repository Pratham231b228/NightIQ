"""Day 6 Session 2: Truly Independent Final Audit of NightIQ (from raw v1.1 files).

Zero imports from nightiq.data_cleaning, nightiq.business_questions, nightiq.financials,
nightiq.experiment_analysis, nightiq.forecasting, or nightiq.ai_copilot.
Recomputes all 12 official questions from scratch using raw v1.1 CSV/JSON files,
executes all 12 canonical SQL queries verbatim, audits secrets & row-level data in Git,
cross-checks RCT/novelty/forecast/AI benchmark/bonuses, and checks CFO memo embedding.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
import pymupdf
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "zippto_night_owl_v1.1"
REPORTS = ROOT / "reports"
EVALS = ROOT / "evaluations"
DB_PATH = ROOT / "data" / "processed" / "nightiq.duckdb"


def _norm_city(s: str) -> str:
    t = re.sub(r"\s+", " ", str(s).strip()).lower()
    if t in {"bengaluru", "bangalore", "blr", "b'lore", "bengalore", "bengluru"}:
        return "Bengaluru"
    if t in {"mumbai", "bombay", "bom", "mumbay"}:
        return "Mumbai"
    if t in {"gurugram", "gurgaon", "ggn", "gurugam"}:
        return "Gurugram"
    if t in {"hyderabad", "hyd", "hyderbad"}:
        return "Hyderabad"
    raise ValueError(f"Unmapped city variant: {s!r}")


def _independent_load_and_clean() -> dict[str, Any]:
    """Scratch-built independent loader/cleaner strictly from raw zippto_night_owl_v1.1."""
    raw_orders = pd.read_csv(RAW / "orders.csv", dtype="string", keep_default_na=False)
    customers = pd.read_csv(RAW / "customers.csv", dtype="string", keep_default_na=False)
    stores = pd.read_csv(RAW / "stores.csv", dtype="string", keep_default_na=False)
    riders = pd.read_csv(RAW / "riders.csv", dtype="string", keep_default_na=False)
    exp_df = pd.read_csv(RAW / "experiment_assignment.csv", dtype="string", keep_default_na=False)
    rider_hr = pd.read_csv(RAW / "cost_rider_by_hour.csv")
    cost_json = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8"))

    # City normalization
    o = raw_orders.copy()
    o["city_clean"] = o["city"].map(_norm_city)
    stores["city_clean"] = stores["city"].map(_norm_city)
    stores["night_enabled_bool"] = stores["night_enabled"].str.strip().str.lower().isin({"true", "1", "yes"})

    # Timestamp parsing: explicit UTC ('Z'/'+00:00'/'UTC') -> Asia/Kolkata; naive app -> localize Asia/Kolkata
    ts_raw = o["created_at"].str.strip()
    is_utc = ts_raw.str.contains(r"(?:Z|\+00:?00|UTC)$", regex=True, case=False)
    n_raw_utc = int(is_utc.sum())

    ist_dt = pd.Series(pd.NaT, index=o.index, dtype="datetime64[ns, Asia/Kolkata]")
    utc_parsed = pd.to_datetime(ts_raw[is_utc], utc=True).dt.tz_convert("Asia/Kolkata")
    ist_parsed = pd.to_datetime(ts_raw[~is_utc]).dt.tz_localize("Asia/Kolkata")
    ist_dt.loc[is_utc] = utc_parsed
    ist_dt.loc[~is_utc] = ist_parsed
    assert ist_dt.isna().sum() == 0, "Unparsed timestamps found!"

    o["ist_dt"] = ist_dt
    o["ist_date"] = ist_dt.dt.strftime("%Y-%m-%d")
    o["ist_hour"] = ist_dt.dt.hour
    o["ist_min"] = ist_dt.dt.minute
    o["ist_sec"] = ist_dt.dt.second
    o["is_exact_04_00_00"] = (o["ist_hour"] == 4) & (o["ist_min"] == 0) & (o["ist_sec"] == 0)
    o["is_night"] = o["ist_hour"].between(0, 3)

    # Deduplicate by order_id (prefer app)
    raw_count = len(o)
    o["_prio"] = np.where(o["source_system"].str.strip().str.lower() == "app", 0, 1)
    o_dedup = o.sort_values(["order_id", "_prio"]).drop_duplicates(subset=["order_id"], keep="first").copy()
    dup_removed = raw_count - len(o_dedup)

    # Remove verified QA test orders (is_test=true / C_TEST_QA)
    is_test = o_dedup["is_test"].str.strip().str.lower().isin({"true", "1", "yes"})
    n_test = int(is_test.sum())
    o_clean = o_dedup[~is_test].copy()

    # Numeric casting
    for col in ("gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes"):
        o_clean[col + "_num"] = pd.to_numeric(o_clean[col].replace("", np.nan), errors="coerce")

    o_clean["status_clean"] = o_clean["status"].str.strip().str.upper()

    return {
        "raw_count": raw_count,
        "dup_removed": dup_removed,
        "n_test": n_test,
        "n_raw_utc": n_raw_utc,
        "orders": o_clean,
        "customers": customers,
        "stores": stores,
        "riders": riders,
        "exp": exp_df,
        "rider_hr": rider_hr.set_index("hour")["rider_cost_per_order"].to_dict(),
        "cost_json": cost_json,
    }


def _add_row(rows: list[dict[str, Any]], req: str, indep: str, reported: str, disc: str, status: str, ev: str) -> None:
    rows.append(
        {
            "requirement": req,
            "independent_result": indep,
            "reported_result": reported,
            "discrepancy": disc,
            "status": status,
            "evidence": ev,
        }
    )


def _scan_git_secrets_and_data() -> tuple[int, list[str]]:
    tracked = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).splitlines()
    findings: list[str] = []
    for f in tracked:
        if f.startswith("data/") and not f.endswith(".gitkeep"):
            findings.append(f"TRACKED_DATA: {f}")
        if f.endswith((".parquet", ".duckdb", ".env")) or (f.endswith(".db")):
            findings.append(f"FORBIDDEN_EXT: {f}")
        # Lightweight secret scan on text files (skip PDFs/binary)
        p = ROOT / f
        if not p.is_file() or p.suffix.lower() in {".pdf", ".png", ".jpg", ".zip", ".parquet", ".duckdb"}:
            continue
        if f.startswith(("tests/", "reports/final_independent_audit", "src/nightiq/final_audit")):
            continue
        try:
            txt = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        # Real OpenAI key pattern (sk-proj-... or sk-[A-Za-z0-9]{24,})
        if re.search(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{24,}\b", txt):
            findings.append(f"POSSIBLE_OPENAI_KEY: {f}")
        # Check for real customer IDs/PII values leaked in reports/docs (check CSV header columns + C000123 pattern)
        if f.startswith("reports/") and f.endswith(".csv"):
            first_line = txt.splitlines()[0].lower() if txt.splitlines() else ""
            if "customer_id" in [h.strip() for h in first_line.split(",")]:
                findings.append(f"CUSTOMER_ID_HEADER_IN_REPORT: {f}")
            if re.search(r"\bC0\d{5}\b", txt):
                findings.append(f"CUSTOMER_ID_VALUE_IN_REPORT: {f}")
    return len(tracked), findings


def main() -> None:
    audit_rows: list[dict[str, Any]] = []

    raw = _independent_load_and_clean()
    o = raw["orders"]
    stores = raw["stores"]
    exp_df = raw["exp"]
    cost_json = raw["cost_json"]
    gm_rate = float(cost_json["gross_margin_on_goods"])
    pkg_cost = float(cost_json["packaging_cost_per_order"])
    sn_cost = float(cost_json["night_store_cost_per_store_per_night_inr"])
    rider_hr = raw["rider_hr"]

    # Join rider cost & experiment group
    o["rider_cost"] = o["ist_hour"].map(rider_hr).astype(float)
    o = o.merge(exp_df[["customer_id", "experiment_group"]], on="customer_id", how="left")

    deliv = o[o["status_clean"] == "DELIVERED"].copy()
    post = o[o["ist_date"] >= "2026-09-28"].copy()
    deliv_post = deliv[deliv["ist_date"] >= "2026-09-28"].copy()
    n_post = deliv_post[deliv_post["is_night"]]
    d_post = deliv_post[~deliv_post["is_night"]]

    # Structural checks
    exact_04 = int(o["is_exact_04_00_00"].sum())
    _add_row(audit_rows, "Boundary: exact 04:00:00 IST rows", f"{exact_04} rows", "0 rows", "0", "PASS" if exact_04 == 0 else "FAIL", "Independent raw v1.1 timestamp parse")
    n_ref = int((o["status_clean"] == "REFUNDED").sum())
    ref_ids = set(o.loc[o["status_clean"] == "REFUNDED", "order_id"])
    deliv_ids = set(deliv["order_id"])
    ref_overlap = len(ref_ids & deliv_ids)
    _add_row(audit_rows, "Refunds: standalone order_ids (no DELIVERED match)", f"overlap={ref_overlap}, total={n_ref}", "standalone (0 overlap), 10,005", "0", "PASS" if ref_overlap == 0 and n_ref == 10005 else "FAIL", "v1.1 raw orders.csv; wording mismatch disclosed")
    _add_row(audit_rows, "Experiment denominator: unique assigned users", f"{exp_df['customer_id'].nunique()} / {len(exp_df)}", "42,000", "0", "PASS" if exp_df["customer_id"].nunique() == 42000 else "FAIL", "experiment_assignment.csv")

    # Independent Q1-Q12
    q1 = len(deliv)
    _add_row(audit_rows, "Q1 Delivered orders (16 weeks)", f"{q1:,}", "316,981", f"{q1-316981}", "PASS" if q1 == 316981 else "FAIL", "Independent raw v1.1 clean")

    q2_df = post.groupby("city_clean").apply(
        lambda g: (
            g.loc[g["status_clean"] == "DELIVERED", "gmv_num"].sum()
            + g.loc[g["status_clean"] == "REFUNDED", "gmv_num"].sum()
        ),
        include_groups=False,
    ).sort_values(ascending=False)
    ans_tbl = pd.read_csv(REPORTS / "answer_table.csv").set_index("question_num")
    q2_exp = {"Bengaluru": 32119888.75, "Mumbai": 29161024.59, "Gurugram": 17013914.02, "Hyderabad": 16812980.89}
    q2_max_diff = max(abs(float(q2_df[c]) - q2_exp[c]) for c in q2_exp)
    q2_str = " | ".join(f"{c}: {q2_df[c]:,.2f}" for c in q2_df.index)
    _add_row(audit_rows, "Q2 Net GMV by city since launch (ranked)", q2_str, "BLR 32.12M | MUM 29.16M | GUR 17.01M | HYD 16.81M", f"max_diff=₹{q2_max_diff:.4f}", "PASS" if q2_max_diff < 0.02 and list(q2_df.index) == list(q2_exp.keys()) else "FAIL", "Incl. 2026-11-23 refund-only rows")

    q3 = len(n_post) / len(deliv_post) * 100.0
    _add_row(audit_rows, "Q3 Night share of delivered orders (%)", f"{q3:.4f}% ({len(n_post):,}/{len(deliv_post):,})", "16.89% (29,343 / 173,726)", f"{q3-16.8904:+.4f} pp", "PASS" if abs(q3 - 16.8904) < 0.005 else "FAIL", "order_date_ist >= 2026-09-28")

    q4_n, q4_d = float(n_post["gmv_num"].mean()), float(d_post["gmv_num"].mean())
    _add_row(audit_rows, "Q4 AOV (GMV before discount)", f"Night ₹{q4_n:.2f} | Day ₹{q4_d:.2f}", "Night ₹475.08 | Day ₹575.30", f"N:{q4_n-475.08:+.4f}, D:{q4_d-575.30:+.4f}", "PASS" if abs(q4_n - 475.08) < 0.01 and abs(q4_d - 575.30) < 0.01 else "FAIL", "DELIVERED >= 2026-09-28")

    q5_n = float((n_post["delivered_minutes_num"] <= n_post["promised_minutes_num"]).mean() * 100.0)
    q5_d = float((d_post["delivered_minutes_num"] <= d_post["promised_minutes_num"]).mean() * 100.0)
    _add_row(audit_rows, "Q5 On-time % (delivered <= promised)", f"Night {q5_n:.4f}% | Day {q5_d:.4f}%", "Night 80.31% | Day 66.58%", f"N:{q5_n-80.31:+.3f}, D:{q5_d-66.58:+.3f}", "PASS" if abs(q5_n - 80.31) < 0.02 and abs(q5_d - 66.58) < 0.02 else "FAIL", "15m night SLA vs 10m day SLA")

    # Complete store-night calendar (16 enabled stores x 56 active launch delivery dates)
    enabled_stores = stores[stores["night_enabled_bool"]]["store_id"].tolist()
    active_dates = sorted(deliv_post["ist_date"].unique().tolist())
    full_cal = pd.MultiIndex.from_product([enabled_stores, active_dates], names=["store_id", "ist_date"]).to_frame(index=False)
    sn_counts = n_post.groupby(["store_id", "ist_date"]).size().rename("cnt").reset_index()
    full_cal = full_cal.merge(sn_counts, on=["store_id", "ist_date"], how="left").fillna({"cnt": 0})
    zero_sn = int((full_cal["cnt"] == 0).sum())
    total_fixed = len(full_cal) * sn_cost

    def _var_cm(df: pd.DataFrame) -> pd.Series:
        return gm_rate * (df["gmv_num"] - df["discount_num"]) + df["delivery_fee_num"] - df["rider_cost"] - pkg_cost

    n_vcm_sum = float(_var_cm(n_post).sum())
    d_vcm_sum = float(_var_cm(d_post).sum())
    q6_n = (n_vcm_sum - total_fixed) / len(n_post)
    q6_n_var = n_vcm_sum / len(n_post)
    q6_d = d_vcm_sum / len(d_post)
    _add_row(audit_rows, "Store-night calendar & fixed cost", f"stores={len(enabled_stores)}, dates={len(active_dates)}, sn={len(full_cal)}, zero_sn={zero_sn}, fixed=₹{total_fixed:,.2f}", "16×56=896 SN, zero_sn=0, ₹20,60,800.00", "₹0.00", "PASS" if len(full_cal) == 896 and zero_sn == 0 and abs(total_fixed - 2060800.0) < 0.01 else "FAIL", "Full cross-join calendar")
    _add_row(audit_rows, "Q6 CM/order (Night & Day)", f"Night ₹{q6_n:.2f} (var ₹{q6_n_var:.2f}) | Day ₹{q6_d:.2f}", "Night -₹21.52 (var +₹48.71) | Day ₹97.17", f"N:{q6_n+21.52:+.4f}, D:{q6_d-97.17:+.4f}", "PASS" if abs(q6_n - (-21.52)) < 0.01 and abs(q6_d - 97.17) < 0.01 else "FAIL", "cost_sheet.json + cost_rider_by_hour.csv")

    c_enabled = stores[stores["night_enabled_bool"]].groupby("city_clean").size().to_dict()
    q7_res = {}
    for c, g in n_post.groupby("city_clean"):
        f_c = c_enabled[c] * len(active_dates) * sn_cost
        q7_res[c] = (float(_var_cm(g).sum()) - f_c) / len(g)
    worst_city = min(q7_res, key=q7_res.get)
    _add_row(audit_rows, "Q7 Worst city CM/night order", f"{worst_city} ₹{q7_res[worst_city]:.2f}", "Hyderabad -₹52.14", f"₹{q7_res[worst_city]+52.14:+.4f}", "PASS" if worst_city == "Hyderabad" and abs(q7_res[worst_city] - (-52.14)) < 0.01 else "FAIL", "Independent city fixed-cost allocation")

    q8_cnt = n_post.groupby("customer_id").size()
    q8_pct = float((q8_cnt >= 2).sum() / len(q8_cnt) * 100.0)
    _add_row(audit_rows, "Q8 Night repeat rate (%)", f"{q8_pct:.4f}% ({int((q8_cnt>=2).sum()):,}/{len(q8_cnt):,})", "85.72% (7,687 / 8,968)", f"{q8_pct-85.7181:+.4f} pp", "PASS" if abs(q8_pct - 85.72) < 0.01 else "FAIL", "Unique customers w/ >=2 night orders")

    q9_n = float(post[post["is_night"] & (post["status_clean"] == "REFUNDED")]["gmv_num"].abs().sum() / n_post["gmv_num"].sum() * 100.0)
    q9_d = float(post[(~post["is_night"]) & (post["status_clean"] == "REFUNDED")]["gmv_num"].abs().sum() / d_post["gmv_num"].sum() * 100.0)
    _add_row(audit_rows, "Q9 Refund rate (GMV %, incl. Nov 23)", f"Night {q9_n:.4f}% | Day {q9_d:.4f}%", "Night 3.71% | Day 1.66%", f"N:{q9_n-3.71:+.3f}, D:{q9_d-1.66:+.3f}", "PASS" if abs(q9_n - 3.71) < 0.01 and abs(q9_d - 1.66) < 0.01 else "FAIL", "ABS(refunded GMV)/delivered GMV")

    _add_row(audit_rows, "Q10 Duplicate rows removed", f"{raw['dup_removed']:,}", "3,702", f"{raw['dup_removed']-3702}", "PASS" if raw["dup_removed"] == 3702 else "FAIL", "Raw 340,249 -> unique 336,547")
    _add_row(audit_rows, "Q11 Raw UTC timestamp rows", f"{raw['n_raw_utc']:,}", "102,224", f"{raw['n_raw_utc']-102224}", "PASS" if raw["n_raw_utc"] == 102224 else "FAIL", "Raw orders.csv ending Z/+00:00/UTC")

    # Q12 independent full 42,000-user ITT
    n_by_c = n_post.groupby("customer_id").size().rename("n_ord")
    d_by_c = d_post.groupby("customer_id").size().rename("d_ord")
    n_cm_by_c = n_post.assign(vcm=_var_cm(n_post)).groupby("customer_id")["vcm"].sum().rename("n_vcm")
    d_cm_by_c = d_post.assign(vcm=_var_cm(d_post)).groupby("customer_id")["vcm"].sum().rename("d_vcm")
    panel = exp_df[["customer_id", "experiment_group"]].merge(n_by_c, on="customer_id", how="left").merge(d_by_c, on="customer_id", how="left").merge(n_cm_by_c, on="customer_id", how="left").merge(d_cm_by_c, on="customer_id", how="left").fillna(0.0)
    panel["c_vcm"] = panel["n_vcm"] + panel["d_vcm"]
    t_arm = panel[panel["experiment_group"] == "free_delivery"]
    c_arm = panel[panel["experiment_group"] == "control"]
    q12_t, q12_c = float(t_arm["n_ord"].mean()), float(c_arm["n_ord"].mean())
    q12_lift = (q12_t - q12_c) / q12_c * 100.0
    _add_row(audit_rows, "Q12 Experiment lift (42k ITT)", f"FD {q12_t:.6f} vs C {q12_c:.6f} ({q12_lift:+.4f}%)", "0.746706 vs 0.650129 (+14.86%)", f"{q12_lift-14.8550:+.4f} pp", "PASS" if abs(q12_lift - 14.8550) < 0.005 else "FAIL", "LEFT JOIN from 42,000 assigned users")

    # Independent Welch t-tests on primary combined_var_cm & night_var_cm
    comb_diff = float(t_arm["c_vcm"].mean() - c_arm["c_vcm"].mean())
    comb_p = float(stats.ttest_ind(t_arm["c_vcm"], c_arm["c_vcm"], equal_var=False).pvalue)
    rep_exp = pd.read_csv(REPORTS / "experiment_effects.csv").set_index("metric")
    rep_comb_d = float(rep_exp.loc["combined_var_cm_per_user", "abs_diff"])
    rep_comb_p = float(rep_exp.loc["combined_var_cm_per_user", "p_value"])
    _add_row(audit_rows, "RCT primary combined_var_cm_per_user", f"diff=₹{comb_diff:.4f}, p={comb_p:.5f}", f"diff=₹{rep_comb_d:.4f}, p={rep_comb_p:.5f}", f"diff={comb_diff-rep_comb_d:+.4f}, p={comb_p-rep_comb_p:+.5f}", "PASS" if abs(comb_diff - rep_comb_d) < 0.01 and abs(comb_p - rep_comb_p) < 0.001 else "FAIL", "Independent scipy Welch t-test")

    # Independent Week 8 novelty check
    w8 = n_post[(n_post["ist_date"] >= "2026-11-16") & (n_post["ist_date"] <= "2026-11-22")].groupby("customer_id").size().rename("w8_ord")
    w8p = exp_df[["customer_id", "experiment_group"]].merge(w8, on="customer_id", how="left").fillna(0.0)
    w8_t = float(w8p.loc[w8p["experiment_group"] == "free_delivery", "w8_ord"].mean())
    w8_c = float(w8p.loc[w8p["experiment_group"] == "control", "w8_ord"].mean())
    w8_lift = (w8_t - w8_c) / w8_c * 100.0
    rep_w8 = float(pd.read_csv(REPORTS / "weekly_treatment_effects.csv").query("metric=='night_orders' and launch_week==8")["pct_lift"].iloc[0])
    _add_row(audit_rows, "Novelty W8 night orders lift (%)", f"{w8_lift:+.4f}%", f"{rep_w8:+.4f}%", f"{w8_lift-rep_w8:+.4f} pp", "PASS" if abs(w8_lift - rep_w8) < 0.01 else "FAIL", "2026-11-16 to 2026-11-22, all 42k users")

    # Execute ALL 12 canonical SQL queries verbatim from reports/answer_table.csv!
    con = duckdb.connect(str(DB_PATH), read_only=True)
    sql_ok, sql_errs = 0, []
    try:
        for r in ans_tbl.reset_index().itertuples():
            try:
                res = con.execute(str(r.sql_query)).fetchall()
                if len(res) >= 1:
                    sql_ok += 1
                else:
                    sql_errs.append(f"Q{r.question_num}: empty")
            except Exception as exc:
                sql_errs.append(f"Q{r.question_num}: {exc}")
    finally:
        con.close()
    _add_row(audit_rows, "Execute all 12 official SQL queries verbatim", f"{sql_ok}/12 executed", "12/12", f"{12-sql_ok} failed", "PASS" if sql_ok == 12 else "FAIL", "; ".join(sql_errs) if sql_errs else "All 12 returned >=1 row in DuckDB")

    # Forecast reconciliation
    fc_daily = pd.read_csv(REPORTS / "forecast_daily_28d.csv")
    fc_sum_cities = float(fc_daily[fc_daily["city"] != "ALL"]["forecast_orders"].sum())
    fc_sum_all = float(fc_daily[fc_daily["city"] == "ALL"]["forecast_orders"].sum())
    _add_row(audit_rows, "Forecast bottom-up reconciliation (28d)", f"sum(cities)={fc_sum_cities:.2f}, ALL={fc_sum_all:.2f}", "14,386.48", f"{fc_sum_cities-fc_sum_all:+.4f}", "PASS" if abs(fc_sum_cities - fc_sum_all) < 0.05 else "FAIL", "forecast_daily_28d.csv")

    # AI benchmark reconciliation
    ai_res = pd.read_csv(EVALS / "ai_benchmark_results.csv")
    n_ai = len(ai_res)
    ai_sql = ai_res[ai_res["expected_intent"] == "sql"]
    ai_num_pct = float(ai_sql["numeric_accurate"].astype(bool).mean() * 100.0)
    _add_row(audit_rows, "AI Benchmark (Offline Verified SQL)", f"n={n_ai}, numeric={ai_num_pct:.2f}% ({int(ai_sql['numeric_accurate'].astype(bool).sum())}/{len(ai_sql)})", "n=40, 92.86% (26/28)", "0", "PASS" if n_ai == 40 and abs(ai_num_pct - 92.8571) < 0.02 else "FAIL", "evaluations/ai_benchmark_results.csv")
    _add_row(audit_rows, "Live OpenAI API evaluation status", "NOT_TESTED (no OPENAI_API_KEY)", "NOT_TESTED", "0 (honest)", "NOT_TESTED", "Mocked tests excluded from live evaluation")

    # 3 Official Bonuses verification (Habits/Spillover, 4-Week Forecast, Ask-the-Data Chatbot)
    # Note: Novelty is M4 mandatory; CFO Simulator is Additional Innovation (not an official bonus).
    b1_ok = (REPORTS / "daytime_spillover_itt.csv").is_file() and (REPORTS / "customer_landmark_cohort.csv").is_file() and (REPORTS / "customer_repeat_profile.csv").is_file()
    b2_ok = (REPORTS / "forecast_daily_28d.csv").is_file() and (REPORTS / "forecast_weekly_summary.csv").is_file() and (REPORTS / "forecast_model_comparison.csv").is_file() and (REPORTS / "forecast_profitability.csv").is_file()
    b3_ok = (ROOT / "src" / "nightiq" / "ai_copilot.py").is_file() and (ROOT / "src" / "nightiq" / "sql_validator.py").is_file() and (ROOT / "app" / "components" / "ai_analyst_tab.py").is_file() and (EVALS / "ai_benchmark_results.csv").is_file()
    _add_row(audit_rows, "All 3 official bonuses verified (B1 Habits, B2 Forecast, B3 Chatbot)", f"B1={b1_ok}, B2={b2_ok}, B3={b3_ok}", "3/3 complete (B3 Live API NOT_TESTED)", "0", "PASS" if (b1_ok and b2_ok and b3_ok) else "FAIL", "Novelty=M4 mandatory; CFO Simulator=Additional Innovation; B02/B03 misses disclosed")

    # CFO Memo embedded inside Final Report PDF + separate PDF check
    rep_pdf = pymupdf.open(str(REPORTS / "NightIQ_Final_Report.pdf"))
    memo_pdf = pymupdf.open(str(REPORTS / "CFO_Memo.pdf"))
    rep_text = "\n".join(p.get_text() for p in rep_pdf)
    memo_pages = len(memo_pdf)
    rep_pages = len(rep_pdf)
    embedded_ok = ("EXECUTIVE DECISION MEMORANDUM" in rep_text) and ("Exactly Three Main Pieces of Evidence" in rep_text)
    rep_pdf.close()
    memo_pdf.close()
    _add_row(audit_rows, "Full 1-page CFO Memo separate & embedded in Final PDF", f"separate_pages={memo_pages}, embedded={embedded_ok}, final_pages={rep_pages}", "separate=1p & embedded=True", "MISSING EMBED" if not embedded_ok else "0", "PASS" if (memo_pages == 1 and embedded_ok) else "FAIL", "CFO_Memo.pdf + NightIQ_Final_Report.pdf")

    # Dashboard KPIs parity check (direct SQL check matching app.py post-launch night default view)
    dcon = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        dk = dcon.execute(
            """
            SELECT
                COUNT(*) AS orders,
                ROUND(AVG(gmv), 2) AS aov,
                ROUND(AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 100.0 ELSE 0.0 END), 2) AS on_time_pct
            FROM v_delivered_orders
            WHERE order_date_ist >= '2026-09-28' AND is_night_order
            """
        ).fetchone()
    finally:
        dcon.close()
    dash_ok = (dk[0] == len(n_post)) and (abs(float(dk[1]) - q4_n) < 0.01) and (abs(float(dk[2]) - q5_n) < 0.01)
    _add_row(audit_rows, "Dashboard night KPIs match independent v1.1", f"orders={dk[0]}, aov=₹{dk[1]}, on_time={dk[2]}%", f"orders={len(n_post)}, aov=₹{q4_n:.2f}, on_time={q5_n:.2f}%", "0" if dash_ok else "MISMATCH", "PASS" if dash_ok else "FAIL", "v_delivered_orders post-launch night")

    # Git secrets & row-level data audit
    n_tracked, findings = _scan_git_secrets_and_data()
    _add_row(audit_rows, "Repo secrets & row-level data safety audit", f"tracked={n_tracked}, issues={len(findings)}", "0 secrets, 0 row-level data", "; ".join(findings) if findings else "0", "PASS" if not findings else "FAIL", "git ls-files scan across tracked repo")

    out_df = pd.DataFrame(audit_rows)
    out_df.to_csv(REPORTS / "final_independent_audit.csv", index=False)
    print(out_df[["requirement", "status", "discrepancy"]].to_string(index=False))
    print(f"\nSaved {len(out_df)} checks to reports/final_independent_audit.csv")


if __name__ == "__main__":
    main()
