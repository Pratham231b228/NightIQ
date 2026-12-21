"""Tests verifying all 12 official business-question answers against DuckDB."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import duckdb
import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from nightiq.business_questions import run_all_business_questions
from nightiq.data_cleaning import IST_TZ, PipelinePaths
from nightiq.database import DB_FILENAME, _configure_timezone


@pytest.fixture(scope="module")
def bq_out() -> dict:
    return run_all_business_questions(PROJECT_ROOT)


def test_answer_table_has_all_12_questions_and_sql(bq_out: dict) -> None:
    df = bq_out["answer_df"]
    assert list(df["question_num"]) == list(range(1, 13))
    assert df["answer"].str.len().gt(0).all()
    assert df["sql_query"].str.contains("SELECT", case=False).all()


def test_key_numerical_answers_and_identities(bq_out: dict) -> None:
    r = bq_out["results"]

    # Q1: Delivered orders
    assert int(r[1].iloc[0]["delivered_orders"]) == 316_981

    # Q2: Ranking order strictly descending
    gmv_vals = r[2]["net_gmv"].tolist()
    assert gmv_vals == sorted(gmv_vals, reverse=True)
    assert r[2]["city"].tolist() == ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]

    # Q3: Night share = 29,343 / 173,726
    assert int(r[3].iloc[0]["night_delivered_orders"]) == 29_343
    assert int(r[3].iloc[0]["total_delivered_orders"]) == 173_726
    assert math.isclose(r[3].iloc[0]["night_share_pct"], 16.8904, abs_tol=1e-3)

    # Q6: Fixed night store cost = 16 * 56 * 2300 = 2,060,800
    q6 = r[6].set_index("segment")
    assert math.isclose(q6.loc["night", "night_store_cost"], 2_060_800.0, abs_tol=1e-2)
    assert math.isclose(q6.loc["day", "night_store_cost"], 0.0, abs_tol=1e-2)
    assert math.isclose(q6.loc["night", "cm_per_order"], -21.52, abs_tol=0.01)
    assert math.isclose(q6.loc["day", "cm_per_order"], 97.17, abs_tol=0.01)

    # Q7: Most negative city is Hyderabad
    assert r[7].iloc[0]["city"] == "Hyderabad"
    assert math.isclose(r[7].iloc[0]["cm_per_night_order"], -52.14, abs_tol=0.01)

    # Q8: Night repeat rate
    assert int(r[8].iloc[0]["night_customers"]) == 8_968
    assert int(r[8].iloc[0]["repeat_customers"]) == 7_687
    assert math.isclose(r[8].iloc[0]["repeat_rate_pct"], 85.7159, abs_tol=1e-3)

    # Q10 & Q11: Duplicates removed & raw UTC count
    assert int(r[10].iloc[0]["duplicate_order_rows_removed"]) == 3_702
    assert int(r[11].iloc[0]["raw_utc_rows"]) == 102_224

    # Q12: Experiment lift
    q12 = r[12].set_index("experiment_group")
    assert int(q12.loc["free_delivery", "assigned_users"]) == 21_098
    assert int(q12.loc["control", "assigned_users"]) == 20_902
    assert math.isclose(q12.loc["free_delivery", "pct_lift_vs_control"], 14.8550, abs_tol=1e-3)


def test_experiment_delivery_fee_compliance_and_boundary() -> None:
    paths = PipelinePaths.from_root(PROJECT_ROOT)
    con = duckdb.connect(str(paths.processed_dir / DB_FILENAME), read_only=True)
    try:
        _configure_timezone(con, IST_TZ)
        # Verify 0 rows at exact 04:00:00 IST
        exact_4am = int(
            con.execute(
                """
                SELECT COUNT(*) FROM orders
                WHERE EXTRACT(HOUR FROM (created_at_utc AT TIME ZONE 'Asia/Kolkata')) = 4
                  AND EXTRACT(MINUTE FROM (created_at_utc AT TIME ZONE 'Asia/Kolkata')) = 0
                  AND EXTRACT(SECOND FROM (created_at_utc AT TIME ZONE 'Asia/Kolkata')) = 0;
                """
            ).fetchone()[0]
        )
        assert exact_4am == 0

        # Verify 100% delivery-fee compliance in delivered night orders since launch
        bad_fees = int(
            con.execute(
                """
                SELECT COUNT(*) FROM v_delivered_orders
                WHERE order_date_ist >= '2026-09-28' AND is_night_order
                  AND ((experiment_group = 'free_delivery' AND delivery_fee <> 0)
                    OR (experiment_group = 'control' AND delivery_fee <> 25));
                """
            ).fetchone()[0]
        )
        assert bad_fees == 0
    finally:
        con.close()
