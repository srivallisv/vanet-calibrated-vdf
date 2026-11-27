"""Execution script for Step 11: Split, clean and build windows.

Orchestrates:
1. Identifying the 60 Campaign A runs (excluding Campaign B and earlier reference runs).
2. Grouping by (seed, phys_id) and partitioning seeds 1-7 into Train and Val (15% holdout, stratified by S0-S3).
   Seeds 8-10 assigned to Test.
3. Pass 1: Window counting and fitting StandardScaler on 13 raw features over training windows.
4. Pass 2: Vectorized window creation, scaling, and streaming into memory-mapped arrays on disk.
5. Creating balanced test copy (50% genuine / 50% Sybil by undersampling genuine).
6. Packaging into train.npz, val.npz, test.npz, test_balanced.npz.
7. Calculating class weights E35 and saving class_weights.json.
8. Generating data/split_manifest.csv and docs/leakage_report.md.
"""

from pathlib import Path
import pickle
import sys
import time

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.data_dictionary import get_full_29_inputs
from src.step11_windows import (
    get_campaign_a_run_ids,
    partition_groups,
    pass1_scan_and_fit_scaler,
    pass2_build_and_write_windows,
    build_balanced_test_set,
    package_npz_archives,
    compute_class_weights_e35,
    generate_split_manifest,
    generate_leakage_report,
)

DATA_DIR = PROJECT_ROOT / "data"
DOCS_DIR = PROJECT_ROOT / "docs"


def main():
    t_start = time.time()
    print("=================================================================")
    print("        STEP 11: SPLIT, CLEAN AND BUILD WINDOWS PIPELINE         ")
    print("=================================================================\n")

    # 1. Identify runs
    campaign_a_runs = get_campaign_a_run_ids()
    print(f"Step 1: Identified {len(campaign_a_runs)} Campaign A runs (seeds 1-10 x 6 densities).")
    print(f"        (Campaign B and 8 earlier reference runs are excluded).")

    # 2. Partition groups
    print("\nStep 2: Partitioning (seed, phys_id) groups...")
    train_groups, val_groups, test_groups, df_groups = partition_groups(
        campaign_a_runs=campaign_a_runs,
        val_ratio=0.15,
        rng_seed=42,
    )
    print(f"        Total groups in seeds 1-7: {len(train_groups) + len(val_groups)}")
    print(f"        Train groups: {len(train_groups):,} (85.0%)")
    print(f"        Val groups:   {len(val_groups):,} (15.0%, stratified by S0-S3)")
    print(f"        Test groups:  {len(test_groups):,} (seeds 8-10)")

    cols_29 = get_full_29_inputs()
    raw13_cols = cols_29[:13]

    # 3. Pass 1: Count windows & fit scaler
    print("\nStep 3: [Pass 1/2] Scanning runs, counting windows, and fitting scaler on training windows...")
    t_pass1 = time.time()
    total_counts, counts_by_run, scaler = pass1_scan_and_fit_scaler(
        campaign_a_runs=campaign_a_runs,
        val_groups=val_groups,
        raw13_cols=raw13_cols,
        full29_cols=cols_29,
    )
    print(f"        Pass 1 completed in {time.time() - t_pass1:.2f} s.")
    print(f"        Exact window counts:")
    print(f"          - Train: {total_counts['train']:,} windows")
    print(f"          - Val:   {total_counts['val']:,} windows")
    print(f"          - Test:  {total_counts['test']:,} windows")
    total_w = sum(total_counts.values())
    print(f"          - Total: {total_w:,} windows")

    # Memory estimation
    bytes_per_w = 7 * 29 * 4
    print(f"\n        Estimated float32 memory per array (X shape: n x 7 x 29):")
    print(f"          - Train X: {total_counts['train'] * bytes_per_w / (1024**2):.2f} MB ({total_counts['train'] * bytes_per_w / (1024**3):.2f} GB)")
    print(f"          - Val X:   {total_counts['val'] * bytes_per_w / (1024**2):.2f} MB ({total_counts['val'] * bytes_per_w / (1024**3):.2f} GB)")
    print(f"          - Test X:  {total_counts['test'] * bytes_per_w / (1024**2):.2f} MB ({total_counts['test'] * bytes_per_w / (1024**3):.2f} GB)")
    print(f"          - Total X: {total_w * bytes_per_w / (1024**2):.2f} MB ({total_w * bytes_per_w / (1024**3):.2f} GB)")

    # Save scaler
    scaler_path = DATA_DIR / "scaler.pkl"
    with open(scaler_path, "wb") as f:
        pickle.dump(scaler, f)
    print(f"        Saved fitted scaler to {scaler_path}")

    # 4. Pass 2: Build windows and write memmaps
    print("\nStep 4: [Pass 2/2] Building windows, scaling raw features, and streaming to memmaps...")
    t_pass2 = time.time()
    pass2_build_and_write_windows(
        campaign_a_runs=campaign_a_runs,
        val_groups=val_groups,
        scaler=scaler,
        total_counts=total_counts,
        raw13_cols=raw13_cols,
        full29_cols=cols_29,
        output_dir=DATA_DIR,
    )
    print(f"        Pass 2 completed in {time.time() - t_pass2:.2f} s.")

    # 5. Build balanced test set
    print("\nStep 5: Building balanced test set (50% genuine / 50% Sybil)...")
    build_balanced_test_set(output_dir=DATA_DIR, rng_seed=42)
    print("        Created test_balanced memory-mapped arrays.")

    # 6. Compute class weights
    print("\nStep 6: Computing class weights (Equation E35) from training windows...")
    weights_info = compute_class_weights_e35(output_dir=DATA_DIR, cap=10.0)
    print(f"        Sybil weight omega_S:      {weights_info['sybil']['omega_S']}")
    print(f"        Black-hole weight omega_B: {weights_info['black_hole']['omega_B']}")
    print(f"        Saved class weights to {DATA_DIR / 'class_weights.json'}")

    # 7. Package .npz archives
    print("\nStep 7: Packaging arrays into train.npz, val.npz, test.npz, test_balanced.npz...")
    t_npz = time.time()
    package_npz_archives(output_dir=DATA_DIR)
    print(f"        Packaging completed in {time.time() - t_npz:.2f} s.")

    # 8. Manifest and Leakage Report
    print("\nStep 8: Generating split manifest and leakage verification report...")
    manifest_out = DATA_DIR / "split_manifest.csv"
    generate_split_manifest(
        campaign_a_runs=campaign_a_runs,
        counts_by_run=counts_by_run,
        output_path=manifest_out,
    )
    print(f"        Saved split manifest to {manifest_out}")

    report_out = DOCS_DIR / "leakage_report.md"
    generate_leakage_report(
        output_dir=DATA_DIR,
        weights_info=weights_info,
        report_path=report_out,
    )
    print(f"        Saved leakage report to {report_out}")

    t_total = time.time() - t_start
    print(f"\n=================================================================")
    print(f"   STEP 11 COMPLETED SUCCESSFULLY IN {t_total:.1f} s ({t_total/60.0:.2f} min)")
    print(f"=================================================================\n")


if __name__ == "__main__":
    main()

