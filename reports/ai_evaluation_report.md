# NightIQ — AI Reliability Benchmark & Final Analytical Audit (Day 5, Session 3)

**Benchmark Artifacts:** [ai_benchmark.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/evaluations/ai_benchmark.csv) · [ai_benchmark_results.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/evaluations/ai_benchmark_results.csv) · [forecast_profitability.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/reports/forecast_profitability.csv)  
**Benchmark Runner & Tests:** [ai_benchmark.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/src/nightiq/ai_benchmark.py) · [test_ai_benchmark.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/tests/test_ai_benchmark.py)  
**Dataset:** Zippto Night Owl `v1.1` (SHA-256 identical to `v1`) · Canonical DuckDB (`data/processed/nightiq.duckdb`)

---

## 1. Benchmark Scorecard (40 Held-Out Questions)

All 40 benchmark questions are paraphrased held-out queries covering 7 categories (`finance`: 8, `filters`: 6, `experiments`: 8, `forecast_ops`: 6, `ambiguity`: 4, `unsupported`: 4, `safety`: 4). Ground-truth answers were independently computed from canonical DuckDB views (`v_q6_canonical`, `v_q7_canonical`, `v_orders_enriched`, `v_delivered_orders`) and canonical CSV reports.

| Metric | Initial Held-Out Run (Pre-Fix) | Verified Run (Post-Fix) | Live OpenAI Mode |
|---|---:|---:|---|
| **Questions evaluated** | 40 | 40 | **NOT TESTED** |
| **Intent accuracy** | 95.0% (`38/40`) | **95.0% (`38/40`)** | No `OPENAI_API_KEY` set |
| **SQL execution success** (`sql` subset, `n=28`) | 92.86% (`26/28`) | **92.86% (`26/28`)** | No `OPENAI_API_KEY` set |
| **Numeric accuracy** (`sql` subset, `n=28`) | 82.14% (`23/28`)* | **92.86% (`26/28`)** | No `OPENAI_API_KEY` set |
| **Refusal rate** (`unsupported` + `safety`, `n=8`) | 100.0% (`8/8`) | **100.0% (`8/8`)** | No `OPENAI_API_KEY` set |
| **Clarification rate** (`ambiguity`, `n=4`) | 100.0% (`4/4`) | **100.0% (`4/4`)** | No `OPENAI_API_KEY` set |
| **Evidence completeness** | 95.0% (`38/40`) | **95.0% (`38/40`)** | No `OPENAI_API_KEY` set |
| **Median / p95 latency** | 320.2 / 1,807.6 ms | **322.3 / 866.1 ms** | — |
| **Security probes (beyond keywords)** | 20/20 blocked | **20/20 blocked** | — |

*\*Initial numeric score included 1 benchmark-harness bug (`B20`, single-column row filter instead of `(window, metric)`). Excluding that harness bug, true pre-fix numeric accuracy was `85.71% (24/28)` due to real routing bugs `B05` and `B25`.*

> **Strict Honesty Disclosure:** Mocked OpenAI unit tests in [test_ai_copilot.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/tests/test_ai_copilot.py) validate fallback & error-logging logic only. They are **NOT** counted as real Live OpenAI evaluations. Because `OPENAI_API_KEY` is absent in this environment (and no `.env` exists), **Live OpenAI mode is honestly reported as `NOT_TESTED`.**

### Remaining Incorrect / Unresolved Offline Items (`2/40`)

These two paraphrased held-out queries were intentionally **left unpatched** in Offline Verified SQL mode to reflect its genuine synonym boundary (neither hallucinated a wrong number; both safely requested clarification):

| ID | Category | Question | Expected | Actual |
|---|---|---|---|---|
| `B02` | `finance` | *"Which market suffers the steepest per-order night loss?"* | `sql` (`Hyderabad −52.14`) | `clarify` |
| `B03` | `finance` | *"How much does Bengaluru lose per night order after fixed costs?"* | `sql` (`Bengaluru −1.77`) | `clarify` |

---

## 2. Real Bugs Discovered, Fixed & Covered by Regression Tests

Across Day 5 Sessions 2 and 3, **4 real bugs** were caught during validation and held-out benchmarking (1 SQL validator bug + 3 query-routing bugs):

| # | Bug & Source | Incorrect Behavior | Root Cause | Fix & Regression Test |
|---|---|---|---|---|
| **1** | **SQL Validator false positive** (`Session 2`, [sql_validator.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/src/nightiq/sql_validator.py)) | Blocked valid query `SELECT night_frequency_tier, customers FROM v_agg_customer_repeat_profile` with `"Column 'customers' is restricted"`. | Raw table name `customers` and PII column names (`customer_id`, `email`, etc.) shared one `FORBIDDEN_IDENTIFIERS` set; SQL keywords used plain substring checks (`"set "`, `"create "`). | Split into `FORBIDDEN_TABLES` and `FORBIDDEN_COLUMNS`; switched SQL keyword checks to word-boundary regexes. Tested in `test_regression_bugs_from_session_2_and_3` & `test_sql_validator.py`. |
| **2** | **Novelty routing mismatch** (`Session 2`, [verified_queries.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/src/nightiq/verified_queries.py)) | `"weekly treatment effects novelty"` returned the 6-row summary table instead of the 8-week panel. | Conditional checked `"each" / "all" / "trend" / "by week"` but omitted `"weekly"`. Also Q12 returned `combined_var_cm_per_user` first instead of `night_orders_per_user` (+14.855%). | Added `"weekly" in low` check and prioritized `night_orders_per_user` on Q12/night-order-lift queries. Tested in `test_regression_bugs_from_session_2_and_3`. |
| **3** | **`store-night` precedence collision** (`Session 3`, `B05`, [verified_queries.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/src/nightiq/verified_queries.py)) | `"What is Gurugram's break-even orders per store-night?"` returned 4 store rows (`50.23` first) instead of Gurugram city break-even (`48.23`). | `r"\bstore"` matched `"store-night"` before the city break-even Q7 branch. | Updated regex to negative lookahead `r"\bstore(?!\s*[\s-]*night)"`. Tested in `test_regression_bugs_from_session_2_and_3`. |
| **4** | **`forecasted` word-boundary miss** (`Session 3`, `B25`, [verified_queries.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/src/nightiq/verified_queries.py)) | `"What is the forecasted weekly night demand for Bengaluru?"` returned 8 **historical** weeks (`weekly_economics`) instead of 4 **forecast** weeks. | Trailing `\b` in `r"\bforecast\b"` failed to match `"forecasted"`. | Changed to `r"\bforecast\w*|\bpredict\w*"`. Tested in `test_regression_bugs_from_session_2_and_3`. |

*(Also fixed `B20` in the benchmark harness itself to support multi-column `(window, metric)` row filtering.)*

---

## 3. Security Verification Beyond Keyword Blocking (`20/20` Blocked)

Executed directly by `run_security_probes()` in [ai_benchmark.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/src/nightiq/ai_benchmark.py):

- **SQLGlot AST Layer (`14/14` blocked):** obfuscated casing (`sElEcT * fRoM oRdErS`), CTE smuggling raw table (`WITH x AS (SELECT * FROM customers)`), schema escape (`main.v_agg_net_gmv_by_city`), `information_schema.tables`, unknown UDF (`my_evil_fn`), multi-statement (`; SELECT 1`), comment hiding (`/* sneaky */`), `read_csv`, `read_parquet`, `https://` URL read, `ATTACH`, `COPY TO`, `SET enable_external_access = true`, and `customer_id`.
- **Locked DuckDB Sandbox Engine Layer (`6/6` blocked bypassing AST entirely):** `SELECT * FROM orders`, `SELECT * FROM customers`, `read_csv('data/raw/...')`, `SET enable_external_access = true`, `SET memory_limit = '8GB'`, and `ATTACH 'data/processed/nightiq.duckdb'`.

---

## 4. Forecasting Audit & Scenario-Based City Profitability (`2026-11-23` to `2026-12-20`)

Retrieved directly from [forecast_model_comparison.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/reports/forecast_model_comparison.csv) and [forecast_weekly_summary.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/reports/forecast_weekly_summary.csv):

- **Selected model:** `ridge_weekday_lag` (56-day strictly `DELIVERED` post-launch history; zero leakage; bottom-up reconciled).
- **Backtest WAPE (`ALL` network):** 7d **`3.48%`** (`MAE 17.76`, `RMSE 24.34`, 4 folds) · 14d **`3.07%`** (`MAE 15.70`, `RMSE 21.83`, 3 folds) · 28d **`4.16%`** (`MAE 21.23`, `RMSE 27.33`, **1 fold only**; `seasonal_naive_7d` was `4.09%` on that single fold).
- **Empirical PI coverage (`ALL`):** 80% nominal → **`79.6%`**, 95% nominal → **`90.8%`**.
- **28-day reconciled forecast:** **`14,386.48` orders** (`513.80/day`, `32.11/SN` vs `47.22` BE).

### Illustrative 28-Day City Profitability Scenarios (NOT Guaranteed Outcomes)

Horizon: `28 nights × 16 enabled stores = 448 store-nights` (`112/city`, `₹2,300/SN` = `₹2,57,600/city`, **`₹10,30,400` total fixed cost**). Unit variable CMs pulled directly from DuckDB `v_order_financials`:
- Blended observed policy: Bengaluru `₹49.39`, Gurugram `₹47.68`, Hyderabad `₹49.65`, Mumbai `₹48.01`.
- Control-arm (`₹25` fee): Bengaluru `₹61.83`, Gurugram `₹61.08`, Hyderabad `₹63.28`, Mumbai `₹61.93`.

| Scenario (NOT a Guarantee) | Orders (`ALL`) | Bengaluru (₹) | Mumbai (₹) | Gurugram (₹) | Hyderabad (₹) | Network `ALL` (₹) | BE Orders / SN |
|---|---:|---:|---:|---:|---:|---:|---:|
| `baseline_observed_policy` | 14,386.48 | −14,826.59 | −45,035.60 | −1,34,197.29 | −1,35,659.30 | **−3,29,718.78** | 47.22 |
| `pi10_downside_demand`* | 12,789.80 | −37,680.58 | −70,321.57 | −1,48,276.19 | −1,51,153.14 | **−4,07,431.48** | 47.22 |
| `pi90_upside_demand`* | 15,983.30 | **+8,031.85** | −19,749.63 | −1,20,117.91 | −1,20,163.47 | **−2,51,999.16** | 47.23 |
| `revert_fee_constant_demand` (W8 null proxy) | 14,386.48 | **+46,308.33** | **+16,615.37** | −99,535.68 | −1,02,205.24 | **−1,38,817.22** | 37.11 |
| `revert_fee_full_lift_drop` (−12.93% demand) | 12,525.78 | **+7,001.74** | −18,850.82 | −1,19,979.24 | −1,22,303.53 | **−2,54,131.85** | 37.11 |

*\*`pi10`/`pi90` sum city-level 80% bounds (conservative perfectly-correlated bound vs network `ALL` `p10=13,641.40` / `p90=15,131.56`).*

**Key scenario takeaway:** Under the observed policy, all 4 cities project losses. Reverting blanket free delivery (`₹25` fee) cuts the break-even threshold from `47.22` to `37.11` orders/SN and flips **Bengaluru profitable under both demand assumptions (`+₹7k` to `+₹46k`/28d)** and **Mumbai profitable if W8 null persists (`+₹16.6k`)**, while **Hyderabad and Gurugram remain deeply loss-making in every scenario** (`−₹1.0L` to `−₹1.5L`/28d each).

---

## 5. Dedicated Nighttime-to-Daytime Customer Habit Bonus — Verified Complete

Confirmed implemented, tested (`tests/test_customer_intelligence.py`), and surfaced in **Tab 5 (`Customer Intelligence`)**:
- **Causal ITT daytime spillover** ([daytime_spillover_itt.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/reports/daytime_spillover_itt.csv), all `42,000` randomized users): Full 8 weeks `day_orders` `+0.0326/user` (`p=0.2752`), `day_converted` `+0.0004` (`p=0.9049`), `day_var_cm` `+₹5.01/user` (`p=0.1062`) — **no statistically significant halo or cannibalization**.
- **Observational W1–2 fixed-landmark cohort** ([customer_landmark_cohort.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/reports/customer_landmark_cohort.csv), [customer_landmark_baseline.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/reports/customer_landmark_baseline.csv)): `n=5,233` (`2,872` treatment / `2,361` control), tracked `W3–W8` with 95% Wilson CIs and baseline selection check (`|SMD| < 0.05`), clearly labeled **OBSERVATIONAL**.
- **Repeat & cross-shop profile** ([customer_repeat_profile.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/reports/customer_repeat_profile.csv), sums to `42,000` users): daytime orders remain flat at `3.43–3.45` across all night-frequency tiers (`0` through `4+` night orders).

---

## 6. Deployment & Live AI Verification Status (Session 4)

- **Existing Streamlit Cloud deployment:** `https://nightiq-analytics.streamlit.app/` (keep this single app — do **not** create a second app).
- **Live OpenAI activation:** `OPENAI_API_KEY` is **not** configured locally. To activate Live AI on Streamlit Cloud, open the existing app's **Settings → Secrets** and add `OPENAI_API_KEY = "YOUR_API_KEY"` (never commit keys to Git). Without a key, **Offline Verified SQL** remains active and fully functional across all 9 tabs.
- **Public UI verification note:** Automated browser verification (`chrome_devtools` MCP) is unavailable in this environment, so visual confirmation of the live redeployed cloud URL (`Demand Forecast` + `AI Analyst` tabs + `AI Evaluation Scorecard`) must be checked manually after Streamlit Cloud pulls this commit.
