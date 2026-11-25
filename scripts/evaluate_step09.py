"""Comprehensive Step 9 evaluation script.

Evaluates black-hole detection pipeline (src/black_hole_monitor.py) across:
- Clean Mix-0 runs (seeds 1 to 5)
- Attacked runs (Mix-0, Mix-1, Mix-2)

Computes:
1. Honest p_hat distribution (mean, p90, p95) separately for clean and attacked runs (F8.1 risk).
2. BH_score / detection per configured p (0.3, 0.5, 0.7, 1.0).
3. Detection flag rate per scenario (S2, S3).
4. Honest false-flag rate (p = 0.0).
5. ROC-AUC of BH_score predicting y_bh.

Outputs:
- results/step09_evaluation.json
- results/step09_evaluation.csv
"""

from pathlib import Path
import json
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


def evaluate_run(run_dir: Path, cfg: dict, frexp_evaluator=None) -> dict:
    """Run Step 9 pipeline on a single run and compute metrics."""
    run_id = run_dir.name
    beacons_file = run_dir / "beacons.csv"
    hops_file = run_dir / "hops.csv"
    att_file = run_dir / "attackers.csv"

    if not (beacons_file.exists() and hops_file.exists()):
        return None

    df_beacons = pd.read_csv(beacons_file)
    df_hops = pd.read_csv(hops_file)
    att_map = parse_attackers(att_file)

    # Compute black-hole features (hops observations only, no ground truth)
    df_feat = compute_black_hole_features(
        df_beacons=df_beacons,
        df_hops=df_hops,
        cfg=cfg,
        frexp_evaluator=frexp_evaluator,
    )

    # Attach ground truth solely for evaluation
    t_col = "pos_time" if "pos_time" in df_feat.columns else ("t" if "t" in df_feat.columns else "pos_time")
    
    # Filter warm-up (t >= 60 s)
    df_eval = df_feat[df_feat[t_col] >= 60.0].copy()

    # Map labels
    df_eval["is_honest"] = [att_map.get(i, {}).get("is_honest", True) for i in df_eval["identity_id"]]
    df_eval["y_bh"] = [att_map.get(i, {}).get("y_bh", 0) for i in df_eval["identity_id"]]
    df_eval["scenario"] = [att_map.get(i, {}).get("scenario", "S0") for i in df_eval["identity_id"]]
    df_eval["p_drop"] = [att_map.get(i, {}).get("p", 0.0) for i in df_eval["identity_id"]]

    # 1. Honest p_hat distribution
    df_honest = df_eval[df_eval["is_honest"] == True]
    h_phat = df_honest["fw_phat"].values if len(df_honest) > 0 else np.array([0.0])
    h_bh_score = df_honest["bh_score"].values if len(df_honest) > 0 else np.array([0.0])
    honest_metrics = {
        "n_beacons": len(df_honest),
        "phat_mean": float(np.mean(h_phat)),
        "phat_median": float(np.median(h_phat)),
        "phat_p90": float(np.percentile(h_phat, 90)),
        "phat_p95": float(np.percentile(h_phat, 95)),
        "phat_max": float(np.max(h_phat)),
        "bh_score_mean": float(np.mean(h_bh_score)),
        "bh_score_median": float(np.median(h_bh_score)),
        "bh_score_p90": float(np.percentile(h_bh_score, 90)),
        "bh_score_p95": float(np.percentile(h_bh_score, 95)),
        "false_flag_rate_pct": float(df_honest["flag_bh"].mean() * 100.0) if len(df_honest) > 0 else 0.0,
    }

    # 2. Performance by configured p (for black-hole droppers y_bh == 1)
    df_bh = df_eval[df_eval["y_bh"] == 1]
    p_perf = {}
    for p_val, grp in df_bh.groupby("p_drop"):
        p_perf[f"p_{p_val:.1f}"] = {
            "configured_p": float(p_val),
            "n_beacons": len(grp),
            "bh_score_mean": float(grp["bh_score"].mean()),
            "bh_score_median": float(grp["bh_score"].median()),
            "bh_score_p90": float(np.percentile(grp["bh_score"], 90)),
            "phat_mean": float(grp["fw_phat"].mean()),
            "detection_rate_pct": float(grp["flag_bh"].mean() * 100.0),
        }

    # 3. Performance by scenario (S2, S3)
    scen_perf = {}
    for s_name in ["S2", "S3"]:
        grp = df_eval[df_eval["scenario"] == s_name]
        if len(grp) > 0:
            scen_perf[s_name] = {
                "n_beacons": len(grp),
                "bh_score_mean": float(grp["bh_score"].mean()),
                "bh_score_median": float(grp["bh_score"].median()),
                "detection_rate_pct": float(grp["flag_bh"].mean() * 100.0),
            }

    # 4. Overall ROC-AUC (bh_score predicting y_bh)
    # Check if both classes are present
    y_true = df_eval["y_bh"].values
    y_scores = df_eval["bh_score"].values
    if len(np.unique(y_true)) > 1:
        roc_auc = float(roc_auc_score(y_true, y_scores))
    else:
        roc_auc = None

    # Overall Black-Hole Detection Rate (y_bh == 1)
    bh_det_rate = float(df_bh["flag_bh"].mean() * 100.0) if len(df_bh) > 0 else 0.0

    return {
        "run_id": run_id,
        "total_eval_beacons": len(df_eval),
        "honest_metrics": honest_metrics,
        "dropper_by_p": p_perf,
        "by_scenario": scen_perf,
        "bh_detection_rate_pct": bh_det_rate,
        "roc_auc": roc_auc,
    }


def main():
    cfg = load_config()
    constants = load_calibration_constants()
    frexp_evaluator = build_calibrated_frexp_evaluator(constants)

    clean_runs = [f"s{s:02d}_n150_r00_m0_aS0_p000" for s in range(1, 6)]
    attacked_runs = [
        "s01_n150_r20_m0_aMIX_pMIX",
        "s01_n150_r20_m1_aMIX_pMIX",
        "s01_n150_r20_m2_aMIX_pMIX",
    ]

    print("=================================================================")
    print("STEP 9 COMPREHENSIVE EVALUATION (BLACK-HOLE MONITOR)")
    print("=================================================================")
    print(f"Calibrated FR_exp curve active: {frexp_evaluator is not None}")

    all_results = {}
    csv_rows = []

    # Evaluate clean runs
    clean_phat_means = []
    clean_phat_p90s = []
    clean_phat_p95s = []

    for r_id in clean_runs:
        r_dir = PROJECT_ROOT / "logs" / r_id
        if not r_dir.exists():
            continue
        res = evaluate_run(r_dir, cfg, frexp_evaluator=frexp_evaluator)
        if res is not None:
            all_results[r_id] = res
            hm = res["honest_metrics"]
            clean_phat_means.append(hm["phat_mean"])
            clean_phat_p90s.append(hm["phat_p90"])
            clean_phat_p95s.append(hm["phat_p95"])
            csv_rows.append({
                "run_id": r_id,
                "type": "clean",
                "honest_phat_mean": f"{hm['phat_mean']:.4f}",
                "honest_phat_p90": f"{hm['phat_p90']:.4f}",
                "honest_phat_p95": f"{hm['phat_p95']:.4f}",
                "honest_false_flag_pct": f"{hm['false_flag_rate_pct']:.2f}%",
                "bh_detection_pct": "N/A",
                "s2_detection_pct": "N/A",
                "s3_detection_pct": "N/A",
                "p1_detection_pct": "N/A",
                "roc_auc": "N/A",
            })

    # Evaluate attacked runs
    for r_id in attacked_runs:
        r_dir = PROJECT_ROOT / "logs" / r_id
        if not r_dir.exists():
            continue
        res = evaluate_run(r_dir, cfg, frexp_evaluator=frexp_evaluator)
        if res is not None:
            all_results[r_id] = res
            hm = res["honest_metrics"]
            dp = res["dropper_by_p"]
            sc = res["by_scenario"]
            auc_str = f"{res['roc_auc']:.4f}" if res["roc_auc"] is not None else "N/A"
            csv_rows.append({
                "run_id": r_id,
                "type": "attacked",
                "honest_phat_mean": f"{hm['phat_mean']:.4f}",
                "honest_phat_p90": f"{hm['phat_p90']:.4f}",
                "honest_phat_p95": f"{hm['phat_p95']:.4f}",
                "honest_false_flag_pct": f"{hm['false_flag_rate_pct']:.2f}%",
                "bh_detection_pct": f"{res['bh_detection_rate_pct']:.2f}%",
                "s2_detection_pct": f"{sc.get('S2', {}).get('detection_rate_pct', 0.0):.2f}%",
                "s3_detection_pct": f"{sc.get('S3', {}).get('detection_rate_pct', 0.0):.2f}%",
                "p1_detection_pct": f"{dp.get('p_1.0', {}).get('detection_rate_pct', 0.0):.2f}%",
                "roc_auc": auc_str,
            })

    out_json = PROJECT_ROOT / "results" / "step09_evaluation.json"
    out_csv = PROJECT_ROOT / "results" / "step09_evaluation.csv"
    out_json.parent.mkdir(parents=True, exist_ok=True)

    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(all_results, f, indent=2)

    df_summary = pd.DataFrame(csv_rows)
    df_summary.to_csv(out_csv, index=False)

    print(f"\nSaved Step 9 evaluation to {out_json} and {out_csv}")
    print("\nSummary Table:")
    print(df_summary.to_string(index=False))


if __name__ == "__main__":
    main()

