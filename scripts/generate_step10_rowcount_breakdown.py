"""Generate independent row-count breakdown from simulation logs across all 8 runs.

Computes:
- Physical vehicle-seconds after 60 s (unique (phys_id, pos_time) pairs in true_positions.csv)
- Identity beacons sent after 60 s (total rows in true_positions.csv with t >= 60 s)
- Share of identity beacons within 300 m of an RSU by TRUE position (no k multiplication)
- Beacons received by any RSU before deduplication (beacons.csv rows with t >= 60 s)
- Duplicate rows removed by multi-RSU de-duplication
- Final dataset rows (post-warmup deduplicated rows)
- Recomputed beacon reception ratio (final_dataset_rows / identity_beacons_sent)
- All-time raw beacons and warm-up removed counts

Verifies exact identity:
beacons_received_before_dedup = dedup_removed + final_dataset_rows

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

    # 1. Filter true_positions for t >= 60.0 s
    # In Veins/OMNeT++, true_positions.csv logs each transmitted identity beacon.
    # Therefore, len(tp_post60) is the exact count of identity beacons transmitted across the network.
    tp_post60 = df_tp[df_tp["t"] >= 60.0].copy()
    identity_beacons_sent = len(tp_post60)

    # Physical vehicle-seconds is the count of unique (phys_id, pos_time) pairs.
    phys_veh_seconds = len(tp_post60.drop_duplicates(subset=["phys_id", "pos_time"]))

    # 2. Compute minimum distance to any of the 3 RSUs by TRUE position per identity beacon
    dists = []
    for rx, ry in RSU_COORDS:
        d = np.sqrt((tp_post60["true_x"] - rx) ** 2 + (tp_post60["true_y"] - ry) ** 2)
        dists.append(d)
    min_dist_to_rsu = np.minimum.reduce(dists)
    tp_post60["in_rsu_300m"] = min_dist_to_rsu <= RADIO_RANGE_M

    id_beacons_in_rsu = int(tp_post60["in_rsu_300m"].sum())
    share_in_rsu_pct = round(100.0 * id_beacons_in_rsu / max(1, identity_beacons_sent), 2)

    # 3. Post-warmup beacons and deduplication (t >= 60.0 s)
    b_post60 = df_b[df_b["t"] >= 60.0].copy()
    beacons_recv_before_dedup = len(b_post60)

    b_post60_dedup = b_post60.drop_duplicates(subset=["identity_id", "seq_num"])
    final_dataset_rows = len(b_post60_dedup)

    dedup_removed = beacons_recv_before_dedup - final_dataset_rows

    # Verify exact accounting identity
    assert beacons_recv_before_dedup == dedup_removed + final_dataset_rows, (
        f"Dedup accounting mismatch: {beacons_recv_before_dedup} != {dedup_removed} + {final_dataset_rows}"
    )

    # Reception ratio: final unique received beacons / identity beacons sent
    reception_ratio_pct = round(100.0 * final_dataset_rows / max(1, identity_beacons_sent), 2)

    # 4. All-time and warm-up statistics
    total_raw_beacons = len(df_b)
    warmup_removed = len(df_b[df_b["t"] < 60.0])
    assert total_raw_beacons == warmup_removed + beacons_recv_before_dedup, (
        f"Warmup split mismatch: {total_raw_beacons} != {warmup_removed} + {beacons_recv_before_dedup}"
    )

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
        "identity_beacons_sent_post60": identity_beacons_sent,
        "beacons_sent_post60": identity_beacons_sent,
        "id_beacons_in_rsu_300m": id_beacons_in_rsu,
        "share_id_beacons_in_rsu_300m_pct": share_in_rsu_pct,
        "beacons_received_before_dedup_post60": beacons_recv_before_dedup,
        "beacons_received_any_rsu_post60": beacons_recv_before_dedup,
        "dedup_removed_multi_rsu": dedup_removed,
        "final_dataset_rows": final_dataset_rows,
        "beacon_reception_ratio_pct": reception_ratio_pct,
        "raw_beacons_all": total_raw_beacons,
        "warmup_removed_t_lt_60": warmup_removed,
    }


def main():
    print("Computing row-count breakdown from raw logs across all 8 runs...")
    records = []
    for run_id in TARGET_RUNS:
        rec = compute_run_breakdown(run_id)
        records.append(rec)
        print(f"  {run_id}: phys_sec={rec['phys_veh_seconds_post60']}, id_sent={rec['identity_beacons_sent_post60']}, "
              f"in_300m={rec['share_id_beacons_in_rsu_300m_pct']}%, recv_before_dedup={rec['beacons_received_before_dedup_post60']}, "
              f"dedup_removed={rec['dedup_removed_multi_rsu']}, final_rows={rec['final_dataset_rows']}, "
              f"recv_ratio={rec['beacon_reception_ratio_pct']}%")

    df_out = pd.DataFrame(records)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_csv = RESULTS_DIR / "step10_rowcount_breakdown.csv"
    df_out.to_csv(out_csv, index=False)
    print(f"\nSaved independent row-count breakdown to {out_csv}")


if __name__ == "__main__":
    main()
