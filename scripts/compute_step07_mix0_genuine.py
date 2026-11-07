"""Compute Mix-0 genuine beacon flag rate under FIX and CAL, and mean |ss diff| for genuine identities only.

Saves results to results/step07_mix0_genuine_check.json.
"""

from pathlib import Path
import json
import sys
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config_loader import load_config
from src.layer1_scores import run_layer1_pipeline
from src.vdf_scoring import load_calibration_constants

PROJECT_ROOT = Path(__file__).resolve().parent.parent

def compute_mix0_genuine():
    cfg = load_config()
    constants = load_calibration_constants()

    mix0_dir = PROJECT_ROOT / "logs" / "s01_n150_r20_m0_aMIX_pMIX"
    df_beacons = pd.read_csv(mix0_dir / "beacons.csv")
    df_vdf = pd.read_csv(mix0_dir / "vdf_events.csv")
    df_profiles = pd.read_csv(mix0_dir / "profiles.csv")
    df_attackers = pd.read_csv(mix0_dir / "attackers.csv")
    core_map = {"H": 4, "M": 2, "L": 1}
    df_attackers["c_v"] = df_attackers["device_class"].map(core_map).fillna(4)
    df_attackers["kappa"] = np.maximum(1.0, df_attackers["k"] / df_attackers["c_v"])

    # Active config: n = 3 persistence
    print("Evaluating Mix-0 under CAL (n=3)...")
    l1_cal = run_layer1_pipeline(
        df_beacons=df_beacons,
        df_vdf=df_vdf,
        df_profiles=df_profiles,
        df_attackers=df_attackers,
        vdf_method="CAL",
        vdf_rule="Rule_R2",
        calibration_constants=constants,
        cfg=cfg,
    )

    print("Evaluating Mix-0 under FIX (n=3)...")
    l1_fix = run_layer1_pipeline(
        df_beacons=df_beacons,
        df_vdf=df_vdf,
        df_profiles=df_profiles,
        df_attackers=df_attackers,
        vdf_method="FIX",
        vdf_rule="Rule_R2",
        calibration_constants=constants,
        cfg=cfg,
    )

    # Genuine subset (y_mal == 0)
    gen_mask = (l1_cal["y_mal"] == 0)
    gen_cal = l1_cal[gen_mask]
    gen_fix = l1_fix[gen_mask]

    n_gen_beacons = len(gen_cal)
    n_gen_identities = gen_cal["identity_id"].nunique()

    flag_rate_cal = float((gen_cal["flag_ss"] == 1).mean() * 100.0)
    flag_rate_fix = float((gen_fix["flag_ss"] == 1).mean() * 100.0)
    flag_rate_gap = float(flag_rate_cal - flag_rate_fix)

    diff_gen = np.abs(gen_cal["ss"].values - gen_fix["ss"].values)
    mean_diff = float(np.mean(diff_gen))
    median_diff = float(np.median(diff_gen))
    p95_diff = float(np.percentile(diff_gen, 95))

    # All identities (for comparison)
    diff_all = np.abs(l1_cal["ss"].values - l1_fix["ss"].values)
    mean_diff_all = float(np.mean(diff_all))

    # Sybil subset (y_sybil == 1)
    syb_mask = (l1_cal["y_sybil"] == 1)
    syb_cal = l1_cal[syb_mask]
    syb_fix = l1_fix[syb_mask]
    flag_rate_syb_cal = float((syb_cal["flag_ss"] == 1).mean() * 100.0)
    flag_rate_syb_fix = float((syb_fix["flag_ss"] == 1).mean() * 100.0)

    results = {
        "run_id": "s01_n150_r20_m0_aMIX_pMIX",
        "description": "Mix-0 genuine vs Sybil comparison between FIX and CAL (n=3)",
        "n_genuine_beacons": n_gen_beacons,
        "n_genuine_identities": n_gen_identities,
        "genuine_flag_rate_cal_pct": flag_rate_cal,
        "genuine_flag_rate_fix_pct": flag_rate_fix,
        "genuine_flag_rate_gap_pct": flag_rate_gap,
        "genuine_mean_abs_ss_diff": mean_diff,
        "genuine_median_abs_ss_diff": median_diff,
        "genuine_p95_abs_ss_diff": p95_diff,
        "all_mean_abs_ss_diff": mean_diff_all,
        "sybil_flag_rate_cal_pct": flag_rate_syb_cal,
        "sybil_flag_rate_fix_pct": flag_rate_syb_fix,
        "is_gap_over_1_point": bool(flag_rate_gap > 1.0),
    }

    results_dir = PROJECT_ROOT / "results"
    results_dir.mkdir(exist_ok=True)
    out_file = results_dir / "step07_mix0_genuine_check.json"
    with open(out_file, "w") as f:
        json.dump(results, f, indent=2)

    print(f"\nSaved results to {out_file}:")
    print(json.dumps(results, indent=2))

if __name__ == "__main__":
    compute_mix0_genuine()
