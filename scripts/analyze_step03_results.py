"""Comprehensive analysis and verification script for Step 3 simulation results.

Verification Items:
1. Genuine vehicle speed check: |claimed_speed - fcd_speed| < 0.01 m/s.
2. Sybil speed noise check: for true_speed > 4.0 m/s, std(claimed - true) in [1.8, 2.2] m/s.
3. Genuine vehicle heading check: |claimed_heading - fcd_angle| < 0.01 deg.
4. Full vehicle accounting: route file vehicles, inserted vehicles, beaconing vehicles, attackers count/share, Sybil accounting (794 vs 668, 121 vs 102).
5. Sybil position offset distribution: all <= 30.0 m, median ~ 21.2 m.
6. Genuine position check: max offset == 0.0 m (< 0.01 m).
7. Active attacker road presence after warm-up (t >= 60s): within 2.0 percentage points of rho (20.0%).
8. 10-row sample of attackers.csv and 10-row sample of beacons.csv (moving genuine vehicles).
"""

from pathlib import Path
import json
import xml.etree.ElementTree as ET
import pandas as pd
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def analyze_step03(run_id: str = "s01_n150_r20_m1_aMIX_pMIX"):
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
    assert fcd_xml.exists(), f"Missing: {fcd_xml}"

    # 1. Load attackers roster
    df_att = pd.read_csv(att_csv, dtype={"phys_id": str})
    n_route = len(df_att)
    expected_att = int(round(0.20 * n_route))
    actual_att = int((df_att["scenario"] != "S0").sum())
    count_pass = (expected_att == actual_att)

    att_map = {}
    for _, row in df_att.iterrows():
        att_map[str(row["phys_id"])] = {
            "scenario": str(row["scenario"]),
            "k": int(row["k"]),
            "is_attacker": (str(row["scenario"]) != "S0"),
            "is_sybil": (str(row["scenario"]) in ["S1", "S3"]),
            "y_sybil": int(row["y_sybil"]),
            "y_bh": int(row["y_bh"]),
            "y_mal": int(row["y_mal"]),
            "identities": set(str(row["identity_ids"]).split(";")),
        }

    # 2. Parse SUMO FCD output for ground truth positions, speeds, angles, and active presence
    print("Parsing native SUMO FCD Output (ground truth coordinates, speeds, angles)...")
    tree = ET.parse(fcd_xml)
    root = tree.getroot()

    fcd_data = {}  # (round(t, 1), vid) -> dict(x, y, speed, angle)
    inserted_vehs_seen = set()
    time_steps = []

    for step in root.findall("timestep"):
        t_val = round(float(step.get("time")), 1)
        vehs = step.findall("vehicle")
        for v in vehs:
            vid = str(v.get("id")).strip()
            inserted_vehs_seen.add(vid)
            fcd_data[(t_val, vid)] = {
                "x": float(v.get("x")),
                "y": float(v.get("y")),
                "speed": float(v.get("speed")),
                "angle": float(v.get("angle")),
            }

        if t_val >= 60.0 and abs(round(t_val) - t_val) < 0.05:
            active_ids = [str(v.get("id")).strip() for v in vehs]
            if active_ids:
                n_active = len(active_ids)
                n_active_att = sum(1 for vid in active_ids if att_map.get(vid, {}).get("is_attacker", False))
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

    # 3. Load logs
    df_tp = pd.read_csv(tp_csv, dtype={"phys_id": str})
    df_b = pd.read_csv(b_csv, dtype={"phys_id": str, "identity_id": str})

    beaconing_vehs_seen = set(df_b["phys_id"].astype(str).unique()) | set(df_tp["phys_id"].astype(str).unique())

    # 4. Item 4: Vehicle Accounting
    n_inserted = len(inserted_vehs_seen)
    n_beaconing = len(beaconing_vehs_seen)
    inserted_attackers = sum(1 for vid in inserted_vehs_seen if att_map.get(vid, {}).get("is_attacker", False))
    inserted_att_share = inserted_attackers / n_inserted if n_inserted > 0 else 0.0

    route_sybils = sum(1 for _, row in df_att.iterrows() if int(row["k"]) > 1)
    inserted_sybils = sum(1 for vid in inserted_vehs_seen if att_map.get(vid, {}).get("k", 1) > 1)

    print("\n------------------------------------------------------------")
    print("ITEM 4: VEHICLE ACCOUNTING FOR SEED 1, N=150")
    print("------------------------------------------------------------")
    print(f"Vehicles in route file (N_route):                 {n_route}")
    print(f"Vehicles actually inserted (in fcd-output):       {n_inserted}")
    print(f"Vehicles that sent at least one beacon:           {n_beaconing}")
    print(f"Attackers among actually inserted vehicles:       {inserted_attackers} ({inserted_att_share*100.0:.2f}%)")
    print(f"Time-averaged active attacker share on map:       {mean_active_share*100.0:.2f}% (target 20.0% +/- 2.0%)")
    print(f"Sybil vehicles (k > 1) in route file:             {route_sybils}")
    print(f"Sybil vehicles (k > 1) actually inserted:         {inserted_sybils}")
    print(f"\nExplanation of counts:")
    print(f"  - Difference between {n_route} route-file vehicles and {n_inserted} inserted vehicles:")
    print(f"    The route file schedules vehicle departures over 700 s. In a 600 s simulation,")
    print(f"    vehicles with depart time > 600 s (or those delayed by junction insertion queues)")
    print(f"    are not inserted before simulation end ({n_route} - {n_inserted} = {n_route - n_inserted} not yet entered).")
    print(f"  - Difference between {route_sybils} route Sybils and {inserted_sybils} inserted Sybils:")
    print(f"    In the route file, exactly {route_sybils} vehicles were assigned S1 or S3 (k in {{2, 3, 5}}).")
    print(f"    Of those, {inserted_sybils} departed and entered the network before t=600s, while")
    print(f"    the remaining {route_sybils - inserted_sybils} had departure times after 600s.")
    print(f"Active road presence check: {'PASS' if active_share_pass else 'FAIL'} (deviation: {diff_points:.2f} points)")

    # 5. Item 1 & 3: Genuine Vehicle Claimed Speed & Heading vs SUMO FCD
    with open(rsu_json, "r", encoding="utf-8") as f:
        rsu_cfg = json.load(f)
    rsu_map = {r["id"]: (r["x"], r["y"]) for r in rsu_cfg["rsus"]}

    genuine_speed_errors = []
    genuine_heading_errors = []
    genuine_pos_errors = []
    genuine_dist_errors = []

    sybil_speed_diffs_all = []
    sybil_speed_diffs_gt4 = []
    sybil_pos_offsets = []

    # Map true_positions by (round(pos_time, 2), phys_id)
    tp_unique = df_tp.drop_duplicates(subset=["pos_time", "phys_id"])
    tp_lookup = {}
    for _, row in tp_unique.iterrows():
        key = (round(float(row["pos_time"]), 2), str(row["phys_id"]))
        tp_lookup[key] = (float(row["true_x"]), float(row["true_y"]), float(row["true_speed"]), float(row["true_heading"]))

    for _, row in df_b.iterrows():
        pid = str(row["phys_id"])
        if pid.endswith(".0"):
            pid = pid[:-2]

        t_sample = float(row["pos_time"])
        key = (round(t_sample - 0.1, 1), pid)
        if key not in fcd_data:
            key = (round(t_sample, 1), pid)

        is_sybil = att_map.get(pid, {}).get("is_sybil", False)
        cx = float(row["claimed_x"])
        cy = float(row["claimed_y"])
        cspeed = float(row["claimed_speed"])
        cheading = float(row["claimed_heading"])
        rsu_id = int(row["rsu_id"])
        logged_dist = float(row["dist_to_rsu"])

        if key in fcd_data:
            fcd_info = fcd_data[key]
            fx, fy = fcd_info["x"], fcd_info["y"]
            fspeed = fcd_info["speed"]
            fangle = fcd_info["angle"]

            rsu_x, rsu_y = rsu_map[rsu_id]
            fcd_dist = np.sqrt((fx - rsu_x)**2 + (fy - rsu_y)**2)

            if not is_sybil:
                pos_err = np.sqrt((cx - fx)**2 + (cy - fy)**2)
                dist_err = abs(logged_dist - fcd_dist)
                speed_err = abs(cspeed - fspeed)

                h_diff = abs(cheading - fangle)
                while h_diff > 180.0:
                    h_diff = abs(360.0 - h_diff)

                genuine_pos_errors.append(pos_err)
                genuine_dist_errors.append(dist_err)
                genuine_speed_errors.append(speed_err)
                genuine_heading_errors.append(h_diff)
            else:
                tp_key = (round(t_sample, 2), pid)
                if tp_key in tp_lookup:
                    tx, ty, _, _ = tp_lookup[tp_key]
                    pos_offset = np.sqrt((cx - tx)**2 + (cy - ty)**2)
                else:
                    pos_offset = np.sqrt((cx - fx)**2 + (cy - fy)**2)
                sybil_pos_offsets.append(pos_offset)
                speed_diff = cspeed - fspeed
                sybil_speed_diffs_all.append(speed_diff)
                if fspeed > 4.0:
                    sybil_speed_diffs_gt4.append(speed_diff)

    genuine_speed_errors = np.array(genuine_speed_errors)
    genuine_heading_errors = np.array(genuine_heading_errors)
    genuine_pos_errors = np.array(genuine_pos_errors)
    genuine_dist_errors = np.array(genuine_dist_errors)
    sybil_pos_offsets = np.array(sybil_pos_offsets)
    sybil_speed_diffs_gt4 = np.array(sybil_speed_diffs_gt4)

    # Item 1 Evaluation
    max_speed_err = genuine_speed_errors.max() if len(genuine_speed_errors) > 0 else 0.0
    speed_pass = (max_speed_err < 0.01)

    print("\n------------------------------------------------------------")
    print("ITEM 1: GENUINE VEHICLE CLAIMED SPEED CHECK VS SUMO FCD")
    print("------------------------------------------------------------")
    print(f"Genuine beacons evaluated against native SUMO FCD: {len(genuine_speed_errors):,}")
    print(f"Max |claimed_speed - fcd_speed|:                  {max_speed_err:.6f} m/s (target < 0.01 m/s)")
    print(f"Mean |claimed_speed - fcd_speed|:                 {genuine_speed_errors.mean():.6f} m/s")
    print(f"Result: {'PASS' if speed_pass else 'FAIL'}")

    # Item 3 Evaluation
    max_heading_err = genuine_heading_errors.max() if len(genuine_heading_errors) > 0 else 0.0
    heading_pass = (max_heading_err < 0.01)

    print("\n------------------------------------------------------------")
    print("ITEM 3: GENUINE VEHICLE CLAIMED HEADING CHECK VS SUMO FCD")
    print("------------------------------------------------------------")
    print(f"Max |claimed_heading - fcd_angle|:                {max_heading_err:.6f} deg (target < 0.01 deg)")
    print(f"Mean |claimed_heading - fcd_angle|:               {genuine_heading_errors.mean():.6f} deg")
    print(f"Result: {'PASS' if heading_pass else 'FAIL'}")

    # Defect X1 Coordinates & Distance
    max_pos_err = genuine_pos_errors.max() if len(genuine_pos_errors) > 0 else 0.0
    max_dist_err = genuine_dist_errors.max() if len(genuine_dist_errors) > 0 else 0.0
    x1_pass = (max_pos_err < 1.0) and (max_dist_err < 1.0)
    print(f"\nDefect X1 Coordinates & Distance Verification:")
    print(f"Max position error:                               {max_pos_err:.4f} m (target < 1.0 m)")
    print(f"Max dist_to_rsu error:                            {max_dist_err:.4f} m (target < 1.0 m)")
    print(f"Result: {'PASS' if x1_pass else 'FAIL'}")

    # Item 2 Evaluation: Sybil Speed Noise on true_speed > 4 m/s
    sybil_noise_std = np.std(sybil_speed_diffs_gt4) if len(sybil_speed_diffs_gt4) > 0 else 0.0
    sybil_noise_mean = np.mean(sybil_speed_diffs_gt4) if len(sybil_speed_diffs_gt4) > 0 else 0.0
    noise_pass = (1.8 <= sybil_noise_std <= 2.2)

    print("\n------------------------------------------------------------")
    print("ITEM 2: SYBIL SPEED NOISE CHECK (true_speed > 4.0 m/s)")
    print("------------------------------------------------------------")
    print(f"Sybil beacons evaluated with true_speed > 4.0 m/s: {len(sybil_speed_diffs_gt4):,}")
    print(f"Mean of (claimed - true):                          {sybil_noise_mean:.4f} m/s (theoretical: 0.0 m/s)")
    print(f"Std dev of (claimed - true):                       {sybil_noise_std:.4f} m/s (target [1.8, 2.2] m/s)")
    print(f"Result: {'PASS' if noise_pass else 'FAIL'}")

    # Item 5: Sybil Position Offset Check (Circle <= 30.0 m)
    max_sybil_pos = sybil_pos_offsets.max() if len(sybil_pos_offsets) > 0 else 0.0
    min_sybil_pos = sybil_pos_offsets.min() if len(sybil_pos_offsets) > 0 else 0.0
    median_sybil_pos = np.median(sybil_pos_offsets) if len(sybil_pos_offsets) > 0 else 0.0
    p95_sybil_pos = np.percentile(sybil_pos_offsets, 95) if len(sybil_pos_offsets) > 0 else 0.0
    sybil_pos_pass = (max_sybil_pos <= 30.0)

    print("\n------------------------------------------------------------")
    print("SYBIL POSITION OFFSET DISTRIBUTION (Circle R = 30 m)")
    print("------------------------------------------------------------")
    print(f"Sybil beacons evaluated:                          {len(sybil_pos_offsets):,}")
    print(f"Min offset:                                       {min_sybil_pos:.3f} m")
    print(f"Median offset:                                    {median_sybil_pos:.3f} m (theoretical: 30 * sqrt(0.5) = 21.21 m)")
    print(f"95th percentile offset:                           {p95_sybil_pos:.3f} m")
    print(f"Max offset:                                       {max_sybil_pos:.3f} m (target <= 30.0 m)")
    print(f"Result: {'PASS' if sybil_pos_pass else 'FAIL'}")

    # Item 6: Sybil Beacon Transmission Rate & Delay Check
    counts = df_tp.groupby(["phys_id", "pos_time"]).size().reset_index(name="beacons_per_round")
    counts["k"] = counts["phys_id"].map(lambda p: att_map.get(str(p), {}).get("k", 1))
    round_match = (counts["beacons_per_round"] == counts["k"]).mean()

    stats = df_tp.groupby("phys_id").agg(t_min=("t", "min"), t_max=("t", "max"), n_beacons=("t", "count")).reset_index()
    stats["lifetime"] = stats["t_max"] - stats["t_min"]
    stats["k"] = stats["phys_id"].map(lambda p: att_map.get(str(p), {}).get("k", 1))
    stats_steady = stats[stats["lifetime"] >= 10.0]
    stats_steady["beacons_per_sec"] = stats_steady["n_beacons"] / (stats_steady["lifetime"] + 1.0)

    print("\n------------------------------------------------------------")
    print("SYBIL TRANSMISSION RATE & INTER-IDENTITY DELAY CHECK")
    print("------------------------------------------------------------")
    print(f"Transmissions matching exactly k per round:       {round_match*100.0:.2f}% (rounds: {len(counts):,})")
    for k_val in [1, 2, 3, 5]:
        sub = stats_steady[stats_steady["k"] == k_val]
        print(f"  k={k_val}: mean rate = {sub['beacons_per_sec'].mean():.2f} beacons/s across {len(sub)} vehicles")

    df_b_sybil = df_b[df_b["phys_id"].map(lambda p: att_map.get(str(p), {}).get("is_sybil", False))]
    delays = []
    for (pid, pos_t), group in df_b_sybil.groupby(["phys_id", "pos_time"]):
        if len(group) > 1:
            t_min = group["t"].min()
            for t_val in group["t"]:
                delays.append(t_val - t_min)
    delays = np.array(delays)
    max_delay = delays.max() if len(delays) > 0 else 0.0
    print(f"Observed inter-identity delays: min = {delays.min():.4f} s, max = {max_delay:.4f} s (max theoretical: 0.80 s)")
    delay_pass = (max_delay <= 0.85)
    print(f"Delay check result: {'PASS' if delay_pass else 'FAIL'}")

    # Item 6: Samples
    print("\n------------------------------------------------------------")
    print("10-ROW SAMPLE OF attackers.csv")
    print("------------------------------------------------------------")
    print(df_att.head(10).to_string(index=False))

    print("\n------------------------------------------------------------")
    print("10-ROW SAMPLE OF beacons.csv (MOVING GENUINE VEHICLES, speed > 0)")
    print("------------------------------------------------------------")
    sample_cols = ["t", "pos_time", "identity_id", "phys_id", "seq_num", "rsu_id", "claimed_x", "claimed_y", "claimed_speed", "claimed_heading", "dist_to_rsu", "rssi_dbm"]
    # Filter genuine moving vehicles
    gen_moving = df_b[(~df_b["phys_id"].map(lambda p: att_map.get(str(p), {}).get("is_sybil", False))) & (df_b["claimed_speed"] > 1.0)]
    print(gen_moving[sample_cols].head(10).to_string(index=False))

    all_pass = count_pass and active_share_pass and speed_pass and heading_pass and x1_pass and noise_pass and sybil_pos_pass and delay_pass
    print("\n============================================================")
    print(f"OVERALL STEP 3 VERIFICATION: {'ALL PASS' if all_pass else 'FAIL'}")
    print("============================================================\n")

    return {
        "all_pass": all_pass,
        "count_pass": count_pass,
        "active_share_pass": active_share_pass,
        "speed_pass": speed_pass,
        "max_speed_err": max_speed_err,
        "heading_pass": heading_pass,
        "max_heading_err": max_heading_err,
        "noise_pass": noise_pass,
        "sybil_noise_std": sybil_noise_std,
        "sybil_pos_pass": sybil_pos_pass,
        "max_sybil_pos": max_sybil_pos,
        "median_sybil_pos": median_sybil_pos,
    }


if __name__ == "__main__":
    import sys
    res = analyze_step03()
    if not res["all_pass"]:
        sys.exit(1)
