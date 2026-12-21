# NightIQ — Official 12 Business Questions Answer Table

> **Definitions:** Night = `00:00–04:00 IST` (`order_hour_ist BETWEEN 0 AND 3`; 0 rows at exact `04:00:00 IST`). Since launch = `order_date_ist >= '2026-09-28'` (56 active delivery dates through `2026-11-22`; `2026-11-23` contains 36 refund-only rows).

## Summary Table

| # | Question | Answer | Notes |
|---:|---|---|---|
| 1 | How many delivered orders are there after cleaning (all 16 weeks)? | **316,981** | All 112 active delivery dates (2026-08-03 to 2026-11-22). |
| 2 | Net GMV (GMV minus refunds) by city since launch, ranked. | **#1 Bengaluru: ₹32,119,888.75 | #2 Mumbai: ₹29,161,024.59 | #3 Gurugram: ₹17,013,914.02 | #4 Hyderabad: ₹16,812,980.89** | Includes 2026-11-23 refund-only rows (order_date_ist >= '2026-09-28'). |
| 3 | Share of orders since launch that are night orders (%). | **16.89% (29,343 / 173,726)** | Computed on delivered orders since 2026-09-28 IST. |
| 4 | Average order value (GMV) of night and of day orders since launch. | **Night: ₹475.08 | Day: ₹575.30** | GMV before discount on delivered orders since launch. |
| 5 | On-time % (delivered within the promised minutes) for night and day orders since launch. | **Night: 80.31% | Day: 66.58%** | Defined as delivered_minutes <= promised_minutes (15m night SLA, 10m day SLA). |
| 6 | Contribution margin per order for night and day orders since launch (net revenue after discounts, minus rider, packaging and night store cost, including store-nights with no orders). | **Night: -₹21.52/order (+₹48.71 pre-store cost) | Day: ₹97.17/order** | Includes 16 * 56 * ₹2,300 = ₹20,60,800 fixed night store cost (2026-09-28 to 2026-11-22). |
| 7 | Which city has the most negative contribution margin per night order? | **Hyderabad (-₹52.14/night order; 5,061 orders)** | 4 night-enabled stores * 56 nights * ₹2,300 = ₹5,15,200 fixed cost per city. |
| 8 | Night repeat rate: of customers with a night order since launch, what % placed 2 or more? | **85.72% (7,687 / 8,968)** | Customers with >=2 delivered night orders since launch / customers with >=1. |
| 9 | Refund rate (refunded GMV as % of GMV) for night and day orders since launch. | **Night: 3.71% | Day: 1.66%** | ABS(refunded GMV) / delivered GMV; excl. 2026-11-23: Night 3.63%, Day 1.66%. |
| 10 | How many duplicate order rows did you remove? | **3,702** | 1,133 exact raw full-row + 2,569 cross-format/cross-spelling pairs. |
| 11 | How many raw rows have timestamps in UTC? | **102,224** | All legacy_pos rows in raw orders.csv ending in 'Z'. |
| 12 | Experiment: night orders per assigned user in the free-delivery and control groups since launch, and the % lift. | **free_delivery: 0.746706 (15,754/21,098) | control: 0.650129 (13,589/20,902) | Lift: +14.86%** | All 42,000 assigned users retained; 100% delivery-fee compliance verified. |

## Exact DuckDB SQL Queries

### Q1 — How many delivered orders are there after cleaning (all 16 weeks)?
**Answer:** 316,981

```sql
SELECT COUNT(*) AS delivered_orders
FROM v_delivered_orders;
```

### Q2 — Net GMV (GMV minus refunds) by city since launch, ranked.
**Answer:** #1 Bengaluru: ₹32,119,888.75 | #2 Mumbai: ₹29,161,024.59 | #3 Gurugram: ₹17,013,914.02 | #4 Hyderabad: ₹16,812,980.89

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

### Q3 — Share of orders since launch that are night orders (%).
**Answer:** 16.89% (29,343 / 173,726)

```sql
SELECT
    COUNT(*) AS total_delivered_orders,
    SUM(CASE WHEN is_night_order THEN 1 ELSE 0 END) AS night_delivered_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night_order THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_share_pct
FROM v_delivered_orders
WHERE order_date_ist >= '2026-09-28';
```

### Q4 — Average order value (GMV) of night and of day orders since launch.
**Answer:** Night: ₹475.08 | Day: ₹575.30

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

### Q5 — On-time % (delivered within the promised minutes) for night and day orders since launch.
**Answer:** Night: 80.31% | Day: 66.58%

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

### Q6 — Contribution margin per order for night and day orders since launch (net revenue after discounts, minus rider, packaging and night store cost, including store-nights with no orders).
**Answer:** Night: -₹21.52/order (+₹48.71 pre-store cost) | Day: ₹97.17/order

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

### Q7 — Which city has the most negative contribution margin per night order?
**Answer:** Hyderabad (-₹52.14/night order; 5,061 orders)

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

### Q8 — Night repeat rate: of customers with a night order since launch, what % placed 2 or more?
**Answer:** 85.72% (7,687 / 8,968)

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

### Q9 — Refund rate (refunded GMV as % of GMV) for night and day orders since launch.
**Answer:** Night: 3.71% | Day: 1.66%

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

### Q10 — How many duplicate order rows did you remove?
**Answer:** 3,702

```sql
-- Verified against raw orders.csv (340,249 rows) vs unique order_id (336,547)
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed
FROM read_csv('data/raw/zippto_night_owl_v1/orders.csv', all_varchar=true, header=true);
```

### Q11 — How many raw rows have timestamps in UTC?
**Answer:** 102,224

```sql
SELECT COUNT(*) AS raw_utc_rows
FROM read_csv('data/raw/zippto_night_owl_v1/orders.csv', all_varchar=true, header=true)
WHERE created_at LIKE '%Z' OR created_at LIKE '%+00:00' OR created_at LIKE '%UTC%';
```

### Q12 — Experiment: night orders per assigned user in the free-delivery and control groups since launch, and the % lift.
**Answer:** free_delivery: 0.746706 (15,754/21,098) | control: 0.650129 (13,589/20,902) | Lift: +14.86%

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
