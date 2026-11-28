"""Step 12: Dual-head CNN-LSTM detector, threshold tuning, trust update, and blacklisting.

Specification:
- Guide Step 12 (Equations E34-E38, E43)
- Decision D7: Train on all training windows.
- Decision D8: Blacklist kept at identity level for rest of run.
- Decision D11.1: Standardisation of non-bounded score features (vdf_q, fw_n_obs) on training data.
- Architecture: Conv1D(64, k3), BN, MaxPool(2), Dropout(0.3), LSTM(64), Dropout(0.3), Dense(32, ReLU), Dense(2, Sigmoid).
  Trainable parameters: exactly 40,930.
- Loss: Equation E35 with class weights from data/class_weights.json.
- Threshold tuning: Maximise F_beta (beta = 1.5, Equation E36) on validation set only.
- Test evaluation: Standalone and Pipeline (Layer-1 Gating via E34) on natural test set and balanced test set.
- Genuine identity FPR by device class (H, M, L, Equation E43).
- Writeback: Populate P_S, P_B, P_mal (E37), trust (E38), and blacklisted (D8) into dataset files.
"""

from collections import OrderedDict
import io
import json
import os
from pathlib import Path
import pickle
import time
from typing import Dict, List, Optional, Tuple, Any

import numpy as np
import pandas as pd
from sklearn.metrics import (
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    average_precision_score,
    confusion_matrix,
)

# Suppress verbose TensorFlow warnings
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"
import tensorflow as tf
from tensorflow import keras
from tensorflow.keras import layers

from numpy.lib.stride_tricks import sliding_window_view
from src.config_loader import load_config
from src.data_dictionary import get_full_29_inputs
from src.step11_windows import apply_d11_scaling, load_scaled_windows

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RESULTS_DIR = PROJECT_ROOT / "results"
MODELS_DIR = PROJECT_ROOT / "models"


def set_reproducible_seeds(seed: int = 42) -> None:
    """Set seeds for NumPy, random, and TensorFlow for reproducibility."""
    import random
    os.environ["PYTHONHASHSEED"] = str(seed)
    random.seed(seed)
    np.random.seed(seed)
    tf.random.set_seed(seed)


def build_detector_model(
    input_shape: Tuple[int, int] = (7, 29),
    num_outputs: int = 2,
    config: Optional[Dict[str, Any]] = None,
) -> keras.Model:
    """Build the Guide Step 12 CNN-LSTM architecture.
    
    Architecture:
        1. InputLayer: (7, 29)
        2. Conv1D(64, kernel_size=3, padding='valid')
        3. BatchNormalization()
        4. MaxPooling1D(pool_size=2)
        5. Dropout(0.3)
        6. LSTM(64)
        7. Dropout(0.3)
        8. Dense(32, activation='relu')
        9. Dense(2, activation='sigmoid')

    Verification:
        Summary must report exactly 40,930 trainable parameters.
    """
    if config is None:
        cfg = load_config()
        det_cfg = cfg.get("detector", {})
    else:
        det_cfg = config.get("detector", {})

    filters = int(det_cfg.get("conv1d_filters", 64))
    kernel_size = int(det_cfg.get("conv1d_kernel", 3))
    pool_size = int(det_cfg.get("maxpool_size", 2))
    conv_drop = float(det_cfg.get("conv_dropout", 0.3))
    lstm_units = int(det_cfg.get("lstm_units", 64))
    lstm_drop = float(det_cfg.get("lstm_dropout", 0.3))
    dense_units = int(det_cfg.get("dense_units", 32))

    inputs = layers.Input(shape=input_shape, name="window_input")
    x = layers.Conv1D(filters=filters, kernel_size=kernel_size, padding="valid", name="conv1d")(inputs)
    x = layers.BatchNormalization(name="batch_norm")(x)
    x = layers.MaxPooling1D(pool_size=pool_size, name="maxpool")(x)
    x = layers.Dropout(conv_drop, name="dropout_conv")(x)
    x = layers.LSTM(lstm_units, name="lstm")(x)
    x = layers.Dropout(lstm_drop, name="dropout_lstm")(x)
    x = layers.Dense(dense_units, activation="relu", name="dense_features")(x)
    outputs = layers.Dense(num_outputs, activation="sigmoid", name="predictions")(x)

    model = keras.Model(inputs=inputs, outputs=outputs, name="vanet_dual_head_detector")
    trainable_params = sum(tf.keras.backend.count_params(w) for w in model.trainable_weights)
    if input_shape == (7, 29):
        assert trainable_params == 40930, f"Expected 40,930 trainable parameters, got {trainable_params}"
    elif input_shape == (7, 23):
        assert trainable_params == 39778, f"Expected 39,778 trainable parameters, got {trainable_params}"
    return model


def build_weighted_bce_loss(omega_s: float, omega_b: float, eps: float = 1e-7):
    """Build the weighted binary cross-entropy loss function (Equation E35).
    
    Loss = BCE_S + BCE_B
    BCE_u = - [ omega_u * y_u * log(P_u + eps) + (1 - y_u) * log(1 - P_u + eps) ]
    """
    omega_s_tf = tf.constant(omega_s, dtype=tf.float32)
    omega_b_tf = tf.constant(omega_b, dtype=tf.float32)
    eps_tf = tf.constant(eps, dtype=tf.float32)

    @tf.function
    def weighted_bce_loss(y_true, y_pred):
        y_t = tf.cast(y_true, tf.float32)
        p = tf.clip_by_value(y_pred, eps_tf, 1.0 - eps_tf)

        # Head 0: Sybil
        loss_s = -(
            omega_s_tf * y_t[:, 0] * tf.math.log(p[:, 0])
            + (1.0 - y_t[:, 0]) * tf.math.log(1.0 - p[:, 0])
        )

        # Head 1: Black-Hole
        loss_b = -(
            omega_b_tf * y_t[:, 1] * tf.math.log(p[:, 1])
            + (1.0 - y_t[:, 1]) * tf.math.log(1.0 - p[:, 1])
        )

        return tf.reduce_mean(loss_s + loss_b)

    return weighted_bce_loss


class ValidationPRAUCCallback(keras.callbacks.Callback):
    """Callback to monitor validation PR-AUC, track history, and perform early stopping.
    
    The monitored metric is the arithmetic mean of Sybil PR-AUC and Black-Hole PR-AUC:
    val_pr_auc_mean = 0.5 * (PR_AUC_S + PR_AUC_B).
    """

    def __init__(
        self,
        val_X: np.ndarray,
        val_y: np.ndarray,
        patience: int = 10,
        best_weights_path: Optional[Path] = None,
        eval_batch_size: int = 4096,
    ):
        super().__init__()
        self.val_X = val_X
        self.val_y = val_y
        self.patience = patience
        self.best_weights_path = best_weights_path
        self.eval_batch_size = eval_batch_size

        self.history_records: List[Dict[str, Any]] = []
        self.best_metric: float = -1.0
        self.best_epoch: int = -1
        self.wait_epochs: int = 0
        self.best_weights: Optional[List[np.ndarray]] = None

    def on_epoch_end(self, epoch: int, logs: Optional[Dict[str, Any]] = None):
        logs = logs or {}
        train_loss = float(logs.get("loss", 0.0))

        # Predict probabilities on full validation set
        val_preds = self.model.predict(self.val_X, batch_size=self.eval_batch_size, verbose=0)
        pr_auc_s = float(average_precision_score(self.val_y[:, 0], val_preds[:, 0]))
        pr_auc_b = float(average_precision_score(self.val_y[:, 1], val_preds[:, 1]))
        val_pr_auc_mean = 0.5 * (pr_auc_s + pr_auc_b)

        val_loss = float(logs.get("val_loss", 0.0))

        record = {
            "epoch": epoch + 1,
            "train_loss": train_loss,
            "val_loss": val_loss,
            "val_pr_auc_sybil": pr_auc_s,
            "val_pr_auc_bh": pr_auc_b,
            "val_pr_auc_mean": val_pr_auc_mean,
        }
        self.history_records.append(record)

        print(
            f"Epoch {epoch + 1:02d} - loss: {train_loss:.4f} - val_loss: {val_loss:.4f} "
            f"- val_PR_AUC_S: {pr_auc_s:.4f} - val_PR_AUC_B: {pr_auc_b:.4f} - val_mean: {val_pr_auc_mean:.4f}"
        )

        if val_pr_auc_mean > self.best_metric:
            self.best_metric = val_pr_auc_mean
            self.best_epoch = epoch + 1
            self.wait_epochs = 0
            self.best_weights = self.model.get_weights()
            if self.best_weights_path:
                self.model.save_weights(self.best_weights_path)
        else:
            self.wait_epochs += 1
            if self.wait_epochs >= self.patience:
                print(f"Early stopping triggered at epoch {epoch + 1}. Best epoch: {self.best_epoch} with val_PR_AUC: {self.best_metric:.4f}")
                self.model.stop_training = True

    def on_train_end(self, logs: Optional[Dict[str, Any]] = None):
        if self.best_weights is not None:
            print(f"Restoring best model weights from epoch {self.best_epoch} (val_PR_AUC: {self.best_metric:.4f})")
            self.model.set_weights(self.best_weights)


def compute_f_beta(prec: float, rec: float, beta: float = 1.5, eps: float = 1e-9) -> float:
    """Calculate F-beta score (Equation E36).
    
    F_beta = (1 + beta^2) * (Prec * Rec) / (beta^2 * Prec + Rec)
    """
    beta_sq = beta * beta
    denom = (beta_sq * prec) + rec
    if denom <= eps:
        return 0.0
    return (1.0 + beta_sq) * (prec * rec) / denom


def tune_thresholds(
    val_preds: np.ndarray,
    val_y: np.ndarray,
    beta: float = 1.5,
    num_grid_points: int = 200,
) -> Dict[str, Any]:
    """Find thresholds tau_S and tau_B maximizing F_beta (beta = 1.5) on validation set only.
    
    Returns:
        dict containing optimal tau_S, tau_B, and validation performance metrics.
    """
    threshold_grid = np.linspace(0.01, 0.99, num_grid_points)

    # 1. Sweep for Sybil head
    best_tau_s = 0.50
    best_fb_s = -1.0
    best_prec_s = 0.0
    best_rec_s = 0.0
    best_f1_s = 0.0

    y_s_true = val_y[:, 0]
    p_s = val_preds[:, 0]

    for t in threshold_grid:
        y_pred = (p_s >= t).astype(np.int32)
        prec = float(precision_score(y_s_true, y_pred, zero_division=0))
        rec = float(recall_score(y_s_true, y_pred, zero_division=0))
        fb = compute_f_beta(prec, rec, beta=beta)
        if fb > best_fb_s:
            best_fb_s = fb
            best_tau_s = float(t)
            best_prec_s = prec
            best_rec_s = rec
            best_f1_s = float(f1_score(y_s_true, y_pred, zero_division=0))

    # 2. Sweep for Black-Hole head
    best_tau_b = 0.50
    best_fb_b = -1.0
    best_prec_b = 0.0
    best_rec_b = 0.0
    best_f1_b = 0.0

    y_b_true = val_y[:, 1]
    p_b = val_preds[:, 1]

    for t in threshold_grid:
        y_pred = (p_b >= t).astype(np.int32)
        prec = float(precision_score(y_b_true, y_pred, zero_division=0))
        rec = float(recall_score(y_b_true, y_pred, zero_division=0))
        fb = compute_f_beta(prec, rec, beta=beta)
        if fb > best_fb_b:
            best_fb_b = fb
            best_tau_b = float(t)
            best_prec_b = prec
            best_rec_b = rec
            best_f1_b = float(f1_score(y_b_true, y_pred, zero_division=0))

    results = {
        "beta": beta,
        "sybil": {
            "tau_S": round(best_tau_s, 4),
            "val_f_beta": round(best_fb_s, 4),
            "val_precision": round(best_prec_s, 4),
            "val_recall": round(best_rec_s, 4),
            "val_f1": round(best_f1_s, 4),
        },
        "black_hole": {
            "tau_B": round(best_tau_b, 4),
            "val_f_beta": round(best_fb_b, 4),
            "val_precision": round(best_prec_b, 4),
            "val_recall": round(best_rec_b, 4),
            "val_f1": round(best_f1_b, 4),
        },
    }
    return results


def compute_metrics(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    y_pred_binary: np.ndarray,
    beta: float = 1.5,
) -> Dict[str, float]:
    """Compute precision, recall, F1, F-beta, FPR, ROC-AUC, and PR-AUC."""
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred_binary, labels=[0, 1]).ravel()
    prec = float(precision_score(y_true, y_pred_binary, zero_division=0))
    rec = float(recall_score(y_true, y_pred_binary, zero_division=0))
    f1 = float(f1_score(y_true, y_pred_binary, zero_division=0))
    f_beta = compute_f_beta(prec, rec, beta=beta)
    fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0

    try:
        roc_auc = float(roc_auc_score(y_true, y_prob))
    except Exception:
        roc_auc = float("nan")

    try:
        pr_auc = float(average_precision_score(y_true, y_prob))
    except Exception:
        pr_auc = float("nan")

    return {
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "f_beta": f_beta,
        "fpr": fpr,
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "tp": int(tp),
        "fp": int(fp),
        "tn": int(tn),
        "fn": int(fn),
    }


def evaluate_predictions(
    y_true_pair: np.ndarray,
    y_prob_pair: np.ndarray,
    is_gated: np.ndarray,
    tau_s: float,
    tau_b: float,
    beta: float = 1.5,
) -> Dict[str, Dict[str, Dict[str, float]]]:
    """Evaluate detector both standalone (all test windows) and pipeline (only gated windows).
    
    Returns metrics per output (P_S, P_B) and for y_mal (E37).
    """
    p_s = y_prob_pair[:, 0]
    p_b = y_prob_pair[:, 1]
    y_s = y_true_pair[:, 0]
    y_b = y_true_pair[:, 1]

    # Combined malicious ground truth and probability (Equation E37)
    y_mal_true = np.maximum(y_s, y_b)
    p_mal = 1.0 - (1.0 - p_s) * (1.0 - p_b)

    # 1. Standalone Evaluation (all test windows)
    y_s_pred_standalone = (p_s >= tau_s).astype(np.int32)
    y_b_pred_standalone = (p_b >= tau_b).astype(np.int32)
    y_mal_pred_standalone = np.maximum(y_s_pred_standalone, y_b_pred_standalone)

    res_standalone = {
        "P_S": compute_metrics(y_s, p_s, y_s_pred_standalone, beta=beta),
        "P_B": compute_metrics(y_b, p_b, y_b_pred_standalone, beta=beta),
        "y_mal": compute_metrics(y_mal_true, p_mal, y_mal_pred_standalone, beta=beta),
    }

    # 2. Pipeline Evaluation (only gated windows via E34, others genuine)
    # If not gated: prediction is forced to 0
    p_s_pipe = np.where(is_gated == 1, p_s, 0.0)
    p_b_pipe = np.where(is_gated == 1, p_b, 0.0)
    p_mal_pipe = np.where(is_gated == 1, p_mal, 0.0)

    y_s_pred_pipe = (p_s_pipe >= tau_s).astype(np.int32)
    y_b_pred_pipe = (p_b_pipe >= tau_b).astype(np.int32)
    y_mal_pred_pipe = np.maximum(y_s_pred_pipe, y_b_pred_pipe)

    res_pipeline = {
        "P_S": compute_metrics(y_s, p_s_pipe, y_s_pred_pipe, beta=beta),
        "P_B": compute_metrics(y_b, p_b_pipe, y_b_pred_pipe, beta=beta),
        "y_mal": compute_metrics(y_mal_true, p_mal_pipe, y_mal_pred_pipe, beta=beta),
    }

    return {
        "standalone": res_standalone,
        "pipeline": res_pipeline,
    }


def evaluate_fpr_by_device_class(
    y_true_mal: np.ndarray,
    y_pred_mal_pipeline: np.ndarray,
    device_classes: np.ndarray,
) -> Dict[str, Dict[str, Any]]:
    """Compute FPR of genuine identities by device class (H, M, L) under pipeline (Equation E43)."""
    results = {}
    classes = ["H", "M", "L"]

    for cls in classes:
        mask_cls = (device_classes == cls) & (y_true_mal == 0)  # Genuine of class cls
        total_genuine_cls = int(mask_cls.sum())
        if total_genuine_cls > 0:
            fp_cls = int((y_pred_mal_pipeline[mask_cls] == 1).sum())
            tn_cls = total_genuine_cls - fp_cls
            fpr_cls = fp_cls / total_genuine_cls
        else:
            fp_cls = 0
            tn_cls = 0
            fpr_cls = 0.0

        results[cls] = {
            "total_genuine": total_genuine_cls,
            "false_positives": fp_cls,
            "true_negatives": tn_cls,
            "fpr": round(fpr_cls, 5),
        }

    return results


def update_single_run_dataset(
    run_id: str,
    model: keras.Model,
    raw_scaler: Any,
    tau_s: float,
    tau_b: float,
    theta: float = 0.2450,
    data_dir: Path = DATA_DIR,
    trust_past_weight: float = 0.7,
    trust_new_weight: float = 0.3,
) -> Dict[str, Any]:
    """Extract windows, run model inference, and write predictions, trust (E38), and blacklist (D12.1 and D8) back to dataset files."""
    parquet_path = data_dir / f"{run_id}.parquet"
    csv_path = data_dir / f"{run_id}.csv"
    if not parquet_path.is_file():
        return {}

    df = pd.read_parquet(parquet_path)
    cols_29 = get_full_29_inputs()

    # Pre-allocate output arrays
    p_s_col = np.zeros(len(df), dtype=np.float32)
    p_b_col = np.zeros(len(df), dtype=np.float32)
    p_mal_col = np.zeros(len(df), dtype=np.float32)
    trust_col = np.ones(len(df), dtype=np.float32)
    blacklisted_col = np.zeros(len(df), dtype=np.int32)
    blacklisted_d8_col = np.zeros(len(df), dtype=np.int32)

    df_valid = df[df["warmup_flag"] == 0]
    windows = []
    row_indices = []

    for ident, grp in df_valid.groupby("identity_id", sort=False):
        if len(grp) >= 7:
            w = np.swapaxes(sliding_window_view(grp[cols_29].values.astype(np.float32), 7, axis=0), 1, 2)
            windows.append(w)
            row_indices.extend(grp.index.values[6:])

    if len(windows) > 0:
        X = np.vstack(windows)
        # Standardize 13 raw features
        X[:, :, :13] = raw_scaler.transform(X[:, :, :13].reshape(-1, 13)).reshape(-1, 7, 13)
        # Standardize cols 23 and 24 (Decision D11.1)
        X = apply_d11_scaling(X)
        preds = model.predict(X, batch_size=4096, verbose=0)

        # Populate prediction probabilities for gated windows
        ss_arr = df["ss"].values
        t_ss_arr = df["t_ss"].values
        bh_arr = df["bh_score"].values
        t_bh_arr = df["t_bh"].values

        for i, r_idx in enumerate(row_indices):
            ss = ss_arr[r_idx]
            t_ss = t_ss_arr[r_idx]
            bh = bh_arr[r_idx]
            t_bh = t_bh_arr[r_idx]

            # Equation E34 gating: SS > T_ss OR BH_score > T_bh
            if (ss > t_ss) or (bh > t_bh):
                p_s_col[r_idx] = float(preds[i, 0])
                p_b_col[r_idx] = float(preds[i, 1])
            else:
                p_s_col[r_idx] = 0.0
                p_b_col[r_idx] = 0.0

    # Combined malicious probability (Equation E37)
    p_mal_col = 1.0 - ((1.0 - p_s_col) * (1.0 - p_b_col))

    # Sequential Trust (Equation E38), Blacklisting under D12.1 (Trust < theta), and D8 (P_S >= tau_S or P_B >= tau_B)
    groups = df.groupby("identity_id", sort=False)
    for ident, grp in groups:
        indices = grp.index.values
        current_trust = 1.0
        bl_d8 = 0
        bl_d12_1 = 0

        for r_idx in indices:
            ps = p_s_col[r_idx]
            pb = p_b_col[r_idx]
            pmal = p_mal_col[r_idx]

            # D8 baseline rule: single window above threshold
            if (ps >= tau_s) or (pb >= tau_b):
                bl_d8 = 1

            # Sequential Trust update (E38)
            current_trust = (trust_past_weight * current_trust) + (trust_new_weight * (1.0 - pmal))

            # D12.1 adopted rule: Trust < theta
            if current_trust < theta:
                bl_d12_1 = 1

            trust_col[r_idx] = current_trust
            blacklisted_d8_col[r_idx] = bl_d8
            blacklisted_col[r_idx] = bl_d12_1

    df["P_S"] = p_s_col
    df["P_B"] = p_b_col
    df["P_mal"] = p_mal_col
    df["trust"] = trust_col
    df["blacklisted"] = blacklisted_col
    df["blacklisted_d8"] = blacklisted_d8_col

    df.to_parquet(parquet_path, index=False)
    df.to_csv(csv_path, index=False)

    return {
        "run_id": run_id,
        "rows": len(df),
        "blacklisted_rows": int(blacklisted_col.sum()),
        "blacklisted_d8_rows": int(blacklisted_d8_col.sum()),
        "mean_trust": float(np.mean(trust_col)),
    }

