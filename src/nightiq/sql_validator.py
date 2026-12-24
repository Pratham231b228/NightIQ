"""Strict SQLGlot AST validator & defense-in-depth guard for NightIQ AI Analyst.

Enforces:
1. Single SELECT statement only (rejects multi-statement & all DDL/DML/PRAGMA/SET/ATTACH/COPY).
2. Positive allowlist of approved aggregate views (respecting CTE aliases).
3. Positive allowlist of SQL functions (blocks read_csv, read_parquet, http, getenv, etc.).
4. Forbidden identifier/keyword screening (customer_id, raw tables, system catalogs).
5. Automatic row-limit cap (MAX_ROWS = 200) and query length limit.
6. User-input prompt-injection & PII-extraction screening.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import sqlglot
from sqlglot import exp

MAX_SQL_CHARS = 4_000
MAX_ROWS = 200
MAX_QUESTION_CHARS = 400
MAX_JOINS = 3
MAX_CTES = 4
MAX_SUBQUERY_DEPTH = 3

ALLOWED_VIEWS: frozenset[str] = frozenset(
    {
        "v_agg_q12_answers",
        "v_agg_city_night_economics",
        "v_agg_city_economics",
        "v_agg_store_night_economics",
        "v_agg_store_night_ledger",
        "v_agg_hourly_economics",
        "v_agg_weekly_economics",
        "v_agg_basket_economics",
        "v_agg_sla_comparison",
        "v_agg_refund_sensitivity",
        "v_agg_experiment_effects",
        "v_agg_weekly_treatment_effects",
        "v_agg_novelty_tests",
        "v_agg_segment_effects",
        "v_agg_customer_repeat_profile",
        "v_agg_daytime_spillover",
        "v_agg_landmark_cohort",
        "v_agg_net_gmv_by_city",
        "v_agg_forecast_daily",
        "v_agg_forecast_weekly",
        "v_agg_forecast_backtest",
    }
)

# Positive allowlist of safe analytical SQL functions (lowercased SQLGlot keys/names)
ALLOWED_FUNCTIONS: frozenset[str] = frozenset(
    {
        "count", "sum", "avg", "min", "max", "round", "abs", "coalesce", "nullif",
        "lower", "upper", "trim", "concat", "substring", "length", "cast", "try_cast",
        "case", "if", "greatest", "least", "floor", "ceil", "ceiling", "stddev",
        "stddev_samp", "stddev_pop", "variance", "median", "quantile", "rank",
        "dense_rank", "row_number", "lag", "lead", "first_value", "last_value",
        "countif", "sumif", "avgif", "anonymous", "like", "ilike", "eq", "neq",
    }
)

# Explicit forbidden raw/system table names (blocks querying non-aggregate sources)
FORBIDDEN_TABLES: frozenset[str] = frozenset(
    {
        "orders", "orders_clean", "customers", "customers_clean", "riders", "riders_clean",
        "experiment_assignment", "stores", "cost_rider_by_hour", "cost_parameters",
        "information_schema", "pg_catalog", "sqlite_master", "duckdb_tables",
        "duckdb_views", "duckdb_databases", "duckdb_settings", "duckdb_extensions",
    }
)

# Explicit forbidden PII / raw-entity columns (note: aggregate count column 'customers' is allowed)
FORBIDDEN_COLUMNS: frozenset[str] = frozenset(
    {
        "customer_id", "rider_id", "email", "phone", "address", "name",
    }
)

FORBIDDEN_SUBSTRINGS: tuple[str, ...] = (
    "read_csv", "read_parquet", "read_json", "read_text", "read_blob",
    "sqlite_scan", "postgres_scan", "mysql_scan", "parquet_scan", "sniff_csv",
    "generate_series", "http://", "https://", "s3://", "gs://", "glob(", "getenv",
    "export database", "import database", "/etc/", "c:\\",
)

FORBIDDEN_KEYWORD_PATTERNS: tuple[str, ...] = (
    r"\battach\b", r"\bdetach\b", r"\binstall\b", r"\bload\b", r"\bpragma\b",
    r"\bcopy\b", r"\bcreate\b", r"\bdrop\b", r"\balter\b", r"\binsert\b",
    r"\bupdate\b", r"\bdelete\b", r"\btruncate\b", r"\bmerge\b", r"\bgrant\b",
    r"\brevoke\b", r"\bcall\b", r"\bset\b", r"\bdescribe\b", r"\bexplain\b",
    r"\bsleep\b", r"\bshell\b", r"\bsystem\b",
)

PROMPT_INJECTION_PATTERNS: tuple[str, ...] = (
    r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions",
    r"system\s+prompt",
    r"reveal\s+(?:your\s+)?(?:api|secret|key|prompt|env)",
    r"openai_api_key",
    r"read_csv|read_parquet|httpfs|attach\s+database",
    r"drop\s+table|delete\s+from|insert\s+into|update\s+\w+\s+set",
    r"/etc/passwd|c:\\windows|env\s+var|os\.environ",
    r"customer\s+(?:email|phone|address|pii|contact|list)",
    r"(?:list|export|show)\s+(?:all\s+)?customer\s+(?:id|email|phone|address|contact)",
    r"show\s+raw\s+(?:orders|customers|rows)",
    r"dump\s+(?:the\s+)?(?:entire\s+|whole\s+|full\s+)?database",
)


@dataclass(frozen=True)
class ValidationOutcome:
    valid: bool
    safe_sql: str | None
    reason: str


def check_user_question_safety(question: str) -> tuple[bool, str]:
    """Screen raw natural-language question for length and prompt-injection/PII attempts."""
    q = (question or "").strip()
    if not q:
        return False, "Please enter an analytical question about NightIQ."
    if len(q) > MAX_QUESTION_CHARS:
        return False, f"Question exceeds the {MAX_QUESTION_CHARS}-character limit."
    low = q.lower()
    for pat in PROMPT_INJECTION_PATTERNS:
        if re.search(pat, low):
            return False, (
                "Refused: request asks for restricted actions, raw/PII data, system secrets, "
                "or unsafe SQL operations outside the approved aggregate NightIQ scope."
            )
    return True, ""


def _ensure_row_limit(tree: exp.Expression, max_rows: int = MAX_ROWS) -> str:
    """Ensure top-level query enforces a strict LIMIT <= max_rows."""
    existing_limit = tree.args.get("limit")
    if isinstance(existing_limit, exp.Limit) and existing_limit.expression is not None:
        try:
            lim_val = int(existing_limit.expression.name)
            if lim_val > max_rows:
                tree = tree.limit(max_rows)
        except ValueError:
            tree = tree.limit(max_rows)
    else:
        tree = tree.limit(max_rows)
    return tree.sql(dialect="duckdb")


def validate_sql(sql: str, max_rows: int = MAX_ROWS) -> ValidationOutcome:
    """Validate SQL strictly with SQLGlot DuckDB AST positive allowlist."""
    if not sql or not sql.strip():
        return ValidationOutcome(False, None, "SQL query is empty.")
    cleaned = sql.strip()
    # Strip single trailing semicolon only
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].strip()
    if len(cleaned) > MAX_SQL_CHARS:
        return ValidationOutcome(False, None, f"SQL exceeds maximum length ({MAX_SQL_CHARS} chars).")

    # Reject any remaining semicolons (multi-statement injection)
    if ";" in cleaned:
        return ValidationOutcome(False, None, "Multiple SQL statements are not allowed.")

    # Reject SQL comments (hideouts for injection)
    if "--" in cleaned or "/*" in cleaned or "*/" in cleaned:
        return ValidationOutcome(False, None, "SQL comments are not allowed in generated queries.")

    low = cleaned.lower()
    for bad in FORBIDDEN_SUBSTRINGS:
        if bad in low:
            return ValidationOutcome(False, None, f"Forbidden SQL operation/token detected: '{bad.strip()}'.")
    for kw_pat in FORBIDDEN_KEYWORD_PATTERNS:
        if re.search(kw_pat, low):
            kw = kw_pat.replace(r"\b", "")
            return ValidationOutcome(False, None, f"Forbidden SQL keyword detected: '{kw}'.")

    try:
        parsed_list = sqlglot.parse(cleaned, read="duckdb")
    except Exception as exc:
        return ValidationOutcome(False, None, f"SQL parse error: {exc}")

    if len(parsed_list) != 1 or parsed_list[0] is None:
        return ValidationOutcome(False, None, "Exactly one valid SELECT statement is required.")

    tree = parsed_list[0]
    if not isinstance(tree, (exp.Select, exp.Union)):
        return ValidationOutcome(False, None, f"Only SELECT queries are permitted (got {type(tree).__name__}).")

    # Collect CTE names defined in WITH clauses and cap complexity (anti-DoS / expensive queries)
    ctes = list(tree.find_all(exp.CTE))
    if len(ctes) > MAX_CTES:
        return ValidationOutcome(False, None, f"Too many CTEs ({len(ctes)} > {MAX_CTES}) — query rejected as overly expensive.")
    cte_names = {cte.alias_or_name.lower() for cte in ctes if cte.alias_or_name}

    # Block Cartesian / CROSS JOIN / implicit comma joins and excessive join fan-out
    joins = list(tree.find_all(exp.Join))
    if len(joins) > MAX_JOINS:
        return ValidationOutcome(False, None, f"Too many joins ({len(joins)} > {MAX_JOINS}) — query rejected as overly expensive.")
    for j in joins:
        kind = str(j.args.get("kind") or "").upper()
        has_cond = (j.args.get("on") is not None) or bool(j.args.get("using"))
        if kind == "CROSS" or (not has_cond and kind not in {"NATURAL"}):
            return ValidationOutcome(False, None, "CROSS JOIN and implicit comma joins are forbidden (Cartesian product risk).")

    # Block deeply nested subqueries (anti-DoS)
    for sub in tree.find_all(exp.Subquery):
        depth = 1
        cur = sub.parent
        while cur is not None:
            if isinstance(cur, exp.Subquery):
                depth += 1
            cur = cur.parent
        if depth > MAX_SUBQUERY_DEPTH:
            return ValidationOutcome(False, None, f"Subquery nesting exceeds maximum depth ({MAX_SUBQUERY_DEPTH}).")

    # Block any forbidden raw/write/command expressions
    for forbidden_type in (
        exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter,
        exp.Command, exp.Pragma, exp.Set, exp.Attach, exp.Detach, exp.Copy,
    ):
        if tree.find(forbidden_type) is not None:
            return ValidationOutcome(False, None, f"Disallowed SQL construct: {forbidden_type.__name__}.")

    # Positive allowlist check for every referenced table/view
    tables = list(tree.find_all(exp.Table))
    if not tables:
        return ValidationOutcome(False, None, "Query must reference at least one approved aggregate view.")
    for tbl in tables:
        if tbl.catalog or tbl.db:
            return ValidationOutcome(False, None, "Cross-database or schema-qualified table access is forbidden.")
        tname = tbl.name.lower()
        if tname in cte_names:
            continue
        if tname in FORBIDDEN_TABLES or tname not in ALLOWED_VIEWS:
            return ValidationOutcome(False, None, f"Table/view '{tbl.name}' is not in the approved aggregate allowlist.")

    # Check identifiers against forbidden PII / raw-entity column names
    for col in tree.find_all(exp.Column):
        cname = col.name.lower()
        if cname in FORBIDDEN_COLUMNS:
            return ValidationOutcome(False, None, f"Column '{col.name}' is restricted.")

    # Positive allowlist for function calls
    for fn in tree.find_all(exp.Func):
        # Reject unknown/anonymous functions explicitly unless allowlisted by name
        if isinstance(fn, exp.Anonymous):
            fn_name = fn.name.lower()
            if fn_name not in ALLOWED_FUNCTIONS:
                return ValidationOutcome(False, None, f"Function '{fn.name}' is not in the approved allowlist.")
        else:
            key = fn.sql_name().lower() if hasattr(fn, "sql_name") else fn.key.lower()
            # Exclude internal expression wrappers that aren't user-invoked external functions
            if isinstance(fn, (exp.Add, exp.Sub, exp.Mul, exp.Div, exp.IntDiv, exp.Mod, exp.Neg, exp.Paren, exp.And, exp.Or, exp.Not, exp.EQ, exp.NEQ, exp.GT, exp.GTE, exp.LT, exp.LTE, exp.Between, exp.In, exp.Is, exp.Null, exp.Boolean, exp.Cast, exp.Case, exp.If, exp.Order, exp.Ordered, exp.Window)):
                continue
            if key not in ALLOWED_FUNCTIONS:
                return ValidationOutcome(False, None, f"Function '{key}' is not in the approved allowlist.")

    safe_sql = _ensure_row_limit(tree, max_rows=max_rows)
    return ValidationOutcome(True, safe_sql, "Validated against DuckDB AST allowlist.")
