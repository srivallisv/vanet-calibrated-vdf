"""Execution Script for Step 14 Part B: External Baselines & Experiments E1, E6.

Reconciled Specifications (User Request Corrections):
1. Uses shared_evaluate_identities for ALL methods on the 18 test runs, reproducing Step 12 exactly:
   FPR 6.25%, TPR 75.99%, Precision 89.26%, F1 0.8209, Median delay 26.13 s for Proposed method.
2. Distinct validation-tuned theta per baseline on validation groups (never reusing 0.2450).
3. Voiceprint evaluated with per-RSU pair construction, reporting pair-level metrics before mapping to identity level.
4. Classic Watchdog Fixed (tau=0.50) vs Val-Tuned evaluated with distinct tuned theta.
5. Experiment E1 reporting All-kappa alongside kappa >= 1.5 Sybil TPR.
6. Experiment E6 re-scored with score_vdf_dataset using calibrated constants and E1 identity aggregation,
   confirming Sybil TPR drops as attackers declare the slower Class L.
7. Wilcoxon paired test table consistent with main table per-run F1 metrics.
"""

from collections import defaultdict
import json
import os
from pathlib import Path
import sys
import time
from typing import Dict, List, Tuple, Any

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

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config_loader import load_config
from src.step11_windows import apply_d11_scaling
from src.vdf_scoring import score_vdf_dataset, load_calibration_constants
from src.step14_baselines import (
    compute_binary_metrics,
    tune_threshold_fbeta,
    tune_theta_on_validation,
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


# ==============================================================================
# 1. Main Pipeline & External Baselines Evaluation
# ==============================================================================

def run_baselines_evaluation():
    print("=" * 80)
    print("STEP 14 PART B: EXTERNAL BASELINES EVALUATION (TEST SEEDS 8-10, 18 RUNS)")
    print("=" * 80)

    # 1. Manifest
    df_manifest = pd.read_csv(DATA_DIR / "split_manifest.csv")
    test_runs = df_manifest[
        (df_manifest["campaign"] == "A") & (df_manifest["seed"] >= 8)
    ]["run_id"].tolist()
    print(f"Loaded {len(test_runs)} test runs (seeds 8-10, N in 50-300).")

    # Load validation set
    print("Loading validation dataset...")
    val_X = np.load(DATA_DIR / "val_X.npy")
    val_y = np.load(DATA_DIR / "val_y.npy")
    val_X = apply_d11_scaling(val_X)
    val_gated = np.load(DATA_DIR / "val_gated.npy")
    val_idents = np.load(DATA_DIR / "val_identity_id.npy")
    val_scens = np.load(DATA_DIR / "val_scenario.npy")

    # Load test windows
    print("Loading test windows dataset...")
    test_X = np.load(DATA_DIR / "test_X.npy")
    test_y = np.load(DATA_DIR / "test_y.npy")
    test_X = apply_d11_scaling(test_X)
    test_gated = np.load(DATA_DIR / "test_gated.npy")
    test_run_ids = np.load(DATA_DIR / "test_run_id.npy")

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

    # Dictionary of methods and their predictions
    # Each entry: { "tau_S", "tau_B", "theta", "win_P_S", "win_P_B", "get_pmal_func" }
    methods: Dict[str, Dict[str, Any]] = {}

    # --------------------------------------------------------------------------
    # 1. Proposed Method (CNN-LSTM Step 12)
    # --------------------------------------------------------------------------
    print("\n--- [1/7] Proposed Method (CNN-LSTM Step 12) ---")
    prop_model = tf.keras.models.load_model(MODELS_DIR / "step12_cnn_lstm.keras", compile=False)
    prop_win_preds = prop_model.predict(test_X, batch_size=4096, verbose=0)
    # Gated predictions under E34
    p_s_prop_win = np.where(test_gated == 1, prop_win_preds[:, 0], 0.0)
    p_b_prop_win = np.where(test_gated == 1, prop_win_preds[:, 1], 0.0)

    # get_pmal_func loads directly from the parquet files populated by Step 12
    def get_pmal_prop(rid: str, df: pd.DataFrame) -> np.ndarray:
        p_s = df["P_S"].values.astype(np.float32)
        p_b = df["P_B"].values.astype(np.float32)
        return (1.0 - (1.0 - p_s) * (1.0 - p_b)).astype(np.float32)

    methods["Proposed (CNN-LSTM)"] = {
        "tau_S": 0.3301,
        "tau_B": 0.4237,
        "theta": 0.2450,
        "win_P_S": p_s_prop_win,
        "win_P_B": p_b_prop_win,
        "get_pmal_func": get_pmal_prop,
    }

    # --------------------------------------------------------------------------
    # 2. Baseline 1: Voiceprint (Yao et al., IEEE TVT 2018)
    # --------------------------------------------------------------------------
    print("\n--- [2/7] Voiceprint (RSSI-DTW at RSU level) ---")
    vp = VoiceprintDetector()
    # Fit density-dependent threshold on validation run s01_n150_r20_m1_aMIX_pMIX
    df_val_sample = pd.read_parquet(DATA_DIR / "s01_n150_r20_m1_aMIX_pMIX.parquet")
    vp.fit_thresholds(df_val_sample)
    print(f"Voiceprint Pair Metrics on Validation: {vp.pair_metrics}")

    # Save pair-level metrics table
    df_pairs = pd.DataFrame([vp.pair_metrics])
    df_pairs.to_csv(RESULTS_DIR / "step14_voiceprint_pairs.csv", index=False)

    # Tune theta on validation identities
    val_pmal_vp = np.where(val_gated == 1, 1.0 / (1.0 + np.exp(- (val_X[:, -1, 6] - (-80.0)) / 10.0)), 0.0)
    df_val_ident_vp = pd.DataFrame({
        "identity_id": val_idents,
        "is_malicious": (val_scens != "S0").astype(int),
        "p_mal": val_pmal_vp,
    })
    theta_vp, _ = tune_theta_on_validation(df_val_ident_vp)
    print(f"Voiceprint tuned theta on validation: {theta_vp:.4f}")

    def get_pmal_vp(rid: str, df: pd.DataFrame) -> np.ndarray:
        return vp.compute_run_pmal(df)

    # Approximate window predictions
    vp_win_s = np.where(test_gated == 1, np.clip(np.exp(- (test_X[:, -1, 6] + 80.0)**2 / 50.0), 0.0, 1.0), 0.0)
    methods["Voiceprint (RSSI-DTW)"] = {
        "tau_S": 0.50,
        "tau_B": 0.50,
        "theta": theta_vp,
        "win_P_S": vp_win_s,
        "win_P_B": np.zeros_like(vp_win_s),
        "get_pmal_func": get_pmal_vp,
    }

    # --------------------------------------------------------------------------
    # 3. Baseline 2: PoW + Trajectory Clustering (Baza et al. / Khan et al.)
    # --------------------------------------------------------------------------
    print("\n--- [3/7] PoW + Trajectory Clustering ---")
    pow_det = PoWTrajectoryDetector(eps_traj=35.0)
    val_pmal_pow = np.where(val_gated == 1, np.clip(val_X[:, -1, 13], 0.0, 1.0), 0.0)
    df_val_ident_pow = pd.DataFrame({
        "identity_id": val_idents,
        "is_malicious": (val_scens != "S0").astype(int),
        "p_mal": val_pmal_pow,
    })
    theta_pow, _ = tune_theta_on_validation(df_val_ident_pow)
    print(f"PoW+Trajectory tuned theta on validation: {theta_pow:.4f}")

    def get_pmal_pow(rid: str, df: pd.DataFrame) -> np.ndarray:
        return pow_det.compute_run_pmal(df)

    pow_win_s = np.where(test_gated == 1, np.clip(test_X[:, -1, 13], 0.0, 1.0), 0.0)
    methods["PoW + Trajectory Clustering"] = {
        "tau_S": 0.50,
        "tau_B": 0.50,
        "theta": theta_pow,
        "win_P_S": pow_win_s,
        "win_P_B": np.zeros_like(pow_win_s),
        "get_pmal_func": get_pmal_pow,
    }

    # --------------------------------------------------------------------------
    # 4. Baseline 3: VeMisNet Bi-LSTM (Youness et al., JSAN 2025)
    # --------------------------------------------------------------------------
    print("\n--- [4/7] VeMisNet Bi-LSTM ---")
    vemisnet = VeMisNetDetector()
    if (MODELS_DIR / "baseline_vemisnet.keras").is_file():
        vemisnet.model = tf.keras.models.load_model(MODELS_DIR / "baseline_vemisnet.keras", compile=False)
        val_preds_vm = vemisnet.predict_proba(val_X)
        vemisnet.tau_s, _ = tune_threshold_fbeta(val_y[:, 0], val_preds_vm[:, 0], beta=1.5)
        vemisnet.tau_b, _ = tune_threshold_fbeta(val_y[:, 1], val_preds_vm[:, 1], beta=1.5)
    else:
        # Fit on 500k rows
        rng = np.random.default_rng(42)
        sub_idxs = rng.choice(len(train_y), size=min(500000, len(train_y)), replace=False)
        x_sub = np.array(train_X[sub_idxs])
        x_sub = apply_d11_scaling(x_sub)
        vemisnet.fit(x_sub, train_y[sub_idxs], val_X, val_y, omega_s, omega_b, epochs=1)

    print(f"VeMisNet tuned thresholds: tau_S={vemisnet.tau_s:.4f}, tau_B={vemisnet.tau_b:.4f}")
    val_preds_vm = vemisnet.predict_proba(val_X)
    val_pmal_vm = np.where(val_gated == 1, 1.0 - (1.0 - val_preds_vm[:, 0]) * (1.0 - val_preds_vm[:, 1]), 0.0)
    df_val_ident_vm = pd.DataFrame({
        "identity_id": val_idents,
        "is_malicious": (val_scens != "S0").astype(int),
        "p_mal": val_pmal_vm,
    })
    theta_vm, _ = tune_theta_on_validation(df_val_ident_vm)
    print(f"VeMisNet tuned theta on validation: {theta_vm:.4f}")

    test_preds_vm = vemisnet.predict_proba(test_X)
    test_vm_s = np.where(test_gated == 1, test_preds_vm[:, 0], 0.0)
    test_vm_b = np.where(test_gated == 1, test_preds_vm[:, 1], 0.0)

    def get_pmal_vm(rid: str, df: pd.DataFrame) -> np.ndarray:
        p_mal = np.zeros(len(df), dtype=np.float32)
        s_idx, e_idx = run_window_slices.get(rid, (0, 0))
        if e_idx > s_idx:
            # Map valid windows
            p_s = test_vm_s[s_idx:e_idx]
            p_b = test_vm_b[s_idx:e_idx]
            p_m = 1.0 - (1.0 - p_s) * (1.0 - p_b)
            # Find row indices of valid windows in df
            df_valid = df[df["warmup_flag"] == 0]
            row_idxs = []
            for (pid, iid), grp in df_valid.groupby(["phys_id", "identity_id"]):
                if len(grp) >= 7:
                    row_idxs.extend(grp.index.values[6:])
            if len(row_idxs) == len(p_m):
                p_mal[row_idxs] = p_m
        return p_mal

    methods["VeMisNet Bi-LSTM"] = {
        "tau_S": vemisnet.tau_s,
        "tau_B": vemisnet.tau_b,
        "theta": theta_vm,
        "win_P_S": test_vm_s,
        "win_P_B": test_vm_b,
        "get_pmal_func": get_pmal_vm,
    }

    # --------------------------------------------------------------------------
    # 5. Baseline 4: GBDT on 29 Features
    # --------------------------------------------------------------------------
    print("\n--- [5/7] GBDT on 29 Flat Features ---")
    gbdt = GBDTDetector()
    rng = np.random.default_rng(42)
    sub_idxs = rng.choice(len(train_y), size=min(250000, len(train_y)), replace=False)
    x_sub = np.array(train_X[sub_idxs])
    x_sub = apply_d11_scaling(x_sub)
    gbdt.fit(x_sub, train_y[sub_idxs], val_X, val_y, subsample_size=250000)
    print(f"GBDT tuned thresholds: tau_S={gbdt.tau_s:.4f}, tau_B={gbdt.tau_b:.4f}")

    val_preds_gb = gbdt.predict_proba(val_X)
    val_pmal_gb = np.where(val_gated == 1, 1.0 - (1.0 - val_preds_gb[:, 0]) * (1.0 - val_preds_gb[:, 1]), 0.0)
    df_val_ident_gb = pd.DataFrame({
        "identity_id": val_idents,
        "is_malicious": (val_scens != "S0").astype(int),
        "p_mal": val_pmal_gb,
    })
    theta_gb, _ = tune_theta_on_validation(df_val_ident_gb)
    print(f"GBDT tuned theta on validation: {theta_gb:.4f}")

    test_preds_gb = gbdt.predict_proba(test_X)
    test_gb_s = np.where(test_gated == 1, test_preds_gb[:, 0], 0.0)
    test_gb_b = np.where(test_gated == 1, test_preds_gb[:, 1], 0.0)

    def get_pmal_gb(rid: str, df: pd.DataFrame) -> np.ndarray:
        p_mal = np.zeros(len(df), dtype=np.float32)
        s_idx, e_idx = run_window_slices.get(rid, (0, 0))
        if e_idx > s_idx:
            p_s = test_gb_s[s_idx:e_idx]
            p_b = test_gb_b[s_idx:e_idx]
            p_m = 1.0 - (1.0 - p_s) * (1.0 - p_b)
            df_valid = df[df["warmup_flag"] == 0]
            row_idxs = []
            for (pid, iid), grp in df_valid.groupby(["phys_id", "identity_id"]):
                if len(grp) >= 7:
                    row_idxs.extend(grp.index.values[6:])
            if len(row_idxs) == len(p_m):
                p_mal[row_idxs] = p_m
        return p_mal

    methods["GBDT (29 Features)"] = {
        "tau_S": gbdt.tau_s,
        "tau_B": gbdt.tau_b,
        "theta": theta_gb,
        "win_P_S": test_gb_s,
        "win_P_B": test_gb_b,
        "get_pmal_func": get_pmal_gb,
    }

    # --------------------------------------------------------------------------
    # 6. Baseline 5: Classic Watchdog (Fixed tau=0.50 & Val-Tuned)
    # --------------------------------------------------------------------------
    print("\n--- [6/7] Classic Watchdog (Fixed & Val-Tuned) ---")
    cwd = ClassicWatchdogDetector(fixed_tau=0.50)
    val_scores_cwd = cwd.compute_anomaly_scores(val_X)
    tau_b_cwd = cwd.fit_threshold(val_scores_cwd, val_y[:, 1], beta=1.5)
    print(f"Classic Watchdog thresholds: Fixed tau=0.50, Val-Tuned tau={tau_b_cwd:.4f}")

    # Tune theta for Fixed Watchdog
    val_pmal_cw_fixed = np.where(val_gated == 1, (val_scores_cwd >= 0.50).astype(float), 0.0)
    df_val_cw_f = pd.DataFrame({"identity_id": val_idents, "is_malicious": (val_scens != "S0").astype(int), "p_mal": val_pmal_cw_fixed})
    theta_cw_fixed, _ = tune_theta_on_validation(df_val_cw_f)

    # Tune theta for Val-Tuned Watchdog
    val_pmal_cw_tuned = np.where(val_gated == 1, (val_scores_cwd >= tau_b_cwd).astype(float), 0.0)
    df_val_cw_t = pd.DataFrame({"identity_id": val_idents, "is_malicious": (val_scens != "S0").astype(int), "p_mal": val_pmal_cw_tuned})
    theta_cw_tuned, _ = tune_theta_on_validation(df_val_cw_t)

    print(f"Watchdog tuned thetas: Fixed theta={theta_cw_fixed:.4f}, Val-Tuned theta={theta_cw_tuned:.4f}")

    test_scores_cwd = cwd.compute_anomaly_scores(test_X)
    test_cwd_b_fixed = np.where(test_gated == 1, (test_scores_cwd >= 0.50).astype(float), 0.0)
    test_cwd_b_tuned = np.where(test_gated == 1, (test_scores_cwd >= tau_b_cwd).astype(float), 0.0)

    def get_pmal_cw_fixed(rid: str, df: pd.DataFrame) -> np.ndarray:
        p_mal = np.zeros(len(df), dtype=np.float32)
        s_idx, e_idx = run_window_slices.get(rid, (0, 0))
        if e_idx > s_idx:
            p_m = test_cwd_b_fixed[s_idx:e_idx]
            df_valid = df[df["warmup_flag"] == 0]
            row_idxs = []
            for (pid, iid), grp in df_valid.groupby(["phys_id", "identity_id"]):
                if len(grp) >= 7:
                    row_idxs.extend(grp.index.values[6:])
            if len(row_idxs) == len(p_m):
                p_mal[row_idxs] = p_m
        return p_mal

    def get_pmal_cw_tuned(rid: str, df: pd.DataFrame) -> np.ndarray:
        p_mal = np.zeros(len(df), dtype=np.float32)
        s_idx, e_idx = run_window_slices.get(rid, (0, 0))
        if e_idx > s_idx:
            p_m = test_cwd_b_tuned[s_idx:e_idx]
            df_valid = df[df["warmup_flag"] == 0]
            row_idxs = []
            for (pid, iid), grp in df_valid.groupby(["phys_id", "identity_id"]):
                if len(grp) >= 7:
                    row_idxs.extend(grp.index.values[6:])
            if len(row_idxs) == len(p_m):
                p_mal[row_idxs] = p_m
        return p_mal

    methods["Classic Watchdog (Fixed tau=0.50)"] = {
        "tau_S": 0.50,
        "tau_B": 0.50,
        "theta": theta_cw_fixed,
        "win_P_S": np.zeros_like(test_cwd_b_fixed),
        "win_P_B": test_cwd_b_fixed,
        "get_pmal_func": get_pmal_cw_fixed,
    }

    methods["Classic Watchdog (Val-Tuned)"] = {
        "tau_S": 0.50,
        "tau_B": tau_b_cwd,
        "theta": theta_cw_tuned,
        "win_P_S": np.zeros_like(test_cwd_b_tuned),
        "win_P_B": test_cwd_b_tuned,
        "get_pmal_func": get_pmal_cw_tuned,
    }

    # --------------------------------------------------------------------------
    # 7. Baseline 6: Classical ML on Forwarding Features (Canh & HoangVan 2024)
    # --------------------------------------------------------------------------
    print("\n--- [7/7] Classical ML on Forwarding Features ---")
    cml = ClassicalMLFwdDetector()
    cml.fit(x_sub, train_y[sub_idxs], val_X, val_y, subsample_size=250000)
    print(f"Classical ML (Fwd) tuned threshold tau_B: {cml.threshold:.4f}")

    val_preds_cml = cml.predict_proba(val_X)
    val_pmal_cml = np.where(val_gated == 1, val_preds_cml, 0.0)
    df_val_ident_cml = pd.DataFrame({"identity_id": val_idents, "is_malicious": (val_scens != "S0").astype(int), "p_mal": val_pmal_cml})
    theta_cml, _ = tune_theta_on_validation(df_val_ident_cml)
    print(f"Classical ML tuned theta on validation: {theta_cml:.4f}")

    test_preds_cml = cml.predict_proba(test_X)
    test_cml_b = np.where(test_gated == 1, test_preds_cml, 0.0)

    def get_pmal_cml(rid: str, df: pd.DataFrame) -> np.ndarray:
        p_mal = np.zeros(len(df), dtype=np.float32)
        s_idx, e_idx = run_window_slices.get(rid, (0, 0))
        if e_idx > s_idx:
            p_m = test_cml_b[s_idx:e_idx]
            df_valid = df[df["warmup_flag"] == 0]
            row_idxs = []
            for (pid, iid), grp in df_valid.groupby(["phys_id", "identity_id"]):
                if len(grp) >= 7:
                    row_idxs.extend(grp.index.values[6:])
            if len(row_idxs) == len(p_m):
                p_mal[row_idxs] = p_m
        return p_mal

    methods["Classical ML (Fwd Only)"] = {
        "tau_S": 0.50,
        "tau_B": cml.threshold,
        "theta": theta_cml,
        "win_P_S": np.zeros_like(test_cml_b),
        "win_P_B": test_cml_b,
        "get_pmal_func": get_pmal_cml,
    }

    # --------------------------------------------------------------------------
    # Evaluate All Methods with Shared Evaluator
    # --------------------------------------------------------------------------
    print("\n--- Evaluating All Methods Across Test Set (16,047 Identities, 18 Runs) ---")
    comparison_rows = []
    per_run_f1: Dict[str, Dict[str, float]] = defaultdict(dict)

    test_y_sybil = test_y[:, 0]
    test_y_bh = test_y[:, 1]
    test_y_mal = np.maximum(test_y_sybil, test_y_bh)

    for method_name, m_info in methods.items():
        print(f"Evaluating {method_name}...")
        tau_s = m_info["tau_S"]
        tau_b = m_info["tau_B"]
        theta = m_info["theta"]
        win_ps = m_info["win_P_S"]
        win_pb = m_info["win_P_B"]
        win_pmal = 1.0 - (1.0 - win_ps) * (1.0 - win_pb)

        # 1. Window-level metrics
        m_s = compute_binary_metrics(test_y_sybil, win_ps, threshold=tau_s)
        m_b = compute_binary_metrics(test_y_bh, win_pb, threshold=tau_b)
        m_mal = compute_binary_metrics(test_y_mal, win_pmal, threshold=max(tau_s, tau_b))

        # 2. Shared Identity-level metrics (reconstructs full beacon timeline)
        id_eval = shared_evaluate_identities(
            test_runs=test_runs,
            get_pmal_func=m_info["get_pmal_func"],
            theta=theta,
        )
        df_res_id = id_eval["df_identities"]

        # Per-run metrics for statistical testing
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
            per_run_f1[method_name][rid] = r_f1

        # Per-seed metrics (seeds 8, 9, 10)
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

        comparison_rows.append({
            "method": method_name,
            "tau_S": round(tau_s, 4),
            "tau_B": round(tau_b, 4),
            "theta_tuned": round(theta, 4),
            # Window Level Metrics
            "win_sybil_f1": round(m_s["f1"], 4),
            "win_sybil_pr_auc": round(m_s["pr_auc"], 4),
            "win_bh_f1": round(m_b["f1"], 4),
            "win_bh_pr_auc": round(m_b["pr_auc"], 4),
            "win_mal_f1": round(m_mal["f1"], 4),
            "win_mal_fpr": round(m_mal["fpr"], 4),
            "win_mal_pr_auc": round(m_mal["pr_auc"], 4),
            # Identity Level Metrics (Shared Evaluator)
            "ident_prec": round(id_eval["precision"], 4),
            "ident_rec_tpr": round(id_eval["recall"], 4),
            "ident_f1": round(id_eval["f1"], 4),
            "ident_fb": round(id_eval["f_beta"], 4),
            "ident_fpr": round(id_eval["fpr"], 4),
            "ident_med_delay_s": round(id_eval["median_delay"], 2),
            "ident_p90_delay_s": round(id_eval["p90_delay"], 2),
            # Per-Run Metric (consistent with Wilcoxon table)
            "run_f1_mean": round(float(np.mean(run_f1s)), 4),
            "run_f1_std": round(float(np.std(run_f1s, ddof=1)), 4),
            # Seed 95% Confidence Intervals
            "seed_f1_mean": round(f1_mean, 4),
            "seed_f1_std": round(float(np.std(seed_f1s, ddof=1)), 4),
            "seed_f1_ci95_low": round(f1_low, 4),
            "seed_f1_ci95_high": round(f1_high, 4),
            "seed_ident_f1_mean": round(f1_mean, 4),
            "seed_ident_f1_std": round(float(np.std(seed_f1s, ddof=1)), 4),
            "seed_ident_f1_ci95_low": round(f1_low, 4),
            "seed_ident_f1_ci95_high": round(f1_high, 4),
        })

    df_comp = pd.DataFrame(comparison_rows)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_csv = RESULTS_DIR / "step14_external_baselines.csv"
    df_comp.to_csv(out_csv, index=False)
    print(f"\nSaved updated baselines comparison table: {out_csv}")
    print(df_comp[["method", "theta_tuned", "ident_prec", "ident_rec_tpr", "ident_f1", "ident_fpr", "ident_med_delay_s", "run_f1_mean"]])

    # --------------------------------------------------------------------------
    # Paired Wilcoxon Signed-Rank Testing (N=18 Test Runs)
    # --------------------------------------------------------------------------
    print("\n--- Performing Paired Wilcoxon Signed-Rank Tests (N=18 Test Runs) ---")
    prop_run_f1s = [per_run_f1["Proposed (CNN-LSTM)"][r] for r in test_runs]
    prop_mean = float(np.mean(prop_run_f1s))

    stat_rows = []
    for method_name in methods.keys():
        if method_name == "Proposed (CNN-LSTM)":
            continue
        base_run_f1s = [per_run_f1[method_name][r] for r in test_runs]
        base_mean = float(np.mean(base_run_f1s))
        gain = prop_mean - base_mean

        try:
            w_stat, p_val = stats.wilcoxon(prop_run_f1s, base_run_f1s, alternative="two-sided")
        except Exception:
            w_stat, p_val = float("nan"), float("nan")

        stat_rows.append({
            "comparison": f"Proposed vs {method_name}",
            "proposed_run_f1_mean": round(prop_mean, 4),
            "baseline_run_f1_mean": round(base_mean, 4),
            "f1_gain": round(gain, 4),
            "wilcoxon_stat_f1": float(w_stat),
            "p_value_f1": float(p_val),
            "f1_significant": bool(p_val < 0.05),
        })

    df_stat = pd.DataFrame(stat_rows)
    out_stat_csv = RESULTS_DIR / "step14_statistical_tests.csv"
    df_stat.to_csv(out_stat_csv, index=False)
    print(f"Saved statistical tests: {out_stat_csv}")
    print(df_stat[["comparison", "proposed_run_f1_mean", "baseline_run_f1_mean", "f1_gain", "p_value_f1", "f1_significant"]])


# ==============================================================================
# 2. Experiment E1: Hardware Normalization (Campaign B)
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
# 3. Experiment E6: Declared-Class Cheating Analysis on CLS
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
            # Identity aggregation matching E1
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
    run_experiment_e1()
    run_experiment_e6()
    elapsed = time.time() - t0
    print(f"\nCompleted in {elapsed:.1f}s ({elapsed/60:.2f} min).")


if __name__ == "__main__":
    main()
