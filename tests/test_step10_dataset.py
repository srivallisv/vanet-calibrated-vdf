"""Unit tests for Guide Step 10: Log the dataset.

Verifies:
- All DONE WHEN criteria from Guide Step 10:
  1. No NaN in any model input column (F = 29).
  2. Every column in the file is in the dictionary and vice versa (matches both ways).
  3. Each row can be traced to a simulation log line (20 random spot-check rows verified).
  4. The role of each ground-truth column is "ground truth", and no such column is in model inputs.
- Manifest integrity (rows, sha256 checksums).
- Label sanity (y_sybil, y_bh, y_mal consistency with scenario and attackers.csv).
"""

import hashlib
from pathlib import Path
import pandas as pd
import pytest

from src.data_dictionary import (
    DATA_COLUMNS,
    get_full_29_inputs,
    get_ground_truth_columns,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RESULTS_DIR = PROJECT_ROOT / "results"

STEP10_REFERENCE_RUNS = [
    "s01_n150_r00_m0_aS0_p000",
    "s02_n150_r00_m0_aS0_p000",
    "s03_n150_r00_m0_aS0_p000",
    "s04_n150_r00_m0_aS0_p000",
    "s05_n150_r00_m0_aS0_p000",
    "s01_n150_r20_m0_aMIX_pMIX",
    "s01_n150_r20_m1_aMIX_pMIX",
    "s01_n150_r20_m2_aMIX_pMIX",
]
EXPECTED_RUNS = STEP10_REFERENCE_RUNS


def test_ground_truth_role_and_isolation():
    """Verify that every ground truth column has role 'ground_truth' and none is a model input."""
    full29 = get_full_29_inputs()
    assert len(full29) == 29, f"Expected 29 model inputs, got {len(full29)}"

    gt_cols_by_group = [c for c in DATA_COLUMNS if c.group == "Ground truth"]
    assert len(gt_cols_by_group) >= 5, "Expected at least 5 ground truth columns"

    for col in gt_cols_by_group:
        assert col.role == "ground_truth", (
            f"Ground truth column '{col.name}' has role '{col.role}', expected 'ground_truth'"
        )
        assert col.name not in full29, (
            f"Ground truth column '{col.name}' leaked into 29 model inputs!"
        )


def test_manifest_and_files_exist():
    """Verify manifest.csv contains at least the 8 Step 10 reference runs,
    that run_ids are unique, and every manifest row has its parquet and csv file."""
    manifest_path = DATA_DIR / "manifest.csv"
    assert manifest_path.is_file(), "data/manifest.csv is missing"

    df_manifest = pd.read_csv(manifest_path)
    assert len(df_manifest) >= len(STEP10_REFERENCE_RUNS), (
        f"Expected at least {len(STEP10_REFERENCE_RUNS)} runs in manifest, got {len(df_manifest)}"
    )
    assert df_manifest["run_id"].is_unique, "Duplicate run_id entries found in manifest.csv!"

    manifest_runs = set(df_manifest["run_id"])
    missing_ref = set(STEP10_REFERENCE_RUNS) - manifest_runs
    assert not missing_ref, f"Manifest is missing Step 10 reference runs: {missing_ref}"

    for _, row in df_manifest.iterrows():
        run_id = row["run_id"]
        p_path = DATA_DIR / f"{run_id}.parquet"
        c_path = DATA_DIR / f"{run_id}.csv"
        assert p_path.is_file(), f"Missing Parquet file {p_path} for manifest run {run_id}"
        assert c_path.is_file(), f"Missing CSV file {c_path} for manifest run {run_id}"


def test_schema_matches_dictionary_both_ways():
    """Verify every column in the data files is in data_dictionary.csv and vice versa."""
    doc_dict_path = PROJECT_ROOT / "docs" / "data_dictionary.csv"
    assert doc_dict_path.is_file(), "docs/data_dictionary.csv missing"
    df_dict = pd.read_csv(doc_dict_path)
    dict_names = set(df_dict["name"])
    expected_column_names = set(c.name for c in DATA_COLUMNS)

    assert dict_names == expected_column_names, (
        f"data_dictionary.csv names do not match DATA_COLUMNS: "
        f"diff={dict_names ^ expected_column_names}"
    )

    df_manifest = pd.read_csv(DATA_DIR / "manifest.csv")
    for run_id in df_manifest["run_id"]:
        df_p = pd.read_parquet(DATA_DIR / f"{run_id}.parquet")
        file_cols = set(df_p.columns)
        assert file_cols == dict_names, (
            f"Run {run_id} columns do not match dictionary: "
            f"in file not dict: {file_cols - dict_names}, "
            f"in dict not file: {dict_names - file_cols}"
        )


def test_no_nan_in_29_model_inputs():
    """Verify that none of the 29 model input columns has any NaN across all manifest runs."""
    df_manifest = pd.read_csv(DATA_DIR / "manifest.csv")
    full29 = get_full_29_inputs()
    for run_id in df_manifest["run_id"]:
        df_p = pd.read_parquet(DATA_DIR / f"{run_id}.parquet")
        for feat in full29:
            nan_count = int(df_p[feat].isna().sum())
            assert nan_count == 0, (
                f"Run {run_id} column '{feat}' contains {nan_count} NaNs!"
            )


def test_manifest_checksums_and_rows():
    """Verify SHA-256 checksums and row counts in manifest match actual files on disk for all manifest runs."""
    df_manifest = pd.read_csv(DATA_DIR / "manifest.csv")
    assert len(df_manifest) >= len(STEP10_REFERENCE_RUNS)

    for _, row in df_manifest.iterrows():
        run_id = row["run_id"]
        p_path = DATA_DIR / f"{run_id}.parquet"
        c_path = DATA_DIR / f"{run_id}.csv"

        df_p = pd.read_parquet(p_path)
        assert len(df_p) == int(row["rows"]), (
            f"Row count mismatch for {run_id}: manifest={row['rows']}, parquet={len(df_p)}"
        )

        with open(p_path, "rb") as f:
            actual_p_sha = hashlib.sha256(f.read()).hexdigest()
        assert actual_p_sha == row["sha256_parquet"], (
            f"Parquet SHA256 mismatch for {run_id}"
        )

        with open(c_path, "rb") as f:
            actual_c_sha = hashlib.sha256(f.read()).hexdigest()
        assert actual_c_sha == row["sha256_csv"], (
            f"CSV SHA256 mismatch for {run_id}"
        )


def test_spotcheck_20_rows_traced():
    """Verify that results/step10_spotcheck.csv contains 20 rows and all 20 are verified."""
    spotcheck_path = RESULTS_DIR / "step10_spotcheck.csv"
    assert spotcheck_path.is_file(), "results/step10_spotcheck.csv is missing"

    df_spot = pd.read_csv(spotcheck_path)
    assert len(df_spot) == 20, f"Expected 20 spot-check rows, got {len(df_spot)}"
    assert bool(df_spot["all_sources_verified"].all()), (
        "Not all 20 spot-check rows verified against source logs!"
    )


def test_label_sanity():
    """Verify label sanity: y_sybil, y_bh, y_mal consistency with true attack parameters across manifest runs."""
    df_manifest = pd.read_csv(DATA_DIR / "manifest.csv")
    for run_id in df_manifest["run_id"]:
        df_p = pd.read_parquet(DATA_DIR / f"{run_id}.parquet")

        # 1. Label derivation rules
        expected_y_sybil = (df_p["k_v"] > 1).astype(int)
        expected_y_bh = (df_p["p_drop"] > 0.0).astype(int)
        expected_y_mal = ((expected_y_sybil == 1) | (expected_y_bh == 1)).astype(int)

        assert (df_p["y_sybil"] == expected_y_sybil).all(), f"y_sybil derivation error in {run_id}"
        assert (df_p["y_bh"] == expected_y_bh).all(), f"y_bh derivation error in {run_id}"
        assert (df_p["y_mal"] == expected_y_mal).all(), f"y_mal derivation error in {run_id}"

        # 2. Clean runs must have 0 malicious beacons
        if "r00" in run_id:
            assert int(df_p["y_mal"].sum()) == 0, f"Clean run {run_id} has malicious beacons!"
            assert (df_p["scenario"] == "S0").all(), f"Clean run {run_id} has non-S0 scenario!"


def test_step10_rowcount_accounting_and_dedup():
    """Verify independent row-count accounting from raw simulation logs across all 8 reference runs.

    Verifies:
    1. Identity beacons sent (t >= 60 s) equals true_positions.csv row count with t >= 60 s.
    2. For t >= 60 s: beacons received before dedup = dedup removed + final dataset rows.
    3. Final dataset rows matches the parquet dataset row count.
    4. results/step10_rowcount_breakdown.csv matches the raw log accounting.
    """
    LOGS_DIR = PROJECT_ROOT / "logs"
    breakdown_path = RESULTS_DIR / "step10_rowcount_breakdown.csv"
    assert breakdown_path.is_file(), "results/step10_rowcount_breakdown.csv is missing"
    df_bd = pd.read_csv(breakdown_path).set_index("run_id")

    for run_id in STEP10_REFERENCE_RUNS:
        run_dir = LOGS_DIR / run_id
        df_tp = pd.read_csv(run_dir / "true_positions.csv")
        df_b = pd.read_csv(run_dir / "beacons.csv")
        df_p = pd.read_parquet(DATA_DIR / f"{run_id}.parquet")

        # 1. Identity beacons sent (t >= 60 s) = true_positions rows with t >= 60 s
        tp_post60 = df_tp[df_tp["t"] >= 60.0]
        expected_sent = len(tp_post60)
        assert df_bd.loc[run_id, "identity_beacons_sent_post60"] == expected_sent, (
            f"Sent count mismatch in breakdown for {run_id}: "
            f"breakdown={df_bd.loc[run_id, 'identity_beacons_sent_post60']}, expected={expected_sent}"
        )
        assert df_bd.loc[run_id, "beacons_sent_post60"] == expected_sent

        # 2. For t >= 60 s: beacons received before dedup = dedup removed + final dataset rows
        b_post60 = df_b[df_b["t"] >= 60.0]
        recv_before_dedup = len(b_post60)
        b_post60_dedup = b_post60.drop_duplicates(subset=["identity_id", "seq_num"])
        final_rows = len(b_post60_dedup)
        dedup_removed = recv_before_dedup - final_rows

        assert recv_before_dedup == dedup_removed + final_rows, (
            f"Accounting identity failed for {run_id}: {recv_before_dedup} != {dedup_removed} + {final_rows}"
        )
        assert df_bd.loc[run_id, "beacons_received_before_dedup_post60"] == recv_before_dedup
        assert df_bd.loc[run_id, "dedup_removed_multi_rsu"] == dedup_removed
        assert df_bd.loc[run_id, "final_dataset_rows"] == final_rows

        # 3. Final dataset rows must match actual dataset file on disk
        assert len(df_p) == final_rows, (
            f"Parquet row count mismatch for {run_id}: parquet={len(df_p)}, log_dedup={final_rows}"
        )


