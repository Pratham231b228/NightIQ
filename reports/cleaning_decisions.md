# NightIQ — Data Cleaning Decisions & Audit Log (Day 1, Session 3)

**Dataset:** `zippto_night_owl_v1` (raw archive preserved untouched in `data/raw/`, SHA-256 checksums recorded in [raw_file_checksums.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/reports/raw_file_checksums.csv))  
**Pipeline:** [data_cleaning.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/src/nightiq/data_cleaning.py) & [data_validation.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/src/nightiq/data_validation.py)  
**Executed Notebook:** [02_data_cleaning.ipynb](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/notebooks/02_data_cleaning.ipynb)  
**Tests:** [test_data_quality.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/tests/test_data_quality.py) — **9/9 passed**

---

## 1. Orders Row Reconciliation

| Stage | Issue ID | Rows Before | Rows Affected | Rows Removed | Rows After |
|---|---|---:|---:|---:|---:|
| `01_raw_ingest` | `RAW` | 340,249 | 340,249 | 0 | 340,249 |
| `02_standardize_city` | `DQ02` | 340,249 | 102,359 | 0 | 340,249 |
| `03_normalize_timestamps` | `DQ03` | 340,249 | 102,224 | 0 | 340,249 |
| `04_type_casting_and_nulls` | `DQ06` | 340,249 | 282,509 | 0 | 340,249 |
| `05_deduplicate_orders` | `DQ01` | 340,249 | 7,404 | **3,702** | **336,547** |
| `06_remove_test_orders` | `DQ05` | 336,547 | 900 | **900** | **335,647** |
| `07_preserve_refunds_and_flags` | `DQ04` | 335,647 | 10,005 | 0 | 335,647 |
| `08_derive_ist_time_features` | `TIME` | 335,647 | 335,647 | 0 | 335,647 |
| `11_validate_foreign_keys` | `DQ07` | 335,647 | 0 | 0 | 335,647 |

*(Full table including dimension/reference tables is in [data_quality_audit.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/reports/data_quality_audit.csv).)*

Clean status breakdown (sum = **335,647**):
- `DELIVERED`: **316,981**
- `REFUNDED`: **10,005** (all negative `gmv`, preserved)
- `CANCELLED`: **8,661**

---

## 2. Key Decisions & Evidence

### DQ02 — City Standardization (102,359 rows affected, 0 removed)
- Stripped whitespace, lowercased, and mapped all 13 raw variants in `orders.city` (`'bengaluru '` and `'hyderabad '` had trailing spaces; aliases `'Bangalore'`, `'BLR'`, `'Bombay'`, `'Gurgaon'`, `'Hyd'`) to canonical `Bengaluru`, `Mumbai`, `Gurugram`, and `Hyderabad`.
- Preserved original values in `city_raw`.
- Cross-table validation confirmed **0 mismatches** between `orders.city`, `customers.city`, `stores.city`, and `riders.city`.

### DQ03 — Mixed UTC & IST Timestamps (102,224 rows converted from UTC, 0 removed)
- `legacy_pos` (102,224 raw rows): explicit ISO-8601 UTC (`Z`) converted to `Asia/Kolkata` (`created_at_ist`) and retained as `created_at_utc`.
- `app` (238,025 raw rows): naive strings localized directly to `Asia/Kolkata` (`created_at_ist`) and converted to `created_at_utc`.
- Original strings preserved in `created_at_raw`. Zero `NaT`, and UTC/IST instant equality passes on every row.

### DQ01 — Deduplication After Normalization (7,404 rows affected, 3,702 removed)
- Normalized `city` and `created_at` **before** deduplicating.
- Every duplicated `order_id` appeared in a pair of size 2 (**3,702 pairs**).
  - Exact raw full-row duplicate extra rows: **1,133**.
  - Cross-format/cross-spelling duplicate pairs: **2,569** (1,794 differed in `city_raw`; 1,547 differed in `created_at_raw` and `source_system`).
- Verified **0 disagreements** across all 13 substantive columns (`customer_id`, `store_id`, `rider_id`, `city`, `created_at_utc`, `status`, `gmv`, `discount`, `delivery_fee`, `promo_code`, `promised_minutes`, `delivered_minutes`, `is_test`).
- Deterministic keep rule: prefer `source_system == "app"`, tie-break by ascending `source_row_num`. Kept `app` in **3,392** pairs and `legacy_pos` in **310** pairs.

### DQ05 — Verified QA Test Order Removal (900 removed after deduplication)
- Removed all 900 unique `is_test == True` orders **after** deduplication (raw had 917 rows = 900 unique + 17 duplicate rows).
- Verified every removed order had `customer_id == "C_TEST_QA"`, `order_id` starting with `"T"`, and `gmv == 1.0`, and zero `is_test == False` orders used `C_TEST_QA`.

### DQ04 — Refund Preservation (10,005 rows preserved, 0 removed)
- Preserved all 10,005 negative-`gmv` `REFUNDED` transactions without fabricating original-order links.
- Added mutually exclusive, exhaustive boolean indicators: `is_delivered`, `is_refunded`, `is_cancelled`.
- Every `REFUNDED` row has `gmv < 0`, `delivery_fee == 0.0`, `discount == 0.0`, `promo_code == <NA>`, and `delivered_minutes == <NA>`.

### DQ06 — Structural Null Semantics (282,509 rows contain ≥1 structural null, 0 removed)
- Preserved `promo_code` as `<NA>` whenever `discount == 0.0` (exact 1:1 match).
- Preserved `delivered_minutes` as `<NA>` whenever `status != "DELIVERED"` (exact 1:1 match).
- Did **not** zero-fill either column.

### DQ07 & DQ08 — Foreign Keys & Experiment Retention
- Post-cleaning orphans: `customer_id = 0`, `store_id = 0`, `rider_id = 0`, `experiment_assignment.customer_id = 0`.
- Retained all **42,000** assigned customers (`free_delivery = 21,098`, `control = 20,902`, `assigned_at = 2026-09-28`), including **1,598** customers with 0 clean orders.

### Derived IST Time Features (`TIME`)
- Created `order_date_ist`, `order_hour_ist`, `hour_band_ist` (`night_00_03`, `early_04_05`, `day_06_21`, `late_22_23` aligned to `cost_rider_by_hour.csv`), `is_night_order` (`00:00–03:59 IST`), `order_week_start_ist`, and `order_iso_week`.

---

## 3. Notable Findings & Boundary Observations (No Rows Dropped)

1. **Partial boundary days:**
   - First date `2026-08-03`: **2,601 orders** (starts at hour **06:00 IST**, 0 night orders).
   - Last date `2026-11-23`: **36 orders** (ends at hour **05:03 IST**, 30 night orders).
   - Median daily volume across 113 dates: **2,810 orders/day**.
2. **Night volume regime shift & `night_enabled` anomaly:**
   - Early dates (`2026-08-04` to `2026-08-06`) show only **26–30** night orders/day vs **546–549** on `2026-11-21` to `2026-11-22`.
   - **1,251** orders in `00:00–03:59 IST` belong to `night_enabled == False` stores (must be investigated on Day 2 before spreading fixed night-store costs).
3. **`early_04_05` delivery fee pattern:**
   - All **899** orders in `04:00–05:59 IST` carry `delivery_fee == 0.0`.
   - `night_00_03` carries only `0.0` (19,397) or `25.0` (14,145); `day_06_21` and `late_22_23` carry only `0.0` or `15.0`.
4. **Promo codes:**
   - `NIGHT15` (5,568 clean orders) occurs exclusively during `00:00–03:59 IST`; `SAVE15` (53,004 clean orders) occurs exclusively outside `00:00–03:59 IST`.
5. **Pre/Post experiment date (`2026-09-28`):**
   - Pre-`2026-09-28`: **151,274** orders | On/after `2026-09-28`: **184,373** orders.

---

## 4. Unresolved Business Definitions (Confirm Before Day 2 P&L)

1. **Official 12 business questions & problem statement** are not bundled in `zippto_night_owl_v1.zip` — need them from the competition portal.
2. **Exact night-store launch date** (per `cost_sheet.json`, the ₹2,300/store/night cost applies *"since launch"* — must identify the launch date from daily store-night order ramps or official brief).
3. **Treatment of `CANCELLED` and `REFUNDED` orders in unit economics** (e.g., whether packaging/rider costs apply to cancelled/refunded orders, and how negative `gmv` enters gross margin).
4. **Interpretation of the 1,251 night orders on `night_enabled == False` stores** and the 899 `early_04_05` zero-fee orders.
5. **Whether partial boundary days (`2026-08-03`, `2026-11-23`)** should be excluded from daily averages or night-store fixed-cost denominators.
