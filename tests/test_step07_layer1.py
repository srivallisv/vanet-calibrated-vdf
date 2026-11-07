"""Step 7 Tests: Layer-1 Feature Extraction, Suspicion Score, and V0 Regression Baseline.

Specification:
- Guide Step 7 & ANTIGRAVITY_PROMPT.md Section 5A.1 & 5A.3
- Equations E18-E24
- Verification of live vs offline spatial score consistency
- Reproduction of V0 regression baseline (data/baseline_seed01.csv) within atol=1e-5
"""

from collections import deque
import math
from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from src.config_loader import load_config
from src.layer1_scores import (
    compute_spatial_score_e18,
    compute_spatial_scores_for_dataframe,
    compute_history_score_e20,
    compute_dynamic_weights_e21_e22,
    compute_moving_threshold_e24,
    run_layer1_pipeline,
)
from src.vdf_scoring import load_calibration_constants

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_spatial_score_e18_displacement_floor():
    """Verify E18 formula, displacement floor d_min=1.0 m, and clipping to [0, 1]."""
    # Case 1: Identical position and speed, dt = 1.0 s, v_avg = 10, d_obs = 10.
    # expected = 10, denom = max(10, 1.0) = 10 -> score = |10 - 10| / 10 = 0.0
    s1 = compute_spatial_score_e18(
        x1=0.0, y1=0.0, v1=10.0, t1=1.0,
        x2=10.0, y2=0.0, v2=10.0, t2=2.0,
        d_min=1.0,
    )
    assert math.isclose(s1, 0.0, abs_tol=1e-6)

    # Case 2: Zero speed, but vehicle displaced by 0.5 m (noise or small drift).
    # d_obs = 0.5, v_avg = 0.0 -> expected = 0.0.
    # Without d_min, division by zero occurs. With d_min = 1.0, denom = 1.0.
    # Score = |0.5 - 0.0| / 1.0 = 0.5.
    s2 = compute_spatial_score_e18(
        x1=0.0, y1=0.0, v1=0.0, t1=1.0,
        x2=0.5, y2=0.0, v2=0.0, t2=2.0,
        d_min=1.0,
    )
    assert math.isclose(s2, 0.5, abs_tol=1e-6)

    # Case 3: Impossible teleportation (Sybil offset or jump):
    # dt = 1.0 s, v_avg = 10 m/s, d_obs = 200 m -> |200 - 10| / 10 = 19.0 -> clipped to 1.0.
    s3 = compute_spatial_score_e18(
        x1=0.0, y1=0.0, v1=10.0, t1=1.0,
        x2=200.0, y2=0.0, v2=10.0, t2=2.0,
        d_min=1.0,
    )
    assert math.isclose(s3, 1.0, abs_tol=1e-6)

    # Case 4: Non-positive dt (t2 <= t1) returns 0.0.
    s4 = compute_spatial_score_e18(
        x1=0.0, y1=0.0, v1=10.0, t1=2.0,
        x2=10.0, y2=0.0, v2=10.0, t2=1.0,
        d_min=1.0,
    )
    assert s4 == 0.0


def test_spatial_score_live_vs_offline_consistency():
    """Verify offline compute_spatial_score_e18 matches live FogNode.cc spatial_score in beacons.csv."""
    run_dir = PROJECT_ROOT / "logs" / "s01_n150_r00_m0_aS0_p000"
    if not (run_dir / "beacons.csv").exists():
        pytest.skip("clean mix0 beacons.csv not found")

    df_beacons = pd.read_csv(run_dir / "beacons.csv")
    computed = compute_spatial_scores_for_dataframe(df_beacons, d_min=1.0)
    live = df_beacons["spatial_score"]

    diff = (computed - live).abs()
    max_diff = diff.max()
    assert max_diff < 1e-4, f"Offline vs live spatial score max diff too large: {max_diff}"


def test_history_score_e20():
    """Verify E20 history score formula 1 - exp(-0.3 * h_i)."""
    assert math.isclose(compute_history_score_e20(0), 0.0, abs_tol=1e-6)
    assert math.isclose(compute_history_score_e20(1), 1.0 - math.exp(-0.3), abs_tol=1e-6)
    assert math.isclose(compute_history_score_e20(2), 1.0 - math.exp(-0.6), abs_tol=1e-6)
    assert math.isclose(compute_history_score_e20(10), 1.0 - math.exp(-3.0), abs_tol=1e-6)

    # Monotonicity check
    vals = [compute_history_score_e20(h) for h in range(15)]
    assert all(x < y for x, y in zip(vals, vals[1:]))


def test_dynamic_weights_e21_e22():
    """Verify Softmax dynamic category weights E21 and E22."""
    # When matrix is uniform or empty
    w_empty = compute_dynamic_weights_e21_e22(np.empty((0, 4)))
    assert np.allclose(w_empty, [0.25, 0.25, 0.25, 0.25])

    # 100 identities where 80 are honest (score 0.0) and 20 are Sybils with high spatial score (0.9)
    # while other categories have 0
    scores_mat = np.zeros((100, 4))
    scores_mat[:20, 1] = 0.9  # 20 anomalous identities
    w = compute_dynamic_weights_e21_e22(scores_mat, tau=0.25)

    # Sum must be 1.0
    assert math.isclose(np.sum(w), 1.0, abs_tol=1e-6)
    # Category 1 should have highest weight
    assert w[1] > w[0] and w[1] > w[2] and w[1] > w[3]
    # All weights must be strictly positive and smoothly bounded (no jump to 1.0)
    assert (w > 0.0).all()
    assert w[1] < 0.90


def test_moving_threshold_e24_bounds():
    """Verify E24 moving threshold clipping to [0.20, 0.80]."""
    # Empty buffer
    assert compute_moving_threshold_e24(deque()) == 0.20

    # Low values buffer
    buf_low = deque([0.05] * 50)
    assert compute_moving_threshold_e24(buf_low) == 0.20

    # High values buffer
    buf_high = deque([0.95] * 50)
    assert compute_moving_threshold_e24(buf_high) == 0.80

    # Known distribution
    # median = 0.40, MAD = 0.10 -> raw = 0.40 + 1.0 * 0.10 = 0.50
    buf_mid = deque([0.30, 0.40, 0.50])
    tss = compute_moving_threshold_e24(buf_mid)
    assert math.isclose(tss, 0.50, abs_tol=1e-6)


def test_v0_regression_baseline_reproduction():
    """Verify exact reproduction of data/baseline_seed01.csv under FIX method within atol=1e-5."""
    baseline_path = PROJECT_ROOT / "data" / "baseline_seed01.csv"
    if not baseline_path.exists():
        pytest.skip("data/baseline_seed01.csv does not exist yet")

    df_expected = pd.read_csv(baseline_path)
    cfg = load_config()
    constants = load_calibration_constants()

    mix0_dir = PROJECT_ROOT / "logs" / "s01_n150_r20_m0_aMIX_pMIX"
    df_beacons = pd.read_csv(mix0_dir / "beacons.csv")
    df_vdf = pd.read_csv(mix0_dir / "vdf_events.csv")
    df_profiles = pd.read_csv(mix0_dir / "profiles.csv")
    df_attackers = pd.read_csv(mix0_dir / "attackers.csv")

    df_actual = run_layer1_pipeline(
        df_beacons=df_beacons,
        df_vdf=df_vdf,
        df_profiles=df_profiles,
        df_attackers=df_attackers,
        vdf_method="FIX",
        vdf_rule="Rule_R2",
        calibration_constants=constants,
        cfg=cfg,
    )

    assert len(df_actual) == len(df_expected), f"Row count mismatch: {len(df_actual)} vs {len(df_expected)}"

    # Check 10 base Layer-1 columns plus t_ss and flag_ss
    layer1_cols = [
        "vdf_score",
        "spatial_score",
        "temporal_score",
        "history_score",
        "w_vdf",
        "w_spatial",
        "w_temporal",
        "w_history",
        "ss",
        "ss_margin",
        "t_ss",
        "flag_ss",
    ]

    for col in layer1_cols:
        assert col in df_actual.columns, f"Missing column {col} in output"
        actual_vals = df_actual[col].values
        expected_vals = df_expected[col].values

        if col == "flag_ss":
            assert (actual_vals == expected_vals).all(), f"Mismatch in flag_ss values"
        else:
            diff = np.abs(actual_vals - expected_vals)
            max_d = np.nanmax(diff)
            assert max_d < 1e-5, f"Column {col} differs by up to {max_d} (> 1e-5)"
