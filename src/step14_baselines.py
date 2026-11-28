"""Step 14 Part B: External Benchmarks & Baseline Models Implementation.

Specifications (Guide Step 14 / docs/baselines_plan.md):
1. Voiceprint (Yao et al., IEEE TVT 2018/2019):
   - Multi-RSU RSSI sequence matching via DTW distance for Sybil detection (C1).
2. PoW + Trajectory Clustering (Baza et al. 2020 / Khan et al. 2021):
   - Discrete trajectory distance + VDF/PoW response verification for Sybil detection (C1).
3. VeMisNet-style Bi-LSTM (Youness et al., JSAN 2025):
   - Bidirectional LSTM on 8 raw vehicular kinematic observables for Sybil & Black-Hole.
4. GBDT on 29 Features (Chen & Guestrin / Ke et al.):
   - Gradient boosted trees (HistGradientBoostingClassifier) on all 29 flat features.
5. Classic Watchdog (Marti et al., MobiCom 2000):
   - Overhearing forwarding monitor with fixed/tuned threshold and NO link-quality correction.
6. Classical ML on Forwarding Features (Canh & HoangVan 2024):
   - Random Forest on 5 forwarding features (fw_n_obs, fw_FR, fw_phat, fw_BR, fw_DD).
7. Proposed Method (CNN-LSTM + D12.1 Rule):
   - Dual-head Conv1D-LSTM on 29 spatio-temporal-VDF-forwarding inputs.

CPU thread limits:
- Strictly capped to at most 4 CPU threads to avoid contention.
"""

from collections import defaultdict
import os
import sys

# Cap CPU threads before importing numerical and ML libraries
os.environ["OMP_NUM_THREADS"] = "4"
os.environ["TF_NUM_INTRAOP_THREADS"] = "4"
os.environ["TF_NUM_INTEROP_THREADS"] = "2"
os.environ["MKL_NUM_THREADS"] = "4"
os.environ["OPENBLAS_NUM_THREADS"] = "4"
os.environ["VECLIB_MAXIMUM_THREADS"] = "4"
os.environ["NUMEXPR_NUM_THREADS"] = "4"
os.environ["TF_ENABLE_ONEDNN_OPTS"] = "0"
os.environ["MPLCONFIGDIR"] = "results/.mpl"

import json
from pathlib import Path
import pickle
import time
from typing import Dict, List, Optional, Tuple, Any

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.step11_windows import apply_d11_scaling

DATA_DIR = PROJECT_ROOT / "data"
MODELS_DIR = PROJECT_ROOT / "models"
RESULTS_DIR = PROJECT_ROOT / "results"

# 8 Kinematic feature indices among the 29 model inputs for VeMisNet
# [0: claimed_x, 1: claimed_y, 2: claimed_speed, 3: claimed_accel, 4: claimed_heading,
#  7: beacon_interval, 8: pos_jump, 9: heading_change]
KINEMATIC_INDICES = [0, 1, 2, 3, 4, 7, 8, 9]

# 5 Forwarding feature indices for Canh & HoangVan (2024)
# [24: fw_n_obs, 25: fw_FR, 26: fw_phat, 27: fw_BR, 28: fw_DD]
FORWARDING_INDICES = [24, 25, 26, 27, 28]


# ==============================================================================
# 1. Metric & Statistical Helpers
# ==============================================================================

def compute_f_beta(prec: float, rec: float, beta: float = 1.5, eps: float = 1e-9) -> float:
    """Calculate F-beta score (Equation E36)."""
    beta_sq = beta * beta
    denom = (beta_sq * prec) + rec
    if denom <= eps:
        return 0.0
    return (1.0 + beta_sq) * (prec * rec) / denom


def compute_binary_metrics(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    threshold: float = 0.5,
    beta: float = 1.5,
) -> Dict[str, float]:
    """Calculate comprehensive classification metrics at a given decision threshold."""
    y_pred = (y_prob >= threshold).astype(np.int32)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    prec = float(precision_score(y_true, y_pred, zero_division=0))
    rec = float(recall_score(y_true, y_pred, zero_division=0))
    f1 = float(f1_score(y_true, y_pred, zero_division=0))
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


def tune_threshold_fbeta(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    beta: float = 1.5,
    num_points: int = 100,
) -> Tuple[float, float]:
    """Find threshold maximizing F_beta on validation probabilities."""
    thresholds = np.linspace(0.01, 0.99, num_points)
    best_t = 0.50
    best_fb = -1.0
    for t in thresholds:
        y_pred = (y_prob >= t).astype(np.int32)
        prec = float(precision_score(y_true, y_pred, zero_division=0))
        rec = float(recall_score(y_true, y_pred, zero_division=0))
        fb = compute_f_beta(prec, rec, beta=beta)
        if fb > best_fb:
            best_fb = fb
            best_t = float(t)
    return best_t, best_fb


def compute_identity_metrics(
    df_identities: pd.DataFrame,
    p_mal_col: str = "P_mal",
    theta: float = 0.2450,
    trust_past_weight: float = 0.7,
    trust_new_weight: float = 0.3,
    beta: float = 1.5,
) -> Dict[str, Any]:
    """Compute identity-level detection metrics under Decision D12.1 sequential trust rule.

    Trust updates: Trust_t = 0.7 * Trust_{t-1} + 0.3 * (1 - P_mal,t).
    Identity is blacklisted from first beacon with Trust < theta.
    """
    records = []
    for (ident_id, phys_id, scen, is_mal), grp in df_identities.groupby(
        ["identity_id", "phys_id", "scenario", "is_malicious"], sort=False
    ):
        t_vals = grp["t"].values
        p_mal_vals = grp[p_mal_col].values

        current_trust = 1.0
        detected = False
        t_det = None

        for idx, pmal in enumerate(p_mal_vals):
            current_trust = (trust_past_weight * current_trust) + (trust_new_weight * (1.0 - pmal))
            if current_trust < theta and not detected:
                detected = True
                t_det = float(t_vals[idx])

        records.append({
            "identity_id": ident_id,
            "phys_id": phys_id,
            "is_malicious": int(is_mal),
            "scenario": scen,
            "detected": detected,
            "t_first": float(t_vals[0]),
            "t_det": t_det,
            "delay": (t_det - float(t_vals[0])) if detected else None,
        })

    df_res = pd.DataFrame(records)
    y_true = df_res["is_malicious"].values
    y_pred = df_res["detected"].astype(int).values

    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    prec = float(precision_score(y_true, y_pred, zero_division=0))
    rec = float(recall_score(y_true, y_pred, zero_division=0))
    f1 = float(f1_score(y_true, y_pred, zero_division=0))
    f_beta = compute_f_beta(prec, rec, beta=beta)
    fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0

    detected_delays = df_res[df_res["detected"] & (df_res["is_malicious"] == 1)]["delay"].dropna().values
    med_delay = float(np.median(detected_delays)) if len(detected_delays) > 0 else 0.0
    p90_delay = float(np.percentile(detected_delays, 90)) if len(detected_delays) > 0 else 0.0

    return {
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "f_beta": f_beta,
        "fpr": fpr,
        "tp": int(tp),
        "fp": int(fp),
        "tn": int(tn),
        "fn": int(fn),
        "median_delay": med_delay,
        "p90_delay": p90_delay,
        "total_identities": len(df_res),
    }


def compute_confidence_interval(values: List[float], confidence: float = 0.95) -> Tuple[float, float, float]:
    """Compute mean and 95% confidence interval using Student-t distribution (Equation E45)."""
    n = len(values)
    mean_val = float(np.mean(values))
    if n <= 1:
        return mean_val, mean_val, mean_val
    std_err = float(stats.sem(values))
    h = float(std_err * stats.t.ppf((1 + confidence) / 2.0, n - 1))
    return mean_val, mean_val - h, mean_val + h


# ==============================================================================
# 2. Baseline 1: Voiceprint (Yao et al., IEEE TVT 2018/2019)
# ==============================================================================

class VoiceprintDetector:
    """Voiceprint: Physical-layer RSSI sequence similarity for Sybil detection.

    Computes pairwise DTW / RSSI trajectory distance across concurrently active
    identities at the RSU. Identities with matching RSSI sequences (d_min < tau)
    are classified as Sybils transmitted by the same physical vehicle antenna.
    """

    def __init__(self, sigma_dtw: float = 3.0):
        self.sigma_dtw = sigma_dtw
        self.threshold: float = 0.50

    def compute_anomaly_scores(
        self,
        X: np.ndarray,
        run_ids: np.ndarray,
        t_vals: np.ndarray,
        time_tolerance: float = 1.0,
    ) -> np.ndarray:
        """Compute Voiceprint Sybil anomaly scores across sliding windows.

        X: (N, 7, 29) window array. Feature 6 is rssi_dbm.
        """
        rssi_series = X[:, :, 6]  # (N, 7)
        scores = np.zeros(len(X), dtype=np.float32)

        # Group by run_id
        for rid in np.unique(run_ids):
            run_mask = np.where(run_ids == rid)[0]
            r_times = t_vals[run_mask]
            r_rssi = rssi_series[run_mask]

            # Quantize time into 1-second buckets
            time_buckets = np.round(r_times).astype(np.int32)
            unique_buckets = np.unique(time_buckets)

            for b in unique_buckets:
                b_idxs = np.where(time_buckets == b)[0]
                n_b = len(b_idxs)
                if n_b <= 1:
                    # Sole identity in bucket: no concurrent neighbor to match
                    for idx in b_idxs:
                        scores[run_mask[idx]] = 0.0
                    continue

                b_series = r_rssi[b_idxs]  # (n_b, 7)
                # Compute pairwise Euclidean / sequence differences across length 7
                diffs = b_series[:, None, :] - b_series[None, :, :]  # (n_b, n_b, 7)
                # L2 distance across the 7 timesteps
                dist_mat = np.linalg.norm(diffs, axis=2)  # (n_b, n_b)
                np.fill_diagonal(dist_mat, np.inf)

                min_dists = np.min(dist_mat, axis=1)  # (n_b,)
                # Convert distance to similarity score in [0, 1]
                p_s = np.exp(-min_dists / self.sigma_dtw)

                for k, idx in enumerate(b_idxs):
                    scores[run_mask[idx]] = p_s[k]

        return scores

    def fit_threshold(self, val_scores: np.ndarray, val_y_sybil: np.ndarray, beta: float = 1.5) -> float:
        """Tune decision threshold on validation set to maximize F_beta."""
        self.threshold, _ = tune_threshold_fbeta(val_y_sybil, val_scores, beta=beta)
        return self.threshold


# ==============================================================================
# 3. Baseline 2: PoW + Trajectory Clustering (Baza et al. 2020 / Khan et al. 2021)
# ==============================================================================

class PoWTrajectoryDetector:
    """PoW + Trajectory Clustering: Discrete trajectory distance + VDF response.

    Identities within spatial cluster (D_traj <= eps_traj) exhibiting high VDF
    solving delay (divided compute power on single vehicle) are flagged as Sybils.
    """

    def __init__(self, eps_traj: float = 35.0):
        self.eps_traj = eps_traj
        self.threshold: float = 0.50

    def compute_anomaly_scores(
        self,
        X: np.ndarray,
        run_ids: np.ndarray,
        t_vals: np.ndarray,
    ) -> np.ndarray:
        """Compute PoW + Trajectory Sybil anomaly scores.

        X: (N, 7, 29). Features 0, 1 are claimed_x, claimed_y. Feature 13 is vdf_score.
        """
        coords = X[:, :, 0:2]  # (N, 7, 2)
        vdf_scores = np.clip(X[:, -1, 13], 0.0, 1.0)  # (N,)
        scores = np.zeros(len(X), dtype=np.float32)

        for rid in np.unique(run_ids):
            run_mask = np.where(run_ids == rid)[0]
            r_times = t_vals[run_mask]
            r_coords = coords[run_mask]
            r_vdf = vdf_scores[run_mask]

            time_buckets = np.round(r_times).astype(np.int32)
            unique_buckets = np.unique(time_buckets)

            for b in unique_buckets:
                b_idxs = np.where(time_buckets == b)[0]
                n_b = len(b_idxs)
                if n_b <= 1:
                    for idx in b_idxs:
                        scores[run_mask[idx]] = 0.0
                    continue

                b_coords = r_coords[b_idxs]  # (n_b, 7, 2)
                # Compute pairwise trajectory distance (max Euclidean displacement across the 7 timesteps)
                diff_xy = b_coords[:, None, :, :] - b_coords[None, :, :, :]  # (n_b, n_b, 7, 2)
                dist_per_step = np.linalg.norm(diff_xy, axis=3)  # (n_b, n_b, 7)
                traj_dist = np.max(dist_per_step, axis=2)  # (n_b, n_b)
                np.fill_diagonal(traj_dist, np.inf)

                # Pairwise co-location flag
                colocated = (traj_dist <= self.eps_traj).astype(float)
                # Combine co-location with VDF solving score
                vdf_pair = 0.5 * (r_vdf[b_idxs][:, None] + r_vdf[b_idxs][None, :])
                joint_score = np.max(colocated * vdf_pair, axis=1)

                for k, idx in enumerate(b_idxs):
                    scores[run_mask[idx]] = joint_score[k]

        return scores

    def fit_threshold(self, val_scores: np.ndarray, val_y_sybil: np.ndarray, beta: float = 1.5) -> float:
        self.threshold, _ = tune_threshold_fbeta(val_y_sybil, val_scores, beta=beta)
        return self.threshold


# ==============================================================================
# 4. Baseline 3: VeMisNet-style Bi-LSTM (Youness et al., JSAN 2025)
# ==============================================================================

def build_vemisnet_model(input_shape: Tuple[int, int] = (7, 8)) -> Any:
    """Construct VeMisNet dual-head Bidirectional LSTM architecture."""
    import tensorflow as tf
    from tensorflow.keras import layers, models

    inputs = layers.Input(shape=input_shape, name="kinematics_input")
    x = layers.Bidirectional(layers.LSTM(64, return_sequences=False), name="bilstm_64")(inputs)
    x = layers.Dropout(0.3, name="dropout_1")(x)
    x = layers.Dense(32, activation="relu", name="dense_32")(x)
    outputs = layers.Dense(2, activation="sigmoid", name="predictions")(x)

    model = models.Model(inputs=inputs, outputs=outputs, name="VeMisNet_BiLSTM")
    return model


class VeMisNetDetector:
    """VeMisNet: Bidirectional LSTM misbehavior detector on 8 kinematic features."""

    def __init__(self, model_path: Optional[Path] = None):
        self.model_path = model_path or (MODELS_DIR / "baseline_vemisnet.keras")
        self.model: Optional[Any] = None
        self.tau_s: float = 0.50
        self.tau_b: float = 0.50

    def fit(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_val: np.ndarray,
        y_val: np.ndarray,
        omega_s: float,
        omega_b: float,
        batch_size: int = 512,
        epochs: int = 1,
    ) -> None:
        """Train VeMisNet dual-head Bi-LSTM on 8 kinematic features."""
        import tensorflow as tf

        self.model = build_vemisnet_model(input_shape=(7, len(KINEMATIC_INDICES)))

        # Weighted BCE loss matching Equation E35
        def weighted_bce_loss(y_true, y_pred):
            eps = 1e-7
            y_pred = tf.clip_by_value(y_pred, eps, 1.0 - eps)
            loss_s = - (omega_s * y_true[:, 0] * tf.math.log(y_pred[:, 0]) +
                        (1.0 - y_true[:, 0]) * tf.math.log(1.0 - y_pred[:, 0]))
            loss_b = - (omega_b * y_true[:, 1] * tf.math.log(y_pred[:, 1]) +
                        (1.0 - y_true[:, 1]) * tf.math.log(1.0 - y_pred[:, 1]))
            return tf.reduce_mean(loss_s + loss_b)

        self.model.compile(
            optimizer=tf.keras.optimizers.Adam(learning_rate=0.001),
            loss=weighted_bce_loss,
        )

        train_kin = X_train[:, :, KINEMATIC_INDICES]
        val_kin = X_val[:, :, KINEMATIC_INDICES]

        self.model.fit(
            train_kin,
            y_train,
            validation_data=(val_kin, y_val),
            batch_size=batch_size,
            epochs=epochs,
            verbose=1,
        )

        # Save model
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        self.model.save(self.model_path)

        # Tune thresholds on validation
        val_preds = self.model.predict(val_kin, batch_size=4096, verbose=0)
        self.tau_s, _ = tune_threshold_fbeta(y_val[:, 0], val_preds[:, 0], beta=1.5)
        self.tau_b, _ = tune_threshold_fbeta(y_val[:, 1], val_preds[:, 1], beta=1.5)

    def predict_proba(self, X: np.ndarray, batch_size: int = 4096) -> np.ndarray:
        """Predict probabilities for Sybil and Black-Hole [P_S, P_B]."""
        if self.model is None:
            import tensorflow as tf
            self.model = tf.keras.models.load_model(self.model_path, compile=False)
        kin = X[:, :, KINEMATIC_INDICES]
        return self.model.predict(kin, batch_size=batch_size, verbose=0)


# ==============================================================================
# 5. Baseline 4: GBDT on 29 Features (Chen & Guestrin / Ke et al.)
# ==============================================================================

class GBDTDetector:
    """Gradient Boosted Decision Trees on the full 29 flat features."""

    def __init__(self):
        self.clf_sybil: Optional[HistGradientBoostingClassifier] = None
        self.clf_bh: Optional[HistGradientBoostingClassifier] = None
        self.tau_s: float = 0.50
        self.tau_b: float = 0.50

    def fit(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_val: np.ndarray,
        y_val: np.ndarray,
        subsample_size: int = 250000,
        random_state: int = 42,
    ) -> None:
        """Fit GBDT classifiers for Sybil and Black-Hole heads on anchor frame features."""
        # Feature vector at latest anchor frame t_W (shape N, 29)
        train_flat = X_train[:, -1, :]
        val_flat = X_val[:, -1, :]

        # Subsample training data if needed to protect CPU budget
        n_train = len(train_flat)
        if n_train > subsample_size:
            rng = np.random.default_rng(random_state)
            sub_idxs = rng.choice(n_train, size=subsample_size, replace=False)
            x_fit = train_flat[sub_idxs]
            y_fit_s = y_train[sub_idxs, 0]
            y_fit_b = y_train[sub_idxs, 1]
        else:
            x_fit = train_flat
            y_fit_s = y_train[:, 0]
            y_fit_b = y_train[:, 1]

        # 1. Fit Sybil GBDT
        self.clf_sybil = HistGradientBoostingClassifier(
            max_iter=100,
            max_depth=6,
            learning_rate=0.05,
            class_weight="balanced",
            random_state=random_state,
        )
        self.clf_sybil.fit(x_fit, y_fit_s)

        # 2. Fit Black-Hole GBDT
        self.clf_bh = HistGradientBoostingClassifier(
            max_iter=100,
            max_depth=6,
            learning_rate=0.05,
            class_weight="balanced",
            random_state=random_state,
        )
        self.clf_bh.fit(x_fit, y_fit_b)

        # Tune thresholds on validation
        val_p_s = self.clf_sybil.predict_proba(val_flat)[:, 1]
        val_p_b = self.clf_bh.predict_proba(val_flat)[:, 1]

        self.tau_s, _ = tune_threshold_fbeta(y_val[:, 0], val_p_s, beta=1.5)
        self.tau_b, _ = tune_threshold_fbeta(y_val[:, 1], val_p_b, beta=1.5)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Return [P_S, P_B] probabilities on flat anchor frame features."""
        x_flat = X[:, -1, :]
        p_s = self.clf_sybil.predict_proba(x_flat)[:, 1]
        p_b = self.clf_bh.predict_proba(x_flat)[:, 1]
        return np.column_stack([p_s, p_b])


# ==============================================================================
# 6. Baseline 5: Classic Watchdog (Marti et al., MobiCom 2000)
# ==============================================================================

class ClassicWatchdogDetector:
    """Classic Watchdog: Overhearing monitor without link quality or channel loss correction.

    Flags black-hole if observed forwarding ratio FR_obs < tau_wd for nodes with n_obs >= 1.
    """

    def __init__(self, fixed_tau: float = 0.50):
        self.fixed_tau = fixed_tau
        self.tuned_tau: float = 0.50

    def compute_anomaly_scores(self, X: np.ndarray) -> np.ndarray:
        """Compute watchdog Black-Hole anomaly score: P_B = max(0, 1 - FR_obs) for n_obs >= 1."""
        # fw_n_obs is index 24 (standardized); fw_FR is index 25 (bounded in [0, 1])
        # Recover observation count from raw feature or use fw_n_obs > -1.0
        n_obs = X[:, -1, 24]
        fr = np.clip(X[:, -1, 25], 0.0, 1.0)

        # Score is 1 - FR if observed, else 0
        p_b = np.where(n_obs > -1.1, 1.0 - fr, 0.0)
        return p_b

    def fit_threshold(self, val_scores: np.ndarray, val_y_bh: np.ndarray, beta: float = 1.5) -> float:
        self.tuned_tau, _ = tune_threshold_fbeta(val_y_bh, val_scores, beta=beta)
        return self.tuned_tau


# ==============================================================================
# 7. Baseline 6: Classical ML on Forwarding Features (Canh & HoangVan 2024)
# ==============================================================================

class ClassicalMLFwdDetector:
    """Classical ML on 5 Forwarding Features: Canh & HoangVan (2024).

    Features: fw_n_obs, fw_FR, fw_phat, fw_BR, fw_DD.
    Model: Random Forest on forwarding evidence only.
    """

    def __init__(self):
        self.clf: Optional[RandomForestClassifier] = None
        self.threshold: float = 0.50

    def fit(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_val: np.ndarray,
        y_val: np.ndarray,
        subsample_size: int = 250000,
        random_state: int = 42,
    ) -> None:
        train_fwd = X_train[:, -1, :][:, FORWARDING_INDICES]
        val_fwd = X_val[:, -1, :][:, FORWARDING_INDICES]

        n_train = len(train_fwd)
        if n_train > subsample_size:
            rng = np.random.default_rng(random_state)
            sub_idxs = rng.choice(n_train, size=subsample_size, replace=False)
            x_fit = train_fwd[sub_idxs]
            y_fit = y_train[sub_idxs, 1]
        else:
            x_fit = train_fwd
            y_fit = y_train[:, 1]

        self.clf = RandomForestClassifier(
            n_estimators=50,
            max_depth=10,
            class_weight="balanced",
            random_state=random_state,
            n_jobs=4,
        )
        self.clf.fit(x_fit, y_fit)

        val_probs = self.clf.predict_proba(val_fwd)[:, 1]
        self.threshold, _ = tune_threshold_fbeta(y_val[:, 1], val_probs, beta=1.5)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Return Black-Hole probability on 5 forwarding features."""
        x_fwd = X[:, -1, :][:, FORWARDING_INDICES]
        return self.clf.predict_proba(x_fwd)[:, 1]

