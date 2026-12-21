"""Validation checks for cleaned NightIQ datasets (Day 1 — Session 3)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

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
    VALID_EXPERIMENT_GROUPS,
    VALID_ORDER_STATUSES,
)


@dataclass(frozen=True)
class ValidationCheck:
    name: str
    passed: bool
    detail: str


def validate_cleaned_tables(
    tables: dict[str, pd.DataFrame],
    audit_df: pd.DataFrame | None = None,
    strict: bool = False,
) -> pd.DataFrame:
    """Run all automated data-quality validations on cleaned tables."""
    orders = tables["orders_clean"]
    customers = tables["customers_clean"]
    stores = tables["stores_clean"]
    riders = tables["riders_clean"]
    experiment = tables["experiment_assignment_clean"]
    rider_cost = tables["cost_rider_by_hour_clean"]

    checks: list[ValidationCheck] = []

    def add(name: str, condition: bool, detail: str) -> None:
        checks.append(ValidationCheck(name=name, passed=bool(condition), detail=detail))

    # 1. Row reconciliation (if audit_df provided)
    if audit_df is not None:
        raw_row = audit_df.loc[audit_df["stage"] == "01_raw_ingest", "rows_before"]
        dedup_row = audit_df.loc[audit_df["stage"] == "05_deduplicate_orders", "rows_after"]
        test_rm = audit_df.loc[audit_df["stage"] == "06_remove_test_orders", "rows_removed"]
        raw_n = int(raw_row.iloc[0]) if len(raw_row) else -1
        dedup_n = int(dedup_row.iloc[0]) if len(dedup_row) else -1
        test_n = int(test_rm.iloc[0]) if len(test_rm) else -1
        add(
            "row_reconciliation_raw_to_dedup_to_clean",
            raw_n == EXPECTED_RAW_ORDERS
            and dedup_n == EXPECTED_UNIQUE_ORDER_IDS
            and test_n == EXPECTED_UNIQUE_TEST_ORDERS
            and len(orders) == EXPECTED_CLEAN_ORDERS,
            f"raw={raw_n}, dedup={dedup_n}, test_removed={test_n}, clean={len(orders)}",
        )
    else:
        add(
            "clean_orders_row_count",
            len(orders) == EXPECTED_CLEAN_ORDERS,
            f"clean={len(orders)}, expected={EXPECTED_CLEAN_ORDERS}",
        )

    # 2. Primary key uniqueness
    add(
        "pk_orders_order_id_unique",
        orders["order_id"].notna().all() and orders["order_id"].is_unique,
        f"rows={len(orders)}, unique={orders['order_id'].nunique()}",
    )
    add(
        "pk_customers_unique",
        customers["customer_id"].notna().all()
        and customers["customer_id"].is_unique
        and len(customers) == EXPECTED_CUSTOMERS,
        f"rows={len(customers)}, unique={customers['customer_id'].nunique()}",
    )
    add(
        "pk_stores_unique",
        stores["store_id"].notna().all() and stores["store_id"].is_unique and len(stores) == 28,
        f"rows={len(stores)}, unique={stores['store_id'].nunique()}",
    )
    add(
        "pk_riders_unique",
        riders["rider_id"].notna().all() and riders["rider_id"].is_unique and len(riders) == 240,
        f"rows={len(riders)}, unique={riders['rider_id'].nunique()}",
    )
    add(
        "pk_experiment_unique_42000",
        experiment["customer_id"].notna().all()
        and experiment["customer_id"].is_unique
        and len(experiment) == EXPECTED_CUSTOMERS,
        f"rows={len(experiment)}, unique={experiment['customer_id'].nunique()}",
    )
    add(
        "pk_rider_cost_24_hours",
        len(rider_cost) == 24 and set(rider_cost["hour"].tolist()) == set(range(24)),
        f"rows={len(rider_cost)}, unique_hours={rider_cost['hour'].nunique()}",
    )

    # 3. Canonical city normalization & cross-table city agreement
    for tname, tdf in [
        ("orders_clean", orders),
        ("customers_clean", customers),
        ("stores_clean", stores),
        ("riders_clean", riders),
    ]:
        observed_cities = set(tdf["city"].dropna().unique())
        no_ws = (tdf["city"] == tdf["city"].str.strip()).all()
        add(
            f"city_canonical_{tname}",
            observed_cities == CANONICAL_CITIES and no_ws,
            f"cities={sorted(observed_cities)}, no_whitespace={no_ws}",
        )

    merged_cities = (
        orders[["order_id", "city", "customer_id", "store_id", "rider_id"]]
        .merge(customers[["customer_id", "city"]].rename(columns={"city": "cust_city"}), on="customer_id", how="left")
        .merge(stores[["store_id", "city"]].rename(columns={"city": "store_city"}), on="store_id", how="left")
        .merge(riders[["rider_id", "city"]].rename(columns={"city": "rider_city"}), on="rider_id", how="left")
    )
    city_mismatch = int(
        (
            (merged_cities["city"] != merged_cities["cust_city"])
            | (merged_cities["city"] != merged_cities["store_city"])
            | (merged_cities["city"] != merged_cities["rider_city"])
        ).sum()
    )
    add(
        "city_cross_table_consistency",
        city_mismatch == 0,
        f"cross_table_city_mismatches={city_mismatch}",
    )

    # 4. Timestamp timezone & instant equality
    utc_tz_ok = str(getattr(orders["created_at_utc"].dtype, "tz", None)) == UTC_TZ
    ist_tz_ok = str(getattr(orders["created_at_ist"].dtype, "tz", None)) == IST_TZ
    no_nat = orders["created_at_utc"].notna().all() and orders["created_at_ist"].notna().all()
    instant_eq = (orders["created_at_utc"] == orders["created_at_ist"].dt.tz_convert(UTC_TZ)).all()
    add(
        "timestamps_tz_and_instant_equality",
        utc_tz_ok and ist_tz_ok and no_nat and instant_eq,
        f"utc_tz_ok={utc_tz_ok}, ist_tz_ok={ist_tz_ok}, no_nat={no_nat}, instant_eq={instant_eq}",
    )

    # Derived IST columns match created_at_ist
    hour_ok = (orders["order_hour_ist"] == orders["created_at_ist"].dt.hour).all()
    date_ok = (orders["order_date_ist"] == orders["created_at_ist"].dt.date.astype("string")).all()
    night_ok = (orders["is_night_order"] == orders["order_hour_ist"].between(0, 3)).all()
    add(
        "derived_ist_time_columns",
        hour_ok and date_ok and night_ok,
        f"hour_ok={hour_ok}, date_ok={date_ok}, night_ok={night_ok}",
    )

    # 5. Test orders completely excluded
    no_test_flag = (~orders["is_test"]).all()
    no_qa_cust = (orders["customer_id"] != "C_TEST_QA").all()
    no_t_prefix = (~orders["order_id"].str.startswith("T")).all()
    add(
        "test_orders_removed",
        no_test_flag and no_qa_cust and no_t_prefix,
        f"no_test_flag={no_test_flag}, no_qa_cust={no_qa_cust}, no_t_prefix={no_t_prefix}",
    )

    # 6. Refund preservation & status indicator consistency
    valid_status = set(orders["status"].unique()).issubset(VALID_ORDER_STATUSES)
    status_sum_one = (
        orders["is_delivered"].astype("int8")
        + orders["is_refunded"].astype("int8")
        + orders["is_cancelled"].astype("int8")
        == 1
    ).all()
    refund_gmv_match = (orders["is_refunded"] == (orders["gmv"] < 0)).all()
    non_refund_pos = (orders.loc[~orders["is_refunded"], "gmv"] > 0).all()
    add(
        "refund_preservation_and_status_flags",
        valid_status and status_sum_one and refund_gmv_match and non_refund_pos,
        (
            f"refund_count={int(orders['is_refunded'].sum())}, "
            f"neg_gmv={int((orders['gmv'] < 0).sum())}, "
            f"mutually_exclusive={status_sum_one}, non_refund_pos={non_refund_pos}"
        ),
    )

    # 7. Structural null semantics (no indiscriminate zero-filling)
    promo_ok = (orders["promo_code"].isna() == (orders["discount"] == 0)).all()
    deliv_ok = (orders["delivered_minutes"].isna() == (~orders["is_delivered"])).all()
    deliv_pos = (orders.loc[orders["is_delivered"], "delivered_minutes"] > 0).all()
    add(
        "structural_null_semantics",
        promo_ok and deliv_ok and deliv_pos,
        f"promo_ok={promo_ok}, deliv_ok={deliv_ok}, deliv_pos={deliv_pos}",
    )

    # 8. Financial & numeric bounds
    disc_ok = (orders["discount"] >= 0).all()
    fee_ok = (orders["delivery_fee"] >= 0).all()
    promised_ok = (orders["promised_minutes"].notna() & (orders["promised_minutes"] > 0)).all()
    add(
        "numeric_bounds",
        disc_ok and fee_ok and promised_ok,
        f"disc_ok={disc_ok}, fee_ok={fee_ok}, promised_ok={promised_ok}",
    )

    # 9. Foreign-key integrity
    fk_cust = int((~orders["customer_id"].isin(set(customers["customer_id"]))).sum())
    fk_store = int((~orders["store_id"].isin(set(stores["store_id"]))).sum())
    fk_rider = int((~orders["rider_id"].isin(set(riders["rider_id"]))).sum())
    fk_exp = int((~experiment["customer_id"].isin(set(customers["customer_id"]))).sum())
    exp_arms_ok = set(experiment["experiment_group"].unique()) == VALID_EXPERIMENT_GROUPS
    add(
        "foreign_key_integrity",
        fk_cust == 0 and fk_store == 0 and fk_rider == 0 and fk_exp == 0 and exp_arms_ok,
        f"orphans(cust={fk_cust}, store={fk_store}, rider={fk_rider}, exp={fk_exp}), exp_arms_ok={exp_arms_ok}",
    )

    result_df = pd.DataFrame([c.__dict__ for c in checks])
    if strict and not result_df["passed"].all():
        failed = result_df.loc[~result_df["passed"]]
        raise AssertionError(f"Data quality validations failed:\n{failed.to_string(index=False)}")
    return result_df


def load_processed_tables(project_root: Path | None = None) -> dict[str, pd.DataFrame]:
    paths = PipelinePaths.from_root(project_root)
    names = [
        "orders_clean",
        "customers_clean",
        "stores_clean",
        "riders_clean",
        "experiment_assignment_clean",
        "cost_rider_by_hour_clean",
    ]
    return {name: pd.read_parquet(paths.processed_dir / f"{name}.parquet") for name in names}


if __name__ == "__main__":
    paths = PipelinePaths.from_root()
    tables = load_processed_tables(paths.project_root)
    audit = pd.read_csv(paths.reports_dir / "data_quality_audit.csv")
    report = validate_cleaned_tables(tables, audit_df=audit, strict=True)
    print(report.to_string(index=False))
