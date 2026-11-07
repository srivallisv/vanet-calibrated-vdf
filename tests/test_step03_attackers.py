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
    assert "active road presence" in content.lower() or "active attacker" in content.lower()


def test_decision_d3_2_recorded():
    """Confirm Decision D3.2 is logged in docs/decisions.md."""
    dec_file = PROJECT_ROOT / "docs" / "decisions.md"
    assert dec_file.exists()
    content = dec_file.read_text(encoding="utf-8")
    assert "D3.2" in content
    assert "aMIX" in content
    assert "pMIX" in content


def test_run_id_formatting():
    """Confirm format_run_id matches Guide Step 16 and Prompt decisions."""
    from scripts.run_simulation import format_run_id
    rid_mixed = format_run_id(seed=1, n=150, rho=0.20, mix="Mix-1", scenario="mixed")
    assert rid_mixed == "s01_n150_r20_m1_aMIX_pMIX"

    rid_s1 = format_run_id(seed=1, n=150, rho=0.20, mix="Mix-0", scenario="S1", p=1.0)
    assert rid_s1 == "s01_n150_r20_m0_aS1_p100"


def test_genuine_speed_and_heading_fcd():
    """Verify genuine vehicles claim exact speed and heading matching SUMO FCD output."""
    import xml.etree.ElementTree as ET

    run_dir = PROJECT_ROOT / "logs" / "s01_n150_r20_m1_aMIX_pMIX"
    b_csv = run_dir / "beacons.csv"
    fcd_xml = run_dir / "fcd_output.xml"
    att_csv = run_dir / "attackers.csv"
    if not (b_csv.exists() and fcd_xml.exists() and att_csv.exists()):
        pytest.skip("Requires simulation run s01_n150_r20_m1_aMIX_pMIX")

    df_att = pd.read_csv(att_csv, dtype={"phys_id": str})
    sybil_pids = set(df_att[df_att["scenario"].isin(["S1", "S3"])]["phys_id"])

    df_b = pd.read_csv(b_csv, dtype={"phys_id": str})
    df_b_gen = df_b[~df_b["phys_id"].isin(sybil_pids)]

    # Parse FCD timesteps for a sample of beacons
    tree = ET.parse(fcd_xml)
    root = tree.getroot()
    fcd_lookup = {}
    for step in root.findall("timestep"):
        t_val = round(float(step.get("time")), 1)
        for v in step.findall("vehicle"):
            fcd_lookup[(t_val, str(v.get("id")).strip())] = (float(v.get("speed")), float(v.get("angle")))

    speed_diffs = []
    heading_diffs = []
    for _, row in df_b_gen.head(2000).iterrows():
        vid = str(row["phys_id"]).strip()
        t_sample = float(row["pos_time"])
        key = (round(t_sample - 0.1, 1), vid)
        if key not in fcd_lookup:
            key = (round(t_sample, 1), vid)

        if key in fcd_lookup:
            fspeed, fangle = fcd_lookup[key]
            speed_diffs.append(abs(float(row["claimed_speed"]) - fspeed))

            h_diff = abs(float(row["claimed_heading"]) - fangle)
            while h_diff > 180.0:
                h_diff = abs(360.0 - h_diff)
            heading_diffs.append(h_diff)

    assert len(speed_diffs) > 100
    assert max(speed_diffs) < 0.01, f"Max speed error {max(speed_diffs)} >= 0.01 m/s"
    assert max(heading_diffs) < 0.01, f"Max heading error {max(heading_diffs)} >= 0.01 deg"


def test_sybil_speed_noise_std():
    """Verify Sybil speed noise std in [1.8, 2.2] m/s for j >= 2, and j=1 has true speed."""
    import xml.etree.ElementTree as ET

    run_dir = PROJECT_ROOT / "logs" / "s01_n150_r20_m1_aMIX_pMIX"
    b_csv = run_dir / "beacons.csv"
    fcd_xml = run_dir / "fcd_output.xml"
    att_csv = run_dir / "attackers.csv"
    if not (b_csv.exists() and fcd_xml.exists() and att_csv.exists()):
        pytest.skip("Requires simulation run s01_n150_r20_m1_aMIX_pMIX")

    df_att = pd.read_csv(att_csv, dtype={"phys_id": str})
    sybils = df_att[df_att["scenario"].isin(["S1", "S3"])]
    sybil_j1 = set(sybils["identity_ids"].apply(lambda s: s.split(";")[0]))
    sybil_j_ge2 = set()
    for ids in sybils["identity_ids"]:
        for x in str(ids).split(";")[1:]:
            sybil_j_ge2.add(x)

    df_b = pd.read_csv(b_csv, dtype={"phys_id": str})

    tree = ET.parse(fcd_xml)
    root = tree.getroot()
    fcd_lookup = {}
    for step in root.findall("timestep"):
        t_val = round(float(step.get("time")), 1)
        for v in step.findall("vehicle"):
            fcd_lookup[(t_val, str(v.get("id")).strip())] = float(v.get("speed"))

    noise_samples_j_ge2 = []
    noise_samples_j1 = []
    for _, row in df_b.iterrows():
        ident = str(row["identity_id"])
        if ident in sybil_j_ge2 or ident in sybil_j1:
            vid = str(row["phys_id"]).strip()
            t_sample = float(row["pos_time"])
            key = (round(t_sample - 0.1, 1), vid)
            if key not in fcd_lookup:
                key = (round(t_sample, 1), vid)

            if key in fcd_lookup:
                fspeed = fcd_lookup[key]
                if fspeed > 4.0:
                    diff = float(row["claimed_speed"]) - fspeed
                    if ident in sybil_j_ge2:
                        noise_samples_j_ge2.append(diff)
                    else:
                        noise_samples_j1.append(diff)

    assert len(noise_samples_j_ge2) > 500
    std_noise = np.std(noise_samples_j_ge2)
    assert 1.8 <= std_noise <= 2.2, f"Sybil j>=2 speed noise std {std_noise:.4f} outside [1.8, 2.2]"

    assert len(noise_samples_j1) > 100
    max_err_j1 = np.max(np.abs(noise_samples_j1))
    assert max_err_j1 < 0.01, f"Sybil j=1 max speed error {max_err_j1:.4f} >= 0.01 m/s"


