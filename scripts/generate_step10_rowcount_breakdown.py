"""Generate independent row-count breakdown from simulation logs across all 8 runs.

Computes:
- Physical vehicle-seconds after 60 s (true_positions.csv)
- Identity-seconds (vehicle-seconds x k_v)
- Share of identity-seconds within 300 m of an RSU by TRUE position
- Beacons sent vs received by any RSU
- Rows removed by multi-RSU de-duplication
- Rows removed by warm-up
- Final dataset rows

Saves to results/step10_rowcount_breakdown.csv.
"""

from pathlib import Path
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOGS_DIR = PROJECT_ROOT / "logs"
RESULTS_DIR = PROJECT_ROOT / "results"

TARGET_RUNS = [
    "s01_n150_r00_m0_aS0_p000",
    "s02_n150_r00_m0_aS0_p000",
    "s03_n150_r00_m0_aS0_p000",
    "s04_n150_r00_m0_aS0_p000",
    "s05_n150_r00_m0_aS0_p000",
    "s01_n150_r20_m0_aMIX_pMIX",
    "s01_n150_r20_m1_aMIX_pMIX",
    "s01_n150_r20_m2_aMIX_pMIX",
]

# RSU coordinates from sim/rsu_positions.json
RSU_COORDS = [
    (150.0, 250.0),  # RSU 0
    (500.0, 600.0),  # RSU 1
    (550.0, 200.0),  # RSU 2
]
RADIO_RANGE_M = 300.0


def compute_run_breakdown(run_id: str) -> dict:
    run_dir = LOGS_DIR / run_id
    df_tp = pd.read_csv(run_dir / "true_positions.csv")
    df_b = pd.read_csv(run_dir / "beacons.csv")
    df_att = pd.read_csv(run_dir / "attackers.csv") if (run_dir / "attackers.csv").exists() else pd.DataFrame()

    # Determine k mapping per physical vehicle
    if len(df_att) > 0 and "k" in df_att.columns:
        k_map = df_att.set_index("phys_id")["k"].to_dict()
    else:
        k_map = {}

    df_tp["k"] = df_tp["phys_id"].map(k_map).fillna(1).astype(int)

    # 1. Filter true_positions for t >= 60.0 s
    tp_post60 = df_tp[df_tp["t"] >= 60.0].copy()

    # 2. Compute minimum distance to any of the 3 RSUs by TRUE position
    dists = []
    for rx, ry in RSU_COORDS:
        d = np.sqrt((tp_post60["true_x"] - rx) ** 2 + (tp_post60["true_y"] - ry) ** 2)
        dists.append(d)
    min_dist_to_rsu = np.minimum.reduce(dists)
    tp_post60["in_rsu_300m"] = min_dist_to_rsu <= RADIO_RANGE_M

    # 3. Vehicle-seconds & Identity-seconds
    phys_veh_seconds = len(tp_post60)
    identity_seconds = int(tp_post60["k"].sum())
    id_seconds_in_rsu = int(tp_post60[tp_post60["in_rsu_300m"]]["k"].sum())
    share_in_rsu_pct = round(100.0 * id_seconds_in_rsu / max(1, identity_seconds), 2)

    # 4. Beacons and deduplication
    total_raw_beacons = len(df_b)
    df_b_dedup = df_b.drop_duplicates(subset=["identity_id", "seq_num"])
    total_unique_beacons = len(df_b_dedup)
    dedup_removed = total_raw_beacons - total_unique_beacons

    warmup_removed = len(df_b_dedup[df_b_dedup["t"] < 60.0])
    final_dataset_rows = len(df_b_dedup[df_b_dedup["t"] >= 60.0])

    beacons_sent_post60 = identity_seconds
    beacons_received_post60 = final_dataset_rows
    reception_ratio_pct = round(100.0 * beacons_received_post60 / max(1, beacons_sent_post60), 2)

    # Parse metadata
    parts = run_id.split("_")
    seed = int(parts[0].replace("s", ""))
    n_val = int(parts[1].replace("n", ""))
    rho_val = float(parts[2].replace("r", "")) / 100.0
    mix_val = f"Mix-{parts[3].replace('m', '')}"

    return {
        "run_id": run_id,
        "seed": seed,
        "N": n_val,
        "rho": rho_val,
        "mix": mix_val,
        "phys_veh_seconds_post60": phys_veh_seconds,
        "identity_seconds_post60": identity_seconds,
        "id_seconds_in_rsu_300m": id_seconds_in_rsu,
        "share_id_seconds_in_rsu_300m_pct": share_in_rsu_pct,
        "beacons_sent_post60": beacons_sent_post60,
        "beacons_received_any_rsu_post60": beacons_received_post60,
        "beacon_reception_ratio_pct": reception_ratio_pct,
        "raw_beacons_all": total_raw_beacons,
        "dedup_removed_multi_rsu": dedup_removed,
        "warmup_removed_t_lt_60": warmup_removed,
        "final_dataset_rows": final_dataset_rows,
    }


def main():
    print("Computing row-count breakdown from raw logs across all 8 runs...")
    records = []
    for run_id in TARGET_RUNS:
        rec = compute_run_breakdown(run_id)
        records.append(rec)
        print(f"  {run_id}: phys_sec={rec['phys_veh_seconds_post60']}, id_sec={rec['identity_seconds_post60']}, "
              f"in_300m={rec['share_id_seconds_in_rsu_300m_pct']}%, recv_ratio={rec['beacon_reception_ratio_pct']}%, "
              f"final_rows={rec['final_dataset_rows']}")

    df_out = pd.DataFrame(records)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_csv = RESULTS_DIR / "step10_rowcount_breakdown.csv"
    df_out.to_csv(out_csv, index=False)
    print(f"\nSaved independent row-count breakdown to {out_csv}")


if __name__ == "__main__":
    main()

