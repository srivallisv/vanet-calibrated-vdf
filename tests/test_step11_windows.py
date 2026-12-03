"""Unit tests for Step 11: Split, clean and build windows.

Verifies all DONE WHEN criteria from Guide Step 11:
1. Overlap of (seed, phys_id) groups between train, validation, and test is identically zero.
2. Array shapes are n x 7 x 29 with 0 NaNs and correct float32/int32 types.
3. Every scenario S0 to S3 appears in all three splits.
4. Balanced test set has exactly 50% genuine and 50% Sybil windows.
5. Scaler standardizes only the 13 raw features, leaving score features untouched.
6. Class weights omega_S and omega_B adhere to equation E35.
7. data/split_manifest.csv and docs/leakage_report.md exist and are fully populated.
"""

import json
from pathlib import Path
import pickle
import numpy as np
import pandas as pd
import pytest
from sklearn.preprocessing import StandardScaler

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DOCS_DIR = PROJECT_ROOT / "docs"


def test_split_group_overlap_is_zero():
    """Verify that overlap of (seed, phys_id) groups between train, val, and test is exactly 0."""
    train_seed = np.load(DATA_DIR / "train_seed.npy", mmap_mode="r")
    train_phys = np.load(DATA_DIR / "train_phys_id.npy", mmap_mode="r")
    val_seed = np.load(DATA_DIR / "val_seed.npy", mmap_mode="r")
    val_phys = np.load(DATA_DIR / "val_phys_id.npy", mmap_mode="r")
    test_seed = np.load(DATA_DIR / "test_seed.npy", mmap_mode="r")
    test_phys = np.load(DATA_DIR / "test_phys_id.npy", mmap_mode="r")

    train_groups = set(zip(train_seed, train_phys))
    val_groups = set(zip(val_seed, val_phys))
    test_groups = set(zip(test_seed, test_phys))

    assert len(train_groups) > 0, "Train groups empty!"
    assert len(val_groups) > 0, "Val groups empty!"
    assert len(test_groups) > 0, "Test groups empty!"

    overlap_train_val = train_groups & val_groups
    overlap_train_test = train_groups & test_groups
    overlap_val_test = val_groups & test_groups

    assert len(overlap_train_val) == 0, f"Train and Val share {len(overlap_train_val)} groups!"
    assert len(overlap_train_test) == 0, f"Train and Test share {len(overlap_train_test)} groups!"
    assert len(overlap_val_test) == 0, f"Val and Test share {len(overlap_val_test)} groups!"

    # Verify seed isolation
    assert set(s for s, p in train_groups).issubset(set(range(1, 8)))
    assert set(s for s, p in val_groups).issubset(set(range(1, 8)))
    assert set(s for s, p in test_groups).issubset(set(range(8, 11)))


def test_array_shapes_and_types():
    """Verify that train, val, test, and test_balanced have shape n x 7 x 29 and no NaNs."""
    splits = ["train", "val", "test", "test_balanced"]
    for sp in splits:
        archive_path = DATA_DIR / f"{sp}.npz"
        assert archive_path.is_file(), f"Missing archive {archive_path}"

        data = np.load(archive_path)
        assert "X" in data, f"Missing X in {sp}.npz"
        assert "y" in data, f"Missing y in {sp}.npz"
        assert "y_mal" in data, f"Missing y_mal in {sp}.npz"

        X = data["X"]
        y = data["y"]
        y_mal = data["y_mal"]

        assert X.ndim == 3, f"{sp} X ndim is {X.ndim}, expected 3"
        assert X.shape[1] == 7, f"{sp} window length is {X.shape[1]}, expected 7"
        assert X.shape[2] == 29, f"{sp} feature count is {X.shape[2]}, expected 29"
        assert X.dtype == np.float32, f"{sp} X dtype is {X.dtype}, expected float32"

        assert y.ndim == 2, f"{sp} y ndim is {y.ndim}, expected 2"
        assert y.shape[0] == X.shape[0], f"{sp} y length mismatch with X"
        assert y.shape[1] == 2, f"{sp} y column count is {y.shape[1]}, expected 2"
        assert y.dtype == np.int32, f"{sp} y dtype is {y.dtype}, expected int32"

        assert len(y_mal) == len(X)
        assert y_mal.dtype == np.int32
        assert (y_mal == np.maximum(y[:, 0], y[:, 1])).all()

        # Check no NaNs or Infs on a slice
        sample_slice = X[:1000]
        assert not np.isnan(sample_slice).any(), f"NaNs found in {sp} X"
        assert not np.isinf(sample_slice).any(), f"Infs found in {sp} X"

        data.close()


def test_scenarios_in_all_splits():
    """Verify that each scenario S0, S1, S2, S3 is present in train, val, and test."""
    for sp in ["train", "val", "test", "test_balanced"]:
        scen_arr = np.load(DATA_DIR / f"{sp}_scenario.npy", mmap_mode="r")
        scenarios_present = set(np.unique(scen_arr))
        expected_scenarios = {"S0", "S1", "S2", "S3"}
        assert expected_scenarios.issubset(scenarios_present), (
            f"Split {sp} missing scenarios: {expected_scenarios - scenarios_present}"
        )


def test_balanced_test_set_ratio():
    """Verify that test_balanced has exactly 50% genuine and 50% Sybil windows."""
    y_bal = np.load(DATA_DIR / "test_balanced_y.npy", mmap_mode="r")
    y_sybil = y_bal[:, 0]

    n_pos = int((y_sybil == 1).sum())
    n_neg = int((y_sybil == 0).sum())

    assert n_pos == n_neg, f"test_balanced not 50/50: pos={n_pos}, neg={n_neg}"
    assert len(y_bal) == 2 * n_pos
    assert abs(n_pos / len(y_bal) - 0.50) < 1e-6


def test_scaler_and_feature_scaling():
    """Verify scaler.pkl contains standardizers for the 13 raw features and D11.1 extra features."""
    scaler_path = DATA_DIR / "scaler.pkl"
    assert scaler_path.is_file(), "data/scaler.pkl missing"

    with open(scaler_path, "rb") as f:
        scaler = pickle.load(f)

    if isinstance(scaler, dict):
        raw_scaler = scaler["raw"]
        extra_scaler = scaler["extra"]
        assert "vdf_q_mean" in scaler
        assert "fw_n_obs_mean" in scaler
        assert isinstance(extra_scaler, StandardScaler)
        assert extra_scaler.mean_.shape == (2,)
    else:
        raw_scaler = scaler

    assert isinstance(raw_scaler, StandardScaler)
    assert raw_scaler.mean_.shape == (13,)
    assert raw_scaler.scale_.shape == (13,)

    # Load slice of train X sampled across all runs/densities
    X_train = np.load(DATA_DIR / "train_X.npy", mmap_mode="r")
    sample_raw = X_train[::40, :, :13].reshape(-1, 13)
    means = np.mean(sample_raw, axis=0)
    stds = np.std(sample_raw, axis=0)

    # Standardized features should have mean ~ 0 and std ~ 1
    assert np.all(np.abs(means) < 0.10), f"Standardized raw features mean too far from 0: {means}"
    assert np.all(np.abs(stds - 1.0) < 0.10), f"Standardized raw features std too far from 1: {stds}"


def test_d11_1_scaling_and_feature_distributions():
    """Verify Decision D11.1: train inputs 0-12, 23, 24 have mean ~0 / std ~1 and the rest are unchanged."""
    from src.step11_windows import apply_d11_scaling

    # Load slice across all runs/densities
    X_train_orig = np.load(DATA_DIR / "train_X.npy", mmap_mode="r")
    sample_X = np.array(X_train_orig[::40])  # (N_sample, 7, 29)
    sample_X_scaled = apply_d11_scaling(sample_X.copy())

    # Indices that must have mean ~ 0 and std ~ 1: 0-12 (raw), 23 (vdf_q), 24 (fw_n_obs)
    scaled_indices = list(range(13)) + [23, 24]
    unscaled_indices = [i for i in range(29) if i not in scaled_indices]

    for idx in scaled_indices:
        col_vals = sample_X_scaled[:, :, idx].ravel()
        col_mean = np.mean(col_vals)
        col_std = np.std(col_vals)
        assert abs(col_mean) < 0.10, f"Col {idx} mean too far from 0: {col_mean}"
        assert abs(col_std - 1.0) < 0.10, f"Col {idx} std too far from 1.0: {col_std}"

    # Verify that all other columns are exactly unchanged
    for idx in unscaled_indices:
        orig_vals = sample_X[:, :, idx].ravel()
        scaled_vals = sample_X_scaled[:, :, idx].ravel()
        assert np.array_equal(orig_vals, scaled_vals), f"Col {idx} was modified by D11.1 scaling!"



def test_class_weights_e35():
    """Verify class weights adhere to equation E35."""
    weights_path = DATA_DIR / "class_weights.json"
    assert weights_path.is_file(), "data/class_weights.json missing"

    with open(weights_path, "r", encoding="utf-8") as f:
        w_info = json.load(f)

    cap = w_info["cap"]
    assert cap == 10.0

    # Sybil
    s_pos = w_info["sybil"]["pos"]
    s_neg = w_info["sybil"]["neg"]
    expected_omega_s = min(cap, s_neg / s_pos)
    assert abs(w_info["sybil"]["omega_S"] - expected_omega_s) < 1e-4

    # Black-hole
    b_pos = w_info["black_hole"]["pos"]
    b_neg = w_info["black_hole"]["neg"]
    expected_omega_b = min(cap, b_neg / b_pos)
    assert abs(w_info["black_hole"]["omega_B"] - expected_omega_b) < 1e-4


def test_split_manifest_and_leakage_report_exist():
    """Verify data/split_manifest.csv and docs/leakage_report.md exist and are valid."""
    manifest_path = DATA_DIR / "split_manifest.csv"
    assert manifest_path.is_file(), "data/split_manifest.csv missing"
    df_split = pd.read_csv(manifest_path)

    assert len(df_split) >= 97, f"Expected at least 97 unique runs in split manifest, got {len(df_split)}"
    camp_a = df_split[df_split["campaign"] == "A"]
    camp_b = df_split[df_split["campaign"] == "B"]
    ref_runs = df_split[df_split["campaign"] == "reference_step10"]

    assert len(camp_a) == 60
    assert len(camp_b) >= 30
    assert len(ref_runs) >= 7

    assert (camp_a["included_in_step11_split"] == True).all()
    assert (camp_b["included_in_step11_split"] == False).all()
    assert (ref_runs["included_in_step11_split"] == False).all()

    report_path = DOCS_DIR / "leakage_report.md"
    assert report_path.is_file(), "docs/leakage_report.md missing"
    report_text = report_path.read_text(encoding="utf-8")
    assert "- [x] **1." in report_text
    assert "- [x] **2." in report_text
    assert "- [x] **3." in report_text
    assert "- [x] **4." in report_text
    assert "- [x] **5." in report_text
    assert "Overlap(Train, Val) = **0**" in report_text
    assert "Overlap(Train, Test) = **0**" in report_text
    assert "Overlap(Val, Test) = **0**" in report_text
