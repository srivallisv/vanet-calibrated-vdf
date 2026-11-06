# Snippet 2: calibration line (E8), speed estimate (E9) and VDF score (E12 to E15) (Steps 5 and 6)
import numpy as np
import sys

EPS = 1e-6

def fit_profile(T_list, Ta_list):
    """Least-squares line Ta = a*T + r through the calibration points."""
    T = np.asarray(T_list, float)
    Ta = np.asarray(Ta_list, float)
    a, r = np.polyfit(T, Ta, 1)
    resid = Ta - (a * T + r)
    sigma = np.sqrt((resid ** 2).sum() / (len(T) - 2))
    r = float(np.clip(r, 0.0, 0.5))
    ok = (a > 0) and (sigma < 0.5 * Ta.mean())
    return float(a), r, float(sigma), bool(ok)

def vdf_score(Ta, T, a, r, sigma_rel, delta0=0.05, z_tol=2.0):
    """Returns (Te, D, delta, score, q) for one puzzle answer."""
    Te = a * T + r # expected time (E11)
    D = abs(Ta - Te) / (Te + EPS) # relative deviation (E12)
    delta = max(delta0, z_tol * sigma_rel) # tolerance (E13)
    score = float(np.clip(D - delta, 0.0, 1.0)) # VDF score (E14)
    q = Ta / (Te + EPS) # slowdown ratio (E15)
    return Te, D, delta, score, q

if __name__ == "__main__":
    t_ref = 0.020 # ms
    a_true = t_ref / 0.5
    Ts = [100, 100, 200, 200, 400, 400]
    Tas = [a_true * T for T in Ts] # noise-free calibration
    a, r, sigma, ok = fit_profile(Ts, Tas)
    s_hat = t_ref / a
    print("a (ms/squaring) =", round(a, 4), " r =", round(r, 4), " s_hat =", round(s_hat, 3), " ok =", ok)
    T = 1500
    results = {}
    for name, Ta in [("genuine M", 60.0), ("Sybil M, k=4 on 2 cores", 120.0)]:
        res = [round(x, 3) for x in vdf_score(Ta, T, a, r, sigma_rel=0.0)]
        results[name] = res
        print(name, res)

    # Verifications:
    # slope 0.04, intercept 0, speed estimate 0.5, genuine-M score 0, Sybil-M score 0.95, slowdown ratio 2
    slope_check = abs(a - 0.04) < 1e-4
    intercept_check = abs(r - 0.0) < 1e-4
    speed_check = abs(s_hat - 0.5) < 1e-4
    genuine_score_check = abs(results["genuine M"][3] - 0.0) < 1e-4
    sybil_score_check = abs(results["Sybil M, k=4 on 2 cores"][3] - 0.95) < 1e-4
    slowdown_ratio_check = abs(results["Sybil M, k=4 on 2 cores"][4] - 2.0) < 1e-4

    print("\nChecks:")
    print(f"  slope == 0.04: {slope_check} (got {round(a, 4)})")
    print(f"  intercept == 0: {intercept_check} (got {round(r, 4)})")
    print(f"  speed estimate == 0.5: {speed_check} (got {round(s_hat, 3)})")
    print(f"  genuine-M score == 0: {genuine_score_check} (got {results['genuine M'][3]})")
    print(f"  Sybil-M score == 0.95: {sybil_score_check} (got {results['Sybil M, k=4 on 2 cores'][3]})")
    print(f"  slowdown ratio == 2: {slowdown_ratio_check} (got {results['Sybil M, k=4 on 2 cores'][4]})")

    if slope_check and intercept_check and speed_check and genuine_score_check and sybil_score_check and slowdown_ratio_check:
        print("PASS: All Snippet 2 values match expected output exactly.")
        sys.exit(0)
    else:
        print("FAIL: One or more Snippet 2 values mismatch.")
        sys.exit(1)
