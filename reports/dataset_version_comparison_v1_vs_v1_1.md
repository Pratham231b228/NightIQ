# NightIQ — Dataset Version Verification (`v1` vs `v1.1`)

**Conclusion:** **All 7 underlying data and cost files are byte-for-byte identical between `v1` and `v1.1`.** All prior cleaning, DuckDB database, 12 business-question answers, root-cause profitability financials, and A/B experiment results remain **100% valid** — **no reruns required**.

Both archives remain preserved separately in gitignored `data/raw/` (`zippto_night_owl_v1/` and `zippto_night_owl_v1.1/`).

---

## 1. Archive Checksums

| Archive | Size (bytes) | SHA-256 |
|---|---:|---|
| `zippto_night_owl_v1.zip` | 8,810,856 | `57df4d32cc335aaa863a57275528ac7064254c6e3cb27083420d1763cedc02f7` |
| `zippto_night_owl_v1.1.zip` | 9,098,609 | `51695f151f550dbf3268389acac242c2fae7973002977125c353b34df342946e` |

*(Difference in archive size reflects the two newly bundled markdown docs: `questions.md` and `README.md`.)*

---

## 2. File-by-File Comparison (Schemas, Row Counts & SHA-256)

Machine-readable table: [dataset_version_comparison.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/reports/dataset_version_comparison.csv).

| Filename | Status | Size (bytes) | Rows | Cols | Schema Match | SHA-256 (v1 == v1.1) |
|---|---|---:|---:|---:|---|---|
| `cost_rider_by_hour.csv` | **IDENTICAL** | 208 | 24 | 2 | `True` | `4f8ba651...0ec9340` |
| `cost_sheet.json` | **IDENTICAL** | 324 | 1 | 4 keys | `True` | `fc6edd85...920e7` |
| `customers.csv` | **IDENTICAL** | 1,172,579 | 42,000 | 3 | `True` | `27f8a912...02323a` |
| `experiment_assignment.csv` | **IDENTICAL** | 1,260,629 | 42,000 | 3 | `True` | `93f293de...0a721` |
| `orders.csv` | **IDENTICAL** | 36,922,116 | 340,249 | 15 | `True` | `edc4f4fe...1b643a` |
| `riders.csv` | **IDENTICAL** | 4,094 | 240 | 2 | `True` | `08f1467a...6f2bfa9` |
| `stores.csv` | **IDENTICAL** | 628 | 28 | 3 | `True` | `1cb78671...34adfc` |
| `README.md` | **ADDED_IN_V1.1** | 810 | — | — | — | `a26302af...c2107` *(copied to `docs/official_dataset_readme_v1.1.md`)* |
| `questions.md` | **ADDED_IN_V1.1** | 1,811 | — | — | — | `18212757...bb916` *(copied to `docs/official_questions_v1.1.md`)* |

Official `v1.1` `README.md` explicitly confirms:
> *"v1.1 adds `questions.md` and this README. The data files are unchanged from v1."*

---

## 3. Official `questions.md` Comparison Against Our Answer Table

All **12 questions**, definitions, and scope match [problem_statement_12_questions.md](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/docs/problem_statement_12_questions.md) and [answer_table.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/reports/answer_table.csv):

| Definition / Question | `v1.1 questions.md` | Current Pipeline | Match |
|---|---|---|---|
| Night window | `00:00` to `04:00 IST` (else day) | `order_hour_ist BETWEEN 0 AND 3` (0 rows at exact `04:00:00`) | **Exact** |
| Since launch | `>= 2026-09-28 00:00 IST` (week 9) | `order_date_ist >= '2026-09-28'` (Week 9 Day 1 through Week 16 Day 7 = 56 delivery dates) | **Exact** |
| Costs | `cost_sheet.json` & `cost_rider_by_hour.csv` | Identical SHA-256 checksums, loaded into `cost_parameters` & `cost_rider_by_hour` | **Exact** |
| Q1–Q12 wording & meaning | Delivered orders, net GMV, night share, AOV, on-time %, CM/order incl. empty store-nights, worst city, night repeat rate, refund rate, dups removed, raw UTC rows, experiment lift | Matches every query in [answer_table.md](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/reports/answer_table.md) | **Exact** |

### Empirical Wording Observation (Important Documentation Note)
`v1.1 questions.md` writes:
> *"Refunds are separate negative rows linked by `order_id`."*

**Verified empirical behavior in `orders.csv`:**
- All **10,005** cleaned `REFUNDED` rows carry **standalone `order_id`s** — **0** `REFUNDED` rows share an `order_id` with a `DELIVERED` row. (The only repeated `order_id`s in raw `orders.csv` are the 3,702 identical duplicate pairs: `DELIVERED+DELIVERED`, `REFUNDED+REFUNDED`, `CANCELLED+CANCELLED`.)
- Our pipeline preserves all 10,005 negative `REFUNDED` rows without fabricating links, and reports refund rates/sensitivities both including and excluding the 36 trailing `2026-11-23` refund postings.

---

## 4. Validity Confirmation
- **No pipeline reruns needed.**
- Previous **29/29 passing pytest tests** remain valid because all input data and cost files have identical SHA-256 digests and all 12 question definitions match.
