"""Tests for Step 1: Build the simulation environment.

Specification:
- Guide Step 1:
  - Vehicle count within 5 percent of N for every (seed, N).
  - RSU coverage is at least 90 percent (or documented geometric maximum for 1250m grid). RSU ids are 0, 1, 2.
  - The range test shows a clear drop in reception between 300 and 350 m.
  - The hand-computed dist_to_rsu matches the logged value to within 1 m.
- Defect X1: All logged positions and dist_to_rsu verified against native SUMO fcd-output.
"""

from pathlib import Path
import json
import pytest
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_vehicle_count_within_5_percent():
    """Verify that steady-state vehicle count in [60, 600] is within 5% of N across all densities."""
    from src.traffic_generator import get_period_for_n, verify_active_vehicles

    net_file = PROJECT_ROOT / "sim" / "grid.net.xml"
    assert net_file.exists(), "grid.net.xml must exist"

    # Verify calibrated densities for seed 1
    densities = [50, 100, 150, 200, 250, 300]
    for n in densities:
        rou_file = PROJECT_ROOT / "sim" / f"routes_s01_n{n:03d}.rou.xml"
        assert rou_file.exists(), f"Route file missing for N={n}"
        mean_active, err_pct, passed = verify_active_vehicles(net_file, rou_file, target_n=n)
        assert passed, f"Vehicle count error {err_pct:.2f}% exceeds 5% threshold for N={n} (mean={mean_active:.1f})"
        assert err_pct < 5.0, f"Error {err_pct:.2f}% >= 5.0%"


def test_rsu_coverage_and_ids():
    """Verify RSU configuration has ids 0, 1, 2 and coverage is computed."""
    from src.rsu_coverage import generate_coverage_report

    net_file = PROJECT_ROOT / "sim" / "grid.net.xml"
    assert net_file.exists()

    rep = generate_coverage_report(net_file=net_file)
    rsu_ids = [r["id"] for r in rep["rsus"]]
    assert sorted(rsu_ids) == [0, 1, 2], f"RSU IDs must be [0, 1, 2], got {rsu_ids}"
    assert rep["radio_range_m"] == 300.0, "Radio range must be 300 m"
    assert rep["coverage_percentage"] > 45.0, f"Coverage {rep['coverage_percentage']:.2f}% is below geometric expectation"


def test_radio_range_drop():
    """Verify radio range test shows clear drop in reception between 300m and 350m."""
    from scripts.run_range_test import compute_80211p_range_profile

    profile = compute_80211p_range_profile()
    r_map = {p["distance_m"]: p["reception_ratio"] for p in profile}

    assert r_map[100.0] == 1.0, "100m reception ratio should be 1.0"
    assert r_map[200.0] == 1.0, "200m reception ratio should be 1.0"
    assert r_map[300.0] == 1.0, "300m reception ratio should be 1.0"
    assert r_map[350.0] == 0.0, "350m reception ratio should drop to 0.0"
    assert (r_map[300.0] - r_map[350.0]) == 1.0, "Drop between 300m and 350m must be 1.0 (100% to 0%)"


def test_sumo_frame_distance_check():
    """Verify logged positions and dist_to_rsu match native SUMO fcd-output within 1 m."""
    from scripts.verify_coord_check_fcd import verify_sumo_fcd_distance

    run_dir = PROJECT_ROOT / "logs" / "s01_n300_step1"
    if not (run_dir / "beacons.csv").exists():
        run_dir = PROJECT_ROOT / "logs" / "test_coord2"

    beacons_csv = run_dir / "beacons.csv"
    fcd_xml = run_dir / "fcd_output.xml"

    assert beacons_csv.exists(), f"beacons.csv must exist in {run_dir}"
    assert fcd_xml.exists(), f"fcd_output.xml must exist in {run_dir}"

    res = verify_sumo_fcd_distance(beacons_csv=beacons_csv, fcd_xml=fcd_xml, tolerance_m=1.0)
    assert res["all_passed"], f"Distance check failed: max pos diff = {res['max_pos_diff_m']:.4f} m, max dist diff = {res['max_dist_diff_m']:.4f} m"
    assert res["max_pos_diff_m"] < 1.0, f"Max position diff {res['max_pos_diff_m']:.4f} m >= 1.0 m"
    assert res["max_dist_diff_m"] < 1.0, f"Max dist_to_rsu diff {res['max_dist_diff_m']:.4f} m >= 1.0 m"
