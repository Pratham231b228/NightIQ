# NightIQ — Data Dictionary

> Verified against cleaned DuckDB schema (`data/processed/nightiq.duckdb`, session timezone `Asia/Kolkata`).
> Full column type export: [database_schema.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/reports/database_schema.csv) | ER diagram & views: [database_schema.md](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/reports/database_schema.md).

## 1. Base Tables

### `orders` (335,647 rows; PK: `order_id`)
| Column | DuckDB Type | Meaning | Unit | Key Type | Missing Values | Cleaning / Derivation Rule |
|---|---|---|---|---|---|---|
| `source_row_num` | `BIGINT` | 1-based data row index in raw `orders.csv` | row # | Lineage | Not allowed | Preserved during ingest |
| `order_id` | `VARCHAR` | Unique transaction identifier (`O*`; QA `T*` removed) | ID | PK | Not allowed | Stripped; deduplicated (3,702 pairs -> 1 each) |
| `customer_id` | `VARCHAR` | Customer reference (`C_TEST_QA` removed with test rows) | ID | FK (`customers`) | Not allowed | Stripped; 0 orphans post-cleaning |
| `store_id` | `VARCHAR` | Fulfilling dark store identifier | ID | FK (`stores`) | Not allowed | Stripped; 0 orphans |
| `rider_id` | `VARCHAR` | Assigned delivery rider identifier | ID | FK (`riders`) | Not allowed | Stripped; 0 orphans |
| `city` | `VARCHAR` | Canonical city (`Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`) | text | Attribute | Not allowed | Mapped from 13 raw variants; 0 mismatches across tables |
| `city_raw` | `VARCHAR` | Original raw city string from `orders.csv` | text | Lineage | Not allowed | Preserved untouched |
| `source_system` | `VARCHAR` | Originating system (`app`, `legacy_pos`) | text | Attribute | Not allowed | Deduplication prefers `app` when equivalent |
| `created_at_raw` | `VARCHAR` | Original raw timestamp string | text | Lineage | Not allowed | Preserved untouched |
| `created_at_utc` | `TIMESTAMPTZ` | Order/event timestamp in UTC | timestamp | Derived | Not allowed | `legacy_pos` parsed as UTC; `app` converted IST -> UTC |
| `created_at_ist` | `TIMESTAMPTZ` | Order/event timestamp in `Asia/Kolkata` (IST) | timestamp | Derived | Not allowed | `legacy_pos` converted UTC -> IST; `app` localized to IST |
| `order_date_ist` | `VARCHAR` | IST calendar date (`YYYY-MM-DD`) | date | Derived | Not allowed | Derived from `created_at_ist` |
| `order_hour_ist` | `TINYINT` | IST hour of day (`0–23`) | hour | Derived / FK (`cost_rider_by_hour`) | Not allowed | Derived from `created_at_ist` |
| `hour_band_ist` | `VARCHAR` | Cost-sheet hour band (`night_00_03`, `early_04_05`, `day_06_21`, `late_22_23`) | text | Derived | Not allowed | Aligned to `cost_rider_by_hour.csv` rate tiers |
| `is_night_order` | `BOOLEAN` | Whether timestamp falls in `00:00–03:59 IST` | bool | Derived | Not allowed | `order_hour_ist BETWEEN 0 AND 3` |
| `order_week_start_ist` | `VARCHAR` | ISO Monday start of week (IST) | date | Derived | Not allowed | Derived from `created_at_ist` |
| `order_iso_week` | `VARCHAR` | ISO year-week (`YYYY-Www`, IST) | text | Derived | Not allowed | Derived from `created_at_ist` |
| `status` | `VARCHAR` | Transaction status (`DELIVERED`, `REFUNDED`, `CANCELLED`) | text | Attribute | Not allowed | Uppercased & validated |
| `is_delivered` | `BOOLEAN` | Indicator for `status == 'DELIVERED'` | bool | Derived | Not allowed | Mutually exclusive with refund/cancel |
| `is_refunded` | `BOOLEAN` | Indicator for `status == 'REFUNDED'` | bool | Derived | Not allowed | 1:1 match with `gmv < 0` (10,005 rows) |
| `is_cancelled` | `BOOLEAN` | Indicator for `status == 'CANCELLED'` | bool | Derived | Not allowed | 8,661 rows |
| `gmv` | `DOUBLE` | Gross merchandise value (negative for `REFUNDED`) | INR | Measure | Not allowed | Cast to float; all 10,005 negative refunds preserved |
| `discount` | `DOUBLE` | Promotional discount applied | INR | Measure | Not allowed | Cast to float (`>= 0`) |
| `delivery_fee` | `DOUBLE` | Delivery fee charged (`0`, `15`, or `25`) | INR | Measure | Not allowed | Cast to float (`>= 0`) |
| `promo_code` | `VARCHAR` | Promo code (`SAVE15`, `NIGHT15`, or NULL) | text | Attribute | Allowed (structural) | Blank preserved as NULL; 1:1 with `discount == 0` |
| `promised_minutes` | `BIGINT` | Promised delivery SLA (`10` or `15`) | minutes | Measure | Not allowed | Cast to integer (`> 0`) |
| `delivered_minutes` | `DOUBLE` | Actual delivery duration | minutes | Measure | Allowed (structural) | Blank preserved as NULL for `REFUNDED`/`CANCELLED` |
| `is_test` | `BOOLEAN` | QA test flag (`FALSE` for all retained rows) | bool | Attribute | Not allowed | All 900 unique `TRUE` rows removed post-dedup |

### `customers` (42,000 rows; PK: `customer_id`)
| Column | DuckDB Type | Meaning | Unit | Key Type | Missing Values | Cleaning Rule |
|---|---|---|---|---|---|---|
| `source_row_num` | `BIGINT` | 1-based row index in raw `customers.csv` | row # | Lineage | Not allowed | Preserved |
| `customer_id` | `VARCHAR` | Unique customer identifier | ID | PK | Not allowed | Stripped & verified unique |
| `city` | `VARCHAR` | Canonical customer city | text | Attribute | Not allowed | Validated against 4 canonical cities |
| `city_raw` | `VARCHAR` | Raw city value | text | Lineage | Not allowed | Preserved |
| `signup_date` | `TIMESTAMP_NS` | Customer signup date (`2025-06-30` to `2026-08-03`) | date | Attribute | Not allowed | Parsed `%Y-%m-%d` |

### `experiment_assignment` (42,000 rows; PK: `customer_id`)
| Column | DuckDB Type | Meaning | Unit | Key Type | Missing Values | Cleaning Rule |
|---|---|---|---|---|---|---|
| `source_row_num` | `BIGINT` | 1-based row index in raw CSV | row # | Lineage | Not allowed | Preserved |
| `customer_id` | `VARCHAR` | Assigned customer (retains 1,598 non-buyers) | ID | PK / FK (`customers`) | Not allowed | Verified unique, 0 orphans |
| `experiment_group` | `VARCHAR` | Randomized arm (`control`, `free_delivery`) | text | Attribute | Not allowed | Lowercased & validated |
| `assigned_at` | `TIMESTAMP_NS` | Assignment date (`2026-09-28` for all rows) | date | Attribute | Not allowed | Parsed `%Y-%m-%d` |

### `stores` (28 rows; PK: `store_id`)
| Column | DuckDB Type | Meaning | Unit | Key Type | Missing Values | Cleaning Rule |
|---|---|---|---|---|---|---|
| `source_row_num` | `BIGINT` | 1-based row index in raw CSV | row # | Lineage | Not allowed | Preserved |
| `store_id` | `VARCHAR` | Unique dark store ID | ID | PK | Not allowed | Verified unique |
| `city` | `VARCHAR` | Canonical store city | text | Attribute | Not allowed | Validated |
| `city_raw` | `VARCHAR` | Raw city value | text | Lineage | Not allowed | Preserved |
| `night_enabled` | `BOOLEAN` | Whether store supports `00:00–04:00 IST` ops (16 `TRUE`, 12 `FALSE`) | bool | Attribute | Not allowed | Parsed boolean |

### `riders` (240 rows; PK: `rider_id`)
| Column | DuckDB Type | Meaning | Unit | Key Type | Missing Values | Cleaning Rule |
|---|---|---|---|---|---|---|
| `source_row_num` | `BIGINT` | 1-based row index in raw CSV | row # | Lineage | Not allowed | Preserved |
| `rider_id` | `VARCHAR` | Unique rider ID (60 per city) | ID | PK | Not allowed | Verified unique |
| `city` | `VARCHAR` | Canonical rider city | text | Attribute | Not allowed | Validated |
| `city_raw` | `VARCHAR` | Raw city value | text | Lineage | Not allowed | Preserved |

### `cost_rider_by_hour` (24 rows; PK: `hour`)
| Column | DuckDB Type | Meaning | Unit | Key Type | Missing Values | Cleaning Rule |
|---|---|---|---|---|---|---|
| `source_row_num` | `BIGINT` | 1-based row index in raw CSV | row # | Lineage | Not allowed | Preserved |
| `hour` | `BIGINT` | IST hour (`0–23`) | hour | PK | Not allowed | Verified complete 0–23 |
| `hour_band_ist` | `VARCHAR` | Rate tier band | text | Derived | Not allowed | Mapped cleanly |
| `rider_cost_per_order` | `DOUBLE` | Rider cost per order (`58.0` for `0–3`, `42.0` for `4–5, 22–23`, `34.0` for `6–21`) | INR/order | Parameter | Not allowed | Cast to float |

### `cost_parameters` (1 row, from `cost_sheet.json`)
| Column | DuckDB Type | Meaning | Unit |
|---|---|---|---|
| `gross_margin_on_goods` | `DOUBLE` | `0.22` (22% gross margin on `GMV - discount`) | ratio |
| `packaging_cost_per_order` | `DOUBLE` | `7.0` | INR/order |
| `night_store_cost_per_store_per_night_inr` | `DOUBLE` | `2300.0` (fixed cost per night-enabled store per night since launch) | INR/store/night |
| `notes` | `VARCHAR` | Official revenue & cost note from `cost_sheet.json` | text |

---

## 2. Analytical Views
- `v_orders_enriched` (335,647 rows, 1 per `order_id`)
- `v_delivered_orders` (`is_delivered = TRUE`, 316,981 rows)
- `v_refund_transactions` (`is_refunded = TRUE`, 10,005 rows)
- `v_cancelled_orders` (`is_cancelled = TRUE`, 8,661 rows)
- `v_night_orders` (`is_night_order = TRUE`, 33,542 rows)
- `v_day_orders` (`is_night_order = FALSE`, 302,105 rows)
- `v_experiment_customers` (42,000 rows, retaining all 1,598 non-buyers)

---

## 3. Unresolved Business Definitions (Confirm Before Day 2 P&L)
1. **Official 12 business questions & problem statement** — not present in `zippto_night_owl_v1.zip`.
2. **Refund & cancellation cost treatment** — whether `packaging_cost_per_order` (`₹7`) and `rider_cost_per_order` (`₹34/42/58`) apply to `CANCELLED` and/or `REFUNDED` rows, and how negative `REFUNDED` `gmv` enters gross margin (`0.22 * gmv`).
3. **Refund timestamp attribution** — `REFUNDED` timestamps spill across `00:00–05:59 IST`, pre-launch dates, `night_enabled=FALSE` stores, and `2026-11-23`. Confirm whether night P&L uses `order_date_ist` / `is_night_order` directly or excludes non-delivery refund events from night fixed-cost denominators.
4. **Night-store fixed-cost schedule** — confirm `2026-09-28` through `2026-11-22` (56 nights × 16 stores × ₹2,300 = ₹20,60,800) vs active store-nights or partial dates.
