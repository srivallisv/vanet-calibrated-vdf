"""Unit tests for Step 2: Model hardware differences.

Specification:
- Guide Step 2:
  - Benchmark stable: 7 repeats within 10% of median
  - t_ref set definitively (not provisional)
  - device_classes.csv with class, s, c, and status 'assumed'
  - Across 1,000 simulated vehicles, class shares are within 3 points of chosen mix
  - true_speed_factor has sigma_dev = 0.10
  - Ground truth isolation: true_speed_factor and device_class_true are never model inputs
"""

from pathlib import Path
import json
import numpy as np
import pandas as pd
import pytest
import yaml

from src.hardware_model import (
    CLASS_PROFILES,
    MIX_SHARES,
    assign_device_classes_and_speeds,
    generate_device_classes_table,
    verify_class_shares,
)
from src.data_dictionary import get_full_29_inputs, get_ground_truth_columns

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_vdf_benchmark_stability():
    """Verify that all 7 benchmark repeats are within 10% of the median."""
    bench_file = PROJECT_ROOT / "docs" / "benchmark_results.json"
    assert bench_file.exists(), f"Benchmark results file missing: {bench_file}"

    with open(bench_file, "r") as f:
        data = json.load(f)

    assert data["n_bits"] == 2048, "Modulus must be 2048 bits"
    assert data["T_bench"] == 1500, "Benchmark squarings T must be 1500"
    assert len(data["reps_seconds"]) == 7, "Must have exactly 7 repeats"

    t_dev = data["t_ref_seconds"]
    assert t_dev > 0.0

    for idx, rep in enumerate(data["reps_seconds"]):
        diff_pct = abs(rep - t_dev) / t_dev * 100.0
        assert diff_pct < 10.0, f"Repeat {idx} diff {diff_pct:.2f}% >= 10.0% threshold from median"

    assert data["max_diff_pct"] < 10.0
    assert data["all_within_10_pct"] is True


def test_t_ref_configured_definitively():
    """Verify that t_ref in config.yaml is calibrated and t_ref_is_provisional is False."""
    config_file = PROJECT_ROOT / "config.yaml"
    with open(config_file, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    bench_file = PROJECT_ROOT / "docs" / "benchmark_results.json"
    with open(bench_file, "r") as f:
        bench_data = json.load(f)

    expected_t_ref = bench_data["t_ref_seconds"]
    actual_t_ref = cfg["vdf"]["t_ref"]

    assert cfg["vdf"]["t_ref_is_provisional"] is False, "t_ref_is_provisional must be False in Step 2"
    assert abs(actual_t_ref - expected_t_ref) < 1e-9, f"Config t_ref {actual_t_ref} != benchmark {expected_t_ref}"


def test_device_classes_csv():
    """Verify docs/device_classes.csv exists with correct columns, classes and 'assumed' status."""
    csv_file = PROJECT_ROOT / "docs" / "device_classes.csv"
    assert csv_file.exists(), f"device_classes.csv missing: {csv_file}"

    df = pd.read_csv(csv_file)
    expected_cols = ["class", "s", "c", "status"]
    assert list(df.columns) == expected_cols

    assert len(df) == 3
    classes_present = set(df["class"])
    assert classes_present == {"H", "M", "L"}

    row_h = df[df["class"] == "H"].iloc[0]
    assert row_h["s"] == 1.0
    assert row_h["c"] == 4
    assert row_h["status"] == "assumed"

    row_m = df[df["class"] == "M"].iloc[0]
    assert row_m["s"] == 0.5
    assert row_m["c"] == 2
    assert row_m["status"] == "assumed"

    row_l = df[df["class"] == "L"].iloc[0]
    assert row_l["s"] == 0.25
    assert row_l["c"] == 1
    assert row_l["status"] == "assumed"


@pytest.mark.parametrize("mix_name", ["Mix-0", "Mix-1", "Mix-2"])
def test_fleet_mix_shares_within_3_points(mix_name):
    """Verify that class shares across 1,000 simulated vehicles are within 3 percentage points."""
    actual, expected, passed = verify_class_shares(n_vehicles=1000, mix=mix_name, seed=42, tolerance=0.03)
    assert passed, f"Class shares for {mix_name} exceeded 3-point tolerance: actual={actual}, expected={expected}"
    for cls in ["H", "M", "L"]:
        diff_pts = abs(actual[cls] - expected[cls]) * 100.0
        assert diff_pts <= 3.0, f"{mix_name} class {cls} diff {diff_pts:.2f} pts > 3.0 pts"


def test_true_speed_factor_lognormal_distribution():
    """Verify unit variation follows s_v = s_class * exp(Z) with sigma_dev = 0.10."""
    vids = [str(i) for i in range(5000)]
    df = assign_device_classes_and_speeds(vids, mix="Mix-1", seed=42, sigma_dev=0.10)

    for cls in ["H", "M", "L"]:
        sub = df[df["device_class_true"] == cls]
        base_s = CLASS_PROFILES[cls]["s"]
        z_sample = np.log(sub["true_speed_factor"] / base_s)

        # Check empirical mean and standard deviation of Z ~ Normal(0, 0.10^2)
        mean_z = np.mean(z_sample)
        std_z = np.std(z_sample)

        assert abs(mean_z) < 0.02, f"Class {cls} log-speed mean {mean_z} diverges from 0.0"
        assert abs(std_z - 0.10) < 0.015, f"Class {cls} log-speed std {std_z} diverges from sigma_dev=0.10"


def test_ground_truth_isolation():
    """Verify true_speed_factor and device_class_true are ground truth only and never in model inputs."""
    gt_cols = get_ground_truth_columns()
    full_29 = get_full_29_inputs()

    assert "true_speed_factor" in gt_cols
    assert "device_class_true" in gt_cols
    assert "true_speed_factor" not in full_29
    assert "device_class_true" not in full_29

