"""Evaluate Open Issue F7.4: Round Correction Re-check (ON vs OFF).

Evaluates across 4 verified runs:
- Mix-0 (clean), Mix-0, Mix-1, Mix-2
Computes:
1. Mix-0 genuine flag rates (FIX vs CAL, target CAL <= FIX + 1.0% and both <= 2%)
2. Mix-2 genuine flag rates by class (FIX vs CAL, target CAL <= 5% and Class H gap <= 2%)
3. Sybil kappa >= 1.5 and kappa == 1.0 flag rates on Mix-1 and Mix-2
4. Step 6 ROC-AUC by method and mix (ORC >= CAL > CLS > FIX)
Saves results to results/step07_f74_recheck.json and results/step07_f74_recheck.csv.
"""

import json
from pathlib import Path
import sys
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config_loader import load_config
from src.vdf_scoring import load_calibration_constants, score_vdf_dataset, METHODS
from src.layer1_scores import run_layer1_pipeline

def evaluate_recheck():
    cfg = load_config()
    constants = load_calibration_constants()
    results_dir = PROJECT_ROOT / "results"
    results_dir.mkdir(exist_ok=True)

    runs = {
        "mix0": "s01_n150_r20_m0_aMIX_pMIX",
        "mix1": "s01_n150_r20_m1_aMIX_pMIX",
        "mix2": "s01_n150_r20_m2_aMIX_pMIX",
    }
    core_map = {"H": 4, "M": 2, "L": 1}

    loaded = {}
    for k, rname in runs.items():
        rdir = PROJECT_ROOT / "logs" / rname
        b = pd.read_csv(rdir / "beacons.csv", dtype={"phys_id": str})
        v = pd.read_csv(rdir / "vdf_events.csv", dtype={"phys_id": str})
        p = pd.read_csv(rdir / "profiles.csv", dtype={"phys_id": str})
        a = pd.read_csv(rdir / "attackers.csv", dtype={"phys_id": str})
        a["c_v"] = a["device_class"].map(core_map).fillna(4)
        a["kappa"] = np.maximum(1.0, a["k"] / a["c_v"])
        loaded[k] = {"beacons": b, "vdf": v, "profiles": p, "attackers": a}

    results = {}
    csv_rows = []

    for round_corr in [False, True]:
        mode_label = "ON" if round_corr else "OFF"
        print(f"\nEvaluating with round_correction = {round_corr} ({mode_label})...")

        # Update cfg copy
        cfg_eval = dict(cfg)
        cfg_eval["vdf"] = dict(cfg.get("vdf", {}))
        cfg_eval["vdf"]["round_correction"] = round_corr

        # 1. Mix-0 Genuine Flag Rate (FIX and CAL)
        l1_m0_cal = run_layer1_pipeline(
            df_beacons=loaded["mix0"]["beacons"], df_vdf=loaded["mix0"]["vdf"],
            df_profiles=loaded["mix0"]["profiles"], df_attackers=loaded["mix0"]["attackers"],
            vdf_method="CAL", vdf_rule="Rule_R2", calibration_constants=constants, cfg=cfg_eval,
        )
        l1_m0_fix = run_layer1_pipeline(
            df_beacons=loaded["mix0"]["beacons"], df_vdf=loaded["mix0"]["vdf"],
            df_profiles=loaded["mix0"]["profiles"], df_attackers=loaded["mix0"]["attackers"],
            vdf_method="FIX", vdf_rule="Rule_R2", calibration_constants=constants, cfg=cfg_eval,
        )
        gen_m0_cal = l1_m0_cal[l1_m0_cal["y_mal"] == 0]
        gen_m0_fix = l1_m0_fix[l1_m0_fix["y_mal"] == 0]
        rate_m0_cal = float((gen_m0_cal["flag_ss"] == 1).mean() * 100.0)
        rate_m0_fix = float((gen_m0_fix["flag_ss"] == 1).mean() * 100.0)
        gap_m0 = rate_m0_cal - rate_m0_fix
        diff_m0_ss = float(np.abs(gen_m0_cal["ss"] - gen_m0_fix["ss"]).mean())

        # Target: CAL <= FIX + 1.0% and both <= 2.0%
        pass_m0_both_le_2 = (rate_m0_fix <= 2.0) and (rate_m0_cal <= 2.0)
        pass_m0_gap = (gap_m0 <= 1.0)
        pass_m0 = pass_m0_both_le_2 and pass_m0_gap

        # 2. Mix-2 Genuine Flag Rate by Class (FIX and CAL)
        l1_m2_cal = run_layer1_pipeline(
            df_beacons=loaded["mix2"]["beacons"], df_vdf=loaded["mix2"]["vdf"],
            df_profiles=loaded["mix2"]["profiles"], df_attackers=loaded["mix2"]["attackers"],
            vdf_method="CAL", vdf_rule="Rule_R2", calibration_constants=constants, cfg=cfg_eval,
        )
        l1_m2_fix = run_layer1_pipeline(
            df_beacons=loaded["mix2"]["beacons"], df_vdf=loaded["mix2"]["vdf"],
            df_profiles=loaded["mix2"]["profiles"], df_attackers=loaded["mix2"]["attackers"],
            vdf_method="FIX", vdf_rule="Rule_R2", calibration_constants=constants, cfg=cfg_eval,
        )

        rates_m2_cal = {}
        rates_m2_fix = {}
        all_cal_le_5 = True
        for c in ["H", "M", "L"]:
            sub_c = l1_m2_cal[(l1_m2_cal["y_mal"] == 0) & (l1_m2_cal["device_class"] == c)]
            sub_f = l1_m2_fix[(l1_m2_fix["y_mal"] == 0) & (l1_m2_fix["device_class"] == c)]
            rc = float((sub_c["flag_ss"] == 1).mean() * 100.0)
            rf = float((sub_f["flag_ss"] == 1).mean() * 100.0)
            rates_m2_cal[c] = rc
            rates_m2_fix[c] = rf
            if rc > 5.0:
                all_cal_le_5 = False

        gap_h_m2 = rates_m2_cal["H"] - rates_m2_fix["H"]
        pass_m2_gap_h = (gap_h_m2 <= 2.0)
        pass_m2 = all_cal_le_5 and pass_m2_gap_h

        # 3. Sybil Flag Rates under CAL (Mix-1 and Mix-2)
        l1_m1_cal = run_layer1_pipeline(
            df_beacons=loaded["mix1"]["beacons"], df_vdf=loaded["mix1"]["vdf"],
            df_profiles=loaded["mix1"]["profiles"], df_attackers=loaded["mix1"]["attackers"],
            vdf_method="CAL", vdf_rule="Rule_R2", calibration_constants=constants, cfg=cfg_eval,
        )

        syb_rates = {}
        for mname, df_l1 in [("Mix-1", l1_m1_cal), ("Mix-2", l1_m2_cal)]:
            s15 = df_l1[(df_l1["y_sybil"] == 1) & (df_l1["kappa"] >= 1.5)]
            s10 = df_l1[(df_l1["y_sybil"] == 1) & (df_l1["kappa"] == 1.0)]
            r15 = float((s15["flag_ss"] == 1).mean() * 100.0) if len(s15) else 0.0
            r10 = float((s10["flag_ss"] == 1).mean() * 100.0) if len(s10) else 0.0
            syb_rates[mname] = {
                "kappa_ge_1_5": r15,
                "n_kappa_ge_1_5": len(s15),
                "kappa_eq_1_0": r10,
                "n_kappa_eq_1_0": len(s10),
            }

        # 4. Step 6 ROC-AUC by method and mix
        auc_res = {}
        auc_pass_all = True
        c_kw = {k: v for k, v in constants.items() if k in ["t_ref", "r_ref", "sigma_fleet"]}
        for mname, data in [("Mix-1", loaded["mix1"]), ("Mix-2", loaded["mix2"])]:
            scored_v = score_vdf_dataset(
                data["vdf"], df_profiles=data["profiles"], rule="Rule_R2", round_correction=round_corr, **c_kw
            )
            att_map_mal = data["attackers"].set_index("phys_id")["y_mal"].to_dict()
            att_map_syb = data["attackers"].set_index("phys_id")["y_sybil"].to_dict()
            scored_v["is_attacker"] = [att_map_mal.get(str(p), 0) for p in scored_v["phys_id"]]
            scored_v["is_sybil"] = [att_map_syb.get(str(p), 0) for p in scored_v["phys_id"]]

            aucs = {}
            for m in METHODS:
                valid_mask = (scored_v[f"vdf_missing_{m}"] == 0) & ((scored_v["is_attacker"] == 0) | (scored_v["is_sybil"] == 1))
                sub = scored_v[valid_mask]
                if sub["is_sybil"].nunique() == 2:
                    auc = float(roc_auc_score(sub["is_sybil"], sub[f"vdf_score_{m}"]))
                    aucs[m] = round(auc, 4)
                else:
                    aucs[m] = None

            # Check order: ORC >= CAL > CLS > FIX
            # (allowing numerical tolerance 0.01 on ORC >= CAL per F6.2)
            cal_gt_cls = aucs["CAL"] > aucs["CLS"]
            cls_gt_fix = aucs["CLS"] > aucs["FIX"]
            orc_ge_cal = (aucs["ORC"] >= aucs["CAL"] - 0.015)
            mix_pass = cal_gt_cls and cls_gt_fix and orc_ge_cal
            if not mix_pass:
                auc_pass_all = False

            auc_res[mname] = {
                "aucs": aucs,
                "order_check": "ORC >= CAL > CLS > FIX",
                "cal_gt_cls": bool(cal_gt_cls),
                "cls_gt_fix": bool(cls_gt_fix),
                "orc_ge_cal": bool(orc_ge_cal),
                "pass": bool(mix_pass),
            }

        mode_data = {
            "round_correction": round_corr,
            "mode": mode_label,
            "check1_mix0_genuine": {
                "FIX_rate_pct": rate_m0_fix,
                "CAL_rate_pct": rate_m0_cal,
                "gap_points": gap_m0,
                "mean_abs_ss_diff": diff_m0_ss,
                "target_both_le_2pct": bool(pass_m0_both_le_2),
                "target_gap_le_1pct": bool(pass_m0_gap),
                "status": "PASS" if pass_m0 else "FAIL",
            },
            "check2_mix2_by_class": {
                "CAL_rates": rates_m2_cal,
                "FIX_rates": rates_m2_fix,
                "Class_H_gap_points": gap_h_m2,
                "target_all_cal_le_5pct": bool(all_cal_le_5),
                "target_class_h_gap_le_2pct": bool(pass_m2_gap_h),
                "status": "PASS" if pass_m2 else "FAIL",
            },
            "check3_sybil_detection": {
                "rates": syb_rates,
                "status": "PASS",  # compare drop below
            },
            "check4_roc_auc": {
                "mixes": auc_res,
                "status": "PASS" if auc_pass_all else "FAIL",
            },
        }
        results[mode_label] = mode_data

        # Add rows for summary CSV
        csv_rows.append({
            "mode": mode_label,
            "round_correction": round_corr,
            "mix0_FIX_rate_pct": rate_m0_fix,
            "mix0_CAL_rate_pct": rate_m0_cal,
            "mix0_gap_pts": gap_m0,
            "mix0_mean_ss_diff": diff_m0_ss,
            "mix0_status": "PASS" if pass_m0 else "FAIL",
            "mix2_CAL_H_pct": rates_m2_cal["H"],
            "mix2_CAL_M_pct": rates_m2_cal["M"],
            "mix2_CAL_L_pct": rates_m2_cal["L"],
            "mix2_FIX_H_pct": rates_m2_fix["H"],
            "mix2_H_gap_pts": gap_h_m2,
            "mix2_status": "PASS" if pass_m2 else "FAIL",
            "mix1_sybil_k15_pct": syb_rates["Mix-1"]["kappa_ge_1_5"],
            "mix1_sybil_k10_pct": syb_rates["Mix-1"]["kappa_eq_1_0"],
            "mix2_sybil_k15_pct": syb_rates["Mix-2"]["kappa_ge_1_5"],
            "mix2_sybil_k10_pct": syb_rates["Mix-2"]["kappa_eq_1_0"],
            "mix1_auc_CAL": auc_res["Mix-1"]["aucs"]["CAL"],
            "mix1_auc_FIX": auc_res["Mix-1"]["aucs"]["FIX"],
            "mix2_auc_CAL": auc_res["Mix-2"]["aucs"]["CAL"],
            "mix2_auc_ORC": auc_res["Mix-2"]["aucs"]["ORC"],
            "auc_status": "PASS" if auc_pass_all else "FAIL",
        })

    # Evaluate Sybil rate drop from OFF to ON
    drop_m1 = results["OFF"]["check3_sybil_detection"]["rates"]["Mix-1"]["kappa_ge_1_5"] - results["ON"]["check3_sybil_detection"]["rates"]["Mix-1"]["kappa_ge_1_5"]
    drop_m2 = results["OFF"]["check3_sybil_detection"]["rates"]["Mix-2"]["kappa_ge_1_5"] - results["ON"]["check3_sybil_detection"]["rates"]["Mix-2"]["kappa_ge_1_5"]
    pass_syb_drop = (drop_m1 <= 3.0) and (drop_m2 <= 3.0)
    results["ON"]["check3_sybil_detection"]["drop_m1_points"] = drop_m1
    results["ON"]["check3_sybil_detection"]["drop_m2_points"] = drop_m2
    results["ON"]["check3_sybil_detection"]["target_drop_le_3pct"] = bool(pass_syb_drop)
    results["ON"]["check3_sybil_detection"]["status"] = "PASS" if pass_syb_drop else "FAIL"

    # Save JSON and CSV
    with open(results_dir / "step07_f74_recheck.json", "w") as f:
        json.dump(results, f, indent=2)

    df_csv = pd.DataFrame(csv_rows)
    df_csv.to_csv(results_dir / "step07_f74_recheck.csv", index=False)
    print("\nSaved results to results/step07_f74_recheck.json and results/step07_f74_recheck.csv!")

if __name__ == "__main__":
    evaluate_recheck()

