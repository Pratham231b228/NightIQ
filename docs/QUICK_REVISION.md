# NightIQ — Quick Revision Sheet (Top 20 Verified Facts, Formulas & Decisions)

> Zippto Night Owl `v1.1` (SHA-256 identical to `v1`) · Audit: `25/25 PASS` + `1 NOT_TESTED` (`Live OpenAI`) · Tests: `127/127 passed`  
> **GitHub:** https://github.com/Pratham231b228/NightIQ · **Live App:** https://nightiq-analytics.streamlit.app/  
> *Commit history: `20` real commits (`2026-12-21` to `2026-12-22`). Do not fabricate dates or live API results.*

| # | Item | Verified Value / Formula / Decision |
|---:|---|---|
| **1** | **Headline Decision** | **End blanket free night delivery** (restore ₹25 fee) + **consolidate HYD & GUR (4→2 pilot/sunset)**; retain BLR & MUM under ₹25 pricing. |
| **2** | **Cleaning Funnel (`M1`)** | `340,249` raw → **`336,547`** unique (`−3,702` dups) → **`335,647`** clean (`−900` QA test) → **`316,981` delivered** (`10,005` refunds, `8,661` cancelled). |
| **3** | **UTC & City Cleaning** | **`102,224`** `legacy_pos` UTC rows converted to IST (`+5h 30m`); **`13 → 4`** canonical cities (`102,359` rows normalized); **`0`** rows at exact `04:00:00 IST`. |
| **4** | **Refund Forensic Fact** | Standalone `order_id`s (`0` overlap with `DELIVERED`); `100%` of pre-launch night (`1,461`), `night_enabled=False` night (`1,251`), `early_04_05` (`899`), and `2026-11-23` (`36`) rows are `REFUNDED`. |
| **5** | **CM Formula (`cost_sheet.json`)** | `Var CM = 0.22 × (GMV − Discount) + Delivery Fee − Rider Cost − ₹7.00` (rider: `₹58` 00–03, `₹42` 04–05/22–23, `₹34` 06–21). |
| **6** | **Fixed Night-Store Ledger** | `16 stores × 56 nights × ₹2,300 =` **`₹20,60,800.00`** across **`896` store-nights** (**`0` zero-order store-nights**). |
| **7** | **Q6: Night vs Day CM/Order** | Night **`−₹21.52`** (`+₹48.71` var − `₹70.23` fixed; total **`−₹6,31,513.42`**) vs Day **`+₹97.17`**. |
| **8** | **Q7: City Night Losses** | **Hyderabad `−₹52.14`** (`−₹2.64L`), **Gurugram `−₹50.65`** (`−₹2.65L`) = **`83.81%`** of losses; Mumbai `−₹9.41`; Bengaluru `−₹1.77` (`SBEN01`: only profitable store, **`+₹636.62`**). |
| **9** | **Q2, Q3, Q4 (Post-Launch)** | Net GMV: BLR `₹32.12M`, MUM `₹29.16M`, GUR `₹17.01M`, HYD `₹16.81M` · Night share **`16.89%`** (`29,343/173,726`) · AOV: Night **`₹475.08`** vs Day **`₹575.30`**. |
| **10** | **Basket & Break-Even** | Sub-₹300 night baskets (`21.47%` share) earn **`−₹2.60/order` var CM**. Network BE = **`47.22` orders/SN** (current **`32.75`**); restoring ₹25 drops BE to **`37.11/SN`**. |
| **11** | **Q5 SLA & Q9 Refunds** | On-time actual SLA: Night **`80.31%`** (`15m`) vs Day **`66.58%`** (`10m`); **common `10m` SLA: Night `28.35%`**! Refund rate: Night **`3.71%`** (`3.63%` 56d) vs Day **`1.66%`**. |
| **12** | **Q8 Repeat Rate** | **`85.72%`** (`7,687 / 8,968` night buyers placed `>= 2` delivered night orders since launch). |
| **13** | **Q12 & RCT Integrity (`M4`)** | **`42,000`** users (`21,098` FD vs `20,902` C), SRM **`p = 0.3389`**, `0` fee violations, all `|SMD| < 0.05`. Night orders/user: `0.7467` vs `0.6501` (**`+14.86%`**, `p = 1.66e-10`). |
| **14** | **RCT Primary Economic Outcome** | `combined_var_cm_per_user`: `₹364.37` vs `₹371.84` (**`−₹7.47/user`**, `95% CI [−₹14.01, −₹1.21]`, **`p = 0.0204`**). Night var CM/user: `₹27.82` vs `₹40.30` (`−₹12.48`, `p = 5.50e-48`). |
| **15** | **Novelty Decay (`M4` Mandatory)** | W1 **`+36.57%`** → W8 **`−0.03%`** (`p = 0.994`); paired W7–8 vs W1–2 DiD **`−0.0222`** orders/user (`p < 0.0001`). Exploratory HTE: **`0/15`** survive BH-FDR (`q < 0.05`). |
| **16** | **Bonus 1: Habits & Spillover** | Causal ITT `day_orders +0.0326` (`95% CI [−0.0260, +0.0912]`, `p = 0.2752`), `day_var_cm +₹5.01` (`p = 0.1062`). **Nonsignificance ≠ proof of zero effect!** Observational W1–2 cohort (`n = 5,233`): W8 retention `31.20%` vs `33.29%`. |
| **17** | **Bonus 2: 4-Week Forecast** | `ridge_weekday_lag`, **`2026-11-23..2026-12-20`**: **`14,386.48` orders** (`513.8/day`, `32.11/SN`). WAPE: 7d **`3.48%`**, 14d **`3.07%`**, 28d **`4.16%`** (**1 fold only**). Coverage: `80%→79.6%`, `95%→90.8%`. |
| **18** | **28d Profit Scenarios (Non-Guar.)** | Status quo **`−₹3.30L`**. Restore ₹25 (0% drop): **`−₹1.39L`** (BLR **`+₹46.3k`**, MUM **`+₹16.6k`**). Restore ₹25 (−12.9% drop): **`−₹2.54L`** (BLR still **`+₹7.0k`**; HYD/GUR `−₹1.20L` to `−₹1.22L` each). |
| **19** | **Bonus 3: Ask-the-Data Chatbot** | 3-layer security (AST allowlist + locked aggregate DuckDB, **`20/20` probes blocked**). 40-Q held-out (`Offline Verified SQL`): **`92.86%` numeric**, `100%` refusal/clarify, `322 ms` p50. **`B02/B03`** misses disclosed; **`Live OpenAI = NOT_TESTED`**. |
| **20** | **Additional Innovation & 4 Bugs** | **CFO Simulator** (Tab 3, *not* official bonus; avoidable vs allocated cost). **4 real bugs fixed:** `customers` AST false positive, `"weekly"` novelty/Q12 order, `B05` `store-night`, `B25` `forecasted`. |
