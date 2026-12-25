# NightIQ — Final Submission Checklist (India AI Open Round 2)

> **Do NOT auto-submit.** Review and submit manually on the competition portal.

## 1. Exact Final Public Links (All Verified `HTTP 200`)

| Asset | URL / Path |
|---|---|
| **Public GitHub Repository** | https://github.com/Pratham231b228/NightIQ |
| **Live Streamlit Dashboard (Existing App — Preserved)** | https://nightiq-analytics.streamlit.app/ |
| **Final Report PDF (14 pages, embedded 1-page CFO Memo on Page 2)** | https://github.com/Pratham231b228/NightIQ/blob/main/reports/NightIQ_Final_Report.pdf |
| **Standalone 1-Page CFO Memo PDF** | https://github.com/Pratham231b228/NightIQ/blob/main/reports/CFO_Memo.pdf |
| **Reproducibility Audit Report** | `docs/REPRODUCIBILITY_REPORT.md` |
| **AI Robustness Audit Report** | `docs/AI_ROBUSTNESS_REPORT.md` |
| **Dashboard QA Report** | `docs/DASHBOARD_QA_REPORT.md` |
| **Independent Raw `v1.1` Audit (`25/25 PASS` + `1 NOT_TESTED`)** | `reports/final_independent_audit.csv` · `reports/final_independent_audit.md` |
| **AI Judgment Log (M7)** | `docs/ai_judgment_log.md` |

## 2. Final Project Description (561 characters — under 600 limit)

NightIQ audits Zippto Night Owl v1.1 (316,981 delivered orders; 12/12 SQL-verified Qs) and proposes restoring the ₹25 night fee plus a HYD/GUR 4→2 store pilot.
Fixed night-store costs (₹20.61L) drive −₹21.52/order losses (83.81% in HYD+GUR), while a 42,000-user RCT shows free delivery cuts combined variable CM by −₹7.47/user (p=0.0204) with lift decaying to −0.03% by W8 (p=0.994).
Includes a 9-tab Streamlit app, CFO simulator, 28d Ridge forecast (3.48% 7d WAPE), and AST-guarded SQL chatbot (96.7% 36-Q, 42/42 security, Live API untested).

## 3. Verified Counts (Fresh Isolated Clone, Python `3.12.10`)

- **Fresh-clone bootstrap (`v1.1` SHA-256 verified):** `16.65s` → `data/processed/nightiq.duckdb` (`18.1 MB`)
- **Automated `pytest` suite:** **`145 passed, 0 failed`** (`177.14s`, 8 non-blocking `statsmodels` `FutureWarning`s)
- **Independent raw `v1.1` audit:** **`25/25 PASS`** + **`1` honest `NOT_TESTED`** (`Live OpenAI API`)
- **Official SQL queries executed verbatim:** **`12/12 PASS`**
- **Chatbot evaluations (`Offline Verified SQL`):**
  - Original 40-Q baseline (preserved): `95.0%` intent / `92.86%` numeric (`B02/B03` missed)
  - Original 40-Q post-robustness (`f76e937`): **`40/40`** intent
  - New 36-Q robustness suite: `100%` intent, `100%` SQL exec, **`96.67%` (`29/30`)** numeric (`R08` honestly disclosed)
  - Expanded security probes: **`42/42` blocked** (AST + Cartesian/DoS + engine lockdown)
- **Real Git history (no backdating):** genuine commits across **`2026-12-21` (11), `2026-12-22` (13), `2026-12-23` (1), `2026-12-24` (1), and `2026-12-25` (final reproducibility commit)**; `0` secrets or raw datasets ever committed.

## 4. Requirements & Official Bonuses

- [x] **M1 — Data Quality** · **M2 — Unit Economics** · **M3 — 12 Questions + SQL** · **M4 — RCT & Novelty (Mandatory)** · **M5 — 9-Tab Dashboard** · **M6 — 1-Page CFO Memo (Embedded & Standalone)** · **M7 — Honest AI Judgment**
- [x] **Official Bonus 1:** Customer Habits & Daytime Spillover (*nonsignificance ≠ proof of zero effect*)
- [x] **Official Bonus 2:** Four-Week Night Demand Forecast (`14,386.48` orders; 5 non-guaranteed scenarios)
- [x] **Official Bonus 3:** Ask-the-Data Chatbot (`Live OpenAI = NOT_TESTED`)
- [x] **Additional Innovation (not a bonus):** CFO Decision Simulator (Tab 3)

## 5. Remaining Manual Verification Steps (User Action)

- [ ] Open https://nightiq-analytics.streamlit.app/ in incognito to visually verify the **Reset Filters** button, top-placed recommendation callout, and structured AI transparency card after `0af7827` / `f76e937` (previous 9-tab incognito check passed on `2026-12-22`).
- [ ] Optional: add `OPENAI_API_KEY` under Streamlit Cloud **App Settings → Secrets** to enable and test Live AI mode (never commit keys).
- [ ] Upload `reports/NightIQ_Final_Report.pdf` (14 pages) and `reports/CFO_Memo.pdf` (1 page), paste exact links + description above, and submit manually.
