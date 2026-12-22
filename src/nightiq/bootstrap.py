"""Automated, SHA-256-verified dataset & DuckDB bootstrap for fresh cloud deploys.

Used by app.py on Streamlit Community Cloud (or any fresh clone without
data/processed/nightiq.duckdb). Downloads the official Zippto Night Owl v1.1
archive, validates recorded SHA-256 checksums for both the archive and every
underlying data/cost file, extracts safely, and reuses the canonical cleaning,
database-building, and financial SQL view pipelines.
"""

from __future__ import annotations

import os
import threading
import zipfile
from pathlib import Path

import requests

from nightiq.data_cleaning import PipelinePaths, compute_sha256, run_cleaning_pipeline
from nightiq.database import DB_FILENAME, build_database, validate_database
from nightiq.financials import install_financial_views

OFFICIAL_V1_1_URL = (
    "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip"
)
OFFICIAL_V1_1_DIRNAME = "zippto_night_owl_v1.1"
OFFICIAL_V1_1_ZIP_SHA256 = "51695f151f550dbf3268389acac242c2fae7973002977125c353b34df342946e"

EXPECTED_DATA_FILE_SHA256: dict[str, str] = {
    "cost_rider_by_hour.csv": "4f8ba6517b8b0ee5b9c973fd2251528237cc6de68f49ccd79a35f2b010ec9340",
    "cost_sheet.json": "fc6edd8559a59e517c8d1db386a632f9e3e6b2519b9c3c671a541ebe90a920e7",
    "customers.csv": "27f8a912c85715843d158ba13d9fd1bff4f69c5de262e88b216a5da3da02323a",
    "experiment_assignment.csv": "93f293de82d980d78f0d2a9793a25604db3c3939819ba5575467c3433e50a721",
    "orders.csv": "edc4f4fe34450a0651fdc2e34a60a2aca5d440c7de36e5461391f58b191b643a",
    "riders.csv": "08f1467ad0ae74ebe0b993a83b5646badde1343a4dbf73bbf1af531f36f2bfa9",
    "stores.csv": "1cb786716e2d85a68eefa7f1b2af90df827f821b33f6dbe6423703759534adfc",
}

_BOOTSTRAP_LOCK = threading.Lock()


def _verify_extracted_files(raw_dir: Path) -> None:
    for filename, expected_hash in EXPECTED_DATA_FILE_SHA256.items():
        fp = raw_dir / filename
        if not fp.is_file():
            raise FileNotFoundError(f"Expected dataset file missing after extraction: {fp}")
        actual_hash = compute_sha256(fp)
        if actual_hash != expected_hash:
            raise ValueError(
                f"SHA-256 mismatch for {filename}: expected {expected_hash}, got {actual_hash}"
            )


def _safe_extract_zip(zip_path: Path, dest_dir: Path) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_resolved = dest_dir.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            target = (dest_resolved / member.filename).resolve()
            if not str(target).startswith(str(dest_resolved)):
                raise ValueError(f"Unsafe zip member path blocked: {member.filename}")
        zf.extractall(dest_resolved)


def _download_v1_1_archive(url: str, zip_path: Path, timeout_sec: int = 120) -> None:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_zip = zip_path.with_suffix(".zip.tmp")
    with requests.get(url, stream=True, timeout=timeout_sec) as resp:
        resp.raise_for_status()
        with tmp_zip.open("wb") as fh:
            for chunk in resp.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    fh.write(chunk)
    actual_hash = compute_sha256(tmp_zip)
    if actual_hash != OFFICIAL_V1_1_ZIP_SHA256:
        tmp_zip.unlink(missing_ok=True)
        raise ValueError(
            f"Downloaded archive SHA-256 mismatch: expected {OFFICIAL_V1_1_ZIP_SHA256}, got {actual_hash}"
        )
    tmp_zip.replace(zip_path)


def ensure_database_ready(
    project_root: Path | None = None,
    dataset_url: str | None = None,
) -> Path:
    """Ensure cleaned Parquet, DuckDB database, and canonical financial views exist.

    Thread-safe and idempotent: returns immediately if nightiq.duckdb is already built.
    """
    paths = PipelinePaths.from_root(project_root)
    db_path = paths.processed_dir / DB_FILENAME
    if db_path.is_file():
        return db_path

    with _BOOTSTRAP_LOCK:
        # Re-check after acquiring lock (avoid duplicate work across concurrent sessions)
        if db_path.is_file():
            return db_path

        raw_root = paths.project_root / "data" / "raw"
        v11_dir = raw_root / OFFICIAL_V1_1_DIRNAME
        v11_zip = raw_root / f"{OFFICIAL_V1_1_DIRNAME}.zip"
        url = dataset_url or os.getenv("NIGHTIQ_DATASET_URL") or OFFICIAL_V1_1_URL

        # 1. Reuse already-extracted raw files if verified; else download & verify archive
        if not (v11_dir / "orders.csv").is_file() and not (raw_root / "zippto_night_owl_v1" / "orders.csv").is_file():
            if not v11_zip.is_file() or compute_sha256(v11_zip) != OFFICIAL_V1_1_ZIP_SHA256:
                _download_v1_1_archive(url, v11_zip)
            _safe_extract_zip(v11_zip, v11_dir)
            _verify_extracted_files(v11_dir)
        elif (v11_dir / "orders.csv").is_file():
            _verify_extracted_files(v11_dir)
        else:
            _verify_extracted_files(raw_root / "zippto_night_owl_v1")

        # 2. Reuse canonical cleaning, DuckDB build, validation, and financial SQL views
        run_cleaning_pipeline(paths.project_root)
        build_database(paths.project_root)
        validate_database(paths.project_root, strict=True)
        install_financial_views(paths.project_root)
        return db_path
