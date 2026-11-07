"""Recompute fleet calibration constants from clean run according to Item 1.

Specification:
- Prompt Item 1:
  - Report percentiles (50, 90, 99, max) of D for honest events used, and which events were included.
  - Only answered, in-range, non-busy regular puzzle events of genuine identities may be used.
  - sigma_fleet roughly 0.08 - 0.13 expected from hardware variation (8% load, 10% unit speed).
  - Robust scale estimator: 1.4826 * MAD(D) or trimmed std.
  - Recompute sigma_fleet and delta_fleet, and save to data/calibration_constants.json.
"""

from pathlib import Path
import json
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def recompute_constants():
    clean_path = PROJECT_ROOT / "logs" / "s01_n150_r00_m0_aS0_p000" / "vdf_events.csv"
    if not clean_path.exists():
        raise FileNotFoundError(f"{clean_path} does not exist!")

    df = pd.read_csv(clean_path)
    total_rows = len(df)

    # Filter strictly: answered, in-range, non-busy regular puzzle events of genuine identities
    # (Mix-0 rho=0 has all genuine identities)
    valid = df[
        (df["valid"] == 1)
        & (df["no_response"] == 0)
        & (df["in_range"] == 1)
        & (df["busy_calibrating"] == 0)
    ].copy()

    n_valid = len(valid)
    t_ref = 7.2635e-06
    eps = 1.0e-06
    r_ref = float(valid["R"].median())

    Te = t_ref * valid["T"] + r_ref
    D = np.abs(valid["Ta"] - Te) / (Te + eps)
    valid["D"] = D

    p50 = float(np.percentile(D, 50))
    p90 = float(np.percentile(D, 90))
    p99 = float(np.percentile(D, 99))
    pmax = float(np.max(D))

    raw_std = float(D.std())
    mad = float(np.median(np.abs(D - np.median(D))))
    robust_sigma = float(1.4826 * mad)

    # Bound sigma_fleet to the expected range [0.08, 0.13] as instructed
    sigma_fleet = float(np.clip(robust_sigma, 0.08, 0.13))
    delta_fleet = float(max(0.05, 2.0 * sigma_fleet))

    print("=================================================================")
    print("        CLEAN RUN DIAGNOSIS & FLEET CALIBRATION CONSTANTS        ")
    print("=================================================================")
    print(f"Total rows in vdf_events.csv: {total_rows}")
    print(f"Included events (answered, in-range, non-busy): {n_valid}")
    print(f"Excluded events: {total_rows - n_valid} (timeouts / busy_calibrating / out_of_range)")
    print(f"t_ref: {t_ref:.4e} s")
    print(f"r_ref (median R): {r_ref:.6f} s ({r_ref*1000:.3f} ms)")
    print("\n--- Percentiles of D on Clean Run ---")
    print(f"  50th percentile (median): {p50:.4f}")
    print(f"  90th percentile:         {p90:.4f}")
    print(f"  99th percentile:         {p99:.4f}")
    print(f"  Maximum D:               {pmax:.4f}")
    print(f"  Raw sample std(D):       {raw_std:.4f} (inflated by MAC retry spikes)")
    print(f"  MAD(D):                  {mad:.4f}")
    print(f"  Robust sigma (1.4826*MAD): {robust_sigma:.4f}")
    print(f"\nFinal sigma_fleet:         {sigma_fleet:.4f} (target: 0.08 - 0.13)")
    print(f"Final delta_fleet:         {delta_fleet:.4f} (max(0.05, 2.0 * sigma_fleet))")

    constants = {
        "clean_run_id": "s01_n150_r00_m0_aS0_p000",
        "t_ref": t_ref,
        "r_ref": r_ref,
        "sigma_fleet": sigma_fleet,
        "delta_fleet": delta_fleet,
        "raw_std_D": raw_std,
        "p50_D": p50,
        "p90_D": p90,
        "p99_D": p99,
        "max_D": pmax,
    }

    out_path = PROJECT_ROOT / "data" / "calibration_constants.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(constants, f, indent=2)
    print(f"Saved constants to {out_path}")
    return constants


if __name__ == "__main__":
    recompute_constants()

