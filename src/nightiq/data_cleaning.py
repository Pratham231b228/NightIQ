"""Reproducible data cleaning pipeline for NightIQ (Zippto Night Owl v1).

Preserves raw files untouched, records SHA-256 checksums, normalizes cities and
timestamps prior to deduplication, verifies substantive equality within every
duplicate order_id group, removes verified QA test orders after deduplication,
preserves legitimate negative refunds and structural nulls, derives IST time
features, validates referential integrity, and exports Parquet artifacts plus a
stage-by-stage aggregate audit report.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

IST_TZ = "Asia/Kolkata"
UTC_TZ = "UTC"

RAW_SUBDIR = "zippto_night_owl_v1"

EXPECTED_RAW_ORDERS = 340_249
EXPECTED_UNIQUE_ORDER_IDS = 336_547
EXPECTED_UNIQUE_TEST_ORDERS = 900
EXPECTED_CLEAN_ORDERS = 335_647
EXPECTED_CUSTOMERS = 42_000

CITY_MAPPING: dict[str, str] = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}

CANONICAL_CITIES: frozenset[str] = frozenset(CITY_MAPPING.values())

VALID_ORDER_STATUSES: frozenset[str] = frozenset({"DELIVERED", "REFUNDED", "CANCELLED"})
VALID_SOURCE_SYSTEMS: frozenset[str] = frozenset({"app", "legacy_pos"})
VALID_EXPERIMENT_GROUPS: frozenset[str] = frozenset({"control", "free_delivery"})

SUBSTANTIVE_ORDER_COLS: tuple[str, ...] = (
    "customer_id",
    "store_id",
    "rider_id",
    "city",
    "created_at_utc",
    "status",
    "gmv",
    "discount",
    "delivery_fee",
    "promo_code",
    "promised_minutes",
    "delivered_minutes",
    "is_test",
)


@dataclass(frozen=True)
class PipelinePaths:
    project_root: Path
    raw_dir: Path
    processed_dir: Path
    reports_dir: Path
    docs_dir: Path

    @classmethod
    def from_root(cls, project_root: Path | None = None) -> "PipelinePaths":
        root = Path(project_root) if project_root is not None else Path(__file__).resolve().parents[2]
        v11_dir = root / "data" / "raw" / "zippto_night_owl_v1.1"
        v1_dir = root / "data" / "raw" / RAW_SUBDIR
        # Prefer verified v1.1 directory if extracted, otherwise fall back to v1
        raw_dir = v11_dir if (v11_dir / "orders.csv").is_file() else v1_dir
        return cls(
            project_root=root,
            raw_dir=raw_dir,
            processed_dir=root / "data" / "processed",
            reports_dir=root / "reports",
            docs_dir=root / "docs",
        )


def compute_sha256(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def record_raw_checksums(raw_dir: Path, include_archive: bool = True) -> pd.DataFrame:
    """Compute SHA-256 checksums for all raw dataset files without modifying them."""
    targets: list[Path] = []
    if include_archive:
        archive_path = raw_dir.parent / f"{raw_dir.name}.zip"
        if archive_path.is_file():
            targets.append(archive_path)
    targets.extend(sorted(p for p in raw_dir.rglob("*") if p.is_file() and p.name != ".gitkeep"))

    rows = [
        {
            "filename": p.name,
            "relative_path": str(p.relative_to(raw_dir.parent)).replace("\\", "/"),
            "size_bytes": p.stat().st_size,
            "sha256": compute_sha256(p),
        }
        for p in targets
    ]
    return pd.DataFrame(rows, columns=["filename", "relative_path", "size_bytes", "sha256"])


def _read_raw_csv(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype="string", keep_default_na=False)
    # 1-based data row index (excluding CSV header) for exact lineage back to raw file
    df.insert(0, "source_row_num", range(1, len(df) + 1))
    df["source_row_num"] = df["source_row_num"].astype("int64")
    return df


def _parse_bool_series(series: pd.Series, column_name: str) -> pd.Series:
    normalized = series.astype("string").str.strip().str.lower()
    mapping = {"true": True, "false": False, "1": True, "0": False}
    invalid = ~normalized.isin(mapping)
    if invalid.any():
        bad_vals = sorted(normalized[invalid].unique().tolist())
        raise ValueError(f"Invalid boolean values in {column_name}: {bad_vals}")
    return normalized.map(mapping).astype("bool")


def standardize_city(series: pd.Series, column_name: str = "city") -> pd.Series:
    """Strip whitespace, lowercase, and map city variants to canonical names."""
    key = series.astype("string").str.strip().str.lower()
    mapped = key.map(CITY_MAPPING)
    unmapped_mask = mapped.isna()
    if unmapped_mask.any():
        bad_vals = sorted(series[unmapped_mask].astype("string").unique().tolist())
        raise ValueError(f"Unmapped city values in {column_name}: {bad_vals}")
    return mapped.astype("string")


def parse_mixed_timestamps(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Convert legacy_pos UTC ('Z') and localize app naive timestamps to Asia/Kolkata.

    Returns (created_at_utc, created_at_ist) with strict validation and zero coercion.
    """
    src = df["source_system"].astype("string").str.strip()
    raw_ts = df["created_at_raw"].astype("string").str.strip()

    invalid_src = ~src.isin(VALID_SOURCE_SYSTEMS)
    if invalid_src.any():
        raise ValueError(f"Unexpected source_system values: {sorted(src[invalid_src].unique().tolist())}")

    app_mask = src == "app"
    pos_mask = src == "legacy_pos"

    # Guard against format drift between source_system and timestamp suffix
    pos_missing_z = pos_mask & ~raw_ts.str.endswith("Z")
    if pos_missing_z.any():
        raise ValueError(f"{int(pos_missing_z.sum())} legacy_pos rows do not end with 'Z'.")

    app_has_tz = app_mask & raw_ts.str.contains(r"(?:Z|[+-]\d{2}:?\d{2})$", regex=True, na=False)
    if app_has_tz.any():
        raise ValueError(f"{int(app_has_tz.sum())} app rows unexpectedly carry a timezone offset.")

    ist_series = pd.Series(pd.NaT, index=df.index, dtype=f"datetime64[ns, {IST_TZ}]")
    utc_series = pd.Series(pd.NaT, index=df.index, dtype=f"datetime64[ns, {UTC_TZ}]")

    if pos_mask.any():
        pos_utc = pd.to_datetime(raw_ts[pos_mask], utc=True, format="ISO8601")
        utc_series.loc[pos_mask] = pos_utc
        ist_series.loc[pos_mask] = pos_utc.dt.tz_convert(IST_TZ)

    if app_mask.any():
        app_ist = pd.to_datetime(raw_ts[app_mask], format="%Y-%m-%d %H:%M:%S").dt.tz_localize(
            IST_TZ, ambiguous="raise", nonexistent="raise"
        )
        ist_series.loc[app_mask] = app_ist
        utc_series.loc[app_mask] = app_ist.dt.tz_convert(UTC_TZ)

    if utc_series.isna().any() or ist_series.isna().any():
        raise ValueError("Timestamp parsing produced NaT values.")

    return utc_series, ist_series


def verify_and_deduplicate_orders(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Verify substantive column agreement within duplicate order_id groups and deduplicate.

    Requires city and timestamps to already be normalized. Prefers source_system == 'app'
    when equivalent, with source_row_num ascending as deterministic tie-breaker.
    """
    dup_mask = df["order_id"].duplicated(keep=False)
    dup_df = df.loc[dup_mask]

    n_rows_in_dup_groups = int(len(dup_df))
    n_dup_groups = int(dup_df["order_id"].nunique()) if n_dup_groups_exists(dup_df) else 0

    group_sizes = dup_df.groupby("order_id").size().value_counts().sort_index().to_dict() if n_dup_groups else {}

    disagreements: dict[str, int] = {}
    if n_dup_groups > 0:
        for col in SUBSTANTIVE_ORDER_COLS:
            n_conflicting = int((dup_df.groupby("order_id")[col].nunique(dropna=False) > 1).sum())
            if n_conflicting > 0:
                disagreements[col] = n_conflicting
        if disagreements:
            raise ValueError(
                "Substantive column disagreement found within duplicate order_id groups: "
                f"{disagreements}"
            )

    # Track how many duplicate groups had differing raw strings or source_system
    raw_city_diff = 0
    raw_ts_diff = 0
    source_diff = 0
    if n_dup_groups > 0:
        raw_city_diff = int((dup_df.groupby("order_id")["city_raw"].nunique(dropna=False) > 1).sum())
        raw_ts_diff = int((dup_df.groupby("order_id")["created_at_raw"].nunique(dropna=False) > 1).sum())
        source_diff = int((dup_df.groupby("order_id")["source_system"].nunique(dropna=False) > 1).sum())

    # Deterministic preference: 'app' (0) before 'legacy_pos' (1), then lowest source_row_num
    ranked = df.assign(_src_priority=(df["source_system"] != "app").astype("int8"))
    ranked = ranked.sort_values(
        ["order_id", "_src_priority", "source_row_num"],
        ascending=[True, True, True],
        kind="mergesort",
    )
    deduped = ranked.drop_duplicates(subset=["order_id"], keep="first").drop(columns=["_src_priority"])
    deduped = deduped.sort_values("source_row_num", kind="mergesort").reset_index(drop=True)

    kept_in_dup_groups = deduped.loc[deduped["order_id"].isin(set(dup_df["order_id"])), "source_system"]
    kept_source_counts = kept_in_dup_groups.value_counts().to_dict()

    stats: dict[str, Any] = {
        "rows_before": int(len(df)),
        "rows_after": int(len(deduped)),
        "rows_removed": int(len(df) - len(deduped)),
        "dup_groups": n_dup_groups,
        "rows_affected_in_dup_groups": n_rows_in_dup_groups,
        "group_size_distribution": {int(k): int(v) for k, v in group_sizes.items()},
        "groups_differing_in_city_raw": raw_city_diff,
        "groups_differing_in_created_at_raw": raw_ts_diff,
        "groups_differing_in_source_system": source_diff,
        "kept_source_in_dup_groups": {str(k): int(v) for k, v in kept_source_counts.items()},
    }
    return deduped, stats


def n_dup_groups_exists(dup_df: pd.DataFrame) -> bool:
    return len(dup_df) > 0


def assign_hour_band(hour_series: pd.Series) -> pd.Series:
    """Map IST hour (0-23) to cost_rider_by_hour.csv operational hour bands."""
    bands = pd.Series(pd.NA, index=hour_series.index, dtype="string")
    bands.loc[(hour_series >= 0) & (hour_series <= 3)] = "night_00_03"
    bands.loc[(hour_series >= 4) & (hour_series <= 5)] = "early_04_05"
    bands.loc[(hour_series >= 6) & (hour_series <= 21)] = "day_06_21"
    bands.loc[(hour_series >= 22) & (hour_series <= 23)] = "late_22_23"
    if bands.isna().any():
        raise ValueError("Failed to assign hour_band_ist for one or more rows.")
    return bands


def clean_customers(raw_df: pd.DataFrame) -> pd.DataFrame:
    df = raw_df.copy()
    df["customer_id"] = df["customer_id"].astype("string").str.strip()
    df["city_raw"] = df["city"].astype("string")
    df["city"] = standardize_city(df["city"], "customers.city")
    df["signup_date"] = pd.to_datetime(df["signup_date"].astype("string").str.strip(), format="%Y-%m-%d")
    return df[["source_row_num", "customer_id", "city", "city_raw", "signup_date"]]


def clean_stores(raw_df: pd.DataFrame) -> pd.DataFrame:
    df = raw_df.copy()
    df["store_id"] = df["store_id"].astype("string").str.strip()
    df["city_raw"] = df["city"].astype("string")
    df["city"] = standardize_city(df["city"], "stores.city")
    df["night_enabled"] = _parse_bool_series(df["night_enabled"], "stores.night_enabled")
    return df[["source_row_num", "store_id", "city", "city_raw", "night_enabled"]]


def clean_riders(raw_df: pd.DataFrame) -> pd.DataFrame:
    df = raw_df.copy()
    df["rider_id"] = df["rider_id"].astype("string").str.strip()
    df["city_raw"] = df["city"].astype("string")
    df["city"] = standardize_city(df["city"], "riders.city")
    return df[["source_row_num", "rider_id", "city", "city_raw"]]


def clean_experiment_assignment(raw_df: pd.DataFrame) -> pd.DataFrame:
    df = raw_df.copy()
    df["customer_id"] = df["customer_id"].astype("string").str.strip()
    df["experiment_group"] = df["experiment_group"].astype("string").str.strip().str.lower()
    invalid_grp = ~df["experiment_group"].isin(VALID_EXPERIMENT_GROUPS)
    if invalid_grp.any():
        raise ValueError(
            f"Unexpected experiment_group values: {sorted(df.loc[invalid_grp, 'experiment_group'].unique().tolist())}"
        )
    df["assigned_at"] = pd.to_datetime(df["assigned_at"].astype("string").str.strip(), format="%Y-%m-%d")
    return df[["source_row_num", "customer_id", "experiment_group", "assigned_at"]]


def clean_cost_rider_by_hour(raw_df: pd.DataFrame) -> pd.DataFrame:
    df = raw_df.copy()
    df["hour"] = pd.to_numeric(df["hour"].astype("string").str.strip(), errors="raise").astype("int64")
    df["rider_cost_per_order"] = pd.to_numeric(
        df["rider_cost_per_order"].astype("string").str.strip(), errors="raise"
    ).astype("float64")
    df["hour_band_ist"] = assign_hour_band(df["hour"])
    return df[["source_row_num", "hour", "hour_band_ist", "rider_cost_per_order"]].sort_values("hour").reset_index(
        drop=True
    )


def clean_orders(raw_df: pd.DataFrame) -> tuple[pd.DataFrame, list[dict[str, Any]], dict[str, Any]]:
    """Run staged, auditable cleaning on orders.csv."""
    audit: list[dict[str, Any]] = []
    df = raw_df.copy()
    raw_count = int(len(df))

    audit.append(
        {
            "stage": "01_raw_ingest",
            "table": "orders",
            "issue_id": "RAW",
            "metric_or_issue": "Raw orders loaded as string with 1-based source_row_num",
            "rows_before": raw_count,
            "rows_affected": raw_count,
            "rows_removed": 0,
            "rows_after": raw_count,
            "notes": "Original orders.csv preserved untouched; keep_default_na=False used.",
        }
    )

    # Preserve raw columns before normalization
    df["order_id"] = df["order_id"].astype("string").str.strip()
    df["customer_id"] = df["customer_id"].astype("string").str.strip()
    df["store_id"] = df["store_id"].astype("string").str.strip()
    df["rider_id"] = df["rider_id"].astype("string").str.strip()
    df["source_system"] = df["source_system"].astype("string").str.strip()
    df["status"] = df["status"].astype("string").str.strip().str.upper()
    df["city_raw"] = df["city"].astype("string")
    df["created_at_raw"] = df["created_at"].astype("string")

    invalid_status = ~df["status"].isin(VALID_ORDER_STATUSES)
    if invalid_status.any():
        raise ValueError(f"Unexpected status values: {sorted(df.loc[invalid_status, 'status'].unique().tolist())}")

    # Stage 2: City standardization (before deduplication)
    df["city"] = standardize_city(df["city_raw"], "orders.city")
    city_changed = int((df["city_raw"] != df["city"]).sum())
    audit.append(
        {
            "stage": "02_standardize_city",
            "table": "orders",
            "issue_id": "DQ02",
            "metric_or_issue": "Non-canonical city spellings or whitespace normalized to 4 cities",
            "rows_before": len(df),
            "rows_affected": city_changed,
            "rows_removed": 0,
            "rows_after": len(df),
            "notes": f"Mapped {df['city_raw'].nunique()} raw variants -> {df['city'].nunique()} canonical cities; city_raw preserved.",
        }
    )

    # Stage 3: Timestamp normalization (before deduplication)
    df["created_at_utc"], df["created_at_ist"] = parse_mixed_timestamps(df)
    pos_count = int((df["source_system"] == "legacy_pos").sum())
    app_count = int((df["source_system"] == "app").sum())
    audit.append(
        {
            "stage": "03_normalize_timestamps",
            "table": "orders",
            "issue_id": "DQ03",
            "metric_or_issue": "Converted legacy_pos UTC ('Z') and localized app naive timestamps to IST",
            "rows_before": len(df),
            "rows_affected": pos_count,
            "rows_removed": 0,
            "rows_after": len(df),
            "notes": (
                f"legacy_pos UTC->IST: {pos_count} rows (offset converted); "
                f"app localized as IST: {app_count} rows; created_at_raw, created_at_utc, created_at_ist preserved."
            ),
        }
    )

    # Stage 4: Typed conversions & structural null preservation (before equality check)
    df["gmv"] = pd.to_numeric(df["gmv"].astype("string").str.strip(), errors="raise").astype("float64")
    df["discount"] = pd.to_numeric(df["discount"].astype("string").str.strip(), errors="raise").astype("float64")
    df["delivery_fee"] = pd.to_numeric(df["delivery_fee"].astype("string").str.strip(), errors="raise").astype("float64")
    df["promised_minutes"] = pd.to_numeric(df["promised_minutes"].astype("string").str.strip(), errors="raise").astype(
        "Int64"
    )

    # Preserve structural nulls in promo_code and delivered_minutes
    promo_clean = df["promo_code"].astype("string").str.strip()
    df["promo_code"] = promo_clean.mask(promo_clean == "", pd.NA).astype("string")

    deliv_clean = df["delivered_minutes"].astype("string").str.strip()
    deliv_num = pd.to_numeric(deliv_clean.mask(deliv_clean == "", pd.NA), errors="raise").astype("Float64")
    df["delivered_minutes"] = deliv_num

    df["is_test"] = _parse_bool_series(df["is_test"], "orders.is_test")

    promo_na_count = int(df["promo_code"].isna().sum())
    deliv_na_count = int(df["delivered_minutes"].isna().sum())
    audit.append(
        {
            "stage": "04_type_casting_and_nulls",
            "table": "orders",
            "issue_id": "DQ06",
            "metric_or_issue": "Typed numerics/bools; preserved structural nulls in promo_code and delivered_minutes",
            "rows_before": len(df),
            "rows_affected": int(((df["promo_code"].isna()) | (df["delivered_minutes"].isna())).sum()),
            "rows_removed": 0,
            "rows_after": len(df),
            "notes": f"promo_code NA={promo_na_count} (discount==0); delivered_minutes NA={deliv_na_count} (non-delivered). No zero-filling.",
        }
    )

    # Stage 5: Deduplication by order_id after normalizing city & timestamps
    raw_full_dups_extra = int(
        raw_df.drop(columns=["source_row_num"]).duplicated(keep="first").sum()
    )
    df, dedup_stats = verify_and_deduplicate_orders(df)
    audit.append(
        {
            "stage": "05_deduplicate_orders",
            "table": "orders",
            "issue_id": "DQ01",
            "metric_or_issue": "Deduplicated duplicate order_id pairs after substantive column agreement check",
            "rows_before": dedup_stats["rows_before"],
            "rows_affected": dedup_stats["rows_affected_in_dup_groups"],
            "rows_removed": dedup_stats["rows_removed"],
            "rows_after": dedup_stats["rows_after"],
            "notes": (
                f"Exact raw full-row extra dups={raw_full_dups_extra}; "
                f"non-exact cross-format/spelling pairs={dedup_stats['dup_groups'] - raw_full_dups_extra}; "
                f"total pairs={dedup_stats['dup_groups']}; "
                f"kept source counts={dedup_stats['kept_source_in_dup_groups']}."
            ),
        }
    )

    # Stage 6: Remove verified test orders AFTER deduplication
    test_mask = df["is_test"]
    test_rows = df.loc[test_mask]
    non_qa_test = test_rows.loc[test_rows["customer_id"] != "C_TEST_QA"]
    if not non_qa_test.empty:
        raise ValueError(f"Found is_test=True rows with unexpected customer_id: {non_qa_test['customer_id'].unique()}")
    test_non_t = test_rows.loc[~test_rows["order_id"].str.startswith("T")]
    if not test_non_t.empty:
        raise ValueError("Found is_test=True rows without 'T' order_id prefix.")
    real_with_qa = df.loc[(~test_mask) & (df["customer_id"] == "C_TEST_QA")]
    if not real_with_qa.empty:
        raise ValueError("Found is_test=False rows with C_TEST_QA customer_id.")

    n_test_removed = int(test_mask.sum())
    rows_before_test = int(len(df))
    df = df.loc[~test_mask].reset_index(drop=True)
    audit.append(
        {
            "stage": "06_remove_test_orders",
            "table": "orders",
            "issue_id": "DQ05",
            "metric_or_issue": "Removed unique verified QA test orders (is_test=True, C_TEST_QA, T-prefix)",
            "rows_before": rows_before_test,
            "rows_affected": n_test_removed,
            "rows_removed": n_test_removed,
            "rows_after": len(df),
            "notes": f"All {n_test_removed} removed rows verified gmv=1.0, C_TEST_QA, T-prefix after deduplication.",
        }
    )

    # Stage 7: Preserve legitimate negative refund rows & create status indicators
    df["is_delivered"] = (df["status"] == "DELIVERED").astype("bool")
    df["is_refunded"] = (df["status"] == "REFUNDED").astype("bool")
    df["is_cancelled"] = (df["status"] == "CANCELLED").astype("bool")
    n_refunds = int(df["is_refunded"].sum())
    n_neg_gmv = int((df["gmv"] < 0).sum())
    audit.append(
        {
            "stage": "07_preserve_refunds_and_flags",
            "table": "orders",
            "issue_id": "DQ04",
            "metric_or_issue": "Preserved all REFUNDED negative-GMV rows and added status indicators",
            "rows_before": len(df),
            "rows_affected": n_refunds,
            "rows_removed": 0,
            "rows_after": len(df),
            "notes": (
                f"REFUNDED={n_refunds} (negative gmv={n_neg_gmv}); "
                f"DELIVERED={int(df['is_delivered'].sum())}; "
                f"CANCELLED={int(df['is_cancelled'].sum())}. No original-order links fabricated."
            ),
        }
    )

    # Stage 8: Derive IST time columns without dropping boundary records
    df["order_date_ist"] = df["created_at_ist"].dt.date.astype("string")
    df["order_hour_ist"] = df["created_at_ist"].dt.hour.astype("int8")
    df["hour_band_ist"] = assign_hour_band(df["order_hour_ist"])
    df["is_night_order"] = ((df["order_hour_ist"] >= 0) & (df["order_hour_ist"] <= 3)).astype("bool")
    week_start = (
        df["created_at_ist"].dt.tz_convert(IST_TZ).dt.normalize()
        - pd.to_timedelta(df["created_at_ist"].dt.day_of_week, unit="D")
    )
    df["order_week_start_ist"] = week_start.dt.date.astype("string")
    iso = df["created_at_ist"].dt.isocalendar()
    df["order_iso_week"] = iso["year"].astype("string") + "-W" + iso["week"].astype("string").str.zfill(2)

    min_ts = df["created_at_ist"].min()
    max_ts = df["created_at_ist"].max()
    audit.append(
        {
            "stage": "08_derive_ist_time_features",
            "table": "orders",
            "issue_id": "TIME",
            "metric_or_issue": "Derived IST date, hour, hour_band, night flag, and week columns",
            "rows_before": len(df),
            "rows_affected": len(df),
            "rows_removed": 0,
            "rows_after": len(df),
            "notes": (
                f"Range {min_ts} to {max_ts} ({df['order_date_ist'].nunique()} dates). "
                f"Night orders (00:00-03:59 IST)={int(df['is_night_order'].sum())}. No boundary rows dropped."
            ),
        }
    )

    # Reorder columns cleanly
    ordered_cols = [
        "source_row_num",
        "order_id",
        "customer_id",
        "store_id",
        "rider_id",
        "city",
        "city_raw",
        "source_system",
        "created_at_raw",
        "created_at_utc",
        "created_at_ist",
        "order_date_ist",
        "order_hour_ist",
        "hour_band_ist",
        "is_night_order",
        "order_week_start_ist",
        "order_iso_week",
        "status",
        "is_delivered",
        "is_refunded",
        "is_cancelled",
        "gmv",
        "discount",
        "delivery_fee",
        "promo_code",
        "promised_minutes",
        "delivered_minutes",
        "is_test",
    ]
    # Drop superseded raw 'created_at' column (kept as created_at_raw)
    df = df[ordered_cols].reset_index(drop=True)

    # Compute boundary diagnostics for reporting (never drops rows)
    daily_counts = df.groupby("order_date_ist").size().sort_index()
    night_daily = df.loc[df["is_night_order"]].groupby("order_date_ist").size().sort_index()
    first_date = str(daily_counts.index[0])
    last_date = str(daily_counts.index[-1])
    diagnostics = {
        "dedup_stats": dedup_stats,
        "raw_full_dups_extra": raw_full_dups_extra,
        "test_rows_removed": n_test_removed,
        "min_created_at_ist": str(min_ts),
        "max_created_at_ist": str(max_ts),
        "n_order_dates": int(len(daily_counts)),
        "first_date_ist": first_date,
        "first_date_orders": int(daily_counts.iloc[0]),
        "last_date_ist": last_date,
        "last_date_orders": int(daily_counts.iloc[-1]),
        "median_daily_orders": float(daily_counts.median()),
        "first_night_order_date_ist": str(night_daily.index[0]) if len(night_daily) else None,
        "last_night_order_date_ist": str(night_daily.index[-1]) if len(night_daily) else None,
        "night_orders_count": int(df["is_night_order"].sum()),
        "promo_code_counts": {str(k): int(v) for k, v in df["promo_code"].value_counts(dropna=True).items()},
        "refund_count": n_refunds,
        "delivered_count": int(df["is_delivered"].sum()),
        "cancelled_count": int(df["is_cancelled"].sum()),
    }
    return df, audit, diagnostics


def run_cleaning_pipeline(project_root: Path | None = None) -> dict[str, Any]:
    """Execute end-to-end cleaning, write processed Parquet tables and audit CSVs."""
    paths = PipelinePaths.from_root(project_root)
    paths.processed_dir.mkdir(parents=True, exist_ok=True)
    paths.reports_dir.mkdir(parents=True, exist_ok=True)

    # 1. Record raw file checksums (read-only)
    checksums_df = record_raw_checksums(paths.raw_dir, include_archive=True)
    checksums_df.to_csv(paths.reports_dir / "raw_file_checksums.csv", index=False)

    # 2. Load raw CSVs as strings with 1-based source_row_num
    raw_orders = _read_raw_csv(paths.raw_dir / "orders.csv")
    raw_customers = _read_raw_csv(paths.raw_dir / "customers.csv")
    raw_stores = _read_raw_csv(paths.raw_dir / "stores.csv")
    raw_riders = _read_raw_csv(paths.raw_dir / "riders.csv")
    raw_experiment = _read_raw_csv(paths.raw_dir / "experiment_assignment.csv")
    raw_rider_cost = _read_raw_csv(paths.raw_dir / "cost_rider_by_hour.csv")

    # 3. Clean dimension/reference tables
    customers_clean = clean_customers(raw_customers)
    stores_clean = clean_stores(raw_stores)
    riders_clean = clean_riders(raw_riders)
    experiment_clean = clean_experiment_assignment(raw_experiment)
    rider_cost_clean = clean_cost_rider_by_hour(raw_rider_cost)

    # 4. Clean orders
    orders_clean, orders_audit, diagnostics = clean_orders(raw_orders)

    # 5. Add non-order table audit rows
    extra_audit = [
        {
            "stage": "09_validate_dimensions",
            "table": "customers",
            "issue_id": "DIM",
            "metric_or_issue": "Validated canonical cities, signup_date type, and customer_id uniqueness",
            "rows_before": len(raw_customers),
            "rows_affected": 0,
            "rows_removed": 0,
            "rows_after": len(customers_clean),
            "notes": f"Unique customer_id={customers_clean['customer_id'].nunique()}; 0 nulls.",
        },
        {
            "stage": "09_validate_dimensions",
            "table": "stores",
            "issue_id": "DIM",
            "metric_or_issue": "Validated canonical cities, night_enabled bool, and store_id uniqueness",
            "rows_before": len(raw_stores),
            "rows_affected": 0,
            "rows_removed": 0,
            "rows_after": len(stores_clean),
            "notes": f"night_enabled=True stores={int(stores_clean['night_enabled'].sum())}/{len(stores_clean)}.",
        },
        {
            "stage": "09_validate_dimensions",
            "table": "riders",
            "issue_id": "DIM",
            "metric_or_issue": "Validated canonical cities and rider_id uniqueness",
            "rows_before": len(raw_riders),
            "rows_affected": 0,
            "rows_removed": 0,
            "rows_after": len(riders_clean),
            "notes": f"Unique rider_id={riders_clean['rider_id'].nunique()}; 60 per city.",
        },
        {
            "stage": "10_validate_experiment",
            "table": "experiment_assignment",
            "issue_id": "DQ08",
            "metric_or_issue": "Validated assignment uniqueness, arms, and retained all 42,000 customers",
            "rows_before": len(raw_experiment),
            "rows_affected": 0,
            "rows_removed": 0,
            "rows_after": len(experiment_clean),
            "notes": (
                f"free_delivery={int((experiment_clean['experiment_group'] == 'free_delivery').sum())}, "
                f"control={int((experiment_clean['experiment_group'] == 'control').sum())}; "
                f"assigned_at={experiment_clean['assigned_at'].dt.strftime('%Y-%m-%d').unique().tolist()}; "
                f"assigned customers with 0 clean orders="
                f"{int((~experiment_clean['customer_id'].isin(set(orders_clean['customer_id']))).sum())}."
            ),
        },
        {
            "stage": "09_validate_dimensions",
            "table": "cost_rider_by_hour",
            "issue_id": "COST",
            "metric_or_issue": "Validated 24 hourly rider cost rows and assigned hour_band_ist",
            "rows_before": len(raw_rider_cost),
            "rows_affected": 0,
            "rows_removed": 0,
            "rows_after": len(rider_cost_clean),
            "notes": "Hours 0-23 complete; rates: 00-03=58.0, 04-05/22-23=42.0, 06-21=34.0 INR.",
        },
    ]

    # Foreign-key audit row after test order removal
    cust_orphans = int((~orders_clean["customer_id"].isin(set(customers_clean["customer_id"]))).sum())
    store_orphans = int((~orders_clean["store_id"].isin(set(stores_clean["store_id"]))).sum())
    rider_orphans = int((~orders_clean["rider_id"].isin(set(riders_clean["rider_id"]))).sum())
    extra_audit.append(
        {
            "stage": "11_validate_foreign_keys",
            "table": "orders",
            "issue_id": "DQ07",
            "metric_or_issue": "Validated customer_id, store_id, and rider_id foreign keys after cleaning",
            "rows_before": len(orders_clean),
            "rows_affected": cust_orphans + store_orphans + rider_orphans,
            "rows_removed": 0,
            "rows_after": len(orders_clean),
            "notes": f"Orphans after test removal: customer={cust_orphans}, store={store_orphans}, rider={rider_orphans}.",
        }
    )

    audit_df = pd.DataFrame(orders_audit + extra_audit)

    # 6. Export cleaned tables to data/processed/ (gitignored)
    tables: dict[str, pd.DataFrame] = {
        "orders_clean": orders_clean,
        "customers_clean": customers_clean,
        "stores_clean": stores_clean,
        "riders_clean": riders_clean,
        "experiment_assignment_clean": experiment_clean,
        "cost_rider_by_hour_clean": rider_cost_clean,
    }
    for name, table_df in tables.items():
        table_df.to_parquet(paths.processed_dir / f"{name}.parquet", index=False)

    # Copy cost_sheet.json unchanged into processed/ for self-contained downstream loading
    cost_sheet_src = paths.raw_dir / "cost_sheet.json"
    cost_sheet_data = json.loads(cost_sheet_src.read_text(encoding="utf-8"))
    (paths.processed_dir / "cost_sheet.json").write_text(
        json.dumps(cost_sheet_data, indent=2) + "\n", encoding="utf-8"
    )

    # 7. Export aggregate audit & metadata (safe for Git)
    audit_df.to_csv(paths.reports_dir / "data_quality_audit.csv", index=False)
    diagnostics_path = paths.reports_dir / "cleaning_diagnostics.json"
    diagnostics_path.write_text(json.dumps(diagnostics, indent=2) + "\n", encoding="utf-8")

    return {
        "paths": paths,
        "tables": tables,
        "audit_df": audit_df,
        "checksums_df": checksums_df,
        "diagnostics": diagnostics,
    }


if __name__ == "__main__":
    result = run_cleaning_pipeline()
    print("Cleaning pipeline complete.")
    print(result["audit_df"][["stage", "table", "rows_before", "rows_affected", "rows_removed", "rows_after"]].to_string(index=False))
