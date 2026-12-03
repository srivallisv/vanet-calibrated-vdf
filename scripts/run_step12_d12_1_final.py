"""Final Evaluation of Decision D12.1 Trust-Threshold Blacklist Rule on Test Set.

Specifications:
- User Decision (2026-11-27) & Decision D12.1.
- Evaluates identity-level TPR and FPR on the held-out test set (seeds 8-10 x 6 densities = 18 runs, 16,047 identities).
- Reports breakdowns:
  1. Overall test set
  2. By vehicle density N in {50, 100, 150, 200, 250, 300}
  3. By threat scenario (S1, S2, S3 vs S0)
  4. By device class (H, M, L)
- Evaluates detection delay for detected attackers (median, p90 from first heard beacon).
- Also reports Guide D8 baseline metrics side-by-side from 'blacklisted_d8' for direct paper comparison.
- Saves results/step12_d12_1_final.csv and results/step12_d12_1_final.json.
"""

import json
from pathlib import Path
import sys
import time
from typing import Dict, List, Tuple, Any

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

DATA_DIR = PROJECT_ROOT / "data"
RESULTS_DIR = PROJECT_ROOT / "results"
MODELS_DIR = PROJECT_ROOT / "models"


def compute_f_beta(precision: float, recall: float, beta: float = 1.5) -> float:
    """Compute F_beta score (Equation E36)."""
    b2 = beta ** 2
    denom = (b2 * precision) + recall
    if denom <= 0.0:
        return 0.0
    return float((1.0 + b2) * (precision * recall) / denom)


def load_test_identities(test_runs: List[str]) -> List[Dict[str, Any]]:
    """Extract identity records and blacklist flags from test parquet files."""
    cols = [
        "seed", "N", "phys_id", "identity_id", "scenario",
        "device_class_true", "t", "P_S", "P_B", "trust", "blacklisted", "blacklisted_d8"
    ]
    records = []

    for rid in test_runs:
        pq_path = DATA_DIR / f"{rid}.parquet"
        df = pd.read_parquet(pq_path, columns=cols)

        for (ident_id, phys_id, scen, dev_cls, seed_val, n_val), grp in df.groupby(
            ["identity_id", "phys_id", "scenario", "device_class_true", "seed", "N"],
            sort=False
        ):
            t_vals = grp["t"].values.astype(np.float64)
            bl_d12_vals = grp["blacklisted"].values.astype(np.int32)
            bl_d8_vals = grp["blacklisted_d8"].values.astype(np.int32)
            trust_vals = grp["trust"].values.astype(np.float32)

            # D12.1 detection
            d12_detected = bool(np.max(bl_d12_vals) == 1)
            if d12_detected:
                idx_d12 = int(np.argmax(bl_d12_vals == 1))
                t_det_d12 = float(t_vals[idx_d12])
            else:
                t_det_d12 = None

            # D8 detection
            d8_detected = bool(np.max(bl_d8_vals) == 1)
            if d8_detected:
                idx_d8 = int(np.argmax(bl_d8_vals == 1))
                t_det_d8 = float(t_vals[idx_d8])
            else:
                t_det_d8 = None

            is_mal = int(scen != "S0")
            records.append({
                "identity_id": ident_id,
                "phys_id": str(phys_id),
                "scenario": scen,
                "is_malicious": is_mal,
                "device_class": dev_cls,
                "seed": int(seed_val),
                "N": int(n_val),
                "run_id": rid,
                "n_beacons": len(t_vals),
                "t_first": float(t_vals[0]),
                "d12_detected": d12_detected,
                "t_det_d12": t_det_d12,
                "d8_detected": d8_detected,
                "t_det_d8": t_det_d8,
                "min_trust": float(np.min(trust_vals)),
            })

    return records


def evaluate_identity_metrics(
    identities: List[Dict[str, Any]],
    flag_key: str = "d12_detected",
    tdet_key: str = "t_det_d12",
) -> Dict[str, Any]:
    """Calculate TPR, FPR, Precision, F1, F_1.5, median delay, and p90 delay."""
    tp = 0
    fp = 0
    fn = 0
    tn = 0
    delays = []

    for item in identities:
        det = item[flag_key]
        is_mal = item["is_malicious"]
        t_first = item["t_first"]
        t_det = item[tdet_key]

        if det:
            if is_mal:
                tp += 1
                delays.append(t_det - t_first)
            else:
                fp += 1
        else:
            if is_mal:
                fn += 1
            else:
                tn += 1

    tpr = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    f1 = 2 * prec * tpr / (prec + tpr) if (prec + tpr) > 0 else 0.0
    f_beta = compute_f_beta(prec, tpr, beta=1.5)

    med_delay = float(np.median(delays)) if len(delays) > 0 else 0.0
    p90_delay = float(np.percentile(delays, 90)) if len(delays) > 0 else 0.0

    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "total": len(identities),
        "genuine_count": fp + tn,
        "genuine_blacklisted": fp,
        "fpr": fpr,
        "malicious_count": tp + fn,
        "malicious_blacklisted": tp,
        "tpr": tpr,
        "precision": prec,
        "f1": f1,
        "f_beta": f_beta,
        "median_delay": med_delay,
        "p90_delay": p90_delay,
    }


THETA = float(json.load(open(Path(__file__).resolve().parent.parent / "models" / "thresholds.json"))["trust"]["theta"])


def main():
    t0 = time.time()
    print("=" * 80)
    print("FINAL EVALUATION OF DECISION D12.1 (TRUST-THRESHOLD RULE) ON TEST SET")
    print("=" * 80, flush=True)

    # 1. Manifest
    df_manifest = pd.read_csv(DATA_DIR / "split_manifest.csv")
    test_runs = df_manifest[
        (df_manifest["campaign"] == "A") & (df_manifest["seed"] >= 8)
    ]["run_id"].tolist()
    print(f"Loaded {len(test_runs)} test runs (seeds 8-10, N in 50-300).", flush=True)

    # 2. Extract Identities
    print("Extracting test identities...", flush=True)
    identities = load_test_identities(test_runs)
    gen_ids = [x for x in identities if x["is_malicious"] == 0]
    mal_ids = [x for x in identities if x["is_malicious"] == 1]
    print(f"Total test identities: {len(identities)} ({len(gen_ids)} genuine S0, {len(mal_ids)} malicious S1-S3).", flush=True)

    # 3. Overall Evaluation
    m_d12 = evaluate_identity_metrics(identities, "d12_detected", "t_det_d12")
    m_d8 = evaluate_identity_metrics(identities, "d8_detected", "t_det_d8")

    print("\nOVERALL TEST RESULTS:")
    print(f"  [D12.1 Adopted] TPR: {m_d12['tpr']:.4%}, FPR: {m_d12['fpr']:.4%}, Prec: {m_d12['precision']:.4%}, F1: {m_d12['f1']:.4f}, F_1.5: {m_d12['f_beta']:.4f}, Delay: {m_d12['median_delay']:.2f}s (p90: {m_d12['p90_delay']:.2f}s)")
    print(f"  [D8 Baseline]   TPR: {m_d8['tpr']:.4%}, FPR: {m_d8['fpr']:.4%}, Prec: {m_d8['precision']:.4%}, F1: {m_d8['f1']:.4f}, F_1.5: {m_d8['f_beta']:.4f}, Delay: {m_d8['median_delay']:.2f}s (p90: {m_d8['p90_delay']:.2f}s)")

    rows = []

    # Overall rows
    rows.append({
        "rule": f"D12.1 (Adopted: Trust < {THETA:.4f})",
        "category": "Overall",
        "subset": "All Test (seeds 8-10)",
        "total_identities": m_d12["total"],
        "genuine_count": m_d12["genuine_count"],
        "genuine_blacklisted": m_d12["genuine_blacklisted"],
        "fpr": round(m_d12["fpr"], 4),
        "malicious_count": m_d12["malicious_count"],
        "malicious_blacklisted": m_d12["malicious_blacklisted"],
        "tpr": round(m_d12["tpr"], 4),
        "precision": round(m_d12["precision"], 4),
        "f1": round(m_d12["f1"], 4),
        "f_beta_1_5": round(m_d12["f_beta"], 4),
        "median_delay": round(m_d12["median_delay"], 2),
        "p90_delay": round(m_d12["p90_delay"], 2),
    })
    rows.append({
        "rule": "D8 (Guide Baseline: Single Window)",
        "category": "Overall",
        "subset": "All Test (seeds 8-10)",
        "total_identities": m_d8["total"],
        "genuine_count": m_d8["genuine_count"],
        "genuine_blacklisted": m_d8["genuine_blacklisted"],
        "fpr": round(m_d8["fpr"], 4),
        "malicious_count": m_d8["malicious_count"],
        "malicious_blacklisted": m_d8["malicious_blacklisted"],
        "tpr": round(m_d8["tpr"], 4),
        "precision": round(m_d8["precision"], 4),
        "f1": round(m_d8["f1"], 4),
        "f_beta_1_5": round(m_d8["f_beta"], 4),
        "median_delay": round(m_d8["median_delay"], 2),
        "p90_delay": round(m_d8["p90_delay"], 2),
    })

    # By Density N
    densities = sorted(list(set(x["N"] for x in identities)))
    for n_val in densities:
        sub = [x for x in identities if x["N"] == n_val]
        m_sub = evaluate_identity_metrics(sub, "d12_detected", "t_det_d12")
        rows.append({
            "rule": f"D12.1 (Adopted: Trust < {THETA:.4f})",
            "category": "Density_N",
            "subset": f"N={n_val}",
            "total_identities": m_sub["total"],
            "genuine_count": m_sub["genuine_count"],
            "genuine_blacklisted": m_sub["genuine_blacklisted"],
            "fpr": round(m_sub["fpr"], 4),
            "malicious_count": m_sub["malicious_count"],
            "malicious_blacklisted": m_sub["malicious_blacklisted"],
            "tpr": round(m_sub["tpr"], 4),
            "precision": round(m_sub["precision"], 4),
            "f1": round(m_sub["f1"], 4),
            "f_beta_1_5": round(m_sub["f_beta"], 4),
            "median_delay": round(m_sub["median_delay"], 2),
            "p90_delay": round(m_sub["p90_delay"], 2),
        })

    # By Scenario
    # S0 genuine alone
    s0_sub = [x for x in identities if x["scenario"] == "S0"]
    m_s0 = evaluate_identity_metrics(s0_sub, "d12_detected", "t_det_d12")
    rows.append({
        "rule": f"D12.1 (Adopted: Trust < {THETA:.4f})",
        "category": "Scenario",
        "subset": "S0 (Honest Genuine)",
        "total_identities": len(s0_sub),
        "genuine_count": len(s0_sub),
        "genuine_blacklisted": m_s0["genuine_blacklisted"],
        "fpr": round(m_s0["fpr"], 4),
        "malicious_count": 0,
        "malicious_blacklisted": 0,
        "tpr": 0.0,
        "precision": 0.0,
        "f1": 0.0,
        "f_beta_1_5": 0.0,
        "median_delay": 0.0,
        "p90_delay": 0.0,
    })

    for scen in ["S1", "S2", "S3"]:
        scen_sub = [x for x in identities if x["scenario"] == scen]
        comb = s0_sub + scen_sub
        m_scen = evaluate_identity_metrics(comb, "d12_detected", "t_det_d12")
        rows.append({
            "rule": f"D12.1 (Adopted: Trust < {THETA:.4f})",
            "category": "Scenario",
            "subset": f"{scen} vs S0",
            "total_identities": m_scen["total"],
            "genuine_count": m_scen["genuine_count"],
            "genuine_blacklisted": m_scen["genuine_blacklisted"],
            "fpr": round(m_scen["fpr"], 4),
            "malicious_count": m_scen["malicious_count"],
            "malicious_blacklisted": m_scen["malicious_blacklisted"],
            "tpr": round(m_scen["tpr"], 4),
            "precision": round(m_scen["precision"], 4),
            "f1": round(m_scen["f1"], 4),
            "f_beta_1_5": round(m_scen["f_beta"], 4),
            "median_delay": round(m_scen["median_delay"], 2),
            "p90_delay": round(m_scen["p90_delay"], 2),
        })

    # By Device Class
    for dev_cls in ["H", "M", "L"]:
        cls_sub = [x for x in identities if x["device_class"] == dev_cls]
        m_cls = evaluate_identity_metrics(cls_sub, "d12_detected", "t_det_d12")
        rows.append({
            "rule": f"D12.1 (Adopted: Trust < {THETA:.4f})",
            "category": "Device_Class",
            "subset": f"Class {dev_cls}",
            "total_identities": m_cls["total"],
            "genuine_count": m_cls["genuine_count"],
            "genuine_blacklisted": m_cls["genuine_blacklisted"],
            "fpr": round(m_cls["fpr"], 4),
            "malicious_count": m_cls["malicious_count"],
            "malicious_blacklisted": m_cls["malicious_blacklisted"],
            "tpr": round(m_cls["tpr"], 4),
            "precision": round(m_cls["precision"], 4),
            "f1": round(m_cls["f1"], 4),
            "f_beta_1_5": round(m_cls["f_beta"], 4),
            "median_delay": round(m_cls["median_delay"], 2),
            "p90_delay": round(m_cls["p90_delay"], 2),
        })

    df_out = pd.DataFrame(rows)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_csv = RESULTS_DIR / "step12_d12_1_final.csv"
    df_out.to_csv(out_csv, index=False)
    print(f"\nSaved final evaluation CSV to {out_csv}", flush=True)

    summary_json = {
        "rule": "D12.1",
        "theta": THETA,
        "metrics_overall_d12_1": m_d12,
        "metrics_overall_d8": m_d8,
        "rows": rows,
    }
    out_json = RESULTS_DIR / "step12_d12_1_final.json"
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(summary_json, f, indent=2)
    print(f"Saved final evaluation JSON to {out_json}", flush=True)

    elapsed = time.time() - t0
    print(f"Evaluation script completed in {elapsed:.1f} s.", flush=True)


if __name__ == "__main__":
    main()

