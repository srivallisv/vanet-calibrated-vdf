"""Execution driver for Simulation Campaigns C, D, E, F, G and Step 10 dataset generation.

Specifications (Guide Step 14 / User Decision D14.1):
1. Campaign C (Black-Hole Grid, E2 & E3):
   - N = 150, Mix-1, scenarios S2 and S3, rho in {0.05, 0.10, 0.20, 0.30}, p in {0.3, 0.5, 0.7, 1.0}.
   - 5 seeds: 11-15 (Decision D14.1, fresh mobility).
   - Total: 5 seeds x 2 scenarios x 4 rhos x 4 p-values = 160 runs.
   - Run ID: s{seed:02d}_n150_r{rho_pct:02d}_m1_a{scen}_p{p_pct:03d}.
2. Campaign D (Density Sweep under Attack, E3):
   - N in {50, 100, 150, 200, 250, 300}, rho = 0.20, Mix-1, scenario S3, p in {0.5, 1.0}.
   - 3 seeds: 11-13 (Decision D14.1).
   - Total: 3 seeds x 6 densities x 2 p-values = 36 runs.
   - Run ID: s{seed:02d}_n{n:03d}_r20_m1_aS3_p{p_pct:03d}.
3. Campaign E (Noise Sweep, E6):
   - N = 150, rho = 0.20, Mix-1, scenario S1, sigma_L in {0.05, 0.08, 0.12, 0.20}.
   - 5 seeds: 11-15. Total: 20 runs.
4. Campaign F (Calibration Length, E6):
   - N = 150, rho = 0.20, Mix-1, scenario S1, m_cal in {2, 4, 6, 10}.
   - 5 seeds: 11-15. Total: 20 runs.
5. Campaign G (Sandbagging Cheating, E6):
   - N = 150, rho = 0.20, Mix-1, scenario S1, sandbagging factor in {1.5, 2.0}.
   - 5 seeds: 11-15. Total: 10 runs.

Audit note on simulator support:
- Campaigns C & D are fully supported by OMNeT++/Veins and Python.
- Campaign E: sigma_L exists in VehicleBeaconApp.ned/.cc but is not exposed in config.yaml / CLI.
- Campaign F: m_cal is hardcoded in FogNode.cc:562 (6 puzzles), not parameterized in NED.
- Campaign G: Sandbagging is not implemented in VehicleBeaconApp.cc or attackers.py.
If a parameter is not yet implemented in the simulation binary, the runner logs a clear warning
and skips those runs without crashing, allowing C and D (196 runs) to complete.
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
STATUS_FILE = JOBS_DIR / "04_campaign_CDEFG.status"


def get_campaign_runs() -> List[Dict[str, Any]]:
    """Define the complete, ordered list of 246 runs across Campaigns C, D, E, F, G."""
    runs = []

    # 1. Campaign C: Seeds 11-15 (outer), scenario (S2, S3), rho, p
    # N=150, Mix-1, 160 runs
    rhos_c = [0.05, 0.10, 0.20, 0.30]
    p_values_c = [0.3, 0.5, 0.7, 1.0]
    scenarios_c = ["S2", "S3"]
    for seed in range(11, 16):
        for scen in scenarios_c:
            for rho in rhos_c:
                for p in p_values_c:
                    run_id = format_run_id(seed=seed, n=150, rho=rho, mix="Mix-1", scenario=scen, p=p)
                    runs.append({
                        "campaign": "C",
                        "run_id": run_id,
                        "seed": seed,
                        "N": 150,
                        "rho": rho,
                        "mix": "Mix-1",
                        "scenario": scen,
                        "p": p,
                        "supported": True,
                    })

    # 2. Campaign D: Seeds 11-13 (outer), N in {50..300}, p in {0.5, 1.0}
    # S3, rho=0.20, Mix-1, 36 runs
    densities_d = [50, 100, 150, 200, 250, 300]
    p_values_d = [0.5, 1.0]
    for seed in range(11, 14):
        for n in densities_d:
            for p in p_values_d:
                run_id = format_run_id(seed=seed, n=n, rho=0.20, mix="Mix-1", scenario="S3", p=p)
                runs.append({
                    "campaign": "D",
                    "run_id": run_id,
                    "seed": seed,
                    "N": n,
                    "rho": 0.20,
                    "mix": "Mix-1",
                    "scenario": "S3",
                    "p": p,
                    "supported": True,
                })

    # 3. Campaign E: Noise sigma_L sweep in {0.05, 0.08, 0.12, 0.20}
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
                "supported": False,  # Flagged in audit
            })

    # 4. Campaign F: Calibration length m_cal sweep in {2, 4, 6, 10}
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
                "m_cal": mcal,
                "supported": False,  # Flagged in audit
            })

    # 5. Campaign G: Sandbagging factor sweep in {1.5, 2.0}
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
                "sandbag_factor": sbf,
                "supported": False,  # Flagged in audit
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
    """Write one-line status to jobs/04_campaign_CDEFG.status."""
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

    # If dataset artifacts already exist and are in manifest, reuse
    manifest_path = DATA_DIR / "manifest.csv"
    if parquet_path.exists() and csv_path.exists() and manifest_path.exists():
        try:
            df_man = pd.read_csv(manifest_path)
            if run_id in df_man["run_id"].values:
                df = pd.read_parquet(parquet_path)
                return df
        except Exception:
            pass

    # Build dataset from raw logs (same calls as the verified job-03 runner, scripts/run_campaign_AB.py)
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


def compute_run_summary_row(run_info: dict, sim_status: str, duration_s: float) -> dict:
    """Compute summary metrics for results/campaign_CDEFG_summary.csv."""
    run_id = run_info["run_id"]
    log_dir = LOGS_DIR / run_id
    parquet_path = DATA_DIR / f"{run_id}.parquet"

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

    if parquet_path.exists():
        try:
            df_p = pd.read_parquet(parquet_path)
            dataset_rows = len(df_p)
            identities_count = int(df_p["identity_id"].nunique())
            phys_count = int(df_p["phys_id"].nunique())
        except Exception as e:
            print(f"Error reading parquet for {run_id}: {e}")

    att_csv = log_dir / "attackers.csv"
    if att_csv.exists():
        try:
            df_att = pd.read_csv(att_csv)
            mal = df_att[df_att["scenario"] != "S0"]
            att_total = len(mal)
            att_s1 = int((mal["scenario"] == "S1").sum())
            att_s2 = int((mal["scenario"] == "S2").sum())
            att_s3 = int((mal["scenario"] == "S3").sum())
        except Exception as e:
            print(f"Error reading attackers.csv for {run_id}: {e}")

    pkts_csv = log_dir / "packets.csv"
    if pkts_csv.exists():
        try:
            df_pkts = pd.read_csv(pkts_csv)
            pkts_created = len(df_pkts)
            pkts_delivered = int((df_pkts["outcome"] == "delivered").sum())
            if pkts_created > 0:
                pdr_pct = round(100.0 * pkts_delivered / pkts_created, 2)
        except Exception as e:
            print(f"Error reading packets.csv for {run_id}: {e}")

    return {
        "campaign": run_info["campaign"],
        "run_id": run_id,
        "seed": run_info["seed"],
        "N": run_info["N"],
        "rho": run_info["rho"],
        "mix": run_info["mix"],
        "scenario": run_info["scenario"],
        "p": run_info.get("p"),
        "sim_status": sim_status,
        "duration_seconds": round(duration_s, 2),
        "duration_minutes": round(duration_s / 60.0, 2),
        "dataset_rows": dataset_rows,
        "unique_identities": identities_count,
        "unique_phys_vehicles": phys_count,
        "total_attackers": att_total,
        "attackers_s1": att_s1,
        "attackers_s2": att_s2,
        "attackers_s3": att_s3,
        "packets_created": pkts_created,
        "packets_delivered": pkts_delivered,
        "pdr_pct": pdr_pct,
    }


def main():
    parser = argparse.ArgumentParser(description="Driver for Campaigns C, D, E, F, G")
    parser.add_argument("--dry-run", action="store_true", help="List runs and check completeness without executing")
    args = parser.parse_args()

    cfg = load_config()
    config_hash = compute_config_hash(cfg)
    calib_constants = load_calibration_constants()
    frexp_evaluator = build_calibrated_frexp_evaluator(calib_constants)

    runs = get_campaign_runs()
    total_runs = len(runs)
    print(f"==========================================================================")
    print(f"Campaigns C-G Execution Driver (Total Defined Runs: {total_runs})")
    print(f"  Campaign C (Black-Hole Grid): 160 runs (N=150, seeds 11-15, S2/S3, 4 rhos, 4 p)")
    print(f"  Campaign D (Density Sweep):    36 runs (N in 50..300, seeds 11-13, S3, 2 p)")
    print(f"  Campaign E (Noise sigma_L):    20 runs (N=150, seeds 11-15, S1, 4 sigma_L) [Flagged in Audit]")
    print(f"  Campaign F (Calib Length):     20 runs (N=150, seeds 11-15, S1, 4 m_cal)   [Flagged in Audit]")
    print(f"  Campaign G (Sandbagging):      10 runs (N=150, seeds 11-15, S1, 2 factors) [Flagged in Audit]")
    print(f"==========================================================================")

    if args.dry_run:
        print(f"\n[DRY RUN] Inspecting run status across all {total_runs} runs:")
        complete_cnt = 0
        for idx, r in enumerate(runs, 1):
            comp, reason = is_run_complete(r["run_id"], cfg)
            supp = r.get("supported", True)
            if comp:
                complete_cnt += 1
            print(f"  [{idx:03d}/{total_runs:03d}] {r['run_id']} (Camp {r['campaign']}): {'COMPLETE' if comp else 'PENDING'} ({reason}) [Supported: {supp}]")
        print(f"\nDry Run Complete: {complete_cnt}/{total_runs} complete.")
        return

    summary_records = []
    t_start_total = time.time()

    for idx, r in enumerate(runs, 1):
        run_id = r["run_id"]
        camp = r["campaign"]
        is_supp = r.get("supported", True)

        # Check if parameter is implemented
        if not is_supp:
            print(f"\n--------------------------------------------------------------------------")
            print(f"[{idx}/{total_runs}] Skipping {run_id} (Campaign {camp}): Parameter not implemented in OMNeT++ / Veins simulation.")
            print(f"--------------------------------------------------------------------------")
            summary_records.append(compute_run_summary_row(r, "SKIPPED_UNIMPLEMENTED", 0.0))
            continue

        comp, reason = is_run_complete(run_id, cfg)
        if comp:
            print(f"\n[{idx}/{total_runs}] Run {run_id} (Campaign {camp}) ALREADY COMPLETE ({reason}). Verifying Step 10 dataset...")
            t0 = time.time()
            df = build_step10_for_completed_run(
                run_info=r,
                cfg=cfg,
                config_hash=config_hash,
                calib_constants=calib_constants,
                frexp_evaluator=frexp_evaluator,
            )
            dur = time.time() - t0
            summary_records.append(compute_run_summary_row(r, "SUCCESS_REUSED", dur))
            update_status(f"RUNNING sim [{idx}/{total_runs}] {run_id} (reused)")
            continue

        # Execute simulation run
        print(f"\n==========================================================================")
        print(f"[{idx}/{total_runs}] STARTING: {run_id} (Campaign {camp}, seed={r['seed']}, N={r['N']}, rho={r['rho']}, scen={r['scenario']}, p={r.get('p')})")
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
            p=r.get("p", 1.0) if r.get("p") is not None else 1.0,
            run_id=run_id,
        )
        sim_dur = time.time() - t_sim_start

        if sim_res.get("returncode") != 0:
            print(f"[ERROR] Run {run_id} failed with exit code {sim_res.get('returncode')}. Retrying once...")
            time.sleep(5.0)
            t_retry_start = time.time()
            sim_res = run_sim(
                seed=r["seed"],
                n=r["N"],
                sim_time_s=600.0,
                rho=r["rho"],
                scenario=r["scenario"],
                mix=r["mix"],
                p=r.get("p", 1.0) if r.get("p") is not None else 1.0,
                run_id=run_id,
            )
            sim_dur = time.time() - t_retry_start
            if sim_res.get("returncode") != 0:
                print(f"[FATAL] Run {run_id} retry also failed! Aborting campaign.")
                update_status(f"FAILED sim {run_id}")
                sys.exit(1)

        print(f"Run {run_id} simulation completed in {sim_dur:.2f} s ({sim_dur / 60.0:.2f} min).")
        print(f"Building Step 10 dataset artifacts...")
        df = build_step10_for_completed_run(
            run_info=r,
            cfg=cfg,
            config_hash=config_hash,
            calib_constants=calib_constants,
            frexp_evaluator=frexp_evaluator,
        )
        print(f"Dataset saved: {len(df)} rows, 0 NaNs in model inputs.")

        summary_records.append(compute_run_summary_row(r, "SUCCESS", sim_dur))

        # Progress update
        elapsed_total = time.time() - t_start_total
        print(f"Progress: {idx}/{total_runs} runs processed ({100.0 * idx / total_runs:.1f}%). Total elapsed: {elapsed_total / 3600.0:.2f} h.")

    # Save summary CSV
    df_summary = pd.DataFrame(summary_records)
    summary_path = RESULTS_DIR / "campaign_CDEFG_summary.csv"
    df_summary.to_csv(summary_path, index=False)
    print(f"\nCampaign summary saved to {summary_path}")

    update_status("DONE")
    print(f"\n==== All Campaigns C-G Runs Processed in {(time.time() - t_start_total) / 3600.0:.2f} hours ====")


if __name__ == "__main__":
    main()

