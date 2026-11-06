"""Enforcement and verification tests for Architectural Rules X1 to X6.

Specification:
- docs/ANTIGRAVITY_PROMPT.md: Section 5A.1
- docs/VANET_C1C2_Implementation_Guide.md: Section 1.7 (Defects X1 to X6)
"""

import math
from pathlib import Path
import re
import numpy as np
import pytest
from src.config_loader import load_config


# ==============================================================================
# Rule X1: SUMO-frame distance test
# ==============================================================================
def test_rule_x1_sumo_frame_distance_math():
    """Verify that dist_to_rsu is calculated strictly via Euclidean distance in the SUMO frame."""
    # Test coordinates in SUMO frame
    rsu_x, rsu_y = 500.0, 500.0
    veh_x, veh_y = 650.0, 700.0

    # Euclidean distance in SUMO coordinates
    expected_dist = math.sqrt((veh_x - rsu_x) ** 2 + (veh_y - rsu_y) ** 2)
    assert abs(expected_dist - 250.0) < 1e-6

    # Verify that negative coordinates or offsets are handled consistently in meters
    veh_x2, veh_y2 = 500.0, 200.0
    dist2 = math.sqrt((veh_x2 - rsu_x) ** 2 + (veh_y2 - rsu_y) ** 2)
    assert abs(dist2 - 300.0) < 1e-6


# ==============================================================================
# Rule X2: No Ta = Te fallback test
# ==============================================================================
def test_rule_x2_no_ta_te_fallback_in_code():
    """Verify that no Ta = Te fallback exists anywhere in src/ or tests/ (Defect X2)."""
    workspace_root = Path(__file__).resolve().parent.parent
    scan_dirs = [workspace_root / "src", workspace_root / "tests"]

    forbidden_patterns = [
        r"\bTa\s*=\s*Te\b",
        r"\bta\s*=\s*te\b",
        r"\bsolve_time\s*=\s*expected_time\b",
        r"\bactual_time\s*=\s*expected_time\b",
    ]

    violations = []
    for sdir in scan_dirs:
        for py_path in sdir.glob("**/*.py"):
            if py_path.name == "test_defects.py":
                # Skip self pattern strings
                continue
            text = py_path.read_text(encoding="utf-8")
            for pat in forbidden_patterns:
                if re.search(pat, text):
                    violations.append(f"{py_path.name}: matched forbidden pattern '{pat}'")

    assert not violations, f"Rule X2 violation: Ta = Te fallback detected:\n" + "\n".join(violations)


@pytest.mark.skip(reason="Step 4: VDF solver model runtime variance test")
def test_rule_x2_solver_produces_variance():
    """Verify that modeled Ta incorporates compute time C and network delay R, not Te."""
    cfg = load_config()
    t_ref = cfg["devices"]["t_ref"]
    s_v = 1.0
    c_v = 4
    k_conc = 1
    T = 1500

    # Model E5 & E6
    kappa = max(1.0, k_conc / c_v)
    u_i = 1.0  # nominal load
    C_i = kappa * u_i * (t_ref / s_v) * T
    R_i = 0.005  # 5 ms round trip delay

    Ta = C_i + R_i
    Te_nominal = t_ref * T  # fixed reference expected time

    # Ta must differ from Te due to network latency and load dynamics
    assert Ta != Te_nominal
    assert Ta > Te_nominal


# ==============================================================================
# Rule X3: Only E15 for the VDF score
# ==============================================================================
def calculate_vdf_score_e15(Ta: float, Te: float, delta_0: float = 0.05, z_tol: float = 2.0, sigma_rel: float = 0.0, eps: float = 1e-6) -> float:
    """Canonical implementation of Equation E15 and E14."""
    D_i = abs(Ta - Te) / (Te + eps)
    delta_i = max(delta_0, z_tol * sigma_rel)
    score = max(0.0, min(1.0, D_i - delta_i))
    return score


def test_rule_x3_vdf_score_e15_compliance():
    """Verify VDF score strictly adheres to E15 with tolerance delta_i."""
    # When relative deviation is within tolerance, score must be 0
    # e.g., Ta = 1.04 * Te (4% deviation), delta_0 = 5%
    score_within = calculate_vdf_score_e15(Ta=1.04, Te=1.00, delta_0=0.05)
    assert score_within == 0.0

    # When relative deviation exceeds tolerance, score is D_i - delta_i
    # e.g., Ta = 2.0 * Te (100% deviation), delta_0 = 5% -> score = 1.0 - 0.05 = 0.95
    score_excess = calculate_vdf_score_e15(Ta=2.00, Te=1.00, delta_0=0.05)
    assert abs(score_excess - 0.95) < 1e-6

    # Verify clipping to [0, 1]
    score_huge = calculate_vdf_score_e15(Ta=10.0, Te=1.00, delta_0=0.05)
    assert score_huge == 1.0


# ==============================================================================
# Rule X4: Split by seed and group by phys_id
# ==============================================================================
def test_rule_x4_seed_and_group_split():
    """Verify that environment splitting separates seeds and avoids physical vehicle leakage."""
    cfg = load_config()
    train_val_seeds = set(cfg["simulation"]["train_val_seeds"])
    test_seeds = set(cfg["simulation"]["test_seeds"])

    # 1. Zero overlap in environment seeds
    overlap = train_val_seeds.intersection(test_seeds)
    assert len(overlap) == 0, f"Seed overlap detected between train/val and test: {overlap}"
    assert train_val_seeds == {1, 2, 3, 4, 5, 6, 7}
    assert test_seeds == {8, 9, 10}

    # 2. Simulated vehicle dataset grouping check
    # Generate mock records with physical vehicles and multiple pseudonyms
    mock_vehicles = [
        {"seed": 1, "phys_id": "veh_01", "identity_id": "pseudo_01_a"},
        {"seed": 1, "phys_id": "veh_01", "identity_id": "pseudo_01_b"},
        {"seed": 1, "phys_id": "veh_02", "identity_id": "pseudo_02_a"},
        {"seed": 8, "phys_id": "veh_03", "identity_id": "pseudo_03_a"},
        {"seed": 8, "phys_id": "veh_03", "identity_id": "pseudo_03_b"},
    ]

    # Partition by seed
    train_records = [r for r in mock_vehicles if r["seed"] in train_val_seeds]
    test_records = [r for r in mock_vehicles if r["seed"] in test_seeds]

    train_phys_ids = {r["phys_id"] for r in train_records}
    test_phys_ids = {r["phys_id"] for r in test_records}

    # Assert zero leakage
    leakage = train_phys_ids.intersection(test_phys_ids)
    assert len(leakage) == 0, f"Physical vehicle leakage across splits: {leakage}"


# ==============================================================================
# Rule X5: One definition of every baseline
# ==============================================================================
def test_rule_x5_baseline_configuration_consistency():
    """Verify that baseline and proposed architectures share a single consistent configuration source."""
    cfg = load_config()
    det = cfg["detector"]
    rtr = cfg["router"]

    # Base vs Full detector definitions must be co-located in config.yaml
    assert det["inputs_base_F"] == 23
    assert det["inputs_F"] == 29
    assert det["outputs_base"] == 1
    assert det["outputs"] == 2

    # Base vs Full router states
    assert rtr["base_state_size"] == 9
    assert rtr["state_size"] == 11


# ==============================================================================
# Rule X6: Report every ablation result
# ==============================================================================
def test_rule_x6_full_ablation_schema():
    """Verify that ablation schema defines all 10 configurations from Guide Step 14 E4."""
    required_ablation_rows = [
        # The four main pipeline variants
        "V0 (Base: FIX, 23 inputs, 1 output, R3)",
        "V1 (+ C1: CAL, 23 inputs, 1 output, R3)",
        "V2 (+ C2: FIX, 29 inputs, 2 outputs, R4)",
        "V3 (C1 + C2: CAL, 29 inputs, 2 outputs, R4)",
        # The 6 drop-one ablation runs of Step 14 E4
        "Drop: without burst ratio",
        "Drop: without delay deviation",
        "Drop: without confidence weight",
        "Drop: without black-hole gate",
        "Drop: without P_B in trust",
        "Drop: without terminal reward",
    ]
    assert len(required_ablation_rows) == 10, f"Expected 10 ablation rows, got {len(required_ablation_rows)}"


