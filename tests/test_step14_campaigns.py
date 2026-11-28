"""Unit tests for Step 14 Part A: Simulation Campaigns C-G and External Baselines.

Tests:
1. Campaign run counts: C=160, D=36, E=20, F=20, G=10, Total=246.
2. Mobility independence (Decision D14.1):
   - C, E, F, G use seeds 11-15.
   - D uses seeds 11-13.
   - 0 overlap with training/validation seeds (1-7) or test seeds (8-10).
3. Parameter consistency:
   - Campaign C: N=150, scenarios {S2, S3}, rhos {0.05, 0.10, 0.20, 0.30}, p {0.3, 0.5, 0.7, 1.0}.
   - Campaign D: N in {50, 100, 150, 200, 250, 300}, rho=0.20, scenario S3, p in {0.5, 1.0}.
4. Audit flags: C and D are supported; E, F, G are flagged as unsupported in C++/sim.
5. Runner file jobs/04_campaign_CDEFG.cmd exists and has CRLF line endings.
6. Baseline documentation docs/baselines_plan.md contains all required external baselines.
"""

from pathlib import Path
import pytest
import re

from scripts.run_campaign_CDEFG import get_campaign_runs

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_campaign_run_counts():
    """Verify exact run counts across Campaigns C-G."""
    runs = get_campaign_runs()
    assert len(runs) == 246, f"Expected 246 total runs, got {len(runs)}"

    by_camp = {}
    for r in runs:
        c = r["campaign"]
        by_camp[c] = by_camp.get(c, 0) + 1

    assert by_camp["C"] == 160, f"Campaign C should have 160 runs, got {by_camp['C']}"
    assert by_camp["D"] == 36, f"Campaign D should have 36 runs, got {by_camp['D']}"
    assert by_camp["E"] == 20, f"Campaign E should have 20 runs, got {by_camp['E']}"
    assert by_camp["F"] == 20, f"Campaign F should have 20 runs, got {by_camp['F']}"
    assert by_camp["G"] == 10, f"Campaign G should have 10 runs, got {by_camp['G']}"


def test_mobility_independence_d14_1():
    """Verify zero overlap with training seeds (1-7) or test seeds (8-10) per Decision D14.1."""
    runs = get_campaign_runs()
    train_val_seeds = set(range(1, 8))
    test_seeds = set(range(8, 11))
    forbidden_seeds = train_val_seeds | test_seeds

    for r in runs:
        s = r["seed"]
        c = r["campaign"]
        assert s not in forbidden_seeds, f"Seed {s} in Campaign {c} violates mobility independence (overlaps with A/B seeds)"

        if c in ("C", "E", "F", "G"):
            assert s in range(11, 16), f"Campaign {c} should use seeds 11-15, got seed {s}"
        elif c == "D":
            assert s in range(11, 14), f"Campaign D should use seeds 11-13, got seed {s}"


def test_campaign_parameters():
    """Verify parameter sets for Campaigns C and D match Guide specifications."""
    runs = get_campaign_runs()
    c_runs = [r for r in runs if r["campaign"] == "C"]
    d_runs = [r for r in runs if r["campaign"] == "D"]

    # Campaign C
    assert all(r["N"] == 150 for r in c_runs)
    assert set(r["scenario"] for r in c_runs) == {"S2", "S3"}
    assert set(r["rho"] for r in c_runs) == {0.05, 0.10, 0.20, 0.30}
    assert set(r["p"] for r in c_runs) == {0.3, 0.5, 0.7, 1.0}

    # Campaign D
    assert set(r["N"] for r in d_runs) == {50, 100, 150, 200, 250, 300}
    assert all(r["scenario"] == "S3" for r in d_runs)
    assert all(r["rho"] == 0.20 for r in d_runs)
    assert set(r["p"] for r in d_runs) == {0.5, 1.0}


def test_simulation_support_flags():
    """Verify C & D are marked supported; E, F, G are flagged unsupported."""
    runs = get_campaign_runs()
    for r in runs:
        c = r["campaign"]
        if c in ("C", "D"):
            assert r["supported"] is True, f"Campaign {c} should be marked supported"
        else:
            assert r["supported"] is False, f"Campaign {c} should be marked unsupported in sim"


def test_job_04_cmd_crlf():
    """Verify jobs/04_campaign_CDEFG.cmd exists and uses CRLF line endings."""
    cmd_path = PROJECT_ROOT / "jobs" / "04_campaign_CDEFG.cmd"
    assert cmd_path.exists(), "jobs/04_campaign_CDEFG.cmd must exist"

    raw = cmd_path.read_bytes()
    assert b"\r\n" in raw, "File must contain CRLF line endings"
    stripped = raw.replace(b"\r\n", b"")
    assert b"\n" not in stripped, "File must not contain standalone LF line endings"


def test_baselines_plan_document():
    """Verify docs/baselines_plan.md contains all external baselines and strict rules."""
    doc_path = PROJECT_ROOT / "docs" / "baselines_plan.md"
    assert doc_path.exists(), "docs/baselines_plan.md must exist"

    content = doc_path.read_text(encoding="utf-8")
    assert "Voiceprint" in content
    assert "PoW + Location Trajectory Clustering" in content
    assert "VeMisNet-style Bi-LSTM" in content
    assert "Gradient Boosted Trees" in content or "XGBoost" in content
    assert "Classic Watchdog" in content
    assert "Classical ML on Forwarding Features" in content
    assert "R5" in content
    assert "Golden Rule" in content or "reimplemented" in content
    assert "Different Dataset" in content

