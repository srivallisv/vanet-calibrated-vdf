"""Analyze Step 1 simulation results for loss statistics, MAC/PHY metrics, and V2V stats.
"""
from pathlib import Path
import pandas as pd
import numpy as np
import re

LOG_DIR = Path("logs/s01_n300_step1_4x4")

def analyze():
    true_pos_file = LOG_DIR / "true_positions.csv"
    beacons_file = LOG_DIR / "beacons.csv"
    v2v_file = LOG_DIR / "v2v_receptions.csv"
    stats_file = LOG_DIR / "stats.sca"

    print("=== 1. Beacon Transmission & Reception Analysis ===")
    df_pos = pd.read_csv(true_pos_file)
    print(f"Total beacons generated/sent: {len(df_pos):,}")

    # RSUs are at:
    # RSU 0: (150, 250)
    # RSU 1: (500, 600)
    # RSU 2: (550, 200)
    rsus = np.array([
        [150.0, 250.0],
        [500.0, 600.0],
        [550.0, 200.0]
    ])

    coords = df_pos[["true_x", "true_y"]].values
    # Distance to each RSU
    dists = np.min([np.linalg.norm(coords - rsu, axis=1) for rsu in rsus], axis=0)
    within_300 = dists <= 300.0
    n_within_300 = np.sum(within_300)
    pct_within_300 = 100.0 * n_within_300 / len(df_pos)
    print(f"Beacons sent within 300m of at least one RSU: {n_within_300:,} ({pct_within_300:.2f}%)")

    df_beacons = pd.read_csv(beacons_file)
    print(f"Total beacon reception rows logged by Fog: {len(df_beacons):,}")

    # Match each sent beacon to see if it was received by at least one RSU
    # Sent beacon key: (phys_id, round(t, 1)) or (phys_id, round(true_x, 1), round(true_y, 1))
    rx_keys = set(zip(df_beacons["phys_id"], np.round(df_beacons["claimed_x"], 1), np.round(df_beacons["claimed_y"], 1)))
    tx_keys = list(zip(df_pos["phys_id"], np.round(df_pos["true_x"], 1), np.round(df_pos["true_y"], 1)))

    tx_in_range_keys = [k for k, in_range in zip(tx_keys, within_300) if in_range]
    rx_within_range = sum(1 for k in tx_in_range_keys if k in rx_keys)
    rx_ratio = 100.0 * rx_within_range / n_within_300 if n_within_300 > 0 else 0.0

    print(f"Unique beacons received by >= 1 RSU (sent <= 300m): {rx_within_range:,} / {n_within_300:,} ({rx_ratio:.2f}%)")
    print(f"Target >= 60%: {'PASS' if rx_ratio >= 60.0 else 'FAIL'}")

    print("\n=== 2. V2V Reception Log Analysis ===")
    if v2v_file.exists():
        size_bytes = v2v_file.stat().st_size
        size_mb = size_bytes / (1024 * 1024)
        df_v2v = pd.read_csv(v2v_file)
        print(f"V2V file size: {size_mb:.2f} MB ({size_bytes:,} bytes)")
        print(f"V2V rows: {len(df_v2v):,}")
    else:
        print("V2V file does NOT exist!")

    print("\n=== 3. OMNeT++ / Veins MAC & PHY Loss Statistics ===")
    if stats_file.exists():
        with open(stats_file, "r", encoding="utf-8") as f:
            lines = f.readlines()

        rsu_stats = {0: {}, 1: {}, 2: {}}
        for line in lines:
            line = line.strip()
            # Match scalar lines: scalar VanetGridScenario.rsu[i].nic.mac1609_4 "name" value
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
            for k, v in sorted(rsu_stats[rsu_id].items()):
                if any(x in k.lower() for x in ["collision", "lost", "busy", "packet", "frame", "drop"]):
                    print(f"  {k}: {v}")
    else:
        print("stats.sca does NOT exist!")

if __name__ == "__main__":
    analyze()

