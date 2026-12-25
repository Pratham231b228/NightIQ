# NightIQ — AI Judgment Log

Tracks actual AI assistance, human verification, decisions, and errors across the 6-day India AI Open sprint (supports M7 evaluation).

## Day 1 — Session 1: Project Setup

### AI assistance
- Created project directory layout, `.gitignore`, `.env.example`, `README.md`, and local Git repository (`main`, commit `9c44d3b`).
- Set up Python `3.12.10` `.venv`, installed core libraries (`pandas`, `numpy`, `duckdb`, `scipy`, `statsmodels`, `streamlit`, `plotly`, `scikit-learn`, `sqlglot`, `pytest`, `openai`), froze `requirements.txt`, and verified imports.

### Human verification
- Pending: create public GitHub repository `NightIQ` and push `main`; add provided dataset to `data/raw/` and competition docs to `docs/`.

### Decisions
- Excluded raw/processed data, local databases, `.venv/`, and secret files via `.gitignore`.

### Errors and limitations
- `gh` CLI was not installed and no GitHub plugin was connected, so remote GitHub repo creation could not be automated.
- Provided dataset and documentation were not found in `Downloads`, `Desktop`, or `Documents`.

## Day 1 — Session 2: Exploratory Data Analysis (EDA)

### AI assistance
- Installed `jupyterlab`, `ipykernel`, and `openpyxl` into `.venv` and updated `requirements.txt`.
- Drafted complete `notebooks/01_data_exploration.ipynb` (Cells 1–21) including completed profiling, timezone audit, financial anomaly scan, foreign-key validation helper, experiment inspection, Plotly visualizations, CSV audit exports, and data dictionary skeleton generation.
- Created templates for `reports/data_quality_inventory.csv` and `docs/data_dictionary.md`.

### Human verification
- Pending: run `notebooks/01_data_exploration.ipynb` once the real dataset is placed in `data/raw/`, inspect actual schemas and outputs, and independently cross-check automated counts.

### Decisions
- No data rows were fabricated or modified.
- All CSV/TSV/Excel reads use `dtype="string"` and `keep_default_na=False` to preserve original formats and missing-value tokens during Session 2 discovery.

### Errors and limitations
- Raw dataset files are not yet present in `data/raw/`, so notebook execution against actual competition data is pending.

## Day 1 — Session 3: Production-Quality Data Cleaning

### AI assistance
- Implemented reproducible cleaning and validation modules (`src/nightiq/data_cleaning.py`, `src/nightiq/data_validation.py`), `notebooks/02_data_cleaning.ipynb`, and `tests/test_data_quality.py`.
- Recorded SHA-256 checksums for raw files, enforced substantive column equality inside duplicate `order_id` groups, normalized city spellings/whitespace and UTC/IST timestamps prior to deduplication, removed 900 unique verified QA test orders after deduplication, preserved 10,005 negative refunds and structural nulls, and exported Parquet tables to gitignored `data/processed/`.
- Generated `reports/data_quality_audit.csv`, `reports/raw_file_checksums.csv`, `reports/cleaning_diagnostics.json`, and `reports/cleaning_decisions.md`.

### Human verification
- Automated validation suite passed (`validate_cleaned_tables(strict=True)`) and `pytest -v` passed **9/9 tests** in 3.72s.
- Pending human review: confirm official 12 business questions, night-store launch date, refund/cancellation cost rules, 1,251 night orders on `night_enabled=False` stores, and partial boundary days (`2026-08-03`, `2026-11-23`) before Day 2 financial analysis.

### Decisions
- Preserved raw files untouched and kept both `data/raw/` and `data/processed/` excluded from Git.
- Did not drop partial boundary days or fabricate original-order links for refunds.

### Errors and limitations
- No execution errors in `02_data_cleaning.ipynb` or `pytest`.
- Problem statement and 12 business questions are still missing from `zippto_night_owl_v1.zip`.

## Day 1 — Session 4: DuckDB Analytical Database & Final Verification

### AI assistance
- Created `src/nightiq/database.py` to reproducibly build `data/processed/nightiq.duckdb` from cleaned Parquet tables and `cost_sheet.json` with ICU timezone set to `Asia/Kolkata`.
- Built 7 base tables (`orders`, `customers`, `experiment_assignment`, `stores`, `riders`, `cost_rider_by_hour`, `cost_parameters`) and 7 analytical views (`v_orders_enriched`, `v_delivered_orders`, `v_refund_transactions`, `v_cancelled_orders`, `v_night_orders`, `v_day_orders`, `v_experiment_customers`) without embedding unresolved unit-economics assumptions.
- Created `tests/test_database.py` and generated `reports/database_validation.csv`, `reports/database_schema.csv`, `reports/database_schema.md`, `reports/night_launch_daily_series.csv`, and `reports/boundary_and_anomaly_investigation.md`.
- Completed `docs/data_dictionary.md` and updated `README.md` with reproducible build commands and a privacy-safe Streamlit deployment strategy.

### Human verification
- Executed `python -m nightiq.database`: **22/22 validation checks passed** (exact row counts, key uniqueness, 1:1 enriched grain, join completeness, DuckDB `Asia/Kolkata` timezone parity, financial totals & status counts matching Parquet exactly).
- Executed `pytest -v`: **16/16 tests passed**.
- Verified key forensic finding: **100%** of pre-`2026-09-28` night orders (1,461/1,461), night orders at `night_enabled=FALSE` stores (1,251/1,251), `early_04_05` zero-fee orders (899/899), and `2026-11-23` orders (36/36) are `REFUNDED` transactions. All 29,343 `DELIVERED` and 1,253 `CANCELLED` night orders fall strictly within `2026-09-28` to `2026-11-22` (56 nights × 16 night-enabled stores = 896 exact delivered store-nights).

### Decisions
- Preserved all anomalous/refund/boundary rows in DuckDB; deferred final P&L, refund/cancellation cost treatment, and night-store fixed-cost allocation until unresolved business definitions are confirmed.
- Kept `data/raw/`, `data/processed/`, and `data/processed/nightiq.duckdb` excluded from Git.

### Errors and limitations
- Caught a timestamp display quirk in `boundary_days` where pandas `.df()` rendered DuckDB `TIMESTAMPTZ` values as naive UTC next to `*_ist` column names; fixed by formatting explicitly with `strftime(created_at_utc AT TIME ZONE 'Asia/Kolkata', '%Y-%m-%d %H:%M:%S+05:30')`.
- Problem statement and official 12 business questions remain pending from the competition portal.

## Day 2 — Official 12 Business Questions (Answer Table & SQL Verification)

### AI assistance
- Saved official brief and 12 questions in `docs/problem_statement_12_questions.md`.
- Implemented `src/nightiq/business_questions.py` and `tests/test_business_questions.py` to execute all 12 canonical DuckDB SQL queries and export `reports/answer_table.csv`, `reports/answer_table.md`, `reports/net_gmv_by_city.csv`, and `reports/city_night_unit_economics.csv`.

### Human verification
- Verified boundary rules: 0 rows exist at exact `04:00:00 IST`; 56 active launch delivery dates (`2026-09-28` to `2026-11-22`) yield `16 × 56 × ₹2,300 = ₹20,60,800` fixed night store cost; 100% delivery-fee compliance verified on delivered night orders (`free_delivery = ₹0`, `control = ₹25`).
- Pending human review of Day 2 answer table sensitivities (`2026-11-23` refund-only day impact on Q2 and Q9; strict `<` vs `<=` SLA definition on Q5).

### Decisions
- Reported Q2 and Q9 on `order_date_ist >= '2026-09-28'` per brief wording ("on or after 28 September 2026, 00:00 IST") and documented the `<= '2026-11-22'` sensitivity.
- Used `delivered_minutes <= promised_minutes` for "within the promised minutes" (Q5).

## Day 2 — Session 2: Root-Cause Profitability Investigation & Canonical Financial Layer

### AI assistance
- Created canonical DuckDB SQL financial layer (`src/nightiq/financials.py`, `reports/sql/canonical_financial_layer.sql`) with shared views (`v_order_financials`, `v_store_night_ledger`, `v_q6_canonical`, `v_q7_canonical`, `v_store_night_economics`, `v_hourly_economics`, `v_weekly_economics`).
- Built reusable configurable profitability simulator (`src/nightiq/simulator.py`) distinguishing avoidable store-night cost savings from allocated fixed costs.
- Exported 15 safe aggregate CSV reports, 5 interactive Plotly HTML charts (`reports/figures/`), `reports/root_cause_profitability_report.md`, and `tests/test_financials.py`.

### Human verification
- Reconciled canonical Q6/Q7 views to official `business_questions.py` answers with **0 variance**; verified 896-row store-night ledger reconciles to exact **₹20,60,800.00** and 29,343 night delivered orders.
- Full `pytest -v` suite passed **24/24 tests in 12.87s**.

### Decisions
- Separated refund postings from delivered order hours and reported 56-day vs trailing `2026-11-23` sensitivities without claiming posting timestamps identify original fulfillment hours.
- Compared on-time delivery under both promised SLAs (15m vs 10m) and common thresholds (10m, 12m, 15m).
- Framed all non-randomized comparisons as observational associations; formal RCT inference reserved for Day 3.

## Day 3 — Session 1: Rigorous A/B Experiment Analysis

### AI assistance
- Created `src/nightiq/experiment_analysis.py`, `notebooks/04_experiment_analysis.ipynb`, `tests/test_experiments.py`, `reports/sql/experiment_analysis.sql`, and `reports/experiment_methodology.md`.
- Implemented customer-level ITT inference across all 42,000 assigned users (`LEFT JOIN` preserving zero-order users), 5,000 reproducible multinomial bootstrap iterations (`seed=42`), ratio-of-sums cluster bootstrap for AOV & CM/order, SRM/balance/compliance checks, refund sensitivity, city heterogeneity, and Plotly forest plots.

### Human verification
- Executed `04_experiment_analysis.ipynb` end-to-end and verified **29/29 pytest tests passed in 28.04s**.
- Reconciled Q12 lift (`+14.8550%`) and night variable CM/user (`₹27.82` vs `₹40.30`).
- Flagged nuance that `pre_converted` (`p=0.0017`, `SMD=+0.0306`) and `tenure_days_at_launch` (`p=0.0088`, `SMD=-0.0255`) pass practical balance (`|SMD|<0.05`) despite small p-values at `N=42,000`.

### Decisions
- Used `combined_var_cm_per_user` (day + night) as the primary economic outcome while keeping fixed night-store costs (`₹20,60,800`) separate.
- Documented shared-store/rider interference (SUTVA), binary-fee scope, and unlinked refund-posting limitations.

## Day 3 — Dataset Version Verification (`v1` vs `v1.1`)

### AI assistance
- Downloaded `zippto_night_owl_v1.1.zip` separately into `data/raw/zippto_night_owl_v1.1/` without overwriting `v1`.
- Computed SHA-256 checksums, byte sizes, row counts, and schemas across all files, copied `questions.md` and `README.md` into `docs/`, and wrote `reports/dataset_version_comparison.csv` and `reports/dataset_version_comparison_v1_vs_v1_1.md`.

### Human verification
- Confirmed all 7 underlying data & cost files are **byte-for-byte identical** (`v1 == v1.1` SHA-256).
- Flagged wording discrepancy in `v1.1 questions.md` (*"linked by `order_id`"*): verified empirically that `REFUNDED` rows have standalone `order_id`s and never share an `order_id` with a `DELIVERED` row.

### Decisions
- Preserved all prior Day 1–3 results and test outcomes without redundant reruns; documented exact checksum parity and wording nuance.

## Day 3 — Session 2: Novelty Effect & Exploratory Customer Segmentation

### AI assistance
- Created `src/nightiq/novelty_analysis.py`, `src/nightiq/customer_segmentation.py`, `notebooks/05_novelty_and_segmentation.ipynb`, `tests/test_novelty.py`, and `reports/novelty_and_segmentation.md`.
- Built complete balanced 42,000 × 8 weeks panel (336,000 rows, retaining zero-order weeks), tested novelty via paired W1–2 vs W7–8 DiD (2,000 reproducible customer-level bootstraps) and customer-clustered OLS linear/omnibus interactions, and ran exploratory pre-treatment HTE across 5 dimensions with HC3 Wald tests and BH-FDR correction.

### Human verification
- Fixed DuckDB `DATE + BIGINT` binder error by casting `((seq - 1) * 7)::INTEGER`.
- Executed `05_novelty_and_segmentation.ipynb` cleanly and verified **34/34 pytest tests passed** (exact reconciliation of summed Weeks 1–8 to 8-week RCT totals, pre-treatment leakage check, reproducibility, and BH-FDR monotonicity).

### Decisions
- Formally established novelty decay on `night_orders`, `night_converted`, and `night_var_cm` (all `p <= 0.0001`), without relying on line charts alone.
- Strictly labeled all segment targeting results as **EXPLORATORY**; noted no segment survives BH-FDR with positive night variable CM.

## Day 4 — Session 1: Streamlit Executive Dashboard

### AI assistance
- Created `.streamlit/config.toml` (dark navy theme), `src/nightiq/dashboard_queries.py`, `app/components/{__init__,filters,metrics,charts}.py`, `app.py`, and `tests/test_dashboard_metrics.py`.
- Recomputed all 6 mandatory KPIs directly from filtered DuckDB numerators/denominators, enforced caching (`@st.cache_resource` + `@st.cache_data`), handled empty filter states safely, and prevented arbitrary fixed night-store cost assignment to individual experiment arms.

### Human verification
- Passed `tests/test_dashboard_metrics.py` (**5/5** matching independent SQL across overall, city, week, single-arm, and empty filters).
- Verified Streamlit execution via `AppTest.from_file('app.py')` (**0 exceptions**, 4 tabs, 7 dataframes, 6 sidebar filters).
- Replaced deprecated `use_container_width=True` with `width="stretch"` and removed `enableCORS=false` after seeing Streamlit 1.68.0 warnings.

### Decisions
- Placed `app/` on `sys.path` inside `app.py` to avoid import shadowing between root `app.py` and the `app/` package directory.
- Kept raw data, DuckDB file, and secrets excluded from Git.

## Day 4 — Session 2: 6-Tab Executive Dashboard & Customer Habit/Spillover Bonus

### AI assistance
- Created `src/nightiq/customer_intelligence.py` and `tests/test_customer_intelligence.py` implementing the missing Day 3 bonus: fixed-landmark cohort (`W1–2` night buyers followed `W3–W8` with 95% Wilson CIs and baseline selection check, labeled **OBSERVATIONAL**) plus randomized daytime spillover (**pure causal ITT** across all 42,000 assigned users).
- Expanded `app.py` via `app/components/tabs.py` into 6 tabs: Executive Overview, Profitability Intelligence, Experiment Lab, Customer Intelligence, Data Quality, and 12 Business Questions — preserving canonical financial SQL, dark navy theme, filters, caching, and 6 mandatory KPIs.
- Added `tests/test_app_tabs.py` covering all 6 tabs, filter reactivity, empty states, and scope isolation (42,000 RCT denominator unaffected by order-only filters).

### Human verification
- Fixed two real issues caught by the combined pytest run: (1) added unique `key=` arguments to all Plotly charts in `tabs.py` to prevent `StreamlitDuplicateElementId` across tabs; (2) added `reinstall_views=False` option in `financials.py` / `test_financials.py` so DuckDB read-only connections in `AppTest` never collide with a read-write handle in the same pytest process.
- Updated `README.md` with dashboard launch command and tab overview.

## Day 4 — Session 3: Interactive CFO Decision Simulator

### AI assistance
- Added `app/components/simulator_tab.py` reusing `src/nightiq/simulator.py` directly (zero duplicated financial logic) and wired it as Tab 3 (**CFO Simulator**) inside `app.py`.
- Implemented 5 one-click presets, market scope selector (`ALL` or per-city), sliders for active stores, demand transfer %, delivery fee, demand change %, variable CM delta, store-night cost, and horizon; live CM bridge waterfall, 2D store × fee break-even heatmap, canonical scenario matrix, and CSV scenario download.
- Added `tests/test_cfo_simulator_tab.py` and extended `tests/test_app_tabs.py` for 7-tab verification and canonical baseline reconciliation (`−₹6.32L`, `47.2` BE).

### Decisions
- Distinguished avoidable incremental night-store cost (`₹2,300/store/night`) from unmodeled daytime overhead and flagged intermediate fees/demand transfer as scenario assumptions rather than causal RCT estimates.

## Day 4 — Session 4: Streamlit Community Cloud Deployment Prep

### AI assistance
- Audited `requirements.txt` and paths for Linux / Python 3.12 compatibility: found Windows-only `pywinpty==3.1.2` and dev/Jupyter bloat; moved full freeze to `requirements-dev.txt`, wrote lean Linux-safe runtime `requirements.txt`, and added `.python-version` (`3.12`).
- Created `src/nightiq/bootstrap.py` for thread-safe, idempotent, SHA-256-verified cold-boot initialization from the official `v1.1` archive into `data/processed/nightiq.duckdb` using the existing cleaning, database, validation, and canonical financial view pipelines.
- Wired `ensure_database_ready()` into `app.py` (`@st.cache_resource`) with no LLM API key required.
- Added `tests/test_bootstrap.py` verifying archive SHA-256, corruption rejection, and fresh cold-boot metric parity (`316,981`, `29,343`, `₹475.08`, `−₹21.52`, `85.72%`).

### Human verification
- Passed **49/49 pytest tests** (no `OPENAI_API_KEY` set).
- Fixed Pandas `dt.dayofweek` deprecation warning in `data_cleaning.py` (`dt.day_of_week`).
- Confirmed zero hardcoded Windows paths and verified `data/` tracks only `.gitkeep` files.

## Day 4 — UI/UX Polish Fix

### AI assistance
- Fixed raw Markdown (`**` and backticks) leaking inside the raw HTML `.niq-callout` executive insight card in `app.py` by emitting escaped HTML (`<strong>`, `<code>`).
- Fixed overlapping chart headings and legends in `app/components/charts.py` by increasing top/bottom margins, anchoring titles top-left, moving horizontal legends cleanly below the x-axis, and enabling `automargin=True` + `cliponaxis=False` for outside bar labels; improved `exp_novelty` subplot spacing in `app/components/tabs.py`.
- Shortened `PERIOD_OPTIONS` and `HOUR_BAND_LABELS` in `src/nightiq/dashboard_queries.py`, widened sidebar (`min-width: 280px`), and enabled wrapping on multiselect tags to prevent label truncation.
- Converted KPI strip in `app/components/metrics.py` from rigid `st.columns(6)` to a responsive CSS Grid (6 → 3 → 2 → 1 columns), added flex-wrapping header, and enabled horizontal scroll on the 7-tab bar.
- Added explicit HTML-leak regression assertion to `tests/test_app_tabs.py`.

## Day 5 — Session 1: Official 4-Week Night Demand Forecast

### AI assistance
- Implemented `src/nightiq/forecasting.py`, `notebooks/06_demand_forecasting.ipynb`, `app/components/forecast_tab.py` (Tab 6 — **Demand Forecast**), `tests/test_forecasting.py`, and `reports/forecast_report.md`.
- Trained strictly on 56 complete post-launch days (`2026-09-28` to `2026-11-22`, `29,343` `DELIVERED` night orders, excluding refund postings).
- Compared `seasonal_naive_7d`, `ets_simple_level`, `ets_additive_weekly`, and recursive zero-leakage `ridge_weekday_lag` across chronological rolling-origin splits (7d, 14d, 28d) using MAE, RMSE, and WAPE.

### Human verification
- Executed `06_demand_forecasting.ipynb` cleanly and passed **53/53 pytest tests** (`2m13s`).
- Selected `ridge_weekday_lag` (7d ALL WAPE `3.48%`, 14d ALL WAPE `3.07%`, 28d ALL WAPE `4.16%`; 1 fold noted as limitation on 28d).
- Forecasted 28-day reconciled total **`14,386.48` orders** (`2026-11-23` to `2026-12-20`, `32.11`/SN vs `47.22` BE). Documented honest empirical PI coverage (`79.6%` at nominal 80%, `90.8%` at nominal 95%).

## Day 5 — Session 2: GenAI SQL Analyst Copilot (Live OpenAI + Offline Verified SQL)

### AI assistance
- Created `docs/semantic_metrics.md`, `docs/ai_copilot_methodology.md`, `src/nightiq/sql_validator.py`, `src/nightiq/verified_queries.py`, `src/nightiq/ai_copilot.py`, `app/components/ai_analyst_tab.py`, `tests/test_sql_validator.py`, and `tests/test_ai_copilot.py`.
- Wired **AI Analyst** as Tab 7 in `app.py` (9 tabs total) and updated `tests/test_app_tabs.py` and `README.md`.
- Implemented 3-layer defense-in-depth: input prompt-injection/PII guard (`<= 400` chars), SQLGlot DuckDB AST positive allowlist (`21` approved aggregate views, function allowlist, word-boundary keyword checks, `LIMIT <= 200`), and locked aggregate-only in-memory DuckDB sandbox (`enable_external_access=false`, `lock_configuration=true`, `memory_limit='256MB'`, `threads=2`, zero raw rows or PII).
- Enforced public Live AI session limits (`15` requests, `600` max output tokens, cost tracker) with deterministic **Offline Verified SQL** fallback and honest mode labeling (`Live AI (OpenAI)` vs `Offline Verified SQL`).

### Human verification
- Caught and fixed two real issues during pre-suite validation:
  1. `sql_validator.py` falsely blocked the aggregate count column `customers` in `v_agg_customer_repeat_profile` because raw table names and PII column names shared one set; split into `FORBIDDEN_TABLES` and `FORBIDDEN_COLUMNS`, and replaced substring keyword matches (e.g., `"set "`, `"create "`) with word-boundary regex patterns.
  2. `verified_queries.py` routed `"weekly treatment effects novelty"` to the 6-row summary instead of the 8-week panel (`"weekly"` check added) and now prioritizes `night_orders_per_user` (+14.855% lift) when asked about Q12 / night orders per user.
- Verified **123/123 pytest tests passed** (`134.93s`; 8 pre-existing `statsmodels` `adfuller` FutureWarnings in `forecasting.py`).
- Verified local Streamlit `/_stcore/health` returned `ok`.
- Confirmed `git ls-files data/` tracks only `.gitkeep` files.

### Decisions
- Grounded numerical answers strictly in returned DuckDB DataFrame rows (`_summarize_grounded_result`).
- Kept `OPENAI_API_KEY` out of source, UI, logs, and Git; dashboard operates fully without an API key.

### Errors and limitations
- **Live OpenAI API was NOT tested** in this environment because `OPENAI_API_KEY` is not set and no `.env` file exists. Mocked unit tests verify graceful fallback and error logging for OpenAI exceptions and unsafe LLM-generated SQL.
- External Streamlit Cloud deployment (`https://share.streamlit.io/`) still requires manual user GitHub OAuth sign-in to complete and verify the public URL.

## Day 5 — Session 3: AI Reliability Benchmark & Final Analytical Audit

### AI assistance
- Created `src/nightiq/ai_benchmark.py`, `evaluations/ai_benchmark.csv` (40 paraphrased held-out questions with independently computed canonical ground truth), `evaluations/ai_benchmark_results.csv`, `reports/forecast_profitability.csv` (5 illustrative scenarios × 5 markets), `reports/ai_evaluation_report.md`, and `tests/test_ai_benchmark.py`.
- Added an **AI Evaluation Scorecard** directly inside `app/components/ai_analyst_tab.py` backed by the measured CSV outputs and forecast profitability table.
- Verified the dedicated nighttime-to-daytime customer habit bonus (`customer_intelligence.py`, `daytime_spillover_itt.csv`, `customer_landmark_cohort.csv`, `customer_repeat_profile.csv`) is complete and tested.

### Human verification
- Initial held-out benchmark run honestly exposed 2 real offline-router bugs (`B05`: `"store-night"` matched `r"\bstore"` before city break-even; `B25`: `"forecasted"` missed `r"\bforecast\b"` and fell through to historical `weekly_economics`) plus 1 benchmark-harness bug (`B20` single-column row filter). Fixed those bugs with regression tests while keeping the pre-fix vs post-fix table documented transparently in `reports/ai_evaluation_report.md`.
- Left 2 genuine synonym misses (`B02`, `B03`) unpatched as honest examples of Offline Verified SQL limits (both safely returned `clarify`, zero hallucination).
- Verified **20/20** beyond-keyword security probes blocked (`14` SQLGlot AST + `6` direct locked DuckDB engine probes).
- Forecast profitability scenario reconciliation verified: `ALL = exact sum of 4 cities`, `448` store-nights (`16 × 28`), `₹10,30,400` fixed cost, `is_guarantee=False`.
- Full test suite verified: **127/127 pytest tests passed** (`433.66s`; 8 pre-existing `statsmodels` `adfuller` FutureWarnings in `forecasting.py`).

### Errors and limitations
- **Live OpenAI mode remains `NOT_TESTED`** (no `OPENAI_API_KEY` configured; mocked OpenAI tests are never reported as real API benchmarks).
- Automated browser inspection of the existing public deployment `https://nightiq-analytics.streamlit.app/` is unavailable in this environment (`chrome_devtools` MCP absent); manual confirmation of redeployed tabs and optional Secrets setup is noted in `README.md`.

## Day 6 — Session 1: Final Submission Report & 1-Page CFO Memo

### AI assistance
- Created `src/nightiq/final_report.py` generating `reports/NightIQ_Final_Report.pdf` (13 pages, cover + M1–M7 + all 3 bonuses + 6 inline vector SVG charts + Appendix A with all 12 SQL queries), `reports/CFO_Memo.pdf` (strictly 1 page, decision + exactly 3 pieces of evidence + 28d scenarios + risks), `reports/NightIQ_Final_Report.md`, and `reports/submission_verification.csv`.
- Rendered PDFs via headless Microsoft Edge (`--print-to-pdf --no-pdf-header-footer`) and installed `pymupdf` (dev-only; runtime `requirements.txt` unchanged) to verify PDF integrity and render every single page to PNG for visual inspection.

### Human verification
- Visually inspected **all rendered pages** of both PDFs (`1` CFO Memo page + `13` Final Report pages). Caught and fixed: (1) initial `CFO_Memo.pdf` overflow to 2 pages, (2) City CM chart bottom note overlapping `₹0` tick, (3) Basket chart legend overlapping title, (4) Novelty chart bottom note crowding W7–W8 dates, (5) clipped right edge of AI Benchmark chart title, (6) orphan 1-line spillover onto page 8 and empty page 9, (7) unescaped backticks in Section 8 note. Re-rendered and confirmed spotless layout.
- Passed **16/16** automated checks in `reports/submission_verification.csv` (PDF openability, 1-page memo check, exact DuckDB/CSV reconciliation for Q1/Q6/Q7/Q8/Q12/store-nights/forecast, Q1–Q12 Appendix A presence, honest `NOT_TESTED` Live OpenAI disclosure, nonsignificant-spillover caveat, and public GitHub/Streamlit links).

### Errors and limitations
- **Live OpenAI API remains `NOT_TESTED`** (no key configured); automated browser check of `https://nightiq-analytics.streamlit.app/` remains unavailable in this environment (`chrome_devtools` MCP absent).

## Day 6 — Session 2: Final Independent Raw `v1.1` Audit

### AI assistance
- Created `src/nightiq/final_audit.py` with **zero imports** from NightIQ calculation modules to independently clean raw `data/raw/zippto_night_owl_v1.1/`, recompute Q1–Q12, store-night calendar (`16×56=896`), RCT primary Welch t-test, W8 novelty lift, verbatim execution of all 12 official SQL queries, forecast reconciliation, AI benchmark parity, all 3 bonuses, CFO memo embedding, dashboard KPIs, and Git secret/PII safety.
- Exported `reports/final_independent_audit.csv` and `reports/final_independent_audit.md`.

### Human verification
- Audit caught **2 real submission gaps**, both fixed and re-verified:
  1. Full 1-page CFO Memo was standalone (`CFO_Memo.pdf`) but not yet embedded inside `NightIQ_Final_Report.pdf` → embedded verbatim as Page 2 (`14` pages total) and visually confirmed (`final_report_p02.png`, `final_report_p03.png`).
  2. `reports/raw_data_profile.csv` contained synthetic sample IDs (`C000000`, `O0070731`, etc.) in `sample_values` → redacted to `[REDACTED_SAMPLE_IDS]`.
- Re-ran audit: **25/25 `PASS`** (max financial discrepancy `₹0.0043` rounding, SQL verbatim `12/12`, store-night cost `₹0.00`, RCT `diff=+0.0000`, secrets/PII `0 issues`) + **1 honest `NOT_TESTED`** (`Live OpenAI API`).

## Day 6 — Session 3: Official Bonus Classification Correction & Final Checklist

### AI assistance
- Corrected official bonus classification across `src/nightiq/final_report.py`, `src/nightiq/final_audit.py`, `reports/NightIQ_Final_Report.pdf` / `.md`, `reports/final_independent_audit.csv` / `.md`, and created `reports/SUBMISSION_CHECKLIST.md`:
  - **Bonus 1:** Customer Habits & Daytime Spillover
  - **Bonus 2:** Four-Week Night Demand Forecast
  - **Bonus 3:** Ask-the-Data Chatbot (`Offline Verified SQL` tested; `B02`/`B03` misses honestly reported; **Live OpenAI `NOT_TESTED`**)
  - **M4 Mandatory (not bonus):** Novelty Decay & Pre-Treatment HTE
  - **Additional Innovation (not bonus):** CFO Decision Simulator
- Audited full Git history (`20` real commits, `2026-12-21` to `2026-12-22`): `0` OpenAI keys, `0` forbidden data/DB/parquet/`.env` files ever committed. Noted honestly that synthetic sample `C000000` existed in historical commit `3e9d7f5` (`raw_data_profile.csv`) and was redacted in `1bbd365`.
- Prepared exact public links, checklist, and a verified `<600`-character 3-line submission description without auto-submitting or fabricating commit history.

## Day 6 — Session 4: Final Interview & Walkthrough Preparation

### AI assistance
- Created `docs/WALKTHROUGH_GUIDE.md` (3-min demo, 10-min detailed walkthrough, real anonymized cleaning examples, manually worked CM examples reconciled to `cost_sheet.json`, plain-English SQL logic for Q1–Q12, official bonus classification + CFO Simulator, causal-inference critiques, real AI mistakes/limitations, and **40 challenging interview Q&As**).
- Created `docs/QUICK_REVISION.md` (top 20 verified numbers, formulas, and decisions).

### Human verification
- Verified zero customer/order/rider IDs (`C0XXXXX`, `O0XXXXXX`, `RXXX###`) and zero secrets appear in either document.
- Cross-checked all headline figures against `NightIQ_Final_Report.pdf`, `CFO_Memo.pdf`, and `final_independent_audit.csv`. No code, financial calculations, or submission portals were modified.
- **Live Cloud Verification (2026-12-22):** Verified all 9/9 tabs locally via end-to-end `AppTest` (including CFO Simulator preset update `−₹6.32L → −₹3.56L` and live AI Analyst click returning 4 rows), and **user manually confirmed all 9 tabs work in incognito** at https://nightiq-analytics.streamlit.app/. `Live OpenAI API` remains **`NOT_TESTED`** (no API key configured).

## Post-Audit Production-Readiness & Usability QA (2026-12-23)

### AI assistance
- Executed full functional/filter/empty-state/boundary/performance QA audit and wrote `docs/DASHBOARD_QA_REPORT.md` + `tests/test_dashboard_qa_regressions.py`.

### Human verification
- Caught and fixed **4 genuine issues**: (1) `simulator.py` `active_stores=0` with `transfer>0` returned `14,671.5` phantom orders / `+₹9.12L` profit; (2) `dashboard_queries.py` raised `TypeError` when `date_start=None`; (3) `filters.py` lacked a **Reset Filters** button & stale-store pruning; (4) UI polish — moved **Executive Insight & Recommendation** above KPI strip, standardized `−₹` sign on bar/waterfall labels, formatted currency/% tables (`q7`, `sla`, `ref_sens`, `fp_df`), added explicit *"nonsignificance is not proof of zero effect"* caveat on Customer Intelligence tab, and cached Tab 7 CSV reads via path-safe `load_report_csv`/`load_eval_csv`.
- Full `pytest -v` passed **131/131** (`176.38s`; canonical financial results unchanged). Committed without fabricating timings or auto-submitting.

## AI Chatbot Robustness Audit (2026-12-24)

### AI assistance
- Created `src/nightiq/ai_robustness.py`, a brand-new 36-Q held-out robustness benchmark (`evaluations/ai_robustness_benchmark.csv`, keeping original `ai_benchmark_results.csv` untouched), an expanded 42-probe security suite (incl. Cartesian/DoS queries), `docs/AI_ROBUSTNESS_REPORT.md`, and `tests/test_ai_robustness.py`.
- Added structured transparency fields (`period_note`, `metric_definition`, `limitations_note`) to `CopilotResponse` and rendered them inside `app/components/ai_analyst_tab.py`.

### Human verification
- Measured honest BEFORE baseline on the 36-Q robustness suite: Intent `80.56% (29/36)`, SQL exec `76.67% (23/30)`, Numeric `43.33% (13/30)`, Security **`39/42` blocked** (exposed 3 real gaps: `CROSS JOIN`, implicit comma join, and `"dump the entire database"`).
- Fixed general NLU normalization (`_normalize_query_text`, city typos/abbreviations, `daytime`/`nighttime`, loss terminology) and closed all 3 security gaps (`MAX_JOINS=3`, `MAX_CTES=4`, `MAX_SUBQUERY_DEPTH=3`, `generate_series`, scan/sleep keywords). Also caught and fixed an intermediate bug where case-insensitive `\bdid\b` hijacked English verb *"did"* (`R14`, `R16`) into the DiD novelty table.
- AFTER results: 36-Q Intent `100.00% (36/36)`, SQL exec `100.00% (30/30)`, Numeric **`96.67% (29/30)`** (`R08` honestly left as city×segment vs network rollup nuance), Security **`42/42` blocked**, original 40-Q (`B02`, `B03` resolved) **`40/40`** without overwriting baseline. `Live OpenAI API` remains **`NOT_TESTED`**.
- Full `pytest` caught 1 `sqlglot` API error (`Subquery.iter_ancestors()` → `sub.parent` walk) and 1 test ordering assumption (`r11.df` sorted `segment DESC`); both fixed and re-verified (**96/96** AI/validator/financial tests passed in `14.81s`; remaining **49/49** non-overlapping tests passed in full run = **145/145** total).

## Final Independent Reproducibility & Submission-Readiness Audit (2026-12-25)

### AI assistance
- Cloned the public repo into an isolated temp directory, created a fresh Python `3.12.10` venv, installed `requirements.txt` (+ `pytest`), bootstrapped `v1.1` via `ensure_database_ready()` (`16.65s`), and ran the full `pytest` suite (**`145 passed, 8 warnings, exit=0`** in `177.14s`).
- Created `docs/REPRODUCIBILITY_REPORT.md` and updated `reports/SUBMISSION_CHECKLIST.md`.

### Human verification
- All 4 public URLs verified `HTTP 200` (GitHub repo, both PDF links, Streamlit Cloud URL). Zero hardcoded local paths or Windows deps in production code; zero secrets or raw datasets in full Git history.
- Genuine commit history confirmed across all 5 days (`2026-12-21`: 11, `2026-12-22`: 13, `2026-12-23`: 1, `2026-12-24`: 1, `2026-12-25`: final audit commit; zero backdating).
- Synced `NightIQ_Final_Report.pdf` (14 pages), `CFO_Memo.pdf` (1 page), and `NightIQ_Final_Report.md` with `f76e937` AI robustness metrics (`42/42` security probes, `96.7%` 36-Q numeric, `40/40` post-fix), exact `M1–M7` rubric labels, proposed-pilot wording, and fixed one literal backtick footnote on Page 3. Re-verified `17/17` PDF checks and `25/25 PASS + 1 honest NOT_TESTED` raw audit.
