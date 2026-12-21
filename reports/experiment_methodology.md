# NightIQ — A/B Experiment Methodology & Findings (Day 3, Session 1)

**Experiment:** `free_delivery` (₹0 night delivery fee, `n = 21,098`) vs `control` (₹25 night delivery fee, `n = 20,902`)  
**Total randomized population:** **42,000** customers (`LEFT JOIN` from `experiment_assignment`; retains **4,420** customers with 0 post-launch delivered orders and **33,032** with 0 night orders).  
**Window:** `2026-09-28` to `2026-11-22` (56 active delivery dates, `Asia/Kolkata`).  
**Code & SQL:** [experiment_analysis.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/src/nightiq/experiment_analysis.py) · [04_experiment_analysis.ipynb](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/notebooks/04_experiment_analysis.ipynb) · [experiment_analysis.sql](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/reports/sql/experiment_analysis.sql)  
**Tests:** [test_experiments.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/tests/test_experiments.py) — **29/29 total pytest suite passed in 28.04s**.

---

## 1. Decision & Bottom Line
**Blanket free night delivery is statistically significantly value-destructive and should NOT be rolled out as tested.** While it lifted night order frequency by **+14.86%** (`p = 1.66e-10`), it failed to meaningfully move night conversion (`p = 0.3773`) or AOV (`p = 0.6948`), destroying **−₹12.48/user** in night variable CM (`p = 5.50e-48`) and **−₹7.47/user (−2.01%)** in our **primary economic outcome (combined day + night variable CM/user, 95% CI [−₹14.01, −₹1.21], `p = 0.0204`)**.

---

## 2. Randomization, SRM, Compliance & Baseline Balance

| Check | Result | Statistic / p-value | Pass |
|---|---|---|---|
| Assignment integrity | 42,000 rows, 42,000 unique IDs, 1 `assigned_at` (`2026-09-28`) | — | Yes |
| 50/50 SRM (χ² goodness-of-fit) | `21,098` (50.23%) vs `20,902` (49.77%) | χ² = `0.9147`, `p = 0.3389` (binom `p = 0.3413`) | Yes |
| City independence (χ²) | Balanced across all 4 cities (`dof = 3`) | χ² = `2.4062`, `p = 0.4925` | Yes |
| Fee compliance (delivered night) | **0 / 29,343 violations** (`₹0` vs `₹25`) | `0` violations | Yes |
| Fee compliance (cancelled night) | **0 / 1,253 violations** | `0` violations | Yes |

### Baseline Balance (`< 2026-09-28`, `baseline_balance.csv`)
- All 10 features satisfy practical balance (`|SMD| < 0.05`; max `|SMD| = 0.0306`).
- Pre-experiment order frequency (`p = 0.8257`), GMV (`p = 0.5337`), discount (`p = 0.6093`), variable CM (`p = 0.4845`), and all 4 city shares (`p ≥ 0.1852`) show no significant differences.
- **Transparency note:** Because `N = 42,000` is large, two tiny differences reach `p < 0.01`: `pre_converted` (`0.8682` vs `0.8577`, `SMD = +0.0306`, `p = 0.0017`) and `tenure_days_at_launch` (`253.62` vs `256.57`, `SMD = −0.0255`, `p = 0.0088`). Both are far below the `|SMD| = 0.05` practical threshold; CUPED/regression adjustment could tighten variance further in future work.

---

## 3. Statistical Inference Methodology
- **Unit of analysis:** `customer_id` (unit of randomization — never order-level).
- **Estimand:** Intent-to-Treat (ITT) across all 42,000 assigned customers (retaining zero-order customers).
- **Bootstrap:** **5,000** reproducible multinomial cluster bootstrap iterations (`seed = 42`, batched 250 reps/batch for low memory footprint) yielding percentile **95% CIs** for absolute difference and relative % lift.
- **AOV & CM/order:** **Ratio-of-sums cluster bootstrap** (`SUM(numerator) / SUM(denominator)` within each bootstrap draw) to avoid unweighted mean-of-ratios bias.
- **Analytical tests:** Welch's t-test for continuous/frequency outcomes; pooled two-proportion z-test for binary conversion rates; two-sided bootstrap p-value for ratio-of-sums metrics.
- **Fixed store costs (`₹20,60,800`):** Kept **strictly separate** from customer-level variable CM because dark stores are shared across both treatment and control customers.

---

## 4. Intent-to-Treat Results (`experiment_effects.csv`)

| Metric | Free Delivery | Control | Abs Diff [95% CI] | % Lift | p-value |
|---|---:|---:|---|---:|---:|
| **combined_var_cm_per_user (Primary)** | **₹364.37** | **₹371.84** | **−₹7.47 [−14.01, −1.21]** | **−2.01%** | **0.0204** |
| night_var_cm_per_user | ₹27.82 | ₹40.30 | −₹12.48 [−14.14, −10.76] | −30.96% | 5.50e-48 |
| day_var_cm_per_user | ₹336.55 | ₹331.54 | +₹5.01 [−1.23, +11.09] | +1.51% | 0.1062 |
| night_net_rev_per_user | ₹76.36 | ₹82.56 | −₹6.20 [−9.72, −2.67] | −7.51% | 0.0005 |
| combined_net_rev_per_user | ₹557.32 | ₹557.14 | +₹0.18 [−9.19, +9.32] | +0.03% | 0.9691 |
| night_conversion_rate | 21.53% | 21.18% | +0.35 pp [−0.45, +1.13] | +1.67% | 0.3773 |
| day_conversion_rate | 86.57% | 86.53% | +0.04 pp [−0.60, +0.69] | +0.05% | 0.9049 |
| total_conversion_rate | 89.50% | 89.46% | +0.04 pp [−0.53, +0.63] | +0.05% | 0.8909 |
| **night_orders_per_user (Q12)** | **0.746706** | **0.650129** | **+0.0966 [+0.0670, +0.1260]** | **+14.86%** | **1.66e-10** |
| day_orders_per_user | 3.4539 | 3.4213 | +0.0326 [−0.0288, +0.0916] | +0.95% | 0.2752 |
| total_orders_per_user | 4.2006 | 4.0714 | +0.1292 [+0.0619, +0.1968] | +3.17% | 0.0001 |
| night_aov_gmv *(ratio)* | ₹475.54 | ₹474.54 | +₹0.99 [−4.03, +6.11] | +0.21% | 0.6948 |
| day_aov_gmv *(ratio)* | ₹576.54 | ₹574.03 | +₹2.51 [−0.28, +5.27] | +0.44% | 0.0812 |
| night_var_cm_per_order *(ratio)* | ₹37.26 | ₹61.99 | −₹24.73 [−25.83, −23.62] | −39.89% | <0.0001 |

**Key reconciliations:**
- Q12 lift: `0.746706` vs `0.650129` = **+14.8550%** (exact match).
- Night variable CM/user: **`₹27.82`** (`27.8211`) vs **`₹40.30`** (`40.2984`) (exact match).
- Implied treatment-arm combined variable CM delta across `21,098` users: **−₹1,57,497.20** (vs night-only delta: **−₹2,63,247.91**).

---

## 5. Refund Sensitivity & City Heterogeneity
- **Refund postings (`experiment_refund_sensitivity.csv`, posted `>= 2026-09-28`):** No statistically significant difference between arms on total refund postings/user (`0.1373` vs `0.1346`, `p = 0.4770`), night-hour refund postings/user (`0.0350` vs `0.0357`, `p = 0.7209`), total refunded GMV/user (`p = 0.3229`, implied 22% GM drag `−₹0.32/user`), or night-hour refunded GMV/user (`p = 0.9201`). Refunds do not change the conclusion.
- **City heterogeneity (`experiment_city_heterogeneity.csv`, exploratory):** Night variable CM/user is significantly negative in **all 4 cities** (Hyderabad `−₹14.23`, Bengaluru `−₹12.85`, Mumbai `−₹12.26`, Gurugram `−₹10.43`; all `p < 0.0001`). Combined variable CM/user is significantly negative in Hyderabad (`−₹22.99`, `p = 0.0025`), marginally negative in Mumbai (`−₹10.35`, `p = 0.0843`), and indistinguishable from zero in Gurugram (`−₹5.15`, `p = 0.4945`) and Bengaluru (`+₹1.88`, `p = 0.7296`). Note: exploratory subgroups are not adjusted for multiple testing.

---

## 6. Causal Limitations & Interference (SUTVA)
1. **Shared-store and rider interference:** Both treatment and control customers compete for the **same 16 night dark stores and 240 riders**. Free delivery increases order volume by 14.86%, which could degrade rider availability/SLAs for control users (potential spillover bias).
2. **Binary fee design:** Only `₹0` vs `₹25` was tested; optimal intermediate fees (e.g., `₹10`, `₹15`, `₹19`) or minimum-order free-delivery thresholds (`₹500+`) cannot be inferred causally without a new test.
3. **Novelty & horizon:** 56 days captures short-run habit and promotion response; long-run retention/LTV effects after `2026-11-22` are unobserved.
4. **Fixed cost separation:** If free delivery enabled enough incremental volume in some city to prevent closing a night store, fixed-cost leverage would matter at market level—but customer-level randomization cannot directly estimate store-level fixed-cost counterfactuals.
5. **Unlinked refund timestamps:** Refund postings lack original-order IDs, so refund-adjusted order-level CM cannot be computed directly.

---

## 7. Forest Plots & Artifacts
- [experiment_forest_orders_and_conv.html](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/reports/figures/experiment_forest_orders_and_conv.html)
- [experiment_forest_economics.html](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/reports/figures/experiment_forest_economics.html)
- CSVs: `randomization_check.csv`, `baseline_balance.csv`, `experiment_effects.csv`, `experiment_refund_sensitivity.csv`, `experiment_city_heterogeneity.csv`
