"""Coordinate and distance verification against native SUMO FCD output.

Specification:
- Guide Step 1.7 / Defect X1
- Prompt user instruction: The 1 m distance check must compare our logged SUMO-frame
  position and dist_to_rsu with SUMO's own fcd-output for the same vehicle and time,
  not with a Veins conversion.
"""

from pathlib import Path
import xml.etree.ElementTree as ET
import pandas as pd
import numpy as np
import json


def verify_sumo_fcd_distance(
    beacons_csv: Path,
    fcd_xml: Path,
    rsu_positions_json: Path = Path("sim/rsu_positions.json"),
    tolerance_m: float = 1.0,
) -> dict:
    """Compare logged beacon positions and dist_to_rsu against native SUMO fcd-output."""
    assert beacons_csv.exists(), f"Beacons log not found: {beacons_csv}"
    assert fcd_xml.exists(), f"SUMO FCD output not found: {fcd_xml}"

    with open(rsu_positions_json, "r", encoding="utf-8") as f:
        rsu_cfg = json.load(f)
    rsu_map = {r["id"]: (r["x"], r["y"]) for r in rsu_cfg["rsus"]}

    # Load beacons with string IDs
    df_beacons = pd.read_csv(beacons_csv, dtype={"phys_id": str, "identity_id": str})
    assert len(df_beacons) > 0, "Beacons CSV is empty"

    # Parse SUMO FCD output into index: (round(time, 1), veh_id) -> (x, y)
    tree = ET.parse(fcd_xml)
    root = tree.getroot()
    fcd_data = {}
    for step in root.findall("timestep"):
        t_val = round(float(step.get("time")), 1)
        for v in step.findall("vehicle"):
            vid = str(v.get("id")).strip()
            vx = float(v.get("x"))
            vy = float(v.get("y"))
            fcd_data[(t_val, vid)] = (vx, vy)

    # Spot-check rows from beacons log
    comparisons = []
    for idx, row in df_beacons.iterrows():
        vid = str(row["phys_id"]).strip()
        if vid.endswith(".0"):
            vid = vid[:-2]

        if "pos_time" in row:
            t_sample = float(row["pos_time"])
            # In SUMO FCD output, timesteps index the beginning of each 0.1s simulation step interval (t - 0.1)
            key = (round(t_sample - 0.1, 1), vid)
            if key not in fcd_data:
                key = (round(t_sample, 1), vid)
        else:
            t_beacon = round(float(row["t"]) - 0.1, 1)
            key = (t_beacon, vid)

        if key in fcd_data:
            sumo_x, sumo_y = fcd_data[key]
            logged_x = float(row["claimed_x"])
            logged_y = float(row["claimed_y"])
            rsu_id = int(row["rsu_id"])
            logged_dist = float(row["dist_to_rsu"])

            rsu_x, rsu_y = rsu_map[rsu_id]
            sumo_ground_truth_dist = np.sqrt((sumo_x - rsu_x) ** 2 + (sumo_y - rsu_y) ** 2)

            pos_diff = np.sqrt((logged_x - sumo_x) ** 2 + (logged_y - sumo_y) ** 2)
            dist_diff = abs(logged_dist - sumo_ground_truth_dist)

            comparisons.append({
                "time": float(row["t"]),
                "vehicle_id": vid,
                "rsu_id": rsu_id,
                "logged_pos": (logged_x, logged_y),
                "sumo_fcd_pos": (sumo_x, sumo_y),
                "pos_diff_m": pos_diff,
                "logged_dist_to_rsu_m": logged_dist,
                "sumo_dist_to_rsu_m": sumo_ground_truth_dist,
                "dist_diff_m": dist_diff,
                "pass": (pos_diff < tolerance_m) and (dist_diff < tolerance_m),
            })

    assert len(comparisons) > 0, "No matching timestamps/vehicle IDs found between beacons and FCD output"

    df_comp = pd.DataFrame(comparisons)
    max_pos_diff = df_comp["pos_diff_m"].max()
    max_dist_diff = df_comp["dist_diff_m"].max()
    all_passed = bool((df_comp["pass"]).all())

    return {
        "num_compared": len(comparisons),
        "max_pos_diff_m": max_pos_diff,
        "max_dist_diff_m": max_dist_diff,
        "all_passed": all_passed,
        "sample_comparisons": comparisons[:5],
    }


if __name__ == "__main__":
    import sys
    b_path = Path("logs/test_20s/beacons.csv")
    f_path = Path("logs/test_20s/fcd_output.xml")
    if len(sys.argv) > 2:
        b_path = Path(sys.argv[1])
        f_path = Path(sys.argv[2])

    res = verify_sumo_fcd_distance(b_path, f_path)
    print(f"Compared {res['num_compared']} records:")
    print(f"Max Position Diff: {res['max_pos_diff_m']:.4f} m (threshold < 1.0 m)")
    print(f"Max Dist to RSU Diff: {res['max_dist_diff_m']:.4f} m (threshold < 1.0 m)")
    print(f"Result: {'PASS' if res['all_passed'] else 'FAIL'}")
