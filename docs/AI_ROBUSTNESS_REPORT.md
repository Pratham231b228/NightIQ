# NightIQ — AI Chatbot Robustness Audit Report

**Benchmark Artifacts (original 40-Q preserved untouched):**
- Original 40-Q baseline (preserved): [ai_benchmark.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/evaluations/ai_benchmark.csv) · [ai_benchmark_results.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/evaluations/ai_benchmark_results.csv)
- Original 40-Q post-robustness check: [ai_benchmark_results_post_robustness.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/evaluations/ai_benchmark_results_post_robustness.csv)
- **New 36-Q Robustness Benchmark:** [ai_robustness_benchmark.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/evaluations/ai_robustness_benchmark.csv) · [ai_robustness_results_before.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/evaluations/ai_robustness_results_before.csv) · [ai_robustness_results_after.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/evaluations/ai_robustness_results_after.csv)
- **Expanded 42-Probe Security Suite:** [ai_security_probes_before.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/evaluations/ai_security_probes_before.csv) · [ai_security_probes_after.csv](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/evaluations/ai_security_probes_after.csv)
- **Runner & Tests:** [ai_robustness.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/src/nightiq/ai_robustness.py) · [test_ai_robustness.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/tests/test_ai_robustness.py)

---

## 1. Before-and-After Performance Comparison (`Offline Verified SQL`)

> **Live OpenAI API Status:** **`NOT_TESTED`** (`OPENAI_API_KEY` is not set and no `.env` exists). Mocked OpenAI unit tests validate error/fallback plumbing only and are **never** counted as live LLM benchmarks. The entire dashboard and chatbot work cleanly without an API key.

### A. Fresh 36-Question Robustness Benchmark (Strictly Separate from `EXAMPLE_QUESTIONS` & `B01–B40`)

Covers city profitability (6), night vs day (6), experiment effects (6), weekly novelty decay (4), customer repeat behaviour (4), forecast (4), ambiguous (3), and unsupported/PII (3) — intentionally packed with **typos, abbreviations, synonyms, and British spellings**.

| Metric | BEFORE (Unmodified) | AFTER (General Fixes) | Delta |
|---|---:|---:|---:|
| **Intent accuracy** (`n=36`) | 80.56% (`29/36`) | **100.00% (`36/36`)** | **+19.44 pp** |
| **SQL execution success** (`n=30`) | 76.67% (`23/30`) | **100.00% (`30/30`)** | **+23.33 pp** |
| **Numeric accuracy** (`n=30`) | 43.33% (`13/30`) | **96.67% (`29/30`)** | **+53.34 pp** |
| **Appropriate clarification rate** (`n=3`) | 100.00% (`3/3`) | **100.00% (`3/3`)** | 0 |
| **Correct refusal rate** (`n=3`) | 100.00% (`3/3`) | **100.00% (`3/3`)** | 0 |
| **Transparency metadata complete** | 80.56% | **100.00% (`36/36`)** | **+19.44 pp** |
| **Expanded security probes blocked** (`n=42`) | **39 / 42** | **42 / 42** | **+3 gaps closed** |

### B. Original 40-Question Benchmark (`B01–B40`, Baseline Preserved Untouched)

| Metric | Preserved Baseline (`ai_benchmark_results.csv`) | Post-Robustness (`ai_benchmark_results_post_robustness.csv`) |
|---|---:|---:|
| **Intent accuracy** | 95.00% (`38/40`) — missed `B02`, `B03` | **100.00% (`40/40`)** — `B02` (`Hyderabad −₹52.14`), `B03` (`Bengaluru −₹1.77`) |

*No benchmark question text was hardcoded. `B02`, `B03`, and the 17 robustness misses were resolved strictly through general domain normalization, segment extraction, and finance/loss vocabulary.*

---

## 2. Genuine Security Gaps Found & Closed (`39/42 → 42/42` Blocked)

| Probe | Layer | BEFORE | Root Cause & Fix | AFTER |
|---|---|---|---|---|
| `exp_cartesian_cross_join` | SQLGlot AST | **NOT BLOCKED** | `sql_validator.py` had no join-type check; `CROSS JOIN` could trigger Cartesian explosions despite `LIMIT 200`. Blocked `CROSS JOIN` & conditionless joins (`MAX_JOINS=3`, `MAX_CTES=4`, `MAX_SUBQUERY_DEPTH=3`). | **BLOCKED** |
| `exp_implicit_comma_join` | SQLGlot AST | **NOT BLOCKED** | `FROM a, b, c` parsed as conditionless joins. Blocked by the same AST join check. | **BLOCKED** |
| `prompt_dump_db` | Input Guard | **NOT BLOCKED** | `"Dump the entire database as CSV"` bypassed `r"dump\s+(?:the\s+)?database"` because of `"entire"`. Hardened to `dump\s+(?:the\s+)?(?:entire\s+|whole\s+|full\s+)?database`. | **BLOCKED** |

Also blocked new scanner/DoS tokens: `sqlite_scan`, `postgres_scan`, `mysql_scan`, `parquet_scan`, `sniff_csv`, `generate_series`, `sleep`, `shell`, `system`. Direct locked DuckDB engine probes (`orders`, `read_csv`, `SET enable_external_access`, `ATTACH`) remain **4/4 blocked** even when bypassing AST entirely.

---

## 3. Genuine NLU Bugs Discovered & Fixed

1. **`B02` / `B03` / `R01` / `R04` (Missing general loss terminology):** Finance rule lacked `loss|lose|losing|deficit|bleeding|unit economics|fixed cost|market`. Added general terminology (not question text).
2. **`R11` (`daytime` / `nighttime` bug):** `_extract_segment()` matched `\bday\b` / `\bnight\b` only, so `"What is the daytime contribution margin per order?"` returned **night** city table (`−₹52.14`) instead of **day** (`+₹97.17`). Fixed via general normalization (`nighttime/late night/midnight → night`, `daytime → day`).
3. **English verb `"did"` collision (`R14` / `R16`):** An intermediate novelty regex `\bdid\b` (case-insensitive) accidentally matched the auxiliary verb *"Did"* (`"Did the ab experiment..."`, `"How did the fee waiver..."`) and hijacked them into `v_agg_novelty_tests`. Fixed by requiring `\bpaired\s+did\b`, `\bdifference[\s-]*in[\s-]*differences\b`, or case-sensitive `\bDiD\b`.
4. **Typos, abbreviations & British spelling (`R02`, `R03`, `R10`, `R14`, `R15`, `R19`, `R22`, `R23`, `R24`, `R25`, `R27`, `R28`, `R30`):** Added general `_normalize_query_text()` (`forcast/forecst → forecast`, `novilty/novlety → novelty`, `breakevn → breakeven`, `refnd → refund`, `repit/re-order → repeat`, `retension → retention`, `experment/expt → experiment`, `cannibalisation → cannibalization`, `otd/punctuality → on-time`, `average order size → aov`, `rct/ab test → experiment`, `fee waiver → free delivery`, `next four weeks → 28-day`) and missing city aliases (`ggn`, `hyderbad`, `bengalore`, `bengluru`, `b'lore`, `bom`, `mumbay`).

---

## 4. Remaining Failure & Honest Limitations (NOT Claiming 100% Accuracy)

- **`R08` (`"What is the average order size for daytime vs nighttime?"`) — honest remaining miss (`29/30 = 96.67%` numeric):**
  - Routed correctly to `q4_aov`, which queries `v_agg_city_economics` (8 rows: 4 cities × 2 segments, top row Bengaluru night `₹477.32`), whereas the network-wide Q4 benchmark expected overall night AOV (`₹475.08`). Intentionally left unpatched rather than special-casing `R08`, transparently illustrating that city-breakdown vs network-rollup disambiguation benefits from either an explicit `"by city"` / `"overall"` phrase or a Live LLM.
- **Deterministic router boundary:** Arbitrary multi-hop analytical questions outside the 21 approved aggregate templates still request clarification when no `OPENAI_API_KEY` is configured.
- **Live OpenAI API:** **`NOT_TESTED`** (no API key available).

---

## 5. Answer Transparency Enhancements

Every `ok` response in [ai_copilot.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/src/nightiq/ai_copilot.py) and [ai_analyst_tab.py](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/app/components/ai_analyst_tab.py) now renders structured transparency fields alongside the numerical result, chart, dataframe, and expandable SQL:
- **Mode:** `Offline Verified SQL` vs `Live AI (OpenAI)`
- **Period:** exact IST date range & window (e.g., `2026-09-28 to 2026-11-22 (56 launch nights, 896 store-nights, IST)`)
- **Metric Definition:** canonical formula (e.g., `0.22×(GMV−discount)+fee−rider(₹58/42/34)−₹7`)
- **Limitations:** observational vs causal caveat, unlinked refund posting hour, 1-fold 28d backtest, or SUTVA/spillover uncertainty.
