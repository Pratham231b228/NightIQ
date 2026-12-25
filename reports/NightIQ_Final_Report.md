# NightIQ — Final Submission Report (Zippto Night Owl `v1.1`)

**Public GitHub:** https://github.com/Pratham231b228/NightIQ  
**Live Dashboard:** https://nightiq-analytics.streamlit.app/  
**Date:** 25 December 2026 | **Automated Tests:** 145/145 passed | **Live OpenAI:** `NOT_TESTED` (no API key configured)

---

## Executive Decision (CFO Memo Summary)

1. **End blanket free night delivery** (restore ₹25 fee network-wide).
2. **Pilot consolidating low-density night-enabled stores** in Hyderabad and Gurugram (proposed 4→2 pilot, *not* a guaranteed outcome), while keeping Bengaluru and Mumbai under ₹25 pricing.

- **8-week night loss:** `−₹6.32L` (`−₹21.52/order`, 29,343 delivered orders); Hyderabad + Gurugram drive **83.81%** of losses.
- **RCT primary outcome (`N=42,000`):** combined day+night variable CM/user `−₹7.47` (`95% CI [-₹14.01, -₹1.21]`, `p=0.0204`). Week 8 lift decayed from `+36.57%` → **`-0.03%`** (`p=0.994`).
- **28-day forecast (`2026-11-23..2026-12-20`, `ridge_weekday_lag`):** `14,386.48` orders (`32.11/SN` vs `47.22` BE). Under ₹25 fee reversion, **Bengaluru flips profitable under both demand bounds (`+₹7,001.74` to `+₹46,308.33`)**, while HYD & GUR remain deeply loss-making.

---

## M1 — Data Quality & Version Verification

- Raw `orders.csv`: `340,249` → deduped `336,547` (`-3,702`: `1,133` exact + `2,569` cross-format, 0 conflicts) → clean `335,647` (`-900` `C_TEST_QA` test orders).
- Statuses: `DELIVERED=316,981`, `REFUNDED=10,005` (preserved standalone negative GMV), `CANCELLED=8,661`.
- City variants: 13 → 4 canonical; UTC→IST: `102,224` `legacy_pos` rows; Structural nulls preserved; 0 FK orphans; `22/22` DuckDB checks passed.
- `v1` vs `v1.1` SHA-256 parity: **all 7 underlying data & cost files byte-for-byte identical** (`v1.1` adds `questions.md` & `README.md`). Wording mismatch flagged: refunds carry standalone `order_id`s rather than matching delivered `order_id`s.

---

## M2 — Official 12 Business Questions & Reproducible SQL

| # | Question | Verified Answer | Notes |
|---:|---|---|---|
| Q1 | How many delivered orders are there after cleaning (all 16 weeks)? | **316,981** | All 112 active delivery dates (2026-08-03 to 2026-11-22). |
| Q2 | Net GMV (GMV minus refunds) by city since launch, ranked. | **#1 Bengaluru: ₹32,119,888.75 | #2 Mumbai: ₹29,161,024.59 | #3 Gurugram: ₹17,013,914.02 | #4 Hyderabad: ₹16,812,980.89** | Includes 2026-11-23 refund-only rows (order_date_ist >= '2026-09-28'). |
| Q3 | Share of orders since launch that are night orders (%). | **16.89% (29,343 / 173,726)** | Computed on delivered orders since 2026-09-28 IST. |
| Q4 | Average order value (GMV) of night and of day orders since launch. | **Night: ₹475.08 | Day: ₹575.30** | GMV before discount on delivered orders since launch. |
| Q5 | On-time % (delivered within the promised minutes) for night and day orders since launch. | **Night: 80.31% | Day: 66.58%** | Defined as delivered_minutes <= promised_minutes (15m night SLA, 10m day SLA). |
| Q6 | Contribution margin per order for night and day orders since launch (net revenue after discounts, minus rider, packaging and night store cost, including store-nights with no orders). | **Night: -₹21.52/order (+₹48.71 pre-store cost) | Day: ₹97.17/order** | Includes 16 * 56 * ₹2,300 = ₹20,60,800 fixed night store cost (2026-09-28 to 2026-11-22). |
| Q7 | Which city has the most negative contribution margin per night order? | **Hyderabad (-₹52.14/night order; 5,061 orders)** | 4 night-enabled stores * 56 nights * ₹2,300 = ₹5,15,200 fixed cost per city. |
| Q8 | Night repeat rate: of customers with a night order since launch, what % placed 2 or more? | **85.72% (7,687 / 8,968)** | Customers with >=2 delivered night orders since launch / customers with >=1. |
| Q9 | Refund rate (refunded GMV as % of GMV) for night and day orders since launch. | **Night: 3.71% | Day: 1.66%** | ABS(refunded GMV) / delivered GMV; excl. 2026-11-23: Night 3.63%, Day 1.66%. |
| Q10 | How many duplicate order rows did you remove? | **3,702** | 1,133 exact raw full-row + 2,569 cross-format/cross-spelling pairs. |
| Q11 | How many raw rows have timestamps in UTC? | **102,224** | All legacy_pos rows in raw orders.csv ending in 'Z'. |
| Q12 | Experiment: night orders per assigned user in the free-delivery and control groups since launch, and the % lift. | **free_delivery: 0.746706 (15,754/21,098) | control: 0.650129 (13,589/20,902) | Lift: +14.86%** | All 42,000 assigned users retained; 100% delivery-fee compliance verified. |

---

## M3 — Unit Economics & Store-Night Ledger

- Formula: `CM = 0.22*(gmv-discount) + delivery_fee - rider_cost - 7.00 - fixed_night_store_cost`
- Fixed night-store allocation: `16 × 56 × ₹2,300 = ₹20,60,800` across **896 store-nights** (**0 zero-order store-nights**).
- Night CM: **`−₹21.52/order`** (`+₹48.71` variable, `−₹70.23` fixed) vs Day **`₹97.17/order`**.
- Only `SBEN01` (`+₹636.62`) breaks even; sub-₹300 night baskets earn `−₹2.60/order` variable CM.
- SLA comparison: Night `80.31%` (15m SLA) vs Day `66.58%` (10m SLA); common 10m threshold: Night **`28.35%`** vs Day **`66.58%`**.
- Refund sensitivity (posting hour ≠ fulfillment hour): Night `3.63%` (56d) / `3.71%` (incl. Nov 23) vs Day `1.66%`.

---

## M4 (Mandatory) — Causal A/B RCT, Novelty & Exploratory HTE

- `N = 42,000` (`free_delivery=21,098`, `control=20,902`), SRM `p=0.3389`, 0 fee violations, all baseline `|SMD| < 0.05`.
- `night_orders_per_user`: `0.7467` vs `0.6501` (**`+14.86%`**, `p=1.66e-10`).
- `night_var_cm_per_user`: `₹27.82` vs `₹40.30` (**`−₹12.48`**, `p=5.50e-48`).
- `combined_var_cm_per_user` (Primary): `₹364.37` vs `₹371.84` (**`−₹7.47`**, `95% CI [-14.01, -1.21]`, `p=0.0204`).
- Novelty decay (42k × 8wk panel): W1 `+36.57%` → W8 `−0.03%` (`p=0.994`); paired DiD `−0.0222` (`p<0.0001`).
- Exploratory HTE: `0/15` interaction tests survive BH-FDR (`q<0.05`); `0/16` segments profitable on night var CM.
- Limitations: SUTVA shared-store/rider interference, binary fee scope, unlinked refund postings.

---

## Bonus 1 — Nighttime-to-Daytime Customer Habit & Spillover

- **Causal ITT (all 42,000 users):** `day_orders +0.0326` (`95% CI [-0.0260, +0.0912]`, `p=0.2752`); `day_var_cm +₹5.01` (`95% CI [-₹1.07, +₹11.09]`, `p=0.1062`). **Nonsignificance is NOT proof of zero effect.**
- **Observational W1–2 landmark cohort (`n=5,233`):** W8 night retention `31.20%` (treatment) vs `33.29%` (control); repeat rate `85.72%` (`7,687 / 8,968`); daytime orders flat `3.43–3.45` across all night-frequency tiers.

---

## M5 + Additional Innovation — 9-Tab Streamlit App & CFO Simulator

- Deployed at https://nightiq-analytics.streamlit.app/ with SHA-256 cold-boot initialization and zero required API secrets.
- Full simulator scenario matrix: [profitability_simulator_scenarios.csv](profitability_simulator_scenarios.csv).

---

## M6 / Official Bonus 2 — 4-Week Night Demand Forecast & Scenarios

- Selected: `ridge_weekday_lag` (`7d ALL WAPE 3.48%`, `14d 3.07%`, `28d 4.16%` — 1 fold only). Empirical coverage: `80%→79.6%`, `95%→90.8%`.
- Reconciled 28d total (`2026-11-23..2026-12-20`): **`14,386.48` orders** (`32.11/SN` vs `47.22` BE).
- Illustrative scenarios (NOT guaranteed outcomes): [forecast_profitability.csv](forecast_profitability.csv).

---

## M7 / Official Bonus 3 — Ask-the-Data Chatbot, Benchmark & Bugs

- **40-Q baseline (preserved untouched):** Intent `95.0%`, Numeric `92.86%` (`B02/B03` missed). **Post-robustness (`f76e937`):** `40/40` intent (`B02/B03` resolved via general NLU normalization).
- **36-Q new robustness benchmark:** Intent `80.56% → 100.00%`, SQL exec `76.67% → 100.00%`, Numeric **`43.33% → 96.67% (29/30)`** (`R08` city×segment vs network rollup honestly disclosed), Security **`39/42 → 42/42` blocked** (closed `CROSS JOIN`, implicit comma join, `"dump the entire database"`).
- **Live OpenAI mode:** **`NOT_TESTED`** (no `OPENAI_API_KEY` configured; mocked unit tests are NOT reported as live benchmarks).
- **Full robustness details:** [AI_ROBUSTNESS_REPORT.md](../docs/AI_ROBUSTNESS_REPORT.md).

---

## Appendix A — Complete SQL Queries (Official 12 Questions)

### Q1: How many delivered orders are there after cleaning (all 16 weeks)?
**Answer:** 316,981  
*Notes:* All 112 active delivery dates (2026-08-03 to 2026-11-22).

```sql
SELECT COUNT(*) AS delivered_orders
FROM v_delivered_orders;
```

### Q2: Net GMV (GMV minus refunds) by city since launch, ranked.
**Answer:** #1 Bengaluru: ₹32,119,888.75 | #2 Mumbai: ₹29,161,024.59 | #3 Gurugram: ₹17,013,914.02 | #4 Hyderabad: ₹16,812,980.89  
*Notes:* Includes 2026-11-23 refund-only rows (order_date_ist >= '2026-09-28').

```sql
SELECT
    city,
    ROUND(SUM(CASE WHEN is_delivered THEN gmv ELSE 0 END), 2) AS delivered_gmv,
    ROUND(SUM(CASE WHEN is_refunded THEN ABS(gmv) ELSE 0 END), 2) AS refunded_gmv,
    ROUND(SUM(CASE WHEN is_delivered THEN gmv WHEN is_refunded THEN gmv ELSE 0 END), 2) AS net_gmv
FROM v_orders_enriched
WHERE order_date_ist >= '2026-09-28'
GROUP BY city
ORDER BY net_gmv DESC;
```

### Q3: Share of orders since launch that are night orders (%).
**Answer:** 16.89% (29,343 / 173,726)  
*Notes:* Computed on delivered orders since 2026-09-28 IST.

```sql
SELECT
    COUNT(*) AS total_delivered_orders,
    SUM(CASE WHEN is_night_order THEN 1 ELSE 0 END) AS night_delivered_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night_order THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_share_pct
FROM v_delivered_orders
WHERE order_date_ist >= '2026-09-28';
```

### Q4: Average order value (GMV) of night and of day orders since launch.
**Answer:** Night: ₹475.08 | Day: ₹575.30  
*Notes:* GMV before discount on delivered orders since launch.

```sql
SELECT
    CASE WHEN is_night_order THEN 'night' ELSE 'day' END AS segment,
    COUNT(*) AS delivered_orders,
    ROUND(AVG(gmv), 2) AS avg_order_value_gmv
FROM v_delivered_orders
WHERE order_date_ist >= '2026-09-28'
GROUP BY segment
ORDER BY segment DESC;
```

### Q5: On-time % (delivered within the promised minutes) for night and day orders since launch.
**Answer:** Night: 80.31% | Day: 66.58%  
*Notes:* Defined as delivered_minutes <= promised_minutes (15m night SLA, 10m day SLA).

```sql
SELECT
    CASE WHEN is_night_order THEN 'night' ELSE 'day' END AS segment,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END), 4) AS on_time_pct
FROM v_delivered_orders
WHERE order_date_ist >= '2026-09-28'
GROUP BY segment
ORDER BY segment DESC;
```

### Q6: Contribution margin per order for night and day orders since launch (net revenue after discounts, minus rider, packaging and night store cost, including store-nights with no orders).
**Answer:** Night: -₹21.52/order (+₹48.71 pre-store cost) | Day: ₹97.17/order  
*Notes:* Includes 16 * 56 * ₹2,300 = ₹20,60,800 fixed night store cost (2026-09-28 to 2026-11-22).

```sql
WITH params AS (SELECT * FROM cost_parameters),
n_stores AS (SELECT COUNT(*) AS cnt FROM stores WHERE night_enabled),
n_nights AS (
    SELECT COUNT(DISTINCT order_date_ist) AS cnt
    FROM v_delivered_orders
    WHERE order_date_ist >= '2026-09-28'
),
base AS (
    SELECT
        CASE WHEN o.is_night_order THEN 'night' ELSE 'day' END AS segment,
        o.gmv,
        o.discount,
        o.delivery_fee,
        o.rider_cost_per_order,
        p.gross_margin_on_goods,
        p.packaging_cost_per_order,
        p.night_store_cost_per_store_per_night_inr,
        ns.cnt AS enabled_stores,
        nn.cnt AS launch_nights
    FROM v_delivered_orders AS o
    CROSS JOIN params AS p
    CROSS JOIN n_stores AS ns
    CROSS JOIN n_nights AS nn
    WHERE o.order_date_ist >= '2026-09-28'
)
SELECT
    segment,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gross_margin_on_goods * (gmv - discount) + delivery_fee), 2) AS net_revenue,
    ROUND(SUM(rider_cost_per_order), 2) AS rider_cost,
    ROUND(SUM(packaging_cost_per_order), 2) AS packaging_cost,
    ROUND(CASE WHEN segment = 'night' THEN MAX(enabled_stores * launch_nights * night_store_cost_per_store_per_night_inr) ELSE 0 END, 2) AS night_store_cost,
    ROUND(AVG(gross_margin_on_goods * (gmv - discount) + delivery_fee - rider_cost_per_order - packaging_cost_per_order), 2) AS cm_before_store_cost,
    ROUND((
        SUM(gross_margin_on_goods * (gmv - discount) + delivery_fee - rider_cost_per_order - packaging_cost_per_order)
        - CASE WHEN segment = 'night' THEN MAX(enabled_stores * launch_nights * night_store_cost_per_store_per_night_inr) ELSE 0 END
    ) / COUNT(*), 2) AS cm_per_order
FROM base
GROUP BY segment
ORDER BY segment DESC;
```

### Q7: Which city has the most negative contribution margin per night order?
**Answer:** Hyderabad (-₹52.14/night order; 5,061 orders)  
*Notes:* 4 night-enabled stores * 56 nights * ₹2,300 = ₹5,15,200 fixed cost per city.

```sql
WITH params AS (SELECT * FROM cost_parameters),
city_stores AS (
    SELECT city, COUNT(*) AS enabled_stores
    FROM stores
    WHERE night_enabled
    GROUP BY city
),
n_nights AS (
    SELECT COUNT(DISTINCT order_date_ist) AS cnt
    FROM v_delivered_orders
    WHERE order_date_ist >= '2026-09-28'
)
SELECT
    o.city,
    COUNT(*) AS night_delivered_orders,
    MAX(cs.enabled_stores) AS enabled_stores,
    MAX(nn.cnt) AS launch_nights,
    ROUND(MAX(cs.enabled_stores * nn.cnt * p.night_store_cost_per_store_per_night_inr), 2) AS night_store_cost,
    ROUND(AVG(p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee - o.rider_cost_per_order - p.packaging_cost_per_order), 2) AS cm_before_store_cost,
    ROUND((
        SUM(p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee - o.rider_cost_per_order - p.packaging_cost_per_order)
        - MAX(cs.enabled_stores * nn.cnt * p.night_store_cost_per_store_per_night_inr)
    ) / COUNT(*), 2) AS cm_per_night_order
FROM v_delivered_orders AS o
JOIN city_stores AS cs ON o.city = cs.city
CROSS JOIN params AS p
CROSS JOIN n_nights AS nn
WHERE o.order_date_ist >= '2026-09-28' AND o.is_night_order
GROUP BY o.city
ORDER BY cm_per_night_order ASC;
```

### Q8: Night repeat rate: of customers with a night order since launch, what % placed 2 or more?
**Answer:** 85.72% (7,687 / 8,968)  
*Notes:* Customers with >=2 delivered night orders since launch / customers with >=1.

```sql
WITH cust_night AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM v_delivered_orders
    WHERE order_date_ist >= '2026-09-28' AND is_night_order
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 4) AS repeat_rate_pct
FROM cust_night;
```

### Q9: Refund rate (refunded GMV as % of GMV) for night and day orders since launch.
**Answer:** Night: 3.71% | Day: 1.66%  
*Notes:* ABS(refunded GMV) / delivered GMV; excl. 2026-11-23: Night 3.63%, Day 1.66%.

```sql
SELECT
    CASE WHEN is_night_order THEN 'night' ELSE 'day' END AS segment,
    ROUND(SUM(CASE WHEN is_delivered THEN gmv ELSE 0 END), 2) AS delivered_gmv,
    ROUND(SUM(CASE WHEN is_refunded THEN ABS(gmv) ELSE 0 END), 2) AS refunded_gmv,
    ROUND(100.0 * SUM(CASE WHEN is_refunded THEN ABS(gmv) ELSE 0 END) / SUM(CASE WHEN is_delivered THEN gmv ELSE 0 END), 4) AS refund_rate_pct
FROM v_orders_enriched
WHERE order_date_ist >= '2026-09-28'
GROUP BY segment
ORDER BY segment DESC;
```

### Q10: How many duplicate order rows did you remove?
**Answer:** 3,702  
*Notes:* 1,133 exact raw full-row + 2,569 cross-format/cross-spelling pairs.

```sql
-- Verified against raw orders.csv (340,249 rows) vs unique order_id (336,547)
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed
FROM read_csv('data/raw/zippto_night_owl_v1/orders.csv', all_varchar=true, header=true);
```

### Q11: How many raw rows have timestamps in UTC?
**Answer:** 102,224  
*Notes:* All legacy_pos rows in raw orders.csv ending in 'Z'.

```sql
SELECT COUNT(*) AS raw_utc_rows
FROM read_csv('data/raw/zippto_night_owl_v1/orders.csv', all_varchar=true, header=true)
WHERE created_at LIKE '%Z' OR created_at LIKE '%+00:00' OR created_at LIKE '%UTC%';
```

### Q12: Experiment: night orders per assigned user in the free-delivery and control groups since launch, and the % lift.
**Answer:** free_delivery: 0.746706 (15,754/21,098) | control: 0.650129 (13,589/20,902) | Lift: +14.86%  
*Notes:* All 42,000 assigned users retained; 100% delivery-fee compliance verified.

```sql
WITH night_by_cust AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM v_delivered_orders
    WHERE order_date_ist >= '2026-09-28' AND is_night_order
    GROUP BY customer_id
),
arm_stats AS (
    SELECT
        e.experiment_group,
        COUNT(*) AS assigned_users,
        SUM(COALESCE(n.night_orders, 0)) AS night_orders,
        1.0 * SUM(COALESCE(n.night_orders, 0)) / COUNT(*) AS night_orders_per_user
    FROM experiment_assignment AS e
    LEFT JOIN night_by_cust AS n ON e.customer_id = n.customer_id
    GROUP BY e.experiment_group
)
SELECT
    experiment_group,
    assigned_users,
    night_orders,
    ROUND(night_orders_per_user, 6) AS night_orders_per_user,
    ROUND(
        100.0 * (
            MAX(CASE WHEN experiment_group = 'free_delivery' THEN night_orders_per_user END) OVER ()
            - MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER ()
        ) / MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER (),
        4
    ) AS pct_lift_vs_control
FROM arm_stats
ORDER BY experiment_group DESC;
```
