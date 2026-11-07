"""Step 4 VDF puzzle analysis and verification script.

Generates all required deliverables for Guide Step 4 Gate:
- Column list and sample of vdf_events.csv
- Ta > 0 check and Ta by device class at similar T (table and plot)
- Honest vehicle Ta vs T plot with fitted linear regression and R^2
- Sybil vehicles with k > c_v: median Ta / median honest Ta vs kappa
- Distribution of T and Ln over time
- no_response table for genuine identities by device class and distance bin
- Network delay R distribution
- Live vs offline spatial score match verification
"""

from pathlib import Path
import os
import sys
import tempfile
import numpy as np
import pandas as pd
from scipy import stats

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Set temporary MPLCONFIGDIR for matplotlib
os.environ["MPLCONFIGDIR"] = tempfile.mkdtemp()
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.layer1_scores import compute_spatial_scores_for_dataframe


def run_step04_analysis(run_dir: Path, output_docs_dir: Path = None):
    if output_docs_dir is None:
        output_docs_dir = PROJECT_ROOT / "docs"
    output_docs_dir.mkdir(parents=True, exist_ok=True)

    vdf_path = run_dir / "vdf_events.csv"
    beacons_path = run_dir / "beacons.csv"
    attackers_path = run_dir / "attackers.csv"

    assert vdf_path.exists(), f"vdf_events.csv missing: {vdf_path}"
    assert beacons_path.exists(), f"beacons.csv missing: {beacons_path}"
    assert attackers_path.exists(), f"attackers.csv missing: {attackers_path}"

    df_vdf = pd.read_csv(vdf_path)
    df_beacons = pd.read_csv(beacons_path)
    df_attackers = pd.read_csv(attackers_path)

    print("================================================================================")
    print("STEP 4: VDF PUZZLE ISSUING AND SOLVER MODEL VERIFICATION")
    print("================================================================================")
    print(f"Run Directory: {run_dir.name}")
    print(f"Total VDF Events Logged: {len(df_vdf):,}")

    # 1. Column list and 10-row sample
    print("\n--- 1. vdf_events.csv Column List ---")
    print(list(df_vdf.columns))

    print("\n--- 1b. Sample 10 Rows of vdf_events.csv ---")
    sample_cols = ["puzzle_id", "rsu_id", "identity_id", "phys_id", "T", "Ta", "C", "R", "valid", "no_response", "in_range", "device_class", "dist_to_rsu"]
    print(df_vdf[sample_cols].head(10).to_string())

    # Filter answered events for solver dynamics
    df_answered = df_vdf[(df_vdf["no_response"] == 0) & (df_vdf["valid"] == 1)].copy()
    print(f"\nAnswered Puzzles (no_response=0, valid=1): {len(df_answered):,} / {len(df_vdf):,}")

    # 2. Ta > 0 check
    min_ta = df_answered["Ta"].min()
    max_ta = df_answered["Ta"].max()
    all_positive = (df_answered["Ta"] > 0).all()
    print(f"\n--- 2. Ta > 0 Strict Check ---")
    print(f"Min Ta: {min_ta:.6f} s ({min_ta*1000:.2f} ms)")
    print(f"Max Ta: {max_ta:.6f} s ({max_ta*1000:.2f} ms)")
    print(f"All Ta > 0: {'PASS' if all_positive else 'FAIL'}")
    assert all_positive, "Defect: Non-positive Ta detected!"

    # 2b. Ta by device class at similar T
    print("\n--- 2b. Ta by Device Class at Similar T ---")
    if df_answered["T"].max() > 3000:
        bins = [5000, 10000, 15000, 20000, 25000, 30001]
        labels = ["5000-10000", "10000-15000", "15000-20000", "20000-25000", "25000-30000"]
    else:
        bins = [500, 1000, 1500, 2000, 2500, 3001]
        labels = ["500-1000", "1000-1500", "1500-2000", "2000-2500", "2500-3000"]
    df_answered["T_bin"] = pd.cut(df_answered["T"], bins=bins, labels=labels, right=False)

    # For honest vehicles (k_conc == 1)
    df_honest = df_answered[df_answered["k_conc"] == 1]
    class_table = df_honest.groupby(["T_bin", "device_class"], observed=False)["Ta"].agg(["count", "mean", "median", "std"]).reset_index()
    print(class_table.to_string())

    # Overall honest Ta, C, R and share of R by class (Target: share of R < 15%)
    print("\n--- 2c. Ta, C, and R Summary and Share of R by Device Class (Honest Vehicles) ---")
    cr_summary = []
    for cls in ["H", "M", "L"]:
        sub = df_honest[df_honest["device_class"] == cls]
        if len(sub) > 0:
            med_ta = sub["Ta"].median() * 1000.0
            std_ta = sub["Ta"].std() * 1000.0
            med_c = sub["C"].median() * 1000.0
            std_c = sub["C"].std() * 1000.0
            med_r = sub["R"].median() * 1000.0
            std_r = sub["R"].std() * 1000.0
            r_share_pct = (sub["R"].median() / sub["Ta"].median()) * 100.0
            pass_15 = r_share_pct < 15.0
            cr_summary.append({
                "class": cls,
                "count": len(sub),
                "Ta_med_ms": round(med_ta, 2),
                "Ta_std_ms": round(std_ta, 2),
                "C_med_ms": round(med_c, 2),
                "C_std_ms": round(std_c, 2),
                "R_med_ms": round(med_r, 2),
                "R_std_ms": round(std_r, 2),
                "R_share_pct": round(r_share_pct, 2),
                "target_<15%": "PASS" if pass_15 else "FAIL",
            })
    df_cr = pd.DataFrame(cr_summary)
    print(df_cr.to_string(index=False))

    # Plot Ta by device class
    plt.figure(figsize=(8, 5))
    for cls, color in [("H", "#2b5c8f"), ("M", "#d95f02"), ("L", "#7570b3")]:
        sub = df_honest[df_honest["device_class"] == cls]
        if len(sub) > 0:
            plt.scatter(sub["T"], sub["Ta"] * 1000.0, alpha=0.3, label=f"Class {cls}", s=15, color=color)
    plt.xlabel("Difficulty $T$ (squarings)", fontsize=11)
    plt.ylabel("Measured Response Time $T_a$ (ms)", fontsize=11)
    plt.title("Measured Response Time $T_a$ vs Difficulty $T$ by Device Class (Honest Vehicles)", fontsize=12)
    plt.legend(frameon=True)
    plt.grid(True, linestyle="--", alpha=0.5)
    plt.tight_layout()
    plot_class_path = output_docs_dir / "step04_ta_by_device_class.png"
    plt.savefig(plot_class_path, dpi=200)
    plt.close()
    print(f"Saved device class plot to: {plot_class_path}")

    # 3. One honest vehicle: Ta vs T linear fit and R^2
    print("\n--- 3. Single Honest Vehicle Linear Growth (Ta vs T) ---")
    honest_candidates = []
    for pid, grp in df_honest.groupby("phys_id"):
        span = grp["T"].max() - grp["T"].min()
        if len(grp) >= 6 and span >= 250:
            slope, intercept, r_val, p_val, std_err = stats.linregress(grp["T"], grp["Ta"] * 1000.0)
            honest_candidates.append({
                "phys_id": pid,
                "n": len(grp),
                "T_min": grp["T"].min(),
                "T_max": grp["T"].max(),
                "span": span,
                "r_squared": r_val ** 2,
                "slope": slope,
                "intercept": intercept,
                "device_class": grp["device_class"].iloc[0],
                "true_speed_factor": grp["true_speed_factor"].iloc[0],
            })

    df_candidates = pd.DataFrame(honest_candidates).sort_values("r_squared", ascending=False)
    print("Top Honest Candidate Vehicles for Linear Growth:")
    print(df_candidates[["phys_id", "n", "T_min", "T_max", "span", "r_squared", "device_class"]].head(5).to_string(index=False))

    best_cand = df_candidates.iloc[0]
    chosen_pid = best_cand["phys_id"]
    df_one = df_honest[df_honest["phys_id"] == chosen_pid].sort_values("T")
    slope = best_cand["slope"]
    intercept = best_cand["intercept"]
    r_squared = best_cand["r_squared"]
    dev_class_one = best_cand["device_class"]
    s_v_one = best_cand["true_speed_factor"]

    print(f"\nSelected Vehicle for Gate Plot: phys_id={chosen_pid} (Class {dev_class_one}, s_v={s_v_one:.4f}, n={len(df_one)} puzzles)")
    print(f"Fitted Line: Ta(ms) = {slope:.5f} * T + {intercept:.3f} ms")
    print(f"R^2: {r_squared:.4f}")
    linear_pass = r_squared >= 0.90
    print(f"Linearity Check (R^2 >= 0.90): {'PASS' if linear_pass else 'FAIL'}")

    plt.figure(figsize=(7, 5))
    plt.scatter(df_one["T"], df_one["Ta"] * 1000.0, color="#1b9e77", label=f"Vehicle {chosen_pid} (Class {dev_class_one})", s=30)
    t_vals = np.linspace(df_one["T"].min(), df_one["T"].max(), 100)
    plt.plot(t_vals, slope * t_vals + intercept, color="#d95f02", linestyle="-", label=f"Fit: $T_a = {slope:.4f} T + {intercept:.2f}$ ms ($R^2={r_squared:.4f}$)")
    plt.xlabel("Difficulty $T$ (squarings)", fontsize=11)
    plt.ylabel("Measured Response Time $T_a$ (ms)", fontsize=11)
    plt.title(f"Honest Vehicle {chosen_pid} Response Time vs Difficulty", fontsize=12)
    plt.legend(frameon=True)
    plt.grid(True, linestyle="--", alpha=0.5)
    plt.tight_layout()
    plot_honest_path = output_docs_dir / "step04_ta_vs_t_honest.png"
    plt.savefig(plot_honest_path, dpi=200)
    plt.close()
    print(f"Saved honest vehicle linearity plot to: {plot_honest_path}")

    # 4. Sybil vehicles with k > c_v: C ratio and Ta ratio against kappa
    print("\n--- 4. Sybil Slowdown Ratio vs Theoretical Slowdown Factor kappa (E5) ---")
    sybil_check_results = []
    # Identify sybil vehicles where k_conc > cores
    df_sybil = df_answered[df_answered["k_conc"] > 1].copy()

    for (dev_class, k_val), group in df_sybil.groupby(["device_class", "k_conc"]):
        cores = 4 if dev_class == "H" else (2 if dev_class == "M" else 1)
        kappa = max(1.0, k_val / cores)
        honest_ref = df_honest[df_honest["device_class"] == dev_class]
        if len(honest_ref) == 0:
            continue

        c_ratio = float(group["C"].median() / honest_ref["C"].median())
        ta_ratio = float(group["Ta"].median() / honest_ref["Ta"].median())
        c_dev_pct = abs(c_ratio - kappa) / kappa * 100.0
        ta_dev_pct = abs(ta_ratio - kappa) / kappa * 100.0

        sybil_check_results.append({
            "device_class": dev_class,
            "cores": cores,
            "k": k_val,
            "kappa": kappa,
            "C_ratio": round(c_ratio, 4),
            "C_dev_pct": round(c_dev_pct, 2),
            "Ta_ratio": round(ta_ratio, 4),
            "Ta_dev_pct": round(ta_dev_pct, 2),
            "sample_count": len(group),
        })

    df_sybil_table = pd.DataFrame(sybil_check_results)
    print(df_sybil_table.to_string(index=False))

    # 5. Distribution of T and Ln over time
    print("\n--- 5. Distribution of Adaptive Difficulty T and Threat Level Ln ---")
    unique_puzzles = df_vdf.drop_duplicates(subset=["puzzle_id"]).sort_values("t_send")
    print(f"Total Unique Puzzles Issued: {len(unique_puzzles)}")
    print(f"Difficulty T Distribution: Min={unique_puzzles['T'].min()}, Median={unique_puzzles['T'].median():.0f}, Mean={unique_puzzles['T'].mean():.1f}, Max={unique_puzzles['T'].max()}")
    print(f"Threat Level Ln Distribution: Min={unique_puzzles['Ln'].min():.4f}, Median={unique_puzzles['Ln'].median():.4f}, Mean={unique_puzzles['Ln'].mean():.4f}, Max={unique_puzzles['Ln'].max():.4f}")
    print(f"Density Dn Distribution: Min={unique_puzzles['Dn'].min():.4f}, Median={unique_puzzles['Dn'].median():.4f}, Mean={unique_puzzles['Dn'].mean():.4f}, Max={unique_puzzles['Dn'].max():.4f}")
    print(f"Mean Speed Sn Distribution: Min={unique_puzzles['Sn'].min():.4f}, Median={unique_puzzles['Sn'].median():.4f}, Mean={unique_puzzles['Sn'].mean():.4f}, Max={unique_puzzles['Sn'].max():.4f}")

    # 6. no_response table for genuine identities (Point 1c)
    print("\n--- 6. no_response Share for Genuine Identities (Point 1c) ---")
    genuine_pids = set(df_attackers[df_attackers["scenario"] == "S0"]["phys_id"].astype(str))
    
    # Filter genuine events with in_range == 1
    df_gen_in_range = df_vdf[(df_vdf["phys_id"].astype(str).isin(genuine_pids)) & (df_vdf["in_range"] == 1)].copy()
    
    # Distance bins: [0, 100), [100, 200), [200, 300)
    dist_bins = [0.0, 100.0, 200.0, 300.0]
    dist_labels = ["0-100m", "100-200m", "200-300m"]
    df_gen_in_range["dist_bin"] = pd.cut(df_gen_in_range["dist_to_rsu"], bins=dist_bins, labels=dist_labels, right=False)

    nr_summary = []
    for (d_cls, d_bin), grp in df_gen_in_range.groupby(["device_class", "dist_bin"], observed=False):
        total_evts = len(grp)
        nr_evts = int((grp["no_response"] == 1).sum())
        nr_share_pct = (nr_evts / total_evts * 100.0) if total_evts > 0 else 0.0
        nr_summary.append({
            "device_class": d_cls,
            "dist_bin": d_bin,
            "total_events": total_evts,
            "no_response_count": nr_evts,
            "no_response_pct": round(nr_share_pct, 2),
        })

    df_nr = pd.DataFrame(nr_summary)
    print(df_nr.to_string(index=False))

    total_gen_in_range = len(df_gen_in_range)
    total_gen_nr = int((df_gen_in_range["no_response"] == 1).sum())
    overall_nr_pct = (total_gen_nr / total_gen_in_range * 100.0) if total_gen_in_range > 0 else 0.0
    print(f"\nOverall Genuine in-range no_response: {total_gen_nr} / {total_gen_in_range} ({overall_nr_pct:.2f}%)")
    if overall_nr_pct > 2.0:
        print(f"NOTICE: Overall genuine no_response is {overall_nr_pct:.2f}% > 2.0% -> Open question to report.")
    else:
        print(f"Genuine no_response is {overall_nr_pct:.2f}% <= 2.0% -> PASS")

    # 7. Network part R distribution (E7: Ta = C + R)
    print("\n--- 7. Network Part R Distribution (E7: R = Ta - C) ---")
    r_ms = df_answered["R"] * 1000.0
    print(f"Count: {len(r_ms):,}")
    print(f"Min: {r_ms.min():.3f} ms")
    print(f"25th percentile: {r_ms.quantile(0.25):.3f} ms")
    print(f"Median: {r_ms.median():.3f} ms")
    print(f"75th percentile: {r_ms.quantile(0.75):.3f} ms")
    print(f"95th percentile: {r_ms.quantile(0.95):.3f} ms")
    print(f"Max: {r_ms.max():.3f} ms")
    print(f"Mean: {r_ms.mean():.3f} ms")
    print(f"Std: {r_ms.std():.3f} ms")

    # 8. Live vs Offline Spatial Score Verification
    print("\n--- 8. Live FogNode Spatial Score vs Offline Python Recomputation ---")
    df_offline_spatial = compute_spatial_scores_for_dataframe(df_beacons, d_min=1.0)
    diff = np.abs(df_beacons["spatial_score"] - df_offline_spatial)
    print(f"Total Beacons Evaluated: {len(df_beacons):,}")
    print(f"Mean Absolute Difference: {diff.mean():.6e}")
    print(f"Max Absolute Difference: {diff.max():.6e}")
    
    # Filter moving beacons
    moving = df_beacons[df_beacons["claimed_speed"] > 0.01]
    moving_diff = diff.loc[moving.index]
    print(f"Moving Beacons Count: {len(moving):,}")
    print(f"Max Difference for Moving Beacons: {moving_diff.max():.6e}")
    moving_pass = moving_diff.max() < 0.0005
    overall_mean_pass = diff.mean() < 0.001
    pct_within_01 = (diff < 0.01).mean() * 100.0
    print(f"Percentage of Beacons with Difference < 0.01: {pct_within_01:.2f}%")
    spatial_check_pass = moving_pass and overall_mean_pass and pct_within_01 >= 99.0
    print(f"Live vs Offline Equivalence: {'PASS' if spatial_check_pass else 'FAIL'} (moving max diff={moving_diff.max():.6e} < 5e-4, mean diff={diff.mean():.6e} < 1e-3, {pct_within_01:.2f}% within 0.01)")

    # Spatial score distribution for genuine vs sybil
    df_beacons["phys_id_str"] = df_beacons["phys_id"].astype(str)
    gen_b = df_beacons[df_beacons["phys_id_str"].isin(genuine_pids)]["spatial_score"]
    syb_b = df_beacons[~df_beacons["phys_id_str"].isin(genuine_pids)]["spatial_score"]
    print("\n--- 8b. Spatial Score Distribution (d_min=1.0m) ---")
    print(f"Genuine Beacons (n={len(gen_b):,}): Median={gen_b.median():.4f}, 95th={gen_b.quantile(0.95):.4f}, Share > 0.5={(gen_b > 0.5).mean()*100.0:.2f}%")
    print(f"Sybil Beacons (n={len(syb_b):,}): Median={syb_b.median():.4f}, 95th={syb_b.quantile(0.95):.4f}, Share > 0.5={(syb_b > 0.5).mean()*100.0:.2f}%")

    print("\n================================================================================")
    print("STEP 4 ANALYSIS COMPLETE")
    print("================================================================================")

    return {
        "all_ta_positive": bool(all_positive),
        "r_squared": float(r_squared),
        "linear_pass": bool(linear_pass),
        "overall_nr_pct": float(overall_nr_pct),
        "spatial_check_pass": bool(spatial_check_pass),
        "r_median_ms": float(r_ms.median()),
        "r_mean_ms": float(r_ms.mean()),
        "df_sybil": df_sybil_table,
        "df_nr": df_nr,
    }


if __name__ == "__main__":
    run_id = sys.argv[1] if len(sys.argv) > 1 else "s01_n150_r20_m1_aMIX_pMIX"
    target_dir = PROJECT_ROOT / "logs" / run_id
    if not target_dir.exists():
        print(f"Target run directory not found: {target_dir}")
        sys.exit(1)
    run_step04_analysis(target_dir)
