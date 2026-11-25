"""Step 9 Forwarding Window (W_f) Sensitivity Analysis.

Evaluates W_f in [10 s, 20 s, 30 s] without modifying config.yaml defaults.
Recomputes features across:
- 5 clean seeds (s01 - s05)
- Attacked runs (Mix-0, Mix-1, Mix-2)

Computes for each W_f:
1. 5 clean seeds: honest beacon flag rate, share of honest identities ever flagged,
   median and p90 per-identity flag share.
2. Mix-0/1/2: flag rate by configured p (0.3, 0.5, 0.7, 1.0), honest flag rate,
   ROC-AUC (all rows, rows with n_j >= 5, per identity).
3. Median n_j and share of rows with n_j = 0.
4. Detection delay for p = 1 vehicles: time from first forwarding opportunity
   to first flag (median, p90).

Outputs:
- results/step09_wf_sensitivity.csv
- results/step09_wf_sensitivity.json
"""

import copy
import json
from pathlib import Path
import sys
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
from src.config_loader import load_config
from src.vdf_scoring import load_calibration_constants
from src.black_hole_monitor import compute_black_hole_features, build_calibrated_frexp_evaluator


def parse_attackers(att_file: Path) -> dict:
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


def compute_detection_delay_p1(df_feat: pd.DataFrame, df_hops: pd.DataFrame, att_file: Path):
    """Compute detection delay for p=1 vehicles.

    Detection delay = time from first non-dest forwarding opportunity to first flag.
    Returns:
      phys_median, phys_p90, phys_n_flagged, phys_n_total
      id_median, id_p90, id_n_flagged, id_n_total
    """
    if not att_file.exists():
        return None
    att_df = pd.read_csv(att_file)
    p1 = att_df[att_df["p"] == 1.0]
    if len(p1) == 0:
        return None

    id_to_phys = {}
    phys_to_ids = {}
    for _, r in p1.iterrows():
        p_id = str(r["phys_id"])
        phys_to_ids[p_id] = []
        for i in str(r["identity_ids"]).split(";"):
            i_clean = i.strip()
            if i_clean:
                id_to_phys[i_clean] = p_id
                phys_to_ids[p_id].append(i_clean)

    hops_clean = df_hops[df_hops["is_dest"] == 0].copy()
    hops_p1 = hops_clean[hops_clean["next_hop_identity"].astype(str).isin(id_to_phys.keys())]

    if len(hops_p1) == 0:
        return None

    # First opp per identity
    first_opp_id = hops_p1.groupby("next_hop_identity")["t_send"].min().to_dict()

    # First opp per physical vehicle
    hops_p1["phys"] = hops_p1["next_hop_identity"].astype(str).map(id_to_phys)
    first_opp_phys = hops_p1.groupby("phys")["t_send"].min().to_dict()

    t_col = "pos_time" if "pos_time" in df_feat.columns else "t"

    # Identity level
    delays_id = []
    for ident, t_opp in first_opp_id.items():
        sub = df_feat[(df_feat["identity_id"].astype(str) == str(ident)) & (df_feat[t_col] >= t_opp)]
        flags = sub[sub["flag_bh"] == 1]
        if len(flags) > 0:
            t_flag = flags[t_col].iloc[0]
            delays_id.append(t_flag - t_opp)

    # Physical vehicle level
    delays_phys = []
    for phys, t_opp in first_opp_phys.items():
        idents = phys_to_ids.get(phys, [])
        sub = df_feat[(df_feat["identity_id"].astype(str).isin(idents)) & (df_feat[t_col] >= t_opp)]
        flags = sub[sub["flag_bh"] == 1]
        if len(flags) > 0:
            t_flag = flags[t_col].iloc[0]
            delays_phys.append(t_flag - t_opp)

    return {
        "phys_delays": delays_phys,
        "phys_median": float(np.median(delays_phys)) if len(delays_phys) > 0 else None,
        "phys_p90": float(np.percentile(delays_phys, 90)) if len(delays_phys) > 0 else None,
        "phys_n_flagged": len(delays_phys),
        "phys_n_opp": len(first_opp_phys),
        "phys_n_total": len(p1),
        "id_delays": delays_id,
        "id_median": float(np.median(delays_id)) if len(delays_id) > 0 else None,
        "id_p90": float(np.percentile(delays_id, 90)) if len(delays_id) > 0 else None,
        "id_n_flagged": len(delays_id),
        "id_n_opp": len(first_opp_id),
        "id_n_total": len(id_to_phys),
    }


def main():
    cfg = load_config()
    constants = load_calibration_constants()
    frexp_evaluator = build_calibrated_frexp_evaluator(constants)

    clean_run_ids = [f"s{s:02d}_n150_r00_m0_aS0_p000" for s in range(1, 6)]
    attacked_runs = [
        ("s01_n150_r20_m0_aMIX_pMIX", "Mix-0"),
        ("s01_n150_r20_m1_aMIX_pMIX", "Mix-1"),
        ("s01_n150_r20_m2_aMIX_pMIX", "Mix-2"),
    ]

    wf_values = [10.0, 20.0, 30.0]

    # Pre-load logs to memory to avoid repeated disk reads
    print("Loading beacons, hops, and attackers for all runs...")
    data_cache = {}
    for r_id in clean_run_ids:
        r_dir = PROJECT_ROOT / "logs" / r_id
        data_cache[r_id] = {
            "beacons": pd.read_csv(r_dir / "beacons.csv"),
            "hops": pd.read_csv(r_dir / "hops.csv"),
            "att_file": r_dir / "attackers.csv",
            "att_map": parse_attackers(r_dir / "attackers.csv"),
            "type": "clean",
            "mix": "Mix-0",
        }

    for r_id, mix_name in attacked_runs:
        r_dir = PROJECT_ROOT / "logs" / r_id
        data_cache[r_id] = {
            "beacons": pd.read_csv(r_dir / "beacons.csv"),
            "hops": pd.read_csv(r_dir / "hops.csv"),
            "att_file": r_dir / "attackers.csv",
            "att_map": parse_attackers(r_dir / "attackers.csv"),
            "type": "attacked",
            "mix": mix_name,
        }
    print("Data loaded successfully.")

    all_sensitivity_results = {}
    summary_rows = []

    for wf in wf_values:
        print(f"\n=======================================================")
        print(f"EVALUATING W_f = {wf:.0f} s")
        print(f"=======================================================")
        cfg_wf = copy.deepcopy(cfg)
        cfg_wf["black_hole"]["forwarding_window_W_f"] = wf

        wf_results = {"clean_runs": {}, "clean_pooled": {}, "attacked_runs": {}}

        # 1. Clean runs
        pooled_clean_beacons = []
        pooled_clean_identities = 0
        pooled_clean_ever_flagged = 0
        pooled_id_shares = []

        for r_id in clean_run_ids:
            cached = data_cache[r_id]
            df_feat = compute_black_hole_features(
                cached["beacons"], cached["hops"], cfg=cfg_wf, frexp_evaluator=frexp_evaluator
            )
            t_col = "pos_time" if "pos_time" in df_feat.columns else "t"
            df_eval = df_feat[df_feat[t_col] >= 60.0].copy()

            # Per identity metrics
            grouped = df_eval.groupby("identity_id")
            total_ids = len(grouped)
            ever_flagged = 0
            id_shares = []
            for _, grp in grouped:
                fl = (grp["flag_bh"] == 1).any()
                if fl:
                    ever_flagged += 1
                id_shares.append(grp["flag_bh"].mean() * 100.0)

            shares_arr = np.array(id_shares)
            n_obs = df_eval["fw_n_obs"].values
            h_flag_rate = float(df_eval["flag_bh"].mean() * 100.0)
            share_ever = float(ever_flagged / total_ids * 100.0)

            run_clean_res = {
                "run_id": r_id,
                "n_beacons": len(df_eval),
                "honest_beacon_flag_rate_pct": round(h_flag_rate, 2),
                "total_identities": total_ids,
                "identities_ever_flagged": ever_flagged,
                "share_identities_ever_flagged_pct": round(share_ever, 2),
                "id_flag_share_median_pct": round(float(np.median(shares_arr)), 2),
                "id_flag_share_p90_pct": round(float(np.percentile(shares_arr, 90)), 2),
                "id_flag_share_mean_pct": round(float(np.mean(shares_arr)), 2),
                "median_n_obs": float(np.median(n_obs)),
                "mean_n_obs": round(float(np.mean(n_obs)), 2),
                "share_n_obs_0_pct": round(float(np.mean(n_obs == 0) * 100.0), 2),
            }
            wf_results["clean_runs"][r_id] = run_clean_res

            pooled_clean_beacons.append(df_eval)
            pooled_clean_identities += total_ids
            pooled_clean_ever_flagged += ever_flagged
            pooled_id_shares.extend(id_shares)

        # Pooled clean summary
        df_pooled_c = pd.concat(pooled_clean_beacons, ignore_index=True)
        pooled_shares_arr = np.array(pooled_id_shares)
        pooled_n_obs = df_pooled_c["fw_n_obs"].values
        pooled_clean_res = {
            "n_beacons": len(df_pooled_c),
            "honest_beacon_flag_rate_pct": round(float(df_pooled_c["flag_bh"].mean() * 100.0), 2),
            "total_identities": pooled_clean_identities,
            "identities_ever_flagged": pooled_clean_ever_flagged,
            "share_identities_ever_flagged_pct": round(float(pooled_clean_ever_flagged / pooled_clean_identities * 100.0), 2),
            "id_flag_share_median_pct": round(float(np.median(pooled_shares_arr)), 2),
            "id_flag_share_p90_pct": round(float(np.percentile(pooled_shares_arr, 90)), 2),
            "id_flag_share_mean_pct": round(float(np.mean(pooled_shares_arr)), 2),
            "median_n_obs": float(np.median(pooled_n_obs)),
            "mean_n_obs": round(float(np.mean(pooled_n_obs)), 2),
            "share_n_obs_0_pct": round(float(np.mean(pooled_n_obs == 0) * 100.0), 2),
        }
        wf_results["clean_pooled"] = pooled_clean_res

        summary_rows.append({
            "wf_s": int(wf),
            "run_id": "clean_pooled_seeds1_5",
            "mix": "Mix-0",
            "type": "clean_pooled",
            "honest_beacon_flag_pct": pooled_clean_res["honest_beacon_flag_rate_pct"],
            "share_identities_ever_flagged_pct": pooled_clean_res["share_identities_ever_flagged_pct"],
            "id_flag_share_median_pct": pooled_clean_res["id_flag_share_median_pct"],
            "id_flag_share_p90_pct": pooled_clean_res["id_flag_share_p90_pct"],
            "flag_p03_pct": "N/A",
            "flag_p05_pct": "N/A",
            "flag_p07_pct": "N/A",
            "flag_p10_pct": "N/A",
            "roc_auc_all": "N/A",
            "roc_auc_nobs_ge_5": "N/A",
            "roc_auc_per_identity": "N/A",
            "median_n_obs": pooled_clean_res["median_n_obs"],
            "share_n_obs_0_pct": pooled_clean_res["share_n_obs_0_pct"],
            "p1_phys_delay_median_s": "N/A",
            "p1_phys_delay_p90_s": "N/A",
            "p1_id_delay_median_s": "N/A",
            "p1_id_delay_p90_s": "N/A",
        })

        # 2. Attacked runs
        for r_id, mix_name in attacked_runs:
            cached = data_cache[r_id]
            df_feat = compute_black_hole_features(
                cached["beacons"], cached["hops"], cfg=cfg_wf, frexp_evaluator=frexp_evaluator
            )
            t_col = "pos_time" if "pos_time" in df_feat.columns else "t"
            df_eval = df_feat[df_feat[t_col] >= 60.0].copy()

            att_map = cached["att_map"]
            df_eval["is_honest"] = [att_map.get(str(i), {}).get("is_honest", True) for i in df_eval["identity_id"]]
            df_eval["y_bh"] = [att_map.get(str(i), {}).get("y_bh", 0) for i in df_eval["identity_id"]]
            df_eval["p_drop"] = [att_map.get(str(i), {}).get("p", 0.0) for i in df_eval["identity_id"]]

            n_obs = df_eval["fw_n_obs"].values
            med_n_obs = float(np.median(n_obs))
            share_n_0 = float(np.mean(n_obs == 0) * 100.0)

            # Honest flag rate
            df_honest = df_eval[df_eval["is_honest"] == True]
            h_flag_rate = float(df_honest["flag_bh"].mean() * 100.0) if len(df_honest) > 0 else 0.0

            # Flag rate by configured p
            df_bh = df_eval[df_eval["y_bh"] == 1]
            p_flags = {}
            for p_val in [0.3, 0.5, 0.7, 1.0]:
                sub_p = df_bh[np.isclose(df_bh["p_drop"], p_val, atol=0.05)]
                fl_rate = float(sub_p["flag_bh"].mean() * 100.0) if len(sub_p) > 0 else 0.0
                p_flags[f"p_{p_val:.1f}"] = round(fl_rate, 2)

            # ROC-AUC metrics
            y_all = df_eval["y_bh"].values
            scores_all = df_eval["bh_score"].values
            auc_all = float(roc_auc_score(y_all, scores_all)) if len(np.unique(y_all)) > 1 else None

            df_ge5 = df_eval[df_eval["fw_n_obs"] >= 5]
            y_ge5 = df_ge5["y_bh"].values
            scores_ge5 = df_ge5["bh_score"].values
            auc_ge5 = float(roc_auc_score(y_ge5, scores_ge5)) if len(np.unique(y_ge5)) > 1 else None

            # Per-identity ROC-AUC
            id_grp = df_eval.groupby("identity_id")
            id_y = []
            id_s = []
            for _, grp in id_grp:
                id_y.append(grp["y_bh"].iloc[0])
                id_s.append(grp["bh_score"].mean())
            auc_id = float(roc_auc_score(id_y, id_s)) if len(np.unique(id_y)) > 1 else None

            # Detection delay for p=1
            det_delay_info = compute_detection_delay_p1(df_feat, cached["hops"], cached["att_file"])

            run_att_res = {
                "run_id": r_id,
                "mix": mix_name,
                "n_beacons": len(df_eval),
                "honest_beacon_flag_rate_pct": round(h_flag_rate, 2),
                "flag_by_p": p_flags,
                "roc_auc_all": round(auc_all, 4) if auc_all is not None else None,
                "roc_auc_nobs_ge_5": round(auc_ge5, 4) if auc_ge5 is not None else None,
                "roc_auc_per_identity": round(auc_id, 4) if auc_id is not None else None,
                "median_n_obs": med_n_obs,
                "share_n_obs_0_pct": round(share_n_0, 2),
                "detection_delay_p1": {
                    "phys_median_s": round(det_delay_info["phys_median"], 2) if det_delay_info and det_delay_info["phys_median"] is not None else None,
                    "phys_p90_s": round(det_delay_info["phys_p90"], 2) if det_delay_info and det_delay_info["phys_p90"] is not None else None,
                    "phys_flagged": det_delay_info["phys_n_flagged"] if det_delay_info else 0,
                    "phys_opp": det_delay_info["phys_n_opp"] if det_delay_info else 0,
                    "id_median_s": round(det_delay_info["id_median"], 2) if det_delay_info and det_delay_info["id_median"] is not None else None,
                    "id_p90_s": round(det_delay_info["id_p90"], 2) if det_delay_info and det_delay_info["id_p90"] is not None else None,
                    "id_flagged": det_delay_info["id_n_flagged"] if det_delay_info else 0,
                    "id_opp": det_delay_info["id_n_opp"] if det_delay_info else 0,
                }
            }
            wf_results["attacked_runs"][r_id] = run_att_res

            summary_rows.append({
                "wf_s": int(wf),
                "run_id": r_id,
                "mix": mix_name,
                "type": "attacked",
                "honest_beacon_flag_pct": round(h_flag_rate, 2),
                "share_identities_ever_flagged_pct": "N/A",
                "id_flag_share_median_pct": "N/A",
                "id_flag_share_p90_pct": "N/A",
                "flag_p03_pct": p_flags.get("p_0.3", "N/A"),
                "flag_p05_pct": p_flags.get("p_0.5", "N/A"),
                "flag_p07_pct": p_flags.get("p_0.7", "N/A"),
                "flag_p10_pct": p_flags.get("p_1.0", "N/A"),
                "roc_auc_all": round(auc_all, 4) if auc_all is not None else "N/A",
                "roc_auc_nobs_ge_5": round(auc_ge5, 4) if auc_ge5 is not None else "N/A",
                "roc_auc_per_identity": round(auc_id, 4) if auc_id is not None else "N/A",
                "median_n_obs": med_n_obs,
                "share_n_obs_0_pct": round(share_n_0, 2),
                "p1_phys_delay_median_s": round(det_delay_info["phys_median"], 2) if det_delay_info and det_delay_info["phys_median"] is not None else "N/A",
                "p1_phys_delay_p90_s": round(det_delay_info["phys_p90"], 2) if det_delay_info and det_delay_info["phys_p90"] is not None else "N/A",
                "p1_id_delay_median_s": round(det_delay_info["id_median"], 2) if det_delay_info and det_delay_info["id_median"] is not None else "N/A",
                "p1_id_delay_p90_s": round(det_delay_info["id_p90"], 2) if det_delay_info and det_delay_info["id_p90"] is not None else "N/A",
            })

        all_sensitivity_results[f"W_f_{int(wf)}s"] = wf_results

    out_csv = PROJECT_ROOT / "results" / "step09_wf_sensitivity.csv"
    out_json = PROJECT_ROOT / "results" / "step09_wf_sensitivity.json"

    df_summary = pd.DataFrame(summary_rows)
    df_summary.to_csv(out_csv, index=False)

    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(all_sensitivity_results, f, indent=2)

    print(f"\nSaved sensitivity results to {out_csv} and {out_json}")
    print("\nSummary Table:")
    print(df_summary.to_string(index=False))


if __name__ == "__main__":
    main()

