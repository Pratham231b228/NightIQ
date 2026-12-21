# NightIQ — Novelty Effect & Exploratory Customer Segmentation (Day 3, Session 2)

**Dataset:** Complete balanced panel of **42,000 assigned users × 8 launch weeks = 336,000 rows** (`2026-09-28` to `2026-11-22`), retaining all zero-order weeks.  
**Code & Notebook:** [novelty_analysis.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/src/nightiq/novelty_analysis.py) · [customer_segmentation.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/src/nightiq/customer_segmentation.py) · [05_novelty_and_segmentation.ipynb](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/notebooks/05_novelty_and_segmentation.ipynb)  
**Chart:** [weekly_experiment_effects.html](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/reports/figures/weekly_experiment_effects.html)  
**Tests:** [test_novelty.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/tests/test_novelty.py) — **34/34 total pytest suite passed**.

---

## 1. Executive Summary
1. **Strong, formally verified novelty decay:** The headline **+14.86%** 8-week lift in night orders/user is **heavily front-loaded and collapses to zero by Week 8** (`+36.57%` in Week 1 → **`−0.03%`, `p = 0.9940` in Week 8**). As incremental volume evaporates while the ₹25 fee remains waived on baseline night buyers, the **night variable CM loss more than doubles** from **−₹0.97/user/week (W1–2)** to **−₹2.00/user/week (W7–8)**.
2. **No confirmed profitable segment for blanket free night delivery:** All **16/16** pre-treatment segments across all 5 dimensions suffer **statistically significant night variable CM losses (`BH-FDR q < 0.001`)**. No omnibus treatment × segment interaction survives BH-FDR `q < 0.05` (strongest raw signal: `pre_freq_segment × combined_var_cm`, `p = 0.0050`, `q = 0.0753`).

---

## 2. Formal Novelty Effect Tests (`novelty_effect_test.csv`)

| Metric | Early W1–W2 ITT/wk | Late W7–W8 ITT/wk | Paired DiD (Late − Early) [95% Boot CI] | Paired p | Clustered Slope /wk (p) | Omnibus Wald χ²(7) (p) | Evidence |
|---|---:|---:|---|---:|---|---|---|
| **`night_orders`** | **+0.0252** | **+0.0030** | **−0.0222 [−0.0279, −0.0165]** | **<0.0001** | **−0.0034 (<0.0001)** | **67.26 (<0.0001)** | **Strong decay** |
| **`night_converted`** | **+1.68 pp** | **+0.09 pp** | **−1.59 pp [−2.01, −1.16 pp]** | **<0.0001** | **−0.24 pp (<0.0001)** | **65.41 (<0.0001)** | **Strong decay** |
| **`night_var_cm`** | **−₹0.97** | **−₹2.00** | **−₹1.03 [−1.42, −0.62]** | **<0.0001** | **−₹0.15 (<0.0001)** | **30.04 (0.0001)** | **Strong worsening** |
| `day_orders` | +0.0001 | +0.0077 | +0.0076 [−0.0051, +0.0205] | 0.2332 | +0.0008 (0.3956) | 8.08 (0.3258) | None |
| `day_var_cm` | +₹0.36 | +₹0.67 | +₹0.32 [−1.14, +1.77] | 0.6660 | +₹0.01 (0.9394) | 5.76 (0.5676) | None |
| `combined_var_cm` | −₹0.62 | −₹1.33 | −₹0.71 [−2.19, +0.68] | 0.3489 | −₹0.14 (0.2170) | 7.98 (0.3341) | Noisy / non-sig |

### Week-by-Week Highlights (`weekly_treatment_effects.csv`)
- **Week 1 (`2026-09-28`):** `night_orders` **+36.57%** (`p = 5.61e-17`); `night_converted` **+29.68%** (`p = 3.22e-14`); `night_var_cm` **−₹0.77/user** (`p = 0.0006`).
- **Week 2 (`2026-10-05`):** `night_orders` **+27.19%** (`p = 1.31e-10`); `night_var_cm` **−₹1.18/user**.
- **Week 6 (`2026-11-02`):** `night_orders` **+12.51%** (`p = 0.0017`); `night_var_cm` **−₹1.63/user**; `combined_var_cm` **−₹1.64/user** (`p = 0.0431`).
- **Week 7 (`2026-11-09`):** `night_orders` **+7.47%** (`p = 0.0620`, no longer significant); `night_var_cm` **−₹1.83/user**.
- **Week 8 (`2026-11-16`):** `night_orders` **−0.03%** (`0.084226` vs `0.084250`, **`p = 0.9940`**); `night_converted` **−0.24 pp** (`p = 0.3326`); `night_var_cm` **−₹2.17/user (−40.87%, `p = 1.55e-23`)**; `combined_var_cm` **−₹2.27/user (−4.85%, `p = 0.0054`)**.

*(Sum of Weeks 1–8 reconciles exactly to the 8-week RCT totals verified in Session 1.)*

---

## 3. Exploratory Pre-Treatment Segmentation (`customer_segment_effects.csv`)

> **Important:** All segments are constructed strictly from **pre-treatment data (`< 2026-09-28`)** to prevent leakage. All targeting findings below are strictly **EXPLORATORY** — not pre-registered causal targeting rules.

### Omnibus Treatment × Segment Interaction Tests (`segment_interaction_tests.csv`, HC3 + BH-FDR)
- **0 of 15** interaction tests survive BH-FDR at `q < 0.05`.
- Closest signals (unadjusted `p < 0.05`, all `q ≥ 0.075`):
  - `pre_freq_segment × combined_var_cm`: Wald χ² = `12.83`, raw `p = 0.0050`, **`q = 0.0753`**.
  - `pre_activity_segment × night_orders`: Wald χ² = `4.91`, raw `p = 0.0268`, `q = 0.1622`.
  - `pre_activity_segment × night_var_cm`: Wald χ² = `4.24`, raw `p = 0.0395`, `q = 0.1622`.
  - `tenure_tertile × night_var_cm`: Wald χ² = `6.17`, raw `p = 0.0457`, `q = 0.1622`.

### Notable Segment Results — Potentially Profitable?
- **Every single segment (16/16) is significantly negative on `night_var_cm`** (`−₹8.19` to `−₹14.78/user`, all `BH-FDR q < 0.001`).
- **Only 2 segments show positive point estimates on `combined_var_cm` (neither statistically significant):**
  - `pre_freq_segment = 3_High_6plus_orders` (`n = 8,553`): **`+₹16.68/user`** (95% CI `[−₹0.20, +₹33.56]`, `p = 0.0528`, **`q = 0.1171`**) — *still loses **`−₹11.83/user`** on `night_var_cm` (`q < 0.0001`).*
  - `city = Bengaluru` (`n = 14,374`): **`+₹1.88/user`** (95% CI `[−₹8.76, +₹12.51]`, `p = 0.7296`, `q = 0.8338`) — *still loses **`−₹12.85/user`** on `night_var_cm` (`q < 0.0001`).*
- **Inactive pre-treatment users (`0_Zero_orders`, `n = 5,756`)** show the largest relative night-order lift (**+30.09%**, `+0.1812`, `q < 0.0001`) yet still lose **−₹8.19/user** on `night_var_cm` and **−₹6.70/user** (`p = 0.155`) on `combined_var_cm`.

---

## 4. Implications for Policy & Next Experiments
1. **The steady-state business case is even worse than the 8-week average:** Evaluating free delivery from Week 8 run-rate (`~0%` lift, `−₹2.17/user/week` night loss) implies **pure fee giveaway** with negligible demand benefit.
2. **Re-test targeted mechanisms rather than blanket free delivery:** If exploring retention subsidies for `6+` pre-order power users (`+₹16.68` exploratory combined signal), test an explicit **MOV-gated (`≥ ₹500`)** or **paid membership** offer in a fresh pre-registered RCT.
