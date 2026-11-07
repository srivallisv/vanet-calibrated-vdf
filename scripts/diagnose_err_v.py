import pandas as pd
import numpy as np

df_prof = pd.read_csv('logs/s01_n150_r20_m1_aMIX_pMIX/profiles.csv')
valid_p = df_prof[df_prof['profile_ok']==1].copy()
valid_p['abs_err'] = valid_p['err_v'].abs()

print('=== err_v percentiles by class ===')
for cls in ['H', 'M', 'L']:
    sub = valid_p[valid_p['device_class']==cls]['err_v']
    p5 = np.percentile(sub, 5) * 100
    p50 = np.percentile(sub, 50) * 100
    p95 = np.percentile(sub, 95) * 100
    pmax = np.max(sub) * 100
    pmin = np.min(sub) * 100
    print(f'Class {cls}: min={pmin:+.2f}%, p5={p5:+.2f}%, p50={p50:+.2f}%, p95={p95:+.2f}%, max={pmax:+.2f}%, mean={sub.mean()*100:+.2f}%')

print('\n=== Top 10 worst vehicles by |err_v| ===')
worst10 = valid_p.sort_values(by='abs_err', ascending=False).head(10)
print(worst10[['phys_id', 'device_class', 'true_speed_factor', 's_hat', 'err_v', 'a_v', 'r_v', 'sigma_v', 'sigma_rel']].to_string())

# Load calibration answers to see their 6 points
df_cal = pd.read_csv('logs/s01_n150_r20_m1_aMIX_pMIX/calibration_answers.csv')
print('\n=== 6 calibration points for top 10 worst vehicles ===')
for pid in worst10['phys_id'].values:
    dev_cls = worst10[worst10['phys_id']==pid]['device_class'].values[0]
    err = worst10[worst10['phys_id']==pid]['err_v'].values[0]
    sub_cal = df_cal[df_cal['phys_id']==pid]
    print(f'\nVehicle {pid} (Class {dev_cls}, err_v={err*100:+.2f}%):')
    print(sub_cal[['attempt', 'seq', 'T', 'Ta', 'C', 'R']].to_string())

