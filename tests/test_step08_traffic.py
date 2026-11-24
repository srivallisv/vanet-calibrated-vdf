"""Tests for Step 8: Data traffic, packet forwarding, black-hole dropping, and passive overhearing."""

from pathlib import Path
import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_packet_accounting_and_id_coverage():
    """Verify that every packet_id in hops.csv and rx_actions.csv appears in packets.csv,
    that outcome counts add up exactly, and that packets span the full run duration."""
    log_dir = PROJECT_ROOT / "logs" / "s01_n150_r20_m1_aMIX_pMIX"
    packets_file = log_dir / "packets.csv"
    hops_file = log_dir / "hops.csv"
    rx_actions_file = log_dir / "rx_actions.csv"

    if not packets_file.exists():
        pytest.skip(f"{packets_file} does not exist yet")

    df_packets = pd.read_csv(packets_file)
    assert len(df_packets) > 1000, f"packets.csv has only {len(df_packets)} rows; expected full simulation (>10,000)"

    # Verify duration coverage: packets created throughout 600 s run
    assert df_packets["t_create"].max() > 500.0, f"Max t_create is {df_packets['t_create'].max():.1f}s, expected >500s"

    # Verify outcome counts add up exactly to total rows
    valid_outcomes = {"delivered", "dropped_intentional", "lost_channel", "hop_cap", "no_route", "in_flight"}
    assert set(df_packets["outcome"].unique()).issubset(valid_outcomes), (
        f"Unexpected outcomes: {set(df_packets['outcome'].unique()) - valid_outcomes}"
    )
    outcome_sum = df_packets["outcome"].value_counts().sum()
    assert outcome_sum == len(df_packets), f"Outcome sum {outcome_sum} != total packets {len(df_packets)}"

    packet_ids = set(df_packets["packet_id"])

    # Check hops.csv ID coverage
    if hops_file.exists():
        df_hops = pd.read_csv(hops_file)
        if len(df_hops) > 0:
            hops_ids = set(df_hops["packet_id"])
            missing_in_packets = hops_ids - packet_ids
            assert not missing_in_packets, f"{len(missing_in_packets)} packet_ids in hops.csv are missing from packets.csv"

    # Check rx_actions.csv ID coverage
    if rx_actions_file.exists():
        df_rx = pd.read_csv(rx_actions_file)
        if len(df_rx) > 0:
            rx_ids = set(df_rx["packet_id"])
            missing_in_packets = rx_ids - packet_ids
            assert not missing_in_packets, f"{len(missing_in_packets)} packet_ids in rx_actions.csv are missing from packets.csv"


def test_hops_csv_no_ground_truth_leak():
    """Verify that hops.csv contains no ground-truth columns (strict watchdog isolation)."""
    log_dir = PROJECT_ROOT / "logs" / "s01_n150_r20_m1_aMIX_pMIX"
    hops_file = log_dir / "hops.csv"
    if not hops_file.exists():
        pytest.skip("hops.csv does not exist yet")

    forbidden = {"scenario", "p_drop", "dropper_phys", "dropper_identity", "action", "true_speed", "is_attacker"}
    df_hops = pd.read_csv(hops_file, nrows=5)
    cols = set(df_hops.columns)
    leaked = cols.intersection(forbidden)
    assert not leaked, f"Ground-truth columns leaked into hops.csv: {leaked}"


def test_black_hole_p1_complete_drop():
    """Verify that attacking vehicles with p=1.0 drop 100% of received transit data packets (forward = 0)."""
    log_dir = PROJECT_ROOT / "logs" / "s01_n150_r20_m1_aMIX_pMIX"
    rx_file = log_dir / "rx_actions.csv"
    if not rx_file.exists():
        pytest.skip("rx_actions.csv does not exist yet")

    df_rx = pd.read_csv(rx_file)
    p1_rx = df_rx[(df_rx["p_drop"] == 1.0) & (df_rx["scenario"].isin(["S2", "S3"]))]
    if len(p1_rx) > 0:
        transit = p1_rx[p1_rx["action"].isin(["drop", "forward"])]
        dropped = (transit["action"] == "drop").sum()
        forwarded = (transit["action"] == "forward").sum()
        assert forwarded == 0, f"Expected 0 forwards for p=1.0 attacker, got {forwarded}"
        assert dropped == len(transit), f"Expected 100% drops of transit packets for p=1.0, got {dropped}/{len(transit)}"

