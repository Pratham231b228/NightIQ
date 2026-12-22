# NightIQ — Official 4-Week Night Demand Forecast Report (Day 5, Session 1)

**Forecast Horizon:** **`2026-11-23` through `2026-12-20`** (28 exact days, 4 forecast weeks).  
**Training Window:** **`2026-09-28` through `2026-11-22`** (56 complete post-launch days; **29,343** strictly `DELIVERED` night orders in `00:00–03:59 IST`; all refund postings excluded).  
**Selected Model:** **`ridge_weekday_lag`** (lowest mean city WAPE across 7/14/28-day chronological rolling-origin backtests; bottom-up reconciled so `ALL = exact sum of 4 cities`).  
**Code, Notebook & Chart:** [forecasting.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/src/nightiq/forecasting.py) · [06_demand_forecasting.ipynb](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/notebooks/06_demand_forecasting.ipynb) · [night_demand_forecast_28d.html](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/reports/figures/night_demand_forecast_28d.html)  
**Tests:** [test_forecasting.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/tests/test_forecasting.py) — **53/53 total pytest suite passed in 2m13s**.

---

## 1. Official 28-Day Forecast Summary vs Break-Even (`2026-11-23` to `2026-12-20`)

| Market | 28-Day Forecast Orders | Avg Daily Orders | Enabled Stores | Forecast Orders / SN | Canonical Break-Even / SN | Gap vs BE / SN |
|---|---:|---:|---:|---:|---:|---:|
| **Bengaluru** | **4,915.17** | 175.54 | 4 | **43.89** | 46.57 | −2.68 |
| **Mumbai** | **4,427.66** | 158.13 | 4 | **39.53** | 47.91 | −8.38 |
| **Gurugram** | **2,587.89** | 92.42 | 4 | **23.11** | 48.23 | −25.12 |
| **Hyderabad** | **2,455.76** | 87.71 | 4 | **21.93** | 46.32 | −24.39 |
| **ALL (Reconciled)** | **14,386.48** | **513.80** | **16** | **32.11** | **47.22** | **−15.11** |

Weekly network totals (`forecast_weekly_summary.csv`):
- `F-W1` (`2026-11-23..29`): **3,575.61** orders (`510.80/day`, `31.92/SN`)
- `F-W2` (`2026-11-30..12-06`): **3,598.23** orders (`514.03/day`, `32.13/SN`)
- `F-W3` (`2026-12-07..12-13`): **3,605.24** orders (`515.03/day`, `32.19/SN`)
- `F-W4` (`2026-12-14..12-20`): **3,607.40** orders (`515.34/day`, `32.21/SN`)

**Business implication:** Under continuation of the observed blended policy, **all 4 cities remain below break-even** over the next 4 weeks. Demand hovers near the steady-state post-novelty run-rate (`~510–515/day` vs `524/day` 56-day mean inflated by W1–W2 novelty).

---

## 2. Rolling-Origin Backtest Comparison (`ALL` Network Reconciled)

| Horizon | Model | Folds | Obs | MAE | RMSE | WAPE (%) |
|---:|---|---:|---:|---:|---:|---:|
| **7d** | **`ridge_weekday_lag`** | 4 | 28 | **17.76** | 24.34 | **3.48%** |
| 7d | `ets_simple_level` | 4 | 28 | 17.97 | 25.09 | 3.52% |
| 7d | `seasonal_naive_7d` | 4 | 28 | 18.64 | 24.96 | 3.66% |
| 7d | `ets_additive_weekly` | 4 | 28 | 19.43 | 24.33 | 3.81% |
| **14d** | **`ridge_weekday_lag`** | 3 | 42 | **15.70** | **21.83** | **3.07%** |
| 14d | `ets_simple_level` | 3 | 42 | 16.81 | 22.94 | 3.29% |
| 14d | `ets_additive_weekly` | 3 | 42 | 17.93 | 23.00 | 3.51% |
| 14d | `seasonal_naive_7d` | 3 | 42 | 21.05 | 27.16 | 4.11% |
| **28d** | `seasonal_naive_7d` | 1 | 28 | **20.86** | **25.86** | **4.09%** |
| **28d** | **`ridge_weekday_lag`** | 1 | 28 | 21.23 | 27.33 | **4.16%** |
| 28d | `ets_additive_weekly` | 1 | 28 | 21.38 | 28.77 | 4.19% |
| 28d | `ets_simple_level` | 1 | 28 | 24.80 | 30.63 | 4.86% |

*(Full city-level metrics are in [forecast_model_comparison.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/reports/forecast_model_comparison.csv).)*

---

## 3. Prediction Intervals & Empirical Coverage Check (`forecast_interval_coverage.csv`)

Intervals use selected-model out-of-sample backtest residual SD (`±1.2816σ` for 80%, `±1.96σ` for 95%, clipped at `≥ 0`, `n = 98` residuals per series):

| Series | Residual SD (orders/day) | Empirical 80% Coverage | Empirical 95% Coverage |
|---|---:|---:|---:|
| Bengaluru | 12.90 | 80.6% | 88.8% |
| Gurugram | 8.23 | 69.4% | 91.8% |
| Hyderabad | 8.70 | 70.4% | 95.9% |
| Mumbai | 14.68 | 83.7% | 90.8% |
| **ALL** | **20.76** | **79.6%** | **90.8%** |

---

## 4. Series Diagnostics & Key Limitations
- **Stationarity (ADF, 5%):** Hyderabad (`p = 0.000`) and Mumbai (`p = 0.000`) test stationary; Bengaluru (`p = 0.3435`) and Gurugram (`p = 0.3460`) are non-stationary over 56 days, reflecting early launch-novelty drift (`56d` mean `179.82` vs last-28d mean `173.00` in Bengaluru).
- **Limited 28-day validation:** With only 56 days of post-launch history, the 28-day backtest has **only 1 feasible rolling fold** (`train=1..28`, `test=29..56`).
- **Slight 95% PI under-coverage:** Actual `ALL` coverage is **90.8%** vs nominal **95%**, reflecting finite-sample shift from launch novelty and residual variance; true winter/holiday/policy uncertainty could be wider.
- **Policy assumption:** Forecast assumes continuation of the observed blended policy (`~50%` free delivery / `~50%` ₹25 fee). Reverting free delivery or consolidating stores would shift realized demand (see **CFO Simulator** tab).
- **No profitability invention:** Forecast tracks **orders** only; profitability depends on unit margins and store-night fixed costs.
