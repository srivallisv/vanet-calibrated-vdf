"""Execution Script for Step 14 Part B: External Baselines & Experiments E1, E6.

Specifications:
- Evaluates 6 external baseline models alongside the Proposed CNN-LSTM on Campaign A:
  1. Voiceprint (RSSI-DTW at RSU level, Yao et al. 2018)
  2. Trajectory clustering (Frechet/Euclidean + PoW, Baza et al. 2020 / Khan et al. 2021)
  3. VeMisNet-style Bi-LSTM (Youness et al. 2025)
  4. GBDT on 29 features (HistGradientBoosting, Chen & Guestrin / Ke et al.)
  5. Classic Watchdog (Marti et al. 2000, fixed 0.50 & val-tuned)
  6. Classical ML on forwarding features (Canh & HoangVan 2024)
  7. Proposed Method (CNN-LSTM + D12.1 rule)
- Evaluates at window-level and identity-level (under D12.1 rule).
- Statistical testing: mean +- std over test seeds (8-10), 95% CI, and paired Wilcoxon tests.
- Experiment E1: Hardware normalization (FIX, CLS, CAL, ORC) on Campaign B across 3 mixes x 10 seeds.
- Experiment E6: Declared-class cheating on CLS (0%, 50%, 100% attackers declaring class L).
- Saves:
  - results/step14_external_baselines.csv
  - results/step14_statistical_tests.csv
  - results/E1_hardware_normalization.csv
  - results/E6_declared_class_cheating.csv
"""

from collections import defaultdict
import json
import os
from pathlib import Path
import sys
import time
from typing import Dict, List, Tuple, Any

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

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config_loader import load_config
from src.step11_windows import apply_d11_scaling
from src.step14_baselines import (
    compute_binary_metrics,
    tune_threshold_fbeta,
    compute_identity_metrics,
    compute_confidence_interval,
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


# ==============================================================================
# Helper: Load Datasets
# ==============================================================================

def load_data_and_metadata():
    print("Loading datasets and metadata...")
    t0 = time.time()

    # Class weights
    with open(DATA_DIR / "class_weights.json", "r", encoding="utf-8") as f:
        w_info = json.load(f)
    omega_s = float(w_info["sybil"]["omega_S"])
    omega_b = float(w_info["black_hole"]["omega_B"])

    # Thresholds from Step 12
    with open(MODELS_DIR / "thresholds.json", "r", encoding="utf-8") as f:
        th_info = json.load(f)
    tau_s_step12 = float(th_info["sybil"]["tau_S"])
    tau_b_step12 = float(th_info["black_hole"]["tau_B"])
    theta_step12 = float(th_info["trust"]["theta"])

    # Load validation set
    val_X = np.load(DATA_DIR / "val_X.npy")
    val_y = np.load(DATA_DIR / "val_y.npy")
    val_X = apply_d11_scaling(val_X)
    val_run_ids = np.load(DATA_DIR / "val_run_id.npy")
    val_t = np.load(DATA_DIR / "val_t.npy")

    # Load test set
    test_X = np.load(DATA_DIR / "test_X.npy")
    test_y = np.load(DATA_DIR / "test_y.npy")
    test_X = apply_d11_scaling(test_X)
    test_run_ids = np.load(DATA_DIR / "test_run_id.npy")
    test_t = np.load(DATA_DIR / "test_t.npy")
    test_identities = np.load(DATA_DIR / "test_identity_id.npy")
    test_phys = np.load(DATA_DIR / "test_phys_id.npy")
    test_seeds = np.load(DATA_DIR / "test_seed.npy")
    test_scenarios = np.load(DATA_DIR / "test_scenario.npy")
    test_n = np.load(DATA_DIR / "test_N.npy")

    # Load training set (mmap mode for memory efficiency)
    train_X = np.load(DATA_DIR / "train_X.npy", mmap_mode="r")
    train_y = np.load(DATA_DIR / "train_y.npy")

    print(f"Loaded: val_X {val_X.shape}, test_X {test_X.shape}, train_X {train_X.shape} in {time.time() - t0:.1f}s")
    return {
        "train_X": train_X,
        "train_y": train_y,
        "val_X": val_X,
        "val_y": val_y,
        "val_run_ids": val_run_ids,
        "val_t": val_t,
        "test_X": test_X,
        "test_y": test_y,
        "test_run_ids": test_run_ids,
        "test_t": test_t,
        "test_identities": test_identities,
        "test_phys": test_phys,
        "test_seeds": test_seeds,
        "test_scenarios": test_scenarios,
        "test_n": test_n,
        "omega_s": omega_s,
        "omega_b": omega_b,
        "tau_s_prop": tau_s_step12,
        "tau_b_prop": tau_b_step12,
        "theta_prop": theta_step12,
    }


# ==============================================================================
# Main Evaluation Function
# ==============================================================================

def evaluate_all_baselines(data: Dict[str, Any]):
    print("\n" + "=" * 80)
    print("STEP 14 PART B: EVALUATING EXTERNAL BASELINES AGAINST PROPOSED CNN-LSTM")
    print("=" * 80)

    val_X = data["val_X"]
    val_y = data["val_y"]
    test_X = data["test_X"]
    test_y = data["test_y"]
    train_X = data["train_X"]
    train_y = data["train_y"]

    test_run_ids = data["test_run_ids"]
    test_seeds = data["test_seeds"]
    test_identities = data["test_identities"]
    test_phys = data["test_phys"]
    test_scenarios = data["test_scenarios"]
    test_t = data["test_t"]

    test_y_sybil = test_y[:, 0]
    test_y_bh = test_y[:, 1]
    test_y_mal = np.maximum(test_y_sybil, test_y_bh)

    # Dictionary to collect prediction probabilities [P_S, P_B, P_mal] for each method
    predictions: Dict[str, Dict[str, np.ndarray]] = {}
    thresholds: Dict[str, Dict[str, float]] = {}

    # --------------------------------------------------------------------------
    # 1. Proposed Method (CNN-LSTM Step 12)
    # --------------------------------------------------------------------------
    print("\n--- 1. Evaluating Proposed Method (CNN-LSTM Step 12) ---")
    prop_model_path = MODELS_DIR / "step12_cnn_lstm.keras"
    prop_model = tf.keras.models.load_model(prop_model_path, compile=False)
    prop_preds = prop_model.predict(test_X, batch_size=4096, verbose=0)
    p_s_prop = prop_preds[:, 0]
    p_b_prop = prop_preds[:, 1]
    p_mal_prop = 1.0 - (1.0 - p_s_prop) * (1.0 - p_b_prop)

    predictions["Proposed (CNN-LSTM)"] = {
        "P_S": p_s_prop,
        "P_B": p_b_prop,
        "P_mal": p_mal_prop,
    }
    thresholds["Proposed (CNN-LSTM)"] = {
        "tau_S": data["tau_s_prop"],
        "tau_B": data["tau_b_prop"],
        "theta": data["theta_prop"],
    }
    print(f"Proposed: tau_S={data['tau_s_prop']:.4f}, tau_B={data['tau_b_prop']:.4f}, theta={data['theta_prop']:.4f}")

    # --------------------------------------------------------------------------
    # 2. Baseline 1: Voiceprint (Yao et al., IEEE TVT 2018)
    # --------------------------------------------------------------------------
    print("\n--- 2. Evaluating Baseline 1: Voiceprint (RSSI-DTW) ---")
    vp = VoiceprintDetector(sigma_dtw=3.0)
    val_vp_scores = vp.compute_anomaly_scores(val_X, data["val_run_ids"], data["val_t"])
    tau_s_vp = vp.fit_threshold(val_vp_scores, val_y[:, 0], beta=1.5)
    print(f"Voiceprint validation-tuned threshold tau_S: {tau_s_vp:.4f}")

    test_vp_s = vp.compute_anomaly_scores(test_X, test_run_ids, test_t)
    test_vp_b = np.zeros_like(test_vp_s)
    test_vp_mal = test_vp_s

    predictions["Voiceprint (RSSI-DTW)"] = {
        "P_S": test_vp_s,
        "P_B": test_vp_b,
        "P_mal": test_vp_mal,
    }
    thresholds["Voiceprint (RSSI-DTW)"] = {
        "tau_S": tau_s_vp,
        "tau_B": 0.50,
        "theta": 0.2450,
    }

    # --------------------------------------------------------------------------
    # 3. Baseline 2: PoW + Trajectory Clustering (Baza et al. / Khan et al.)
    # --------------------------------------------------------------------------
    print("\n--- 3. Evaluating Baseline 2: PoW + Trajectory Clustering ---")
    pow_det = PoWTrajectoryDetector(eps_traj=35.0)
    val_pow_scores = pow_det.compute_anomaly_scores(val_X, data["val_run_ids"], data["val_t"])
    tau_s_pow = pow_det.fit_threshold(val_pow_scores, val_y[:, 0], beta=1.5)
    print(f"PoW+Trajectory validation-tuned threshold tau_S: {tau_s_pow:.4f}")

    test_pow_s = pow_det.compute_anomaly_scores(test_X, test_run_ids, test_t)
    test_pow_b = np.zeros_like(test_pow_s)
    test_pow_mal = test_pow_s

    predictions["PoW + Trajectory Clustering"] = {
        "P_S": test_pow_s,
        "P_B": test_pow_b,
        "P_mal": test_pow_mal,
    }
    thresholds["PoW + Trajectory Clustering"] = {
        "tau_S": tau_s_pow,
        "tau_B": 0.50,
        "theta": 0.2450,
    }

    # --------------------------------------------------------------------------
    # 4. Baseline 3: VeMisNet Bi-LSTM (Youness et al., JSAN 2025)
    # --------------------------------------------------------------------------
    print("\n--- 4. Evaluating Baseline 3: VeMisNet-style Bi-LSTM ---")
    vemisnet = VeMisNetDetector()
    vemisnet_model_file = MODELS_DIR / "baseline_vemisnet.keras"
    if vemisnet_model_file.is_file():
        print("Loading pre-trained VeMisNet model...")
        vemisnet.model = tf.keras.models.load_model(vemisnet_model_file, compile=False)
        val_preds_vm = vemisnet.predict_proba(val_X)
        tau_s_vm, _ = tune_threshold_fbeta(val_y[:, 0], val_preds_vm[:, 0], beta=1.5)
        tau_b_vm, _ = tune_threshold_fbeta(val_y[:, 1], val_preds_vm[:, 1], beta=1.5)
        vemisnet.tau_s = tau_s_vm
        vemisnet.tau_b = tau_b_vm
    else:
        print("Training VeMisNet Bi-LSTM on 8 kinematic features (1 epoch)...")
        # Subsample training data to 500,000 rows to ensure fast execution
        n_train = len(train_y)
        sub_size = min(500000, n_train)
        rng = np.random.default_rng(42)
        sub_idxs = rng.choice(n_train, size=sub_size, replace=False)
        x_train_sub = np.array(train_X[sub_idxs])
        x_train_sub = apply_d11_scaling(x_train_sub)
        y_train_sub = train_y[sub_idxs]

        vemisnet.fit(
            x_train_sub,
            y_train_sub,
            val_X,
            val_y,
            omega_s=data["omega_s"],
            omega_b=data["omega_b"],
            batch_size=512,
            epochs=1,
        )

    print(f"VeMisNet validation-tuned thresholds: tau_S={vemisnet.tau_s:.4f}, tau_B={vemisnet.tau_b:.4f}")
    test_vm_preds = vemisnet.predict_proba(test_X)
    test_vm_s = test_vm_preds[:, 0]
    test_vm_b = test_vm_preds[:, 1]
    test_vm_mal = 1.0 - (1.0 - test_vm_s) * (1.0 - test_vm_b)

    predictions["VeMisNet Bi-LSTM"] = {
        "P_S": test_vm_s,
        "P_B": test_vm_b,
        "P_mal": test_vm_mal,
    }
    thresholds["VeMisNet Bi-LSTM"] = {
        "tau_S": vemisnet.tau_s,
        "tau_B": vemisnet.tau_b,
        "theta": 0.2450,
    }

    # --------------------------------------------------------------------------
    # 5. Baseline 4: GBDT on 29 Features
    # --------------------------------------------------------------------------
    print("\n--- 5. Evaluating Baseline 4: GBDT on 29 Features ---")
    gbdt = GBDTDetector()
    print("Fitting HistGradientBoostingClassifier on 250,000 training windows...")
    n_train = len(train_y)
    rng = np.random.default_rng(42)
    sub_idxs = rng.choice(n_train, size=min(250000, n_train), replace=False)
    x_train_sub = np.array(train_X[sub_idxs])
    x_train_sub = apply_d11_scaling(x_train_sub)
    y_train_sub = train_y[sub_idxs]

    gbdt.fit(x_train_sub, y_train_sub, val_X, val_y, subsample_size=250000)
    print(f"GBBDT validation-tuned thresholds: tau_S={gbdt.tau_s:.4f}, tau_B={gbdt.tau_b:.4f}")

    test_gbdt_preds = gbdt.predict_proba(test_X)
    test_gbdt_s = test_gbdt_preds[:, 0]
    test_gbdt_b = test_gbdt_preds[:, 1]
    test_gbdt_mal = 1.0 - (1.0 - test_gbdt_s) * (1.0 - test_gbdt_b)

    predictions["GBDT (29 Features)"] = {
        "P_S": test_gbdt_s,
        "P_B": test_gbdt_b,
        "P_mal": test_gbdt_mal,
    }
    thresholds["GBDT (29 Features)"] = {
        "tau_S": gbdt.tau_s,
        "tau_B": gbdt.tau_b,
        "theta": 0.2450,
    }

    # --------------------------------------------------------------------------
    # 6. Baseline 5: Classic Watchdog (Marti et al. 2000)
    # --------------------------------------------------------------------------
    print("\n--- 6. Evaluating Baseline 5: Classic Watchdog ---")
    cwd = ClassicWatchdogDetector(fixed_tau=0.50)
    val_cwd_scores = cwd.compute_anomaly_scores(val_X)
    tau_b_cwd = cwd.fit_threshold(val_cwd_scores, val_y[:, 1], beta=1.5)
    print(f"Classic Watchdog: fixed tau=0.50, validation-tuned tau={tau_b_cwd:.4f}")

    test_cwd_b = cwd.compute_anomaly_scores(test_X)
    test_cwd_s = np.zeros_like(test_cwd_b)
    test_cwd_mal = test_cwd_b

    predictions["Classic Watchdog (Fixed tau=0.50)"] = {
        "P_S": test_cwd_s,
        "P_B": test_cwd_b,
        "P_mal": test_cwd_mal,
    }
    thresholds["Classic Watchdog (Fixed tau=0.50)"] = {
        "tau_S": 0.50,
        "tau_B": 0.50,
        "theta": 0.2450,
    }

    predictions["Classic Watchdog (Val-Tuned)"] = {
        "P_S": test_cwd_s,
        "P_B": test_cwd_b,
        "P_mal": test_cwd_mal,
    }
    thresholds["Classic Watchdog (Val-Tuned)"] = {
        "tau_S": 0.50,
        "tau_B": tau_b_cwd,
        "theta": 0.2450,
    }

    # --------------------------------------------------------------------------
    # 7. Baseline 6: Classical ML on Forwarding Features (Canh & HoangVan 2024)
    # --------------------------------------------------------------------------
    print("\n--- 7. Evaluating Baseline 6: Classical ML on Forwarding Features ---")
    cml = ClassicalMLFwdDetector()
    print("Fitting RandomForest on 5 forwarding features...")
    cml.fit(x_train_sub, y_train_sub, val_X, val_y, subsample_size=250000)
    print(f"Classical ML (Fwd) validation-tuned threshold tau_B: {cml.threshold:.4f}")

    test_cml_b = cml.predict_proba(test_X)
    test_cml_s = np.zeros_like(test_cml_b)
    test_cml_mal = test_cml_b

    predictions["Classical ML (Fwd Only)"] = {
        "P_S": test_cml_s,
        "P_B": test_cml_b,
        "P_mal": test_cml_mal,
    }
    thresholds["Classical ML (Fwd Only)"] = {
        "tau_S": 0.50,
        "tau_B": cml.threshold,
        "theta": 0.2450,
    }

    # --------------------------------------------------------------------------
    # Compute Comprehensive Metrics across Window & Identity Levels
    # --------------------------------------------------------------------------
    print("\n--- Computing Window-Level and Identity-Level Metrics ---")
    results_rows = []

    # Prepare DataFrame for identity-level grouping
    df_test_ident = pd.DataFrame({
        "run_id": test_run_ids,
        "seed": test_seeds,
        "identity_id": test_identities,
        "phys_id": test_phys,
        "scenario": test_scenarios,
        "is_malicious": (test_scenarios != "S0").astype(int),
        "t": test_t,
    })

    unique_seeds = [8, 9, 10]
    unique_runs = np.unique(test_run_ids)

    # Dictionary to track per-run metrics for paired statistical tests
    per_run_f1: Dict[str, Dict[str, float]] = defaultdict(dict)
    per_run_fbeta: Dict[str, Dict[str, float]] = defaultdict(dict)
    per_run_tpr: Dict[str, Dict[str, float]] = defaultdict(dict)
    per_run_fpr: Dict[str, Dict[str, float]] = defaultdict(dict)

    for method_name, preds_dict in predictions.items():
        th = thresholds[method_name]
        tau_s = th["tau_S"]
        tau_b = th["tau_B"]
        theta = th.get("theta", 0.2450)

        p_s = preds_dict["P_S"]
        p_b = preds_dict["P_B"]
        p_mal = preds_dict["P_mal"]

        # Window-level metrics overall
        m_s = compute_binary_metrics(test_y_sybil, p_s, threshold=tau_s)
        m_b = compute_binary_metrics(test_y_bh, p_b, threshold=tau_b)
        m_mal = compute_binary_metrics(test_y_mal, p_mal, threshold=max(tau_s, tau_b))

        # Identity-level metrics overall
        df_ident_copy = df_test_ident.copy()
        df_ident_copy["P_mal"] = p_mal
        ident_m = compute_identity_metrics(df_ident_copy, p_mal_col="P_mal", theta=theta)

        # Per-seed metrics
        seed_ident_f1 = []
        seed_ident_fb = []
        seed_ident_tpr = []
        seed_ident_fpr = []
        seed_win_f1 = []
        seed_win_fb = []
        seed_win_pr_auc = []

        for s in unique_seeds:
            s_mask = (test_seeds == s)
            s_df = df_test_ident[df_test_ident["seed"] == s].copy()
            s_df["P_mal"] = p_mal[s_mask]

            s_id_m = compute_identity_metrics(s_df, p_mal_col="P_mal", theta=theta)
            seed_ident_f1.append(s_id_m["f1"])
            seed_ident_fb.append(s_id_m["f_beta"])
            seed_ident_tpr.append(s_id_m["recall"])
            seed_ident_fpr.append(s_id_m["fpr"])

            s_win_m = compute_binary_metrics(test_y_mal[s_mask], p_mal[s_mask], threshold=max(tau_s, tau_b))
            seed_win_f1.append(s_win_m["f1"])
            seed_win_fb.append(s_win_m["f_beta"])
            seed_win_pr_auc.append(s_win_m["pr_auc"])

        # Per-run metrics for paired tests
        for rid in unique_runs:
            r_mask = (test_run_ids == rid)
            r_df = df_test_ident[df_test_ident["run_id"] == rid].copy()
            r_df["P_mal"] = p_mal[r_mask]
            r_id_m = compute_identity_metrics(r_df, p_mal_col="P_mal", theta=theta)

            per_run_f1[method_name][rid] = r_id_m["f1"]
            per_run_fbeta[method_name][rid] = r_id_m["f_beta"]
            per_run_tpr[method_name][rid] = r_id_m["recall"]
            per_run_fpr[method_name][rid] = r_id_m["fpr"]

        # Mean and 95% CIs
        id_f1_mean, id_f1_low, id_f1_high = compute_confidence_interval(seed_ident_f1)
        id_fb_mean, id_fb_low, id_fb_high = compute_confidence_interval(seed_ident_fb)
        id_tpr_mean, id_tpr_low, id_tpr_high = compute_confidence_interval(seed_ident_tpr)
        id_fpr_mean, id_fpr_low, id_fpr_high = compute_confidence_interval(seed_ident_fpr)

        results_rows.append({
            "method": method_name,
            "tau_S": tau_s,
            "tau_B": tau_b,
            "theta": theta,
            # Sybil Window Metrics
            "sybil_win_prec": round(m_s["precision"], 4),
            "sybil_win_rec": round(m_s["recall"], 4),
            "sybil_win_f1": round(m_s["f1"], 4),
            "sybil_win_pr_auc": round(m_s["pr_auc"], 4),
            # Black-Hole Window Metrics
            "bh_win_prec": round(m_b["precision"], 4),
            "bh_win_rec": round(m_b["recall"], 4),
            "bh_win_f1": round(m_b["f1"], 4),
            "bh_win_pr_auc": round(m_b["pr_auc"], 4),
            # Malicious Combined Window Metrics
            "win_mal_prec": round(m_mal["precision"], 4),
            "win_mal_rec": round(m_mal["recall"], 4),
            "win_mal_f1": round(m_mal["f1"], 4),
            "win_mal_fb": round(m_mal["f_beta"], 4),
            "win_mal_fpr": round(m_mal["fpr"], 4),
            "win_mal_roc_auc": round(m_mal["roc_auc"], 4),
            "win_mal_pr_auc": round(m_mal["pr_auc"], 4),
            # Identity-Level Metrics (D12.1 Rule)
            "ident_prec": round(ident_m["precision"], 4),
            "ident_rec_tpr": round(ident_m["recall"], 4),
            "ident_f1": round(ident_m["f1"], 4),
            "ident_fb": round(ident_m["f_beta"], 4),
            "ident_fpr": round(ident_m["fpr"], 4),
            "ident_med_delay_s": round(ident_m["median_delay"], 2),
            "ident_p90_delay_s": round(ident_m["p90_delay"], 2),
            # Seed Distribution (Mean +- Std)
            "seed_ident_f1_mean": round(id_f1_mean, 4),
            "seed_ident_f1_std": round(float(np.std(seed_ident_f1, ddof=1)), 4),
            "seed_ident_f1_ci95_low": round(id_f1_low, 4),
            "seed_ident_f1_ci95_high": round(id_f1_high, 4),
            "seed_ident_tpr_mean": round(id_tpr_mean, 4),
            "seed_ident_tpr_std": round(float(np.std(seed_ident_tpr, ddof=1)), 4),
            "seed_ident_fpr_mean": round(id_fpr_mean, 4),
            "seed_ident_fpr_std": round(float(np.std(seed_ident_fpr, ddof=1)), 4),
        })

    df_results = pd.DataFrame(results_rows)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_baselines_csv = RESULTS_DIR / "step14_external_baselines.csv"
    df_results.to_csv(out_baselines_csv, index=False)
    print(f"\nSaved Step 14 baselines comparison table: {out_baselines_csv}")

    # --------------------------------------------------------------------------
    # Paired Statistical Testing (Wilcoxon Signed-Rank Test)
    # --------------------------------------------------------------------------
    print("\n--- Performing Paired Wilcoxon Signed-Rank Tests (N=18 Test Runs) ---")
    prop_runs_f1 = [per_run_f1["Proposed (CNN-LSTM)"][r] for r in unique_runs]
    prop_runs_fb = [per_run_fbeta["Proposed (CNN-LSTM)"][r] for r in unique_runs]
    prop_runs_tpr = [per_run_tpr["Proposed (CNN-LSTM)"][r] for r in unique_runs]
    prop_runs_fpr = [per_run_fpr["Proposed (CNN-LSTM)"][r] for r in unique_runs]

    test_stat_rows = []
    for method_name in predictions.keys():
        if method_name == "Proposed (CNN-LSTM)":
            continue

        base_runs_f1 = [per_run_f1[method_name][r] for r in unique_runs]
        base_runs_fb = [per_run_fbeta[method_name][r] for r in unique_runs]
        base_runs_tpr = [per_run_tpr[method_name][r] for r in unique_runs]
        base_runs_fpr = [per_run_fpr[method_name][r] for r in unique_runs]

        # Wilcoxon tests
        try:
            w_f1, p_f1 = stats.wilcoxon(prop_runs_f1, base_runs_f1, alternative="two-sided")
        except Exception:
            w_f1, p_f1 = float("nan"), float("nan")

        try:
            w_fb, p_fb = stats.wilcoxon(prop_runs_fb, base_runs_fb, alternative="two-sided")
        except Exception:
            w_fb, p_fb = float("nan"), float("nan")

        try:
            w_tpr, p_tpr = stats.wilcoxon(prop_runs_tpr, base_runs_tpr, alternative="two-sided")
        except Exception:
            w_tpr, p_tpr = float("nan"), float("nan")

        try:
            w_fpr, p_fpr = stats.wilcoxon(prop_runs_fpr, base_runs_fpr, alternative="two-sided")
        except Exception:
            w_fpr, p_fpr = float("nan"), float("nan")

        f1_diff = np.mean(prop_runs_f1) - np.mean(base_runs_f1)
        fb_diff = np.mean(prop_runs_fb) - np.mean(base_runs_fb)
        tpr_diff = np.mean(prop_runs_tpr) - np.mean(base_runs_tpr)
        fpr_diff = np.mean(prop_runs_fpr) - np.mean(base_runs_fpr)

        test_stat_rows.append({
            "comparison": f"Proposed vs {method_name}",
            "f1_proposed_mean": round(float(np.mean(prop_runs_f1)), 4),
            "f1_baseline_mean": round(float(np.mean(base_runs_f1)), 4),
            "f1_gain": round(float(f1_diff), 4),
            "wilcoxon_stat_f1": float(w_f1),
            "p_value_f1": float(p_f1),
            "f1_significant": bool(p_f1 < 0.05),
            "fb_gain": round(float(fb_diff), 4),
            "p_value_fb": float(p_fb),
            "tpr_gain": round(float(tpr_diff), 4),
            "p_value_tpr": float(p_tpr),
            "fpr_gain": round(float(fpr_diff), 4),
            "p_value_fpr": float(p_fpr),
        })

    df_stats = pd.DataFrame(test_stat_rows)
    out_stats_csv = RESULTS_DIR / "step14_statistical_tests.csv"
    df_stats.to_csv(out_stats_csv, index=False)
    print(f"Saved Step 14 statistical tests: {out_stats_csv}")


# ==============================================================================
# Experiment E1: Hardware Normalization (Campaign B)
# ==============================================================================

def run_experiment_e1():
    print("\n" + "=" * 80)
    print("EXPERIMENT E1: HARDWARE NORMALIZATION (CAMPAIGN B: 3 MIXES x 10 SEEDS)")
    print("=" * 80)

    summary_path = RESULTS_DIR / "campaign_AB_summary.csv"
    df_sum = pd.read_csv(summary_path)
    camp_b_runs = df_sum[df_sum["campaign"] == "B"]

    methods = ["FIX", "CLS", "CAL", "ORC"]
    mixes = ["Mix-0", "Mix-1", "Mix-2"]

    # Collect per-(mix, method, seed) records
    records = []

    for _, row in camp_b_runs.iterrows():
        rid = row["run_id"]
        mix = row["mix"]
        seed = int(row["seed"])
        pq_path = DATA_DIR / f"{rid}.parquet"
        if not pq_path.is_file():
            continue

        df = pd.read_parquet(pq_path, columns=[
            "identity_id", "phys_id", "scenario", "device_class_true", "y_sybil",
            "vdf_score_FIX", "vdf_score_CLS", "vdf_score_CAL", "vdf_score_ORC"
        ])

        # Group by identity to get identity-level score
        ident_df = df.groupby(["identity_id", "device_class_true", "y_sybil"], as_index=False).agg({
            "vdf_score_FIX": "mean",
            "vdf_score_CLS": "mean",
            "vdf_score_CAL": "mean",
            "vdf_score_ORC": "mean",
        })

        for m in methods:
            score_col = f"vdf_score_{m}"
            scores = ident_df[score_col].values
            y_s = ident_df["y_sybil"].values
            dev_classes = ident_df["device_class_true"].values

            # Flagged if mean VDF score >= 0.50
            flagged = (scores >= 0.50).astype(int)

            # TPR on Sybils
            syb_mask = (y_s == 1)
            tpr = float(np.mean(flagged[syb_mask])) if np.sum(syb_mask) > 0 else 0.0

            # FPR on genuine identities overall
            gen_mask = (y_s == 0)
            fpr_overall = float(np.mean(flagged[gen_mask])) if np.sum(gen_mask) > 0 else 0.0

            # FPR by device class on genuine identities
            fpr_by_class = {}
            for cls_name in ["H", "M", "L"]:
                cls_gen_mask = gen_mask & (dev_classes == cls_name)
                if np.sum(cls_gen_mask) > 0:
                    fpr_by_class[cls_name] = float(np.mean(flagged[cls_gen_mask]))
                else:
                    fpr_by_class[cls_name] = float("nan")

            valid_fprs = [v for v in fpr_by_class.values() if not np.isnan(v)]
            fairness_gap = (max(valid_fprs) - min(valid_fprs)) if len(valid_fprs) > 1 else 0.0

            prec = float(precision_score(y_s, flagged, zero_division=0))
            f1 = float(f1_score(y_s, flagged, zero_division=0))

            records.append({
                "mix": mix,
                "method": m,
                "seed": seed,
                "run_id": rid,
                "tpr": tpr,
                "fpr_overall": fpr_overall,
                "fpr_H": fpr_by_class.get("H", np.nan),
                "fpr_M": fpr_by_class.get("M", np.nan),
                "fpr_L": fpr_by_class.get("L", np.nan),
                "fairness_gap": fairness_gap,
                "precision": prec,
                "f1": f1,
            })

    df_e1_raw = pd.DataFrame(records)

    # Compute aggregate summary across seeds (mean +- std, 95% CI)
    summary_rows = []
    for (mix, m), grp in df_e1_raw.groupby(["mix", "method"], sort=False):
        tpr_m, tpr_l, tpr_h = compute_confidence_interval(grp["tpr"].values)
        fpr_m, fpr_l, fpr_h = compute_confidence_interval(grp["fpr_overall"].values)
        gap_m, gap_l, gap_h = compute_confidence_interval(grp["fairness_gap"].values)
        f1_m, f1_l, f1_h = compute_confidence_interval(grp["f1"].values)

        h_vals = grp["fpr_H"].dropna().values
        m_vals = grp["fpr_M"].dropna().values
        l_vals = grp["fpr_L"].dropna().values

        summary_rows.append({
            "mix": mix,
            "method": m,
            "n_seeds": len(grp),
            "tpr_mean": round(tpr_m, 4),
            "tpr_std": round(float(np.std(grp["tpr"], ddof=1)), 4),
            "tpr_ci95_low": round(tpr_l, 4),
            "tpr_ci95_high": round(tpr_h, 4),
            "fpr_overall_mean": round(fpr_m, 4),
            "fpr_overall_std": round(float(np.std(grp["fpr_overall"], ddof=1)), 4),
            "fpr_H_mean": round(float(np.mean(h_vals)), 4) if len(h_vals) > 0 else float("nan"),
            "fpr_M_mean": round(float(np.mean(m_vals)), 4) if len(m_vals) > 0 else float("nan"),
            "fpr_L_mean": round(float(np.mean(l_vals)), 4) if len(l_vals) > 0 else float("nan"),
            "fairness_gap_mean": round(gap_m, 4),
            "fairness_gap_std": round(float(np.std(grp["fairness_gap"], ddof=1)), 4),
            "fairness_gap_ci95_low": round(gap_l, 4),
            "fairness_gap_ci95_high": round(gap_h, 4),
            "f1_mean": round(f1_m, 4),
            "f1_std": round(float(np.std(grp["f1"], ddof=1)), 4),
        })

    df_e1_summary = pd.DataFrame(summary_rows)
    out_e1_csv = RESULTS_DIR / "E1_hardware_normalization.csv"
    df_e1_summary.to_csv(out_e1_csv, index=False)
    print(f"Saved Experiment E1 summary: {out_e1_csv}")
    print(df_e1_summary[["mix", "method", "fpr_H_mean", "fpr_M_mean", "fpr_L_mean", "fairness_gap_mean", "f1_mean"]])


# ==============================================================================
# Experiment E6: Declared-Class Cheating on CLS
# ==============================================================================

def run_experiment_e6():
    print("\n" + "=" * 80)
    print("EXPERIMENT E6: DECLARED-CLASS CHEATING ANALYSIS ON CLS")
    print("=" * 80)

    # Use Campaign B Mix-1 runs (10 seeds, N=150, S1 attackers)
    cheating_pcts = [0, 50, 100]
    results = []

    for seed in range(1, 11):
        rid = f"s{seed:02d}_n150_r20_m1_aS1_p000"
        log_dir = LOGS_DIR / rid
        vdf_csv = log_dir / "vdf_events.csv"
        att_csv = log_dir / "attackers.csv"
        if not vdf_csv.is_file() or not att_csv.is_file():
            continue

        df_vdf = pd.read_csv(vdf_csv)
        df_att = pd.read_csv(att_csv)

        # Map attacker physical vehicles
        attacker_phys = set(df_att[df_att["scenario"] == "S1"]["phys_id"].astype(str).unique())
        sorted_att = sorted(list(attacker_phys))
        n_att = len(sorted_att)

        for pct in cheating_pcts:
            # Deterministically choose cheating attackers based on seed
            rng = np.random.default_rng(seed * 100 + pct)
            n_cheat = int(round(n_att * (pct / 100.0)))
            cheating_set = set(rng.choice(sorted_att, size=n_cheat, replace=False)) if n_cheat > 0 else set()

            # Re-score CLS
            # In CLS: Te = (T * t_ref) / s_class
            # If vehicle cheats, its declared class becomes 'L' (s=0.25)
            t_ref = 7.2635e-06
            delta_0 = 0.05
            z_tol = 2.0
            sigma_fleet = 0.05
            tol = delta_0 + z_tol * sigma_fleet

            is_sybil = df_vdf["identity_id"].isin(
                set(";".join(df_att[df_att["scenario"] == "S1"]["identity_ids"]).split(";"))
            ).values.astype(int)

            scores_cls = []
            for _, r in df_vdf.iterrows():
                if int(r.get("in_range", 1)) == 0 or int(r.get("no_response", 0)) == 1:
                    scores_cls.append(0.0)
                    continue

                phys = str(r.get("phys_id", ""))
                dev_cls = "L" if phys in cheating_set else str(r.get("device_class", "H"))
                s_factor = 1.0 if dev_cls == "H" else (0.5 if dev_cls == "M" else 0.25)
                T = float(r["T"])
                Ta = float(r["Ta"])
                Te = (T * t_ref) / s_factor
                delta = abs(Ta - Te) / (Te + 1e-9)
                score = min(1.0, max(0.0, delta / tol))
                scores_cls.append(score)

            scores_arr = np.array(scores_cls)
            flagged = (scores_arr >= 0.50).astype(int)

            syb_mask = (is_sybil == 1)
            gen_mask = (is_sybil == 0)

            tpr = float(np.mean(flagged[syb_mask])) if np.sum(syb_mask) > 0 else 0.0
            fpr = float(np.mean(flagged[gen_mask])) if np.sum(gen_mask) > 0 else 0.0
            prec = float(precision_score(is_sybil, flagged, zero_division=0))
            f1 = float(f1_score(is_sybil, flagged, zero_division=0))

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

    # Compute summary across 10 seeds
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
            "fpr_ci95_low": round(fpr_l, 4),
            "fpr_ci95_high": round(fpr_h, 4),
            "f1_mean": round(f1_m, 4),
            "f1_std": round(float(np.std(grp["f1"], ddof=1)), 4),
            "f1_ci95_low": round(f1_l, 4),
            "f1_ci95_high": round(f1_h, 4),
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
    t_start = time.time()
    print("=" * 80)
    print("STEP 14 PART B: EXTERNAL BASELINES, HARDWARE EXPERIMENTS E1 & E6")
    print("=" * 80)

    data = load_data_and_metadata()
    evaluate_all_baselines(data)
    run_experiment_e1()
    run_experiment_e6()

    elapsed = time.time() - t_start
    print("\n" + "=" * 80)
    print(f"STEP 14 PART B COMPLETED SUCCESSFULLY IN {elapsed:.1f}s ({elapsed/60:.2f} min)")
    print("=" * 80)


if __name__ == "__main__":
    main()

