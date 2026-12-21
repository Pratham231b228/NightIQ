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
