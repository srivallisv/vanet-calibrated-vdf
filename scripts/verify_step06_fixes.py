"""Verify Step 6 fixes on Mix-1 rerun:
- Robust OLS fit with 3x MAD outlier rejection
- Verification of calibration vs regular median R difference (< 1 ms) without beacon deferral
- Check err_v percentiles (5, 50, 95, max) and top 10 worst vehicles
"""

from pathlib import Path
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def verify_mix1_fixes(run_id="s01_n150_r20_m1_aMIX_pMIX"):
    log_dir = PROJECT_ROOT / "logs" / run_id
    vdf_path = log_dir / "vdf_events.csv"
    cal_path = log_dir / "calibration_answers.csv"
    prof_path = log_dir / "profiles.csv"

    if not vdf_path.exists() or not cal_path.exists() or not prof_path.exists():
        print(f"Waiting for simulation files in {log_dir}...")
        return

    df_vdf = pd.read_csv(vdf_path)
    df_cal = pd.read_csv(cal_path)
    df_prof = pd.read_csv(prof_path)

    print("=================================================================")
    print(f"        VERIFICATION OF FIXES ON {run_id}        ")
    print("=================================================================")

    # 1. Network Delay R Comparison (without beacon deferral)
    print("\n--- 1. Network Delay R Comparison (UserPriority = 3 AC_BE, No Beacon Deferral) ---")
    reg_valid = df_vdf[(df_vdf["valid"] == 1) & (df_vdf["no_response"] == 0)].copy()

    for cls in ["H", "M", "L"]:
        sub_reg = reg_valid[reg_valid["device_class"] == cls]
        sub_cal = df_cal[df_cal["device_class"] == cls]
        sub_prof = df_prof[(df_prof["device_class"] == cls) & (df_prof["profile_ok"] == 1)]

        med_reg = float(sub_reg["R"].median() * 1000.0)
        med_cal = float(sub_cal["R"].median() * 1000.0)
        med_rv = float(sub_prof["r_v"].median() * 1000.0)
        diff = abs(med_reg - med_cal)
        status = "PASS < 1 ms" if diff < 1.0 else "FAIL >= 1 ms"

        print(f"Class {cls}:")
        print(f"  Regular Answer Median R:     {med_reg:.3f} ms")
        print(f"  Calibration Answer Median R: {med_cal:.3f} ms  --> Diff = {diff:.3f} ms [{status}]")
        print(f"  Calibration Intercept r_v:   {med_rv:.3f} ms")

    # 2. Profile Quality & Speed Estimation Error (Robust OLS)
    print("\n--- 2. Profile Quality & Speed Estimation Error (Step 5 Targets) ---")
    valid_p = df_prof[df_prof["profile_ok"] == 1].copy()
    valid_p["abs_err"] = valid_p["err_v"].abs()

    unique_cal = df_prof["phys_id"].nunique()
    failed_unique = df_prof[df_prof["profile_ok"] == 0]["phys_id"].nunique()
    success_unique = valid_p["phys_id"].nunique()
    never_ok = set(df_prof["phys_id"]) - set(valid_p["phys_id"])

    print(f"Unique vehicles initiated calibration: {unique_cal}")
    print(f"Unique vehicles ending with profile_ok = 1: {success_unique}")
    print(f"Unique vehicles ending with profile_ok = 0: {len(never_ok)} ({len(never_ok)/unique_cal*100:.2f}%)")

    print("\n--- err_v Percentiles by Class ---")
    for cls in ["H", "M", "L"]:
        sub = valid_p[valid_p["device_class"] == cls]
        p5 = np.percentile(sub["err_v"], 5) * 100.0
        p50 = np.percentile(sub["err_v"], 50) * 100.0
        p95 = np.percentile(sub["err_v"], 95) * 100.0
        pmax = sub["err_v"].max() * 100.0
        pmin = sub["err_v"].min() * 100.0
        med_abs = sub["abs_err"].median() * 100.0
        mean_err = sub["err_v"].mean() * 100.0
        status = "PASS" if med_abs <= 20.0 and abs(mean_err) < 5.0 else "CHECK"
        print(f"Class {cls} (n={len(sub)}): Median |err_v| = {med_abs:.2f}%, Mean = {mean_err:+.2f}%, p5={p5:+.2f}%, p50={p50:+.2f}%, p95={p95:+.2f}%, max={pmax:+.2f}%, min={pmin:+.2f}% [{status}]")

    all_med = valid_p["abs_err"].median() * 100.0
    all_mean = valid_p["err_v"].mean() * 100.0
    print(f"Overall Fleet (n={len(valid_p)}): Median |err_v| = {all_med:.2f}%, Mean = {all_mean:+.2f}%")

    # 3. Top 10 Worst Vehicles
    print("\n--- 3. Top 10 Worst Vehicles by |err_v| ---")
    worst10 = valid_p.sort_values(by="abs_err", ascending=False).head(10)
    print(worst10[["phys_id", "device_class", "true_speed_factor", "s_hat", "err_v", "a_v", "r_v", "sigma_v", "sigma_rel"]].to_string())

    print("\n--- Calibration Points for 3 Worst Vehicles ---")
    for pid in worst10["phys_id"].head(3).values:
        sub_c = df_cal[df_cal["phys_id"] == pid]
        cls = worst10[worst10["phys_id"] == pid]["device_class"].values[0]
        err = worst10[worst10["phys_id"] == pid]["err_v"].values[0]
        print(f"\nVehicle {pid} (Class {cls}, err_v = {err*100:+.2f}%):")
        print(sub_c[["attempt", "seq", "T", "Ta", "C", "R"]].to_string())


if __name__ == "__main__":
    verify_mix1_fixes()

