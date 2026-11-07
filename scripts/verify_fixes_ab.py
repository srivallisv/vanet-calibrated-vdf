import pandas as pd
import numpy as np

log_dir = 'logs/s01_n150_r20_m1_aMIX_pMIX'

print("==================================================")
print("             FIX A & FIX B VERIFICATION           ")
print("==================================================")

# 1. Fix A: busy_calibrating
df_vdf = pd.read_csv(f'{log_dir}/vdf_events.csv')
print("\n--- 1. FIX A: Regular Puzzles Dropped While Calibrating ---")
print(f"Total regular puzzle events: {len(df_vdf)}")
busy_counts = df_vdf['busy_calibrating'].value_counts()
print(f"busy_calibrating counts:\n{busy_counts.to_string()}")
n_busy = int((df_vdf['busy_calibrating'] == 1).sum())
print(f"Total events flagged with busy_calibrating = 1: {n_busy}")
print(f"no_response counts:\n{df_vdf['no_response'].value_counts().to_string()}")

# 2. Fix B: Profile Quality & Speed Estimation Error
df_prof = pd.read_csv(f'{log_dir}/profiles.csv')
print("\n--- 2. FIX B: Device Profiles & Speed Estimation (|err_v| <= 20%) ---")
print(f"Total profile rows: {len(df_prof)}")
ok_counts = df_prof['profile_ok'].value_counts()
print(f"profile_ok counts:\n{ok_counts.to_string()}")
unique_veh = df_prof['phys_id'].nunique()
failed_veh = df_prof[df_prof['profile_ok'] == 0]['phys_id'].nunique()
print(f"Unique vehicles: {unique_veh}, Failed vehicles (profile_ok=0): {failed_veh} ({failed_veh/unique_veh*100:.2f}%)")

valid_profs = df_prof[df_prof['profile_ok'] == 1].copy()
valid_profs['abs_err'] = valid_profs['err_v'].abs()

for cls in ['H', 'M', 'L']:
    sub = valid_profs[valid_profs['device_class'] == cls]
    med_err = sub['abs_err'].median() * 100.0
    mean_err = sub['err_v'].mean() * 100.0
    std_err = sub['err_v'].std() * 100.0
    status = "PASS <= 20%" if med_err <= 20.0 else "FAIL"
    print(f"Class {cls} (n={len(sub)}): Median |err_v| = {med_err:.2f}%, Mean err_v = {mean_err:+.2f}%, Std = {std_err:.2f}% [{status}]")

all_med_err = valid_profs['abs_err'].median() * 100.0
print(f"Overall Fleet (n={len(valid_profs)}): Median |err_v| = {all_med_err:.2f}% [{'PASS' if all_med_err <= 20.0 else 'FAIL'}]")

# 3. Fix B: Network Delay R Comparison (Calibration vs Regular Answers)
print("\n--- 3. FIX B: Network Delay R Comparison (UserPriority = 3 AC_BE) ---")
# Regular answers
df_reg = df_vdf[(df_vdf['valid'] == 1) & (df_vdf['no_response'] == 0)].copy()

# Calibration answers
df_cal = pd.read_csv(f'{log_dir}/calibration_answers.csv')

print(f"Total regular answered puzzles: {len(df_reg)}")
print(f"Total calibration answers: {len(df_cal)}")

for cls in ['H', 'M', 'L']:
    reg_sub = df_reg[df_reg['device_class'] == cls]
    cal_sub = df_cal[df_cal['device_class'] == cls]
    prof_sub = valid_profs[valid_profs['device_class'] == cls]
    
    med_R_reg = reg_sub['R'].median() * 1000.0
    med_R_cal = cal_sub['R'].median() * 1000.0
    med_r_v = prof_sub['r_v'].median() * 1000.0
    
    diff_R = abs(med_R_reg - med_R_cal)
    diff_rv = abs(med_R_reg - med_r_v)
    
    status_R = "PASS < 1 ms" if diff_R < 1.0 else "CHECK"
    print(f"\nClass {cls}:")
    print(f"  Regular Answer Median R:     {med_R_reg:.3f} ms")
    print(f"  Calibration Answer Median R: {med_R_cal:.3f} ms  --> Diff = {diff_R:.3f} ms [{status_R}]")
    print(f"  Calibration Intercept r_v:   {med_r_v:.3f} ms  --> Diff = {diff_rv:.3f} ms")
