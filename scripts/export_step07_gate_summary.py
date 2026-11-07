"""Export full Step 7 Gate Summary metrics to results/step07_gate_summary.json.

Complies with the rule: Every number in a gate report must come from a saved results file.
"""

from pathlib import Path
import json
import sys
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

def export_summary():
    # 1. Load layer1_scores for Mix-1 and Mix-2
    l1_m1 = pd.read_csv(PROJECT_ROOT / "logs" / "s01_n150_r20_m1_aMIX_pMIX" / "layer1_scores.csv")
    l1_m2 = pd.read_csv(PROJECT_ROOT / "logs" / "s01_n150_r20_m2_aMIX_pMIX" / "layer1_scores.csv")

    # Attacker metadata
    att_m1 = pd.read_csv(PROJECT_ROOT / "logs" / "s01_n150_r20_m1_aMIX_pMIX" / "attackers.csv", dtype={"phys_id": str})
    att_m2 = pd.read_csv(PROJECT_ROOT / "logs" / "s01_n150_r20_m2_aMIX_pMIX" / "attackers.csv", dtype={"phys_id": str})

    syb_m1 = att_m1[att_m1["scenario"].isin(["S1", "S3"])]
    sybil_j1_m1 = set(syb_m1["identity_ids"].apply(lambda s: s.split(";")[0]))
    sybil_jge2_m1 = set()
    for ids in syb_m1["identity_ids"]:
        for x in str(ids).split(";")[1:]:
            sybil_jge2_m1.add(x)

    # 2. Check 3 Score distributions on Mix-1 (n=3)
    def get_stats(sub, col):
        return {
            "median": float(sub[col].quantile(0.50)),
            "p95": float(sub[col].quantile(0.95)),
            "mean": float(sub[col].mean()),
        }

    groups = {
        "genuine": l1_m1[l1_m1["y_mal"] == 0],
        "sybil_all": l1_m1[l1_m1["y_sybil"] == 1],
        "sybil_j1": l1_m1[l1_m1["identity_id"].isin(sybil_j1_m1)],
        "sybil_jge2": l1_m1[l1_m1["identity_id"].isin(sybil_jge2_m1)],
        "s2_blackhole": l1_m1[l1_m1["scenario"] == "S2"],
    }

    score_cols = ["vdf_score", "spatial_score", "temporal_score", "history_score", "ss"]
    dist_m1 = {}
    for gname, df_grp in groups.items():
        dist_m1[gname] = {
            "count": int(len(df_grp)),
            "identities": int(df_grp["identity_id"].nunique()),
            "scores": {c: get_stats(df_grp, c) for c in score_cols},
            "flag_rate_pct": float((df_grp["flag_ss"] == 1).mean() * 100.0),
        }

    # 3. Mix-2 Flag Rate by Class (CAL n=3)
    # FIX on Mix-2
    from src.config_loader import load_config
    from src.layer1_scores import run_layer1_pipeline
    from src.vdf_scoring import load_calibration_constants

    cfg = load_config()
    constants = load_calibration_constants()

    df_b_m2 = pd.read_csv(PROJECT_ROOT / "logs" / "s01_n150_r20_m2_aMIX_pMIX" / "beacons.csv", dtype={"phys_id": str})
    df_v_m2 = pd.read_csv(PROJECT_ROOT / "logs" / "s01_n150_r20_m2_aMIX_pMIX" / "vdf_events.csv", dtype={"phys_id": str})
    df_p_m2 = pd.read_csv(PROJECT_ROOT / "logs" / "s01_n150_r20_m2_aMIX_pMIX" / "profiles.csv", dtype={"phys_id": str})
    att_m2 = pd.read_csv(PROJECT_ROOT / "logs" / "s01_n150_r20_m2_aMIX_pMIX" / "attackers.csv", dtype={"phys_id": str})
    core_map = {"H": 4, "M": 2, "L": 1}
    att_m2["c_v"] = att_m2["device_class"].map(core_map).fillna(4)
    att_m2["kappa"] = np.maximum(1.0, att_m2["k"] / att_m2["c_v"])

    l1_m2_fix = run_layer1_pipeline(
        df_beacons=df_b_m2, df_vdf=df_v_m2, df_profiles=df_p_m2, df_attackers=att_m2,
        vdf_method="FIX", vdf_rule="Rule_R2", calibration_constants=constants, cfg=cfg,
    )

    class_rates = {}
    for c in ["H", "M", "L"]:
        s_fix = l1_m2_fix[(l1_m2_fix["y_mal"] == 0) & (l1_m2_fix["device_class"] == c)]
        s_cal = l1_m2[(l1_m2["y_mal"] == 0) & (l1_m2["device_class"] == c)]
        rf = float((s_fix["flag_ss"] == 1).mean() * 100.0)
        rc = float((s_cal["flag_ss"] == 1).mean() * 100.0)
        class_rates[c] = {
            "count": int(len(s_cal)),
            "flag_rate_fix_pct": rf,
            "flag_rate_cal_pct": rc,
            "gap_points": float(rc - rf),
        }

    # 4. Sybil Concurrency Detection on Mix-1 & Mix-2
    concurrency_stats = {}
    for mix_k, df_eval in [("mix1", l1_m1), ("mix2", l1_m2)]:
        syb_hi = df_eval[(df_eval["y_sybil"] == 1) & (df_eval["kappa"] >= 1.5)]
        f_rate = float((syb_hi["flag_ss"] == 1).mean() * 100.0)
        delays = []
        for ident, grp in syb_hi.groupby("identity_id"):
            t_first = grp["t"].min()
            fl = grp[grp["flag_ss"] == 1]
            if len(fl) > 0:
                delays.append(float(fl["t"].min() - t_first))

        concurrency_stats[mix_k] = {
            "count": int(len(syb_hi)),
            "flag_rate_pct": f_rate,
            "delay_p50_s": float(np.median(delays)) if delays else None,
            "delay_p95_s": float(np.percentile(delays, 95)) if delays else None,
        }

    # Combine into gate summary
    gate_summary = {
        "step": "Step 7",
        "description": "Comprehensive Gate Summary produced from verified runs (seed 1, N=150)",
        "vdf_persistence_n": int(cfg["layer1"]["vdf_persistence_n"]),
        "mix1_distributions": dist_m1,
        "mix2_genuine_by_class": class_rates,
        "sybil_concurrency_detection": concurrency_stats,
        "tss_floor_share_pct": float((l1_m1["t_ss"] <= 0.200001).mean() * 100.0),
    }

    out_file = PROJECT_ROOT / "results" / "step07_gate_summary.json"
    with open(out_file, "w") as f:
        json.dump(gate_summary, f, indent=2)

    print(f"Saved gate summary to {out_file}")

if __name__ == "__main__":
    export_summary()
