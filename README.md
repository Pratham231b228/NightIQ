# NightIQ

**AI-Powered Causal Profitability & Decision Intelligence for Quick Commerce**  
India AI Open | 6-Day Roadmap (21–26 December) | Target: 130 points

## Roadmap

| Day | Focus | Associated Points |
|-----|-------|-------------------|
| Day 1 (Dec 21) | Data cleaning, audit & DuckDB database | 12 |
| Day 2 (Dec 22) | Unit economics & 12 business questions | 38 |
| Day 3 (Dec 23) | Experiment & customer intelligence | 20 |
| Day 4 (Dec 24) | Dashboard & decision simulator | 12 |
| Day 5 (Dec 25) | Forecasting & GenAI copilot | 30 |
| Day 6 (Dec 26) | Report, AI judgment & submission | 18 |

## Project Structure

```text
NightIQ/
├── app/                # Streamlit dashboard & decision simulator
├── data/
│   ├── raw/            # Original dataset archive & CSVs (gitignored)
│   └── processed/      # Cleaned Parquet tables & nightiq.duckdb (gitignored)
├── docs/               # Cost sheet, data dictionary, AI judgment log
├── notebooks/          # 01_data_exploration.ipynb, 02_data_cleaning.ipynb
├── reports/            # Safe aggregate audit reports, schema & investigations
├── src/nightiq/        # data_cleaning.py, data_validation.py, database.py
├── tests/              # pytest suites (data quality + DuckDB verification)
├── .env.example        # Environment variable template
├── .gitignore
├── requirements.txt
└── README.md
```

## Reproducible Setup & Build

```powershell
# 1. Environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Place zippto_night_owl_v1.zip in data/raw/ and extract to data/raw/zippto_night_owl_v1/
Expand-Archive -Path ".\data\raw\zippto_night_owl_v1.zip" -DestinationPath ".\data\raw\zippto_night_owl_v1"

# 3. Run cleaning pipeline (exports cleaned Parquet files to data/processed/)
$env:PYTHONPATH = "src"
python -m nightiq.data_cleaning

# 4. Build & validate DuckDB analytical database (data/processed/nightiq.duckdb)
python -m nightiq.database

# 5. Run full automated verification suite
pytest -v

# 6. Launch the 9-tab Streamlit Executive Dashboard
streamlit run app.py
```

### Dashboard Tabs
1. **Executive Overview** — 6 mandatory KPIs, fixed-cost ledger reconciliation, city profitability, weekly trend, waterfall, demand vs break-even.
2. **Profitability Intelligence** — store loss ranking (pre/post fixed cost), break-even gaps, hourly heatmap, basket economics, SLA comparison, refund-posting sensitivity.
3. **CFO Simulator** — interactive presets, store consolidation (`avoidable` cost saved), delivery fee, demand transfer, AOV/variable CM, store cost & horizon sliders, CM waterfall bridge, 2D sensitivity heatmap, and CSV export.
4. **Experiment Lab** — full 42,000-user RCT scope (unaffected by order-only filters), SRM, baseline SMD, forest plots/CIs, weekly novelty decay, exploratory HTE.
5. **Customer Intelligence** — causal ITT daytime spillover (all 42,000 users) vs observational W1–2 fixed-landmark cohort retention & repeat cross-shop profile.
6. **Demand Forecast** — official 28-day forecast (`2026-11-23` to `2026-12-20`) with 80%/95% prediction intervals, rolling-origin backtests (7/14/28d), coverage check, and break-even gaps.
7. **AI Analyst** — read-only GenAI SQL Analyst with configurable OpenAI LLM (`OPENAI_API_KEY` from env/`st.secrets`, never committed) and deterministic **Offline Verified SQL** fallback. Protected by input prompt-injection guard, SQLGlot AST positive allowlist (`LIMIT <= 200`, blocks `CROSS JOIN` / implicit comma joins / `generate_series` / excess complexity — `42/42` security probes blocked), and locked aggregate-only DuckDB sandbox. Displays structured mode, period, metric definition, limitations, and SQL. Evaluated on 40-Q baseline + 36-Q robustness benchmark (`96.67%` numeric; `Live OpenAI = NOT_TESTED`). See [AI_ROBUSTNESS_REPORT.md](docs/AI_ROBUSTNESS_REPORT.md), [ai_copilot_methodology.md](docs/ai_copilot_methodology.md), and [semantic_metrics.md](docs/semantic_metrics.md).
8. **Data Quality** — raw-to-clean reconciliation funnel, cleaning audit, DQ01–DQ08, DuckDB validations (`22/22`), `v1` vs `v1.1` checksum parity.
9. **12 Business Questions** — fixed official `v1.1` answers with expandable DuckDB SQL.

Copy `.env.example` to `.env` and add `OPENAI_API_KEY` (or configure `st.secrets["OPENAI_API_KEY"]` in Streamlit Cloud) to enable Live AI mode. All dashboard tabs, CFO simulator, forecast, and AI Analyst (Offline Verified SQL) work cleanly without any API key.

## Streamlit Community Cloud Deployment (No Private Row-Level Data in Git)

- **Raw data, Parquet files, `nightiq.duckdb`, and secrets are strictly excluded from Git.**
- On a fresh Linux / Python 3.12 container, `app.py` invokes `nightiq.bootstrap.ensure_database_ready()`, which:
  1. Downloads the official `zippto_night_owl_v1.1.zip` release (override via `NIGHTIQ_DATASET_URL` env var if needed).
  2. Verifies exact **SHA-256 checksums** for the archive and all 7 underlying data/cost files.
  3. Runs the canonical cleaning pipeline (`data_cleaning.py`), DuckDB builder (`database.py`), validation (`22/22` checks), and financial SQL views (`financials.py`) inside a thread-safe cached initializer (`@st.cache_resource`).
- **Existing Public Deployment:** https://nightiq-analytics.streamlit.app/ (do **not** create a second app).
- **Deploy settings at https://share.streamlit.io/:**
  - Repository: `Pratham231b228/NightIQ`
  - Branch: `main`
  - Main file path: `app.py`
  - Python version: `3.12` (`.python-version`)
  - Optional secret for Live AI mode: `OPENAI_API_KEY = "YOUR_API_KEY"` (under App Settings → Secrets; never commit keys). All 9 tabs, CFO simulator, forecast, and Offline Verified SQL work without any API key.
- Runtime dependencies are kept minimal and Linux-safe in `requirements.txt`; the full Windows development/notebook freeze is preserved in `requirements-dev.txt`.
