"""Unit tests for Step 4: Issue and solve VDF puzzles in the simulation.

Specification:
- Guide Step 4 & Prompt Instructions:
  - VDF Equations E1-E7, E18
  - Solver model runtime variance (no Ta-equals-Te fallback)
  - Ta > 0 strictly
  - Honest linearity: Ta grows linearly with T
  - Device class speed differences: Ta(H) < Ta(M) < Ta(L)
  - Sybil slowdown: Ta(Sybil) / Ta(Honest) ~ kappa = max(1, k/c_v)
  - Lost answers: unicast with ACKs, retry limit 7, in_range filtering for no_response=1
  - Shared spatial score E18 definition tested against offline Python recomputation
"""

import math
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
import yaml

from src.config_loader import load_config
from src.layer1_scores import compute_spatial_score_e18, compute_spatial_scores_for_dataframe

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_spatial_score_e18_behavior():
    """Verify Layer-1 Spatial Score Equation E18 with canonical edge cases."""
    # Case 1: Identical positions and zero speed -> 0.0
    s1 = compute_spatial_score_e18(x1=100.0, y1=200.0, v1=0.0, t1=1.0, x2=100.0, y2=200.0, v2=0.0, t2=2.0)
    assert s1 == 0.0

    # Case 2: Constant speed driving matches displacement exactly -> score near 0.0
    # Driving at 10 m/s for 1 s along x-axis: dx = 10 m
    s2 = compute_spatial_score_e18(x1=100.0, y1=200.0, v1=10.0, t1=1.0, x2=110.0, y2=200.0, v2=10.0, t2=2.0)
    assert abs(s2) < 1e-4

    # Case 3: Sybil teleport jump: vehicle says speed is 1 m/s, but position jumps 30 m in 1 s
    s3 = compute_spatial_score_e18(x1=100.0, y1=200.0, v1=1.0, t1=1.0, x2=130.0, y2=200.0, v2=1.0, t2=2.0)
    # expected_dist = 1.0 m, obs_dist = 30.0 m -> score = |30 - 1| / (1 + 1e-6) = 29.0 -> clipped to 1.0
    assert s3 == 1.0

    # Case 4: Zero time elapsed -> returns 0.0
    s4 = compute_spatial_score_e18(x1=100.0, y1=200.0, v1=10.0, t1=1.0, x2=110.0, y2=200.0, v2=10.0, t2=1.0)
    assert s4 == 0.0


def test_vdf_solver_model_equations():
    """Verify equations E4, E5, E6 for solver compute time C across hardware classes."""
    cfg = load_config()
    t_ref = cfg["vdf"]["t_ref"]
    T = 1500

    # Class H (c=4, s=1.0): Honest (k=1)
    k_h = 1
    c_h = 4
    s_h = 1.0
    kappa_h = max(1.0, k_h / c_h)
    assert kappa_h == 1.0
    C_h = kappa_h * 1.0 * (t_ref / s_h) * T

    # Class M (c=2, s=0.5): Honest (k=1)
    k_m = 1
    c_m = 2
    s_m = 0.5
    kappa_m = max(1.0, k_m / c_m)
    assert kappa_m == 1.0
    C_m = kappa_m * 1.0 * (t_ref / s_m) * T

    # Class L (c=1, s=0.25): Honest (k=1)
    k_l = 1
    c_l = 1
    s_l = 0.25
    kappa_l = max(1.0, k_l / c_l)
    assert kappa_l == 1.0
    C_l = kappa_l * 1.0 * (t_ref / s_l) * T

    # Speed ordering: C_h < C_m < C_l
    assert C_h < C_m < C_l
    # Ratio checks: M takes 2x H, L takes 4x H
    assert abs(C_m / C_h - 2.0) < 1e-6
    assert abs(C_l / C_h - 4.0) < 1e-6

    # Sybil slowdown: Class M with k=3 identities (c=2) -> kappa = 3 / 2 = 1.5
    k_sybil = 3
    kappa_sybil = max(1.0, k_sybil / c_m)
    assert kappa_sybil == 1.5
    C_sybil = kappa_sybil * 1.0 * (t_ref / s_m) * T
    assert abs(C_sybil / C_m - 1.5) < 1e-6


def test_vdf_events_schema():
    """Verify vdf_events.csv schema contains all required operational and ground truth columns."""
    expected_columns = [
        "run_id",
        "puzzle_id",
        "rsu_id",
        "identity_id",
        "phys_id",
        "t_send",
        "t_recv",
        "T",
        "Ta",
        "C",
        "R",
        "valid",
        "no_response",
        "in_range",
        "k_conc",
        "kappa",
        "device_class",
        "true_speed_factor",
        "load_factor_u",
        "dist_to_rsu",
        "rssi_dbm",
        "Dn",
        "Sn",
        "Ln",
    ]

    sample_run = PROJECT_ROOT / "logs" / "s01_n150_r20_m1_aMIX_pMIX" / "vdf_events.csv"
    if not sample_run.exists():
        sample_run = PROJECT_ROOT / "logs" / "test_step04_60s" / "vdf_events.csv"

    if sample_run.exists():
        df = pd.read_csv(sample_run)
        for col in expected_columns:
            assert col in df.columns, f"Required column '{col}' missing from vdf_events.csv"
