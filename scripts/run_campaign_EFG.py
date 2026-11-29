"""Execution driver for Simulation Campaigns E, F, G and Step 10 dataset generation.

Specifications (Guide Step 14 / Decision D14.1 & D14.2):
1. Campaign E (Noise Sweep, E6):
   - N = 150, rho = 0.20, Mix-1, scenario S1, sigma_L in {0.05, 0.08, 0.12, 0.20}.
   - 5 seeds: 11-15 (Decision D14.1). Total: 20 runs.
   - Run ID: s{seed:02d}_n150_r20_m1_aS1_p000_sig{sig_pct:02d}.
2. Campaign F (Calibration Length, E6):
   - N = 150, rho = 0.20, Mix-1, scenario S1, m_cal in {2, 4, 6, 10}.
   - 5 seeds: 11-15 (Decision D14.1). Total: 20 runs.
   - Run ID: s{seed:02d}_n150_r20_m1_aS1_p000_mcal{mcal:02d}.
3. Campaign G (Sandbagging Cheating, E6):
   - N = 150, rho = 0.20, Mix-1, scenario S1, sandbagging factor in {1.5, 2.0}.
   - 5 seeds: 11-15 (Decision D14.1). Total: 10 runs.
   - Run ID: s{seed:02d}_n150_r20_m1_aS1_p000_sb{sbf_str}.

Total: 50 runs across Campaigns E, F, G.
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
from scripts.run_simulation import run_sim

LOGS_DIR = PROJECT_ROOT / "logs"
DATA_DIR = PROJECT_ROOT / "data"
RESULTS_DIR = PROJECT_ROOT / "results"
JOBS_DIR = PROJECT_ROOT / "jobs"
STATUS_FILE = JOBS_DIR / "05_campaign_EFG.status"


def get_efg_runs() -> List[Dict[str, Any]]:
    """Define the ordered list of 50 runs across Campaigns E, F, G."""
    runs = []

    # 1. Campaign E: Noise sigma_L sweep in {0.05, 0.08, 0.12, 0.20}
    # N=150, S1, rho=0.20, Mix-1, seeds 11-15 (20 runs)
    sigmas_e = [0.05, 0.08, 0.12, 0.20]
    for seed in range(11, 16):
        for sig in sigmas_e:
            sig_pct = int(round(sig * 100))
            run_id = f"s{seed:02d}_n150_r20_m1_aS1_p000_sig{sig_pct:02d}"
            runs.append({
                "campaign": "E",
                "run_id": run_id,
                "seed": seed,
                "N": 150,
                "rho": 0.20,
                "mix": "Mix-1",
                "scenario": "S1",
                "p": 0.0,
                "sigma_L": sig,
                "m_cal": 6,
                "sandbag_factor": 1.0,
            })

    # 2. Campaign F: Calibration length m_cal sweep in {2, 4, 6, 10}
    # N=150, S1, rho=0.20, Mix-1, seeds 11-15 (20 runs)
    m_cal_values_f = [2, 4, 6, 10]
    for seed in range(11, 16):
        for mcal in m_cal_values_f:
            run_id = f"s{seed:02d}_n150_r20_m1_aS1_p000_mcal{mcal:02d}"
            runs.append({
                "campaign": "F",
                "run_id": run_id,
                "seed": seed,
                "N": 150,
                "rho": 0.20,
                "mix": "Mix-1",
                "scenario": "S1",
                "p": 0.0,
                "sigma_L": 0.08,
                "m_cal": mcal,
                "sandbag_factor": 1.0,
            })

    # 3. Campaign G: Sandbagging factor sweep in {1.5, 2.0}
    # N=150, S1, rho=0.20, Mix-1, seeds 11-15 (10 runs)
    sandbag_factors_g = [1.5, 2.0]
    for seed in range(11, 16):
        for sbf in sandbag_factors_g:
            sbf_str = str(sbf).replace(".", "")
            run_id = f"s{seed:02d}_n150_r20_m1_aS1_p000_sb{sbf_str}"
            runs.append({
                "campaign": "G",
                "run_id": run_id,
                "seed": seed,
                "N": 150,
                "rho": 0.20,
                "mix": "Mix-1",
                "scenario": "S1",
                "p": 0.0,
                "sigma_L": 0.08,
                "m_cal": 6,
                "sandbag_factor": sbf,
            })

    return runs


def is_run_complete(run_id: str, cfg: dict, run_info: dict) -> Tuple[bool, str]:
    """Check if a simulation run is complete and matches active settings."""
    log_dir = LOGS_DIR / run_id
    if not log_dir.exists():
        return False, "log directory missing"

    settings_file = log_dir / "run_settings.json"
    if not settings_file.exists():
        return False, "run_settings.json missing"

    try:
        with open(settings_file, "r", encoding="utf-8") as f:
            st = json.load(f)
        if "sigma_L" in run_info and abs(float(st.get("sigma_L", 0.0)) - run_info["sigma_L"]) > 1e-4:
            return False, "sigma_L mismatch"
        if "m_cal" in run_info and int(st.get("m_cal", 0)) != run_info["m_cal"]:
            return False, "m_cal mismatch"
        if "sandbag_factor" in run_info and abs(float(st.get("sandbag_factor", 1.0)) - run_info["sandbag_factor"]) > 1e-4:
            return False, "sandbag_factor mismatch"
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

    return True, "complete"


def update_status(text: str):
    """Write one-line status to jobs/05_campaign_EFG.status."""
    try:
        JOBS_DIR.mkdir(parents=True, exist_ok=True)
        with open(STATUS_FILE, "w", encoding="utf-8") as f:
            f.write(text.strip() + "\n")
    except Exception as e:
        print(f"[WARN] Failed to write status file: {e}")


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hash of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def compute_config_hash(cfg: dict) -> str:
    """Compute deterministic SHA-256 of active configuration."""
    cfg_json = json.dumps(cfg, sort_keys=True, default=str)
    return hashlib.sha256(cfg_json.encode("utf-8")).hexdigest()


def build_step10_for_completed_run(
    run_info: dict,
    cfg: dict,
    config_hash: str,
    calib_constants: dict,
    frexp_evaluator,
) -> pd.DataFrame:
    """Generate Step 10 dataset artifacts (parquet + csv) and update manifest.csv."""
    run_id = run_info["run_id"]
    parquet_path = DATA_DIR / f"{run_id}.parquet"
    csv_path = DATA_DIR / f"{run_id}.csv"

    manifest_path = DATA_DIR / "manifest.csv"
    if parquet_path.exists() and csv_path.exists() and manifest_path.exists():
        try:
            df_man = pd.read_csv(manifest_path)
            if run_id in df_man["run_id"].values:
                df = pd.read_parquet(parquet_path)
                return df
        except Exception:
            pass

    # Same verified calls as scripts/run_campaign_AB.py (D14.5)
    from scripts.run_campaign_AB import update_manifest_entry as _ab_update_manifest_entry
    df = build_step10_dataset_for_run(
        run_dir=LOGS_DIR / run_id,
        cfg=cfg,
        calibration_constants=calib_constants,
        frexp_evaluator=frexp_evaluator,
    )
    p_path, c_path, sha_p, sha_c = save_dataset_artifacts(df, run_id, DATA_DIR)
    _ab_update_manifest_entry(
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


def main():
    parser = argparse.ArgumentParser(description="Driver for Campaigns E, F, G")
    parser.add_argument("--dry-run", action="store_true", help="List runs without executing")
    args = parser.parse_args()

    cfg = load_config()
    config_hash = compute_config_hash(cfg)
    calib_constants = load_calibration_constants()
    frexp_evaluator = build_calibrated_frexp_evaluator(calib_constants)

    runs = get_efg_runs()
    total_runs = len(runs)
    print(f"==========================================================================")
    print(f"Campaigns E, F, G Execution Driver (Total Runs: {total_runs})")
    print(f"  Campaign E (Noise sigma_L): 20 runs (seeds 11-15, 4 sigma_L values)")
    print(f"  Campaign F (Calib Length):  20 runs (seeds 11-15, 4 m_cal values)")
    print(f"  Campaign G (Sandbagging):   10 runs (seeds 11-15, 2 slowdown factors)")
    print(f"==========================================================================")

    if args.dry_run:
        print(f"\n[DRY RUN] Inspecting {total_runs} runs:")
        for idx, r in enumerate(runs, 1):
            comp, reason = is_run_complete(r["run_id"], cfg, r)
            print(f"  [{idx:02d}/{total_runs:02d}] {r['run_id']} (Camp {r['campaign']}): {'COMPLETE' if comp else 'PENDING'} ({reason})")
        print("\nDry run completed successfully.")
        return

    summary_records = []
    t_start_total = time.time()

    for idx, r in enumerate(runs, 1):
        run_id = r["run_id"]
        camp = r["campaign"]

        comp, reason = is_run_complete(run_id, cfg, r)
        if comp:
            print(f"\n[{idx}/{total_runs}] Run {run_id} (Campaign {camp}) ALREADY COMPLETE. Building dataset if needed...")
            t0 = time.time()
            df = build_step10_for_completed_run(
                run_info=r,
                cfg=cfg,
                config_hash=config_hash,
                calib_constants=calib_constants,
                frexp_evaluator=frexp_evaluator,
            )
            dur = time.time() - t0
            summary_records.append({
                "campaign": camp,
                "run_id": run_id,
                "status": "SUCCESS_REUSED",
                "duration_s": dur,
            })
            update_status(f"RUNNING sim [{idx}/{total_runs}] {run_id} (reused)")
            continue

        print(f"\n==========================================================================")
        print(f"[{idx}/{total_runs}] STARTING: {run_id} (Campaign {camp}, seed={r['seed']}, sigmaL={r['sigma_L']}, m_cal={r['m_cal']}, sandbag={r['sandbag_factor']})")
        print(f"Timestamp: {time.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"==========================================================================")
        update_status(f"RUNNING sim [{idx}/{total_runs}] {run_id}")

        t_sim_start = time.time()
        sim_res = run_sim(
            seed=r["seed"],
            n=r["N"],
            sim_time_s=600.0,
            rho=r["rho"],
            scenario=r["scenario"],
            mix=r["mix"],
            p=r["p"],
            sigma_l=r["sigma_L"],
            m_cal=r["m_cal"],
            sandbag_factor=r["sandbag_factor"],
            run_id=run_id,
        )
        sim_dur = time.time() - t_sim_start

        if sim_res.get("returncode") != 0:
            print(f"[ERROR] Run {run_id} failed with code {sim_res.get('returncode')}. Retrying once...")
            time.sleep(5.0)
            t_retry = time.time()
            sim_res = run_sim(
                seed=r["seed"],
                n=r["N"],
                sim_time_s=600.0,
                rho=r["rho"],
                scenario=r["scenario"],
                mix=r["mix"],
                p=r["p"],
                sigma_l=r["sigma_L"],
                m_cal=r["m_cal"],
                sandbag_factor=r["sandbag_factor"],
                run_id=run_id,
            )
            sim_dur = time.time() - t_retry
            if sim_res.get("returncode") != 0:
                print(f"[FATAL] Run {run_id} retry failed! Aborting.")
                update_status(f"FAILED sim {run_id}")
                sys.exit(1)

        print(f"Simulation completed in {sim_dur:.2f} s. Building Step 10 dataset...")
        df = build_step10_for_completed_run(
            run_info=r,
            cfg=cfg,
            config_hash=config_hash,
            calib_constants=calib_constants,
            frexp_evaluator=frexp_evaluator,
        )
        print(f"Dataset saved: {len(df)} rows.")

        summary_records.append({
            "campaign": camp,
            "run_id": run_id,
            "status": "SUCCESS",
            "duration_s": sim_dur,
        })

    df_summary = pd.DataFrame(summary_records)
    summary_path = RESULTS_DIR / "campaign_EFG_summary.csv"
    df_summary.to_csv(summary_path, index=False)
    update_status("DONE")
    print(f"\n==== All Campaigns E, F, G Runs Processed in {(time.time() - t_start_total) / 3600.0:.2f} hours ====")


if __name__ == "__main__":
    main()

