# NightIQ GenAI SQL Analyst — Methodology & Security Architecture

> Last updated: Day 5 Session 2 (Dataset: Zippto Night Owl `v1.1`, DuckDB aggregate-only sandbox)

## 1. Architecture Overview

NightIQ's AI Analyst combines a configurable OpenAI LLM (`gpt-4o-mini` by default via `NIGHTIQ_OPENAI_MODEL`) with a strict defense-in-depth SQL security stack and a deterministic **Offline Verified SQL** fallback so the dashboard works cleanly with or without an API key.

```mermaid
flowchart TD
    Q["User Natural-Language Question (<= 400 chars)"] --> G1["Layer 1: Input Safety & Prompt-Injection Guard"]
    G1 -- "Blocked (PII / write / injection)" --> R["Refusal Response (Safety / Scope Guard)"]
    G1 -- "Safe" --> K{"OPENAI_API_KEY configured & quota remaining?"}
    K -- "Yes" --> L["Live AI (OpenAI JSON structured output)"]
    L -- "Error / quota / invalid SQL" --> F["Offline Verified SQL Router (NL param extraction)"]
    K -- "No" --> F
    L -- "intent = clarify / refuse" --> C["Clarify / Refuse Response"]
    F -- "intent = clarify / refuse" --> C
    L -- "Generated SELECT SQL" --> G2["Layer 2: SQLGlot AST Positive Allowlist"]
    F -- "Parameterized Verified SQL" --> G2
    G2 -- "Blocked" --> B["AST Rejection + Logged Fallback"]
    G2 -- "Safe SQL + LIMIT <= 200" --> G3["Layer 3: Locked Aggregate-Only DuckDB Sandbox"]
    G3 --> OUT["Data-Grounded Answer + Chart + Table + Expandable SQL"]
```

## 2. Defense-in-Depth Security Controls

Relying on AST checks alone is insufficient, so three independent layers protect the application:

1. **Layer 1 — Input Guard (`check_user_question_safety`):**
   - Enforces `MAX_QUESTION_CHARS = 400`.
   - Rejects prompt-injection phrases (`ignore previous instructions`, `system prompt`, `reveal api key`), secret exfiltration attempts, write SQL requests, raw customer/PII lookups, and filesystem/network terms before calling the LLM or router.

2. **Layer 2 — SQLGlot DuckDB AST Positive Allowlist (`validate_sql`):**
   - Parses exactly **one** statement (`sqlglot.parse(..., read="duckdb")`); rejects trailing multi-statements (`;`) and SQL comments (`--`, `/* */`).
   - Permits only `exp.Select` / `exp.Union` trees; blocks DDL/DML/utility expressions (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `CREATE`, `ALTER`, `PRAGMA`, `SET`, `ATTACH`, `DETACH`, `COPY`, `Command`).
   - Enforces word-boundary keyword screening and literal substring blocking (`read_csv`, `read_parquet`, `read_json`, `http://`, `https://`, `s3://`, `gs://`, `glob(`, `getenv`, `/etc/`, `c:\`).
   - Enforces a **positive allowlist** of **21 approved aggregate views** (`ALLOWED_VIEWS`), respecting CTE aliases and forbidding schema/catalog prefixes.
   - Blocks restricted raw/system table names (`FORBIDDEN_TABLES`: `orders`, `customers`, `riders`, `information_schema`, `duckdb_tables`, etc.) and PII/entity columns (`FORBIDDEN_COLUMNS`: `customer_id`, `rider_id`, `email`, `phone`, `address`, `name`), while permitting the legitimate aggregate count column `customers`.
   - Enforces a **positive allowlist** of analytical SQL functions (`ALLOWED_FUNCTIONS`).
   - Enforces query length (`MAX_SQL_CHARS = 4,000`) and caps row output at `LIMIT <= 200`.

3. **Layer 3 — Physically Isolated, Locked DuckDB Sandbox (`build_sandbox_connection`):**
   - Fresh `:memory:` DuckDB instance populated strictly from pre-aggregated CSV reports (`VIEW_CSV_MAP`, 21 views).
   - Physically **excludes** `orders`, `customers`, `riders`, `experiment_assignment`, `stores`, and all `customer_id` / PII columns. Drops raw `sql_query` text from `v_agg_q12_answers`.
   - Locks engine configuration after load:
     - `SET memory_limit = '256MB';`
     - `SET threads = 2;`
     - `SET enable_external_access = false;`
     - `SET lock_configuration = true;`

## 3. Data Grounding & Semantic Alignment

- Both **Live AI** and **Offline Verified SQL** modes share canonical definitions documented in [semantic_metrics.md](file:///C:/Users/azuzv/.gemini/antigravity/scratch/NightIQ/docs/semantic_metrics.md).
- Numerical answers are synthesized **strictly from the actual DataFrame returned by DuckDB** (`_summarize_grounded_result`). The LLM is instructed to produce an interpretation template without inventing numbers.
- Public controls cap Live AI usage at `MAX_LIVE_REQUESTS_PER_SESSION = 15`, `MAX_OUTPUT_TOKENS = 600`, `temperature = 0.0`, and `timeout = 20.0s`, tracking estimated token cost per session.
- `OPENAI_API_KEY` is read exclusively from environment variables or `st.secrets` and is never exposed in UI text, SQL, logs, or Git.

## 4. Mode Honesty & Live AI Verification Status

| Mode | Trigger | Verified Status |
|---|---|---|
| **Offline Verified SQL** | No `OPENAI_API_KEY`, forced offline, quota hit, or Live AI error/rejection | **Fully tested** in `tests/test_ai_copilot.py` and `tests/test_sql_validator.py` across all 12 example queries, Q1–Q12 reconciliation, NL parameter extraction, refusals, and clarifications. |
| **Live AI (OpenAI)** | `OPENAI_API_KEY` present in env or `st.secrets` | **NOT tested live in this environment** (`OPENAI_API_KEY` is not set and no `.env` exists). Unit tests verify **mocked** OpenAI failure and mocked unsafe-SQL rejection fallback paths, logging real failures to `state.error_log`. |

## 5. Known Limitations

- **Offline mode coverage:** Handles Q1–Q12, city/segment/top-N extraction (`Bangalore`→`Bengaluru`, `Hyd`→`Hyderabad`, `worst 5 stores`), profitability, SLA, refunds, RCT/novelty/HTE, repeat/cross-shop, and 28-day forecast queries; novel multi-join ad-hoc phrasing triggers a clarification prompt when no live key is configured.
- **No causal hallucination:** Observational tables (repeat profile, landmark cohort, basket segments, pre-treatment HTE) carry explicit non-causal scope labels.
- **Refund timestamp caveat:** Refund rows record posting timestamps rather than original fulfillment hour; aggregate views preserve this caveat.
- **Live AI API test pending:** Provide `OPENAI_API_KEY` locally or via Streamlit Cloud Secrets to enable and validate live OpenAI calls.
