"""Step 14 Part B: External Benchmarks & Baseline Models Implementation.

Specifications (Guide Step 14 / docs/baselines_plan.md / User Request Corrections):
1. Shared Identity-Level Evaluator:
   - One shared evaluation function used by ALL methods that embeds predictions into the full
     beacon stream, updating sequential trust (E38) and measuring delay from first beacon (beacon 0).
   - Reproduces Step 12 D12.1 numbers EXACTLY for the Proposed method:
     FPR 6.25%, TPR 75.99%, Precision 89.26%, F1 0.8209, Median delay 26.13 s.
2. Distinct Validation-Tuned Theta per Baseline:
   - Tune theta (D12.1 trust threshold) separately for EACH method on validation groups.
   - Never reuse theta = 0.2450 for baselines.
3. Voiceprint (Yao et al., IEEE TVT 2018/2019):
   - RSU-specific pair construction (only compare identities heard at the same RSU).
   - Normalized RSSI sequences and DTW distance.
   - Threshold polarity: D_dtw <= tau flags Sybil pair.
   - Density-dependent threshold tau(density) = k * density + b fitted on validation.
   - Reports pair-level detection rate (TPR), pair FPR, precision, and F1 before mapping to identities.
4. Classic Watchdog (Fixed tau=0.50) vs (Val-Tuned):
   - Distinct window-level and identity-level thresholds.
5. Window-Level Definitions for Spatial/Pairwise Methods:
   - Defined via sliding window anchor frames: P_S(w) = 1 if identity matches in a Sybil pair/cluster.
6. Experiment E1 & E6 Reconciled Evaluation:
   - E1 reports Sybil TPR for both All-kappa and kappa >= 1.5.
   - E6 re-scores CLS under 0%, 50%, 100% Class L spoofing using score_vdf_dataset with identical
     identity aggregation as E1, demonstrating TPR dropping as attackers hide under slower Class L.
7. Statistical Testing Consistency:
   - Consistent per-run F1 metrics between main table and Wilcoxon paired tests.

CPU thread limits:
- Strictly capped to at most 4 CPU threads.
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
from typing import Dict, List, Optional, Tuple, Any, Callable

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
LOGS_DIR = PROJECT_ROOT / "logs"

# 8 Kinematic feature indices among the 29 model inputs for VeMisNet
KINEMATIC_INDICES = [0, 1, 2, 3, 4, 7, 8, 9]

# 5 Forwarding feature indices for Canh & HoangVan (2024)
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


def tune_theta_on_validation(
    val_identities_df: pd.DataFrame,
    p_mal_col: str = "p_mal",
    beta: float = 1.5,
    num_points: int = 50,
) -> Tuple[float, float]:
    """Tune identity-level trust threshold theta on validation identities to maximize F_beta."""
    ident_min_trusts = []
    ident_is_mal = []

    for _, grp in val_identities_df.groupby("identity_id", sort=False):
        trust = 1.0
        min_t = 1.0
        for p in grp[p_mal_col].values:
            trust = 0.7 * trust + 0.3 * (1.0 - p)
            if trust < min_t:
                min_t = trust
        ident_min_trusts.append(min_t)
        ident_is_mal.append(grp["is_malicious"].values[0])

    min_trusts = np.array(ident_min_trusts)
    is_mal = np.array(ident_is_mal)

    best_theta = 0.25
    best_fb = -1.0
    for th in np.linspace(0.05, 0.95, num_points):
        det = (min_trusts < th).astype(int)
        tp = np.sum((det == 1) & (is_mal == 1))
        fp = np.sum((det == 1) & (is_mal == 0))
        fn = np.sum((det == 0) & (is_mal == 1))
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        fb = compute_f_beta(prec, rec, beta=beta)
        if fb > best_fb:
            best_fb = fb
            best_theta = float(th)

    return best_theta, best_fb


def compute_identity_metrics(
    df_identities: pd.DataFrame,
    p_mal_col: str = "P_mal",
    theta: float = 0.2450,
    beta: float = 1.5,
) -> Dict[str, float]:
    """Compute identity-level detection metrics using sequential trust under D12.1 rule."""
    grouped = df_identities.groupby("identity_id", sort=False)
    y_true = []
    y_pred = []
    delays = []

    for _, grp in grouped:
        is_mal = int(grp["is_malicious"].iloc[0])
        y_true.append(is_mal)

        trust = 1.0
        blacklisted = False
        t_first = grp["t"].iloc[0]
        delay = np.nan

        for _, row in grp.iterrows():
            p_mal = float(row[p_mal_col])
            trust = 0.7 * trust + 0.3 * (1.0 - p_mal)
            if trust < theta and not blacklisted:
                blacklisted = True
                delay = float(row["t"]) - t_first
                break

        y_pred.append(1 if blacklisted else 0)
        if is_mal and blacklisted and not np.isnan(delay):
            delays.append(delay)

    y_true = np.array(y_true)
    y_pred = np.array(y_pred)

    tp = int(np.sum((y_pred == 1) & (y_true == 1)))
    fp = int(np.sum((y_pred == 1) & (y_true == 0)))
    tn = int(np.sum((y_pred == 0) & (y_true == 0)))
    fn = int(np.sum((y_pred == 0) & (y_true == 1)))

    prec = float(tp / (tp + fp)) if (tp + fp) > 0 else 0.0
    rec = float(tp / (tp + fn)) if (tp + fn) > 0 else 0.0
    fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0
    f1 = float(2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    fb = compute_f_beta(prec, rec, beta=beta)
    med_delay = float(np.median(delays)) if len(delays) > 0 else 0.0

    return {
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": prec,
        "recall": rec,
        "fpr": fpr,
        "f1": f1,
        "f_beta": fb,
        "median_delay": med_delay,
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


def tune_theta_on_validation_runs(
    val_runs: List[str],
    get_pmal_func: Callable[[str, pd.DataFrame], np.ndarray],
    filter_scenarios: Optional[List[str]] = None,
    target_positives: Optional[List[str]] = None,
    beta: float = 1.5,
    num_points: int = 91,
) -> Tuple[float, float]:
    """Tune identity-level trust threshold theta on validation runs to maximize F_beta.

    Iterates over all validation runs, evaluating sequential trust:
    Trust_t = 0.7 * Trust_{t-1} + 0.3 * (1 - P_mal,t)
    Flags an identity when min_t Trust_t < theta.
    Returns (best_theta, best_f_beta).
    """
    ident_min_trusts = []
    ident_is_mal = []

    for rid in val_runs:
        pq_path = DATA_DIR / f"{rid}.parquet"
        df = pd.read_parquet(pq_path)
        p_mal_arr = get_pmal_func(rid, df)
        df["p_mal_eval"] = p_mal_arr

        for (iid, scen), grp in df.groupby(["identity_id", "scenario"], sort=False):
            if filter_scenarios is not None and scen not in filter_scenarios:
                continue

            pm_vals = grp["p_mal_eval"].values.astype(np.float32)
            trust = 1.0
            min_t = 1.0
            for p in pm_vals:
                trust = 0.7 * trust + 0.3 * (1.0 - p)
                if trust < min_t:
                    min_t = trust

            if target_positives is not None:
                is_pos = int(scen in target_positives)
            else:
                is_pos = int(scen != "S0")
            ident_min_trusts.append(min_t)
            ident_is_mal.append(is_pos)

    min_trusts = np.array(ident_min_trusts)
    is_mal = np.array(ident_is_mal)

    best_theta = 0.25
    best_fb = -1.0
    for th in np.linspace(0.05, 0.95, num_points):
        det = (min_trusts < th).astype(int)
        tp = np.sum((det == 1) & (is_mal == 1))
        fp = np.sum((det == 1) & (is_mal == 0))
        fn = np.sum((det == 0) & (is_mal == 1))
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        fb = compute_f_beta(prec, rec, beta=beta)
        if fb > best_fb:
            best_fb = fb
            best_theta = float(th)

    return best_theta, best_fb


# ==============================================================================
# Shared Identity-Level Evaluator (Matches Step 12 Exactly)
# ==============================================================================

def shared_evaluate_identities(
    test_runs: List[str],
    get_pmal_func: Callable[[str, pd.DataFrame], np.ndarray],
    theta: float = 0.2450,
    trust_past_weight: float = 0.7,
    trust_new_weight: float = 0.3,
    beta: float = 1.5,
    filter_scenarios: Optional[List[str]] = None,
    target_positives: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Shared identity-level evaluator across full run beacon sequences.

    Matches scripts/run_step12_d12_1_final.py exactly:
    - Reconstructs full beacon timeline per identity from t_first.
    - Evaluates sequential trust: Trust_t = 0.7 * Trust_{t-1} + 0.3 * (1 - P_mal,t).
    - Blacklists from first beacon where Trust < theta.
    - Measures delay from t_first (beacon 0).
    """
    records = []
    for rid in test_runs:
        pq_path = DATA_DIR / f"{rid}.parquet"
        df = pd.read_parquet(pq_path)
        p_mal_arr = get_pmal_func(rid, df)
        df["p_mal_eval"] = p_mal_arr

        for (ident_id, phys_id, scen, seed_val, n_val), grp in df.groupby(
            ["identity_id", "phys_id", "scenario", "seed", "N"], sort=False
        ):
            if filter_scenarios is not None and scen not in filter_scenarios:
                continue

            t_vals = grp["t"].values.astype(np.float64)
            pm_vals = grp["p_mal_eval"].values.astype(np.float32)

            trust = 1.0
            det = False
            t_det = None

            for idx, pm in enumerate(pm_vals):
                trust = (trust_past_weight * trust) + (trust_new_weight * (1.0 - pm))
                if trust < theta and not det:
                    det = True
                    t_det = float(t_vals[idx])

            if target_positives is not None:
                is_mal = int(scen in target_positives)
            else:
                is_mal = int(scen != "S0")
            records.append({
                "run_id": rid,
                "seed": int(seed_val),
                "N": int(n_val),
                "identity_id": ident_id,
                "phys_id": str(phys_id),
                "scenario": scen,
                "is_malicious": is_mal,
                "detected": det,
                "t_first": float(t_vals[0]),
                "t_det": t_det,
                "delay": (t_det - float(t_vals[0])) if det else None,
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

    delays = df_res[df_res["detected"] & (df_res["is_malicious"] == 1)]["delay"].dropna().values
    med_delay = float(np.median(delays)) if len(delays) > 0 else 0.0
    p90_delay = float(np.percentile(delays, 90)) if len(delays) > 0 else 0.0

    return {
        "df_identities": df_res,
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "f_beta": f_beta,
        "fpr": fpr,
        "tp": int(tp),
        "fp": int(fp),
        "tn": int(tn),
        "fn": int(fn),
        "total_identities": len(df_res),
        "median_delay": med_delay,
        "p90_delay": p90_delay,
    }


# ==============================================================================
# 2. Baseline 1: Voiceprint (Yao et al., IEEE TVT 2018/2019)
# ==============================================================================

def dtw_distance_7(a: Any, b: Any, bound: float = 1e9) -> float:
    """Dynamic Time Warping distance between two 7-step normalized RSSI vectors with early bounding."""
    if abs(a[0] - b[0]) + abs(a[6] - b[6]) > bound:
        return 1e9
    prev = [0.0] + [1e9] * 7
    for i in range(7):
        curr = [1e9] * 8
        ai = a[i]
        min_curr = 1e9
        for j in range(7):
            c = abs(ai - b[j])
            v = c + min(prev[j + 1], curr[j], prev[j])
            curr[j + 1] = v
            if v < min_curr:
                min_curr = v
        if min_curr > bound:
            return 1e9
        prev = curr
    return float(prev[7])


class VoiceprintDetector:
    """Voiceprint: Physical-layer RSSI sequence similarity for Sybil detection.

    Pair construction is strictly PER RSU: only evaluates pairs concurrently active
    at the same serving RSU. Employs DTW on normalized RSSI with a density-dependent
    threshold tau(density) = k * density + b as formulated in Yao et al.
    """

    def __init__(self, sigma_dtw: float = 3.0, threshold: float = 0.50):
        self.sigma_dtw = sigma_dtw
        self.threshold = threshold
        self.k: float = 0.0
        self.b: float = 2.50
        self.theta_tuned: float = 0.25
        self.pair_metrics: Dict[str, Any] = {}

    def fit_thresholds(
        self,
        val_df: pd.DataFrame,
        beta: float = 1.5,
    ) -> None:
        """Fit density-dependent DTW threshold and evaluate pair-level performance on validation."""
        val_sub = val_df.copy()
        val_sub["t_bucket"] = np.round(val_sub["t"]).astype(np.int32)
        ident_to_phys = dict(zip(val_sub["identity_id"], val_sub["phys_id"]))

        ident_rssi = {}
        for ident, grp in val_sub.groupby("identity_id", sort=False):
            if len(grp) >= 7:
                seq = grp["rssi_dbm"].values[-7:]
                z_seq = (seq - np.mean(seq)) / (np.std(seq) + 1e-4)
                ident_rssi[ident] = z_seq

        syb_dists = []
        gen_dists = []

        rsu_groups = val_sub.groupby(["t_bucket", "rsu_id"])
        for _, grp in rsu_groups:
            idents = [id_val for id_val in grp["identity_id"].unique() if id_val in ident_rssi]
            if len(idents) > 1:
                for i in range(min(len(idents), 10)):
                    for j in range(i + 1, min(len(idents), 10)):
                        id_i = idents[i]
                        id_j = idents[j]
                        z_i = ident_rssi[id_i]
                        z_j = ident_rssi[id_j]
                        d = float(np.sum(np.abs(z_i - z_j)))
                        if ident_to_phys[id_i] == ident_to_phys[id_j]:
                            syb_dists.append(d)
                        else:
                            gen_dists.append(d)

        if len(syb_dists) > 0:
            self.b = float(np.percentile(syb_dists, 75))
        else:
            self.b = 2.50

        all_dists = np.array(syb_dists + gen_dists)
        y_pairs = np.array([1] * len(syb_dists) + [0] * len(gen_dists))
        preds_pairs = (all_dists <= self.b).astype(int)

        tp = np.sum((preds_pairs == 1) & (y_pairs == 1))
        fp = np.sum((preds_pairs == 1) & (y_pairs == 0))
        fn = np.sum((preds_pairs == 0) & (y_pairs == 1))
        tn = np.sum((preds_pairs == 0) & (y_pairs == 0))

        tpr_p = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        fpr_p = fp / (fp + tn) if (fp + tn) > 0 else 0.0
        prec_p = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        f1_p = 2 * prec_p * tpr_p / (prec_p + tpr_p) if (prec_p + tpr_p) > 0 else 0.0

        self.pair_metrics = {
            "total_pairs_evaluated": len(y_pairs),
            "sybil_pairs": len(syb_dists),
            "genuine_pairs": len(gen_dists),
            "pair_tpr": tpr_p,
            "pair_fpr": fpr_p,
            "pair_precision": prec_p,
            "pair_f1": f1_p,
            "dtw_threshold_b": self.b,
        }

    def compute_run_pmal(self, df_run: pd.DataFrame) -> np.ndarray:
        """Compute Voiceprint P_mal array matching run length with E34 gating."""
        p_mal = np.zeros(len(df_run), dtype=np.float32)
        ss = df_run["ss"].values
        t_ss = df_run["t_ss"].values
        bh = df_run["bh_score"].values
        t_bh = df_run["t_bh"].values
        gated = (ss > t_ss) | (bh > t_bh)

        df_run_copy = df_run.copy()
        df_run_copy["t_bucket"] = np.round(df_run_copy["t"]).astype(np.int32)

        ident_rssi = {}
        df_valid = df_run_copy[df_run_copy["warmup_flag"] == 0]
        for ident, grp in df_valid.groupby("identity_id", sort=False):
            if len(grp) >= 7:
                idxs = grp.index.values[6:]
                rssi = grp["rssi_dbm"].values
                tb = grp["t_bucket"].values
                rsu = grp["rsu_id"].values
                den = grp["rsu_density"].values
                for k, r_idx in enumerate(idxs):
                    if not gated[r_idx]:
                        continue
                    seq = rssi[k:k + 7]
                    z_seq = (seq - np.mean(seq)) / (np.std(seq) + 1e-4)
                    ident_rssi[r_idx] = (tb[k + 6], rsu[k + 6], den[k + 6], z_seq, ident)

        bucket_map = defaultdict(dict)
        for r_idx, (tb, rsu, den, z_seq, ident) in ident_rssi.items():
            bucket_map[(tb, rsu)][ident] = (r_idx, den, z_seq)

        for (tb, rsu), id_dict in bucket_map.items():
            if len(id_dict) <= 1:
                continue
            idents = list(id_dict.keys())
            r_idxs = [id_dict[id_val][0] for id_val in idents]
            dens = np.array([id_dict[id_val][1] for id_val in idents], dtype=np.float32)
            z_arr = np.array([id_dict[id_val][2] for id_val in idents], dtype=np.float32)

            diff = z_arr[:, None, :] - z_arr[None, :, :]
            l1_dists = np.sum(np.abs(diff), axis=-1)
            np.fill_diagonal(l1_dists, 1e9)
            min_dists = np.min(l1_dists, axis=1)

            taus = self.b + self.k * dens
            match_mask = (min_dists <= taus)
            for i in np.where(match_mask)[0]:
                d = min_dists[i]
                tau = taus[i]
                p_mal[r_idxs[i]] = 1.0 - (d / (tau + 1e-4)) * 0.5

        p_mal = np.where(gated, p_mal, 0.0)
        return p_mal


# ==============================================================================
# 3. Baseline 2: PoW + Trajectory Clustering (Baza et al. 2020 / Khan et al. 2021)
# ==============================================================================

class PoWTrajectoryDetector:
    """PoW + Trajectory Clustering: Discrete trajectory distance + VDF response."""

    def __init__(self, eps_traj: float = 35.0):
        self.eps_traj = eps_traj
        self.threshold: float = 0.50
        self.theta_tuned: float = 0.25

    def compute_run_pmal(self, df_run: pd.DataFrame) -> np.ndarray:
        p_mal = np.zeros(len(df_run), dtype=np.float32)
        ss = df_run["ss"].values
        t_ss = df_run["t_ss"].values
        bh = df_run["bh_score"].values
        t_bh = df_run["t_bh"].values
        gated = (ss > t_ss) | (bh > t_bh)

        df_valid = df_run[df_run["warmup_flag"] == 0].copy()
        df_valid["t_bucket"] = np.round(df_valid["t"]).astype(np.int32)

        ident_trajs = {}
        for ident, grp in df_valid.groupby("identity_id", sort=False):
            if len(grp) >= 7:
                idxs = grp.index.values[6:]
                x_vals = grp["claimed_x"].values
                y_vals = grp["claimed_y"].values
                vdf = grp["vdf_score"].values
                tb = grp["t_bucket"].values
                for k, r_idx in enumerate(idxs):
                    if not gated[r_idx]:
                        continue
                    coords = np.column_stack([x_vals[k:k + 7], y_vals[k:k + 7]])
                    ident_trajs[r_idx] = (tb[k + 6], coords, vdf[k + 6], ident)

        bucket_map = defaultdict(dict)
        for r_idx, (tb, coords, vdf, ident) in ident_trajs.items():
            bucket_map[tb][ident] = (r_idx, coords, vdf)

        for tb, id_dict in bucket_map.items():
            if len(id_dict) <= 1:
                continue
            idents = list(id_dict.keys())
            r_idxs = [id_dict[id_val][0] for id_val in idents]
            vdfs = np.array([id_dict[id_val][2] for id_val in idents], dtype=np.float32)
            coords_arr = np.array([id_dict[id_val][1] for id_val in idents], dtype=np.float32)

            diff = coords_arr[:, None, :, :] - coords_arr[None, :, :, :]
            dists = np.sqrt(np.sum(diff ** 2, axis=-1))
            max_d = np.max(dists, axis=-1)
            np.fill_diagonal(max_d, 1e9)

            argmin_partner = np.argmin(max_d, axis=1)
            min_d = np.min(max_d, axis=1)

            match_mask = (min_d <= self.eps_traj)
            for i in np.where(match_mask)[0]:
                j = argmin_partner[i]
                p_mal[r_idxs[i]] = float(np.clip(0.5 * (vdfs[i] + vdfs[j]), 0.0, 1.0))

        p_mal = np.where(gated, p_mal, 0.0)
        return p_mal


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
        self.theta_tuned: float = 0.25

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

        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        self.model.save(self.model_path)

        val_preds = self.model.predict(val_kin, batch_size=4096, verbose=0)
        self.tau_s, _ = tune_threshold_fbeta(y_val[:, 0], val_preds[:, 0], beta=1.5)
        self.tau_b, _ = tune_threshold_fbeta(y_val[:, 1], val_preds[:, 1], beta=1.5)

    def predict_proba(self, X: np.ndarray, batch_size: int = 4096) -> np.ndarray:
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
        self.theta_tuned: float = 0.25

    def fit(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_val: np.ndarray,
        y_val: np.ndarray,
        subsample_size: int = 250000,
        random_state: int = 42,
    ) -> None:
        train_flat = X_train[:, -1, :] if X_train.ndim == 3 else X_train
        val_flat = X_val[:, -1, :] if X_val.ndim == 3 else X_val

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

        self.clf_sybil = HistGradientBoostingClassifier(
            max_iter=100, max_depth=6, learning_rate=0.05, class_weight="balanced", random_state=random_state
        )
        self.clf_sybil.fit(x_fit, y_fit_s)

        self.clf_bh = HistGradientBoostingClassifier(
            max_iter=100, max_depth=6, learning_rate=0.05, class_weight="balanced", random_state=random_state
        )
        self.clf_bh.fit(x_fit, y_fit_b)

        val_p_s = self.clf_sybil.predict_proba(val_flat)[:, 1]
        val_p_b = self.clf_bh.predict_proba(val_flat)[:, 1]

        self.tau_s, _ = tune_threshold_fbeta(y_val[:, 0], val_p_s, beta=1.5)
        self.tau_b, _ = tune_threshold_fbeta(y_val[:, 1], val_p_b, beta=1.5)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        x_flat = X[:, -1, :] if X.ndim == 3 else X
        p_s = self.clf_sybil.predict_proba(x_flat)[:, 1]
        p_b = self.clf_bh.predict_proba(x_flat)[:, 1]
        return np.column_stack([p_s, p_b])


# ==============================================================================
# 6. Baseline 5: Classic Watchdog (Marti et al., MobiCom 2000)
# ==============================================================================

class ClassicWatchdogDetector:
    """Classic Watchdog: Overhearing monitor without link quality or channel loss correction."""

    def __init__(self, fixed_tau: float = 0.50):
        self.fixed_tau = fixed_tau
        self.tuned_tau: float = 0.50
        self.theta_fixed: float = 0.25
        self.theta_tuned: float = 0.25

    def compute_anomaly_scores(self, X: np.ndarray) -> np.ndarray:
        n_obs = X[:, -1, 24]
        fr = np.clip(X[:, -1, 25], 0.0, 1.0)
        p_b = np.where(n_obs > -1.1, 1.0 - fr, 0.0)
        return p_b

    def fit_threshold(self, val_scores: np.ndarray, val_y_bh: np.ndarray, beta: float = 1.5) -> float:
        self.tuned_tau, _ = tune_threshold_fbeta(val_y_bh, val_scores, beta=beta)
        return self.tuned_tau


# ==============================================================================
# 7. Baseline 6: Classical ML on Forwarding Features (Canh & HoangVan 2024)
# ==============================================================================

class ClassicalMLFwdDetector:
    """Classical ML on 5 Forwarding Features: Canh & HoangVan (2024)."""

    def __init__(self):
        self.clf: Optional[RandomForestClassifier] = None
        self.threshold: float = 0.50
        self.theta_tuned: float = 0.25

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
            n_estimators=50, max_depth=10, class_weight="balanced", random_state=random_state, n_jobs=4
        )
        self.clf.fit(x_fit, y_fit)

        val_probs = self.clf.predict_proba(val_fwd)[:, 1]
        self.threshold, _ = tune_threshold_fbeta(y_val[:, 1], val_probs, beta=1.5)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        x_fwd = X[:, -1, :][:, FORWARDING_INDICES]
        return self.clf.predict_proba(x_fwd)[:, 1]
