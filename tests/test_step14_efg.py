"""Unit tests for Step 14 Campaigns E, F, G configuration, roster, and runner.

Covers:
- config.yaml additions: sigma_L_values, m_cal_values, sandbag_factors
- create_attackers_roster with sandbag_factor ground truth assignment
- get_efg_runs producing exactly 50 unique runs across seeds 11-15
- jobs/05_campaign_EFG.cmd presence and structure
"""

import json
from pathlib import Path
import pytest
import yaml

from src.config_loader import load_config
from src.attackers import create_attackers_roster, save_attackers_csv, save_attackers_json
from scripts.run_campaign_EFG import get_efg_runs

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_config_efg_parameters():
    """Verify config.yaml contains all required E, F, G parameters."""
    cfg = load_config()

    assert "devices" in cfg
    assert "sigma_L_values" in cfg["devices"]
    assert cfg["devices"]["sigma_L_values"] == [0.05, 0.08, 0.12, 0.20]

    assert "calibration" in cfg
    assert "m_cal_values" in cfg["calibration"]
    assert cfg["calibration"]["m_cal_values"] == [2, 4, 6, 10]

    assert "attackers" in cfg
    assert "sandbag_factors" in cfg["attackers"]
    assert cfg["attackers"]["sandbag_factors"] == [1.5, 2.0]


def test_create_attackers_roster_sandbag_factor(tmp_path):
    """Verify sandbag_factor is assigned to S1 attackers and preserved in outputs."""
    # Create a minimal route file with 10 vehicles
    route_file = tmp_path / "test.rou.xml"
    content = '<routes>\n' + '\n'.join([f'  <vehicle id="veh_{i}" depart="{i}.0" />' for i in range(10)]) + '\n</routes>'
    route_file.write_text(content, encoding="utf-8")

    df = create_attackers_roster(
        route_file=route_file,
        rho=0.20,
        scenario_mode="S1",
        sandbag_factor=1.5,
        seed=42,
    )

    assert "sandbag_factor" in df.columns
    # With 10 vehicles and rho=0.20, 2 are S1 attackers
    attackers = df[df["scenario"] == "S1"]
    genuine = df[df["scenario"] == "S0"]

    assert len(attackers) == 2
    assert len(genuine) == 8

    for _, row in attackers.iterrows():
        assert row["sandbag_factor"] == 1.5
        assert row["y_sybil"] == 1
        assert row["y_mal"] == 1

    for _, row in genuine.iterrows():
        assert row["sandbag_factor"] == 1.0
        assert row["y_sybil"] == 0
        assert row["y_mal"] == 0

    # Test saving to CSV
    csv_path = tmp_path / "attackers.csv"
    save_attackers_csv(df, csv_path)
    assert csv_path.exists()
    df_read = df_read = df.__class__.from_csv(csv_path) if hasattr(df, "from_csv") else None
    import pandas as pd
    df_read = pd.read_csv(csv_path)
    assert "sandbag_factor" in df_read.columns
    assert set(df_read["sandbag_factor"].unique()) == {1.0, 1.5}

    # Test saving to JSON
    json_path = tmp_path / "attackers.json"
    save_attackers_json(df, json_path)
    assert json_path.exists()
    with open(json_path, "r", encoding="utf-8") as f:
        lookup = json.load(f)
    for row in attackers.itertuples():
        assert lookup[str(row.phys_id)]["sandbag_factor"] == 1.5
    for row in genuine.itertuples():
        assert lookup[str(row.phys_id)]["sandbag_factor"] == 1.0


def test_get_efg_runs_count_and_uniqueness():
    """Verify get_efg_runs generates exactly 50 distinct runs with valid parameters."""
    runs = get_efg_runs()
    assert len(runs) == 50

    run_ids = [r["run_id"] for r in runs]
    assert len(run_ids) == len(set(run_ids)), "All 50 run IDs must be unique"

    campaign_counts = {}
    for r in runs:
        c = r["campaign"]
        campaign_counts[c] = campaign_counts.get(c, 0) + 1
        assert r["seed"] in range(11, 16), "Seeds must be in 11-15 (Decision D14.1)"
        assert r["N"] == 150
        assert r["rho"] == 0.20
        assert r["mix"] == "Mix-1"
        assert r["scenario"] == "S1"
        assert r["p"] == 0.0

    assert campaign_counts == {"E": 20, "F": 20, "G": 10}

    # Verify Campaign E parameters
    runs_e = [r for r in runs if r["campaign"] == "E"]
    assert set(r["sigma_L"] for r in runs_e) == {0.05, 0.08, 0.12, 0.20}
    assert all(r["m_cal"] == 6 for r in runs_e)
    assert all(r["sandbag_factor"] == 1.0 for r in runs_e)

    # Verify Campaign F parameters
    runs_f = [r for r in runs if r["campaign"] == "F"]
    assert set(r["m_cal"] for r in runs_f) == {2, 4, 6, 10}
    assert all(r["sigma_L"] == 0.08 for r in runs_f)
    assert all(r["sandbag_factor"] == 1.0 for r in runs_f)

    # Verify Campaign G parameters
    runs_g = [r for r in runs if r["campaign"] == "G"]
    assert set(r["sandbag_factor"] for r in runs_g) == {1.5, 2.0}
    assert all(r["sigma_L"] == 0.08 for r in runs_g)
    assert all(r["m_cal"] == 6 for r in runs_g)


def test_job_05_cmd_exists():
    """Verify jobs/05_campaign_EFG.cmd exists and contains proper execution calls."""
    cmd_file = PROJECT_ROOT / "jobs" / "05_campaign_EFG.cmd"
    assert cmd_file.exists()
    content = cmd_file.read_text(encoding="utf-8")
    assert "run_campaign_EFG.py" in content
    assert "pytest" in content
