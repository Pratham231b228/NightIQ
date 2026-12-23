# NightIQ Dashboard — Production-Readiness & Usability QA Report

**App URL (Existing — Preserved):** https://nightiq-analytics.streamlit.app/  
**Repository:** https://github.com/Pratham231b228/NightIQ  
**Dataset:** Zippto Night Owl `v1.1` (SHA-256 verified) · **OpenAI API Key Required:** No (`Offline Verified SQL` active)  
**Regression Tests Added:** [test_dashboard_qa_regressions.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/tests/test_dashboard_qa_regressions.py)

---

## 1. Functional Testing Matrix (All 9 Tabs, Filters, Empty States & Simulator)

| # | Test Case | Expected Result | Actual Result | Status |
|---:|---|---|---|---|
| **F01** | Render all 9 tabs (`AppTest` cold load) | 9 exact tab labels, 0 exceptions, 0 errors | 9/9 rendered (`Executive Overview`, `Profitability Intelligence`, `CFO Simulator`, `Experiment Lab`, `Customer Intelligence`, `Demand Forecast`, `AI Analyst`, `Data Quality`, `12 Business Questions`), 0 errors | **PASS** |
| **F02** | Canonical KPI reconciliation (default: `Since launch` + `Night 00–03`) | `29,343` orders, `₹475.08` AOV, `−₹21.52` CM/order, `85.72%` repeat, `80.31%` on-time, `₹20.61L` fixed cost | Exact match across `Executive Overview`, DuckDB `v_q6_canonical` / `v_q7_canonical`, and `answer_table.csv` | **PASS** |
| **F03** | Empty `hour_bands` + all cities | Returns all post-launch delivered orders (`173,726`) | `173,726` orders, `fixed_cost_applicable=True` | **PASS** |
| **F04** | Impossible filter combo (`City=Mumbai` + `Store=SHYD00`) | Graceful empty state, 0 division-by-zero | `0` orders, `var_cm=None`, clear warning banner | **PASS** |
| **F05** | Single week + single experiment arm (`control`) | Shared fixed store cost NOT allocated to single arm | `1,761` orders, `fixed_cost_applicable=False`, variable CM `₹63.01/order` | **PASS** |
| **F06** | Pre-launch + Night band | `0` delivered orders (all 1,461 pre-launch night rows are `REFUNDED`) | `0` orders, empty-state warning; Experiment Lab still retains `42,000` users | **PASS** |
| **F07** | Non-night store (`SBEN04`) + Night band | `0` delivered orders, no crash | `0` orders, `fixed_cost_applicable=False` | **PASS** |
| **F08** | Programmatic `DashboardFilters(date_start=None, date_end=None)` | Return full 16-week dataset (`316,981`) | **INITIAL FAIL (`TypeError`)** → **FIXED** (see Bug #2) → `316,981` orders | **PASS (fixed)** |
| **F09** | Stale store drill-down when City changes (`SHYD00` → `City=Bengaluru`) | Stale store cleanly pruned, 0 exceptions | **No crash**, now explicitly pruned from `st.session_state["niq_f_store"]` | **PASS** |
| **F10** | One-click **Reset Filters** button | Restores default period, empty city/week/group/store, `Night 00–03 IST` | **MISSING** initially → **ADDED** (`_reset_filters` callback) & verified in `AppTest` | **PASS (added)** |
| **F11** | CFO Simulator `active_stores=0` with `50%` demand transfer | `0` orders, `0` fixed cost, `₹20.61L` avoidable saved, `is_profitable=False` | **INITIAL FAIL** (phantom `14,671.5` orders & `+₹9.12L` profit!) → **FIXED** (see Bug #1) | **PASS (fixed)** |
| **F12** | CFO Simulator extreme bounds (`fee=0..60`, `demand=-40%..+80%`, `nights=1`, `1` store) | Valid finite outputs, no crash | All 5 extreme cases passed cleanly | **PASS** |
| **F13** | Dashboard without `OPENAI_API_KEY` | Full 9 tabs work; AI Analyst uses `Offline Verified SQL` | Verified with `monkeypatch.delenv("OPENAI_API_KEY")`, 0 errors | **PASS** |
| **F14** | Interactive AI Analyst click (Tab 7) | Returns verified DuckDB rows & SQL | Clicking Q7 example returned `Verified answer returned (4 rows)` | **PASS** |

---

## 2. Genuine Bugs Found & Fixed

| # | Severity | File | Bug / Root Cause | Fix & Regression Test |
|---:|---|---|---|---|
| **1** | **High (Logic)** | [simulator.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/src/nightiq/simulator.py) | Setting `active_stores=0` with `retain_closed_store_demand_share > 0` still transferred closed-store demand to zero open stores — creating **14,671.5 phantom orders** and **`+₹9,11,540.30` phantom profit** at `₹0` fixed cost. *(No verified scenario had `active_stores=0`, so canonical financial outputs are unchanged.)* | Set `volume_retention = 0.0` whenever `params.active_stores == 0`, and added an explicit full-shutdown `st.info` note in `simulator_tab.py`. Tested by `test_simulator_zero_active_stores_fulfills_zero_orders`. |
| **2** | **Medium (Runtime)** | [dashboard_queries.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/src/nightiq/dashboard_queries.py) | `DashboardFilters(date_start=None, date_end=None)` raised `TypeError: '>=' not supported between instances of 'NoneType' and 'str'` in `includes_launch_dates`. | Safely defaulted `None` date bounds to `("2026-08-03", LAUNCH_END)` in `includes_launch_dates`, `_build_order_where`, and `_build_ledger_where`. Tested by `test_dashboard_filters_accept_none_date_bounds`. |
| **3** | **Low (UX)** | [filters.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/app/components/filters.py) | No one-click **Reset Filters** control existed, and narrowing `City` did not prune stale store IDs from session state. | Added explicit keys, automatic stale-store pruning, and a **Reset Filters** button using `_reset_filters`. Tested by `test_reset_filters_and_stale_store_pruning_and_callout_order`. |
| **4** | **Low (UI Consistency)** | [charts.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/app/components/charts.py), [tabs.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/app/components/tabs.py), [ai_analyst_tab.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/app/components/ai_analyst_tab.py) | Negative bar/waterfall labels rendered `₹-52.14` instead of `−₹52.14`; `q7`, `sla`, `ref_sens`, and `fp_df` tables displayed unformatted raw floats; Customer Intelligence caption omitted the explicit *"nonsignificance is not proof of zero effect"* caveat; Executive Insight callout sat *below* the KPI strip (pushed off-screen on mobile). | Unified `−₹` minus-sign formatting, formatted `₹`/`%` columns via `style.format`, moved the **Executive Insight & Recommendation** callout **above** the KPI strip, added explicit spillover caveat, and routed `ai_analyst_tab.py` CSV reads through cached `load_report_csv` / `load_eval_csv` helpers (with path-traversal-safe `Path(name).name`). Tested by `test_chart_currency_uses_proper_minus_rupee_sign` & `test_reset_filters_and_stale_store_pruning_and_callout_order`. |

---

## 3. UI/UX & Responsive Layout Audit

- **Raw Markdown leakage:** Checked `.niq-callout` and `.niq-header` HTML — **0** raw `**` or backticks; all dynamic text HTML-escaped.
- **CommonMark `<pre><code>` HTML bug:** KPI grid remains single-line HTML (verified by regression assertions in `tests/test_app_tabs.py`).
- **Overlapping titles / legends / truncated labels:** Confirmed `_apply_theme()` anchors titles top-left (`t=64`), places horizontal legends cleanly below the x-axis (`y=-0.24`, `b=82`), sets `automargin=True` and `cliponaxis=False`, and enables wrapping on sidebar multiselect tags (`min-width: 280px`).
- **Desktop & mobile CSS grid:** KPI strip uses responsive CSS Grid (`6 → 3 → 2 → 1` columns at `1320px / 760px / 480px`), header flex-wraps, and the 9-tab bar scrolls horizontally on narrow viewports.
- **Main recommendation visibility:** Moved `.niq-callout` **above** the 6-card KPI strip so judges see the headline decision immediately on both desktop and mobile.

---

## 4. Performance Testing (Measured Locally — No Fabricated Speedups)

| Benchmark | Pre-Fix | Post-Fix | Notes |
|---|---:|---:|---|
| DuckDB read-only open | `42.3 ms` | — | Cached via `@st.cache_resource` |
| 7 default DuckDB queries (uncached total) | `570.4 ms` | — | `kpis 144.6`, `store 125.9`, `city 95.8`, `bridge 73.9`, `be 56.9`, `heat 43.8`, `weekly 29.6 ms` |
| `AppTest` cold first run (all 9 tabs) | `5,486.0 ms` | `2,990.8 ms` | Difference largely reflects warm Python/OS file cache across runs; do not overclaim |
| `AppTest` warm rerun (cached) | `404.2 ms` | `443.3 ms` | `~39 ms` increase from pandas `style.format` readability on 4 tables |
| `AppTest` city filter change (`Bengaluru`) | `848.5 ms` | `1,093.0 ms` | Dominated by 7 uncached DuckDB queries + full 9-tab Streamlit script execution |
| `AppTest` revert to cached default | `429.5 ms` | `466.5 ms` | Cache hits cleanly |

**Identified architectural bottleneck (documented, not over-engineered):** Streamlit's `st.tabs` executes Python bodies for all 9 tabs on every sidebar filter change, even for non-selected tabs. Caching CSV reads (`load_report_csv` / `load_eval_csv`) removed redundant disk I/O in Tab 7; query latency on filter switches remains ~0.6–1.1s locally, which is already interactive and fast.

---

## 5. Cloud Deployment & Verification Boundaries

- **Linux / Python 3.12 compatibility:** Checked [requirements.txt](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/requirements.txt) — 13 lean, Linux-safe runtime packages (no `pywinpty`, Jupyter, or Windows-only packages; `tzdata>=2024.1` included for `Asia/Kolkata`). `.python-version` pins `3.12`.
- **Existing deployment URL preserved:** https://nightiq-analytics.streamlit.app/ (no second app created).
- **Works without OpenAI API key:** Verified locally with `OPENAI_API_KEY` removed (`Offline Verified SQL` active across Tab 7).
- **Locally verified vs. public browser checks:**
  - *Locally verified:* All 9 tabs, filter matrix, reset button, simulator shutdown/bounds, `−₹` formatting, and full `pytest` suite (**`131/131 passed`** in `176.38s`; 8 pre-existing `statsmodels` `adfuller` FutureWarnings).
  - *Public browser:* Automated browser inspection (`chrome_devtools` MCP) is unavailable in this environment; **user previously confirmed all 9 tabs worked in incognito** on commit `f02b88d`. Re-check visually once this QA commit redeploys.
  - *Live OpenAI mode:* Remains **`NOT_TESTED`** (no API key configured).

---

## 6. Financial Results Unchanged

No canonical SQL views, cleaning code, cost parameters, DuckDB tables, or verified report CSVs were altered (`active_stores=0` never appeared in any canonical scenario). Key verified numbers remain exact: `316,981` delivered orders, `29,343` post-launch night orders, `₹475.08` night AOV, `−₹21.52` night CM/order (`₹20,60,800` fixed cost across `896` store-nights), `85.72%` repeat rate, and `80.31%` actual on-time delivery.
