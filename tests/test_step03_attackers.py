"""Unit and Integration Tests for Step 3: Vehicles, Identities, and Attackers.

Tests:
1. Attacker count rule: n_att == round(rho * N_inserted).
2. Opaque pseudonym format and uniqueness: format ps_[0-9a-f]{8}, no collision, identical format across genuine and attackers.
3. Scenario distribution: S1/S2/S3 within 5 percentage points of 0.25/0.25/0.50 over 10 seeds.
4. Sybil k distribution: k in {2, 3, 5} for S1/S3; k == 1 for S0/S2.
5. Ground truth labels match Guide Part 1.5 for S0..S3.
6. Hardware mix integrity: attackers and genuine draw device classes from Mix-1 fleet mix.
7. Decision D3.1 logged in docs/decisions.md.
"""

from pathlib import Path
import re
import pytest
import numpy as np
import pandas as pd

from src.attackers import create_attackers_roster, get_inserted_vehicle_ids

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ROUTE_FILE = PROJECT_ROOT / "sim" / "routes_s01_n150.rou.xml"


def test_attacker_count_rule():
    """Verify attacker count equals round(rho * N_inserted) for multiple rhos."""
    n_inserted = len(get_inserted_vehicle_ids(ROUTE_FILE))
    assert n_inserted > 0

    for rho in [0.0, 0.10, 0.20, 0.30, 0.40]:
        df = create_attackers_roster(ROUTE_FILE, rho=rho, seed=1)
        expected_att = int(round(rho * n_inserted))
        actual_att = int((df["scenario"] != "S0").sum())
        assert actual_att == expected_att, f"Failed for rho={rho}: {actual_att} != {expected_att}"


def test_opaque_pseudonym_format():
    """Verify pseudonyms are opaque, formatted as ps_[0-9a-f]{8}, and unique."""
    df = create_attackers_roster(ROUTE_FILE, rho=0.20, seed=42)
    regex = re.compile(r"^ps_[0-9a-f]{8}$")

    all_ids = []
    for _, row in df.iterrows():
        id_list = str(row["identity_ids"]).split(";")
        for pid in id_list:
            assert regex.match(pid), f"Invalid pseudonym format: {pid}"
            all_ids.append(pid)

    assert len(all_ids) == len(set(all_ids)), "Duplicate pseudonyms detected in roster"


def test_scenario_shares_mixed():
    """Verify S1, S2, S3 shares over 10 seeds are within 5 points of 0.25, 0.25, 0.50."""
    s1_counts, s2_counts, s3_counts, total_att = 0, 0, 0, 0

    for seed in range(1, 11):
        rou = PROJECT_ROOT / "sim" / f"routes_s{seed:02d}_n150.rou.xml"
        df = create_attackers_roster(rou, rho=0.20, scenario_mode="mixed", seed=seed)
        df_att = df[df["scenario"] != "S0"]
        total_att += len(df_att)
        counts = df_att["scenario"].value_counts().to_dict()
        s1_counts += counts.get("S1", 0)
        s2_counts += counts.get("S2", 0)
        s3_counts += counts.get("S3", 0)

    p_s1 = s1_counts / total_att
    p_s2 = s2_counts / total_att
    p_s3 = s3_counts / total_att

    assert abs(p_s1 - 0.25) <= 0.05, f"S1 share {p_s1:.4f} outside [0.20, 0.30]"
    assert abs(p_s2 - 0.25) <= 0.05, f"S2 share {p_s2:.4f} outside [0.20, 0.30]"
    assert abs(p_s3 - 0.50) <= 0.05, f"S3 share {p_s3:.4f} outside [0.45, 0.55]"


def test_sybil_k_distribution():
    """Verify k in {2, 3, 5} for S1/S3 and k == 1 for S0/S2."""
    df = create_attackers_roster(ROUTE_FILE, rho=0.20, scenario_mode="mixed", seed=1)

    s1_s3 = df[df["scenario"].isin(["S1", "S3"])]
    assert set(s1_s3["k"].unique()).issubset({2, 3, 5})
    assert len(s1_s3["k"].unique()) == 3, "Not all k in {2, 3, 5} were assigned"

    s0_s2 = df[df["scenario"].isin(["S0", "S2"])]
    assert set(s0_s2["k"].unique()) == {1}


def test_label_table_ground_truth():
    """Verify label table equals Guide Part 1.5 for S0..S3."""
    df = create_attackers_roster(ROUTE_FILE, rho=0.20, scenario_mode="mixed", seed=1)

    for _, row in df.iterrows():
        scen = row["scenario"]
        ys, yb, ym = row["y_sybil"], row["y_bh"], row["y_mal"]
        if scen == "S0":
            assert (ys, yb, ym) == (0, 0, 0)
        elif scen == "S1":
            assert (ys, yb, ym) == (1, 0, 1)
        elif scen == "S2":
            assert (ys, yb, ym) == (0, 1, 1)
        elif scen == "S3":
            assert (ys, yb, ym) == (1, 1, 1)


def test_hardware_assignment_integrity():
    """Verify attackers and genuine vehicles draw device classes from Mix-1."""
    df = create_attackers_roster(ROUTE_FILE, rho=0.20, mix="Mix-1", seed=1)

    assert set(df["device_class"].unique()).issubset({"H", "M", "L"})
    assert (df["true_speed_factor"] > 0).all()

    # Check that attackers also have classes H, M, L
    df_att = df[df["scenario"] != "S0"]
    assert set(df_att["device_class"].unique()) == {"H", "M", "L"}


def test_decision_d3_1_recorded():
    """Confirm Decision D3.1 is logged in docs/decisions.md."""
    dec_file = PROJECT_ROOT / "docs" / "decisions.md"
    assert dec_file.exists()
    content = dec_file.read_text(encoding="utf-8")
    assert "D3.1" in content
    assert "Attacker count definition" in content
