# NightIQ

**AI-Powered Causal Profitability & Decision Intelligence for Quick Commerce**  
India AI Open | 6-Day Roadmap (21–26 December) | Target: 130 points

## Roadmap

| Day | Focus | Associated Points |
|-----|-------|-------------------|
| Day 1 (Dec 21) | Data cleaning & audit | 12 |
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
│   ├── raw/            # Original dataset files (gitignored)
│   └── processed/      # Cleaned tables & DuckDB outputs (gitignored)
├── docs/               # Problem statement, cost sheet, 12 business questions
├── notebooks/          # Exploration & audit notebooks
├── reports/            # Figures, audit logs, final report
├── src/nightiq/        # Reusable Python modules
├── tests/              # pytest test suite
├── .env.example        # Environment variable template
├── .gitignore
├── requirements.txt
└── README.md
```

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and add your API key before running GenAI copilot features.
Place the provided competition dataset in `data/raw/` and reference documents in `docs/`.
