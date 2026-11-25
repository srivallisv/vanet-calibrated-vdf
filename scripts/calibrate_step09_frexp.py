"""Step 9 Item 8: Expected Forwarding Ratio Calibration on Honest Data.

Loads 5 clean Mix-0 seeds (seeds 1-5), checks completion at t = 600s with complete packets.csv,
compares observed FR against LQ^2, plots results/step09_frexp_calibration.png,
saves results/step09_frexp_calibration.csv, and if MAD > 0.1, fits an isotonic regression
and saves it in data/calibration_constants.json.
"""

from pathlib import Path
import json
import sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.isotonic import IsotonicRegression

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
from src.config_loader import load_config
from src.vdf_scoring import load_calibration_constants


def check_run_integrity(run_id: str) -> dict:
    """Check that run reached t = 600s and packets.csv accounting matches."""
    log_dir = PROJECT_ROOT / "logs" / run_id
    pkts_file = log_dir / "packets.csv"
    beacons_file = log_dir / "beacons.csv"
    hops_file = log_dir / "hops.csv"

    if not (pkts_file.exists() and beacons_file.exists() and hops_file.exists()):
        return {"run_id": run_id, "status": "MISSING_FILES"}

    df_pkts = pd.read_csv(pkts_file)
    df_beacons = pd.read_csv(beacons_file)

    t_col = "pos_time" if "pos_time" in df_beacons.columns else ("t" if "t" in df_beacons.columns else "pos_time")
    max_t = float(df_beacons[t_col].max())

    total_pkts = len(df_pkts)
    outcomes = df_pkts["outcome"].value_counts().to_dict()
    accounting_sum = sum(outcomes.values())
    accounting_match = (accounting_sum == total_pkts)

    return {
        "run_id": run_id,
        "max_t_s": max_t,
        "finished_at_600s": max_t >= 595.0,
        "total_packets": total_pkts,
        "accounting_sum": accounting_sum,
        "accounting_match": accounting_match,
        "outcomes": outcomes,
    }


def main():
    seeds = [1, 2, 3, 4, 5]
    run_ids = [f"s{s:02d}_n150_r00_m0_aS0_p000" for s in seeds]

    print("=================================================================")
    print("STEP 9 ITEM 8: CHECKING 5 CLEAN MIX-0 SEEDS (SEEDS 1-5)")
    print("=================================================================")

    all_hops = []
    run_checks = []

    for rid in run_ids:
        chk = check_run_integrity(rid)
        run_checks.append(chk)
        print(f"Run {rid}: max_t={chk.get('max_t_s', 0):.1f}s, total_pkts={chk.get('total_packets', 0)}, "
              f"accounting_match={chk.get('accounting_match')}")
        if not chk.get("accounting_match", False):
            print(f"ERROR: Run {rid} failed accounting check!")
            sys.exit(1)

        hops_path = PROJECT_ROOT / "logs" / rid / "hops.csv"
        df_h = pd.read_csv(hops_path)
        # Filter is_dest == 0
        df_h = df_h[df_h["is_dest"] == 0].copy()
        df_h["seed"] = int(rid[1:3])
        all_hops.append(df_h)

    df_all_hops = pd.concat(all_hops, ignore_index=True)
    total_hops_count = len(df_all_hops)
    print(f"\nTotal non-destination hops across 5 seeds: {total_hops_count}")

    # Bins for calibration evaluation
    # Fine bins: 20 bins from 0.0 to 1.0 (step 0.05)
    fine_bins = np.linspace(0.0, 1.0001, 21)
    fine_labels = [f"{fine_bins[i]:.2f}-{fine_bins[i+1]:.2f}" for i in range(len(fine_bins)-1)]
    df_all_hops["lq_bin"] = pd.cut(df_all_hops["lq"], bins=fine_bins, labels=fine_labels, right=False)

    calib_rows = []
    valid_abs_diffs = []
    bin_weights = []

    for l_label, grp in df_all_hops.groupby("lq_bin", observed=False):
        n = len(grp)
        if n == 0:
            continue
        mlq = float(grp["lq"].mean())
        mlq2 = float((grp["lq"]**2).mean())
        fr_obs = float(grp["forwarded"].mean())
        theo_fr = float(max(0.05, mlq2))
        abs_diff = abs(fr_obs - theo_fr)

        calib_rows.append({
            "lq_bin": str(l_label),
            "n_hops": n,
            "mean_lq": round(mlq, 4),
            "mean_lq_sq": round(mlq2, 4),
            "observed_fr": round(fr_obs, 4),
            "theoretical_lq2": round(theo_fr, 4),
            "diff_obs_minus_theo": round(fr_obs - theo_fr, 4),
            "abs_diff": round(abs_diff, 4),
            "ratio_obs_to_lq2": round(fr_obs / theo_fr, 4) if theo_fr > 0 else 0.0,
        })

        if n >= 10:
            valid_abs_diffs.append(abs_diff)
            bin_weights.append(n)

    df_calib = pd.DataFrame(calib_rows)
    out_csv = PROJECT_ROOT / "results" / "step09_frexp_calibration.csv"
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    df_calib.to_csv(out_csv, index=False)

    unweighted_mad = float(np.mean(valid_abs_diffs)) if valid_abs_diffs else 0.0
    weighted_mad = float(np.average(valid_abs_diffs, weights=bin_weights)) if valid_abs_diffs else 0.0

    print("\nCalibration Table (Observed FR vs. LQ^2):")
    print(df_calib.to_string(index=False))
    print(f"\nMean Absolute Difference across valid bins: {unweighted_mad:.4f}")
    print(f"Weighted Mean Absolute Difference: {weighted_mad:.4f}")

    # Guide Step 9 Item 8 Criterion: If MAD > 0.1, fit isotonic regression
    use_isotonic = (unweighted_mad > 0.10 or weighted_mad > 0.10)
    print(f"Criterion (MAD > 0.10): {use_isotonic}")

    # Fit Isotonic Regression on (LQ, forwarded)
    lq_vals = df_all_hops["lq"].values
    fwd_vals = df_all_hops["forwarded"].values

    iso = IsotonicRegression(y_min=0.05, y_max=1.0, increasing=True)
    iso.fit(lq_vals, fwd_vals)

    # Evaluate smooth curve from 0.0 to 1.0
    x_grid = np.linspace(0.0, 1.0, 101)
    y_iso = iso.predict(x_grid)
    y_theo = np.maximum(0.05, x_grid ** 2)

    # Generate Plot
    fig, ax = plt.subplots(figsize=(8, 6))
    
    # Plot empirical bin points
    ax.scatter(
        df_calib["mean_lq"],
        df_calib["observed_fr"],
        color="crimson",
        s=df_calib["n_hops"] / 500 + 30,
        alpha=0.8,
        label=f"Observed FR (5 seeds, N={total_hops_count})",
        zorder=5,
    )

    # Plot theoretical LQ^2 curve
    ax.plot(
        x_grid,
        y_theo,
        color="black",
        linestyle="--",
        linewidth=2,
        label="Theoretical E27: max(0.05, LQ²)",
    )

    # Plot fitted Isotonic Regression curve
    ax.plot(
        x_grid,
        y_iso,
        color="blue",
        linewidth=2.5,
        label=f"Calibrated Isotonic Regression (MAD={weighted_mad:.3f})",
    )

    ax.set_title("Step 9 Forwarding Rate Calibration on Honest Fleet (Seeds 1-5)", fontsize=13, fontweight="bold")
    ax.set_xlabel("Link Quality (LQ)", fontsize=11)
    ax.set_ylabel("Expected Forwarding Rate (FR_exp)", fontsize=11)
    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(0.0, 1.05)
    ax.grid(True, linestyle=":", alpha=0.6)
    ax.legend(fontsize=10, loc="upper left")

    out_png = PROJECT_ROOT / "results" / "step09_frexp_calibration.png"
    plt.tight_layout()
    plt.savefig(out_png, dpi=300)
    plt.close()
    print(f"Saved calibration plot to {out_png}")

    # Knot extraction for piecewise linear representation in calibration_constants.json
    # Sample 21 uniform knots along [0.0, 1.0]
    knot_x = np.linspace(0.0, 1.0, 21)
    knot_y = iso.predict(knot_x)
    knot_y = np.nan_to_num(knot_y, nan=0.05)
    knot_y = np.maximum(0.05, knot_y)

    constants_path = PROJECT_ROOT / "data" / "calibration_constants.json"
    with open(constants_path, "r", encoding="utf-8") as f:
        constants_data = json.load(f)

    constants_data["frexp_calibration"] = {
        "calibrated": bool(use_isotonic),
        "unweighted_mad": round(unweighted_mad, 4),
        "weighted_mad": round(weighted_mad, 4),
        "criterion_mad_gt_0_1": bool(use_isotonic),
        "floor_frexp": 0.05,
        "n_seeds": len(seeds),
        "total_hops": total_hops_count,
        "x_knots": [round(float(x), 4) for x in knot_x],
        "y_knots": [round(float(y), 4) for y in knot_y],
        "runs": run_ids,
    }

    with open(constants_path, "w", encoding="utf-8") as f:
        json.dump(constants_data, f, indent=2)

    print(f"Updated {constants_path} with frexp_calibration entry.")


if __name__ == "__main__":
    main()

