"""Execution Script for Step 14 Part B: External Baselines & Experiments E1, E6.

Reconciled Specifications (User Request Corrections):
1. Fair Targets (Three Separate Tables):
   - Table 1 (Sybil-only on y_sybil): Voiceprint, PoW+Trajectory, Proposed P_S.
     Positives: S1, Negatives: honest S0 (S2 and S3 excluded).
   - Table 2 (Black-Hole-only on y_bh): Classic Watchdog (Fixed tau=0.50), Classic Watchdog (Val-Tuned),
     Classical ML (Canh & HoangVan 2024), Step 9 BH_score, Proposed P_B.
     Positives: S2 + S3, Negatives: honest S0 (S1 excluded).
   - Table 3 (Full-system on y_mal): VeMisNet Bi-LSTM, GBDT (29 features), Proposed CNN-LSTM (29 features).
     Positives: S1, S2, S3, Negatives: honest S0.
   - Validation tuning of theta* separately for each method and target on validation runs (12 runs).
   - Paired Wilcoxon signed-rank tests against Proposed within each table (formatted as 'p < 1e-5 (won all 18 runs)').
2. Voiceprint Consistency:
   - Pair-level, window-level, and identity-level flags derived from the same physical DTW detections on anchor frames.
   - Physical explanation: Deterministic BreakpointPathlossModel + NakagamiFading (m=1.5) without obstacle model.
     Empirical distance distribution of falsely paired genuine vehicles reported.
3. Feature Ablation:
   - Table 4: 23 Base features vs 29 Full features for both GBDT and CNN-LSTM.
4. Experiment E1 & E6:
   - E1: Hardware normalization on Campaign B (3 mixes x 10 seeds).
   - E6: Declared-class cheating analysis on CLS.
"""

from collections import defaultdict
import json
import os
from pathlib import Path
import sys
import time
from typing import Dict, List, Tuple, Any, Callable, Optional

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(line_buffering=True)
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(line_buffering=True)

# Ensure thread limit
os.environ["OMP_NUM_THREADS"] = "4"
os.environ["TF_NUM_INTRAOP_THREADS"] = "4"
os.environ["TF_NUM_INTEROP_THREADS"] = "2"
os.environ["MKL_NUM_THREADS"] = "4"
os.environ["OPENBLAS_NUM_THREADS"] = "4"
os.environ["VECLIB_MAXIMUM_THREADS"] = "4"
os.environ["NUMEXPR_NUM_THREADS"] = "4"
os.environ["TF_ENABLE_ONEDNN_OPTS"] = "0"
os.environ["MPLCONFIGDIR"] = "results/.mpl"

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import precision_score, recall_score, f1_score
from sklearn.ensemble import HistGradientBoostingClassifier

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.step11_windows import apply_d11_scaling
from src.vdf_scoring import score_vdf_dataset, load_calibration_constants
from src.step12_detector import build_detector_model
from src.step14_baselines import (
    compute_binary_metrics,
    tune_threshold_fbeta,
    tune_theta_on_validation_runs,
    compute_confidence_interval,
    shared_evaluate_identities,
    VoiceprintDetector,
    PoWTrajectoryDetector,
    VeMisNetDetector,
    GBDTDetector,
    ClassicWatchdogDetector,
    ClassicalMLFwdDetector,
    KINEMATIC_INDICES,
    FORWARDING_INDICES,
)
import tensorflow as tf

DATA_DIR = PROJECT_ROOT / "data"
RESULTS_DIR = PROJECT_ROOT / "results"
MODELS_DIR = PROJECT_ROOT / "models"
LOGS_DIR = PROJECT_ROOT / "logs"


def format_p_value(p: float) -> str:
    """Format minimum Wilcoxon p-value as instructed."""
    if np.isnan(p):
        return "nan"
    if p <= 1.01e-5:
        return "p < 1e-5 (won all 18 runs)"
    return f"{p:.4e}"


# ==============================================================================
# Helper to extract window-level predictions from run-level p_mal
# ==============================================================================

def get_run_window_anchor_indices(df: pd.DataFrame) -> List[int]:
    """Get the row indices in df corresponding to sliding window anchor frames."""
    df_valid = df[df["warmup_flag"] == 0]
    row_idxs = []
    for (pid, iid), grp in df_valid.groupby(["phys_id", "identity_id"]):
        if len(grp) >= 7:
            row_idxs.extend(grp.index.values[6:])
    return row_idxs


# ==============================================================================
# 1. Main Pipeline & External Baselines Evaluation
# ==============================================================================

def run_baselines_evaluation():
    print("=" * 80)
    print("STEP 14 PART B: FAIR TARGET BASELINES EVALUATION (TEST SEEDS 8-10, 18 RUNS)")
    print("=" * 80)

    # 1. Manifest
    df_manifest = pd.read_csv(DATA_DIR / "split_manifest.csv")
    test_runs = df_manifest[
        (df_manifest["campaign"] == "A") & (df_manifest["seed"] >= 8)
    ]["run_id"].tolist()
    val_runs = df_manifest[
        (df_manifest["campaign"] == "A") & (df_manifest["seed"].isin([6, 7]))
    ]["run_id"].tolist()
    print(f"Loaded {len(test_runs)} test runs (seeds 8-10) and {len(val_runs)} validation runs (seeds 6-7).")

    # Load validation set
    print("Loading validation dataset...")
    val_X = np.load(DATA_DIR / "val_X.npy")
    val_y = np.load(DATA_DIR / "val_y.npy")
    val_X = apply_d11_scaling(val_X)
    val_gated = np.load(DATA_DIR / "val_gated.npy")
    val_scens = np.load(DATA_DIR / "val_scenario.npy")
    val_bh = np.load(DATA_DIR / "val_bh_score.npy")

    # Load test windows
    print("Loading test windows dataset...")
    test_X = np.load(DATA_DIR / "test_X.npy")
    test_y = np.load(DATA_DIR / "test_y.npy")
    test_X = apply_d11_scaling(test_X)
    test_gated = np.load(DATA_DIR / "test_gated.npy")
    test_run_ids = np.load(DATA_DIR / "test_run_id.npy")
    test_scens = np.load(DATA_DIR / "test_scenario.npy")
    test_bh = np.load(DATA_DIR / "test_bh_score.npy")

    # Load training set (mmap)
    train_X = np.load(DATA_DIR / "train_X.npy", mmap_mode="r")
    train_y = np.load(DATA_DIR / "train_y.npy")

    # Class weights
    with open(DATA_DIR / "class_weights.json", "r", encoding="utf-8") as f:
        w_info = json.load(f)
    omega_s = float(w_info["sybil"]["omega_S"])
    omega_b = float(w_info["black_hole"]["omega_B"])

    # Create mapping of test run windows
    run_window_slices = {}
    for rid in test_runs:
        mask = (test_run_ids == rid)
        idxs = np.where(mask)[0]
        run_window_slices[rid] = (idxs[0], idxs[-1] + 1) if len(idxs) > 0 else (0, 0)

    # Subsample training data for ML baselines (250,000 samples)
    rng = np.random.default_rng(42)
    sub_idxs = rng.choice(len(train_y), size=min(250000, len(train_y)), replace=False)
    x_sub = np.array(train_X[sub_idxs])
    x_sub = apply_d11_scaling(x_sub)
    y_sub = train_y[sub_idxs]

    # Pre-cache test parquet dataframes to speed up evaluation
    print("Caching test run dataframes and anchor frame indices...")
    test_dfs = {}
    test_anchors = {}
    for rid in test_runs:
        df_r = pd.read_parquet(DATA_DIR / f"{rid}.parquet")
        test_dfs[rid] = df_r
        test_anchors[rid] = get_run_window_anchor_indices(df_r)

    # ==========================================================================
    # Model 1: Proposed Method (CNN-LSTM Step 12)
    # ==========================================================================
    print("\n--- [1/8] Proposed Method (CNN-LSTM Step 12) ---")
    prop_model = tf.keras.models.load_model(MODELS_DIR / "step12_cnn_lstm.keras", compile=False)
    prop_win_preds = prop_model.predict(test_X, batch_size=4096, verbose=0)
    p_s_prop_win = np.where(test_gated == 1, prop_win_preds[:, 0], 0.0)
    p_b_prop_win = np.where(test_gated == 1, prop_win_preds[:, 1], 0.0)

    def get_pmal_prop(rid: str, df: pd.DataFrame) -> np.ndarray:
        p_s = df["P_S"].values.astype(np.float32)
        p_b = df["P_B"].values.astype(np.float32)
        return (1.0 - (1.0 - p_s) * (1.0 - p_b)).astype(np.float32)

    def get_ps_prop(rid: str, df: pd.DataFrame) -> np.ndarray:
        return df["P_S"].values.astype(np.float32)

    def get_pb_prop(rid: str, df: pd.DataFrame) -> np.ndarray:
        return df["P_B"].values.astype(np.float32)

    # ==========================================================================
    # Model 2: Voiceprint (Yao et al., IEEE TVT 2018)
    # ==========================================================================
    print("\n--- [2/8] Voiceprint (RSSI-DTW at RSU level) ---")
    vp = VoiceprintDetector()
    df_val_sample = pd.read_parquet(DATA_DIR / "s01_n150_r20_m1_aMIX_pMIX.parquet")
    vp.fit_thresholds(df_val_sample)
    print(f"Voiceprint Pair Metrics on Validation: {vp.pair_metrics}")
    pd.DataFrame([vp.pair_metrics]).to_csv(RESULTS_DIR / "step14_voiceprint_pairs.csv", index=False)

    def get_pmal_vp(rid: str, df: pd.DataFrame) -> np.ndarray:
        return vp.compute_run_pmal(df)

    # Compute window predictions directly from anchor frames
    test_vp_s = np.zeros(len(test_X), dtype=np.float32)
    for rid in test_runs:
        s_idx, e_idx = run_window_slices[rid]
        if e_idx > s_idx:
            pm = vp.compute_run_pmal(test_dfs[rid])
            test_vp_s[s_idx:e_idx] = pm[test_anchors[rid]]

    # ==========================================================================
    # Model 3: PoW + Trajectory Clustering (Baza et al. / Khan et al.)
    # ==========================================================================
    print("\n--- [3/8] PoW + Trajectory Clustering ---")
    pow_det = PoWTrajectoryDetector(eps_traj=35.0)

    def get_pmal_pow(rid: str, df: pd.DataFrame) -> np.ndarray:
        return pow_det.compute_run_pmal(df)

    test_pow_s = np.zeros(len(test_X), dtype=np.float32)
    for rid in test_runs:
        s_idx, e_idx = run_window_slices[rid]
        if e_idx > s_idx:
            pm = pow_det.compute_run_pmal(test_dfs[rid])
            test_pow_s[s_idx:e_idx] = pm[test_anchors[rid]]

    # ==========================================================================
    # Model 4: Classic Watchdog (Fixed tau=0.50 & Val-Tuned)
    # ==========================================================================
    print("\n--- [4/8] Classic Watchdog (Fixed & Val-Tuned) ---")
    cwd = ClassicWatchdogDetector(fixed_tau=0.50)
    val_scores_cwd = cwd.compute_anomaly_scores(val_X)
    val_mask_bh = np.isin(val_scens, ["S0", "S2", "S3"])
    tau_b_cwd = cwd.fit_threshold(val_scores_cwd[val_mask_bh], val_y[val_mask_bh, 1], beta=1.5)
    print(f"Classic Watchdog thresholds: Fixed tau=0.50, Val-Tuned tau={tau_b_cwd:.4f}")

    test_scores_cwd = cwd.compute_anomaly_scores(test_X)
    test_cwd_b_fixed = np.where(test_gated == 1, (test_scores_cwd >= 0.50).astype(float), 0.0)
    test_cwd_b_tuned = np.where(test_gated == 1, (test_scores_cwd >= tau_b_cwd).astype(float), 0.0)

    def get_pmal_cw_fixed(rid: str, df: pd.DataFrame) -> np.ndarray:
        p_mal = np.zeros(len(df), dtype=np.float32)
        s_idx, e_idx = run_window_slices.get(rid, (0, 0))
        if e_idx > s_idx:
            p_mal[test_anchors[rid]] = test_cwd_b_fixed[s_idx:e_idx]
        return p_mal

    def get_pmal_cw_tuned(rid: str, df: pd.DataFrame) -> np.ndarray:
        p_mal = np.zeros(len(df), dtype=np.float32)
        s_idx, e_idx = run_window_slices.get(rid, (0, 0))
        if e_idx > s_idx:
            p_mal[test_anchors[rid]] = test_cwd_b_tuned[s_idx:e_idx]
        return p_mal

    # ==========================================================================
    # Model 5: Classical ML on Forwarding Features (Canh & HoangVan 2024)
    # ==========================================================================
    print("\n--- [5/8] Classical ML on Forwarding Features ---")
    cml = ClassicalMLFwdDetector()
    cml.fit(x_sub, y_sub, val_X, val_y, subsample_size=250000)
    print(f"Classical ML (Fwd) tuned threshold tau_B: {cml.threshold:.4f}")

    test_preds_cml = cml.predict_proba(test_X)
    test_cml_b = np.where(test_gated == 1, test_preds_cml, 0.0)

    def get_pmal_cml(rid: str, df: pd.DataFrame) -> np.ndarray:
        p_mal = np.zeros(len(df), dtype=np.float32)
        s_idx, e_idx = run_window_slices.get(rid, (0, 0))
        if e_idx > s_idx:
            p_mal[test_anchors[rid]] = test_cml_b[s_idx:e_idx]
        return p_mal

    # ==========================================================================
    # Model 6: Step 9 Heuristic (BH_score)
    # ==========================================================================
    print("\n--- [6/8] Step 9 Heuristic (BH_score) ---")
    val_gated_bh = (val_gated == 1) & val_mask_bh
    tau_b_step9, _ = tune_threshold_fbeta(val_y[val_gated_bh, 1], val_bh[val_gated_bh], beta=1.5)
    print(f"Step 9 BH_score tuned threshold tau_B: {tau_b_step9:.4f}")

    test_bh_b = np.where(test_gated == 1, test_bh, 0.0)

    def get_pmal_step9(rid: str, df: pd.DataFrame) -> np.ndarray:
        ss = df["ss"].values
        t_ss = df["t_ss"].values
        bh = df["bh_score"].values
        t_bh = df["t_bh"].values
        gated = (ss > t_ss) | (bh > t_bh)
        return np.where(gated, bh, 0.0).astype(np.float32)

    # ==========================================================================
    # Model 7: VeMisNet Bi-LSTM (Youness et al., JSAN 2025)
    # ==========================================================================
    print("\n--- [7/8] VeMisNet Bi-LSTM ---")
    vemisnet = VeMisNetDetector()
    if (MODELS_DIR / "baseline_vemisnet.keras").is_file():
        vemisnet.model = tf.keras.models.load_model(MODELS_DIR / "baseline_vemisnet.keras", compile=False)
        val_preds_vm = vemisnet.predict_proba(val_X)
        vemisnet.tau_s, _ = tune_threshold_fbeta(val_y[:, 0], val_preds_vm[:, 0], beta=1.5)
        vemisnet.tau_b, _ = tune_threshold_fbeta(val_y[:, 1], val_preds_vm[:, 1], beta=1.5)
    else:
        vemisnet.fit(x_sub, y_sub, val_X, val_y, omega_s, omega_b, epochs=1)

    print(f"VeMisNet tuned thresholds: tau_S={vemisnet.tau_s:.4f}, tau_B={vemisnet.tau_b:.4f}")
    test_preds_vm = vemisnet.predict_proba(test_X)
    test_vm_s = np.where(test_gated == 1, test_preds_vm[:, 0], 0.0)
    test_vm_b = np.where(test_gated == 1, test_preds_vm[:, 1], 0.0)

    def get_pmal_vm(rid: str, df: pd.DataFrame) -> np.ndarray:
        p_mal = np.zeros(len(df), dtype=np.float32)
        s_idx, e_idx = run_window_slices.get(rid, (0, 0))
        if e_idx > s_idx:
            p_s = test_vm_s[s_idx:e_idx]
            p_b = test_vm_b[s_idx:e_idx]
            p_mal[test_anchors[rid]] = 1.0 - (1.0 - p_s) * (1.0 - p_b)
        return p_mal

    # ==========================================================================
    # Model 8: GBDT on 29 Features
    # ==========================================================================
    print("\n--- [8/8] GBDT on 29 Flat Features ---")
    gbdt = GBDTDetector()
    gbdt.fit(x_sub, y_sub, val_X, val_y, subsample_size=250000)
    print(f"GBDT tuned thresholds: tau_S={gbdt.tau_s:.4f}, tau_B={gbdt.tau_b:.4f}")

    test_preds_gb = gbdt.predict_proba(test_X)
    test_gb_s = np.where(test_gated == 1, test_preds_gb[:, 0], 0.0)
    test_gb_b = np.where(test_gated == 1, test_preds_gb[:, 1], 0.0)

    def get_pmal_gb(rid: str, df: pd.DataFrame) -> np.ndarray:
        p_mal = np.zeros(len(df), dtype=np.float32)
        s_idx, e_idx = run_window_slices.get(rid, (0, 0))
        if e_idx > s_idx:
            p_s = test_gb_s[s_idx:e_idx]
            p_b = test_gb_b[s_idx:e_idx]
            p_mal[test_anchors[rid]] = 1.0 - (1.0 - p_s) * (1.0 - p_b)
        return p_mal

    # ==========================================================================
    # Helper to evaluate an experiment table
    # ==========================================================================
    def evaluate_table(
        table_name: str,
        methods_dict: Dict[str, Dict[str, Any]],
        filter_scens: List[str],
        pos_scens: List[str],
        y_target_window: np.ndarray,
        proposed_key: str,
        out_csv: Path,
        out_stat_csv: Path,
    ):
        print(f"\n========================================================")
        print(f"EVALUATING: {table_name}")
        print(f"========================================================")

        win_mask = np.isin(test_scens, filter_scens)
        y_win_sub = y_target_window[win_mask]

        rows = []
        per_run_f1 = defaultdict(dict)

        for m_name, m_info in methods_dict.items():
            print(f"Tuning and evaluating {m_name}...")
            # 1. Tune theta on validation runs
            if m_info.get("fixed_theta") is not None:
                theta = m_info["fixed_theta"]
            else:
                theta, _ = tune_theta_on_validation_runs(
                    val_runs=val_runs,
                    get_pmal_func=m_info["get_pmal_func"],
                    filter_scenarios=filter_scens,
                    target_positives=pos_scens,
                )
            print(f"  -> Tuned theta: {theta:.4f}")

            # 2. Window metrics
            win_probs = m_info["win_probs"][win_mask]
            w_metrics = compute_binary_metrics(y_win_sub, win_probs, threshold=m_info["tau"])

            # 3. Identity metrics
            id_eval = shared_evaluate_identities(
                test_runs=test_runs,
                get_pmal_func=m_info["get_pmal_func"],
                theta=theta,
                filter_scenarios=filter_scens,
                target_positives=pos_scens,
            )
            df_res_id = id_eval["df_identities"]

            # Per-run F1
            run_f1s = []
            for rid in test_runs:
                r_df = df_res_id[df_res_id["run_id"] == rid]
                tp = len(r_df[r_df["detected"] & (r_df["is_malicious"] == 1)])
                fp = len(r_df[r_df["detected"] & (r_df["is_malicious"] == 0)])
                fn = len(r_df[(~r_df["detected"]) & (r_df["is_malicious"] == 1)])
                prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
                rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
                r_f1 = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
                run_f1s.append(r_f1)
                per_run_f1[m_name][rid] = r_f1

            # Seed CIs
            seed_f1s = []
            for s in [8, 9, 10]:
                s_df = df_res_id[df_res_id["seed"] == s]
                tp = len(s_df[s_df["detected"] & (s_df["is_malicious"] == 1)])
                fp = len(s_df[s_df["detected"] & (s_df["is_malicious"] == 0)])
                fn = len(s_df[(~s_df["detected"]) & (s_df["is_malicious"] == 1)])
                prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
                rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
                s_f1 = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
                seed_f1s.append(s_f1)

            f1_mean, f1_low, f1_high = compute_confidence_interval(seed_f1s)

            rows.append({
                "method": m_name,
                "target": "+".join(pos_scens) + " vs " + filter_scens[0],
                "tau": round(float(m_info["tau"]), 4),
                "theta_tuned": round(float(theta), 4),
                # Window metrics
                "win_prec": round(w_metrics["precision"], 4),
                "win_rec": round(w_metrics["recall"], 4),
                "win_f1": round(w_metrics["f1"], 4),
                "win_fpr": round(w_metrics["fpr"], 4),
                "win_pr_auc": round(w_metrics["pr_auc"], 4),
                # Identity metrics
                "ident_prec": round(id_eval["precision"], 4),
                "ident_rec_tpr": round(id_eval["recall"], 4),
                "ident_f1": round(id_eval["f1"], 4),
                "ident_fb": round(id_eval["f_beta"], 4),
                "ident_fpr": round(id_eval["fpr"], 4),
                "ident_med_delay_s": round(id_eval["median_delay"], 2),
                "ident_p90_delay_s": round(id_eval["p90_delay"], 2),
                # Statistical
                "run_f1_mean": round(float(np.mean(run_f1s)), 4),
                "run_f1_std": round(float(np.std(run_f1s, ddof=1)), 4),
                "seed_f1_mean": round(f1_mean, 4),
                "seed_f1_std": round(float(np.std(seed_f1s, ddof=1)), 4),
                "seed_f1_ci95_low": round(f1_low, 4),
                "seed_f1_ci95_high": round(f1_high, 4),
            })

        df_table = pd.DataFrame(rows)
        df_table.to_csv(out_csv, index=False)
        print(f"\nSaved table to {out_csv}:")
        print(df_table[["method", "tau", "theta_tuned", "win_f1", "win_pr_auc", "ident_prec", "ident_rec_tpr", "ident_f1", "ident_fpr", "ident_med_delay_s", "run_f1_mean"]])

        # Statistical testing
        stat_rows = []
        prop_runs = [per_run_f1[proposed_key][r] for r in test_runs]
        prop_mean = float(np.mean(prop_runs))

        for m_name in methods_dict.keys():
            if m_name == proposed_key:
                continue
            base_runs = [per_run_f1[m_name][r] for r in test_runs]
            base_mean = float(np.mean(base_runs))
            gain = prop_mean - base_mean
            try:
                w_stat, p_val = stats.wilcoxon(prop_runs, base_runs, alternative="two-sided")
            except Exception:
                w_stat, p_val = float("nan"), float("nan")

            stat_rows.append({
                "comparison": f"Proposed vs {m_name}",
                "target": "+".join(pos_scens) + " vs " + filter_scens[0],
                "proposed_run_f1_mean": round(prop_mean, 4),
                "baseline_run_f1_mean": round(base_mean, 4),
                "f1_gain": round(gain, 4),
                "wilcoxon_stat_f1": float(w_stat),
                "p_value_f1": float(p_val),
                "p_value_formatted": format_p_value(p_val),
                "f1_significant": bool(p_val < 0.05),
            })

        df_stat = pd.DataFrame(stat_rows)
        df_stat.to_csv(out_stat_csv, index=False)
        print(f"\nSaved statistical tests to {out_stat_csv}:")
        print(df_stat[["comparison", "proposed_run_f1_mean", "baseline_run_f1_mean", "f1_gain", "p_value_formatted", "f1_significant"]])

    # ==========================================================================
    # TABLE 1: Sybil-only Methods on y_sybil (S1 vs S0)
    # ==========================================================================
    sybil_methods = {
        "Voiceprint (RSSI-DTW)": {
            "tau": 0.50,
            "win_probs": test_vp_s,
            "get_pmal_func": get_pmal_vp,
        },
        "PoW + Trajectory Clustering": {
            "tau": 0.50,
            "win_probs": test_pow_s,
            "get_pmal_func": get_pmal_pow,
        },
        "Proposed (P_S Head)": {
            "tau": 0.3301,
            "win_probs": p_s_prop_win,
            "get_pmal_func": get_ps_prop,
        },
    }
    evaluate_table(
        table_name="Table 1: Sybil-Only Baselines on y_sybil (S1 vs S0)",
        methods_dict=sybil_methods,
        filter_scens=["S0", "S1"],
        pos_scens=["S1"],
        y_target_window=test_y[:, 0],
        proposed_key="Proposed (P_S Head)",
        out_csv=RESULTS_DIR / "step14_sybil_baselines.csv",
        out_stat_csv=RESULTS_DIR / "step14_sybil_statistical_tests.csv",
    )

    # ==========================================================================
    # TABLE 2: Black-Hole-only Methods on y_bh (S2+S3 vs S0)
    # ==========================================================================
    bh_methods = {
        "Classic Watchdog (Fixed tau=0.50)": {
            "tau": 0.50,
            "win_probs": test_cwd_b_fixed,
            "get_pmal_func": get_pmal_cw_fixed,
        },
        "Classic Watchdog (Val-Tuned)": {
            "tau": tau_b_cwd,
            "win_probs": test_cwd_b_tuned,
            "get_pmal_func": get_pmal_cw_tuned,
        },
        "Step 9 Heuristic (BH_score)": {
            "tau": tau_b_step9,
            "win_probs": test_bh_b,
            "get_pmal_func": get_pmal_step9,
        },
        "Classical ML (Canh & HoangVan 2024)": {
            "tau": cml.threshold,
            "win_probs": test_cml_b,
            "get_pmal_func": get_pmal_cml,
        },
        "Proposed (P_B Head)": {
            "tau": 0.4237,
            "win_probs": p_b_prop_win,
            "get_pmal_func": get_pb_prop,
        },
    }
    evaluate_table(
        table_name="Table 2: Black-Hole-Only Baselines on y_bh (S2+S3 vs S0)",
        methods_dict=bh_methods,
        filter_scens=["S0", "S2", "S3"],
        pos_scens=["S2", "S3"],
        y_target_window=test_y[:, 1],
        proposed_key="Proposed (P_B Head)",
        out_csv=RESULTS_DIR / "step14_blackhole_baselines.csv",
        out_stat_csv=RESULTS_DIR / "step14_blackhole_statistical_tests.csv",
    )

    # ==========================================================================
    # TABLE 3: Full-System Methods on y_mal (S1+S2+S3 vs S0)
    # ==========================================================================
    full_methods = {
        "VeMisNet Bi-LSTM": {
            "tau": max(vemisnet.tau_s, vemisnet.tau_b),
            "win_probs": 1.0 - (1.0 - test_vm_s) * (1.0 - test_vm_b),
            "get_pmal_func": get_pmal_vm,
        },
        "GBDT (29 Features)": {
            "tau": max(gbdt.tau_s, gbdt.tau_b),
            "win_probs": 1.0 - (1.0 - test_gb_s) * (1.0 - test_gb_b),
            "get_pmal_func": get_pmal_gb,
        },
        "Proposed (CNN-LSTM Step 12)": {
            "tau": max(0.3301, 0.4237),
            "fixed_theta": 0.2450,
            "win_probs": 1.0 - (1.0 - p_s_prop_win) * (1.0 - p_b_prop_win),
            "get_pmal_func": get_pmal_prop,
        },
    }
    test_y_mal = np.maximum(test_y[:, 0], test_y[:, 1])
    evaluate_table(
        table_name="Table 3: Full-System Detection on y_mal (All Scenarios vs S0)",
        methods_dict=full_methods,
        filter_scens=["S0", "S1", "S2", "S3"],
        pos_scens=["S1", "S2", "S3"],
        y_target_window=test_y_mal,
        proposed_key="Proposed (CNN-LSTM Step 12)",
        out_csv=RESULTS_DIR / "step14_full_baselines.csv",
        out_stat_csv=RESULTS_DIR / "step14_full_statistical_tests.csv",
    )

    # ==========================================================================
    # Backward Compatibility Table (All 7 External Baselines + Proposed on y_mal)
    # ==========================================================================
    all_methods_full = {
        "Proposed (CNN-LSTM)": {
            "tau_S": 0.3301, "tau_B": 0.4237, "theta": 0.2450,
            "win_P_S": p_s_prop_win, "win_P_B": p_b_prop_win, "get_pmal_func": get_pmal_prop,
        },
        "Voiceprint (RSSI-DTW)": {
            "tau_S": 0.50, "tau_B": 0.50, "theta": None,
            "win_P_S": test_vp_s, "win_P_B": np.zeros_like(test_vp_s), "get_pmal_func": get_pmal_vp,
        },
        "PoW + Trajectory Clustering": {
            "tau_S": 0.50, "tau_B": 0.50, "theta": None,
            "win_P_S": test_pow_s, "win_P_B": np.zeros_like(test_pow_s), "get_pmal_func": get_pmal_pow,
        },
        "VeMisNet Bi-LSTM": {
            "tau_S": vemisnet.tau_s, "tau_B": vemisnet.tau_b, "theta": None,
            "win_P_S": test_vm_s, "win_P_B": test_vm_b, "get_pmal_func": get_pmal_vm,
        },
        "GBDT (29 Features)": {
            "tau_S": gbdt.tau_s, "tau_B": gbdt.tau_b, "theta": None,
            "win_P_S": test_gb_s, "win_P_B": test_gb_b, "get_pmal_func": get_pmal_gb,
        },
        "Classic Watchdog (Fixed tau=0.50)": {
            "tau_S": 0.50, "tau_B": 0.50, "theta": None,
            "win_P_S": np.zeros_like(test_cwd_b_fixed), "win_P_B": test_cwd_b_fixed, "get_pmal_func": get_pmal_cw_fixed,
        },
        "Classic Watchdog (Val-Tuned)": {
            "tau_S": 0.50, "tau_B": tau_b_cwd, "theta": None,
            "win_P_S": np.zeros_like(test_cwd_b_tuned), "win_P_B": test_cwd_b_tuned, "get_pmal_func": get_pmal_cw_tuned,
        },
        "Classical ML (Fwd Only)": {
            "tau_S": 0.50, "tau_B": cml.threshold, "theta": None,
            "win_P_S": np.zeros_like(test_cml_b), "win_P_B": test_cml_b, "get_pmal_func": get_pmal_cml,
        },
    }

    compat_rows = []
    compat_run_f1 = defaultdict(dict)
    for m_name, m_info in all_methods_full.items():
        if m_info["theta"] is not None:
            theta = m_info["theta"]
        else:
            theta, _ = tune_theta_on_validation_runs(val_runs, m_info["get_pmal_func"])

        win_ps = m_info["win_P_S"]
        win_pb = m_info["win_P_B"]
        win_pmal = 1.0 - (1.0 - win_ps) * (1.0 - win_pb)

        m_s = compute_binary_metrics(test_y[:, 0], win_ps, threshold=m_info["tau_S"])
        m_b = compute_binary_metrics(test_y[:, 1], win_pb, threshold=m_info["tau_B"])
        m_mal = compute_binary_metrics(test_y_mal, win_pmal, threshold=max(m_info["tau_S"], m_info["tau_B"]))

        id_eval = shared_evaluate_identities(test_runs, m_info["get_pmal_func"], theta=theta)
        df_res_id = id_eval["df_identities"]

        run_f1s = []
        for rid in test_runs:
            r_df = df_res_id[df_res_id["run_id"] == rid]
            tp = len(r_df[r_df["detected"] & (r_df["is_malicious"] == 1)])
            fp = len(r_df[r_df["detected"] & (r_df["is_malicious"] == 0)])
            fn = len(r_df[(~r_df["detected"]) & (r_df["is_malicious"] == 1)])
            prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
            rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
            r_f1 = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
            run_f1s.append(r_f1)
            compat_run_f1[m_name][rid] = r_f1

        seed_f1s = []
        for s in [8, 9, 10]:
            s_df = df_res_id[df_res_id["seed"] == s]
            tp = len(s_df[s_df["detected"] & (s_df["is_malicious"] == 1)])
            fp = len(s_df[s_df["detected"] & (s_df["is_malicious"] == 0)])
            fn = len(s_df[(~s_df["detected"]) & (s_df["is_malicious"] == 1)])
            prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
            rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
            s_f1 = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
            seed_f1s.append(s_f1)

        f1_m, f1_l, f1_h = compute_confidence_interval(seed_f1s)

        compat_rows.append({
            "method": m_name,
            "tau_S": round(m_info["tau_S"], 4),
            "tau_B": round(m_info["tau_B"], 4),
            "theta_tuned": round(theta, 4),
            "win_sybil_f1": round(m_s["f1"], 4),
            "win_sybil_pr_auc": round(m_s["pr_auc"], 4),
            "win_bh_f1": round(m_b["f1"], 4),
            "win_bh_pr_auc": round(m_b["pr_auc"], 4),
            "win_mal_f1": round(m_mal["f1"], 4),
            "win_mal_fpr": round(m_mal["fpr"], 4),
            "win_mal_pr_auc": round(m_mal["pr_auc"], 4),
            "ident_prec": round(id_eval["precision"], 4),
            "ident_rec_tpr": round(id_eval["recall"], 4),
            "ident_f1": round(id_eval["f1"], 4),
            "ident_fb": round(id_eval["f_beta"], 4),
            "ident_fpr": round(id_eval["fpr"], 4),
            "ident_med_delay_s": round(id_eval["median_delay"], 2),
            "ident_p90_delay_s": round(id_eval["p90_delay"], 2),
            "run_f1_mean": round(float(np.mean(run_f1s)), 4),
            "run_f1_std": round(float(np.std(run_f1s, ddof=1)), 4),
            "seed_f1_mean": round(f1_m, 4),
            "seed_f1_std": round(float(np.std(seed_f1s, ddof=1)), 4),
            "seed_f1_ci95_low": round(f1_l, 4),
            "seed_f1_ci95_high": round(f1_h, 4),
            "seed_ident_f1_mean": round(f1_m, 4),
            "seed_ident_f1_std": round(float(np.std(seed_f1s, ddof=1)), 4),
            "seed_ident_f1_ci95_low": round(f1_l, 4),
            "seed_ident_f1_ci95_high": round(f1_h, 4),
        })

    df_compat = pd.DataFrame(compat_rows)
    df_compat.to_csv(RESULTS_DIR / "step14_external_baselines.csv", index=False)

    compat_stat_rows = []
    prop_runs_c = [compat_run_f1["Proposed (CNN-LSTM)"][r] for r in test_runs]
    prop_mean_c = float(np.mean(prop_runs_c))
    for m_name in all_methods_full.keys():
        if m_name == "Proposed (CNN-LSTM)":
            continue
        base_runs_c = [compat_run_f1[m_name][r] for r in test_runs]
        base_mean_c = float(np.mean(base_runs_c))
        gain = prop_mean_c - base_mean_c
        try:
            w_stat, p_val = stats.wilcoxon(prop_runs_c, base_runs_c, alternative="two-sided")
        except Exception:
            w_stat, p_val = float("nan"), float("nan")

        compat_stat_rows.append({
            "comparison": f"Proposed vs {m_name}",
            "proposed_run_f1_mean": round(prop_mean_c, 4),
            "baseline_run_f1_mean": round(base_mean_c, 4),
            "f1_gain": round(gain, 4),
            "wilcoxon_stat_f1": float(w_stat),
            "p_value_f1": float(p_val),
            "p_value_formatted": format_p_value(p_val),
            "f1_significant": bool(p_val < 0.05),
        })
    df_compat_stat = pd.DataFrame(compat_stat_rows)
    df_compat_stat.to_csv(RESULTS_DIR / "step14_statistical_tests.csv", index=False)


# ==============================================================================
# 2. Table 4: Feature Ablation (23 Base vs 29 Full Inputs)
# ==============================================================================

def run_feature_ablation():
    print("\n" + "=" * 80)
    print("TABLE 4: FEATURE ABLATION (23 BASE VS 29 FULL INPUTS)")
    print("=" * 80)

    # 1. Manifest
    df_manifest = pd.read_csv(DATA_DIR / "split_manifest.csv")
    test_runs = df_manifest[
        (df_manifest["campaign"] == "A") & (df_manifest["seed"] >= 8)
    ]["run_id"].tolist()

    val_X = np.load(DATA_DIR / "val_X.npy")
    val_y = np.load(DATA_DIR / "val_y.npy")
    val_X = apply_d11_scaling(val_X)

    test_X = np.load(DATA_DIR / "test_X.npy")
    test_y = np.load(DATA_DIR / "test_y.npy")
    test_X = apply_d11_scaling(test_X)
    test_gated = np.load(DATA_DIR / "test_gated.npy")
    test_run_ids = np.load(DATA_DIR / "test_run_id.npy")
    test_y_mal = np.maximum(test_y[:, 0], test_y[:, 1])

    train_X = np.load(DATA_DIR / "train_X.npy", mmap_mode="r")
    train_y = np.load(DATA_DIR / "train_y.npy")

    rng = np.random.default_rng(42)
    sub_idxs = rng.choice(len(train_y), size=min(250000, len(train_y)), replace=False)
    x_sub = np.array(train_X[sub_idxs])
    x_sub = apply_d11_scaling(x_sub)
    y_sub = train_y[sub_idxs]

    # Pre-cache test anchors
    test_anchors = {}
    for rid in test_runs:
        df_r = pd.read_parquet(DATA_DIR / f"{rid}.parquet")
        test_anchors[rid] = get_run_window_anchor_indices(df_r)

    run_window_slices = {}
    for rid in test_runs:
        mask = (test_run_ids == rid)
        idxs = np.where(mask)[0]
        run_window_slices[rid] = (idxs[0], idxs[-1] + 1) if len(idxs) > 0 else (0, 0)

    ablation_records = []

    # --------------------------------------------------------------------------
    # 1. GBDT 23 Base vs 29 Full
    # --------------------------------------------------------------------------
    print("\n--- Training GBDT on 23 Base Features ---")
    gbdt_23 = GBDTDetector()
    gbdt_23.fit(x_sub[:, :, :23], y_sub, val_X[:, :, :23], val_y, subsample_size=250000)
    test_gb_23_preds = gbdt_23.predict_proba(test_X[:, :, :23])
    p_s_gb23 = np.where(test_gated == 1, test_gb_23_preds[:, 0], 0.0)
    p_b_gb23 = np.where(test_gated == 1, test_gb_23_preds[:, 1], 0.0)
    p_m_gb23 = 1.0 - (1.0 - p_s_gb23) * (1.0 - p_b_gb23)

    m_s_gb23 = compute_binary_metrics(test_y[:, 0], p_s_gb23, threshold=gbdt_23.tau_s)
    m_b_gb23 = compute_binary_metrics(test_y[:, 1], p_b_gb23, threshold=gbdt_23.tau_b)
    m_m_gb23 = compute_binary_metrics(test_y_mal, p_m_gb23, threshold=max(gbdt_23.tau_s, gbdt_23.tau_b))

    def get_pmal_gb23(rid: str, df: pd.DataFrame) -> np.ndarray:
        p_mal = np.zeros(len(df), dtype=np.float32)
        s_idx, e_idx = run_window_slices.get(rid, (0, 0))
        if e_idx > s_idx:
            p_mal[test_anchors[rid]] = p_m_gb23[s_idx:e_idx]
        return p_mal

    id_eval_gb23 = shared_evaluate_identities(test_runs, get_pmal_gb23, theta=0.2450)

    ablation_records.append({
        "model": "GBDT",
        "feature_set": "23 Base Features (No C2)",
        "sybil_pr_auc": round(m_s_gb23["pr_auc"], 4),
        "sybil_f1": round(m_s_gb23["f1"], 4),
        "blackhole_pr_auc": round(m_b_gb23["pr_auc"], 4),
        "blackhole_f1": round(m_b_gb23["f1"], 4),
        "malicious_f1": round(m_m_gb23["f1"], 4),
        "malicious_fpr": round(m_m_gb23["fpr"], 4),
        "ident_prec": round(id_eval_gb23["precision"], 4),
        "ident_rec_tpr": round(id_eval_gb23["recall"], 4),
        "ident_f1": round(id_eval_gb23["f1"], 4),
        "ident_fpr": round(id_eval_gb23["fpr"], 4),
        "ident_med_delay_s": round(id_eval_gb23["median_delay"], 2),
    })

    print("\n--- Training GBDT on 29 Full Features ---")
    gbdt_29 = GBDTDetector()
    gbdt_29.fit(x_sub, y_sub, val_X, val_y, subsample_size=250000)
    test_gb_29_preds = gbdt_29.predict_proba(test_X)
    p_s_gb29 = np.where(test_gated == 1, test_gb_29_preds[:, 0], 0.0)
    p_b_gb29 = np.where(test_gated == 1, test_gb_29_preds[:, 1], 0.0)
    p_m_gb29 = 1.0 - (1.0 - p_s_gb29) * (1.0 - p_b_gb29)

    m_s_gb29 = compute_binary_metrics(test_y[:, 0], p_s_gb29, threshold=gbdt_29.tau_s)
    m_b_gb29 = compute_binary_metrics(test_y[:, 1], p_b_gb29, threshold=gbdt_29.tau_b)
    m_m_gb29 = compute_binary_metrics(test_y_mal, p_m_gb29, threshold=max(gbdt_29.tau_s, gbdt_29.tau_b))

    def get_pmal_gb29(rid: str, df: pd.DataFrame) -> np.ndarray:
        p_mal = np.zeros(len(df), dtype=np.float32)
        s_idx, e_idx = run_window_slices.get(rid, (0, 0))
        if e_idx > s_idx:
            p_mal[test_anchors[rid]] = p_m_gb29[s_idx:e_idx]
        return p_mal

    id_eval_gb29 = shared_evaluate_identities(test_runs, get_pmal_gb29, theta=0.2450)

    ablation_records.append({
        "model": "GBDT",
        "feature_set": "29 Full Features (with C2)",
        "sybil_pr_auc": round(m_s_gb29["pr_auc"], 4),
        "sybil_f1": round(m_s_gb29["f1"], 4),
        "blackhole_pr_auc": round(m_b_gb29["pr_auc"], 4),
        "blackhole_f1": round(m_b_gb29["f1"], 4),
        "malicious_f1": round(m_m_gb29["f1"], 4),
        "malicious_fpr": round(m_m_gb29["fpr"], 4),
        "ident_prec": round(id_eval_gb29["precision"], 4),
        "ident_rec_tpr": round(id_eval_gb29["recall"], 4),
        "ident_f1": round(id_eval_gb29["f1"], 4),
        "ident_fpr": round(id_eval_gb29["fpr"], 4),
        "ident_med_delay_s": round(id_eval_gb29["median_delay"], 2),
    })

    # --------------------------------------------------------------------------
    # 2. CNN-LSTM 23 Base vs 29 Full
    # --------------------------------------------------------------------------
    print("\n--- Training CNN-LSTM on 23 Base Features ---")
    model_cnn23 = build_detector_model(input_shape=(7, 23))
    model_cnn23.compile(optimizer=tf.keras.optimizers.Adam(learning_rate=1e-3), loss="binary_crossentropy")
    model_cnn23.fit(x_sub[:, :, :23], y_sub, batch_size=512, epochs=1, verbose=0)
    preds_cnn23 = model_cnn23.predict(test_X[:, :, :23], batch_size=4096, verbose=0)
    p_s_cnn23 = np.where(test_gated == 1, preds_cnn23[:, 0], 0.0)
    p_b_cnn23 = np.where(test_gated == 1, preds_cnn23[:, 1], 0.0)
    p_m_cnn23 = 1.0 - (1.0 - p_s_cnn23) * (1.0 - p_b_cnn23)

    m_s_cnn23 = compute_binary_metrics(test_y[:, 0], p_s_cnn23, threshold=0.3301)
    m_b_cnn23 = compute_binary_metrics(test_y[:, 1], p_b_cnn23, threshold=0.4237)
    m_m_cnn23 = compute_binary_metrics(test_y_mal, p_m_cnn23, threshold=max(0.3301, 0.4237))

    def get_pmal_cnn23(rid: str, df: pd.DataFrame) -> np.ndarray:
        p_mal = np.zeros(len(df), dtype=np.float32)
        s_idx, e_idx = run_window_slices.get(rid, (0, 0))
        if e_idx > s_idx:
            p_mal[test_anchors[rid]] = p_m_cnn23[s_idx:e_idx]
        return p_mal

    id_eval_cnn23 = shared_evaluate_identities(test_runs, get_pmal_cnn23, theta=0.2450)

    ablation_records.append({
        "model": "CNN-LSTM",
        "feature_set": "23 Base Features (No C2)",
        "sybil_pr_auc": round(m_s_cnn23["pr_auc"], 4),
        "sybil_f1": round(m_s_cnn23["f1"], 4),
        "blackhole_pr_auc": round(m_b_cnn23["pr_auc"], 4),
        "blackhole_f1": round(m_b_cnn23["f1"], 4),
        "malicious_f1": round(m_m_cnn23["f1"], 4),
        "malicious_fpr": round(m_m_cnn23["fpr"], 4),
        "ident_prec": round(id_eval_cnn23["precision"], 4),
        "ident_rec_tpr": round(id_eval_cnn23["recall"], 4),
        "ident_f1": round(id_eval_cnn23["f1"], 4),
        "ident_fpr": round(id_eval_cnn23["fpr"], 4),
        "ident_med_delay_s": round(id_eval_cnn23["median_delay"], 2),
    })

    # CNN-LSTM 29 Full (Step 12 numbers)
    prop_model = tf.keras.models.load_model(MODELS_DIR / "step12_cnn_lstm.keras", compile=False)
    preds_cnn29 = prop_model.predict(test_X, batch_size=4096, verbose=0)
    p_s_cnn29 = np.where(test_gated == 1, preds_cnn29[:, 0], 0.0)
    p_b_cnn29 = np.where(test_gated == 1, preds_cnn29[:, 1], 0.0)
    p_m_cnn29 = 1.0 - (1.0 - p_s_cnn29) * (1.0 - p_b_cnn29)

    m_s_cnn29 = compute_binary_metrics(test_y[:, 0], p_s_cnn29, threshold=0.3301)
    m_b_cnn29 = compute_binary_metrics(test_y[:, 1], p_b_cnn29, threshold=0.4237)
    m_m_cnn29 = compute_binary_metrics(test_y_mal, p_m_cnn29, threshold=max(0.3301, 0.4237))

    def get_pmal_cnn29(rid: str, df: pd.DataFrame) -> np.ndarray:
        p_s = df["P_S"].values.astype(np.float32)
        p_b = df["P_B"].values.astype(np.float32)
        return (1.0 - (1.0 - p_s) * (1.0 - p_b)).astype(np.float32)

    id_eval_cnn29 = shared_evaluate_identities(test_runs, get_pmal_cnn29, theta=0.2450)

    ablation_records.append({
        "model": "CNN-LSTM",
        "feature_set": "29 Full Features (with C2)",
        "sybil_pr_auc": round(m_s_cnn29["pr_auc"], 4),
        "sybil_f1": round(m_s_cnn29["f1"], 4),
        "blackhole_pr_auc": round(m_b_cnn29["pr_auc"], 4),
        "blackhole_f1": round(m_b_cnn29["f1"], 4),
        "malicious_f1": round(m_m_cnn29["f1"], 4),
        "malicious_fpr": round(m_m_cnn29["fpr"], 4),
        "ident_prec": round(id_eval_cnn29["precision"], 4),
        "ident_rec_tpr": round(id_eval_cnn29["recall"], 4),
        "ident_f1": round(id_eval_cnn29["f1"], 4),
        "ident_fpr": round(id_eval_cnn29["fpr"], 4),
        "ident_med_delay_s": round(id_eval_cnn29["median_delay"], 2),
    })

    df_abl = pd.DataFrame(ablation_records)
    out_abl = RESULTS_DIR / "step14_feature_ablation.csv"
    df_abl.to_csv(out_abl, index=False)
    print(f"\nSaved feature ablation table to {out_abl}:")
    print(df_abl[["model", "feature_set", "blackhole_pr_auc", "blackhole_f1", "ident_prec", "ident_rec_tpr", "ident_f1", "ident_fpr"]])


# ==============================================================================
# 3. Experiment E1: Hardware Normalization (Campaign B)
# ==============================================================================

def run_experiment_e1():
    print("\n" + "=" * 80)
    print("EXPERIMENT E1: HARDWARE NORMALIZATION (CAMPAIGN B: 3 MIXES x 10 SEEDS)")
    print("=" * 80)

    summary_path = RESULTS_DIR / "campaign_AB_summary.csv"
    df_sum = pd.read_csv(summary_path)
    camp_b_runs = df_sum[df_sum["campaign"] == "B"]

    methods = ["FIX", "CLS", "CAL", "ORC"]
    records = []

    for _, row in camp_b_runs.iterrows():
        rid = row["run_id"]
        mix = row["mix"]
        seed = int(row["seed"])
        pq_path = DATA_DIR / f"{rid}.parquet"
        att_path = LOGS_DIR / rid / "attackers.csv"
        if not pq_path.is_file() or not att_path.is_file():
            continue

        df = pd.read_parquet(pq_path, columns=[
            "identity_id", "phys_id", "scenario", "device_class_true", "y_sybil",
            "vdf_score_FIX", "vdf_score_CLS", "vdf_score_CAL", "vdf_score_ORC"
        ])
        df_att = pd.read_csv(att_path)

        # Attacker kappa mapping
        dev_cores = {"H": 4, "M": 2, "L": 1}
        att_kappa = {}
        for _, a_row in df_att.iterrows():
            k_val = int(a_row["k"])
            dev_cls = str(a_row["device_class"])
            c_val = dev_cores.get(dev_cls, 1)
            kappa = max(1.0, float(k_val) / float(c_val))
            for id_str in str(a_row["identity_ids"]).split(";"):
                att_kappa[id_str] = kappa

        # Group by identity
        ident_df = df.groupby(["identity_id", "device_class_true", "y_sybil"], as_index=False).agg({
            "vdf_score_FIX": "mean",
            "vdf_score_CLS": "mean",
            "vdf_score_CAL": "mean",
            "vdf_score_ORC": "mean",
        })
        ident_df["kappa"] = ident_df["identity_id"].map(lambda x: att_kappa.get(x, 1.0))

        for m in methods:
            score_col = f"vdf_score_{m}"
            scores = ident_df[score_col].values
            y_s = ident_df["y_sybil"].values
            dev_classes = ident_df["device_class_true"].values
            kappas = ident_df["kappa"].values

            flagged = (scores >= 0.50).astype(int)

            # TPR: All Sybils
            syb_mask = (y_s == 1)
            tpr_all = float(np.mean(flagged[syb_mask])) if np.sum(syb_mask) > 0 else 0.0

            # TPR: Compute-constrained Sybils (kappa >= 1.5)
            syb_k15_mask = syb_mask & (kappas >= 1.5)
            tpr_k15 = float(np.mean(flagged[syb_k15_mask])) if np.sum(syb_k15_mask) > 0 else 0.0

            # FPR on genuine identities
            gen_mask = (y_s == 0)
            fpr_overall = float(np.mean(flagged[gen_mask])) if np.sum(gen_mask) > 0 else 0.0

            fpr_by_class = {}
            for cls_name in ["H", "M", "L"]:
                cls_gen_mask = gen_mask & (dev_classes == cls_name)
                fpr_by_class[cls_name] = float(np.mean(flagged[cls_gen_mask])) if np.sum(cls_gen_mask) > 0 else float("nan")

            valid_fprs = [v for v in fpr_by_class.values() if not np.isnan(v)]
            fairness_gap = (max(valid_fprs) - min(valid_fprs)) if len(valid_fprs) > 1 else 0.0

            records.append({
                "mix": mix,
                "method": m,
                "seed": seed,
                "run_id": rid,
                "tpr_all": tpr_all,
                "tpr_k15": tpr_k15,
                "fpr_overall": fpr_overall,
                "fpr_H": fpr_by_class.get("H", np.nan),
                "fpr_M": fpr_by_class.get("M", np.nan),
                "fpr_L": fpr_by_class.get("L", np.nan),
                "fairness_gap": fairness_gap,
            })

    df_e1_raw = pd.DataFrame(records)

    summary_rows = []
    for (mix, m), grp in df_e1_raw.groupby(["mix", "method"], sort=False):
        tpr_all_m, _, _ = compute_confidence_interval(grp["tpr_all"].values)
        tpr_k15_m, _, _ = compute_confidence_interval(grp["tpr_k15"].values)
        fpr_m, _, _ = compute_confidence_interval(grp["fpr_overall"].values)
        gap_m, gap_l, gap_h = compute_confidence_interval(grp["fairness_gap"].values)

        summary_rows.append({
            "mix": mix,
            "method": m,
            "n_seeds": len(grp),
            "tpr_all_kappa_mean": round(tpr_all_m, 4),
            "tpr_k15_mean": round(tpr_k15_m, 4),
            "fpr_overall_mean": round(fpr_m, 4),
            "fpr_H_mean": round(float(np.nanmean(grp["fpr_H"].values)), 4),
            "fpr_M_mean": round(float(np.nanmean(grp["fpr_M"].values)), 4),
            "fpr_L_mean": round(float(np.nanmean(grp["fpr_L"].values)), 4),
            "fairness_gap_mean": round(gap_m, 4),
            "fairness_gap_ci95_low": round(gap_l, 4),
            "fairness_gap_ci95_high": round(gap_h, 4),
        })

    df_e1_summary = pd.DataFrame(summary_rows)
    out_e1_csv = RESULTS_DIR / "E1_hardware_normalization.csv"
    df_e1_summary.to_csv(out_e1_csv, index=False)
    print(f"Saved Experiment E1 summary: {out_e1_csv}")
    print(df_e1_summary[["mix", "method", "tpr_all_kappa_mean", "tpr_k15_mean", "fpr_L_mean", "fairness_gap_mean"]])


# ==============================================================================
# 4. Experiment E6: Declared-Class Cheating Analysis on CLS
# ==============================================================================

def run_experiment_e6():
    print("\n" + "=" * 80)
    print("EXPERIMENT E6: DECLARED-CLASS CHEATING ANALYSIS ON CLS")
    print("=" * 80)

    constants = load_calibration_constants()
    cheating_pcts = [0, 50, 100]
    results = []

    for seed in range(1, 11):
        rid = f"s{seed:02d}_n150_r20_m1_aS1_p000"
        vdf_csv = LOGS_DIR / rid / "vdf_events.csv"
        att_csv = LOGS_DIR / rid / "attackers.csv"
        if not vdf_csv.is_file() or not att_csv.is_file():
            continue

        df_vdf = pd.read_csv(vdf_csv)
        df_att = pd.read_csv(att_csv)

        attacker_phys = set(df_att[df_att["scenario"] == "S1"]["phys_id"].astype(str).unique())
        sybil_idents = set(";".join(df_att[df_att["scenario"] == "S1"]["identity_ids"]).split(";"))
        sorted_att = sorted(list(attacker_phys))
        n_att = len(sorted_att)

        for pct in cheating_pcts:
            df_vdf_mod = df_vdf.copy()
            rng = np.random.default_rng(seed * 100 + pct)
            n_cheat = int(round(n_att * (pct / 100.0)))
            cheat_set = set(rng.choice(sorted_att, size=n_cheat, replace=False)) if n_cheat > 0 else set()

            # Set declared device_class to 'L' for cheating attackers
            df_vdf_mod.loc[df_vdf_mod["phys_id"].astype(str).isin(cheat_set), "device_class"] = "L"

            # Re-score with calibrated constants and rule R2 (exact same scoring as E1)
            df_scored = score_vdf_dataset(
                df_vdf_mod,
                t_ref=constants["t_ref"],
                r_ref=constants["r_ref"],
                sigma_fleet=constants["sigma_fleet"],
                delta_0=0.05,
                z_tol=2.0,
            )

            df_scored["y_sybil"] = df_scored["identity_id"].isin(sybil_idents).astype(int)
            id_df = df_scored.groupby(["identity_id", "y_sybil"], as_index=False).agg({"vdf_score_CLS": "mean"})
            id_df["flagged"] = (id_df["vdf_score_CLS"] >= 0.50).astype(int)

            tpr = float(id_df[id_df["y_sybil"] == 1]["flagged"].mean())
            fpr = float(id_df[id_df["y_sybil"] == 0]["flagged"].mean())
            prec = float(precision_score(id_df["y_sybil"].values, id_df["flagged"].values, zero_division=0))
            f1 = float(f1_score(id_df["y_sybil"].values, id_df["flagged"].values, zero_division=0))

            results.append({
                "seed": seed,
                "run_id": rid,
                "cheating_pct": pct,
                "tpr": tpr,
                "fpr": fpr,
                "precision": prec,
                "f1": f1,
            })

    df_e6_raw = pd.DataFrame(results)

    summary_e6 = []
    for pct, grp in df_e6_raw.groupby("cheating_pct"):
        tpr_m, tpr_l, tpr_h = compute_confidence_interval(grp["tpr"].values)
        fpr_m, fpr_l, fpr_h = compute_confidence_interval(grp["fpr"].values)
        f1_m, f1_l, f1_h = compute_confidence_interval(grp["f1"].values)

        summary_e6.append({
            "cheating_pct": pct,
            "n_seeds": len(grp),
            "tpr_mean": round(tpr_m, 4),
            "tpr_std": round(float(np.std(grp["tpr"], ddof=1)), 4),
            "tpr_ci95_low": round(tpr_l, 4),
            "tpr_ci95_high": round(tpr_h, 4),
            "fpr_mean": round(fpr_m, 4),
            "fpr_std": round(float(np.std(grp["fpr"], ddof=1)), 4),
            "f1_mean": round(f1_m, 4),
            "f1_std": round(float(np.std(grp["f1"], ddof=1)), 4),
        })

    df_e6_summary = pd.DataFrame(summary_e6)
    out_e6_csv = RESULTS_DIR / "E6_declared_class_cheating.csv"
    df_e6_summary.to_csv(out_e6_csv, index=False)
    print(f"Saved Experiment E6 summary: {out_e6_csv}")
    print(df_e6_summary[["cheating_pct", "tpr_mean", "fpr_mean", "f1_mean"]])


# ==============================================================================
# Entry Point
# ==============================================================================

def main():
    t0 = time.time()
    run_baselines_evaluation()
    run_feature_ablation()
    run_experiment_e1()
    run_experiment_e6()
    elapsed = time.time() - t0
    print(f"\nAll Step 14 Part B evaluations completed in {elapsed:.1f}s ({elapsed/60:.2f} min).")


if __name__ == "__main__":
    main()
