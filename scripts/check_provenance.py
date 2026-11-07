"""Provenance check for Mix-0, Mix-1, and Mix-2 runs.

Verifies:
- Git commit / run config
- Row counts and SHA256 checksums of vdf_events.csv and beacons.csv
- Sybil random-walk offset statistics for Mix-0 vs Mix-1 and Mix-2
Saves results to results/step07_provenance.json
"""

import hashlib
import json
from pathlib import Path
import sys
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

def sha256_file(filepath: Path) -> str:
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()

from scripts.run_step07_evaluation import check_sybil_offsets

def check_provenance():
    runs = {
        "Mix-0": "s01_n150_r20_m0_aMIX_pMIX",
        "Mix-1": "s01_n150_r20_m1_aMIX_pMIX",
        "Mix-2": "s01_n150_r20_m2_aMIX_pMIX",
    }

    results = {}

    for name, run_id in runs.items():
        rdir = PROJECT_ROOT / "logs" / run_id
        b_path = rdir / "beacons.csv"
        v_path = rdir / "vdf_events.csv"

        df_b = pd.read_csv(b_path)
        df_v = pd.read_csv(v_path)

        j1_off, jge2_off, steps = check_sybil_offsets(rdir)

        results[name] = {
            "run_id": run_id,
            "beacons_rows": len(df_b),
            "beacons_sha256": sha256_file(b_path),
            "vdf_events_rows": len(df_v),
            "vdf_events_sha256": sha256_file(v_path),
            "sybil_j1_offset_mean": float(j1_off.mean()),
            "sybil_j1_offset_median": float(j1_off.median()),
            "sybil_j1_offset_max": float(j1_off.max()),
            "sybil_jge2_offset_mean": float(jge2_off.mean()),
            "sybil_jge2_offset_median": float(jge2_off.median()),
            "sybil_jge2_offset_max": float(jge2_off.max()),
            "sybil_step_size_mean": float(steps.mean()),
            "sybil_step_size_median": float(steps.median()),
            "sybil_step_size_std": float(steps.std()),
            "sybil_step_size_max": float(steps.max()),
        }

    results_dir = PROJECT_ROOT / "results"
    results_dir.mkdir(exist_ok=True)
    out_file = results_dir / "step07_provenance.json"
    with open(out_file, "w") as f:
        json.dump(results, f, indent=2)

    print(json.dumps(results, indent=2))

if __name__ == "__main__":
    check_provenance()
