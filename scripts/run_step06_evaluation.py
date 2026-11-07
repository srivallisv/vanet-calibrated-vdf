"""Step 6 Evaluation Script: VDF score computation with four methods (FIX, CLS, CAL, ORC).

Evaluates:
- Gate Check 1: Mix-0 uniformity (mean |diff| between methods)
- Gate Check 2: Mix-2 class separation (share of honest events with score > 0.5 for H, M, L)
- Gate Check 3: Sybil detection with kappa >= 1.5 (median score)
- Gate Check 4: Sybil invisibility with kappa = 1.0 (Guide E17)
- Gate Check 5: ROC-AUC genuine vs Sybil by method and mix
- Gate Check 6: Score validity (all in [0, 1], no NaN)
- Gate Check 7: Effective tolerance delta and std of D for honest events
- Decision D6.1: Full comparison under both Rule G and Rule R2
"""

from pathlib import Path
import sys
import json
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.vdf_scoring import (
    load_calibration_constants,
    score_vdf_dataset,
    join_vdf_to_beacons,
    METHODS,
)


def evaluate_step06(rule: str = "Rule_G"):
    print(f"\n======================================================================")
    print(f"       STEP 6 EVALUATION REPORT: VDF SCORING UNDER {rule.upper()}     ")
    print(f"======================================================================")

    # Load calibration constants
    consts = load_calibration_constants()
    t_ref = consts["t_ref"]
    r_ref = consts["r_ref"]
    sigma_fleet = consts["sigma_fleet"]
    print(f"Calibration Constants: t_ref={t_ref:.4e} s, r_ref={r_ref*1000:.3f} ms, sigma_fleet={sigma_fleet:.4f}")

    # Load runs
    run_ids = {
        "Mix-0": "s01_n150_r20_m0_aMIX_pMIX",
        "Mix-1": "s01_n150_r20_m1_aMIX_pMIX",
        "Mix-2": "s01_n150_r20_m2_aMIX_pMIX",
    }

    scored_runs = {}

    for mix_name, r_id in run_ids.items():
        vdf_path = PROJECT_ROOT / "logs" / r_id / "vdf_events.csv"
        prof_path = PROJECT_ROOT / "logs" / r_id / "profiles.csv"
        att_path = PROJECT_ROOT / "logs" / r_id / "attackers.csv"

        if not vdf_path.exists():
            print(f"WARNING: {vdf_path} does not exist yet. Run must be executed.")
            continue

        df_vdf = pd.read_csv(vdf_path)
        df_prof = pd.read_csv(prof_path) if prof_path.exists() else None
        df_att = pd.read_csv(att_path) if att_path.exists() else None

        scored_df = score_vdf_dataset(
            df_vdf=df_vdf,
            df_profiles=df_prof,
            t_ref=t_ref,
            r_ref=r_ref,
            sigma_fleet=sigma_fleet,
            delta_0=0.05,
            z_tol=2.0,
            epsilon=1.0e-06,
            rule=rule,
        )

        # Merge attacker metadata
        if df_att is not None and "phys_id" in df_att.columns:
            att_dict = df_att.set_index("phys_id").to_dict(orient="index")
            scored_df["is_attacker"] = scored_df["phys_id"].apply(
                lambda p: 1 if p in att_dict and (att_dict[p].get("y_mal", 0) == 1 or att_dict[p].get("y_sybil", 0) == 1) else 0
            )
            scored_df["is_sybil"] = scored_df["phys_id"].apply(
                lambda p: 1 if p in att_dict and att_dict[p].get("y_sybil", 0) == 1 else 0
            )
            scored_df["scenario"] = scored_df["phys_id"].apply(
                lambda p: att_dict[p].get("scenario", "S0") if p in att_dict else "S0"
            )
        else:
            scored_df["is_attacker"] = (scored_df["kappa"] > 1.0).astype(int)
            scored_df["is_sybil"] = (scored_df["kappa"] > 1.0).astype(int)
            scored_df["scenario"] = "unknown"

        scored_runs[mix_name] = scored_df

    results = {}

    # ---------------------------------------------------------
    # Check 1: Mix-0 Uniformity
    # ---------------------------------------------------------
    print("\n--- Check 1: Mix-0 Fleet Uniformity (All Class H) ---")
    if "Mix-0" in scored_runs:
        df_m0 = scored_runs["Mix-0"]
        # Honest answered events
        honest_m0 = df_m0[(df_m0["is_attacker"] == 0) & (df_m0["vdf_missing_CAL"] == 0)]
        print(f"Honest answered events in Mix-0: {len(honest_m0)}")
        diffs = {}
        for m1 in METHODS:
            for m2 in METHODS:
                if m1 < m2:
                    diff = (honest_m0[f"vdf_score_{m1}"] - honest_m0[f"vdf_score_{m2}"]).abs().mean()
                    diffs[f"{m1}_vs_{m2}"] = diff
                    print(f"  Mean |Score_{m1} - Score_{m2}|: {diff:.4f}")
        max_diff = max(diffs.values())
        ch1_status = "PASS" if max_diff < 0.10 else "FAIL"
        print(f"Check 1 Status: {ch1_status} (Max mean |diff| = {max_diff:.4f} < 0.10)")
        results["check1_mix0_max_diff"] = max_diff
        results["check1_status"] = ch1_status

    # ---------------------------------------------------------
    # Check 2: Mix-2 Class Separation (Share with Score > 0.5 & Score > 0.2)
    # ---------------------------------------------------------
    print("\n--- Check 2: Mix-2 Class Separation (Share of Honest Events with Score > 0.5 & > 0.2) ---")
    if "Mix-2" in scored_runs:
        df_m2 = scored_runs["Mix-2"]
        honest_m2 = df_m2[(df_m2["is_attacker"] == 0) & (df_m2["vdf_missing_CAL"] == 0)]
        print(f"Honest answered events in Mix-2: {len(honest_m2)}")

        table2_50 = []
        table2_20 = []
        for cls in ["H", "M", "L"]:
            cls_sub = honest_m2[honest_m2["device_class"] == cls]
            row_50 = {"class": cls, "count": len(cls_sub)}
            row_20 = {"class": cls, "count": len(cls_sub)}
            for m in METHODS:
                row_50[m] = (cls_sub[f"vdf_score_{m}"] > 0.5).mean() * 100.0
                row_20[m] = (cls_sub[f"vdf_score_{m}"] > 0.2).mean() * 100.0
            table2_50.append(row_50)
            table2_20.append(row_20)

        t2_df = pd.DataFrame(table2_50)
        print("\nShare with Score > 0.5 (%):")
        print(t2_df.to_string(index=False))

        t2_20_df = pd.DataFrame(table2_20)
        print("\nShare with Score > 0.2 (%):")
        print(t2_20_df.to_string(index=False))

        # Verification targets:
        # FIX should flag M and L (> 50%)
        # CAL and ORC should NOT flag M and L (< 10%)
        fix_flags_l = t2_df[t2_df["class"] == "L"]["FIX"].values[0]
        cal_flags_l = t2_df[t2_df["class"] == "L"]["CAL"].values[0]
        orc_flags_l = t2_df[t2_df["class"] == "L"]["ORC"].values[0]

        ch2_pass = (fix_flags_l > 50.0) and (cal_flags_l < 10.0) and (orc_flags_l < 10.0)
        ch2_status = "PASS" if ch2_pass else "FAIL"
        print(f"\nCheck 2 Status: {ch2_status} (FIX Class L: {fix_flags_l:.1f}% > 50%, CAL Class L: {cal_flags_l:.1f}% < 10%, ORC Class L: {orc_flags_l:.1f}% < 10%)")
        results["check2_status"] = ch2_status

    # ---------------------------------------------------------
    # Check 3 & 4: Sybil Detection (kappa >= 1.5 vs kappa = 1.0)
    # ---------------------------------------------------------
    print("\n--- Check 3 & 4: Sybil Scores by Concurrency Factor (kappa >= 1.5 vs kappa = 1.0) ---")
    for mix_name in ["Mix-1", "Mix-2"]:
        if mix_name not in scored_runs:
            continue
        df_mix = scored_runs[mix_name]
        sybils = df_mix[df_mix["is_attacker"] == 1]

        # kappa >= 1.5
        syb_high = sybils[(sybils["kappa"] >= 1.5) & (sybils["vdf_missing_CAL"] == 0)]
        print(f"\n{mix_name} - Sybils with kappa >= 1.5 (count={len(syb_high)}):")
        for m in METHODS:
            med_sc = syb_high[f"vdf_score_{m}"].median()
            mean_sc = syb_high[f"vdf_score_{m}"].mean()
            print(f"  Method {m}: Median Score = {med_sc:.4f}, Mean Score = {mean_sc:.4f}")

        # kappa == 1.0 (enough cores, invisible per E17)
        syb_low = sybils[(sybils["kappa"] == 1.0) & (sybils["vdf_missing_CAL"] == 0)]
        print(f"{mix_name} - Sybils with kappa == 1.0 (enough cores, E17, count={len(syb_low)}):")
        for m in METHODS:
            med_sc = syb_low[f"vdf_score_{m}"].median()
            mean_sc = syb_low[f"vdf_score_{m}"].mean()
            print(f"  Method {m}: Median Score = {med_sc:.4f}, Mean Score = {mean_sc:.4f}")

    # ---------------------------------------------------------
    # Check 5: ROC-AUC (Genuine vs Sybil) by Method and Mix
    # ---------------------------------------------------------
    print("\n--- Check 5: ROC-AUC (Genuine vs Sybil) Across Methods and Fleet Mixes ---")
    auc_table = []
    for mix_name, df_mix in scored_runs.items():
        # Evaluate on genuine (is_attacker == 0) vs Sybil (is_sybil == 1)
        row = {"mix": mix_name}
        for m in METHODS:
            valid_mask = (df_mix[f"vdf_missing_{m}"] == 0) & ((df_mix["is_attacker"] == 0) | (df_mix["is_sybil"] == 1))
            sub = df_mix[valid_mask]
            if sub["is_sybil"].nunique() == 2:
                auc = roc_auc_score(sub["is_sybil"], sub[f"vdf_score_{m}"])
                row[m] = f"{auc:.4f}"
            else:
                row[m] = "N/A"
        auc_table.append(row)

    print(pd.DataFrame(auc_table).to_string(index=False))

    # ---------------------------------------------------------
    # Check 6: Score Validity
    # ---------------------------------------------------------
    print("\n--- Check 6: Score Validity ([0, 1] Bounds & No NaNs) ---")
    all_valid = True
    for mix_name, df_mix in scored_runs.items():
        for m in METHODS:
            valid_mask = (df_mix[f"vdf_missing_{m}"] == 0)
            sc = df_mix.loc[valid_mask, f"vdf_score_{m}"]
            has_nan = sc.isna().any()
            out_bounds = ((sc < 0.0) | (sc > 1.0)).any()
            if has_nan or out_bounds:
                all_valid = False
                print(f"FAIL in {mix_name} {m}: NaN={has_nan}, OutOfBounds={out_bounds}")
    print(f"Check 6 Status: {'PASS' if all_valid else 'FAIL'} (All active scores in [0, 1] with 0 NaN)")

    # ---------------------------------------------------------
    # Check 7: Effective Tolerance delta and Std of D
    # ---------------------------------------------------------
    print("\n--- Check 7: Effective Tolerance delta and Std of D for Honest Events ---")
    for mix_name, df_mix in scored_runs.items():
        honest = df_mix[(df_mix["is_attacker"] == 0) & (df_mix["vdf_missing_CAL"] == 0)]
        print(f"\n{mix_name} Honest Events (n={len(honest)}):")
        for m in METHODS:
            med_delta = honest[f"vdf_delta_{m}"].median()
            std_d = honest[f"vdf_D_{m}"].std()
            med_d = honest[f"vdf_D_{m}"].median()
            print(f"  Method {m:3s}: Median Tolerance delta = {med_delta:.4f}, Median D = {med_d:.4f}, Std D = {std_d:.4f}")

    return scored_runs


if __name__ == "__main__":
    print("Evaluating under Rule R2 (Active Method)...")
    res_r2 = evaluate_step06(rule="Rule_R2")
    print("\n" + "="*70)
    print("Evaluating under Rule G (Sensitivity Analysis)...")
    res_g = evaluate_step06(rule="Rule_G")

