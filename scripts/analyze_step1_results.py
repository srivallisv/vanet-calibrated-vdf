"""Analyze Step 1 simulation results for loss statistics, MAC/PHY metrics, distance bins, and V2V stats.
"""
from pathlib import Path
import pandas as pd
import numpy as np
import json
import re

LOG_DIR = Path("logs/s01_n300_step1_4x4")

def analyze():
    true_pos_file = LOG_DIR / "true_positions.csv"
    beacons_file = LOG_DIR / "beacons.csv"
    v2v_snap_file = LOG_DIR / "v2v_snapshots.csv"
    v2v_rec_file = LOG_DIR / "v2v_receptions.csv"
    v2v_sum_file = LOG_DIR / "v2v_summary.txt"
    stats_file = LOG_DIR / "stats.sca"
    range_test_file = Path("docs/range_test.json")

    print("=== 1. Beacon Transmission & Reception Analysis ===")
    df_pos = pd.read_csv(true_pos_file, dtype={"phys_id": str})
    print(f"Total beacons generated/sent: {len(df_pos):,}")

    rsus = np.array([
        [150.0, 250.0],
        [500.0, 600.0],
        [550.0, 200.0]
    ])

    coords = df_pos[["true_x", "true_y"]].values
    dists = np.min([np.linalg.norm(coords - rsu, axis=1) for rsu in rsus], axis=0)
    df_pos["dist_to_nearest_rsu"] = dists

    within_300 = dists <= 300.0
    n_within_300 = np.sum(within_300)
    pct_within_300 = 100.0 * n_within_300 / len(df_pos)
    print(f"Beacons sent within 300m of at least one RSU: {n_within_300:,} ({pct_within_300:.2f}%)")

    df_beacons = pd.read_csv(beacons_file, dtype={"phys_id": str, "identity_id": str})
    print(f"Total beacon reception rows logged by Fog: {len(df_beacons):,}")

    # Unique beacons received by at least one RSU: matched by (phys_id, seq_num) or (phys_id, round(pos_time, 2))
    if "seq_num" in df_beacons.columns and "seq_num" in df_pos.columns:
        rx_unique = set(zip(df_beacons["phys_id"].astype(str), df_beacons["seq_num"].astype(int)))
        tx_keys = list(zip(df_pos["phys_id"].astype(str), df_pos["seq_num"].astype(int)))
    else:
        rx_unique = set(zip(df_beacons["phys_id"].astype(str), np.round(df_beacons["pos_time"], 2)))
        tx_keys = list(zip(df_pos["phys_id"].astype(str), np.round(df_pos["pos_time"], 2)))

    tx_received = [k in rx_unique for k in tx_keys]
    df_pos["received_by_rsu"] = tx_received

    tx_in_range_received = df_pos[within_300]["received_by_rsu"].sum()
    rx_ratio = 100.0 * tx_in_range_received / n_within_300 if n_within_300 > 0 else 0.0

    print(f"Unique beacons received by >= 1 RSU (sent <= 300m): {tx_in_range_received:,} / {n_within_300:,} ({rx_ratio:.2f}%)")
    target_met = (rx_ratio >= 60.0)
    print(f"Target >= 60%: {'PASS' if target_met else 'FAIL'}")

    print("\n=== 2. RSU Reception Ratio by Distance Bin ===")
    standalone_map = {}
    if range_test_file.exists():
        with open(range_test_file, "r") as f:
            range_data = json.load(f)
            standalone_map = {item["distance_m"]: item["reception_ratio"] * 100.0 for item in range_data}

    bins = [
        ("0 - 100 m", 0.0, 100.0, standalone_map.get(100.0, 98.0)),
        ("100 - 200 m", 100.0, 200.0, (standalone_map.get(150.0, 93.1) + standalone_map.get(200.0, 86.2)) / 2.0),
        ("200 - 250 m", 200.0, 250.0, standalone_map.get(250.0, 74.7)),
        ("250 - 300 m", 250.0, 300.0, standalone_map.get(300.0, 45.9)),
        ("300 - 350 m", 300.0, 350.0, standalone_map.get(350.0, 9.3)),
    ]

    print(f"{'Distance Bin':<14} | {'Sent Beacons':<12} | {'Received by RSU':<15} | {'N=300 Ratio':<12} | {'Standalone Test':<15}")
    print("-" * 75)
    for name, low, high, standalone_val in bins:
        mask = (df_pos["dist_to_nearest_rsu"] >= low) & (df_pos["dist_to_nearest_rsu"] < high)
        n_sent = mask.sum()
        n_rx = df_pos[mask]["received_by_rsu"].sum()
        ratio = (100.0 * n_rx / n_sent) if n_sent > 0 else 0.0
        print(f"{name:<14} | {n_sent:<12,} | {n_rx:<15,} | {ratio:>10.2f}% | {standalone_val:>13.2f}%")

    print("\n=== 3. OMNeT++ / Veins MAC & PHY Loss Statistics per RSU ===")
    if stats_file.exists():
        with open(stats_file, "r", encoding="utf-8") as f:
            lines = f.readlines()

        rsu_stats = {0: {}, 1: {}, 2: {}}
        for line in lines:
            line = line.strip()
            m = re.match(r'scalar\s+VanetGridScenario\.rsu\[(\d+)\]\.(\S+)\s+"?([^"]+)"?\s+([0-9.eE+-]+)', line)
            if m:
                rsu_id = int(m.group(1))
                module = m.group(2)
                stat_name = m.group(3)
                val = float(m.group(4))
                key = f"{module}.{stat_name}"
                rsu_stats[rsu_id][key] = val

        for rsu_id in [0, 1, 2]:
            print(f"\n--- RSU {rsu_id} Statistics ---")
            snir_lost = rsu_stats[rsu_id].get("nic.mac1609_4.SNIRLostPackets", 0.0)
            busy_time = rsu_stats[rsu_id].get("nic.mac1609_4.totalBusyTime", 0.0)
            busy_frac = rsu_stats[rsu_id].get("nic.mac1609_4.channelBusy:timeavg", 0.0)
            rx_broadcasts = rsu_stats[rsu_id].get("nic.mac1609_4.ReceivedBroadcasts", 0.0)
            print(f"  Received Broadcasts: {rx_broadcasts:,.0f}")
            print(f"  SNIR Lost Packets:   {snir_lost:,.0f}")
            print(f"  Total Busy Time:     {busy_time:.4f} s")
            print(f"  Channel Busy Frac:   {busy_frac:.6f}")
    else:
        print("stats.sca does NOT exist!")

    print("\n=== 4. Average Number of Vehicles that Received Each Beacon ===")
    total_sent = len(df_pos)
    total_rx_v2v = 0
    if v2v_sum_file.exists():
        with open(v2v_sum_file, "r") as f:
            for line in f:
                if "total_v2v_receptions=" in line:
                    total_rx_v2v = int(line.split("=")[1].strip())
                elif "total_beacons_sent=" in line:
                    total_sent = int(line.split("=")[1].strip())
    elif v2v_rec_file.exists():
        df_v2v = pd.read_csv(v2v_rec_file)
        total_rx_v2v = len(df_v2v)

    avg_receivers = (total_rx_v2v / total_sent) if total_sent > 0 else 0.0
    print(f"Total Beacons Sent: {total_sent:,}")
    print(f"Total Peer V2V Receptions: {total_rx_v2v:,}")
    print(f"Average Vehicles Receiving Each Beacon: {avg_receivers:.2f}")

    print("\n=== 5. V2V Data Volume & Snapshot File Sizing ===")
    if v2v_snap_file.exists():
        snap_bytes = v2v_snap_file.stat().st_size
        snap_mb = snap_bytes / (1024 * 1024)
        df_snap = pd.read_csv(v2v_snap_file)
        snap_rows = len(df_snap)
        est_total_mb = snap_mb * 336
        est_total_gb = est_total_mb / 1024
        print(f"V2V Snapshots File Size (N=300, 600s): {snap_mb:.2f} MB ({snap_bytes:,} bytes)")
        print(f"V2V Snapshots Row Count: {snap_rows:,}")
        print(f"Estimated Total for Full 336-Run Campaign: {est_total_gb:.2f} GB ({est_total_mb:.1f} MB)")
    else:
        print("v2v_snapshots.csv does NOT exist!")

if __name__ == "__main__":
    analyze()
