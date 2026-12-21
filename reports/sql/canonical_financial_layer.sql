-- Canonical NightIQ Financial SQL Layer (Day 2 Session 2)
-- Shared source of truth for Q6/Q7, root-cause diagnostics, report, and dashboard.
-- Window: 2026-09-28 to 2026-11-22 (56 active delivery dates, Asia/Kolkata).

CREATE OR REPLACE VIEW v_order_financials AS
SELECT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.rider_id,
    o.city,
    o.store_night_enabled,
    o.experiment_group,
    o.order_date_ist,
    o.order_hour_ist,
    o.hour_band_ist,
    o.order_week_start_ist,
    o.order_iso_week,
    o.is_night_order,
    CASE WHEN o.is_night_order THEN 'night' ELSE 'day' END AS segment,
    o.gmv,
    o.discount,
    o.delivery_fee,
    o.promo_code,
    o.promised_minutes,
    o.delivered_minutes,
    o.rider_cost_per_order AS rider_cost_inr,
    p.gross_margin_on_goods,
    p.packaging_cost_per_order AS packaging_cost_inr,
    p.night_store_cost_per_store_per_night_inr,
    (p.gross_margin_on_goods * (o.gmv - o.discount)) AS gross_margin_inr,
    (p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue_inr,
    (
        p.gross_margin_on_goods * (o.gmv - o.discount)
        + o.delivery_fee
        - o.rider_cost_per_order
        - p.packaging_cost_per_order
    ) AS variable_cm_inr,
    (
        p.gross_margin_on_goods * (o.gmv - o.discount)
        + o.delivery_fee
        - o.rider_cost_per_order
        - p.packaging_cost_per_order
    ) > 0 AS is_positive_variable_cm,
    CASE
        WHEN o.gmv < 300 THEN '1_<300'
        WHEN o.gmv < 500 THEN '2_300-499'
        WHEN o.gmv < 700 THEN '3_500-699'
        WHEN o.gmv < 1000 THEN '4_700-999'
        ELSE '5_1000+'
    END AS basket_segment,
    (o.delivered_minutes <= o.promised_minutes) AS is_on_time_actual,
    (o.delivered_minutes <= 10) AS is_on_time_10m,
    (o.delivered_minutes <= 12) AS is_on_time_12m,
    (o.delivered_minutes <= 15) AS is_on_time_15m
FROM v_delivered_orders AS o
CROSS JOIN cost_parameters AS p
WHERE o.order_date_ist BETWEEN '2026-09-28' AND '2026-11-22';

-- Complete 16 stores x 56 nights = 896 store-night ledger (includes 0-order store-nights)
CREATE OR REPLACE VIEW v_store_night_ledger AS
WITH enabled_stores AS (
    SELECT store_id, city
    FROM stores
    WHERE night_enabled = TRUE
),
eligible_nights AS (
    SELECT DISTINCT order_date_ist
    FROM v_delivered_orders
    WHERE order_date_ist BETWEEN '2026-09-28' AND '2026-11-22'
),
spine AS (
    SELECT s.store_id, s.city, n.order_date_ist
    FROM enabled_stores AS s
    CROSS JOIN eligible_nights AS n
),
agg AS (
    SELECT
        store_id,
        order_date_ist,
        COUNT(*) AS night_delivered_orders,
        SUM(gmv) AS night_gmv,
        SUM(discount) AS night_discount,
        SUM(delivery_fee) AS night_delivery_fee,
        SUM(gross_margin_inr) AS night_gross_margin_inr,
        SUM(net_revenue_inr) AS night_net_revenue_inr,
        SUM(rider_cost_inr) AS night_rider_cost_inr,
        SUM(packaging_cost_inr) AS night_packaging_cost_inr,
        SUM(variable_cm_inr) AS night_variable_cm_inr,
        SUM(CASE WHEN is_positive_variable_cm THEN 1 ELSE 0 END) AS positive_cm_orders
    FROM v_order_financials
    WHERE is_night_order = TRUE
    GROUP BY store_id, order_date_ist
)
SELECT
    sp.store_id,
    sp.city,
    sp.order_date_ist,
    COALESCE(a.night_delivered_orders, 0) AS night_delivered_orders,
    COALESCE(a.night_gmv, 0.0) AS night_gmv,
    COALESCE(a.night_discount, 0.0) AS night_discount,
    COALESCE(a.night_delivery_fee, 0.0) AS night_delivery_fee,
    COALESCE(a.night_gross_margin_inr, 0.0) AS night_gross_margin_inr,
    COALESCE(a.night_net_revenue_inr, 0.0) AS night_net_revenue_inr,
    COALESCE(a.night_rider_cost_inr, 0.0) AS night_rider_cost_inr,
    COALESCE(a.night_packaging_cost_inr, 0.0) AS night_packaging_cost_inr,
    COALESCE(a.night_variable_cm_inr, 0.0) AS night_variable_cm_inr,
    COALESCE(a.positive_cm_orders, 0) AS positive_cm_orders,
    p.night_store_cost_per_store_per_night_inr AS fixed_store_night_cost_inr,
    (COALESCE(a.night_variable_cm_inr, 0.0) - p.night_store_cost_per_store_per_night_inr) AS allocated_cm_inr
FROM spine AS sp
CROSS JOIN cost_parameters AS p
LEFT JOIN agg AS a
    ON sp.store_id = a.store_id AND sp.order_date_ist = a.order_date_ist;

-- Canonical Q6 summary (night vs day since launch)
CREATE OR REPLACE VIEW v_q6_canonical AS
WITH fixed_total AS (
    SELECT SUM(fixed_store_night_cost_inr) AS total_fixed_night_cost
    FROM v_store_night_ledger
)
SELECT
    f.segment,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(f.gmv), 2) AS total_gmv_inr,
    ROUND(SUM(f.discount), 2) AS total_discount_inr,
    ROUND(SUM(f.delivery_fee), 2) AS total_delivery_fee_inr,
    ROUND(SUM(f.net_revenue_inr), 2) AS total_net_revenue_inr,
    ROUND(SUM(f.rider_cost_inr), 2) AS total_rider_cost_inr,
    ROUND(SUM(f.packaging_cost_inr), 2) AS total_packaging_cost_inr,
    ROUND(SUM(f.variable_cm_inr), 2) AS total_variable_cm_inr,
    ROUND(CASE WHEN f.segment = 'night' THEN MAX(ft.total_fixed_night_cost) ELSE 0.0 END, 2) AS allocated_fixed_cost_inr,
    ROUND(
        SUM(f.variable_cm_inr) - CASE WHEN f.segment = 'night' THEN MAX(ft.total_fixed_night_cost) ELSE 0.0 END,
        2
    ) AS total_allocated_cm_inr,
    ROUND(AVG(f.variable_cm_inr), 2) AS variable_cm_per_order,
    ROUND(
        (SUM(f.variable_cm_inr) - CASE WHEN f.segment = 'night' THEN MAX(ft.total_fixed_night_cost) ELSE 0.0 END) / COUNT(*),
        2
    ) AS allocated_cm_per_order
FROM v_order_financials AS f
CROSS JOIN fixed_total AS ft
GROUP BY f.segment
ORDER BY f.segment DESC;

-- Canonical Q7 summary (city night unit economics & break-even)
CREATE OR REPLACE VIEW v_q7_canonical AS
SELECT
    city,
    COUNT(DISTINCT store_id) AS enabled_stores,
    COUNT(*) AS store_nights,
    SUM(night_delivered_orders) AS night_delivered_orders,
    ROUND(1.0 * SUM(night_delivered_orders) / COUNT(*), 2) AS orders_per_store_night,
    ROUND(SUM(night_gmv) / NULLIF(SUM(night_delivered_orders), 0), 2) AS aov_gmv,
    ROUND(SUM(night_discount) / NULLIF(SUM(night_delivered_orders), 0), 2) AS avg_discount,
    ROUND(SUM(night_delivery_fee) / NULLIF(SUM(night_delivered_orders), 0), 2) AS avg_delivery_fee,
    ROUND(SUM(night_variable_cm_inr), 2) AS total_variable_cm_inr,
    ROUND(SUM(fixed_store_night_cost_inr), 2) AS total_fixed_cost_inr,
    ROUND(SUM(allocated_cm_inr), 2) AS total_allocated_cm_inr,
    ROUND(SUM(night_variable_cm_inr) / NULLIF(SUM(night_delivered_orders), 0), 2) AS variable_cm_per_order,
    ROUND(SUM(allocated_cm_inr) / NULLIF(SUM(night_delivered_orders), 0), 2) AS allocated_cm_per_order,
    ROUND(
        2300.0 / NULLIF(SUM(night_variable_cm_inr) / NULLIF(SUM(night_delivered_orders), 0), 0),
        2
    ) AS breakeven_orders_per_store_night,
    ROUND(
        (2300.0 / NULLIF(SUM(night_variable_cm_inr) / NULLIF(SUM(night_delivered_orders), 0), 0))
        - (1.0 * SUM(night_delivered_orders) / COUNT(*)),
        2
    ) AS extra_orders_needed_per_store_night,
    ROUND(100.0 * SUM(positive_cm_orders) / NULLIF(SUM(night_delivered_orders), 0), 2) AS pct_positive_variable_cm_orders
FROM v_store_night_ledger
GROUP BY city
ORDER BY allocated_cm_per_order ASC;

-- Store-level night economics & break-even targets (16 night-enabled stores)
CREATE OR REPLACE VIEW v_store_night_economics AS
SELECT
    store_id,
    city,
    COUNT(*) AS store_nights,
    SUM(CASE WHEN night_delivered_orders = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights,
    SUM(night_delivered_orders) AS night_delivered_orders,
    ROUND(1.0 * SUM(night_delivered_orders) / COUNT(*), 2) AS orders_per_store_night,
    ROUND(SUM(night_gmv) / NULLIF(SUM(night_delivered_orders), 0), 2) AS aov_gmv,
    ROUND(SUM(night_discount) / NULLIF(SUM(night_delivered_orders), 0), 2) AS avg_discount,
    ROUND(SUM(night_delivery_fee) / NULLIF(SUM(night_delivered_orders), 0), 2) AS avg_delivery_fee,
    ROUND(SUM(night_variable_cm_inr), 2) AS total_variable_cm_inr,
    ROUND(SUM(fixed_store_night_cost_inr), 2) AS total_fixed_cost_inr,
    ROUND(SUM(allocated_cm_inr), 2) AS total_allocated_cm_inr,
    ROUND(SUM(night_variable_cm_inr) / NULLIF(SUM(night_delivered_orders), 0), 2) AS variable_cm_per_order,
    ROUND(SUM(allocated_cm_inr) / NULLIF(SUM(night_delivered_orders), 0), 2) AS allocated_cm_per_order,
    ROUND(
        2300.0 / NULLIF(SUM(night_variable_cm_inr) / NULLIF(SUM(night_delivered_orders), 0), 0),
        2
    ) AS breakeven_orders_per_store_night,
    ROUND(
        (2300.0 / NULLIF(SUM(night_variable_cm_inr) / NULLIF(SUM(night_delivered_orders), 0), 0))
        - (1.0 * SUM(night_delivered_orders) / COUNT(*)),
        2
    ) AS extra_orders_needed_per_store_night,
    ROUND(100.0 * SUM(positive_cm_orders) / NULLIF(SUM(night_delivered_orders), 0), 2) AS pct_positive_variable_cm_orders
FROM v_store_night_ledger
GROUP BY store_id, city
ORDER BY total_allocated_cm_inr ASC;

-- Hourly economics (0-23 IST delivered orders since launch)
-- Fixed night-store cost allocated proportionally to night orders for display only.
CREATE OR REPLACE VIEW v_hourly_economics AS
WITH night_meta AS (
    SELECT
        SUM(night_delivered_orders) AS total_night_orders,
        SUM(fixed_store_night_cost_inr) AS total_fixed_cost
    FROM v_store_night_ledger
)
SELECT
    f.order_hour_ist,
    MAX(f.segment) AS segment,
    MAX(f.hour_band_ist) AS hour_band_ist,
    COUNT(*) AS delivered_orders,
    ROUND(AVG(f.gmv), 2) AS aov_gmv,
    ROUND(AVG(f.discount), 2) AS avg_discount,
    ROUND(AVG(f.delivery_fee), 2) AS avg_delivery_fee,
    ROUND(AVG(f.rider_cost_inr), 2) AS avg_rider_cost,
    ROUND(AVG(f.variable_cm_inr), 2) AS variable_cm_per_order,
    ROUND(SUM(f.variable_cm_inr), 2) AS total_variable_cm_inr,
    ROUND(
        CASE
            WHEN MAX(f.is_night_order) THEN MAX(nm.total_fixed_cost) * (COUNT(*) * 1.0 / MAX(nm.total_night_orders))
            ELSE 0.0
        END,
        2
    ) AS allocated_fixed_cost_inr,
    ROUND(
        CASE
            WHEN MAX(f.is_night_order) THEN
                (SUM(f.variable_cm_inr) - MAX(nm.total_fixed_cost) * (COUNT(*) * 1.0 / MAX(nm.total_night_orders))) / COUNT(*)
            ELSE AVG(f.variable_cm_inr)
        END,
        2
    ) AS allocated_cm_per_order,
    ROUND(100.0 * AVG(CASE WHEN f.is_positive_variable_cm THEN 1.0 ELSE 0.0 END), 2) AS pct_positive_variable_cm
FROM v_order_financials AS f
CROSS JOIN night_meta AS nm
GROUP BY f.order_hour_ist
ORDER BY f.order_hour_ist;

-- Weekly economics (exact 8 launch weeks: 2026-09-28..2026-11-22)
CREATE OR REPLACE VIEW v_weekly_economics AS
WITH weekly_fixed AS (
    SELECT
        DATE_TRUNC('week', CAST(order_date_ist AS DATE))::DATE::VARCHAR AS week_start_ist,
        COUNT(*) AS store_nights,
        SUM(fixed_store_night_cost_inr) AS fixed_cost_inr
    FROM v_store_night_ledger
    GROUP BY 1
)
SELECT
    f.order_week_start_ist,
    f.order_iso_week,
    f.segment,
    COUNT(*) AS delivered_orders,
    ROUND(AVG(f.gmv), 2) AS aov_gmv,
    ROUND(AVG(f.discount), 2) AS avg_discount,
    ROUND(AVG(f.delivery_fee), 2) AS avg_delivery_fee,
    ROUND(SUM(f.variable_cm_inr), 2) AS total_variable_cm_inr,
    ROUND(CASE WHEN f.segment = 'night' THEN MAX(wf.fixed_cost_inr) ELSE 0.0 END, 2) AS fixed_cost_inr,
    ROUND(
        SUM(f.variable_cm_inr) - CASE WHEN f.segment = 'night' THEN MAX(wf.fixed_cost_inr) ELSE 0.0 END,
        2
    ) AS total_allocated_cm_inr,
    ROUND(AVG(f.variable_cm_inr), 2) AS variable_cm_per_order,
    ROUND(
        (SUM(f.variable_cm_inr) - CASE WHEN f.segment = 'night' THEN MAX(wf.fixed_cost_inr) ELSE 0.0 END) / COUNT(*),
        2
    ) AS allocated_cm_per_order,
    ROUND(100.0 * AVG(CASE WHEN f.is_positive_variable_cm THEN 1.0 ELSE 0.0 END), 2) AS pct_positive_variable_cm
FROM v_order_financials AS f
LEFT JOIN weekly_fixed AS wf ON f.order_week_start_ist = wf.week_start_ist
GROUP BY f.order_week_start_ist, f.order_iso_week, f.segment
ORDER BY f.order_week_start_ist, f.segment DESC;
