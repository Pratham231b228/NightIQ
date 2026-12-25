# NightIQ — Final Independent Reproducibility & Submission-Readiness Report

**Audit Date:** 25 December 2026  
**Repository:** https://github.com/Pratham231b228/NightIQ (`main`)  
**Live Dashboard:** https://nightiq-analytics.streamlit.app/  
**Dataset:** Official Zippto Night Owl `v1.1` (SHA-256 verified against recorded checksums)

---

## 1. Fresh-Clone Reproducibility Test (100% Isolated)

Cloned the public GitHub repository into a brand-new temporary directory (`NightIQ_repro_audit`), created a fresh Python `3.12.10` virtual environment, installed dependencies from `requirements.txt` (+ `pytest`), and ran the production bootstrap pipeline (`ensure_database_ready()`) from scratch — **zero files, DuckDB databases, virtual environments, or caches were reused**.

| Step | Exact Command | Measured Time | Outcome |
|---|---|---:|---|
| 1. Clone | `git -c http.postBuffer=524288000 clone --quiet https://github.com/Pratham231b228/NightIQ.git NightIQ_repro_audit` | `4.12s` | **PASS** *(first attempt hit transient `curl 56` connection reset; succeeded cleanly on retry)* |
| 2. Fresh venv | `python -m venv .venv` (`Python 3.12.10`) | `8.18s` | **PASS** |
| 3. Dependencies | `pip install --quiet -r requirements.txt` + `pip install --quiet pytest` | `343.83s` | **PASS** (0 errors, Linux-safe runtime deps) |
| 4. Bootstrap `v1.1` | `PYTHONPATH=src python -c "from pathlib import Path; from nightiq.bootstrap import ensure_database_ready; ..."` | `16.65s` | **PASS** → `data/processed/nightiq.duckdb` (`18,100,224` bytes) |
| 5. Full test suite | `PYTHONPATH=src pytest -q` | `179.14s` | **PASS (`145 passed, 8 warnings, exit=0`)** |

*Temporary clone directory removed cleanly after verification.*

### Resolved Runtime Dependency Versions (Fresh Clone, Python `3.12.10`, Windows)

`streamlit==1.69.0` · `pandas==3.1.2` · `numpy==2.5.5` · `duckdb==2.0.1` · `pyarrow==26.0.1` · `plotly==7.3.0` · `scipy==1.18.1` · `statsmodels==0.15.0` · `scikit-learn==1.10.0` · `requests==2.34.2` · `tzdata==2026.6` · `sqlglot==30.41.0` · `openai==3.76.1` · `pytest==9.2.0`

*(The 8 pytest warnings are non-blocking `statsmodels` `adfuller` `FutureWarning`s in `forecasting.py:239`.)*

---

## 2. Independent Numerical Reconciliation (Fresh Clone vs. Canonical Reports)

| Metric | Fresh-Clone DuckDB / Audit | Final Report / Memo / Dashboard | Discrepancy | Status |
|---|---:|---:|---:|---|
| Delivered orders (16w, `Q1`) | `316,981` | `316,981` | `0` | **PASS** |
| Night delivered orders (`>=2026-09-28`) | `29,343` | `29,343` | `0` | **PASS** |
| Night variable CM / order | `+₹48.71` | `+₹48.71` | `₹0.00` | **PASS** |
| Fixed night-store cost (`16×56×₹2,300`) | `₹20,60,800.00` (`896` SN, `0` zero-order) | `₹20,60,800.00` | `₹0.00` | **PASS** |
| Night operating loss (`Q6` total) | `−₹6,31,513.43` (`−₹6.32L`) | `−₹6.32L` | `₹0.00` | **PASS** |
| Night CM / order (`Q6`) | `−₹21.52` | `−₹21.52` | `₹0.00` | **PASS** |
| Day CM / order (`Q6`) | `+₹97.17` | `+₹97.17` | `₹0.00` | **PASS** |
| HYD + GUR share of night loss | `83.81%` | `83.81%` | `0.00 pp` | **PASS** |
| Assigned experiment users (`SRM`) | `42,000` (`42,000` unique) | `42,000` | `0` | **PASS** |
| Free-delivery lift (`Q12`) | `+14.8550%` | `+14.86%` | `0.00 pp` | **PASS** |
| Primary combined var CM/user | `−₹7.4650` (`p=0.02035`) | `−₹7.47` (`p=0.0204`) | `₹0.00` | **PASS** |
| Weekly novelty decay (`W1 → W8`) | `+36.57% → −0.03%` (`p=0.994`) | `+36.57% → −0.03%` | `0.00 pp` | **PASS** |
| 4-week forecast (`2026-11-23..12-20`) | `14,386.48` (`ridge_weekday_lag`, `7d WAPE 3.48%`) | `14,386.48` | `0.00` | **PASS** |
| Official 12 SQL queries executed verbatim | `12 / 12` | `12 / 12` | `0` | **PASS** |
| Chatbot `Offline Verified SQL` (36-Q new) | `100%` intent, `100%` SQL, **`96.67%` num** (`R08` miss) | Same (synced into PDF) | `0` | **PASS** |
| Chatbot security probes (AST + DoS + engine) | **`42 / 42` blocked** | **`42 / 42` blocked** | `0` | **PASS** |
| `Live OpenAI API` | **`NOT_TESTED`** | **`NOT_TESTED`** | honest | **`NOT_TESTED`** |

---

## 3. Competition Requirements & Bonus Classification Audit

- **M1 — Data Quality:** `PASS` (`340,249 → 336,547 → 335,647 → 316,981`; `v1==v1.1` SHA-256 parity; `22/22` DB checks).
- **M2 — Unit Economics:** `PASS` (canonical CM formula, `896` store-nights, `0` zero-order, `SBEN01` only profitable store, `<₹300` basket loss, SLA fairness check, refund-posting sensitivity).
- **M3 — All 12 Official Questions + SQL:** `PASS` (exact `v1.1` answers + complete verbatim SQL in Appendix A).
- **M4 — Experiment Analysis & Novelty (Mandatory):** `PASS` (`42,000` users, SRM, SMD balance, 5,000 bootstrap reps, CIs/p-values, W1–W8 novelty panel, BH-FDR exploratory HTE).
- **M5 — Dashboard, Filters & Drill-Down:** `PASS` (9 tabs, Reset button, stale-store pruning, above-the-fold recommendation, no API key required; incognito confirmed 2026-12-22 prior to `0af7827`/`f76e937`).
- **M6 — 1-Page CFO Memo Embedded in Final Report:** `PASS` (standalone `reports/CFO_Memo.pdf` 1 page + embedded verbatim on **Page 2** of 14-page `reports/NightIQ_Final_Report.pdf`; store consolidation framed as a **proposed pilot, not guaranteed outcome**).
- **M7 — Honest AI Judgment & Verification:** `PASS` (`docs/ai_judgment_log.md`, real bugs fixed & regression-tested, `Live OpenAI = NOT_TESTED` honestly disclosed).
- **Official Bonus 1 — Customer Habits & Daytime Spillover:** `PASS` (`day_orders p=0.2752` explicitly noted as *not proof of zero effect*; observational W1–2 cohort `n=5,233`).
- **Official Bonus 2 — Four-Week Night Demand Forecast:** `PASS` (`14,386.48` reconciled orders, 1-fold 28d caveat, 5 non-guaranteed profit scenarios).
- **Official Bonus 3 — Ask-the-Data Chatbot:** `PASS` in `Offline Verified SQL` mode (`96.67%` 36-Q robustness, `40/40` post-fix original, `42/42` security probes, `R08` nuance disclosed; **`Live OpenAI = NOT_TESTED`**).
- **Additional Innovation (NOT a bonus):** CFO Decision Simulator (Tab 3; fixed `active_stores=0` phantom-order bug in `0af7827`).

---

## 4. Public Accessibility, Git History & Safety Audit

| Check | Result | Detail |
|---|---|---|
| `https://github.com/Pratham231b228/NightIQ` | **`HTTP 200`** | Publicly accessible (`252,985` bytes) |
| `.../blob/main/reports/NightIQ_Final_Report.pdf` | **`HTTP 200`** | 14 pages, `848,262` bytes (synced with `f76e937` AI results) |
| `.../blob/main/reports/CFO_Memo.pdf` | **`HTTP 200`** | 1 page, `145,736` bytes |
| `https://nightiq-analytics.streamlit.app/` | **`HTTP 200`** | Preserved existing deployment URL; no API key required |
| Hardcoded local paths / Windows deps | **0 found** | Only security blocklist tokens `"c:\\"` / `c:\windows` inside `sql_validator.py`; no `pywinpty` in `requirements.txt` |
| Secrets / raw datasets in full Git history | **0 found** | `data/` tracks only `.gitkeep`; `0` OpenAI key patterns across all commits |
| Real commit history (`21–25 Dec 2026`, no backdating) | **5/5 days genuine** | `2026-12-21`: 11 · `2026-12-22`: 13 · `2026-12-23`: 1 (`0af7827`) · `2026-12-24`: 1 (`f76e937`) · `2026-12-25`: final audit commit |

---

## 5. Fixes Applied During This Audit

1. Synced **`NightIQ_Final_Report.pdf`**, **`CFO_Memo.pdf`**, and **`NightIQ_Final_Report.md`** with yesterday's `f76e937` AI robustness audit results (`42/42` security probes, `36-Q 96.67%`, `40/40` post-fix, `R08` honest disclosure, `145/145` tests).
2. Aligned the Executive Summary coverage matrix with the exact `M1–M7` rubric labels (`M2` Unit Econ, `M3` 12 Qs + SQL, `M6` Embedded 1-page CFO Memo, `M7` Honest AI Judgment) and clarified *"proposed 4→2 pilot, not a guaranteed outcome"*.
3. Fixed a literal Markdown backtick typo inside Page 3's HTML footnote (`<code>0af7827</code>/<code>f76e937</code>`).
4. Updated `reports/SUBMISSION_CHECKLIST.md` with exact final links, verified test counts, and `<600`-character project description.

---

## 6. Remaining Limitations & Manual Pre-Submit Checks

- **`Live OpenAI API` remains `NOT_TESTED`** (no API key configured; optional Streamlit Cloud secret).
- **Automated browser visual check** (`chrome_devtools` MCP) is unavailable here; user confirmed all 9 tabs worked in incognito on `2026-12-22` (prior to `0af7827` and `f76e937`). Do one quick incognito refresh to verify the new **Reset Filters** button, top recommendation callout, and structured AI transparency card live.
- **No automatic submission performed** — submit manually on the competition portal using `reports/SUBMISSION_CHECKLIST.md`.
