"""Comprehensive analysis and verification script for Step 3 simulation results.

Checks:
1. Attacker count equals round(rho * N_inserted).
2. Time-averaged active attacker share among vehicles on map after warm-up (t >= 60s) within 2 points of rho.
3. Sybil vehicles send k beacons per second (verified both per beacon round and over vehicle lifetime).
4. Claimed-position offset distribution for Sybils (all <= 30.0 m).
5. Genuine vehicles claimed position equals true position (offset == 0 m).
6. Sybil beacon delays between identities of one vehicle (0 to 0.8s max).
7. Coordinate check against native SUMO FCD output (< 1.0 m for true positions and genuine beacons).
8. 10-row sample of attackers.csv and beacons.csv.
"""

from pathlib import Path
import json
import xml.etree.ElementTree as ET
import pandas as pd
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def analyze_step03(run_id: str = "s01_n150_r20_mMix-1_amixed_p100"):
    log_dir = PROJECT_ROOT / "logs" / run_id
    att_csv = log_dir / "attackers.csv"
    b_csv = log_dir / "beacons.csv"
    tp_csv = log_dir / "true_positions.csv"
    fcd_xml = log_dir / "fcd_output.xml"
    rsu_json = PROJECT_ROOT / "sim" / "rsu_positions.json"

    print(f"============================================================")
    print(f"=== Step 3 Simulation Analysis for Run: {run_id} ===")
    print(f"============================================================\n")
    assert att_csv.exists(), f"Missing: {att_csv}"
    assert b_csv.exists(), f"Missing: {b_csv}"
    assert tp_csv.exists(), f"Missing: {tp_csv}"

    # 1. Load attackers roster
    df_att = pd.read_csv(att_csv, dtype={"phys_id": str})
    n_inserted = len(df_att)
    expected_att = int(round(0.20 * n_inserted))
    actual_att = int((df_att["scenario"] != "S0").sum())
    count_pass = (expected_att == actual_att)

    print(f"1. Attacker Count Check:")
    print(f"   Total inserted physical vehicles: {n_inserted}")
    print(f"   Expected attackers round(0.20 * {n_inserted}): {expected_att}")
    print(f"   Actual attackers in roster: {actual_att}")
    print(f"   Result: {'PASS' if count_pass else 'FAIL'}\n")

    # Attacker lookup map
    att_map = {}
    for _, row in df_att.iterrows():
        att_map[str(row["phys_id"])] = {
            "scenario": row["scenario"],
            "k": int(row["k"]),
            "is_attacker": (row["scenario"] != "S0"),
            "is_sybil": (row["scenario"] in ["S1", "S3"]),
            "y_sybil": int(row["y_sybil"]),
            "y_bh": int(row["y_bh"]),
            "y_mal": int(row["y_mal"]),
            "identities": set(str(row["identity_ids"]).split(";")),
        }

    # 2. Time-averaged active attacker share on map after warm-up (t >= 60 s)
    active_share_pass = False
    mean_active_share = 0.0
    fcd_data = {}
    if fcd_xml.exists():
        print("2. Parsing SUMO FCD Output for Active Road Presence and Coordinates...")
        tree = ET.parse(fcd_xml)
        root = tree.getroot()
        
        time_steps = []
        for step in root.findall("timestep"):
            t_val = round(float(step.get("time")), 1)
            vehs = step.findall("vehicle")
            for v in vehs:
                vid = str(v.get("id")).strip()
                vx = float(v.get("x"))
                vy = float(v.get("y"))
                fcd_data[(t_val, vid)] = (vx, vy)

            if t_val >= 60.0 and abs(round(t_val) - t_val) < 0.05:
                active_vehs = [v.get("id") for v in vehs]
                if active_vehs:
                    n_active = len(active_vehs)
                    n_active_att = sum(1 for vid in active_vehs if att_map.get(vid, {}).get("is_attacker", False))
                    time_steps.append({
                        "t": t_val,
                        "n_active": n_active,
                        "n_active_att": n_active_att,
                        "frac_att": n_active_att / n_active,
                    })

        df_steps = pd.DataFrame(time_steps)
        mean_active_share = df_steps["frac_att"].mean()
        diff_points = abs(mean_active_share - 0.20) * 100.0
        active_share_pass = (diff_points <= 2.0)

        print(f"   Timesteps sampled (t in [60s, 600s]): {len(df_steps)}")
        print(f"   Average active vehicles on road: {df_steps['n_active'].mean():.1f}")
        print(f"   Average active attackers on road: {df_steps['n_active_att'].mean():.1f}")
        print(f"   Time-averaged attacker share: {mean_active_share*100.0:.2f}% (target 20.0% +/- 2.0%)")
        print(f"   Deviation from target rho: {diff_points:.2f} percentage points")
        print(f"   Result: {'PASS' if active_share_pass else 'FAIL'}\n")
    else:
        print("2. FCD output file not found; skipping active road presence check.\n")

    # 3. Load true positions and beacons
    df_tp = pd.read_csv(tp_csv, dtype={"phys_id": str})
    df_b = pd.read_csv(b_csv, dtype={"phys_id": str, "identity_id": str})

    print(f"3. Beacon & Position Totals:")
    print(f"   Total true_positions logged: {len(df_tp):,}")
    print(f"   Total beacons received by RSUs: {len(df_b):,}\n")

    # Index true positions by (round(pos_time, 2), phys_id)
    df_tp_unique = df_tp.drop_duplicates(subset=["pos_time", "phys_id"])
    tp_lookup = {}
    for _, row in df_tp_unique.iterrows():
        key = (round(float(row["pos_time"]), 2), str(row["phys_id"]))
        tp_lookup[key] = (float(row["true_x"]), float(row["true_y"]), float(row["true_speed"]))

    # 4. Check Claimed vs True Position offsets
    genuine_offsets = []
    sybil_offsets = []
    sybil_speed_diffs = []

    for _, row in df_b.iterrows():
        pid = str(row["phys_id"])
        if pid.endswith(".0"):
            pid = pid[:-2]
        key = (round(float(row["pos_time"]), 2), pid)
        if key in tp_lookup:
            tx, ty, tspeed = tp_lookup[key]
            cx = float(row["claimed_x"])
            cy = float(row["claimed_y"])
            cspeed = float(row["claimed_speed"])
            offset = np.sqrt((cx - tx)**2 + (cy - ty)**2)
            speed_diff = cspeed - tspeed

            is_sybil = att_map.get(pid, {}).get("is_sybil", False)
            if is_sybil:
                sybil_offsets.append(offset)
                sybil_speed_diffs.append(speed_diff)
            else:
                genuine_offsets.append(offset)

    genuine_offsets = np.array(genuine_offsets)
    sybil_offsets = np.array(sybil_offsets)
    sybil_speed_diffs = np.array(sybil_speed_diffs)

    # Genuine check: offset == 0 (< 0.01 m numeric precision)
    max_gen_offset = genuine_offsets.max() if len(genuine_offsets) > 0 else 0.0
    gen_pass = (max_gen_offset < 0.01)
    print("4. Genuine Vehicle Claimed Position Check:")
    print(f"   Count of genuine beacons evaluated: {len(genuine_offsets):,}")
    print(f"   Max offset from true position: {max_gen_offset:.6f} m (target == 0 m)")
    print(f"   Result: {'PASS' if gen_pass else 'FAIL'}\n")

    # Sybil check: all offsets strictly <= 30.0 m
    max_sybil_offset = sybil_offsets.max() if len(sybil_offsets) > 0 else 0.0
    min_sybil_offset = sybil_offsets.min() if len(sybil_offsets) > 0 else 0.0
    median_sybil_offset = np.median(sybil_offsets) if len(sybil_offsets) > 0 else 0.0
    p95_sybil_offset = np.percentile(sybil_offsets, 95) if len(sybil_offsets) > 0 else 0.0
    sybil_offset_pass = (max_sybil_offset <= 30.0)

    print("5. Sybil Claimed-Position Offset Distribution Check:")
    print(f"   Count of Sybil beacons evaluated: {len(sybil_offsets):,}")
    print(f"   Min offset: {min_sybil_offset:.3f} m")
    print(f"   Median offset: {median_sybil_offset:.3f} m (theoretical for circle R=30m: 30*sqrt(0.5) = 21.21 m)")
    print(f"   95th percentile offset: {p95_sybil_offset:.3f} m")
    print(f"   Max offset: {max_sybil_offset:.3f} m (target <= 30.0 m)")
    print(f"   Speed noise std dev: {np.std(sybil_speed_diffs):.3f} m/s (theoretical: 2.0 m/s)")
    print(f"   Result: {'PASS' if sybil_offset_pass else 'FAIL'}\n")

    # 6. Sybil vehicles send k beacons per second & Identity delay check
    print("6. Sybil Beacon Rate and Inter-Identity Delay Check:")
    # (a) Per-round check (each round triggered once per second carrying pos_time)
    counts = df_tp.groupby(["phys_id", "pos_time"]).size().reset_index(name="beacons_per_round")
    counts["k"] = counts["phys_id"].map(lambda p: att_map.get(str(p), {}).get("k", 1))
    round_match = (counts["beacons_per_round"] == counts["k"]).mean()
    print(f"   Per-round transmissions matching exactly k: {round_match*100.0:.2f}% (rounds evaluated: {len(counts):,})")

    # (b) Lifetime beacon transmission rate per second
    stats = df_tp.groupby("phys_id").agg(
        t_min=("t", "min"),
        t_max=("t", "max"),
        n_beacons=("t", "count")
    ).reset_index()
    stats["lifetime"] = stats["t_max"] - stats["t_min"]
    stats["k"] = stats["phys_id"].map(lambda p: att_map.get(str(p), {}).get("k", 1))
    stats_steady = stats[stats["lifetime"] >= 10.0]
    stats_steady["beacons_per_sec"] = stats_steady["n_beacons"] / (stats_steady["lifetime"] + 1.0)

    rate_rates = {}
    for k_val in [1, 2, 3, 5]:
        sub = stats_steady[stats_steady["k"] == k_val]
        mean_rate = sub["beacons_per_sec"].mean()
        rate_rates[k_val] = mean_rate
        print(f"   k={k_val}: mean transmission rate = {mean_rate:.2f} beacons/s across {len(sub)} vehicles")

    rate_pass = (round_match >= 0.99) and (abs(rate_rates.get(1, 0) - 1.0) < 0.1) and (abs(rate_rates.get(2, 0) - 2.0) < 0.1) and (abs(rate_rates.get(3, 0) - 3.0) < 0.1) and (abs(rate_rates.get(5, 0) - 5.0) < 0.1)
    print(f"   Rate check result: {'PASS' if rate_pass else 'FAIL'}\n")

    # (c) Inter-identity delays
    df_b_sybil = df_b[df_b["phys_id"].map(lambda p: att_map.get(str(p), {}).get("is_sybil", False))]
    delays = []
    for (pid, pos_t), group in df_b_sybil.groupby(["phys_id", "pos_time"]):
        if len(group) > 1:
            t_min = group["t"].min()
            for t_val in group["t"]:
                delays.append(t_val - t_min)

    delays = np.array(delays)
    max_delay = delays.max() if len(delays) > 0 else 0.0
    print(f"   Sybil inter-identity delays observed:")
    print(f"   Min delay: {delays.min() if len(delays)>0 else 0.0:.4f} s")
    print(f"   Max delay: {max_delay:.4f} s (max theoretical for k=5: 0.2*4 = 0.8s)")
    delay_pass = (max_delay <= 0.85)
    print(f"   Delay check result: {'PASS' if delay_pass else 'FAIL'}\n")

    # 7. Coordinate verification against native SUMO FCD output (< 1.0 m)
    fcd_pass = False
    max_fcd_pos_diff = 0.0
    max_fcd_dist_diff = 0.0
    if fcd_data and rsu_json.exists():
        print("7. Coordinate & Distance Verification Against Native SUMO FCD Output (Defect X1):")
        with open(rsu_json, "r", encoding="utf-8") as f:
            rsu_cfg = json.load(f)
        rsu_map = {r["id"]: (r["x"], r["y"]) for r in rsu_cfg["rsus"]}

        fcd_comparisons = []
        # Sample genuine beacons to verify claimed coordinate agreement with SUMO
        df_b_gen = df_b[~df_b["phys_id"].map(lambda p: att_map.get(str(p), {}).get("is_sybil", False))]
        for _, row in df_b_gen.iterrows():
            vid = str(row["phys_id"]).strip()
            if vid.endswith(".0"):
                vid = vid[:-2]
            t_sample = float(row["pos_time"])
            key = (round(t_sample - 0.1, 1), vid)
            if key not in fcd_data:
                key = (round(t_sample, 1), vid)

            if key in fcd_data:
                sumo_x, sumo_y = fcd_data[key]
                cx, cy = float(row["claimed_x"]), float(row["claimed_y"])
                rsu_id = int(row["rsu_id"])
                logged_dist = float(row["dist_to_rsu"])
                rsu_x, rsu_y = rsu_map[rsu_id]
                sumo_dist = np.sqrt((sumo_x - rsu_x)**2 + (sumo_y - rsu_y)**2)

                pos_diff = np.sqrt((cx - sumo_x)**2 + (cy - sumo_y)**2)
                dist_diff = abs(logged_dist - sumo_dist)
                fcd_comparisons.append({"pos_diff": pos_diff, "dist_diff": dist_diff})

        df_fcd_comp = pd.DataFrame(fcd_comparisons)
        max_fcd_pos_diff = df_fcd_comp["pos_diff"].max()
        max_fcd_dist_diff = df_fcd_comp["dist_diff"].max()
        fcd_pass = (max_fcd_pos_diff < 1.0) and (max_fcd_dist_diff < 1.0)

        print(f"   Evaluated {len(df_fcd_comp):,} genuine beacon receptions against native SUMO FCD timesteps")
        print(f"   Max position difference: {max_fcd_pos_diff:.4f} m (target < 1.0 m)")
        print(f"   Max dist_to_rsu difference: {max_fcd_dist_diff:.4f} m (target < 1.0 m)")
        print(f"   Result: {'PASS' if fcd_pass else 'FAIL'}\n")

    # 8. Print 10-row samples
    print("8. 10-Row Sample of attackers.csv:")
    print(df_att.head(10).to_string(index=False))
    print("\n9. 10-Row Sample of beacons.csv:")
    print(df_b.head(10)[["t", "pos_time", "identity_id", "phys_id", "claimed_x", "claimed_y", "claimed_speed", "dist_to_rsu", "rssi_dbm"]].to_string(index=False))

    all_pass = count_pass and active_share_pass and gen_pass and sybil_offset_pass and rate_pass and delay_pass and fcd_pass
    print(f"\n============================================================")
    print(f"Step 3 Verification Summary: {'ALL PASS' if all_pass else 'FAIL'}")
    print(f"============================================================")
    return {
        "all_pass": all_pass,
        "count_pass": count_pass,
        "active_share_pass": active_share_pass,
        "mean_active_share": mean_active_share,
        "gen_pass": gen_pass,
        "sybil_offset_pass": sybil_offset_pass,
        "max_sybil_offset": max_sybil_offset,
        "median_sybil_offset": median_sybil_offset,
        "rate_pass": rate_pass,
        "rate_rates": rate_rates,
        "delay_pass": delay_pass,
        "fcd_pass": fcd_pass,
        "max_fcd_pos_diff": max_fcd_pos_diff,
        "max_fcd_dist_diff": max_fcd_dist_diff,
    }


if __name__ == "__main__":
    import sys
    res = analyze_step03()
    if not res["all_pass"]:
        sys.exit(1)
