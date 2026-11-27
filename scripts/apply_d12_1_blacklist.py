"""Apply Decision D12.1: Trust-Threshold Blacklist Rule to dataset files.

Specifications:
- User Decision (2026-11-27) & Decision D12.1.
- Rule: an identity is blacklisted from the first beacon at which trust (E38) < theta
  and stays blacklisted for the rest of the simulation run (theta = 0.2450 from models/thresholds.json).
- Replaces Guide D8 rule for active blacklisting in column 'blacklisted'.
- Preserves Guide D8 single-window rule in new column 'blacklisted_d8' (role: evaluation_only).
- Updates all 60 Campaign A dataset files (both parquet and csv).
- Adds blacklisted_d8 (np.nan) to the other 37 runs for complete schema uniformity across all 97 manifest runs.
- Updates data/manifest.csv with recalculated SHA-256 checksums.
"""

import hashlib
import json
from pathlib import Path
import sys
import time

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.data_dictionary import DATA_COLUMNS

DATA_DIR = PROJECT_ROOT / "data"
MODELS_DIR = PROJECT_ROOT / "models"


def compute_sha256(filepath: Path) -> str:
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def main():
    t0 = time.time()
    print("=" * 80)
    print("APPLYING DECISION D12.1: TRUST-THRESHOLD BLACKLIST RULE")
    print("=" * 80, flush=True)

    # 1. Load Theta
    with open(MODELS_DIR / "thresholds.json", "r", encoding="utf-8") as f:
        th_data = json.load(f)
    theta = float(th_data["trust"]["theta"])
    print(f"Loaded Trust Threshold from models/thresholds.json: theta = {theta:.4f}", flush=True)

    # 2. Load Manifest & Split Manifest
    manifest_path = DATA_DIR / "manifest.csv"
    df_manifest = pd.read_csv(manifest_path)
    
    split_manifest_path = DATA_DIR / "split_manifest.csv"
    df_split = pd.read_csv(split_manifest_path)
    campaign_a_runs = set(df_split[df_split["campaign"] == "A"]["run_id"])
    print(f"Total manifest runs: {len(df_manifest)} (Campaign A runs to update: {len(campaign_a_runs)})", flush=True)

    expected_cols = [c.name for c in DATA_COLUMNS]
    assert len(expected_cols) == 77, f"Expected 77 columns in DATA_COLUMNS, got {len(expected_cols)}"

    sha_parquet_map = {}
    sha_csv_map = {}

    total_a_updated = 0
    total_non_a_updated = 0

    for i, row in df_manifest.iterrows():
        rid = row["run_id"]
        pq_path = DATA_DIR / f"{rid}.parquet"
        csv_path = DATA_DIR / f"{rid}.csv"

        df = pd.read_parquet(pq_path)

        if rid in campaign_a_runs:
            # 1. Keep old D8 rule in blacklisted_d8
            df["blacklisted_d8"] = df["blacklisted"].copy().astype(np.int32)

            # 2. Compute new blacklisted under D12.1: Trust < theta persistent
            new_bl = np.zeros(len(df), dtype=np.int32)
            groups = df.groupby("identity_id", sort=False)
            for ident, grp in groups:
                indices = grp.index.values
                tr_vals = grp["trust"].values
                is_bl = False
                for r_idx, tr in zip(indices, tr_vals):
                    if tr < theta:
                        is_bl = True
                    if is_bl:
                        new_bl[r_idx] = 1

            df["blacklisted"] = new_bl
            total_a_updated += 1
        else:
            # For non-Campaign A runs, add blacklisted_d8 as NaN if missing
            if "blacklisted_d8" not in df.columns:
                df["blacklisted_d8"] = np.nan
            total_non_a_updated += 1

        # Re-order columns strictly according to DATA_COLUMNS
        df = df[expected_cols]

        # Save parquet and csv
        df.to_parquet(pq_path, index=False)
        df.to_csv(csv_path, index=False)

        # Hash
        sha_parquet_map[rid] = compute_sha256(pq_path)
        sha_csv_map[rid] = compute_sha256(csv_path)

        if (i + 1) % 20 == 0 or (i + 1) == len(df_manifest):
            print(f"  Processed {i + 1}/{len(df_manifest)} runs...", flush=True)

    # Update manifest.csv
    df_manifest["sha256_parquet"] = df_manifest["run_id"].map(sha_parquet_map)
    df_manifest["sha256_csv"] = df_manifest["run_id"].map(sha_csv_map)
    df_manifest.to_csv(manifest_path, index=False)

    elapsed = time.time() - t0
    print(f"\nSuccessfully updated {total_a_updated} Campaign A runs and {total_non_a_updated} non-Campaign A runs.")
    print(f"Updated data/manifest.csv with new SHA-256 checksums in {elapsed:.1f} s.", flush=True)


if __name__ == "__main__":
    main()

