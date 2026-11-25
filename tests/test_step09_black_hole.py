"""Unit and regression tests for Step 9: Black-Hole Forwarding Monitor (Equations E25-E33).
"""

from collections import deque
import numpy as np
import pandas as pd
import pytest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
from src.black_hole_monitor import (
    compute_burst_ratio_e31,
    compute_delay_deviation_e32,
    compute_moving_threshold_e33,
    build_calibrated_frexp_evaluator,
    compute_black_hole_features,
)
from src.config_loader import load_config


def test_burst_ratio_e31():
    # Run of two unforwarded packets out of 5
    seq1 = [1, 0, 0, 1, 0]
    br1 = compute_burst_ratio_e31(seq1)
    assert pytest.approx(br1, rel=1e-3) == 2.0 / 5.0

    # 100% dropped packets
    seq2 = [0, 0, 0, 0]
    br2 = compute_burst_ratio_e31(seq2)
    assert pytest.approx(br2, rel=1e-3) == 1.0

    # 100% forwarded packets
    seq3 = [1, 1, 1]
    br3 = compute_burst_ratio_e31(seq3)
    assert br3 == 0.0

    # Empty sequence
    seq4 = []
    br4 = compute_burst_ratio_e31(seq4)
    assert br4 == 0.0


def test_delay_deviation_e32():
    # Normal deviation
    delays = [0.0006, 0.0006]
    dd = compute_delay_deviation_e32(delays, 0.0006)
    assert pytest.approx(dd, abs=1e-3) == 0.0

    # Large deviation clipped to 1.0
    delays_high = [0.0020, 0.0022]
    dd_high = compute_delay_deviation_e32(delays_high, 0.0006)
    assert dd_high == 1.0

    # No forwarded packets by this identity
    assert compute_delay_deviation_e32([], 0.0006) == 0.0


def test_moving_threshold_e33():
    buf = deque(maxlen=200)
    # Empty buffer returns floor 0.20
    t0 = compute_moving_threshold_e33(buf, clip_T_bh=(0.20, 0.80))
    assert t0 == 0.20

    # Uniform low scores -> threshold stays at floor 0.20
    for _ in range(50):
        buf.append(0.02)
    t_low = compute_moving_threshold_e33(buf, clip_T_bh=(0.20, 0.80))
    assert t_low == 0.20

    # High scores -> threshold rises but clips at 0.80
    for _ in range(150):
        buf.append(0.85)
    t_high = compute_moving_threshold_e33(buf, clip_T_bh=(0.20, 0.80))
    assert 0.20 <= t_high <= 0.80


def test_calibrated_frexp_evaluator():
    cal_data = {
        "frexp_calibration": {
            "calibrated": True,
            "floor_frexp": 0.05,
            "x_knots": [0.0, 0.5, 1.0],
            "y_knots": [0.05, 0.20, 0.40],
        }
    }
    evaluator = build_calibrated_frexp_evaluator(cal_data)
    assert evaluator is not None
    assert pytest.approx(evaluator(0.0), abs=1e-3) == 0.05
    assert pytest.approx(evaluator(0.5), abs=1e-3) == 0.20
    assert pytest.approx(evaluator(1.0), abs=1e-3) == 0.40
    # Mid-point interpolation
    assert pytest.approx(evaluator(0.25), abs=1e-3) == 0.125


def test_no_ground_truth_in_features():
    clean_dir = PROJECT_ROOT / "logs" / "s01_n150_r00_m0_aS0_p000"
    if not clean_dir.exists():
        pytest.skip("clean run s01_n150_r00_m0_aS0_p000 not found")

    df_b = pd.read_csv(clean_dir / "beacons.csv").head(100)
    df_h = pd.read_csv(clean_dir / "hops.csv")

    cfg = load_config()
    df_out = compute_black_hole_features(df_b, df_h, cfg=cfg)

    # Check that required columns exist
    expected_cols = ["fw_n_obs", "fw_FR", "fw_phat", "fw_BR", "fw_DD", "bh_score", "t_bh", "flag_bh"]
    for col in expected_cols:
        assert col in df_out.columns, f"Missing column {col}"

    # Check no forbidden ground truth columns
    forbidden = ["scenario", "y_bh", "y_mal", "y_sybil", "p_drop", "is_attacker", "dropper"]
    for col in df_out.columns:
        assert col.lower() not in forbidden, f"Forbidden column {col} in output"


def test_calibration_constants_valid_json_and_evaluator():
    import json
    from src.vdf_scoring import load_calibration_constants

    const_path = PROJECT_ROOT / "data" / "calibration_constants.json"
    assert const_path.exists()
    # Strict JSON parse check
    with open(const_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert "frexp_calibration" in data
    cal = data["frexp_calibration"]
    assert cal["calibrated"] is True
    # Confirm no NaNs in y_knots
    y_knots = cal["y_knots"]
    for val in y_knots:
        assert val is not None
        assert not np.isnan(val)
    # Check evaluator at LQ=0.0 and LQ=0.10
    evaluator = build_calibrated_frexp_evaluator(data)
    assert evaluator is not None
    assert evaluator(0.0) == 0.05
    assert evaluator(0.05) == 0.05
    assert evaluator(0.10) == 0.177


def test_completion_round_artifacts_exist():
    res_dir = PROJECT_ROOT / "results"
    assert (res_dir / "step09_nobs_hist.csv").exists()
    assert (res_dir / "step09_nobs_hist.png").exists()
    assert (res_dir / "step09_bh_by_nobs.csv").exists()
    assert (res_dir / "step09_evaluation.json").exists()
    assert (res_dir / "step09_evaluation.csv").exists()


def test_wf_sensitivity_artifacts_exist_and_defaults_preserved():
    res_dir = PROJECT_ROOT / "results"
    csv_file = res_dir / "step09_wf_sensitivity.csv"
    json_file = res_dir / "step09_wf_sensitivity.json"
    assert csv_file.exists()
    assert json_file.exists()

    df = pd.read_csv(csv_file)
    assert set(df["wf_s"].unique()) == {10, 20, 30}

    cfg = load_config()
    # Confirm config.yaml default is 30.0 under D9.2
    assert cfg["black_hole"]["forwarding_window_W_f"] == 30.0



