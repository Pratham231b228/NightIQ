-- Reproducible customer-level RCT dataset (42,000 rows, LEFT JOIN from assignment table)
-- Fixed night-store costs (Rs 20,60,800) are intentionally kept SEPARATE from customer-level variable CM.
WITH pre_exp AS (
    SELECT
        customer_id,
        COUNT(*) AS pre_delivered_orders,
        SUM(gmv) AS pre_gmv,
        SUM(discount) AS pre_discount,
        SUM(0.22 * (gmv - discount) + delivery_fee - rider_cost_per_order - 7.0) AS pre_var_cm
    FROM v_delivered_orders
    WHERE order_date_ist < '2026-09-28'
    GROUP BY customer_id
),
post_exp AS (
    SELECT
        customer_id,
        SUM(CASE WHEN is_night_order THEN 1 ELSE 0 END) AS night_orders,
        SUM(CASE WHEN NOT is_night_order THEN 1 ELSE 0 END) AS day_orders,
        COUNT(*) AS total_orders,
        SUM(CASE WHEN is_night_order THEN gmv ELSE 0.0 END) AS night_gmv,
        SUM(CASE WHEN NOT is_night_order THEN gmv ELSE 0.0 END) AS day_gmv,
        SUM(gmv) AS total_gmv,
        SUM(CASE WHEN is_night_order THEN net_revenue_inr ELSE 0.0 END) AS night_net_rev,
        SUM(CASE WHEN NOT is_night_order THEN net_revenue_inr ELSE 0.0 END) AS day_net_rev,
        SUM(net_revenue_inr) AS total_net_rev,
        SUM(CASE WHEN is_night_order THEN variable_cm_inr ELSE 0.0 END) AS night_var_cm,
        SUM(CASE WHEN NOT is_night_order THEN variable_cm_inr ELSE 0.0 END) AS day_var_cm,
        SUM(variable_cm_inr) AS combined_var_cm,
        SUM(CASE WHEN is_night_order THEN discount ELSE 0.0 END) AS night_discount,
        SUM(CASE WHEN is_night_order THEN delivery_fee ELSE 0.0 END) AS night_delivery_fee
    FROM v_order_financials
    GROUP BY customer_id
),
post_refunds AS (
    SELECT
        customer_id,
        COUNT(*) AS refund_postings,
        SUM(CASE WHEN is_night_order THEN 1 ELSE 0 END) AS night_refund_postings,
        SUM(ABS(gmv)) AS refunded_gmv,
        SUM(CASE WHEN is_night_order THEN ABS(gmv) ELSE 0.0 END) AS night_refunded_gmv
    FROM v_refund_transactions
    WHERE order_date_ist >= '2026-09-28'
    GROUP BY customer_id
)
SELECT
    e.customer_id,
    e.experiment_group,
    e.assigned_at,
    c.city,
    c.signup_date,
    DATEDIFF('day', CAST(c.signup_date AS DATE), DATE '2026-09-28') AS tenure_days_at_launch,
    COALESCE(pre.pre_delivered_orders, 0) AS pre_delivered_orders,
    (COALESCE(pre.pre_delivered_orders, 0) > 0)::INT AS pre_converted,
    COALESCE(pre.pre_gmv, 0.0) AS pre_gmv,
    COALESCE(pre.pre_discount, 0.0) AS pre_discount,
    COALESCE(pre.pre_var_cm, 0.0) AS pre_var_cm,
    COALESCE(post.night_orders, 0) AS night_orders,
    COALESCE(post.day_orders, 0) AS day_orders,
    COALESCE(post.total_orders, 0) AS total_orders,
    (COALESCE(post.night_orders, 0) > 0)::INT AS night_converted,
    (COALESCE(post.day_orders, 0) > 0)::INT AS day_converted,
    (COALESCE(post.total_orders, 0) > 0)::INT AS total_converted,
    COALESCE(post.night_gmv, 0.0) AS night_gmv,
    COALESCE(post.day_gmv, 0.0) AS day_gmv,
    COALESCE(post.total_gmv, 0.0) AS total_gmv,
    COALESCE(post.night_net_rev, 0.0) AS night_net_rev,
    COALESCE(post.day_net_rev, 0.0) AS day_net_rev,
    COALESCE(post.total_net_rev, 0.0) AS total_net_rev,
    COALESCE(post.night_var_cm, 0.0) AS night_var_cm,
    COALESCE(post.day_var_cm, 0.0) AS day_var_cm,
    COALESCE(post.combined_var_cm, 0.0) AS combined_var_cm,
    COALESCE(post.night_discount, 0.0) AS night_discount,
    COALESCE(post.night_delivery_fee, 0.0) AS night_delivery_fee,
    COALESCE(rf.refund_postings, 0) AS refund_postings,
    COALESCE(rf.night_refund_postings, 0) AS night_refund_postings,
    COALESCE(rf.refunded_gmv, 0.0) AS refunded_gmv,
    COALESCE(rf.night_refunded_gmv, 0.0) AS night_refunded_gmv
FROM experiment_assignment AS e
LEFT JOIN customers AS c ON e.customer_id = c.customer_id
LEFT JOIN pre_exp AS pre ON e.customer_id = pre.customer_id
LEFT JOIN post_exp AS post ON e.customer_id = post.customer_id
LEFT JOIN post_refunds AS rf ON e.customer_id = rf.customer_id
ORDER BY e.customer_id;
