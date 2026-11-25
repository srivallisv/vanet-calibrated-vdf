"""Execution driver for Campaigns A and B simulation runs and Step 10 dataset generation.

Specifications:
1. Campaign A: N in {50, 100, 150, 200, 250, 300} x seeds 1-10, Mix-1, rho = 0.20, mixed attackers.
   Order: seeds (outer loop), N (inner loop) to ensure complete seeds upon interruption.
   Run ID: s{seed:02d}_n{N:03d}_r20_m1_aMIX_pMIX (60 runs).
2. Campaign B: Mix-0, Mix-1, Mix-2 x seeds 1-10, N = 150, rho = 0.20, S1 only (p = 0.0).
   Data traffic on as in all runs.
   Run ID: s{seed:02d}_n150_r20_m{mix_code}_aS1_p000 (30 runs).
3. Resumable: skip run only if log folder has run_settings.json with current settings (dither 0.50),
   max sim time >= 599.9 s, and complete packets.csv; otherwise (re)run.
4. Incremental dataset logging: builds Step 10 dataset (parquet + csv) and manifest.csv entry
   after each run. Retries a failed run once.
5. End of campaign: generates results/campaign_AB_summary.csv, validates Step 10 criteria
   (0 NaNs in 29 inputs, dictionary match, label sanity), verifies S0-S3 present in all seeds of A,
   and computes rows per (seed, N) table.
"""

from collections import OrderedDict
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
from typing import Dict, List, Optional, Tuple, Any
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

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
)
from scripts.run_simulation import run_sim, format_run_id

LOGS_DIR = PROJECT_ROOT / "logs"
DATA_DIR = PROJECT_ROOT / "data"
RESULTS_DIR = PROJECT_ROOT / "results"
JOBS_DIR = PROJECT_ROOT / "jobs"
STATUS_FILE = JOBS_DIR / "03_campaign_AB.status"


def get_campaign_runs() -> List[Dict[str, Any]]:
    """Define the complete, ordered list of 90 runs across Campaigns A and B."""
    runs = []

    # Campaign A: Seeds outer loop, N inner loop
    # N in {50, 100, 150, 200, 250, 300}, seeds 1-10, Mix-1, rho=0.20, mixed attackers
    n_values = [50, 100, 150, 200, 250, 300]
    for seed in range(1, 11):
        for n in n_values:
            run_id = f"s{seed:02d}_n{n:03d}_r20_m1_aMIX_pMIX"
            runs.append({
                "campaign": "A",
                "run_id": run_id,
                "seed": seed,
                "N": n,
                "rho": 0.20,
                "mix": "Mix-1",
                "scenario": "mixed",
                "p": None,
            })

    # Campaign B: Seeds outer loop, fleet mix inner loop
    # Mix-0, Mix-1, Mix-2 x seeds 1-10, N=150, rho=0.20, S1 only (p=0.0)
    mix_codes = [("Mix-0", "0"), ("Mix-1", "1"), ("Mix-2", "2")]
    for seed in range(1, 11):
        for mix_name, mix_code in mix_codes:
            run_id = f"s{seed:02d}_n150_r20_m{mix_code}_aS1_p000"
            runs.append({
                "campaign": "B",
                "run_id": run_id,
                "seed": seed,
                "N": 150,
                "rho": 0.20,
                "mix": mix_name,
                "scenario": "S1",
                "p": 0.0,
            })

    return runs


def is_run_complete(run_id: str, cfg: dict) -> Tuple[bool, str]:
    """Check if a simulation run is complete and matches active settings.

    Criteria:
    1. Log folder exists.
    2. run_settings.json exists with current dither_range (0.50) and dither_enabled (True).
    3. beacons.csv exists and has max simulation time >= 599.9 s.
    4. packets.csv exists and is non-empty.
    """
    log_dir = LOGS_DIR / run_id
    if not log_dir.exists():
        return False, "log directory missing"

    settings_file = log_dir / "run_settings.json"
    if not settings_file.exists():
        return False, "run_settings.json missing"

    try:
        with open(settings_file, "r", encoding="utf-8") as f:
            st = json.load(f)
        vdf_cfg = cfg.get("vdf", {})
        expected_dither_range = float(vdf_cfg.get("dither_range", 0.50))
        expected_dither_enabled = bool(vdf_cfg.get("dither_enabled", True))
        if st.get("dither_enabled") != expected_dither_enabled:
            return False, f"dither_enabled mismatch: {st.get('dither_enabled')} != {expected_dither_enabled}"
        if abs(float(st.get("dither_range", 0.0)) - expected_dither_range) > 1e-4:
            return False, f"dither_range mismatch: {st.get('dither_range')} != {expected_dither_range}"
    except Exception as e:
        return False, f"error reading run_settings.json: {e}"

    beacons_file = log_dir / "beacons.csv"
    if not beacons_file.exists() or beacons_file.stat().st_size == 0:
        return False, "beacons.csv missing or empty"

    try:
        df_b = pd.read_csv(beacons_file, usecols=["t"])
        if len(df_b) == 0:
            return False, "beacons.csv has 0 rows"
        max_t = float(df_b["t"].max())
        if max_t < 599.9:
            return False, f"simulation time incomplete: max t = {max_t:.2f} s < 599.9 s"
    except Exception as e:
        return False, f"error reading beacons.csv: {e}"

    packets_file = log_dir / "packets.csv"
    if not packets_file.exists() or packets_file.stat().st_size == 0:
        return False, "packets.csv missing or empty"

    return True, "complete"


def update_status(text: str):
    """Write one-line status to jobs/03_campaign_AB.status."""
    try:
        JOBS_DIR.mkdir(parents=True, exist_ok=True)
        with open(STATUS_FILE, "w", encoding="utf-8") as f:
            f.write(text.strip() + "\n")
    except Exception as e:
        print(f"[STATUS ERROR] Could not update {STATUS_FILE}: {e}")


def update_manifest_entry(
    run_id: str,
    df: pd.DataFrame,
    sha256_parquet: str,
    sha256_csv: str,
    config_hash: str,
    seed: int,
    n: int,
    rho: float,
    mix: str,
):
    """Incrementally update data/manifest.csv with metadata for run_id."""
    manifest_path = DATA_DIR / "manifest.csv"
    if manifest_path.exists():
        df_manifest = pd.read_csv(manifest_path)
    else:
        df_manifest = pd.DataFrame(columns=[
            "run_id", "parquet_file", "csv_file", "rows", "identities",
            "physical_vehicles", "sha256_parquet", "sha256_csv",
            "config_hash", "seed", "N", "rho", "mix",
        ])

    identities_count = int(df["identity_id"].nunique())
    phys_count = int(df["phys_id"].nunique()) if "phys_id" in df.columns else identities_count
    rows_count = len(df)

    new_record = {
        "run_id": run_id,
        "parquet_file": f"{run_id}.parquet",
        "csv_file": f"{run_id}.csv",
        "rows": rows_count,
        "identities": identities_count,
        "physical_vehicles": phys_count,
        "sha256_parquet": sha256_parquet,
        "sha256_csv": sha256_csv,
        "config_hash": config_hash,
        "seed": seed,
        "N": n,
        "rho": rho,
        "mix": mix,
    }

    # Upsert record
    if run_id in df_manifest["run_id"].values:
        idx = df_manifest[df_manifest["run_id"] == run_id].index[0]
        for k, v in new_record.items():
            df_manifest.at[idx, k] = v
    else:
        df_manifest = pd.concat([df_manifest, pd.DataFrame([new_record])], ignore_index=True)

    df_manifest.to_csv(manifest_path, index=False)


def build_and_save_dataset_for_run(
    run_info: dict,
    cfg: dict,
    frexp_evaluator,
    calib_constants: dict,
    config_hash: str,
) -> pd.DataFrame:
    """Build, save parquet/csv, and register run in data/manifest.csv."""
    run_id = run_info["run_id"]
    df = build_step10_dataset_for_run(
        run_dir=LOGS_DIR / run_id,
        cfg=cfg,
        calibration_constants=calib_constants,
        frexp_evaluator=frexp_evaluator,
    )
    p_path, c_path, sha_p, sha_c = save_dataset_artifacts(df, run_id, DATA_DIR)
    update_manifest_entry(
        run_id=run_id,
        df=df,
        sha256_parquet=sha_p,
        sha256_csv=sha_c,
        config_hash=config_hash,
        seed=run_info["seed"],
        n=run_info["N"],
        rho=run_info["rho"],
        mix=run_info["mix"],
    )
    return df


def compute_run_summary_row(run_info: dict, sim_status: str, duration_s: float) -> dict:
    """Compute summary metrics from log and dataset files for results/campaign_AB_summary.csv."""
    run_id = run_info["run_id"]
    log_dir = LOGS_DIR / run_id
    parquet_path = DATA_DIR / f"{run_id}.parquet"

    # Defaults
    dataset_rows = 0
    identities_count = 0
    phys_count = 0
    att_total = 0
    att_s1 = 0
    att_s2 = 0
    att_s3 = 0
    pkts_created = 0
    pkts_delivered = 0
    pdr_pct = 0.0
    id_beacons_sent = 0
    beacons_recv = 0
    reception_ratio_pct = 0.0

    # Fallback duration for skipped/pre-existing runs
    if duration_s <= 0.0:
        settings_file = log_dir / "run_settings.json"
        stats_file = log_dir / "stats.sca"
        if settings_file.exists() and stats_file.exists():
            try:
                with open(settings_file, "r", encoding="utf-8") as f:
                    st = json.load(f)
                started = st.get("started_unix")
                if started:
                    duration_s = max(0.0, stats_file.stat().st_mtime - started)
            except Exception:
                pass
        bm_file = RESULTS_DIR / "step10_benchmark_n300.json"
        if duration_s <= 0.0 and run_id == "s01_n300_r20_m1_aMIX_pMIX" and bm_file.exists():
            try:
                with open(bm_file, "r", encoding="utf-8") as f:
                    bm = json.load(f)
                duration_s = bm.get("wall_clock_seconds", 0.0)
            except Exception:
                pass

    # 1. Dataset stats
    if parquet_path.exists():
        try:
            df_p = pd.read_parquet(parquet_path)
            dataset_rows = len(df_p)
            identities_count = int(df_p["identity_id"].nunique())
            phys_count = int(df_p["phys_id"].nunique())
            beacons_recv = dataset_rows
        except Exception as e:
            print(f"Error reading parquet for {run_id}: {e}")

    # 2. Attackers stats
    att_csv = log_dir / "attackers.csv"
    if att_csv.exists():
        try:
            df_att = pd.read_csv(att_csv)
            # Exclude honest S0
            mal = df_att[df_att["scenario"] != "S0"]
            att_total = len(mal)
            att_s1 = int((mal["scenario"] == "S1").sum())
            att_s2 = int((mal["scenario"] == "S2").sum())
            att_s3 = int((mal["scenario"] == "S3").sum())
        except Exception as e:
            print(f"Error reading attackers.csv for {run_id}: {e}")

    # 3. Packets and PDR stats
    pkts_csv = log_dir / "packets.csv"
    if pkts_csv.exists():
        try:
            df_pkts = pd.read_csv(pkts_csv)
            pkts_created = len(df_pkts)
            pkts_delivered = int((df_pkts["outcome"] == "delivered").sum())
            pdr_pct = round(100.0 * pkts_delivered / max(1, pkts_created), 2)
        except Exception as e:
            print(f"Error reading packets.csv for {run_id}: {e}")

    # 4. Identity beacons sent and reception ratio
    tp_csv = log_dir / "true_positions.csv"
    if tp_csv.exists():
        try:
            df_tp = pd.read_csv(tp_csv)
            id_beacons_sent = len(df_tp[df_tp["t"] >= 60.0])
            reception_ratio_pct = round(100.0 * beacons_recv / max(1, id_beacons_sent), 2)
        except Exception as e:
            print(f"Error reading true_positions.csv for {run_id}: {e}")

    return {
        "run_id": run_id,
        "campaign": run_info["campaign"],
        "seed": run_info["seed"],
        "N": run_info["N"],
        "mix": run_info["mix"],
        "scenario": run_info["scenario"],
        "rho": run_info["rho"],
        "p": run_info.get("p"),
        "wall_clock_s": round(duration_s, 2),
        "wall_clock_min": round(duration_s / 60.0, 2),
        "sim_status": sim_status,
        "dataset_rows": dataset_rows,
        "identities": identities_count,
        "physical_vehicles": phys_count,
        "attackers_total": att_total,
        "attackers_S1": att_s1,
        "attackers_S2": att_s2,
        "attackers_S3": att_s3,
        "packets_created": pkts_created,
        "packets_delivered": pkts_delivered,
        "pdr_pct": pdr_pct,
        "identity_beacons_sent": id_beacons_sent,
        "beacons_received": beacons_recv,
        "beacon_reception_ratio_pct": reception_ratio_pct,
    }


def main():
    parser = argparse.ArgumentParser(description="Run Campaigns A and B driver.")
    parser.add_argument("--dry-run", action="store_true", help="Print run plan and check resumability without executing simulations.")
    args = parser.parse_args()

    cfg = load_config()
    calib_constants = load_calibration_constants()
    frexp_evaluator = build_calibrated_frexp_evaluator(calib_constants)
    config_hash = hashlib.sha256(json.dumps(cfg, sort_keys=True).encode("utf-8")).hexdigest()[:16]

    runs = get_campaign_runs()
    total_runs = len(runs)
    print(f"=================================================================")
    print(f"   STARTING CAMPAIGN A & B EXECUTION ({total_runs} RUNS TOTAL)   ")
    print(f"   Campaign A: 60 runs (Seeds 1-10 outer, N=50..300 inner, Mix-1)")
    print(f"   Campaign B: 30 runs (Seeds 1-10, N=150, Mix-0/1/2, S1 only)   ")
    print(f"=================================================================\n")

    if args.dry_run:
        print("[DRY RUN MODE] Checking resumability for all 90 runs:")
        to_run = 0
        to_skip = 0
        for i, r in enumerate(runs, 1):
            ok, reason = is_run_complete(r["run_id"], cfg)
            status = "SKIP" if ok else "RUN"
            if ok:
                to_skip += 1
            else:
                to_run += 1
            print(f"  [{i:02d}/{total_runs}] {r['run_id']} -> {status} ({reason})")
        print(f"\nDry run complete: {to_skip} already complete (to skip), {to_run} to run.")
        return

    update_status(f"STARTING (0/{total_runs})")

    summary_records = []
    failed_runs = []
    t_campaign_start = time.time()

    for idx, r in enumerate(runs, 1):
        run_id = r["run_id"]
        camp = r["campaign"]
        print(f"\n-------------------------------------------------------------")
        print(f"[{idx}/{total_runs}] Campaign {camp}: {run_id}")
        print(f"Parameters: seed={r['seed']}, N={r['N']}, mix={r['mix']}, scenario={r['scenario']}, rho={r['rho']}, p={r['p']}")
        print(f"Timestamp: {time.strftime('%Y-%m-%d %H:%M:%S')}")

        complete, reason = is_run_complete(run_id, cfg)
        run_duration_s = 0.0
        sim_status = "SUCCESS"

        if complete:
            print(f"  -> SKIP: Run is already complete ({reason}).")
            # Ensure Step 10 dataset exists, otherwise build it
            parquet_path = DATA_DIR / f"{run_id}.parquet"
            if not parquet_path.exists():
                print(f"  -> Building missing Step 10 dataset file...")
                build_and_save_dataset_for_run(r, cfg, frexp_evaluator, calib_constants, config_hash)
            update_status(f"RUNNING [{idx}/{total_runs}] (Skipped {run_id})")
        else:
            print(f"  -> RUN: Starting simulation ({reason})...")
            update_status(f"RUNNING [{idx}/{total_runs}] Campaign {camp}: {run_id}")
            t_run_start = time.time()

            # Attempt 1
            sim_res = run_sim(
                seed=r["seed"],
                n=r["N"],
                sim_time_s=600.0,
                rho=r["rho"],
                scenario=r["scenario"],
                mix=r["mix"],
                p=1.0 if r["p"] is None else r["p"],
                run_id=run_id,
            )
            run_duration_s = time.time() - t_run_start
            complete_now, check_reason = is_run_complete(run_id, cfg)

            if not complete_now:
                print(f"  -> ATTEMPT 1 FAILED ({check_reason}, code={sim_res.get('returncode')}). Retrying once...")
                time.sleep(2.0)
                t_retry_start = time.time()
                sim_res = run_sim(
                    seed=r["seed"],
                    n=r["N"],
                    sim_time_s=600.0,
                    rho=r["rho"],
                    scenario=r["scenario"],
                    mix=r["mix"],
                    p=1.0 if r["p"] is None else r["p"],
                    run_id=run_id,
                )
                run_duration_s += (time.time() - t_retry_start)
                complete_now, check_reason = is_run_complete(run_id, cfg)

            if complete_now:
                print(f"  -> Run finished successfully in {run_duration_s:.1f} s ({run_duration_s/60.0:.2f} min).")
                print(f"  -> Building Step 10 dataset (Parquet + CSV + Manifest)...")
                build_and_save_dataset_for_run(r, cfg, frexp_evaluator, calib_constants, config_hash)
                sim_status = "SUCCESS"
            else:
                print(f"  -> ERROR: Run failed after retry ({check_reason})! Continuing to next run.")
                sim_status = "FAILED"
                failed_runs.append((run_id, check_reason))

        # Compute summary metrics for this run
        summary_row = compute_run_summary_row(r, sim_status, run_duration_s)
        summary_records.append(summary_row)

        # Periodically save summary CSV
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(summary_records).to_csv(RESULTS_DIR / "campaign_AB_summary.csv", index=False)

    t_total_campaign = time.time() - t_campaign_start
    print(f"\n=================================================================")
    print(f"   ALL {total_runs} RUNS PROCESSED IN {t_total_campaign/60.0:.2f} MINUTES")
    print(f"   Failed runs count: {len(failed_runs)}")
    if failed_runs:
        for fid, freason in failed_runs:
            print(f"     - {fid}: {freason}")
    print(f"=================================================================\n")

    # Final summary CSV save
    df_summary = pd.DataFrame(summary_records)
    summary_csv = RESULTS_DIR / "campaign_AB_summary.csv"
    df_summary.to_csv(summary_csv, index=False)
    print(f"Saved complete summary to {summary_csv}")

    # Step 10 checks across all dataset files
    print("\n--- Verifying Step 10 Dataset Integrity Across Campaign Runs ---")
    dict_path = PROJECT_ROOT / "docs" / "data_dictionary.csv"
    expected_cols = set(pd.read_csv(dict_path)["name"])
    full29 = get_full_29_inputs()

    nan_errors = []
    schema_errors = []
    label_errors = []

    for r in runs:
        rid = r["run_id"]
        p_path = DATA_DIR / f"{rid}.parquet"
        if not p_path.exists():
            continue
        df_p = pd.read_parquet(p_path)

        # 1. 76 columns match dictionary
        if set(df_p.columns) != expected_cols:
            schema_errors.append((rid, set(df_p.columns) ^ expected_cols))

        # 2. 0 NaN in 29 inputs
        for feat in full29:
            nans = int(df_p[feat].isna().sum())
            if nans > 0:
                nan_errors.append((rid, feat, nans))

        # 3. Label sanity
        exp_sybil = (df_p["k_v"] > 1).astype(int)
        exp_bh = (df_p["p_drop"] > 0.0).astype(int)
        exp_mal = ((exp_sybil == 1) | (exp_bh == 1)).astype(int)
        if not (df_p["y_sybil"] == exp_sybil).all() or not (df_p["y_bh"] == exp_bh).all() or not (df_p["y_mal"] == exp_mal).all():
            label_errors.append(rid)

    print(f"  Schema errors: {len(schema_errors)}")
    print(f"  NaN errors in 29 inputs: {len(nan_errors)}")
    print(f"  Label sanity errors: {len(label_errors)}")

    # Verify S0-S3 present in all seeds of Campaign A
    print("\n--- Verifying Scenarios S0-S3 Across Campaign A Seeds ---")
    df_camp_a = df_summary[df_summary["campaign"] == "A"]
    scenario_coverage_ok = True
    for seed in range(1, 11):
        seed_runs = df_camp_a[df_camp_a["seed"] == seed]
        has_s1 = (seed_runs["attackers_S1"] > 0).any()
        has_s2 = (seed_runs["attackers_S2"] > 0).any()
        has_s3 = (seed_runs["attackers_S3"] > 0).any()
        if not (has_s1 and has_s2 and has_s3):
            scenario_coverage_ok = False
            print(f"  Seed {seed} missing scenario: S1={has_s1}, S2={has_s2}, S3={has_s3}")
        else:
            print(f"  Seed {seed:02d}: S0, S1, S2, S3 all present (OK)")

    # Compute rows per (seed, N) table for Campaign A
    rows_pivot = df_camp_a.pivot(index="seed", columns="N", values="dataset_rows")
    rows_pivot_csv = RESULTS_DIR / "campaign_A_rows_per_seed_N.csv"
    rows_pivot.to_csv(rows_pivot_csv)
    print(f"\nSaved rows per (seed, N) table to {rows_pivot_csv}")
    print("\nRows per (seed, N) preview:")
    print(rows_pivot)

    if failed_runs or nan_errors or schema_errors or label_errors or not scenario_coverage_ok:
        update_status("FAILED (Errors during campaign)")
        sys.exit(1)
    else:
        update_status("DONE")
        print("\nAll campaigns and dataset building completed successfully!")


if __name__ == "__main__":
    main()
