"""Hardware calibration and verification driver for Step 2.

Specification: Guide Step 2, Appendix D Snippet 1.
"""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import json
import numpy as np
import pandas as pd
import yaml

from src.hardware_model import (
    run_vdf_benchmark,
    generate_device_classes_table,
    assign_device_classes_and_speeds,
    verify_class_shares,
    MIX_SHARES,
    CLASS_PROFILES,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "config.yaml"
OUTPUT_CSV = PROJECT_ROOT / "docs" / "device_classes.csv"
BENCHMARK_JSON = PROJECT_ROOT / "docs" / "benchmark_results.json"


def calibrate_and_verify():
    print("=================================================================")
    print("             Step 2: Hardware Differences Modeling               ")
    print("=================================================================\n")

    # 1. Run Appendix D Snippet 1 Benchmark
    print("--- 1. Appendix D Snippet 1 VDF Benchmark (2048-bit, T=1500, 7 reps) ---")
    res = run_vdf_benchmark(n_bits=2048, T_bench=1500, repeats=7, seed=42)

    reps_us = [r * 1e6 for r in res["reps_seconds"]]
    t_ref_s = res["t_dev_seconds"]
    t_ref_us = res["t_dev_us"]
    diffs = res["diffs_from_median_pct"]
    max_diff = res["max_diff_pct"]
    passed_stability = res["all_within_10_pct"]

    print("Repeat times (us):", [round(r, 3) for r in reps_us])
    print(f"Median t_ref: {t_ref_us:.3f} us ({t_ref_s:.10f} s)")
    print("Repeat deviations from median (%):", [round(d, 2) for d in diffs])
    print(f"Maximum deviation from median: {max_diff:.2f}% (Threshold: < 10.0%)")
    print(f"Benchmark Stability Result: {'PASS' if passed_stability else 'FAIL'}")

    assert passed_stability, f"Benchmark stability failed: max deviation {max_diff:.2f}% >= 10.0%"

    # Save benchmark result JSON
    with open(BENCHMARK_JSON, "w") as f:
        json.dump({
            "n_bits": 2048,
            "T_bench": 1500,
            "repeats": 7,
            "reps_seconds": res["reps_seconds"],
            "t_ref_seconds": t_ref_s,
            "t_ref_us": t_ref_us,
            "diffs_from_median_pct": diffs,
            "max_diff_pct": max_diff,
            "all_within_10_pct": passed_stability,
            "device_class": "H",
            "device_notes": "Host machine reference device",
        }, f, indent=2)
    print(f"Benchmark output saved to {BENCHMARK_JSON}")

    # 2. Update config.yaml with measured t_ref and remove provisional status
    print("\n--- 2. Updating config.yaml ---")
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    cfg["vdf"]["t_ref"] = float(f"{t_ref_s:.10f}")
    cfg["vdf"]["t_ref_is_provisional"] = False

    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        yaml.dump(cfg, f, default_flow_style=False, sort_keys=False)
    print(f"Updated config.yaml: vdf.t_ref = {t_ref_s:.10f} s, vdf.t_ref_is_provisional = False")

    # 3. Generate device_classes.csv
    print("\n--- 3. Generating docs/device_classes.csv ---")
    df_classes = generate_device_classes_table(OUTPUT_CSV)
    print(df_classes.to_string(index=False))

    # 4. Class-Share Check over 1,000 Simulated Vehicles for Mix-0, Mix-1, Mix-2
    print("\n--- 4. Class-Share Check over 1,000 Vehicles (Within 3 Percentage Points) ---")
    mix_results = {}
    for mix_name in ["Mix-0", "Mix-1", "Mix-2"]:
        actual, expected, passed = verify_class_shares(n_vehicles=1000, mix=mix_name, seed=42, tolerance=0.03)
        mix_results[mix_name] = {
            "actual": actual,
            "expected": expected,
            "passed": passed,
        }
        status_str = "PASS" if passed else "FAIL"
        print(f"\n{mix_name} Fleet Mix ({status_str}):")
        for cls in ["H", "M", "L"]:
            act_pct = actual[cls] * 100.0
            exp_pct = expected[cls] * 100.0
            diff_pt = abs(act_pct - exp_pct)
            print(f"  Class {cls}: Target = {exp_pct:>5.1f}%, Actual = {act_pct:>5.1f}% (Diff = {diff_pt:.2f} pts <= 3.0 pts)")
        assert passed, f"{mix_name} failed class-share 3-point tolerance check"

    # 5. Distribution of true_speed_factor (sigma_dev = 0.10)
    print("\n--- 5. Distribution of true_speed_factor (sigma_dev = 0.10) ---")
    vids_10k = [str(i) for i in range(10000)]
    df_10k = assign_device_classes_and_speeds(vids_10k, mix="Mix-1", seed=42, sigma_dev=0.10)

    for cls in ["H", "M", "L"]:
        sub = df_10k[df_10k["device_class_true"] == cls]
        base_s = CLASS_PROFILES[cls]["s"]
        z_sample = np.log(sub["true_speed_factor"] / base_s)
        mean_z = np.mean(z_sample)
        std_z = np.std(z_sample)
        print(f"Class {cls} (Nominal s = {base_s}):")
        print(f"  Sample count: {len(sub):,}")
        print(f"  true_speed_factor mean: {sub['true_speed_factor'].mean():.4f}, std: {sub['true_speed_factor'].std():.4f}")
        print(f"  ln(s_v / s_class): mean = {mean_z:+.4f} (target: 0.0), std = {std_z:.4f} (target: 0.10)")
        assert abs(mean_z) < 0.02, f"Mean deviation too large: {mean_z}"
        assert abs(std_z - 0.10) < 0.015, f"Std deviation mismatch: {std_z}"

    # 6. Verify Ground Truth Isolation
    print("\n--- 6. Ground Truth Isolation Verification ---")
    from src.data_dictionary import get_full_29_inputs, get_ground_truth_columns
    gt_cols = get_ground_truth_columns()
    full_29 = get_full_29_inputs()
    assert "true_speed_factor" in gt_cols, "true_speed_factor must be registered as ground truth"
    assert "device_class_true" in gt_cols, "device_class_true must be registered as ground truth"
    assert "true_speed_factor" not in full_29, "LEAK: true_speed_factor present in model inputs!"
    assert "device_class_true" not in full_29, "LEAK: device_class_true present in model inputs!"
    print("Verified: 'true_speed_factor' and 'device_class_true' are strictly ground truth and isolated from model inputs.")

    print("\n=================================================================")
    print("                    Step 2 Checks: ALL PASS                      ")
    print("=================================================================")

if __name__ == "__main__":
    calibrate_and_verify()
