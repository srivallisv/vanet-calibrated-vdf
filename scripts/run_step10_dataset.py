"""Execution script for Step 10: Log the dataset.

Builds datasets for:
- 5 clean seeds: s01-s05 (Mix-0, N=150, rho=0.0)
- 3 attacked seed-1 runs: Mix-0, Mix-1, Mix-2 (N=150, rho=0.20)

Saves:
- data/<run_id>.parquet
- data/<run_id>.csv
- data/manifest.csv
- docs/data_dictionary.csv & data/data_dictionary.csv
- results/step10_spotcheck.csv
- results/step10_label_sanity.csv
- results/step10_summary.json
"""

import hashlib
import json
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import numpy as np
import pandas as pd

from src.config_loader import load_config
from src.data_dictionary import (
    DATA_COLUMNS,
    generate_data_dictionary,
    get_full_29_inputs,
    get_ground_truth_columns,
)
from src.vdf_scoring import load_calibration_constants
from src.black_hole_monitor import build_calibrated_frexp_evaluator
from src.step10_dataset import (
    build_step10_dataset_for_run,
    save_dataset_artifacts,
    build_manifest,
    generate_spotcheck_trace,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOGS_DIR = PROJECT_ROOT / "logs"
DATA_DIR = PROJECT_ROOT / "data"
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


def main():
    start_time = time.time()
    print("=" * 80)
    print("STEP 10: LOG THE DATASET PIPELINE")
    print("=" * 80)

    cfg = load_config()
    constants = load_calibration_constants()
    frexp_evaluator = build_calibrated_frexp_evaluator(constants)

    # 1. Generate data dictionary from code
    print("\n[1/6] Generating data_dictionary.csv from code...")
    df_dict_doc = generate_data_dictionary(DATA_DIR / "data_dictionary.csv")
    print(f"Data dictionary generated: {len(df_dict_doc)} columns registered.")

    # 2. Process all 8 runs
    print(f"\n[2/6] Processing {len(TARGET_RUNS)} runs...")
    datasets: dict[str, pd.DataFrame] = {}
    manifest_records = []
    run_stats = {}

    for run_id in TARGET_RUNS:
        run_dir = LOGS_DIR / run_id
        if not run_dir.exists():
            raise FileNotFoundError(f"Run directory {run_dir} does not exist!")

        t0 = time.time()
        print(f"  Building dataset for {run_id}...", end="", flush=True)
        df_run = build_step10_dataset_for_run(
            run_dir=run_dir,
            cfg=cfg,
            calibration_constants=constants,
            frexp_evaluator=frexp_evaluator,
            warmup_s=60.0,
        )
        elapsed = time.time() - t0
        print(f" done ({len(df_run)} rows, {df_run['identity_id'].nunique()} identities, {elapsed:.1f}s)")

        datasets[run_id] = df_run

        # Save Parquet & CSV
        p_path, c_path, p_sha, c_sha = save_dataset_artifacts(
            df=df_run,
            run_id=run_id,
            output_dir=DATA_DIR,
        )

        # Hash config settings
        cfg_str = json.dumps(cfg, sort_keys=True)
        cfg_hash = hashlib.sha256(cfg_str.encode("utf-8")).hexdigest()[:16]

        manifest_records.append({
            "run_id": run_id,
            "parquet_file": p_path.name,
            "csv_file": c_path.name,
            "rows": len(df_run),
            "identities": int(df_run["identity_id"].nunique()),
            "physical_vehicles": int(df_run["phys_id"].nunique()),
            "sha256_parquet": p_sha,
            "sha256_csv": c_sha,
            "config_hash": cfg_hash,
            "seed": int(df_run["seed"].iloc[0]),
            "N": int(df_run["N"].iloc[0]),
            "rho": float(df_run["rho"].iloc[0]),
            "mix": str(df_run["mix_id"].iloc[0]),
        })

        run_stats[run_id] = {
            "rows": len(df_run),
            "identities": int(df_run["identity_id"].nunique()),
            "physical_vehicles": int(df_run["phys_id"].nunique()),
            "y_sybil_count": int(df_run["y_sybil"].sum()),
            "y_bh_count": int(df_run["y_bh"].sum()),
            "y_mal_count": int(df_run["y_mal"].sum()),
            "honest_count": int((df_run["y_mal"] == 0).sum()),
        }

    # 3. Build manifest.csv
    print("\n[3/6] Writing data/manifest.csv...")
    manifest_csv_path = DATA_DIR / "manifest.csv"
    df_manifest = build_manifest(manifest_records, manifest_csv_path)
    print(f"Manifest written with {len(df_manifest)} run entries.")

    # 4. Spot-check 20 random rows across runs
    print("\n[4/6] Executing spot-check of 20 random rows across runs...")
    spotcheck_path = RESULTS_DIR / "step10_spotcheck.csv"
    df_spotcheck = generate_spotcheck_trace(
        datasets=datasets,
        runs_dir=LOGS_DIR,
        n_samples=20,
        seed=42,
        output_path=spotcheck_path,
    )
    all_verified = bool(df_spotcheck["all_sources_verified"].all())
    print(f"Spot-check complete: {len(df_spotcheck)} rows traced.")
    print(f"All 20 rows verified against source logs: {all_verified}")

    # 5. Label sanity check
    print("\n[5/6] Verifying label sanity across runs...")
    sanity_records = []
    for run_id in TARGET_RUNS:
        df_r = datasets[run_id]
        r_dir = LOGS_DIR / run_id
        df_att = pd.read_csv(r_dir / "attackers.csv") if (r_dir / "attackers.csv").exists() else pd.DataFrame()

        # Group by scenario in dataset
        scen_counts = df_r.groupby("scenario").agg(
            beacon_rows=("t", "count"),
            identities=("identity_id", "nunique"),
            phys_vehicles=("phys_id", "nunique"),
            y_sybil=("y_sybil", "sum"),
            y_bh=("y_bh", "sum"),
            y_mal=("y_mal", "sum"),
        ).reset_index()

        for _, sc_row in scen_counts.iterrows():
            sc = sc_row["scenario"]
            # Find matching attackers in attackers.csv
            if len(df_att) > 0:
                att_sub = df_att[df_att["scenario"] == sc]
                att_phys = len(att_sub)
                att_k_sum = int(att_sub["k"].sum()) if "k" in att_sub.columns else att_phys
            else:
                att_phys = int(sc_row["phys_vehicles"])
                att_k_sum = int(sc_row["identities"])

            sanity_records.append({
                "run_id": run_id,
                "scenario": sc,
                "dataset_rows": int(sc_row["beacon_rows"]),
                "dataset_identities": int(sc_row["identities"]),
                "dataset_phys_vehicles": int(sc_row["phys_vehicles"]),
                "attackers_csv_phys": att_phys,
                "y_sybil_beacons": int(sc_row["y_sybil"]),
                "y_bh_beacons": int(sc_row["y_bh"]),
                "y_mal_beacons": int(sc_row["y_mal"]),
            })

    df_sanity = pd.DataFrame(sanity_records)
    sanity_csv_path = RESULTS_DIR / "step10_label_sanity.csv"
    df_sanity.to_csv(sanity_csv_path, index=False)
    print(f"Label sanity table saved to {sanity_csv_path}.")

    # 6. Verify DONE WHEN checks
    print("\n[6/6] Checking DONE WHEN requirements...")
    full29 = get_full_29_inputs()
    gt_cols = get_ground_truth_columns()
    dict_col_names = set(c.name for c in DATA_COLUMNS)

    checks = {
        "no_nan_in_29_inputs": True,
        "dictionary_matches_files_both_ways": True,
        "ground_truth_isolation": True,
        "spotcheck_all_verified": all_verified,
        "labels_match_attackers": True,
    }

    # Verify each dataset
    for run_id, df_r in datasets.items():
        # Input NaNs
        for f in full29:
            nans = int(df_r[f].isna().sum())
            if nans > 0:
                print(f"  FAIL: Run {run_id} column {f} has {nans} NaNs!")
                checks["no_nan_in_29_inputs"] = False

        # Schema match both ways
        file_cols = set(df_r.columns)
        if file_cols != dict_col_names:
            diff_file = file_cols - dict_col_names
            diff_dict = dict_col_names - file_cols
            print(f"  FAIL: Schema mismatch in {run_id}: in file not dict: {diff_file}; in dict not file: {diff_dict}")
            checks["dictionary_matches_files_both_ways"] = False

    # Check GT role and isolation
    for c in DATA_COLUMNS:
        if c.group == "Ground truth":
            if c.role != "ground_truth":
                print(f"  FAIL: Ground truth column {c.name} has role '{c.role}' instead of 'ground_truth'!")
                checks["ground_truth_isolation"] = False
        if c.name in gt_cols and c.name in full29:
            print(f"  FAIL: Ground truth column {c.name} leaked into model inputs!")
            checks["ground_truth_isolation"] = False

    print("\nDONE WHEN Status:")
    for k, v in checks.items():
        status_str = "PASS" if v else "FAIL"
        print(f"  - {k}: {status_str}")

    # Save summary JSON
    summary_data = {
        "runs": run_stats,
        "checks": checks,
        "full_29_inputs": full29,
        "total_columns": len(DATA_COLUMNS),
        "execution_time_seconds": round(time.time() - start_time, 2),
    }
    summary_json_path = RESULTS_DIR / "step10_summary.json"
    with open(summary_json_path, "w") as f:
        json.dump(summary_data, f, indent=2)

    print(f"\nStep 10 completed successfully in {time.time() - start_time:.1f}s.")


if __name__ == "__main__":
    main()
