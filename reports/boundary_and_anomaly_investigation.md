# NightIQ — Boundary, Launch Date & Anomaly Investigation (Day 1, Session 4)

All records summarized here are **preserved** in `orders` — no rows were removed during Session 4.

## Discovery A — Night Volume Change Around `2026-09-28`

| period | distinct_dates | total_orders | night_orders | night_enabled_store_orders | night_disabled_store_orders | night15_orders | night_25_fee_orders | night_0_fee_orders |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| on_or_after_2026_09_28 | 57 | 184373 | 32081.0 | 31449.0 | 632.0 | 5568.0 | 14145.0 | 17936.0 |
| pre_2026_09_28 | 56 | 151274 | 1461.0 | 842.0 | 619.0 | 0.0 | 0.0 | 1461.0 |

### Daily Night Orders Window (`2026-09-24` to `2026-10-02`)

| order_date_ist | total_orders | night_orders | night_orders_enabled_stores | night_orders_disabled_stores | night15_orders | night_25_fee_orders | night_zero_fee_orders | active_enabled_night_stores |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-09-24 | 2771 | 22.0 | 9.0 | 13.0 | 0.0 | 0.0 | 22.0 | 8 |
| 2026-09-25 | 2718 | 27.0 | 21.0 | 6.0 | 0.0 | 0.0 | 27.0 | 13 |
| 2026-09-26 | 2810 | 28.0 | 18.0 | 10.0 | 0.0 | 0.0 | 28.0 | 12 |
| 2026-09-27 | 2737 | 23.0 | 14.0 | 9.0 | 0.0 | 0.0 | 23.0 | 9 |
| 2026-09-28 | 3278 | 636.0 | 622.0 | 14.0 | 109.0 | 274.0 | 362.0 | 16 |
| 2026-09-29 | 3402 | 595.0 | 584.0 | 11.0 | 102.0 | 217.0 | 378.0 | 16 |
| 2026-09-30 | 3464 | 684.0 | 674.0 | 10.0 | 116.0 | 281.0 | 403.0 | 16 |
| 2026-10-01 | 3364 | 608.0 | 599.0 | 9.0 | 118.0 | 253.0 | 355.0 | 16 |
| 2026-10-02 | 3226 | 578.0 | 566.0 | 12.0 | 98.0 | 214.0 | 364.0 | 16 |

*(Full 113-day series exported to `reports/night_launch_daily_series.csv`.)*

## Discovery B — Night Orders (`00:00–03:59 IST`) at `night_enabled = FALSE` Stores

### By Period (`< 2026-09-28` vs `>= 2026-09-28`)

| period | orders | dates | min_date | max_date |
| --- | --- | --- | --- | --- |
| on_or_after_2026_09_28 | 632 | 57 | 2026-09-28 | 2026-11-23 |
| pre_2026_09_28 | 619 | 55 | 2026-08-04 | 2026-09-27 |

### By City

| city | orders | distinct_stores | avg_delivered_gmv | avg_delivery_fee |
| --- | --- | --- | --- | --- |
| Bengaluru | 436 | 3 | nan | 0.0 |
| Mumbai | 377 | 3 | nan | 0.0 |
| Gurugram | 224 | 3 | nan | 0.0 |
| Hyderabad | 214 | 3 | nan | 0.0 |

### By Store & Status

| city | store_id | orders | delivered | refunded | cancelled |
| --- | --- | --- | --- | --- | --- |
| Bengaluru | SBEN04 | 153 | 0.0 | 153.0 | 0.0 |
| Bengaluru | SBEN05 | 151 | 0.0 | 151.0 | 0.0 |
| Mumbai | SMUM05 | 138 | 0.0 | 138.0 | 0.0 |
| Mumbai | SMUM06 | 135 | 0.0 | 135.0 | 0.0 |
| Bengaluru | SBEN06 | 132 | 0.0 | 132.0 | 0.0 |
| Mumbai | SMUM04 | 104 | 0.0 | 104.0 | 0.0 |
| Hyderabad | SHYD06 | 81 | 0.0 | 81.0 | 0.0 |
| Gurugram | SGUR06 | 76 | 0.0 | 76.0 | 0.0 |
| Gurugram | SGUR05 | 74 | 0.0 | 74.0 | 0.0 |
| Gurugram | SGUR04 | 74 | 0.0 | 74.0 | 0.0 |
| Hyderabad | SHYD05 | 67 | 0.0 | 67.0 | 0.0 |
| Hyderabad | SHYD04 | 66 | 0.0 | 66.0 | 0.0 |

### Night Orders Comparison: `store_night_enabled = TRUE` vs `FALSE`

| store_night_enabled | orders | delivered | refunded | cancelled | avg_delivered_gmv | avg_discount | avg_delivery_fee | avg_delivered_min | promised_15_orders | night15_orders | fee_25_orders | fee_0_orders |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| True | 32291 | 29343.0 | 1695.0 | 1253.0 | 475.08 | 10.32 | 10.95 | 12.51 | 30596.0 | 5568.0 | 14145.0 | 18146.0 |
| False | 1251 | 0.0 | 1251.0 | 0.0 | nan | 0.0 | 0.0 | nan | 0.0 | 0.0 | 0.0 | 1251.0 |

## Discovery C — Eligible Night Store-Nights (Conditional Reference)

| period | calendar_dates_with_night_orders | active_enabled_store_nights | orders |
| --- | --- | --- | --- |
| on_or_after_2026_09_28 | 57 | 905 | 31449 |
| pre_2026_09_28 | 55 | 533 | 842 |

> Note: **No final night-store fixed-cost allocation has been applied in DuckDB.** Verify the official night launch date and whether `2026-11-23` (partial boundary day ending 05:03 IST, containing 30 night orders) counts as a full night before finalizing `16 * N * 2300`.

## Early-Morning `early_04_05` (`04:00–05:59 IST`) Zero-Fee Orders

| order_hour_ist | store_night_enabled | promised_minutes | delivery_fee | orders | delivered | refunded | cancelled | with_promo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 4 | False | 10 | 0.0 | 244 | 0.0 | 244.0 | 0.0 | 0.0 |
| 4 | True | 10 | 0.0 | 311 | 0.0 | 311.0 | 0.0 | 0.0 |
| 5 | False | 10 | 0.0 | 156 | 0.0 | 156.0 | 0.0 | 0.0 |
| 5 | True | 10 | 0.0 | 188 | 0.0 | 188.0 | 0.0 | 0.0 |

### By Period

| period | orders | min_hour | max_hour | distinct_dates |
| --- | --- | --- | --- | --- |
| on_or_after_2026_09_28 | 455 | 4 | 5 | 57 |
| pre_2026_09_28 | 444 | 4 | 5 | 55 |

## Partial Dataset Boundary Days

| order_date_ist | orders | delivered | refunded | cancelled | night_orders | first_ts_ist | last_ts_ist |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-08-03 | 2601 | 2506.0 | 33.0 | 62.0 | 0.0 | 2026-08-03 06:00:31+05:30 | 2026-08-03 23:59:04+05:30 |
| 2026-08-04 | 2750 | 2575.0 | 95.0 | 80.0 | 30.0 | 2026-08-04 00:11:19+05:30 | 2026-08-04 23:59:22+05:30 |
| 2026-11-22 | 3294 | 3136.0 | 82.0 | 76.0 | 546.0 | 2026-11-22 00:00:23+05:30 | 2026-11-22 23:59:33+05:30 |
| 2026-11-23 | 36 | 0.0 | 36.0 | 0.0 | 30.0 | 2026-11-23 00:00:21+05:30 | 2026-11-23 05:03:47+05:30 |

### Last Day (`2026-11-23`) by Status & Hour (IST)

| status | order_hour_ist | orders |
| --- | --- | --- |
| REFUNDED | 0 | 7 |
| REFUNDED | 1 | 9 |
| REFUNDED | 2 | 9 |
| REFUNDED | 3 | 5 |
| REFUNDED | 4 | 5 |
| REFUNDED | 5 | 1 |

## Refund-Timestamp Spillover Evidence

### Pre-Launch (`< 2026-09-28`) Night Orders by Status

| status | orders |
| --- | --- |
| REFUNDED | 1461 |

### Launch Window (`2026-09-28` to `2026-11-22`) at `night_enabled = TRUE` Stores

| status | orders | distinct_dates | store_nights |
| --- | --- | --- | --- |
| DELIVERED | 29343 | 56 | 896 |
| CANCELLED | 1253 | 56 | 643 |
| REFUNDED | 836 | 56 | 522 |

### `DELIVERED` Orders by Period × Hour Band × `store_night_enabled`

| period | hour_band_ist | store_night_enabled | delivered_orders |
| --- | --- | --- | --- |
| launch_2026_09_28_to_11_22 | day_06_21 | False | 55303 |
| launch_2026_09_28_to_11_22 | day_06_21 | True | 74424 |
| launch_2026_09_28_to_11_22 | late_22_23 | False | 6305 |
| launch_2026_09_28_to_11_22 | late_22_23 | True | 8351 |
| launch_2026_09_28_to_11_22 | night_00_03 | True | 29343 |
| pre_2026_09_28 | day_06_21 | False | 55090 |
| pre_2026_09_28 | day_06_21 | True | 73648 |
| pre_2026_09_28 | late_22_23 | False | 6220 |
| pre_2026_09_28 | late_22_23 | True | 8297 |

### Key Interpretation

- **100%** of pre-`2026-09-28` night orders (**1,461/1,461**), **100%** of night orders at `night_enabled=FALSE` stores (**1,251/1,251**), **100%** of `early_04_05` zero-fee orders (**899/899**), and **100%** of `2026-11-23` orders (**36/36**) are `REFUNDED` transactions (`delivery_fee=0`, `discount=0`, `promised_minutes=10`, no `delivered_minutes`).
- All **29,343** `DELIVERED` and **1,253** `CANCELLED` night orders occur strictly within **`2026-09-28` to `2026-11-22`** (56 calendar nights) across all **16** `night_enabled=TRUE` stores (**896** exact delivered store-nights = `16 × 56`).
- This strongly indicates `2026-09-28` is the night-delivery launch date and that `REFUNDED` timestamps reflect refund posting times spilling past midnight rather than fresh orders placed during closed hours. **Rows are preserved** pending confirmation of official refund/cost accounting definitions before Day 2.
