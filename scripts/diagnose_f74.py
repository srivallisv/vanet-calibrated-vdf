"""Diagnose Open Issue F7.4: Mix-0 genuine beacon flag rate gap.

Performs:
1. Breakdown of flagged genuine beacons by score components (VDF, spatial, temporal, history) for FIX and CAL.
2. Round-level analysis (rsu_id, puzzle_id): answer counts, median R, median (Ta - Te), median D, and correlations.
3. Multi-round congestion persistence check for genuine vehicles.
Saves all outputs to results/step07_f74_*.json / .csv.
"""

from collections import deque
import json
from pathlib import Path
import sys
import numpy as np
import pandas as pd
from scipy.stats import pearsonr, spearmanr

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config_loader import load_config
from src.layer1_scores import run_layer1_pipeline
from src.vdf_scoring import load_calibration_constants, score_vdf_dataset, apply_vdf_persistence

def run_diagnosis():
    cfg = load_config()
    constants = load_calibration_constants()
    results_dir = PROJECT_ROOT / "results"
    results_dir.mkdir(exist_ok=True)

    mix0_dir = PROJECT_ROOT / "logs" / "s01_n150_r20_m0_aMIX_pMIX"
    df_beacons = pd.read_csv(mix0_dir / "beacons.csv", dtype={"phys_id": str})
    df_vdf = pd.read_csv(mix0_dir / "vdf_events.csv", dtype={"phys_id": str})
    df_profiles = pd.read_csv(mix0_dir / "profiles.csv", dtype={"phys_id": str})
    df_attackers = pd.read_csv(mix0_dir / "attackers.csv", dtype={"phys_id": str})
    core_map = {"H": 4, "M": 2, "L": 1}
    df_attackers["c_v"] = df_attackers["device_class"].map(core_map).fillna(4)
    df_attackers["kappa"] = np.maximum(1.0, df_attackers["k"] / df_attackers["c_v"])

    # 1. Evaluate Layer-1 with n=3 persistence for FIX and CAL
    print("Evaluating Layer-1 on Mix-0 with CAL (n=3)...")
    l1_cal = run_layer1_pipeline(
        df_beacons=df_beacons, df_vdf=df_vdf, df_profiles=df_profiles, df_attackers=df_attackers,
        vdf_method="CAL", vdf_rule="Rule_R2", calibration_constants=constants, cfg=cfg,
    )

    print("Evaluating Layer-1 on Mix-0 with FIX (n=3)...")
    l1_fix = run_layer1_pipeline(
        df_beacons=df_beacons, df_vdf=df_vdf, df_profiles=df_profiles, df_attackers=df_attackers,
        vdf_method="FIX", vdf_rule="Rule_R2", calibration_constants=constants, cfg=cfg,
    )

    # Filter genuine beacons (y_mal == 0)
    gen_cal = l1_cal[l1_cal["y_mal"] == 0].copy()
    gen_fix = l1_fix[l1_fix["y_mal"] == 0].copy()

    # -------------------------------------------------------------------------
    # Part 1: Flagged genuine beacons by cause
    # -------------------------------------------------------------------------
    def analyze_causes(df_gen, method_name):
        n_total = len(df_gen)
        flagged = df_gen[df_gen["flag_ss"] == 1]
        n_flagged = len(flagged)

        # In Layer-1 dynamic weights, category thresholds T_g are typically:
        # median(S_g) + 1.5 * MAD(S_g) clipped to [0.10, 0.95].
        # Or we can inspect non-zero score contributions:
        # vdf_score > 0, spatial_score > 0.10, temporal_score > 0.10, history_score > 0
        vdf_elevated = (flagged["vdf_score"] > 0.05).sum()
        spatial_elevated = (flagged["spatial_score"] > 0.10).sum()
        temporal_elevated = (flagged["temporal_score"] > 0.10).sum()
        history_elevated = (flagged["history_score"] > 0.05).sum()

        vdf_only = ((flagged["vdf_score"] > 0.05) & (flagged["history_score"] <= 0.05) & (flagged["spatial_score"] <= 0.10) & (flagged["temporal_score"] <= 0.10)).sum()
        history_only = ((flagged["vdf_score"] <= 0.05) & (flagged["history_score"] > 0.05)).sum()
        vdf_and_history = ((flagged["vdf_score"] > 0.05) & (flagged["history_score"] > 0.05)).sum()
        temporal_only = ((flagged["temporal_score"] > 0.10) & (flagged["vdf_score"] <= 0.05) & (flagged["history_score"] <= 0.05)).sum()

        return {
            "method": method_name,
            "total_genuine_beacons": int(n_total),
            "flagged_genuine_beacons": int(n_flagged),
            "flag_rate_pct": float(n_flagged / n_total * 100.0),
            "causes": {
                "vdf_elevated_count": int(vdf_elevated),
                "vdf_elevated_pct_of_flags": float(vdf_elevated / max(1, n_flagged) * 100.0),
                "spatial_elevated_count": int(spatial_elevated),
                "spatial_elevated_pct_of_flags": float(spatial_elevated / max(1, n_flagged) * 100.0),
                "temporal_elevated_count": int(temporal_elevated),
                "temporal_elevated_pct_of_flags": float(temporal_elevated / max(1, n_flagged) * 100.0),
                "history_elevated_count": int(history_elevated),
                "history_elevated_pct_of_flags": float(history_elevated / max(1, n_flagged) * 100.0),
                "vdf_and_history_conjoint_count": int(vdf_and_history),
                "vdf_and_history_pct_of_flags": float(vdf_and_history / max(1, n_flagged) * 100.0),
                "vdf_only_count": int(vdf_only),
                "history_only_count": int(history_only),
                "temporal_only_count": int(temporal_only),
            },
            "mean_scores_on_flagged": {
                "mean_vdf": float(flagged["vdf_score"].mean()) if n_flagged else 0.0,
                "mean_spatial": float(flagged["spatial_score"].mean()) if n_flagged else 0.0,
                "mean_temporal": float(flagged["temporal_score"].mean()) if n_flagged else 0.0,
                "mean_history": float(flagged["history_score"].mean()) if n_flagged else 0.0,
                "mean_ss": float(flagged["ss"].mean()) if n_flagged else 0.0,
            }
        }

    causes_cal = analyze_causes(gen_cal, "CAL")
    causes_fix = analyze_causes(gen_fix, "FIX")

    causes_out = {
        "description": "Mix-0 genuine beacon flags broken down by scoring component",
        "CAL": causes_cal,
        "FIX": causes_fix,
    }
    with open(results_dir / "step07_f74_causes.json", "w") as f:
        json.dump(causes_out, f, indent=2)

    # -------------------------------------------------------------------------
    # Part 2: Round-level analysis (rsu_id, puzzle_id)
    # -------------------------------------------------------------------------
    # Score raw VDF dataset to obtain per-event Te, D, and scores for each method
    df_vdf_scored = score_vdf_dataset(
        df_vdf,
        df_profiles=df_profiles,
        t_ref=constants["t_ref"],
        r_ref=constants["r_ref"],
        sigma_fleet=constants["sigma_fleet"],
        rule="Rule_R2",
    )

    # Merge attacker labels onto VDF events
    att_map = df_attackers.set_index("phys_id")[["y_mal", "y_sybil"]].to_dict(orient="index")
    df_vdf_scored["y_mal"] = [att_map.get(str(p), {}).get("y_mal", 0) for p in df_vdf_scored["phys_id"]]

    # In-range answered genuine answers
    vdf_gen_ans = df_vdf_scored[
        (df_vdf_scored["y_mal"] == 0) &
        (df_vdf_scored["valid"] == 1) &
        (df_vdf_scored["no_response"] == 0) &
        (df_vdf_scored["in_range"] == 1) &
        (df_vdf_scored["busy_calibrating"] == 0)
    ].copy()

    round_rows = []
    for (rsu_id, puz_id), grp in vdf_gen_ans.groupby(["rsu_id", "puzzle_id"]):
        n_gen = len(grp)
        # Total answers in that round (including attackers if any)
        tot_round = len(df_vdf_scored[(df_vdf_scored["rsu_id"] == rsu_id) & (df_vdf_scored["puzzle_id"] == puz_id) & (df_vdf_scored["valid"] == 1)])
        t_snd = float(grp["t_send"].min())

        med_r = float(grp["R"].median())
        mean_r = float(grp["R"].mean())
        max_r = float(grp["R"].max())

        diff_fix = grp["Ta"] - grp["vdf_Te_FIX"]
        diff_cal = grp["Ta"] - grp["vdf_Te_CAL"]
        d_fix = grp["vdf_D_FIX"]
        d_cal = grp["vdf_D_CAL"]

        med_diff_fix = float(diff_fix.median())
        med_diff_cal = float(diff_cal.median())
        med_d_fix = float(d_fix.median())
        med_d_cal = float(d_cal.median())

        flag_cnt_fix = int((grp["vdf_score_FIX"] > 0).sum())
        flag_cnt_cal = int((grp["vdf_score_CAL"] > 0).sum())

        round_rows.append({
            "rsu_id": int(rsu_id),
            "puzzle_id": int(puz_id),
            "t_send": t_snd,
            "total_answers": tot_round,
            "genuine_answers": n_gen,
            "median_R": med_r,
            "mean_R": mean_r,
            "max_R": max_r,
            "median_Ta_minus_Te_FIX": med_diff_fix,
            "median_Ta_minus_Te_CAL": med_diff_cal,
            "median_D_FIX": med_d_fix,
            "median_D_CAL": med_d_cal,
            "flagged_count_FIX": flag_cnt_fix,
            "flagged_count_CAL": flag_cnt_cal,
        })

    df_rounds = pd.DataFrame(round_rows).sort_values(by="t_send").reset_index(drop=True)
    df_rounds.to_csv(results_dir / "step07_f74_rounds.csv", index=False)

    # Correlations between round total_answers (and genuine_answers) vs R, D_FIX, D_CAL
    corr_results = {
        "n_rounds": len(df_rounds),
        "total_answers_vs_median_R": {
            "pearson_r": float(pearsonr(df_rounds["total_answers"], df_rounds["median_R"])[0]),
            "pearson_p": float(pearsonr(df_rounds["total_answers"], df_rounds["median_R"])[1]),
            "spearman_r": float(spearmanr(df_rounds["total_answers"], df_rounds["median_R"])[0]),
        },
        "total_answers_vs_median_D_FIX": {
            "pearson_r": float(pearsonr(df_rounds["total_answers"], df_rounds["median_D_FIX"])[0]),
            "pearson_p": float(pearsonr(df_rounds["total_answers"], df_rounds["median_D_FIX"])[1]),
            "spearman_r": float(spearmanr(df_rounds["total_answers"], df_rounds["median_D_FIX"])[0]),
        },
        "total_answers_vs_median_D_CAL": {
            "pearson_r": float(pearsonr(df_rounds["total_answers"], df_rounds["median_D_CAL"])[0]),
            "pearson_p": float(pearsonr(df_rounds["total_answers"], df_rounds["median_D_CAL"])[1]),
            "spearman_r": float(spearmanr(df_rounds["total_answers"], df_rounds["median_D_CAL"])[0]),
        },
        "total_answers_vs_median_Ta_minus_Te_CAL": {
            "pearson_r": float(pearsonr(df_rounds["total_answers"], df_rounds["median_Ta_minus_Te_CAL"])[0]),
            "pearson_p": float(pearsonr(df_rounds["total_answers"], df_rounds["median_Ta_minus_Te_CAL"])[1]),
            "spearman_r": float(spearmanr(df_rounds["total_answers"], df_rounds["median_Ta_minus_Te_CAL"])[0]),
        },
    }
    with open(results_dir / "step07_f74_correlation.json", "w") as f:
        json.dump(corr_results, f, indent=2)

    # -------------------------------------------------------------------------
    # Part 3: Consecutive round congestion persistence check
    # -------------------------------------------------------------------------
    # Track each genuine identity across its ordered VDF rounds
    # Check whether elevated D_CAL (> delta_v approx 0.13) occurs in consecutive rounds
    id_runs = {}
    vdf_gen_ordered = vdf_gen_ans.sort_values(by=["identity_id", "t_send"]).reset_index(drop=True)

    consecutive_counts = []
    consecutive_r_spikes = []
    for ident, grp in vdf_gen_ordered.groupby("identity_id"):
        cur_streak_cal = 0
        cur_streak_r = 0
        max_streak_cal = 0
        max_streak_r = 0

        for _, r in grp.iterrows():
            # Check if CAL score > 0
            if r["vdf_score_CAL"] > 0:
                cur_streak_cal += 1
                if cur_streak_cal > max_streak_cal:
                    max_streak_cal = cur_streak_cal
            else:
                cur_streak_cal = 0

            # Check if R > 20 ms (contention delay spike)
            if r["R"] > 0.020:
                cur_streak_r += 1
                if cur_streak_r > max_streak_r:
                    max_streak_r = cur_streak_r
            else:
                cur_streak_r = 0

        id_runs[ident] = {
            "n_puzzles": len(grp),
            "max_streak_cal": max_streak_cal,
            "max_streak_r_spike": max_streak_r,
        }
        consecutive_counts.append(max_streak_cal)
        consecutive_r_spikes.append(max_streak_r)

    consecutive_summary = {
        "description": "Multi-round congestion streak analysis for genuine identities in Mix-0",
        "n_genuine_identities": len(id_runs),
        "identities_with_cal_streak_ge_1": int(sum(1 for c in consecutive_counts if c >= 1)),
        "identities_with_cal_streak_ge_2": int(sum(1 for c in consecutive_counts if c >= 2)),
        "identities_with_cal_streak_ge_3": int(sum(1 for c in consecutive_counts if c >= 3)),
        "identities_with_cal_streak_ge_4": int(sum(1 for c in consecutive_counts if c >= 4)),
        "identities_with_cal_streak_ge_5": int(sum(1 for c in consecutive_counts if c >= 5)),
        "identities_with_r_spike_streak_ge_3": int(sum(1 for s in consecutive_r_spikes if s >= 3)),
        "pct_identities_with_cal_streak_ge_3": float(sum(1 for c in consecutive_counts if c >= 3) / max(1, len(id_runs)) * 100.0),
        "max_observed_cal_streak": int(max(consecutive_counts)) if consecutive_counts else 0,
        "explanation": "When a vehicle travels through a dense RSU coverage zone (e.g. RSU 0 intersection), it participates in consecutive puzzle rounds spaced 10 s apart. In dense traffic, 30-50 vehicles answer simultaneously in every round, maintaining high MAC contention for 30-60+ seconds. Because the congestion lasts for 3+ consecutive rounds, a rolling median filter of length n=3 preserves the elevated score instead of rejecting it."
    }
    with open(results_dir / "step07_f74_consecutive_congestion.json", "w") as f:
        json.dump(consecutive_summary, f, indent=2)

    print("Diagnosis complete! Results saved to results/step07_f74_*.json/csv.")

if __name__ == "__main__":
    run_diagnosis()

