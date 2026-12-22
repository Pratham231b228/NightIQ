# NightIQ — Semantic Metrics & Approved Analyst Schema

Canonical business definitions and **aggregate-only** DuckDB views exposed to the NightIQ GenAI SQL Analyst. **No raw order rows, `customer_id`s, PII, or unapproved tables exist in the analyst sandbox.**

---

## 1. Canonical Business Definitions (`v1.1` Verified)
- **Night window:** `00:00` to `03:59 IST` (`0` rows exist at exact `04:00:00 IST`). Everything else is **day**.
- **Since launch:** `2026-09-28` through `2026-11-22` (**56 complete delivery days**, 896 enabled store-nights = `16 × 56`). Trailing `2026-11-23` contains 36 refund-only postings.
- **Net revenue / order:** `0.22 × (GMV − discount) + delivery_fee`
- **Variable CM / order:** `net_revenue − rider_cost_per_order − ₹7.00 packaging`
- **Fixed night-store cost:** `₹2,300` per night-enabled store per night since launch (`16 × 56 × ₹2,300 = ₹20,60,800.00`), including zero-order store-nights.
- **Allocated night CM / order:** `(SUM(variable_cm) − ₹20,60,800) / delivered_night_orders`
- **On-time %:** `delivered_minutes <= promised_minutes` (Night SLA = 15m, Day SLA = 10m; common 10m threshold reported separately for fair comparison).
- **Refund postings:** Timestamped posting events, NOT guaranteed original fulfillment hours.
- **Experiment scope:** `free_delivery` (`n = 21,098`, ₹0 night fee) vs `control` (`n = 20,902`, ₹25 night fee); primary economic outcome is combined day + night variable CM per assigned user (fixed store costs kept separate).

---

## 2. Approved Aggregate Views in Analyst Sandbox
| View | Rows | Purpose |
|---|---:|---|
| `v_agg_q12_answers` | 12 | Official verified Q1–Q12 answers & notes |
| `v_agg_city_night_economics` | 4 | City night unit economics, break-even, orders/SN |
| `v_agg_city_economics` | 8 | City × segment (`night`/`day`) orders, AOV, fee, rider cost, var CM |
| `v_agg_store_night_economics` | 16 | Store-level night economics, zero-order SN, BE gap |
| `v_agg_store_night_ledger` | 896 | Store × date aggregate ledger (zero PII) |
| `v_agg_hourly_economics` | 24 | Hour `0–23` IST orders, AOV, rider cost, var/alloc CM |
| `v_agg_weekly_economics` | 16 | Launch ISO week × segment economics & fixed cost |
| `v_agg_basket_economics` | 10 | Segment × basket GMV tier economics & % positive margin |
| `v_agg_sla_comparison` | 2 | Actual SLA vs common 10m/12m/15m & p50/p90/p95 |
| `v_agg_refund_sensitivity` | 2 | 56-day vs trailing `2026-11-23` refund sensitivity |
| `v_agg_experiment_effects` | 15 | Full 42k ITT effects, 95% bootstrap CIs, p-values |
| `v_agg_weekly_treatment_effects` | 48 | W1–W8 weekly ITT effects + 95% CIs |
| `v_agg_novelty_tests` | 6 | W1–2 vs W7–8 paired DiD & customer-clustered OLS |
| `v_agg_segment_effects` | 48 | Exploratory pre-treatment HTE + BH-FDR q-values |
| `v_agg_customer_repeat_profile` | 4 | Night frequency tiers & daytime cross-shop (observational) |
| `v_agg_daytime_spillover` | 9 | Pure causal ITT daytime spillover (all 42k users) |
| `v_agg_landmark_cohort` | 12 | W1–2 landmark cohort W3–W8 retention (observational) |
| `v_agg_net_gmv_by_city` | 4 | Official Q2 net GMV ranking |
| `v_agg_forecast_daily` | 140 | 28-day forecast (`2026-11-23..2026-12-20`) + 80%/95% PIs |
| `v_agg_forecast_weekly` | 20 | Weekly forecast summary vs break-even |
| `v_agg_forecast_backtest` | 60 | 7/14/28d rolling-origin MAE/RMSE/WAPE |

## 3. Strictly Forbidden Scope
- Raw tables (`orders`, `customers`, `riders`, `experiment_assignment`), `customer_id`, PII, external files (`read_csv`, `read_parquet`, `httpfs`), DB attachments, extensions, DDL/DML writes, multi-statement SQL, and unsupported non-NightIQ topics.
