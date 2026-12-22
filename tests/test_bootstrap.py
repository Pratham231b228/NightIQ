"""Tests for SHA-256 verified fresh-environment bootstrap (Day 4, Session 4)."""

from __future__ import annotations

import math
import shutil
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from nightiq.bootstrap import (
    EXPECTED_DATA_FILE_SHA256,
    OFFICIAL_V1_1_DIRNAME,
    OFFICIAL_V1_1_ZIP_SHA256,
    _verify_extracted_files,
    ensure_database_ready,
)
from nightiq.dashboard_queries import DashboardFilters, open_readonly_connection, query_kpis
from nightiq.data_cleaning import compute_sha256


def test_local_v1_1_archive_matches_recorded_sha256() -> None:
    zip_path = PROJECT_ROOT / "data" / "raw" / f"{OFFICIAL_V1_1_DIRNAME}.zip"
    assert zip_path.is_file()
    assert compute_sha256(zip_path) == OFFICIAL_V1_1_ZIP_SHA256
    _verify_extracted_files(PROJECT_ROOT / "data" / "raw" / OFFICIAL_V1_1_DIRNAME)


def test_verify_extracted_files_rejects_corruption(tmp_path: Path) -> None:
    bad_dir = tmp_path / "corrupt"
    bad_dir.mkdir()
    for name in EXPECTED_DATA_FILE_SHA256:
        (bad_dir / name).write_text("corrupted", encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        _verify_extracted_files(bad_dir)


def test_fresh_cold_boot_builds_db_and_matches_baseline_metrics(tmp_path: Path) -> None:
    # Simulate fresh cloud container with ONLY the verified v1.1 archive (no processed/ or DB!)
    raw_dir = tmp_path / "data" / "raw"
    raw_dir.mkdir(parents=True)
    src_zip = PROJECT_ROOT / "data" / "raw" / f"{OFFICIAL_V1_1_DIRNAME}.zip"
    shutil.copy2(src_zip, raw_dir / src_zip.name)

    db_path = ensure_database_ready(project_root=tmp_path)
    assert db_path.is_file()

    con = open_readonly_connection(tmp_path)
    try:
        # All 16 weeks delivered orders
        all_kpis = query_kpis(con, DashboardFilters(hour_bands=(), date_start="2026-08-03", date_end="2026-11-22"))
        assert all_kpis["delivered_orders"] == 316_981

        # Post-launch night orders baseline metrics
        night_kpis = query_kpis(con, DashboardFilters(hour_bands=("night_00_03",), date_start="2026-09-28", date_end="2026-11-22"))
        assert night_kpis["delivered_orders"] == 29_343
        assert math.isclose(night_kpis["aov"], 475.08, abs_tol=0.01)
        assert math.isclose(night_kpis["allocated_cm_per_order"], -21.52, abs_tol=0.01)
        assert math.isclose(night_kpis["repeat_rate_pct"], 85.72, abs_tol=0.01)
    finally:
        con.close()
