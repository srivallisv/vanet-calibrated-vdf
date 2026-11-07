"""Step 6 Unit Tests: VDF score computation with four methods (FIX, CLS, CAL, ORC).

Specification:
- Guide Step 6 & Prompt Notes:
  - Methods FIX, CLS, CAL, ORC (Equations E12-E16)
  - Rule G vs Rule R2 for no_response
  - Exclusions: busy_calibrating=1 and in_range=0
  - Feature joining with 10 s lookback window
"""

import math
import numpy as np
import pandas as pd
import pytest

from src.vdf_scoring import (
    compute_expected_time,
    compute_tolerance,
    score_vdf_dataset,
    join_vdf_to_beacons,
    load_calibration_constants,
    save_calibration_constants,
    METHODS,
)


def test_calibration_constants():
    consts = load_calibration_constants()
    assert "r_ref" in consts
    assert "sigma_fleet" in consts
    assert "t_ref" in consts
    assert consts["r_ref"] > 0.0
    assert consts["sigma_fleet"] > 0.0
    assert consts["t_ref"] > 0.0


def test_expected_time_methods():
    t_ref = 7.2635e-06
    r_ref = 0.005
    T = 10000

    # FIX: t_ref * T + r_ref
    te_fix = compute_expected_time("FIX", T, t_ref, r_ref, device_class="H")
    assert math.isclose(te_fix, t_ref * T + r_ref, rel_tol=1e-5)

    # CLS Class H: (t_ref / 1.0) * T + r_ref
    te_cls_h = compute_expected_time("CLS", T, t_ref, r_ref, device_class="H")
    assert math.isclose(te_cls_h, t_ref * T + r_ref, rel_tol=1e-5)

    # CLS Class M: (t_ref / 0.5) * T + r_ref
    te_cls_m = compute_expected_time("CLS", T, t_ref, r_ref, device_class="M")
    assert math.isclose(te_cls_m, (t_ref / 0.5) * T + r_ref, rel_tol=1e-5)

    # CLS Class L: (t_ref / 0.25) * T + r_ref
    te_cls_l = compute_expected_time("CLS", T, t_ref, r_ref, device_class="L")
    assert math.isclose(te_cls_l, (t_ref / 0.25) * T + r_ref, rel_tol=1e-5)

    # CAL: a_v * T + r_v
    a_v = 1.2e-05
    r_v = 0.004
    te_cal = compute_expected_time("CAL", T, t_ref, r_ref, prof_a_v=a_v, prof_r_v=r_v, profile_ok=1)
    assert math.isclose(te_cal, a_v * T + r_v, rel_tol=1e-5)

    # CAL unprofiled fallback to CLS
    te_cal_fallback = compute_expected_time("CAL", T, t_ref, r_ref, device_class="M", profile_ok=0)
    assert math.isclose(te_cal_fallback, te_cls_m, rel_tol=1e-5)

    # ORC: (t_ref / true_speed) * T + r_ref
    te_orc = compute_expected_time("ORC", T, t_ref, r_ref, true_speed=0.85)
    assert math.isclose(te_orc, (t_ref / 0.85) * T + r_ref, rel_tol=1e-5)


def test_tolerance_computation():
    delta_0 = 0.05
    z_tol = 2.0
    sigma_fleet = 0.25

    # FIX, CLS, ORC use sigma_fleet
    for m in ["FIX", "CLS", "ORC"]:
        tol = compute_tolerance(m, delta_0, z_tol, sigma_fleet)
        assert math.isclose(tol, max(delta_0, z_tol * sigma_fleet), rel_tol=1e-5)

    # CAL uses relative residuals
    prof_sigma_rel = 0.08
    tol_cal = compute_tolerance("CAL", delta_0, z_tol, sigma_fleet, prof_sigma_rel=prof_sigma_rel, profile_ok=1)
    assert math.isclose(tol_cal, max(delta_0, z_tol * prof_sigma_rel), rel_tol=1e-5)


def test_rule_g_vs_rule_r2():
    # Construct synthetic event stream with isolated and consecutive no_response
    events = pd.DataFrame([
        # Identity 1: isolated no_response followed by answered
        {"puzzle_id": 1, "identity_id": "id1", "phys_id": "1", "t_send": 10.0, "t_recv": 10.0, "T": 10000, "Ta": np.nan, "in_range": 1, "busy_calibrating": 0, "no_response": 1, "device_class": "H", "true_speed_factor": 1.0},
        {"puzzle_id": 2, "identity_id": "id1", "phys_id": "1", "t_send": 20.0, "t_recv": 20.08, "T": 10000, "Ta": 0.08, "in_range": 1, "busy_calibrating": 0, "no_response": 0, "device_class": "H", "true_speed_factor": 1.0},
        # Identity 2: consecutive no_response
        {"puzzle_id": 3, "identity_id": "id2", "phys_id": "2", "t_send": 10.0, "t_recv": 10.0, "T": 10000, "Ta": np.nan, "in_range": 1, "busy_calibrating": 0, "no_response": 1, "device_class": "H", "true_speed_factor": 1.0},
        {"puzzle_id": 4, "identity_id": "id2", "phys_id": "2", "t_send": 20.0, "t_recv": 20.0, "T": 10000, "Ta": np.nan, "in_range": 1, "busy_calibrating": 0, "no_response": 1, "device_class": "H", "true_speed_factor": 1.0},
        # Identity 3: busy_calibrating
        {"puzzle_id": 5, "identity_id": "id3", "phys_id": "3", "t_send": 10.0, "t_recv": 10.0, "T": 10000, "Ta": np.nan, "in_range": 1, "busy_calibrating": 1, "no_response": 0, "device_class": "H", "true_speed_factor": 1.0},
    ])

    # Rule G
    scored_g = score_vdf_dataset(events, rule="Rule_G")
    # Under Rule G: both id1 and id2 have score 1.0 on no_response
    assert scored_g.loc[0, "vdf_score_CAL"] == 1.0
    assert scored_g.loc[2, "vdf_score_CAL"] == 1.0
    # id3 (busy_calibrating) is excluded
    assert scored_g.loc[4, "vdf_missing_CAL"] == 1
    assert scored_g.loc[4, "vdf_score_CAL"] == 0.0

    # Rule R2
    scored_r2 = score_vdf_dataset(events, rule="Rule_R2")
    # id1 isolated no_response: treated as missing
    assert scored_r2.loc[0, "vdf_missing_CAL"] == 1
    assert scored_r2.loc[0, "vdf_score_CAL"] == 0.0
    # id2 consecutive no_response: first event gets score 1.0
    assert scored_r2.loc[2, "vdf_score_CAL"] == 1.0
    assert scored_r2.loc[2, "vdf_missing_CAL"] == 0


def test_beacon_joining():
    events = pd.DataFrame([
        {"puzzle_id": 1, "identity_id": "veh1", "phys_id": "1", "t_send": 10.0, "t_recv": 10.08, "T": 10000, "Ta": 0.08, "in_range": 1, "busy_calibrating": 0, "no_response": 0, "device_class": "H", "true_speed_factor": 1.0},
    ])
    scored = score_vdf_dataset(events, rule="Rule_G")

    beacons = pd.DataFrame([
        {"t": 5.0, "identity_id": "veh1"},   # before puzzle: missing
        {"t": 12.0, "identity_id": "veh1"},  # within 10 s: inherits
        {"t": 25.0, "identity_id": "veh1"},  # age 15 s > 10 s: missing
    ])

    merged = join_vdf_to_beacons(beacons, scored, active_method="CAL", max_age_s=10.0)

    # t=5.0: missing
    assert merged.loc[0, "vdf_missing"] == 1
    assert merged.loc[0, "vdf_score"] == 0.0
    assert merged.loc[0, "vdf_q"] == 1.0

    # t=12.0: inherits puzzle
    assert merged.loc[1, "vdf_missing"] == 0
    assert merged.loc[1, "vdf_score"] == scored.loc[0, "vdf_score_CAL"]

    # t=25.0: expired (> 10s)
    assert merged.loc[2, "vdf_missing"] == 1
    assert merged.loc[2, "vdf_score"] == 0.0
    assert merged.loc[2, "vdf_q"] == 1.0

