# NightIQ — Final Submission Checklist (India AI Open Round 2)

> **Do NOT auto-submit.** Use this checklist to review and submit manually on the competition portal.

## 1. Exact Public Links

| Asset | URL / Path |
|---|---|
| **Public GitHub Repository** | https://github.com/Pratham231b228/NightIQ |
| **Live Streamlit Dashboard (Existing App — Preserved)** | https://nightiq-analytics.streamlit.app/ |
| **Final Report PDF (14 pages, incl. embedded 1-page CFO Memo on Page 2)** | `reports/NightIQ_Final_Report.pdf` |
| **Standalone 1-Page CFO Memo PDF** | `reports/CFO_Memo.pdf` |
| **Final Report Markdown** | `reports/NightIQ_Final_Report.md` |
| **Independent Audit (`25/25 PASS` + `1 NOT_TESTED`)** | `reports/final_independent_audit.csv` · `reports/final_independent_audit.md` |
| **AI Evaluation Benchmark (`40` Held-Out Qs)** | `evaluations/ai_benchmark.csv` · `evaluations/ai_benchmark_results.csv` · `reports/ai_evaluation_report.md` |
| **AI Judgment Log (M7)** | `docs/ai_judgment_log.md` |

## 2. Three-Line Submission Description (547 characters — under 600 limit)

NightIQ audits Zippto Night Owl v1.1 (316,981 delivered orders; 100% SQL-verified Q1–Q12) and recommends restoring the ₹25 night fee plus consolidating HYD/GUR stores (4→2 pilot).
Fixed night-store costs (₹20.61L) drive −₹21.52/order losses (83.81% in HYD+GUR), while a 42,000-user RCT shows blanket free delivery cuts combined variable CM by −₹7.47/user (p=0.0204) with lift decaying to −0.03% by Week 8 (p=0.994).
Includes a 9-tab Streamlit app, CFO simulator, 28d Ridge forecast (3.48% 7d WAPE), and AST-guarded SQL chatbot (Live API untested).

## 3. Official Rubric & Bonus Classification Checklist

- [x] **M1 — Data Quality & Audit:** `340,249 → 336,547` (`-3,702` dups) → `335,647` (`-900` QA test); `102,224` UTC→IST; `22/22` DuckDB checks; `v1 == v1.1` SHA-256 parity.
- [x] **M2 — 12 Official Questions:** Exact `v1.1` answers + all 12 SQL queries executed verbatim (`12/12`) and included in Appendix A.
- [x] **M3 — Unit Economics & Ledger:** `16 × 56 = 896` store-nights (`0` zero-order), `₹20,60,800` fixed cost, Night `−₹21.52` vs Day `+₹97.17`, SLA fairness check, refund sensitivity.
- [x] **M4 — Causal A/B RCT & Novelty (Mandatory):** `42,000` users, SRM `p=0.3389`, 5,000 bootstrap reps, CIs/p-values, W1→W8 novelty decay (336k-row panel), exploratory BH-FDR HTE.
- [x] **M5 — Dashboard:** Existing 9-tab Streamlit app preserved at https://nightiq-analytics.streamlit.app/ (SHA-256 cold-boot, zero secrets required).
- [x] **M6 — Forecasting:** `ridge_weekday_lag`, 7/14/28d rolling-origin backtests, empirical PI coverage, 5 non-guaranteed profit scenarios.
- [x] **M7 — AI Judgment & Documentation:** `docs/ai_judgment_log.md`, 4 real bugs caught/fixed/regression-tested, honest disclosures.
- [x] **Official Bonus 1 — Customer Habits & Daytime Spillover:** `daytime_spillover_itt.csv` (all 42k users; nonsignificance ≠ zero effect), `customer_landmark_cohort.csv` (`n=5,233`, observational), `customer_repeat_profile.csv` (Tab 5).
- [x] **Official Bonus 2 — Four-Week Night Demand Forecast:** `2026-11-23..2026-12-20`, `14,386.48` reconciled orders, `3.48%` 7d WAPE, `forecast_profitability.csv` (Tab 6).
- [x] **Official Bonus 3 — Ask-the-Data Chatbot:** 3-layer security (AST allowlist + locked aggregate DuckDB sandbox, `20/20` probes blocked), 40-Q held-out benchmark (`92.86%` numeric, `B02`/`B03` misses disclosed honestly; **`Live OpenAI = NOT_TESTED`**) (Tab 7).
- [x] **Additional Innovation (not an official bonus):** Interactive **CFO Decision Simulator** (`simulator.py`, Tab 3).
- [x] **PDF Deliverables:** `NightIQ_Final_Report.pdf` (**14 pages**, full 1-page CFO Memo embedded on Page 2) + standalone `CFO_Memo.pdf` (**1 page**).
- [x] **Git Hygiene & History:** `20` real commits (`2026-12-21` to `2026-12-22`, no fabricated 5-day history); `0` OpenAI keys or forbidden data files ever committed across full Git history.

## 4. Manual Pre-Submit Checks (User Action)

- [x] Open https://nightiq-analytics.streamlit.app/ in an incognito browser to confirm all 9 tabs (`Demand Forecast`, `AI Analyst`, `AI Evaluation Scorecard`) render live without login. *(Confirmed by user on 2026-12-22.)*
- [ ] Optional: add `OPENAI_API_KEY` under Streamlit Cloud **App Settings → Secrets** if you want to enable and test Live AI mode (never commit the key).
- [ ] Confirm public visibility of https://github.com/Pratham231b228/NightIQ.
- [ ] Upload `reports/NightIQ_Final_Report.pdf` and `reports/CFO_Memo.pdf`, paste the exact links and 3-line description above, and submit manually.
