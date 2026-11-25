"""Step 9 completion round analysis script.

Computes and saves:
1a) Histogram of fw_n_obs (after 60 s warm-up) for Mix-0/1/2 and the 5 clean seeds
    -> results/step09_nobs_hist.png and results/step09_nobs_hist.csv
1b) Table of mean BH_score and flag rate by n_j bin (0, 1-2, 3-4, 5-9, 10+)
    and by configured p (0, 0.3, 0.5, 0.7, 1.0) for Mix-0/1/2
    -> results/step09_bh_by_nobs.csv
1c) On the 5 clean seeds: share of honest IDENTITIES ever above T_bh,
    and the distribution of each identity's share of beacons above T_bh (median, p90, mean).
1d) ROC-AUC restricted to rows with fw_n_obs >= 5, and per-identity AUC
    (mean BH_score per identity predicting y_bh).
Updates:
    -> results/step09_evaluation.json
    -> results/step09_evaluation.csv
"""

from collections import defaultdict
import json
from pathlib import Path
import sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.metrics import roc_auc_score

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
from src.config_loader import load_config
from src.vdf_scoring import load_calibration_constants
from src.black_hole_monitor import compute_black_hole_features, build_calibrated_frexp_evaluator


def parse_attackers(att_file: Path) -> dict:
    """Parse attackers.csv to map identity_id to ground truth."""
    if not att_file.exists():
        return {}
    df = pd.read_csv(att_file)
    id_map = {}
    for _, row in df.iterrows():
        phys = str(row["phys_id"])
        scen = str(row["scenario"])
        p_val = float(row.get("p", 0.0))
        k_val = int(row.get("k", 1))
        y_syb = int(row.get("y_sybil", 0))
        y_bh = int(row.get("y_bh", 0))
        y_mal = int(row.get("y_mal", 0))

        raw_ids = str(row["identity_ids"]).split(";")
        for i_id in raw_ids:
            i_clean = i_id.strip()
            if not i_clean:
                continue
            id_map[i_clean] = {
                "phys_id": phys,
                "scenario": scen,
                "p": p_val,
                "k": k_val,
                "y_sybil": y_syb,
                "y_bh": y_bh,
                "y_mal": y_mal,
                "is_honest": (y_mal == 0),
            }
    return id_map


def load_and_process_run(run_dir: Path, cfg: dict, frexp_evaluator):
    """Load and process a run, returning the evaluated beacons DataFrame after 60s warm-up."""
    beacons_file = run_dir / "beacons.csv"
    hops_file = run_dir / "hops.csv"
    att_file = run_dir / "attackers.csv"

    if not (beacons_file.exists() and hops_file.exists()):
        raise FileNotFoundError(f"Missing beacons or hops in {run_dir}")

    df_beacons = pd.read_csv(beacons_file)
    df_hops = pd.read_csv(hops_file)
    att_map = parse_attackers(att_file)

    df_feat = compute_black_hole_features(
        df_beacons=df_beacons,
        df_hops=df_hops,
        cfg=cfg,
        frexp_evaluator=frexp_evaluator,
    )

    t_col = "pos_time" if "pos_time" in df_feat.columns else "t"
    df_eval = df_feat[df_feat[t_col] >= 60.0].copy()

    df_eval["is_honest"] = [att_map.get(i, {}).get("is_honest", True) for i in df_eval["identity_id"]]
    df_eval["y_bh"] = [att_map.get(i, {}).get("y_bh", 0) for i in df_eval["identity_id"]]
    df_eval["scenario"] = [att_map.get(i, {}).get("scenario", "S0") for i in df_eval["identity_id"]]
    df_eval["p_drop"] = [att_map.get(i, {}).get("p", 0.0) for i in df_eval["identity_id"]]

    return df_eval


def assign_nobs_bin(n: int) -> str:
    if n == 0:
        return "0"
    elif 1 <= n <= 2:
        return "1-2"
    elif 3 <= n <= 4:
        return "3-4"
    elif 5 <= n <= 9:
        return "5-9"
    else:
        return "10+"


def main():
    cfg = load_config()
    constants = load_calibration_constants()
    frexp_evaluator = build_calibrated_frexp_evaluator(constants)

    clean_run_ids = [f"s{s:02d}_n150_r00_m0_aS0_p000" for s in range(1, 6)]
    attacked_run_ids = [
        "s01_n150_r20_m0_aMIX_pMIX",
        "s01_n150_r20_m1_aMIX_pMIX",
        "s01_n150_r20_m2_aMIX_pMIX",
    ]

    print("Loading and computing features for all runs...")
    clean_dfs = {}
    for r_id in clean_run_ids:
        r_dir = PROJECT_ROOT / "logs" / r_id
        clean_dfs[r_id] = load_and_process_run(r_dir, cfg, frexp_evaluator)
        print(f"Loaded {r_id}: {len(clean_dfs[r_id])} eval beacons.")

    attacked_dfs = {}
    for r_id in attacked_run_ids:
        r_dir = PROJECT_ROOT / "logs" / r_id
        attacked_dfs[r_id] = load_and_process_run(r_dir, cfg, frexp_evaluator)
        print(f"Loaded {r_id}: {len(attacked_dfs[r_id])} eval beacons.")

    results_dir = PROJECT_ROOT / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    # =========================================================================
    # ITEM 1A: Histogram of fw_n_obs (results/step09_nobs_hist.png & .csv)
    # =========================================================================
    print("\n--- Generating Item 1a: fw_n_obs Histogram ---")
    hist_rows = []
    
    # Granular bins for detailed histogram
    granular_bins = [
        ("0", lambda x: x == 0),
        ("1", lambda x: x == 1),
        ("2", lambda x: x == 2),
        ("3", lambda x: x == 3),
        ("4", lambda x: x == 4),
        ("5", lambda x: x == 5),
        ("6", lambda x: x == 6),
        ("7", lambda x: x == 7),
        ("8", lambda x: x == 8),
        ("9", lambda x: x == 9),
        ("10-14", lambda x: (x >= 10) & (x <= 14)),
        ("15-19", lambda x: (x >= 15) & (x <= 19)),
        ("20+", lambda x: x >= 20),
    ]

    all_runs_dict = {**clean_dfs, **attacked_dfs}
    # Add pooled clean
    pooled_clean_df = pd.concat([clean_dfs[r_id] for r_id in clean_run_ids], ignore_index=True)
    all_runs_dict["clean_pooled_seeds1_5"] = pooled_clean_df

    for r_name, df_run in all_runs_dict.items():
        n_obs = df_run["fw_n_obs"].values
        total_b = len(n_obs)
        row = {
            "run_id": r_name,
            "total_beacons": total_b,
            "mean_n_obs": float(np.mean(n_obs)),
            "median_n_obs": float(np.median(n_obs)),
            "p75_n_obs": float(np.percentile(n_obs, 75)),
            "p90_n_obs": float(np.percentile(n_obs, 90)),
            "p95_n_obs": float(np.percentile(n_obs, 95)),
            "max_n_obs": int(np.max(n_obs)),
            "bin_0_pct": float(np.mean(n_obs == 0) * 100.0),
            "bin_1_2_pct": float(np.mean((n_obs >= 1) & (n_obs <= 2)) * 100.0),
            "bin_3_4_pct": float(np.mean((n_obs >= 3) & (n_obs <= 4)) * 100.0),
            "bin_5_9_pct": float(np.mean((n_obs >= 5) & (n_obs <= 9)) * 100.0),
            "bin_10_plus_pct": float(np.mean(n_obs >= 10) * 100.0),
        }
        for b_label, b_cond in granular_bins:
            cnt = int(np.sum(b_cond(n_obs)))
            row[f"count_bin_{b_label}"] = cnt
            row[f"pct_bin_{b_label}"] = float(cnt / total_b * 100.0)

        hist_rows.append(row)

    df_hist = pd.DataFrame(hist_rows)
    hist_csv_path = results_dir / "step09_nobs_hist.csv"
    df_hist.to_csv(hist_csv_path, index=False)
    print(f"Saved {hist_csv_path}")

    # Plot histogram
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    axes = axes.flatten()

    plot_configs = [
        ("Clean Seeds (Pooled 1-5)", pooled_clean_df["fw_n_obs"].values, "steelblue"),
        ("Mix-0 (All Class H, Attackers)", attacked_dfs["s01_n150_r20_m0_aMIX_pMIX"]["fw_n_obs"].values, "forestgreen"),
        ("Mix-1 (Homogeneous Hardware)", attacked_dfs["s01_n150_r20_m1_aMIX_pMIX"]["fw_n_obs"].values, "darkorange"),
        ("Mix-2 (Heterogeneous H/M/L)", attacked_dfs["s01_n150_r20_m2_aMIX_pMIX"]["fw_n_obs"].values, "crimson"),
    ]

    for idx, (title, data_vals, color) in enumerate(plot_configs):
        ax = axes[idx]
        max_v = min(25, int(np.percentile(data_vals, 99.5)) + 1)
        bins = np.arange(0, max_v + 2) - 0.5
        counts, _, patches = ax.hist(data_vals, bins=bins, color=color, alpha=0.75, edgecolor="black", rwidth=0.85, density=True)
        
        # Overlay annotations
        zero_share = np.mean(data_vals == 0) * 100.0
        le4_share = np.mean(data_vals <= 4) * 100.0
        ge5_share = np.mean(data_vals >= 5) * 100.0
        med = np.median(data_vals)
        mean_v = np.mean(data_vals)

        ax.set_title(f"{title}\n(N={len(data_vals):,} beacons)", fontsize=11, fontweight="bold")
        ax.set_xlabel(r"Observed Forwarding Opportunities $n_j$ ($fw\_n\_obs$ in $W_f=10$s)", fontsize=10)
        ax.set_ylabel("Probability Density", fontsize=10)
        ax.grid(axis="y", linestyle="--", alpha=0.5)
        ax.set_xlim(-0.5, 20.5)

        info_box = (
            f"Mean n_j: {mean_v:.2f}\n"
            f"Median n_j: {med:.0f}\n"
            f"n_j = 0: {zero_share:.1f}%\n"
            f"n_j <= 4: {le4_share:.1f}%\n"
            f"n_j >= 5: {ge5_share:.1f}%"
        )
        ax.text(
            0.95, 0.95, info_box,
            transform=ax.transAxes,
            fontsize=9.5,
            verticalalignment="top",
            horizontalalignment="right",
            bbox=dict(boxstyle="round,pad=0.5", facecolor="white", edgecolor="gray", alpha=0.9)
        )

    plt.suptitle("Step 9: Distribution of Forwarding Opportunities fw_n_obs across Identities (t >= 60 s)", fontsize=13, fontweight="bold")
    plt.tight_layout()
    hist_png_path = results_dir / "step09_nobs_hist.png"
    plt.savefig(hist_png_path, dpi=300)
    plt.close()
    print(f"Saved {hist_png_path}")

    # =========================================================================
    # ITEM 1B: Table of mean BH_score and flag rate by n_j bin & configured p
    # =========================================================================
    print("\n--- Generating Item 1b: BH Score & Flag Rate by n_j Bin & Configured p ---")
    bin_order = ["0", "1-2", "3-4", "5-9", "10+"]
    p_order = [0.0, 0.3, 0.5, 0.7, 1.0]

    bh_by_nobs_rows = []

    mix_map = {
        "s01_n150_r20_m0_aMIX_pMIX": ("Mix-0", attacked_dfs["s01_n150_r20_m0_aMIX_pMIX"]),
        "s01_n150_r20_m1_aMIX_pMIX": ("Mix-1", attacked_dfs["s01_n150_r20_m1_aMIX_pMIX"]),
        "s01_n150_r20_m2_aMIX_pMIX": ("Mix-2", attacked_dfs["s01_n150_r20_m2_aMIX_pMIX"]),
    }

    for run_id, (mix_label, df_att) in mix_map.items():
        df_att["n_bin"] = [assign_nobs_bin(n) for n in df_att["fw_n_obs"]]
        
        # Honest nodes (p = 0.0)
        df_honest = df_att[df_att["is_honest"] == True]
        for b_name in bin_order:
            sub = df_honest[df_honest["n_bin"] == b_name]
            cnt = len(sub)
            mean_bh = float(sub["bh_score"].mean()) if cnt > 0 else 0.0
            med_bh = float(sub["bh_score"].median()) if cnt > 0 else 0.0
            flag_pct = float(sub["flag_bh"].mean() * 100.0) if cnt > 0 else 0.0
            mean_phat = float(sub["fw_phat"].mean()) if cnt > 0 else 0.0
            bh_by_nobs_rows.append({
                "run_id": run_id,
                "mix": mix_label,
                "role": "Honest",
                "configured_p": 0.0,
                "n_bin": b_name,
                "n_beacons": cnt,
                "mean_bh_score": round(mean_bh, 4),
                "median_bh_score": round(med_bh, 4),
                "mean_phat": round(mean_phat, 4),
                "flag_rate_pct": round(flag_pct, 2),
            })

        # Droppers by configured p
        df_droppers = df_att[df_att["y_bh"] == 1]
        for p_val in [0.3, 0.5, 0.7, 1.0]:
            sub_p = df_droppers[np.isclose(df_droppers["p_drop"], p_val, atol=0.05)]
            for b_name in bin_order:
                sub = sub_p[sub_p["n_bin"] == b_name]
                cnt = len(sub)
                mean_bh = float(sub["bh_score"].mean()) if cnt > 0 else 0.0
                med_bh = float(sub["bh_score"].median()) if cnt > 0 else 0.0
                flag_pct = float(sub["flag_bh"].mean() * 100.0) if cnt > 0 else 0.0
                mean_phat = float(sub["fw_phat"].mean()) if cnt > 0 else 0.0
                bh_by_nobs_rows.append({
                    "run_id": run_id,
                    "mix": mix_label,
                    "role": f"Dropper (p={p_val})",
                    "configured_p": p_val,
                    "n_bin": b_name,
                    "n_beacons": cnt,
                    "mean_bh_score": round(mean_bh, 4),
                    "median_bh_score": round(med_bh, 4),
                    "mean_phat": round(mean_phat, 4),
                    "flag_rate_pct": round(flag_pct, 2),
                })

    df_bh_by_nobs = pd.DataFrame(bh_by_nobs_rows)
    bh_nobs_csv_path = results_dir / "step09_bh_by_nobs.csv"
    df_bh_by_nobs.to_csv(bh_nobs_csv_path, index=False)
    print(f"Saved {bh_nobs_csv_path}")

    # =========================================================================
    # ITEM 1C: Clean seeds per-identity analysis
    # =========================================================================
    print("\n--- Generating Item 1c: Per-Identity Honest Flag Distribution (5 Clean Seeds) ---")
    clean_identity_stats = {}
    pooled_identities_ever_flagged = 0
    pooled_total_identities = 0
    pooled_identity_flag_shares = []

    for r_id in clean_run_ids:
        df_c = clean_dfs[r_id]
        # Group by identity_id
        grouped = df_c.groupby("identity_id")
        total_identities = len(grouped)
        ever_flagged_count = 0
        id_flag_shares = []

        for identity, grp in grouped:
            ever_flag = (grp["flag_bh"] == 1).any()
            if ever_flag:
                ever_flagged_count += 1
            share = grp["flag_bh"].mean()
            id_flag_shares.append(share)

        share_ever_pct = float(ever_flagged_count / total_identities * 100.0)
        shares_arr = np.array(id_flag_shares) * 100.0  # as percentage

        clean_identity_stats[r_id] = {
            "total_identities": total_identities,
            "identities_ever_flagged": ever_flagged_count,
            "share_identities_ever_flagged_pct": round(share_ever_pct, 2),
            "beacon_flag_share_median_pct": round(float(np.median(shares_arr)), 2),
            "beacon_flag_share_p90_pct": round(float(np.percentile(shares_arr, 90)), 2),
            "beacon_flag_share_mean_pct": round(float(np.mean(shares_arr)), 2),
            "beacon_flag_share_max_pct": round(float(np.max(shares_arr)), 2),
        }

        pooled_total_identities += total_identities
        pooled_identities_ever_flagged += ever_flagged_count
        pooled_identity_flag_shares.extend(shares_arr)

    pooled_arr = np.array(pooled_identity_flag_shares)
    clean_identity_stats["pooled_5_seeds"] = {
        "total_identities": pooled_total_identities,
        "identities_ever_flagged": pooled_identities_ever_flagged,
        "share_identities_ever_flagged_pct": round(float(pooled_identities_ever_flagged / pooled_total_identities * 100.0), 2),
        "beacon_flag_share_median_pct": round(float(np.median(pooled_arr)), 2),
        "beacon_flag_share_p90_pct": round(float(np.percentile(pooled_arr, 90)), 2),
        "beacon_flag_share_mean_pct": round(float(np.mean(pooled_arr)), 2),
        "beacon_flag_share_max_pct": round(float(np.max(pooled_arr)), 2),
    }

    print("Clean 5-Seed Identity Stats:")
    for k, v in clean_identity_stats.items():
        print(f"  {k}: {v}")

    # =========================================================================
    # ITEM 1D: ROC-AUC with fw_n_obs >= 5, and Per-Identity AUC
    # =========================================================================
    print("\n--- Generating Item 1d: ROC-AUC (n_obs >= 5) & Per-Identity ROC-AUC ---")
    roc_metrics = {}

    for run_id, (mix_label, df_att) in mix_map.items():
        # 1. Overall beacon-level ROC-AUC
        y_true_all = df_att["y_bh"].values
        y_scores_all = df_att["bh_score"].values
        auc_all = float(roc_auc_score(y_true_all, y_scores_all)) if len(np.unique(y_true_all)) > 1 else None

        # 2. Restricted to fw_n_obs >= 5
        df_ge5 = df_att[df_att["fw_n_obs"] >= 5]
        y_true_ge5 = df_ge5["y_bh"].values
        y_scores_ge5 = df_ge5["bh_score"].values
        auc_ge5 = float(roc_auc_score(y_true_ge5, y_scores_ge5)) if len(np.unique(y_true_ge5)) > 1 else None

        # 3. Per-identity ROC-AUC (mean bh_score per identity predicting identity's y_bh)
        id_grp = df_att.groupby("identity_id")
        id_y_true = []
        id_mean_scores = []
        id_mean_ge5_scores = []
        id_y_true_ge5 = []

        for identity, grp in id_grp:
            y_val = grp["y_bh"].iloc[0]
            mean_s = grp["bh_score"].mean()
            id_y_true.append(y_val)
            id_mean_scores.append(mean_s)

            # Also check if identity has beacons with n_obs >= 5
            grp_ge5 = grp[grp["fw_n_obs"] >= 5]
            if len(grp_ge5) > 0:
                id_y_true_ge5.append(y_val)
                id_mean_ge5_scores.append(grp_ge5["bh_score"].mean())

        auc_per_id = float(roc_auc_score(id_y_true, id_mean_scores)) if len(np.unique(id_y_true)) > 1 else None
        auc_per_id_ge5 = float(roc_auc_score(id_y_true_ge5, id_mean_ge5_scores)) if len(np.unique(id_y_true_ge5)) > 1 else None

        roc_metrics[run_id] = {
            "mix": mix_label,
            "roc_auc_all_beacons": round(auc_all, 4) if auc_all is not None else None,
            "n_beacons_ge5": len(df_ge5),
            "roc_auc_nobs_ge_5": round(auc_ge5, 4) if auc_ge5 is not None else None,
            "total_identities": len(id_y_true),
            "roc_auc_per_identity_all": round(auc_per_id, 4) if auc_per_id is not None else None,
            "identities_with_ge5": len(id_y_true_ge5),
            "roc_auc_per_identity_ge5": round(auc_per_id_ge5, 4) if auc_per_id_ge5 is not None else None,
        }
        print(f"ROC Metrics for {mix_label} ({run_id}):")
        print(f"  All Beacons AUC: {auc_all:.4f}")
        print(f"  Beacons (n_obs >= 5) AUC: {auc_ge5:.4f} (N={len(df_ge5)})")
        print(f"  Per-Identity (All) AUC: {auc_per_id:.4f} (N={len(id_y_true)} ids)")
        print(f"  Per-Identity (ge5) AUC: {auc_per_id_ge5:.4f} (N={len(id_y_true_ge5)} ids)")

    # =========================================================================
    # UPDATE step09_evaluation.json & step09_evaluation.csv
    # =========================================================================
    print("\n--- Updating results/step09_evaluation.json and .csv ---")
    eval_json_path = results_dir / "step09_evaluation.json"
    eval_csv_path = results_dir / "step09_evaluation.csv"

    existing_json = {}
    if eval_json_path.exists():
        with open(eval_json_path, "r", encoding="utf-8") as f:
            existing_json = json.load(f)

    # Attach item 1c and item 1d metrics to existing_json
    existing_json["clean_identity_exposure_metrics"] = clean_identity_stats
    for r_id in attacked_run_ids:
        if r_id in existing_json:
            existing_json[r_id]["roc_auc_extended"] = roc_metrics[r_id]

    with open(eval_json_path, "w", encoding="utf-8") as f:
        json.dump(existing_json, f, indent=2)
    print(f"Updated {eval_json_path}")

    # Build comprehensive summary CSV
    summary_csv_rows = []
    for r_id in clean_run_ids:
        r_entry = existing_json.get(r_id, {})
        hm = r_entry.get("honest_metrics", {})
        id_st = clean_identity_stats.get(r_id, {})
        summary_csv_rows.append({
            "run_id": r_id,
            "type": "clean",
            "honest_phat_mean": f"{hm.get('phat_mean', 0.0):.4f}",
            "honest_phat_p90": f"{hm.get('phat_p90', 0.0):.4f}",
            "honest_phat_p95": f"{hm.get('phat_p95', 0.0):.4f}",
            "honest_false_flag_pct": f"{hm.get('false_flag_rate_pct', 0.0):.2f}%",
            "honest_identities_ever_flagged_pct": f"{id_st.get('share_identities_ever_flagged_pct', 0.0):.2f}%",
            "honest_id_beacon_flag_share_median_pct": f"{id_st.get('beacon_flag_share_median_pct', 0.0):.2f}%",
            "honest_id_beacon_flag_share_p90_pct": f"{id_st.get('beacon_flag_share_p90_pct', 0.0):.2f}%",
            "bh_detection_pct": "N/A",
            "p1_detection_pct": "N/A",
            "roc_auc_all": "N/A",
            "roc_auc_nobs_ge_5": "N/A",
            "roc_auc_per_identity": "N/A",
        })

    for r_id in attacked_run_ids:
        r_entry = existing_json.get(r_id, {})
        hm = r_entry.get("honest_metrics", {})
        dp = r_entry.get("dropper_by_p", {})
        rm = roc_metrics.get(r_id, {})
        summary_csv_rows.append({
            "run_id": r_id,
            "type": "attacked",
            "honest_phat_mean": f"{hm.get('phat_mean', 0.0):.4f}",
            "honest_phat_p90": f"{hm.get('phat_p90', 0.0):.4f}",
            "honest_phat_p95": f"{hm.get('phat_p95', 0.0):.4f}",
            "honest_false_flag_pct": f"{hm.get('false_flag_rate_pct', 0.0):.2f}%",
            "honest_identities_ever_flagged_pct": "N/A",
            "honest_id_beacon_flag_share_median_pct": "N/A",
            "honest_id_beacon_flag_share_p90_pct": "N/A",
            "bh_detection_pct": f"{r_entry.get('bh_detection_rate_pct', 0.0):.2f}%",
            "p1_detection_pct": f"{dp.get('p_1.0', {}).get('detection_rate_pct', 0.0):.2f}%",
            "roc_auc_all": f"{rm.get('roc_auc_all_beacons', 0.0):.4f}",
            "roc_auc_nobs_ge_5": f"{rm.get('roc_auc_nobs_ge_5', 0.0):.4f}",
            "roc_auc_per_identity": f"{rm.get('roc_auc_per_identity_all', 0.0):.4f}",
        })

    df_summary = pd.DataFrame(summary_csv_rows)
    df_summary.to_csv(eval_csv_path, index=False)
    print(f"Updated {eval_csv_path}")
    print("\nEvaluation Summary Table:")
    print(df_summary.to_string(index=False))


if __name__ == "__main__":
    main()
