# NightIQ — Verified DuckDB Schema (`data/processed/nightiq.duckdb`)

Database session timezone: **`Asia/Kolkata`** (ICU extension loaded). Base tables are built from cleaned Parquet files + `cost_sheet.json`. Analytical views contain **no** unresolved contribution-margin assumptions.

## Entity Relationship Diagram

```mermaid
erDiagram
    customers ||--o{ orders : places
    stores ||--o{ orders : fulfills
    riders ||--o{ orders : delivers
    customers ||--|| experiment_assignment : assigned_to
    cost_rider_by_hour ||--o{ orders : priced_by_hour
    cost_parameters {
        DOUBLE gross_margin_on_goods
        DOUBLE packaging_cost_per_order
        DOUBLE night_store_cost_per_store_per_night_inr
        VARCHAR notes
    }
```

## Base Tables

| Table | Rows | Primary Key | Notes |
|---|---:|---|---|
| `orders` | 335,647 | `order_id` | Cleaned real transactions (deduped, QA test orders removed, refunds preserved) |
| `customers` | 42,000 | `customer_id` | All registered customers (1,598 with 0 clean orders) |
| `experiment_assignment` | 42,000 | `customer_id` | Complete randomized cohort (`control` / `free_delivery`, `assigned_at=2026-09-28`) |
| `stores` | 28 | `store_id` | 7 per city (4 `night_enabled=TRUE`, 3 `FALSE`) |
| `riders` | 240 | `rider_id` | 60 per city |
| `cost_rider_by_hour` | 24 | `hour` | IST hour 0–23 rider payout schedule |
| `cost_parameters` | 1 | — | Global parameters from `cost_sheet.json` |

## Analytical Views

| View | Grain / Filter | Purpose |
|---|---|---|
| `v_orders_enriched` | 335,647 (1 per `order_id`) | `orders` joined with `customers`, `stores`, `riders`, `experiment_assignment`, `cost_rider_by_hour` |
| `v_delivered_orders` | `is_delivered = TRUE` | Successfully delivered orders |
| `v_refund_transactions` | `is_refunded = TRUE` | Negative-GMV refund transactions |
| `v_cancelled_orders` | `is_cancelled = TRUE` | Cancelled transactions |
| `v_night_orders` | `is_night_order = TRUE` | Orders placed 00:00–03:59 IST |
| `v_day_orders` | `is_night_order = FALSE` | Orders placed outside 00:00–03:59 IST |
| `v_experiment_customers` | 42,000 (1 per `customer_id`) | All assigned users including non-buyers with order-count summaries |

## Full Column Catalog (Base Tables)

### `orders`
| Column | DuckDB Type | Nullable |
|---|---|---|
| `source_row_num` | `BIGINT` | `YES` |
| `order_id` | `VARCHAR` | `YES` |
| `customer_id` | `VARCHAR` | `YES` |
| `store_id` | `VARCHAR` | `YES` |
| `rider_id` | `VARCHAR` | `YES` |
| `city` | `VARCHAR` | `YES` |
| `city_raw` | `VARCHAR` | `YES` |
| `source_system` | `VARCHAR` | `YES` |
| `created_at_raw` | `VARCHAR` | `YES` |
| `created_at_utc` | `TIMESTAMPTZ_NS` | `YES` |
| `created_at_ist` | `TIMESTAMPTZ_NS` | `YES` |
| `order_date_ist` | `VARCHAR` | `YES` |
| `order_hour_ist` | `TINYINT` | `YES` |
| `hour_band_ist` | `VARCHAR` | `YES` |
| `is_night_order` | `BOOLEAN` | `YES` |
| `order_week_start_ist` | `VARCHAR` | `YES` |
| `order_iso_week` | `VARCHAR` | `YES` |
| `status` | `VARCHAR` | `YES` |
| `is_delivered` | `BOOLEAN` | `YES` |
| `is_refunded` | `BOOLEAN` | `YES` |
| `is_cancelled` | `BOOLEAN` | `YES` |
| `gmv` | `DOUBLE` | `YES` |
| `discount` | `DOUBLE` | `YES` |
| `delivery_fee` | `DOUBLE` | `YES` |
| `promo_code` | `VARCHAR` | `YES` |
| `promised_minutes` | `BIGINT` | `YES` |
| `delivered_minutes` | `DOUBLE` | `YES` |
| `is_test` | `BOOLEAN` | `YES` |

### `customers`
| Column | DuckDB Type | Nullable |
|---|---|---|
| `source_row_num` | `BIGINT` | `YES` |
| `customer_id` | `VARCHAR` | `YES` |
| `city` | `VARCHAR` | `YES` |
| `city_raw` | `VARCHAR` | `YES` |
| `signup_date` | `TIMESTAMP` | `YES` |

### `experiment_assignment`
| Column | DuckDB Type | Nullable |
|---|---|---|
| `source_row_num` | `BIGINT` | `YES` |
| `customer_id` | `VARCHAR` | `YES` |
| `experiment_group` | `VARCHAR` | `YES` |
| `assigned_at` | `TIMESTAMP` | `YES` |

### `stores`
| Column | DuckDB Type | Nullable |
|---|---|---|
| `source_row_num` | `BIGINT` | `YES` |
| `store_id` | `VARCHAR` | `YES` |
| `city` | `VARCHAR` | `YES` |
| `city_raw` | `VARCHAR` | `YES` |
| `night_enabled` | `BOOLEAN` | `YES` |

### `riders`
| Column | DuckDB Type | Nullable |
|---|---|---|
| `source_row_num` | `BIGINT` | `YES` |
| `rider_id` | `VARCHAR` | `YES` |
| `city` | `VARCHAR` | `YES` |
| `city_raw` | `VARCHAR` | `YES` |

### `cost_rider_by_hour`
| Column | DuckDB Type | Nullable |
|---|---|---|
| `source_row_num` | `BIGINT` | `YES` |
| `hour` | `BIGINT` | `YES` |
| `hour_band_ist` | `VARCHAR` | `YES` |
| `rider_cost_per_order` | `DOUBLE` | `YES` |

### `cost_parameters`
| Column | DuckDB Type | Nullable |
|---|---|---|
| `gross_margin_on_goods` | `DOUBLE` | `NO` |
| `packaging_cost_per_order` | `DOUBLE` | `NO` |
| `night_store_cost_per_store_per_night_inr` | `DOUBLE` | `NO` |
| `notes` | `VARCHAR` | `NO` |
