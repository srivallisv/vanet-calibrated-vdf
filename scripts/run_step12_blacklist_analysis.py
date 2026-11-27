"""Identity-Level Blacklisting Analysis & Offline Comparison (Step 12 Gate Analysis).

Specifications:
- User Request (2026-11-27) & Sensitivity Comparison S12.1.
- Analyzes identity-level TPR, FPR, and detection delay across all 18 test runs
  (seeds 8-10 x N in {50, 100, 150, 200, 250, 300}).
- Detailed breakdown by:
  1. Overall test set
  2. Vehicle density N in {50, 100, 150, 200, 250, 300}
  3. Threat scenario (S1, S2, S3 vs S0)
  4. Device class (H, M, L)
- Offline comparison of blacklisting rules:
  a) Guide rule (D8: m=1)
  b) Blacklist after m consecutive gated windows above threshold, m in {2, 3, 5}
  c) Blacklist when Trust < theta, with theta chosen on validation set only to maximize F_beta (beta = 1.5).
- Parameter selection (theta*) strictly performed on seeds 1-7 validation groups (no test leakage).
- Outputs:
  - results/step12_blacklist_rules.csv
  - results/step12_blacklist_breakdown.csv
  - results/step12_blacklist_summary.json
"""

import json
from pathlib import Path
import sys
import time
from typing import Dict, List, Set, Tuple, Any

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


def load_identity_sequences(
    runs: List[str],
    filter_groups: Set[Tuple[int, str]] = None,
) -> List[Dict[str, Any]]:
    """Extract chronological beacon streams per identity from parquet files."""
    cols = [
        "seed", "N", "phys_id", "identity_id", "scenario",
        "device_class_true", "t", "P_S", "P_B", "P_mal", "trust", "blacklisted"
    ]
    records = []

    for rid in runs:
        pq_path = DATA_DIR / f"{rid}.parquet"
        if not pq_path.exists():
            continue
        df = pd.read_parquet(pq_path, columns=cols)
        
        # If filtering for validation groups
        if filter_groups is not None:
            # Vectorized check
            keys = set(zip(df["seed"].astype(int), df["phys_id"].astype(str)))
            matching_keys = keys & filter_groups
            if not matching_keys:
                continue
            # Filter rows
            df_keys = pd.Series(list(zip(df["seed"].astype(int), df["phys_id"].astype(str))), index=df.index)
            df = df[df_keys.isin(matching_keys)]
            if len(df) == 0:
                continue

        # Group by identity_id preserving encounter order
        for (ident_id, phys_id, scen, dev_cls, seed_val, n_val), grp in df.groupby(
            ["identity_id", "phys_id", "scenario", "device_class_true", "seed", "N"],
            sort=False
        ):
            t_vals = grp["t"].values.astype(np.float64)
            ps_vals = grp["P_S"].values.astype(np.float32)
            pb_vals = grp["P_B"].values.astype(np.float32)
            trust_vals = grp["trust"].values.astype(np.float32)
            bl_vals = grp["blacklisted"].values.astype(np.int32)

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
                "t_vals": t_vals,
                "ps_vals": ps_vals,
                "pb_vals": pb_vals,
                "trust_vals": trust_vals,
                "bl_vals": bl_vals,
                "min_trust": float(np.min(trust_vals)),
            })

    return records


def evaluate_consecutive_rule(
    identities: List[Dict[str, Any]],
    tau_s: float,
    tau_b: float,
    m: int,
) -> Tuple[Dict[str, float], List[float]]:
    """Evaluate blacklisting rule: m consecutive gated windows exceeding threshold."""
    tp = 0
    fp = 0
    fn = 0
    tn = 0
    delays = []

    for item in identities:
        t_arr = item["t_vals"]
        ps_arr = item["ps_vals"]
        pb_arr = item["pb_vals"]
        is_mal = item["is_malicious"]
        t_first = item["t_first"]

        detected = False
        t_det = None
        streak = 0

        # Fast sweep
        alarms = (ps_arr >= tau_s) | (pb_arr >= tau_b)
        for t_val, is_alarm in zip(t_arr, alarms):
            if is_alarm:
                streak += 1
                if streak >= m:
                    detected = True
                    t_det = t_val
                    break
            else:
                streak = 0

        if detected:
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

    metrics = {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "tpr": tpr,
        "fpr": fpr,
        "precision": prec,
        "f1": f1,
        "f_beta": f_beta,
        "median_delay": med_delay,
        "p90_delay": p90_delay,
        "n_detected": len(delays),
    }
    return metrics, delays


def evaluate_trust_rule(
    identities: List[Dict[str, Any]],
    theta: float,
) -> Tuple[Dict[str, float], List[float]]:
    """Evaluate blacklisting rule: Trust < theta."""
    tp = 0
    fp = 0
    fn = 0
    tn = 0
    delays = []

    for item in identities:
        min_tr = item["min_trust"]
        is_mal = item["is_malicious"]
        t_first = item["t_first"]

        if min_tr < theta:
            detected = True
            # Find first index where trust < theta
            tr_arr = item["trust_vals"]
            idx = int(np.argmax(tr_arr < theta))
            t_det = float(item["t_vals"][idx])
        else:
            detected = False
            t_det = None

        if detected:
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

    metrics = {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "tpr": tpr,
        "fpr": fpr,
        "precision": prec,
        "f1": f1,
        "f_beta": f_beta,
        "median_delay": med_delay,
        "p90_delay": p90_delay,
        "n_detected": len(delays),
    }
    return metrics, delays


def tune_trust_threshold_on_validation(
    val_identities: List[Dict[str, Any]],
) -> Tuple[float, float, Dict[str, Any]]:
    """Sweep theta on validation identities to maximize F_beta (beta = 1.5)."""
    thetas = np.linspace(0.01, 0.99, 197)
    best_theta = 0.50
    best_f_beta = -1.0
    best_metrics = {}

    for th in thetas:
        metrics, _ = evaluate_trust_rule(val_identities, float(th))
        if metrics["f_beta"] > best_f_beta:
            best_f_beta = metrics["f_beta"]
            best_theta = float(th)
            best_metrics = metrics

    return best_theta, best_f_beta, best_metrics


def generate_detailed_breakdowns(
    test_identities: List[Dict[str, Any]],
    tau_s: float,
    tau_b: float,
) -> pd.DataFrame:
    """Generate detailed breakdowns under Guide D8 rule (m=1) by N, scenario, and device class."""
    rows = []

    # 1. Overall
    m_all, delays_all = evaluate_consecutive_rule(test_identities, tau_s, tau_b, m=1)
    rows.append({
        "category": "Overall",
        "subset": "All Test (seeds 8-10)",
        "total_identities": len(test_identities),
        "genuine_count": m_all["tn"] + m_all["fp"],
        "genuine_blacklisted": m_all["fp"],
        "fpr": round(m_all["fpr"], 4),
        "malicious_count": m_all["tp"] + m_all["fn"],
        "malicious_blacklisted": m_all["tp"],
        "tpr": round(m_all["tpr"], 4),
        "precision": round(m_all["precision"], 4),
        "f_beta_1_5": round(m_all["f_beta"], 4),
        "median_delay": round(m_all["median_delay"], 2),
        "p90_delay": round(m_all["p90_delay"], 2),
    })

    # 2. By Vehicle Density N
    for n_val in sorted(list(set(x["N"] for x in test_identities))):
        sub = [x for x in test_identities if x["N"] == n_val]
        m_sub, _ = evaluate_consecutive_rule(sub, tau_s, tau_b, m=1)
        rows.append({
            "category": "Density_N",
            "subset": f"N={n_val}",
            "total_identities": len(sub),
            "genuine_count": m_sub["tn"] + m_sub["fp"],
            "genuine_blacklisted": m_sub["fp"],
            "fpr": round(m_sub["fpr"], 4),
            "malicious_count": m_sub["tp"] + m_sub["fn"],
            "malicious_blacklisted": m_sub["tp"],
            "tpr": round(m_sub["tpr"], 4),
            "precision": round(m_sub["precision"], 4),
            "f_beta_1_5": round(m_sub["f_beta"], 4),
            "median_delay": round(m_sub["median_delay"], 2),
            "p90_delay": round(m_sub["p90_delay"], 2),
        })

    # 3. By Threat Scenario (S1, S2, S3 vs S0)
    # S0 genuine baseline
    s0_sub = [x for x in test_identities if x["scenario"] == "S0"]
    m_s0, _ = evaluate_consecutive_rule(s0_sub, tau_s, tau_b, m=1)
    rows.append({
        "category": "Scenario",
        "subset": "S0 (Honest Genuine)",
        "total_identities": len(s0_sub),
        "genuine_count": len(s0_sub),
        "genuine_blacklisted": m_s0["fp"],
        "fpr": round(m_s0["fpr"], 4),
        "malicious_count": 0,
        "malicious_blacklisted": 0,
        "tpr": 0.0,
        "precision": 0.0,
        "f_beta_1_5": 0.0,
        "median_delay": 0.0,
        "p90_delay": 0.0,
    })

    for scen in ["S1", "S2", "S3"]:
        scen_sub = [x for x in test_identities if x["scenario"] == scen]
        # Evaluate scenario against S0 for full metrics
        combined = s0_sub + scen_sub
        m_comb, _ = evaluate_consecutive_rule(combined, tau_s, tau_b, m=1)
        # Delay within scenario
        _, delays_scen = evaluate_consecutive_rule(scen_sub, tau_s, tau_b, m=1)
        rows.append({
            "category": "Scenario",
            "subset": f"{scen} vs S0",
            "total_identities": len(combined),
            "genuine_count": len(s0_sub),
            "genuine_blacklisted": m_comb["fp"],
            "fpr": round(m_comb["fpr"], 4),
            "malicious_count": len(scen_sub),
            "malicious_blacklisted": len(delays_scen),
            "tpr": round(len(delays_scen) / len(scen_sub), 4) if len(scen_sub) > 0 else 0.0,
            "precision": round(m_comb["precision"], 4),
            "f_beta_1_5": round(m_comb["f_beta"], 4),
            "median_delay": round(float(np.median(delays_scen)), 2) if len(delays_scen) > 0 else 0.0,
            "p90_delay": round(float(np.percentile(delays_scen, 90)), 2) if len(delays_scen) > 0 else 0.0,
        })

    # 4. By Device Class (H, M, L)
    for dev_cls in ["H", "M", "L"]:
        cls_sub = [x for x in test_identities if x["device_class"] == dev_cls]
        m_cls, _ = evaluate_consecutive_rule(cls_sub, tau_s, tau_b, m=1)
        rows.append({
            "category": "Device_Class",
            "subset": f"Class {dev_cls}",
            "total_identities": len(cls_sub),
            "genuine_count": m_cls["tn"] + m_cls["fp"],
            "genuine_blacklisted": m_cls["fp"],
            "fpr": round(m_cls["fpr"], 4),
            "malicious_count": m_cls["tp"] + m_cls["fn"],
            "malicious_blacklisted": m_cls["tp"],
            "tpr": round(m_cls["tpr"], 4),
            "precision": round(m_cls["precision"], 4),
            "f_beta_1_5": round(m_cls["f_beta"], 4),
            "median_delay": round(m_cls["median_delay"], 2),
            "p90_delay": round(m_cls["p90_delay"], 2),
        })

    df_breakdown = pd.DataFrame(rows)
    return df_breakdown


def main():
    t0_main = time.time()
    print("=" * 80)
    print("STEP 12 IDENTITY-LEVEL BLACKLISTING ANALYSIS & OFFLINE COMPARISON")
    print("=" * 80, flush=True)

    # 1. Load Thresholds
    thresholds_path = MODELS_DIR / "thresholds.json"
    with open(thresholds_path, "r", encoding="utf-8") as f:
        th_info = json.load(f)
    tau_s = float(th_info["sybil"]["tau_S"])
    tau_b = float(th_info["black_hole"]["tau_B"])
    print(f"Loaded Layer-2 thresholds: tau_S = {tau_s:.4f}, tau_B = {tau_b:.4f}", flush=True)

    # 2. Identify Runs
    manifest_path = DATA_DIR / "split_manifest.csv"
    df_manifest = pd.read_csv(manifest_path)
    
    val_runs = df_manifest[
        (df_manifest["campaign"] == "A") & (df_manifest["seed"] <= 7)
    ]["run_id"].tolist()

    test_runs = df_manifest[
        (df_manifest["campaign"] == "A") & (df_manifest["seed"] >= 8)
    ]["run_id"].tolist()

    print(f"Campaign A runs: {len(val_runs)} training/val runs (seeds 1-7), {len(test_runs)} test runs (seeds 8-10).", flush=True)

    # 3. Load Validation Groups Filter
    val_seed = np.load(DATA_DIR / "val_seed.npy")
    val_phys = np.load(DATA_DIR / "val_phys_id.npy")
    val_groups = set(zip(val_seed.astype(int), val_phys.astype(str)))
    print(f"Loaded {len(val_groups)} unique validation (seed, phys_id) groups.", flush=True)

    # 4. Load Validation Identities
    print("Extracting validation identities...", flush=True)
    val_identities = load_identity_sequences(val_runs, filter_groups=val_groups)
    val_gen = [x for x in val_identities if x["is_malicious"] == 0]
    val_mal = [x for x in val_identities if x["is_malicious"] == 1]
    print(f"Validation set: {len(val_identities)} identities ({len(val_gen)} genuine S0, {len(val_mal)} malicious S1-S3).", flush=True)

    # 5. Load Test Identities (Seeds 8-10, all groups)
    print("Extracting test identities...", flush=True)
    test_identities = load_identity_sequences(test_runs, filter_groups=None)
    test_gen = [x for x in test_identities if x["is_malicious"] == 0]
    test_mal = [x for x in test_identities if x["is_malicious"] == 1]
    print(f"Test set: {len(test_identities)} identities ({len(test_gen)} genuine S0, {len(test_mal)} malicious S1-S3).", flush=True)

    # 6. Detailed Breakdowns for Guide D8 Rule (m=1)
    print("\nGenerating detailed breakdowns under Guide D8 rule (m=1)...", flush=True)
    df_breakdown = generate_detailed_breakdowns(test_identities, tau_s, tau_b)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    breakdown_csv = RESULTS_DIR / "step12_blacklist_breakdown.csv"
    df_breakdown.to_csv(breakdown_csv, index=False)
    print(f"Saved detailed breakdowns to {breakdown_csv}", flush=True)

    # 7. Offline Parameter Selection on Validation Set
    print("\nEvaluating rules offline on VALIDATION set...", flush=True)
    
    # Rule a: Guide D8 (m=1)
    val_m1, _ = evaluate_consecutive_rule(val_identities, tau_s, tau_b, m=1)
    print(f"  [Val] Guide D8 (m=1): TPR={val_m1['tpr']:.4f}, FPR={val_m1['fpr']:.4f}, F_1.5={val_m1['f_beta']:.4f}, MedDelay={val_m1['median_delay']:.1f}s")

    # Rule b: m in {2, 3, 5}
    val_m2, _ = evaluate_consecutive_rule(val_identities, tau_s, tau_b, m=2)
    val_m3, _ = evaluate_consecutive_rule(val_identities, tau_s, tau_b, m=3)
    val_m5, _ = evaluate_consecutive_rule(val_identities, tau_s, tau_b, m=5)
    print(f"  [Val] Consecutive m=2: TPR={val_m2['tpr']:.4f}, FPR={val_m2['fpr']:.4f}, F_1.5={val_m2['f_beta']:.4f}, MedDelay={val_m2['median_delay']:.1f}s")
    print(f"  [Val] Consecutive m=3: TPR={val_m3['tpr']:.4f}, FPR={val_m3['fpr']:.4f}, F_1.5={val_m3['f_beta']:.4f}, MedDelay={val_m3['median_delay']:.1f}s")
    print(f"  [Val] Consecutive m=5: TPR={val_m5['tpr']:.4f}, FPR={val_m5['fpr']:.4f}, F_1.5={val_m5['f_beta']:.4f}, MedDelay={val_m5['median_delay']:.1f}s")

    # Rule c: Trust < theta (sweep on validation only)
    best_theta, best_val_f_beta, val_trust_metrics = tune_trust_threshold_on_validation(val_identities)
    print(f"  [Val] Trust Threshold: Best theta* = {best_theta:.4f} -> TPR={val_trust_metrics['tpr']:.4f}, FPR={val_trust_metrics['fpr']:.4f}, F_1.5={best_val_f_beta:.4f}, MedDelay={val_trust_metrics['median_delay']:.1f}s")

    # 8. Evaluate Rules on TEST Set ONCE
    print("\nEvaluating rules on TEST set...", flush=True)
    test_m1, _ = evaluate_consecutive_rule(test_identities, tau_s, tau_b, m=1)
    test_m2, _ = evaluate_consecutive_rule(test_identities, tau_s, tau_b, m=2)
    test_m3, _ = evaluate_consecutive_rule(test_identities, tau_s, tau_b, m=3)
    test_m5, _ = evaluate_consecutive_rule(test_identities, tau_s, tau_b, m=5)
    test_trust, _ = evaluate_trust_rule(test_identities, best_theta)

    print(f"  [Test] Guide D8 (m=1):        TPR={test_m1['tpr']:.4f}, FPR={test_m1['fpr']:.4f}, Prec={test_m1['precision']:.4f}, F_1.5={test_m1['f_beta']:.4f}, MedDelay={test_m1['median_delay']:.1f}s, P90Delay={test_m1['p90_delay']:.1f}s")
    print(f"  [Test] Consecutive m=2:       TPR={test_m2['tpr']:.4f}, FPR={test_m2['fpr']:.4f}, Prec={test_m2['precision']:.4f}, F_1.5={test_m2['f_beta']:.4f}, MedDelay={test_m2['median_delay']:.1f}s, P90Delay={test_m2['p90_delay']:.1f}s")
    print(f"  [Test] Consecutive m=3:       TPR={test_m3['tpr']:.4f}, FPR={test_m3['fpr']:.4f}, Prec={test_m3['precision']:.4f}, F_1.5={test_m3['f_beta']:.4f}, MedDelay={test_m3['median_delay']:.1f}s, P90Delay={test_m3['p90_delay']:.1f}s")
    print(f"  [Test] Consecutive m=5:       TPR={test_m5['tpr']:.4f}, FPR={test_m5['fpr']:.4f}, Prec={test_m5['precision']:.4f}, F_1.5={test_m5['f_beta']:.4f}, MedDelay={test_m5['median_delay']:.1f}s, P90Delay={test_m5['p90_delay']:.1f}s")
    print(f"  [Test] Trust < {best_theta:.3f}:       TPR={test_trust['tpr']:.4f}, FPR={test_trust['fpr']:.4f}, Prec={test_trust['precision']:.4f}, F_1.5={test_trust['f_beta']:.4f}, MedDelay={test_trust['median_delay']:.1f}s, P90Delay={test_trust['p90_delay']:.1f}s")

    # 9. Build and Save Comparison Table
    comparison_rows = [
        {
            "rule": "Guide_D8 (m=1)",
            "description": "Blacklist after 1 window with P_S >= tau_S or P_B >= tau_B",
            "parameter": "m=1",
            "val_tpr": round(val_m1["tpr"], 4),
            "val_fpr": round(val_m1["fpr"], 4),
            "val_precision": round(val_m1["precision"], 4),
            "val_f1": round(val_m1["f1"], 4),
            "val_f_beta": round(val_m1["f_beta"], 4),
            "val_median_delay": round(val_m1["median_delay"], 2),
            "test_tpr": round(test_m1["tpr"], 4),
            "test_fpr": round(test_m1["fpr"], 4),
            "test_precision": round(test_m1["precision"], 4),
            "test_f1": round(test_m1["f1"], 4),
            "test_f_beta": round(test_m1["f_beta"], 4),
            "test_median_delay": round(test_m1["median_delay"], 2),
            "test_p90_delay": round(test_m1["p90_delay"], 2),
        },
        {
            "rule": "Consecutive_m2",
            "description": "Blacklist after 2 consecutive alarming windows",
            "parameter": "m=2",
            "val_tpr": round(val_m2["tpr"], 4),
            "val_fpr": round(val_m2["fpr"], 4),
            "val_precision": round(val_m2["precision"], 4),
            "val_f1": round(val_m2["f1"], 4),
            "val_f_beta": round(val_m2["f_beta"], 4),
            "val_median_delay": round(val_m2["median_delay"], 2),
            "test_tpr": round(test_m2["tpr"], 4),
            "test_fpr": round(test_m2["fpr"], 4),
            "test_precision": round(test_m2["precision"], 4),
            "test_f1": round(test_m2["f1"], 4),
            "test_f_beta": round(test_m2["f_beta"], 4),
            "test_median_delay": round(test_m2["median_delay"], 2),
            "test_p90_delay": round(test_m2["p90_delay"], 2),
        },
        {
            "rule": "Consecutive_m3",
            "description": "Blacklist after 3 consecutive alarming windows",
            "parameter": "m=3",
            "val_tpr": round(val_m3["tpr"], 4),
            "val_fpr": round(val_m3["fpr"], 4),
            "val_precision": round(val_m3["precision"], 4),
            "val_f1": round(val_m3["f1"], 4),
            "val_f_beta": round(val_m3["f_beta"], 4),
            "val_median_delay": round(val_m3["median_delay"], 2),
            "test_tpr": round(test_m3["tpr"], 4),
            "test_fpr": round(test_m3["fpr"], 4),
            "test_precision": round(test_m3["precision"], 4),
            "test_f1": round(test_m3["f1"], 4),
            "test_f_beta": round(test_m3["f_beta"], 4),
            "test_median_delay": round(test_m3["median_delay"], 2),
            "test_p90_delay": round(test_m3["p90_delay"], 2),
        },
        {
            "rule": "Consecutive_m5",
            "description": "Blacklist after 5 consecutive alarming windows",
            "parameter": "m=5",
            "val_tpr": round(val_m5["tpr"], 4),
            "val_fpr": round(val_m5["fpr"], 4),
            "val_precision": round(val_m5["precision"], 4),
            "val_f1": round(val_m5["f1"], 4),
            "val_f_beta": round(val_m5["f_beta"], 4),
            "val_median_delay": round(val_m5["median_delay"], 2),
            "test_tpr": round(test_m5["tpr"], 4),
            "test_fpr": round(test_m5["fpr"], 4),
            "test_precision": round(test_m5["precision"], 4),
            "test_f1": round(test_m5["f1"], 4),
            "test_f_beta": round(test_m5["f_beta"], 4),
            "test_median_delay": round(test_m5["median_delay"], 2),
            "test_p90_delay": round(test_m5["p90_delay"], 2),
        },
        {
            "rule": "Trust_Threshold",
            "description": f"Blacklist when Trust < theta (theta* tuned on validation to max F_1.5)",
            "parameter": f"theta={best_theta:.4f}",
            "val_tpr": round(val_trust_metrics["tpr"], 4),
            "val_fpr": round(val_trust_metrics["fpr"], 4),
            "val_precision": round(val_trust_metrics["precision"], 4),
            "val_f1": round(val_trust_metrics["f1"], 4),
            "val_f_beta": round(best_val_f_beta, 4),
            "val_median_delay": round(val_trust_metrics["median_delay"], 2),
            "test_tpr": round(test_trust["tpr"], 4),
            "test_fpr": round(test_trust["fpr"], 4),
            "test_precision": round(test_trust["precision"], 4),
            "test_f1": round(test_trust["f1"], 4),
            "test_f_beta": round(test_trust["f_beta"], 4),
            "test_median_delay": round(test_trust["median_delay"], 2),
            "test_p90_delay": round(test_trust["p90_delay"], 2),
        },
    ]

    df_rules = pd.DataFrame(comparison_rows)
    rules_csv = RESULTS_DIR / "step12_blacklist_rules.csv"
    df_rules.to_csv(rules_csv, index=False)
    print(f"\nSaved rules comparison table to {rules_csv}", flush=True)

    # 10. Summary JSON
    summary_data = {
        "beta": 1.5,
        "tau_S": tau_s,
        "tau_B": tau_b,
        "val_theta_star": best_theta,
        "validation_groups_count": len(val_groups),
        "val_identities_count": len(val_identities),
        "test_identities_count": len(test_identities),
        "rules_comparison": comparison_rows,
    }
    summary_json_path = RESULTS_DIR / "step12_blacklist_summary.json"
    with open(summary_json_path, "w", encoding="utf-8") as f:
        json.dump(summary_data, f, indent=2)
    print(f"Saved summary JSON to {summary_json_path}", flush=True)

    elapsed = time.time() - t0_main
    print(f"Identity blacklisting analysis completed in {elapsed:.1f} s.", flush=True)


if __name__ == "__main__":
    main()
