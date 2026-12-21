"""Automated pytest suite verifying NightIQ Session 3 data cleaning & quality."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from nightiq.data_cleaning import (
    CANONICAL_CITIES,
    EXPECTED_CLEAN_ORDERS,
    EXPECTED_CUSTOMERS,
    EXPECTED_RAW_ORDERS,
    EXPECTED_UNIQUE_ORDER_IDS,
    EXPECTED_UNIQUE_TEST_ORDERS,
    IST_TZ,
    PipelinePaths,
    UTC_TZ,
    compute_sha256,
    standardize_city,
    verify_and_deduplicate_orders,
)
from nightiq.data_validation import load_processed_tables, validate_cleaned_tables


@pytest.fixture(scope="module")
def paths() -> PipelinePaths:
    return PipelinePaths.from_root(PROJECT_ROOT)


@pytest.fixture(scope="module")
def tables(paths: PipelinePaths) -> dict[str, pd.DataFrame]:
    return load_processed_tables(paths.project_root)


@pytest.fixture(scope="module")
def audit_df(paths: PipelinePaths) -> pd.DataFrame:
    return pd.read_csv(paths.reports_dir / "data_quality_audit.csv")


def test_raw_file_checksums_unchanged(paths: PipelinePaths) -> None:
    checksums = pd.read_csv(paths.reports_dir / "raw_file_checksums.csv")
    assert len(checksums) >= 7
    for _, row in checksums.iterrows():
        target = paths.raw_dir.parent / row["relative_path"]
        assert target.is_file(), f"Missing raw file: {target}"
        assert compute_sha256(target) == row["sha256"], f"Checksum mismatch: {target}"


def test_row_reconciliation(tables: dict[str, pd.DataFrame], audit_df: pd.DataFrame) -> None:
    raw_n = int(audit_df.loc[audit_df["stage"] == "01_raw_ingest", "rows_before"].iloc[0])
    dedup_n = int(audit_df.loc[audit_df["stage"] == "05_deduplicate_orders", "rows_after"].iloc[0])
    dup_removed = int(audit_df.loc[audit_df["stage"] == "05_deduplicate_orders", "rows_removed"].iloc[0])
    test_removed = int(audit_df.loc[audit_df["stage"] == "06_remove_test_orders", "rows_removed"].iloc[0])
    clean_n = len(tables["orders_clean"])

    assert raw_n == EXPECTED_RAW_ORDERS
    assert dup_removed == EXPECTED_RAW_ORDERS - EXPECTED_UNIQUE_ORDER_IDS
    assert dedup_n == EXPECTED_UNIQUE_ORDER_IDS
    assert test_removed == EXPECTED_UNIQUE_TEST_ORDERS
    assert clean_n == EXPECTED_CLEAN_ORDERS


def test_all_validation_checks_pass(tables: dict[str, pd.DataFrame], audit_df: pd.DataFrame) -> None:
    report = validate_cleaned_tables(tables, audit_df=audit_df, strict=False)
    failed = report.loc[~report["passed"]]
    assert failed.empty, f"Failed checks:\n{failed.to_string(index=False)}"


def test_order_and_dimension_uniqueness(tables: dict[str, pd.DataFrame]) -> None:
    assert tables["orders_clean"]["order_id"].is_unique
    assert tables["customers_clean"]["customer_id"].is_unique
    assert tables["stores_clean"]["store_id"].is_unique
    assert tables["riders_clean"]["rider_id"].is_unique
    assert tables["experiment_assignment_clean"]["customer_id"].is_unique
    assert len(tables["experiment_assignment_clean"]) == EXPECTED_CUSTOMERS


def test_city_mapping_and_unit_rejection() -> None:
    sample = pd.Series(["Bengaluru", "bengaluru ", "Bangalore", "BLR", "Mumbai", "Bombay", "Gurgaon", "Hyd"])
    mapped = standardize_city(sample)
    assert set(mapped.unique()) == CANONICAL_CITIES
    with pytest.raises(ValueError, match="Unmapped city"):
        standardize_city(pd.Series(["Pune"]))


def test_timestamp_conversion_and_ist_derivation(tables: dict[str, pd.DataFrame]) -> None:
    orders = tables["orders_clean"]
    assert str(orders["created_at_utc"].dtype.tz) == UTC_TZ
    assert str(orders["created_at_ist"].dtype.tz) == IST_TZ
    assert orders["created_at_utc"].notna().all()
    assert orders["created_at_ist"].notna().all()
    assert (orders["created_at_utc"] == orders["created_at_ist"].dt.tz_convert(UTC_TZ)).all()

    pos = orders.loc[orders["source_system"] == "legacy_pos"]
    app = orders.loc[orders["source_system"] == "app"]
    assert (pos["created_at_ist"].dt.tz_convert(UTC_TZ) == pd.to_datetime(pos["created_at_raw"], utc=True, format="ISO8601")).all()
    # Verify IST is exactly +05:30 ahead of naive UTC representation for legacy_pos
    ist_naive = pos["created_at_ist"].dt.tz_localize(None)
    utc_naive = pos["created_at_utc"].dt.tz_localize(None)
    assert (ist_naive - utc_naive == pd.Timedelta(hours=5, minutes=30)).all()
    assert (app["created_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S") == app["created_at_raw"]).all()


def test_dedup_prefers_app_and_rejects_conflicts() -> None:
    ts_utc = pd.Timestamp("2026-08-03T01:39:24Z")
    ts_ist = ts_utc.tz_convert(IST_TZ)
    base = {
        "order_id": "O1",
        "customer_id": "C1",
        "store_id": "S1",
        "rider_id": "R1",
        "city": "Mumbai",
        "created_at_utc": ts_utc,
        "created_at_ist": ts_ist,
        "status": "DELIVERED",
        "gmv": 500.0,
        "discount": 0.0,
        "delivery_fee": 15.0,
        "promo_code": pd.NA,
        "promised_minutes": 10,
        "delivered_minutes": 9.0,
        "is_test": False,
    }
    equivalent = pd.DataFrame(
        [
            {**base, "source_row_num": 1, "city_raw": "Mumbai", "created_at_raw": "2026-08-03T01:39:24Z", "source_system": "legacy_pos"},
            {**base, "source_row_num": 2, "city_raw": "mumbai", "created_at_raw": "2026-08-03 07:09:24", "source_system": "app"},
        ]
    )
    deduped, stats = verify_and_deduplicate_orders(equivalent)
    assert len(deduped) == 1
    assert deduped.loc[0, "source_system"] == "app"
    assert stats["rows_removed"] == 1

    conflicting = equivalent.copy()
    conflicting.loc[1, "gmv"] = 600.0
    with pytest.raises(ValueError, match="Substantive column disagreement"):
        verify_and_deduplicate_orders(conflicting)


def test_refund_preservation_and_null_semantics(tables: dict[str, pd.DataFrame]) -> None:
    orders = tables["orders_clean"]
    assert (orders["is_refunded"] == (orders["gmv"] < 0)).all()
    assert int(orders["is_refunded"].sum()) > 0
    assert (orders["promo_code"].isna() == (orders["discount"] == 0)).all()
    assert (orders["delivered_minutes"].isna() == (~orders["is_delivered"])).all()
    assert (orders.loc[orders["is_refunded"], "delivered_minutes"].isna()).all()
    assert (orders.loc[orders["is_cancelled"], "delivered_minutes"].isna()).all()
    assert (orders.loc[orders["is_delivered"], "delivered_minutes"] > 0).all()


def test_foreign_keys_and_experiment_retention(tables: dict[str, pd.DataFrame]) -> None:
    orders = tables["orders_clean"]
    customers = tables["customers_clean"]
    stores = tables["stores_clean"]
    riders = tables["riders_clean"]
    experiment = tables["experiment_assignment_clean"]

    assert orders["customer_id"].isin(set(customers["customer_id"])).all()
    assert orders["store_id"].isin(set(stores["store_id"])).all()
    assert orders["rider_id"].isin(set(riders["rider_id"])).all()
    assert experiment["customer_id"].isin(set(customers["customer_id"])).all()
    assert len(experiment) == EXPECTED_CUSTOMERS
