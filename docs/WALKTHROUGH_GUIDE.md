# NightIQ — Final Interview & Walkthrough Guide

> **Dataset:** Zippto Night Owl `v1.1` (SHA-256 identical across all 7 data/cost files to `v1`)  
> **Public GitHub:** https://github.com/Pratham231b228/NightIQ · **Live Dashboard:** https://nightiq-analytics.streamlit.app/  
> **Audit Status:** `25/25 PASS` independent raw audit + `1 honest NOT_TESTED` (`Live OpenAI API`) · `127/127 pytest` passed · `20` real commits (`2026-12-21` to `2026-12-22`, no fabricated commit history).  
> *No customer, order, or rider identifiers are exposed anywhere in this guide.*

---

## 1. Three-Minute Project Demonstration Script

- **0:00–0:30 — Problem & Decision (Open `CFO_Memo.pdf` or Report Page 2):**  
  *"Zippto launched midnight–4 AM delivery across 16 stores and ran an 8-week free-delivery A/B test on 42,000 customers. The headline decision: **end blanket free night delivery** (restore the ₹25 fee) and **consolidate low-density night stores in Hyderabad and Gurugram (4→2 pilot)**, while keeping Bengaluru and Mumbai under ₹25 pricing."*
- **0:30–1:15 — Data Trust & Canonical Economics (Tab 8 Data Quality → Tab 1 Executive Overview):**  
  *"Every number comes from a single DuckDB database built from raw `v1.1` files after normalizing 13 city variants, converting 102,224 UTC timestamps to IST, removing 3,702 duplicate orders and 900 QA test orders, and preserving 10,005 standalone refunds. All 12 official SQL answers execute verbatim (`12/12`) and reconcile to an independent raw recomputation with `₹0.00` fixed-cost discrepancy. Night loses **−₹21.52/order** (**−₹6.32L total**) because fixed night-store costs (**₹20,60,800** across 896 store-nights) exceed **+₹48.71/order** variable margin at low density. Hyderabad and Gurugram drive **83.81%** of total losses."*
- **1:15–2:05 — Causal RCT & Novelty Decay (Tab 4 Experiment Lab → Tab 5 Customer Intelligence):**  
  *"Across all 42,000 randomized users (`SRM p=0.3389`, 0 fee violations), blanket free delivery lifted night orders **+14.86%** on average, but cut the **primary combined (day+night) variable CM by −₹7.47/user** (`95% CI [−₹14.01, −₹1.21]`, `p=0.0204`). Even worse, the lift decayed from **+36.57% in Week 1** to **−0.03% in Week 8 (`p=0.994`)**. Daytime spillover is statistically null (`day_orders p=0.2752`), which is **not** proof of zero effect — the CI still allows small gains or losses."*
- **2:05–2:40 — Forecast, Simulator & AI Analyst (Tab 3 → Tab 6 → Tab 7):**  
  *"Our 4-week reconciled Ridge forecast (`2026-11-23` to `2026-12-20`, `7d WAPE 3.48%`) projects **14,386.48 orders** — below break-even in all 4 cities under status quo (`−₹3.30L` over 28d). Restoring ₹25 flips **Bengaluru profitable under both demand bounds** (`+₹7.0k` to `+₹46.3k`). Our Ask-the-Data chatbot enforces a 3-layer defense (`SQLGlot` AST allowlist + locked aggregate DuckDB sandbox, `20/20` probes blocked), scores **92.86%** on 40 held-out questions in Offline Verified SQL, and transparently flags `B02/B03` misses and `Live OpenAI = NOT_TESTED`."*
- **2:40–3:00 — Close:**  
  *"Three immediate actions: revert ₹25 fee, pilot HYD 4→2 consolidation, and test a ₹300 minimum-basket guardrail since sub-₹300 night baskets earn −₹2.60/order variable margin."*

---

## 2. Ten-Minute Detailed Walkthrough

| Time | Screen / File | Key Talking Points |
|---|---|---|
| **0:00–1:00** | `reports/CFO_Memo.pdf` | Decision first, exactly 3 evidence blocks, risks/mitigations, 30-day plan. |
| **1:00–2:30** | Tab 8 (`Data Quality`) & `data_quality_audit.csv` | Raw→clean funnel (`340,249 → 336,547 → 335,647 → 316,981`), `v1==v1.1` SHA-256 parity, refund standalone `order_id` discovery, 22/22 DB checks. |
| **2:30–4:00** | Tab 9 (`12 Business Questions`) | Walk Q1–Q12 quickly; emphasize Q6 (`−₹21.52` vs `+₹97.17`), Q7 (`Hyderabad −₹52.14`), Q10 (`3,702`), Q11 (`102,224`), Q12 (`+14.86%`). |
| **4:00–5:30** | Tab 1 & Tab 2 (`Profitability`) | CM formula, 896-row store-night ledger (`₹20,60,800`, 0 zero-order SN), `SBEN01` only profitable store (`+₹636.62`), `<₹300` basket (`−₹2.60`), SLA fairness (`15m` vs `10m`: night drops `80.31% → 28.35%` at 10m), refund sensitivity (`3.63%` 56d vs `3.71%` incl. Nov 23). |
| **5:30–7:00** | Tab 4 (`Experiment Lab`) & Tab 5 (`Customer Intelligence`) | 42,000-user ITT (`LEFT JOIN`), SRM (`p=0.3389`), balance (`|SMD|<0.05`), 5,000 bootstrap CIs, novelty decay (`W1→W8`), exploratory BH-FDR HTE (`0/15`), **Bonus 1** causal spillover vs observational cohort (`n=5,233`). |
| **7:00–8:00** | Tab 3 (`CFO Simulator` — Additional Innovation) | Show preset *"Flat ₹25 fee"* vs *"Consolidate 16→8 (60% transfer)"* vs *"HYD 4→2"*; stress avoidable vs allocated cost distinction. |
| **8:00–9:00** | Tab 6 (`Demand Forecast` — **Bonus 2**) | 56-day strictly `DELIVERED` training window, zero-leakage lags, `ridge_weekday_lag` vs ETS/naive, 1-fold 28d caveat, `79.6%/90.8%` PI coverage, 5 non-guaranteed profit scenarios. |
| **9:00–10:00** | Tab 7 (`AI Analyst` — **Bonus 3**) & `ai_judgment_log.md` | Live demo 1–2 example queries + expand validated SQL + show AI Evaluation Scorecard (`92.86%`, `20/20` probes, `B02/B03`, `Live OpenAI = NOT_TESTED`, 4 real bugs fixed). |

---

## 3. Major Data-Cleaning Decisions (Real Anonymized Examples)

1. **City Normalization (`DQ02` — 102,359 rows normalized, 13 → 4 canonical cities):**  
   - Raw `orders.csv` variants: `Bengaluru` (`80,300`), `bengaluru ` (`11,624`), `Bangalore` (`11,578`), `BLR` (`11,501`); `Mumbai` (`72,839`), `Bombay` (`15,687`), `mumbai` (`15,577`); `Gurugram` (`42,640`), `Gurgaon` (`9,228`), `gurugram` (`9,088`); `Hyderabad` (`42,111`), `hyderabad ` (`9,041`), `Hyd` (`9,035`).  
   - Preserved `city_raw`; normalized whitespace & case to `Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`.
2. **Timestamp Normalization (`DQ03` — 102,224 UTC rows converted to IST):**  
   - Real anonymized `legacy_pos` record: `2026-08-24T13:17:47Z` → **`2026-08-24 18:47:47+05:30`** (`+5h 30m`).  
   - All `102,224` `legacy_pos` rows carried explicit `Z` (UTC) and were converted to `Asia/Kolkata`; all `238,025` `app` rows were naive IST strings localized to `Asia/Kolkata`. Preserved `created_at_raw`, `created_at_utc`, and `created_at_ist`. *(0 rows exist at exact `04:00:00 IST`.)*
3. **Deduplication (`DQ01` — 340,249 → 336,547; 3,702 extra rows removed):**  
   - Normalized cities and timestamps **before** deduplicating so cross-format/cross-spelling duplicates were caught (`1,133` exact raw full-row duplicates + `2,569` cross-format/spelling pairs = `3,702` pairs; `7,404` rows affected).  
   - Verified substantive column agreement within every duplicate group (0 conflicts). Kept `app` over `legacy_pos` deterministically (`app: 3,392`, `legacy_pos: 310`).
4. **QA Test Order Removal (`DQ05` — 336,547 → 335,647; 900 unique orders removed):**  
   - Raw `orders.csv` had `917` rows flagged `is_test = True`; after deduplication, exactly **`900` unique QA test orders** remained (all `gmv = ₹1.00`, QA placeholder account, `T`-prefix), removed cleanly **after** dedup so counts never double-subtract.
5. **Negative Refund Preservation (`DQ04` — 10,005 rows preserved):**  
   - Real anonymized refund record (Mumbai, `2026-10-04`, `01:xx IST`): `status = REFUNDED`, `gmv = −₹545.61`, `discount = ₹0.00`, `delivery_fee = ₹0.00`.  
   - Empirically verified `0` overlap between `REFUNDED` and `DELIVERED` `order_id`s (contradicting the wording in `v1.1 questions.md`). Preserved standalone without fabricating fake links. Forensic discovery: **100%** of pre-launch night rows (`1,461`), `night_enabled=False` night rows (`1,251`), zero-fee `early_04_05` rows (`899`), and `2026-11-23` rows (`36`) are `REFUNDED`.
6. **Structural Null Preservation (`DQ06`):**  
   - `promo_code` is blank on `280,899` rows (all `discount = ₹0`), and `delivered_minutes` is blank on `18,921` non-delivered rows (`CANCELLED` / `REFUNDED`). Neither was zero-filled.

---

## 4. Contribution Margin Formula & Manually Worked Examples

**Cost Sheet Parameters (`cost_sheet.json` + `cost_rider_by_hour.csv`):**
- Gross margin on goods: **`22%`** of `(GMV − discount)`
- Packaging cost: **`₹7.00`** / delivered order
- Rider cost: **`₹58`** (`00:00–03:59 IST`), **`₹42`** (`04:00–05:59` & `22:00–23:59`), **`₹34`** (`06:00–21:59`)
- Fixed night-store cost: **`₹2,300`** / night-enabled store / night (`16 × 56 = 896` store-nights = **`₹20,60,800.00`**; `0` zero-order store-nights)

$$\text{Variable CM} = 0.22 \times (\text{GMV} - \text{Discount}) + \text{Delivery Fee} - \text{Rider Cost} - \text{Packaging}$$

$$\text{Allocated CM / Night Order} = \frac{\sum \text{Variable CM} - (N_{\text{stores}} \times N_{\text{nights}} \times ₹2,300)}{N_{\text{delivered night orders}}}$$

**Worked Example A — Real Anonymized `control` Night Order (Hyderabad, `2026-10-17`, `01:xx IST`):**
- `GMV = ₹474.42`, `Discount = ₹71.16`, `Delivery Fee = ₹25.00`, `Rider = ₹58.00`, `Packaging = ₹7.00`
- `Gross Margin = 0.22 × (474.42 − 71.16) = 0.22 × 403.26 = ₹88.7172`
- `Net Revenue = ₹88.7172 + ₹25.00 = ₹113.7172`
- `Variable CM = ₹113.7172 − ₹58.00 − ₹7.00 = +₹48.7172`
- Less Hyderabad fixed-cost burden (`₹5,15,200 ÷ 5,061 = ₹101.80/order`) → **−₹53.08** allocated!

**Worked Example B — Real Anonymized `free_delivery` Night Order (Mumbai, `2026-11-02`, `03:xx IST`):**
- `GMV = ₹476.71`, `Discount = ₹71.51`, `Delivery Fee = ₹0.00`, `Rider = ₹58.00`, `Packaging = ₹7.00`
- `Gross Margin = 0.22 × (476.71 − 71.51) = 0.22 × 405.20 = ₹89.1440`
- `Variable CM = ₹89.1440 + ₹0.00 − ₹58.00 − ₹7.00 = +₹24.1440` *(~₹24.57 lower than Example A due to the waived ₹25 fee!)*

**Network Reconciliation (`Q6`):**
- Night variable CM = **`₹14,29,286.58`** (`₹48.71/order` × `29,343` orders)
- Less fixed store cost = **`₹20,60,800.00`** (`₹70.23/order`)
- Total night operating loss = **`−₹6,31,513.42`** (**`−₹21.52/order`**) — exact match to `v_q6_canonical` and independent raw calculation.

---

## 5. All 12 Official Answers & SQL Logic (Plain English)

| # | Answer (`v1.1`) | SQL Logic in Plain Language |
|---|---|---|
| **Q1** | **`316,981`** | Count all rows in `v_delivered_orders` across the full 16-week clean dataset (`2026-08-03..2026-11-22`). |
| **Q2** | **BLR ₹32.12M \| MUM ₹29.16M \| GUR ₹17.01M \| HYD ₹16.81M** | On `v_orders_enriched` since `2026-09-28`, sum positive `gmv` for `DELIVERED` and negative `gmv` for `REFUNDED`, group by `city`, sort descending. (Includes `2026-11-23` refund postings.) |
| **Q3** | **`16.89%` (`29,343 / 173,726`)** | On `DELIVERED` orders `>= 2026-09-28`, divide night (`00:00–03:59 IST`) count by total count × 100. |
| **Q4** | **Night ₹475.08 \| Day ₹575.30** | Average `gmv` (before discount) on `DELIVERED` orders `>= 2026-09-28`, grouped by `night` vs `day`. |
| **Q5** | **Night `80.31%` \| Day `66.58%`** | Average indicator of `delivered_minutes <= promised_minutes` (`15m` night SLA vs `10m` day SLA). |
| **Q6** | **Night `−₹21.52` (+₹48.71 var) \| Day `+₹97.17`** | Sum variable CM from `cost_parameters` & hourly rider cost; subtract `16 × 56 × ₹2,300 = ₹20,60,800` for night only; divide by delivered orders. |
| **Q7** | **Hyderabad `−₹52.14` (`5,061` orders)** | Same formula per city using `4 × 56 × ₹2,300 = ₹5,15,200` fixed cost per city; order ascending to find the worst. |
| **Q8** | **`85.72%` (`7,687 / 8,968`)** | Group post-launch delivered night orders by customer; share with `COUNT(*) >= 2`. |
| **Q9** | **Night `3.71%` \| Day `1.66%`** | `ABS(SUM(refunded gmv)) / SUM(delivered gmv) × 100` since `2026-09-28` (`3.63%` for night excluding `2026-11-23`). |
| **Q10** | **`3,702`** | `COUNT(*) - COUNT(DISTINCT order_id)` on untouched raw `orders.csv` (`340,249 − 336,547`). |
| **Q11** | **`102,224`** | Count raw `orders.csv` timestamps ending in `Z` / `+00:00` / `UTC` (all `legacy_pos`). |
| **Q12** | **FD `0.746706` vs C `0.650129` (`+14.86%`)** | `LEFT JOIN` delivered night orders onto all `42,000` assigned users in `experiment_assignment` (keeping zero-order users), compute mean per arm and `% lift`. |

---

## 6. Official Bonuses & Additional Innovation (Exact Classification)

- **Official Bonus 1 — Customer Habits & Daytime Spillover (Tab 5):** Pure causal ITT on all `42,000` users shows `day_orders +0.0326` (`p=0.2752`) and `day_var_cm +₹5.01` (`p=0.1062`) — *nonsignificant, NOT proof of zero effect*. Separate **observational** W1–2 landmark cohort (`n=5,233`) tracks W3–W8 retention (`31.20%` vs `33.29%` in W8) and repeat tiers (flat `3.43–3.45` day orders).
- **Official Bonus 2 — Four-Week Night Demand Forecast (Tab 6):** Trained strictly on 56 complete post-launch `DELIVERED` days (excluding refunds). `ridge_weekday_lag` beats ETS and seasonal naive on 7d (`3.48%`) and 14d (`3.07%`) WAPE; 28d has 1 fold (`4.16%`). Reconciles to **`14,386.48` orders** (`2026-11-23..2026-12-20`) and feeds 5 non-guaranteed profitability scenarios.
- **Official Bonus 3 — Ask-the-Data Chatbot (Tab 7):** 3-layer security (prompt guard → `SQLGlot` AST positive allowlist → locked `:memory:` aggregate DuckDB sandbox, `20/20` probes blocked). Offline Verified SQL scores `92.86%` numeric on 40 held-out questions (`B02`/`B03` misses disclosed); **`Live OpenAI = NOT_TESTED`**.
- **M4 Mandatory (NOT a bonus) — Novelty Decay & Exploratory HTE (Tab 4):** `42,000 × 8` balanced panel (`336,000` rows), paired DiD (`p<0.0001`), customer-clustered Wald tests, and 15 pre-treatment BH-FDR interaction tests (`0/15` significant).
- **Additional Innovation (NOT an official bonus) — CFO Decision Simulator (Tab 3):** Interactive tool separating avoidable store-night cost savings from unmodeled daytime overhead, with 5 presets, 2D break-even heatmap, and CSV export.

---

## 7. Critical Reasoning: Why the Experiment Could Be Wrong, Correlation ≠ Causation, & Null ≠ Zero

1. **Why the A/B experiment could be wrong:**
   - **SUTVA / Interference:** Treatment and control users shared the same 16 dark stores and 240 riders — a surge from free-delivery users can slow rider dispatch for control users, biasing lift estimates.
   - **Binary fee only:** The RCT tests `₹0` vs `₹25` only; it does *not* identify optimal intermediate fees (e.g., `₹10`, `₹15`, or MOV-based waivers).
   - **Short 8-week horizon & novelty:** W1–W2 inflated average lift (`+14.86%`); longer-term steady state could differ (W8 was `−0.03%`).
   - **Unlinked refunds:** Refund rows lack FK links to original orders, so net post-refund margin per arm relies on posting-timestamp ITT sensitivity (null, `p=0.3229`).
2. **Why correlation is not causation:** Repeat night buyers (`4+` orders) show higher combined variable CM (`₹572.14` vs `₹334.10` for non-night buyers), *and* W1–2 landmark cohorts condition on post-treatment purchasing — that reflects **selection** (heavy shoppers adopt night delivery), not proof that night delivery caused them to spend more.
3. **Why nonsignificance is not proof of no effect:** Full 8-week daytime spillover gives `day_orders +0.0326` (`95% CI [−0.0260, +0.0912]`, `p=0.2752`) and `day_var_cm +₹5.01` (`95% CI [−₹1.07, +₹11.09]`, `p=0.1062`). Failure to reject `H0 = 0` means the data cannot distinguish zero from any value inside the 95% CI (up to `+₹11/user` daytime halo would actually offset the `−₹7.47` loss!). Always report the **CI**, never just *"p > 0.05 = no effect."*

---

## 8. Genuine AI Mistakes, Verification Methods & Untested Functionality

1. **Real bugs caught & fixed (all covered by regression tests):**
   - `sql_validator.py`: shared table/column blocklist falsely blocked aggregate column `customers`; split into `FORBIDDEN_TABLES` / `FORBIDDEN_COLUMNS` and switched SQL keywords to `\b` regexes.
   - `verified_queries.py`: `"weekly treatment effects novelty"` missed `"weekly"` and returned the 6-row summary instead of 8 weeks; Q12 ranked primary CM ahead of `night_orders_per_user`.
   - `verified_queries.py` (`B05`): `"store-night"` matched `r"\bstore"` before city break-even (returned `50.23` vs Gurugram `48.23`); fixed with negative lookahead.
   - `verified_queries.py` (`B25`): `"forecasted"` missed `r"\bforecast\b"` (returned 8 historical weeks instead of 4 forecast weeks); fixed with `r"\bforecast\w*"`.
   - `final_report.py` / `final_audit.py`: initial `CFO_Memo.pdf` spilled to 2 pages, wasn't embedded in Final PDF, had 4 minor SVG label overlaps + 1-line orphan page, and `raw_data_profile.csv` retained synthetic sample IDs (redacted).
   - Earlier catches: draft typo `−₹5,29,221` vs exact `−₹5,29,276.12`; DuckDB `TIMESTAMPTZ` naive-UTC display quirk; CommonMark `<pre><code>` bug on blank lines inside KPI card HTML.
2. **How we verified:** Independent scratch recomputation from raw `v1.1` (`final_audit.py`), `12/12` verbatim SQL execution, `127/127 pytest`, `20/20` beyond-keyword security probes, `pymupdf` visual inspection of every rendered PDF page, and full Git history secret/PII scan.
3. **Offline chatbot limitations:** 2 paraphrased held-out misses (`B02`, `B03`) safely return `clarify` instead of hallucinating.
4. **Untested functionality:** **`Live OpenAI API = NOT_TESTED`** (no `OPENAI_API_KEY` configured; mocked tests verify fallback only). Automated cloud browser check of `https://nightiq-analytics.streamlit.app/` is unavailable in this environment (`chrome_devtools` MCP absent).

---

## 9. Forty Challenging Interview Questions & Concise Answers

### Data Engineering & SQL (Q1–Q8)
1. **Why load CSVs as strings first during EDA?** To prevent pandas from coercing timestamps, IDs, or missing tokens (`"NA"`, `"unknown"`) before inspecting raw anomalies.
2. **Why normalize cities and timestamps *before* deduplicating?** Because `2,569` of `3,702` duplicate pairs differed only in timestamp timezone (`Z` vs IST) or city spelling (`BLR` vs `Bengaluru`); deduping raw strings would miss them.
3. **How did you verify no genuine data was lost during deduplication?** Checked equality of all substantive columns (GMV, discount, fee, status, customer, store, timestamp in UTC) across every duplicate `order_id` group — 0 conflicts.
4. **Why subtract `900` test orders *after* deduplication instead of `917`?** Because `17` QA test rows were duplicates; removing `917` before dedup would double-count removed rows.
5. **What does `102,224` UTC rows tell you about the data pipeline?** All `legacy_pos` records log in UTC (`Z`), whereas `app` records log naive IST. Mixing them shifts night boundaries by 5.5 hours!
6. **Why did you keep `REFUNDED` rows with negative GMV instead of deleting or joining them?** They reflect real revenue reversals (`₹1.90M` post-launch across segments). Because they carry standalone `order_id`s, fabricating joins would invent false order histories.
7. **Why did `v1.1 questions.md` say refunds are "linked by `order_id`"?** Documentation-vs-data mismatch: empirically `0` `REFUNDED` `order_id`s appear in `DELIVERED`. We flagged it transparently and preserved raw facts.
8. **Why use `LEFT JOIN` from `experiment_assignment` in Q12?** An `INNER JOIN` to `orders` drops `33,032` zero-night-order users, inflating frequency and destroying valid randomization (selection bias).

### Unit Economics & Profitability (Q9–Q16)
9. **Night variable CM is `+₹48.71/order` — why is night still losing money?** Because `₹48.71` omits the fixed `₹2,300/store/night` incremental store cost, which adds **`−₹70.23/order`** at current density (`32.75` orders/SN).
10. **Why divide fixed cost across *all* scheduled store-nights, including zero-order nights?** Fixed rent/staffing/utilities occur whether orders arrive or not. In our dataset there are `896` store-nights (`16 × 56`) and `0` zero-order store-nights, verified via cross-join calendar.
11. **What is the single biggest driver of the `₹118.69/order` Day→Night gap?** Fixed store cost (**`−₹70.23`**, 59% of the gap), followed by higher night rider cost (`₹58` vs `₹34.81` avg = **`−₹23.19`**), lower AOV/GM (**`−₹21.85`**), and lower blended fee (`₹11.58` vs `₹15.00` = **`−₹3.42`**).
12. **Why do Hyderabad and Gurugram cause `83.81%` of total losses?** Both average `~22.6–23.4` orders/SN — less than half their `46.3–48.2` BE — so fixed cost per order explodes (`~₹98–₹102/order` vs `~₹51` in Bengaluru).
13. **Is `SBEN01` truly "profitable"?** Barely: `+₹636.62` total (`+₹0.25/order`) over 56 nights, and only before unmodeled daytime/corporate overhead or unlinked refunds (`~₹3.88/order` implied GM drag).
14. **Why are sub-₹300 night baskets dangerous?** They represent `21.47%` of night orders (`6,301`) and earn **`−₹2.60/order` variable CM** — scaling them destroys money *even before* fixed store costs!
15. **Night on-time % is `80.31%` vs Day `66.58%` — is night service actually better?** No! Night has a looser **15-minute** promised SLA vs **10 minutes** in daytime. At a common 10-minute threshold, night drops to **`28.35%`**.
16. **Why separate *avoidable* from *allocated* costs in the CFO simulator?** Closing a store eliminates its `₹2,300/night` incremental cost (*avoidable*); allocating fixed costs to individual orders or experiment arms is accounting — it won't vanish unless the store closes.

### A/B Testing, Causal Inference & Novelty (Q17–Q26)
17. **What is SRM and what did you find?** Sample Ratio Mismatch tests whether the observed split (`21,098` vs `20,902`, `50.23%`) deviates from the intended 50/50 design. `χ² = 0.9147, p = 0.3389` — **no SRM**.
18. **`pre_converted` has `p = 0.0017` — doesn't that mean randomization failed?** With `N = 42,000`, tiny trivial differences trigger small p-values. Look at **SMD = `+0.0306`** (all 10 covariates pass `|SMD| < 0.05` practical balance).
19. **Why is `combined_var_cm_per_user` a better primary metric than `night_orders_per_user`?** Order volume ignores margin erosion and cross-time cannibalization/halo. Combined CM captures total economic impact per randomized customer.
20. **Why use Intent-to-Treat (ITT) instead of comparing only buyers who ordered?** Conditioning on ordering introduces post-treatment selection bias. ITT preserves randomization across all `42,000` assigned users.
21. **Why use ratio-of-sums cluster bootstrap for AOV and CM/order?** Orders within a customer are correlated; standard order-level t-tests underestimate SEs. Resampling **customers** (`5,000` reps, `seed=42`) preserves within-user correlation.
22. **How do you prove novelty decay statistically instead of eyeballing a line chart?** Balanced `42,000 × 8` panel: paired customer-level DiD comparing W7–8 vs W1–2 (`−0.0222` orders/user, `p < 0.0001`) + customer-clustered linear slope & omnibus Wald interaction tests (`χ² = 67.26, p < 0.0001`).
23. **Could Week 8's `−0.03%` lift just be seasonal noise?** Possibly partly, though control order frequency actually *rose* slightly (`0.0794` W1 → `0.0843` W8) while treatment *fell* (`0.1084 → 0.0842`), strongly supporting decay in treatment effect rather than market drop.
24. **Why apply BH-FDR to subgroup HTE tests?** Testing `5 dimensions × 3 metrics = 15` interactions inflates false positives (`1 − 0.95^15 = 54%`). After BH-FDR, **`0/15`** survive `q < 0.05` — preventing p-hacked targeting!
25. **If `day_var_cm` is `+₹5.01/user` (`p=0.1062`), couldn't there be a positive halo?** Yes! Nonsignificance is **not** proof of zero effect; the 95% CI `[−₹1.07, +₹11.09]` still spans values large enough to offset `−₹7.47`. Recommend a post-reversion holdout.
26. **How did SUTVA get violated?** Both arms drew from the same dark stores and riders, so extra orders from free-delivery users could affect wait times or stockouts for control users.

### Forecasting (Q27–Q32)
27. **Why train strictly on 56 post-launch `DELIVERED` days and exclude refunds?** Pre-launch night rows are 100% `REFUNDED` postings, not operating demand; including them would corrupt level and seasonality.
28. **How did you prevent data leakage in lag/rolling features?** Built features strictly from `t − k` observations and predicted the 28-day horizon **recursively** (feeding prior predictions, never actuals).
29. **Why pick `ridge_weekday_lag` when `seasonal_naive_7d` beat it slightly at 28d (`4.09%` vs `4.16%`)?** 28d has **only 1 rolling fold** (`train=28d, test=28d`) — high variance! Across multi-fold horizons (7d: 4 folds, 14d: 3 folds) and mean city WAPE, Ridge consistently won.
30. **Why is 95% PI empirical coverage `90.8%` instead of `95%`?** Finite-sample residual variance (n=98 backtest residuals) plus early launch-novelty drift slightly under-covers extremes; true future holiday/policy uncertainty can be wider.
31. **Why do the `pi10`/`pi90` profitability rows differ from `ALL` PI totals?** Summing city-level 80% bounds assumes perfect cross-city correlation (conservative: `12,790–15,983`), whereas network-level `ALL` residuals diversify (`13,641–15,132`).
32. **Do the profit scenarios guarantee Bengaluru will make `+₹46k`?** No! They are conditional scenarios assuming constant/modeled unit CM and demand response; actual outcomes depend on post-reversion elasticity, weather, and holidays.

### AI Safety, Reliability & Engineering (Q33–Q40)
33. **Why isn't keyword blocking enough for an LLM-to-SQL chatbot?** Attackers bypass keywords with casing (`sElEcT`), CTEs (`WITH x AS (SELECT * FROM customers)`), comments (`/* ... */`), schema escapes (`main.orders`), or DuckDB file readers (`read_csv`).
34. **Explain NightIQ's 3-layer defense-in-depth.** (1) Input prompt-injection/PII guard (`<=400` chars); (2) `SQLGlot` DuckDB AST **positive allowlist** of 21 aggregate views & safe functions (`LIMIT <= 200`); (3) locked `:memory:` aggregate-only DuckDB (`enable_external_access=false`, `lock_configuration=true`, `memory_limit='256MB'`, `threads=2`, zero raw tables/PII).
35. **How do you prevent the LLM from hallucinating numbers?** The LLM generates structured SQL + an interpretation *template*; Python synthesizes numerical values strictly from the actual returned DataFrame rows.
36. **Why report `B02` and `B03` misses instead of patching them?** Held-out benchmarks measure real generalization. Both safely returned `clarify` (zero hallucination), transparently illustrating Offline Verified SQL's synonym limit vs Live AI.
37. **Why can't you count mocked OpenAI unit tests as Live AI benchmark results?** Mocks verify error handling and fallback plumbing, NOT real model SQL generation accuracy, latency, token cost, or hallucination rate.
38. **What was the most interesting bug you caught in the AI stack?** `sql_validator.py` blocked the legitimate aggregate column `customers` because table names and PII columns shared one blocklist, and `B05` matched `"store"` inside `"store-night"`.
39. **How does Streamlit Community Cloud run without committing the dataset or DuckDB?** `bootstrap.py` downloads official `v1.1`, verifies exact SHA-256 checksums, runs cleaning/DB/financial view builders inside `@st.cache_resource`, and needs zero API secrets.
40. **If you had 2 more weeks, what would you improve first?** (a) Add original-order FK linking for refunds; (b) run a Live OpenAI benchmark with a real key; (c) run a dose-response fee test (`₹15` vs `₹25` vs `₹300` MOV waiver); (d) test HYD `4→2` store consolidation in a controlled pilot.

---

## 10. Honest Personal & Project Boundaries
- Never claim Live OpenAI API was tested unless actually executed with a real key.
- Never claim the 20-commit Git history spans 5 calendar days (actual commits span `2026-12-21` to `2026-12-22`).
- Never claim automated browser testing verified the live cloud URL (`chrome_devtools` MCP was unavailable; manual incognito check recommended).
- All numbers match `reports/NightIQ_Final_Report.pdf`, `reports/CFO_Memo.pdf`, and `reports/final_independent_audit.csv` identically.
