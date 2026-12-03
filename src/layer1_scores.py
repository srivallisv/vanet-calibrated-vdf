"""Layer-1 scoring functions and heuristic pipeline for VANET C1+C2 project.

Specification:
- Guide Step 7 & ANTIGRAVITY_PROMPT.md Section 5A.3:
  - Equation E18: Spatial score with small-displacement floor d_min = 1.0 m (Decision D4.9)
  - Equation E19: Temporal score over last temporal window W (7 beacon intervals) with past 100 s CV_max (floor 0.05)
  - Equation E20: History score from pipeline flags h_i (lambda = 0.3)
  - Equation E21: Category thresholds T_g = clip(median(S_g) + 1.5 * MAD(S_g), 0.10, 0.95)
  - Equation E22: Softmax dynamic weights w_g = exp(C_g - C_max) / sum_h exp(C_h - C_max)
  - Equation E23: Suspicion score SS_i = sum_g w_g * S_g,i
  - Equation E24: Moving threshold T_ss = clip(median(B_SS) + 1.0 * MAD(B_SS), 0.20, 0.80) from past B=200 buffer
- Decision D3.3:
  - Deduplicate duplicate receptions per (identity_id, seq_num) from the fog view before scoring.
"""

from collections import deque
import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import numpy as np
import pandas as pd

from src.config_loader import load_config
from src.vdf_scoring import load_calibration_constants, score_vdf_dataset, join_vdf_to_beacons, apply_vdf_persistence


def compute_spatial_score_e18(
    x1: float,
    y1: float,
    v1: float,
    t1: float,
    x2: float,
    y2: float,
    v2: float,
    t2: float,
    d_min: float = 1.0,
) -> float:
    """Compute Layer-1 Spatial Score according to Guide Equation E18 with small-displacement floor d_min.

    Formula:
        Spatial_i = clip(|D_obs - V_avg * dt| / max(V_avg * dt, d_min), 0.0, 1.0)
    """
    if t2 <= t1:
        return 0.0

    dt = max(0.0001, t2 - t1)
    dx = x2 - x1
    dy = y2 - y1
    d_obs = math.sqrt(dx * dx + dy * dy)
    v_avg = 0.5 * (v1 + v2)
    expected_dist = v_avg * dt

    denom = max(expected_dist, d_min)
    raw_score = abs(d_obs - expected_dist) / denom
    return max(0.0, min(1.0, float(raw_score)))


def compute_spatial_scores_for_dataframe(
    df: pd.DataFrame,
    identity_col: str = "identity_id",
    seq_col: str = "seq_num",
    t_col: str = "pos_time",
    x_col: str = "claimed_x",
    y_col: str = "claimed_y",
    speed_col: str = "claimed_speed",
    d_min: float = 1.0,
) -> pd.Series:
    """Compute offline spatial scores for every row in a beacons dataframe."""
    actual_t_col = t_col if t_col in df.columns else ("t" if "t" in df.columns else t_col)
    df_sorted = df.sort_values(by=[identity_col, actual_t_col]).copy()
    scores = {}

    for ident, group in df_sorted.groupby(identity_col):
        prior = None
        prior_seq = None
        prior_score = 0.0

        for idx, row in group.iterrows():
            curr_seq = row[seq_col] if seq_col in row else None
            curr = (row[x_col], row[y_col], row[speed_col], row[actual_t_col])

            if prior is None:
                scores[idx] = 0.0
                prior = curr
                prior_seq = curr_seq
                prior_score = 0.0
            elif curr_seq is not None and curr_seq == prior_seq:
                scores[idx] = prior_score
            else:
                x1, y1, v1, t1 = prior
                x2, y2, v2, t2 = curr
                s = compute_spatial_score_e18(x1, y1, v1, t1, x2, y2, v2, t2, d_min=d_min)
                scores[idx] = s
                prior = curr
                prior_seq = curr_seq
                prior_score = s

    return pd.Series([scores.get(i, 0.0) for i in df.index], index=df.index, name="spatial_score_offline")


def compute_history_score_e20(h_i: int, lambda_hist: float = 0.3) -> float:
    """Compute Layer-1 History Score according to Guide Equation E20."""
    return float(1.0 - math.exp(-lambda_hist * max(0, h_i)))


def compute_dynamic_weights_e21_e22(
    active_scores_mat: np.ndarray,
    k_g: float = 1.5,
    clip_T_g: Tuple[float, float] = (0.10, 0.95),
    tau: float = 0.25,
) -> np.ndarray:
    """Compute dynamic Softmax category weights w_g across active identities.

    Formula:
        p_g = C_g / N_active
        w_g = exp((p_g - p_max) / tau) / sum_h exp((p_h - p_max) / tau)

    Args:
        active_scores_mat: Array of shape (N_identities, 4) with columns [VDF, Spatial, Temporal, History].
        k_g: Multiplier on MAD (default 1.5).
        clip_T_g: Bounds for category thresholds (default [0.10, 0.95]).
        tau: Temperature scaling parameter (default 0.25).

    Returns:
        np.ndarray of 4 weights summing to 1.0.
    """
    if len(active_scores_mat) < 2:
        return np.array([0.25, 0.25, 0.25, 0.25])

    meds = np.median(active_scores_mat, axis=0)
    mads = np.median(np.abs(active_scores_mat - meds), axis=0)
    tgs = np.clip(meds + k_g * mads, clip_T_g[0], clip_T_g[1])
    cgs = np.sum(active_scores_mat > tgs, axis=0)

    # Use shares instead of raw counts: p_g = C_g / N_active
    n_active = len(active_scores_mat)
    p_g = cgs / float(n_active)

    # Numerical stability with p_max
    p_max = np.max(p_g)
    scaled = (p_g - p_max) / max(1e-6, tau)
    expc = np.exp(scaled)
    total_exp = np.sum(expc)
    if total_exp <= 0.0 or np.isnan(total_exp):
        return np.array([0.25, 0.25, 0.25, 0.25])
    return expc / total_exp


def compute_moving_threshold_e24(
    b_ss_buffer: deque,
    k_ss: float = 1.0,
    clip_T_ss: Tuple[float, float] = (0.20, 0.80),
) -> float:
    """Compute moving threshold T_ss according to Guide Equation E24 from past B_SS buffer."""
    if len(b_ss_buffer) == 0:
        return clip_T_ss[0]
    b_arr = np.array(b_ss_buffer)
    med = np.median(b_arr)
    mad = np.median(np.abs(b_arr - med))
    raw_tss = med + k_ss * mad
    return float(np.clip(raw_tss, clip_T_ss[0], clip_T_ss[1]))


def run_layer1_pipeline(
    df_beacons: pd.DataFrame,
    df_vdf: pd.DataFrame,
    df_profiles: Optional[pd.DataFrame] = None,
    df_attackers: Optional[pd.DataFrame] = None,
    vdf_method: str = "CAL",
    vdf_rule: str = "Rule_R2",
    calibration_constants: Optional[Dict[str, float]] = None,
    cfg: Optional[dict] = None,
) -> pd.DataFrame:
    """Run full Layer-1 pipeline on a simulation run.

    Deduplicates beacons across RSUs (Decision D3.3), joins VDF scores, and computes
    Layer-1 features (Spatial, Temporal, History, Softmax weights, SS, T_ss, flag_ss).

    Returns:
        DataFrame with deduplicated fog view and the 10 base Layer-1 columns plus metadata and gating flags.
    """
    if cfg is None:
        cfg = load_config()

    l1_cfg = cfg.get("layer1", {})
    d_min = float(l1_cfg.get("d_min", 1.0))
    window_W = int(l1_cfg.get("window_W", 7))
    lambda_hist = float(l1_cfg.get("lambda_hist", 0.3))
    k_g = float(l1_cfg.get("k_g", 1.5))
    clip_T_g = tuple(l1_cfg.get("clip_T_g", [0.10, 0.95]))
    buffer_B = int(l1_cfg.get("buffer_B", 200))
    clip_T_ss = tuple(l1_cfg.get("clip_T_ss", [0.20, 0.80]))
    cv_max_percentile = float(l1_cfg.get("cv_max_percentile", 95))
    cv_max_window_s = float(l1_cfg.get("cv_max_window_s", 100.0))
    cv_max_floor = float(l1_cfg.get("cv_max_floor", 0.05))
    weight_tau = float(l1_cfg.get("weight_tau", 0.25))
    history_window_s = float(l1_cfg.get("history_window_s", 60.0))
    vdf_persistence_n = int(l1_cfg.get("vdf_persistence_n", 3))
    history_independent_only = bool(l1_cfg.get("history_independent_only", False))

    # 1. Deduplicate multi-RSU beacon receptions per (identity_id, seq_num) (Decision D3.3)
    df_dedup = df_beacons.sort_values(by=["identity_id", "seq_num", "t"]).drop_duplicates(
        subset=["identity_id", "seq_num"], keep="first"
    ).sort_values(by="t").reset_index(drop=True)

    # 2. Score VDF puzzles and join to deduplicated beacons
    if calibration_constants is None:
        calibration_constants = load_calibration_constants()

    t_ref = calibration_constants["t_ref"]
    r_ref = calibration_constants["r_ref"]
    sigma_fleet = calibration_constants["sigma_fleet"]

    vdf_cfg = cfg.get("vdf", {}) if cfg else {}
    round_corr = bool(vdf_cfg.get("round_correction", False))
    cal_net_noise = bool(vdf_cfg.get("cal_net_noise", False))
    sigma_net_rel = float(calibration_constants.get("sigma_net_rel", 0.0))

    df_scored_vdf = score_vdf_dataset(
        df_vdf,
        df_profiles=df_profiles,
        t_ref=t_ref,
        r_ref=r_ref,
        sigma_fleet=sigma_fleet,
        rule=vdf_rule,
        round_correction=round_corr,
        cal_net_noise=cal_net_noise,
        sigma_net_rel=sigma_net_rel,
        profile_token=(cfg or {}).get("vdf", {}).get("profile_token"),
    )

    if vdf_persistence_n > 1:
        df_scored_vdf = apply_vdf_persistence(df_scored_vdf, n=vdf_persistence_n)

    df_joined = join_vdf_to_beacons(
        df_dedup,
        df_scored_vdf,
        active_method=vdf_method,
        max_age_s=10.0,
    )

    # Attach attacker labels if available
    if df_attackers is not None and "phys_id" in df_attackers.columns and "phys_id" in df_joined.columns:
        att_cols = [c for c in ["phys_id", "y_mal", "y_sybil", "y_bh", "scenario", "k", "c_v", "kappa", "device_class", "true_speed_factor"] if c in df_attackers.columns]
        merge_cols = ["phys_id"] + [c for c in att_cols if c != "phys_id" and c not in df_joined.columns]
        df_joined = df_joined.merge(df_attackers[merge_cols], on="phys_id", how="left")

    # 3. Process time-ordered Layer-1 scores
    n_rows = len(df_joined)
    spatial_scores = np.zeros(n_rows, dtype=np.float64)
    temporal_scores = np.zeros(n_rows, dtype=np.float64)
    history_scores = np.zeros(n_rows, dtype=np.float64)
    warmup_flags = np.zeros(n_rows, dtype=np.int32)
    w_vdfs = np.zeros(n_rows, dtype=np.float64)
    w_spats = np.zeros(n_rows, dtype=np.float64)
    w_temps = np.zeros(n_rows, dtype=np.float64)
    w_hists = np.zeros(n_rows, dtype=np.float64)
    ss_vals = np.zeros(n_rows, dtype=np.float64)
    t_ss_vals = np.zeros(n_rows, dtype=np.float64)
    flag_ss_vals = np.zeros(n_rows, dtype=np.int32)
    ss_margins = np.zeros(n_rows, dtype=np.float64)

    # State tracking
    id_last_beacon: Dict[str, Tuple[float, float, float, float]] = {}
    id_last_t_seq: Dict[str, Tuple[float, int]] = {}
    id_intervals: Dict[str, deque] = {}
    id_flag_times: Dict[str, deque] = {}
    id_latest_scores: Dict[str, Tuple[float, float, float, float, float]] = {}

    cv_history: List[Tuple[float, float]] = []
    b_ss: deque = deque(maxlen=buffer_B)

    cv_max = cv_max_floor
    last_cv_t = -1.0
    last_w_t = -1.0
    curr_weights = np.array([0.25, 0.25, 0.25, 0.25])

    # Extract column numpy arrays for performance
    ident_arr = df_joined["identity_id"].values
    t_arr = df_joined["t"].values
    pos_t_arr = df_joined["pos_time"].values if "pos_time" in df_joined.columns else t_arr
    x_arr = df_joined["claimed_x"].values
    y_arr = df_joined["claimed_y"].values
    spd_arr = df_joined["claimed_speed"].values
    seq_arr = df_joined["seq_num"].values if "seq_num" in df_joined.columns else np.zeros(n_rows)
    vdf_sc_arr = df_joined["vdf_score"].values

    for i in range(n_rows):
        ident = ident_arr[i]
        t = float(t_arr[i])
        pos_t = float(pos_t_arr[i])
        x = float(x_arr[i])
        y = float(y_arr[i])
        spd = float(spd_arr[i])
        seq = int(seq_arr[i])
        vdf_sc = float(vdf_sc_arr[i])

        # (a) Spatial score (E18)
        if ident not in id_last_beacon:
            spat_sc = 0.0
        else:
            px, py, pspd, ppos_t = id_last_beacon[ident]
            spat_sc = compute_spatial_score_e18(px, py, pspd, ppos_t, x, y, spd, pos_t, d_min=d_min)
        id_last_beacon[ident] = (x, y, spd, pos_t)

        # (b) Temporal score (E19)
        # Per-beacon interval = (t_j - t_(j-1)) / (seq_j - seq_(j-1))
        # to ensure radio losses do not count as irregular timing.
        if ident not in id_last_t_seq:
            id_intervals[ident] = deque(maxlen=window_W)
            temp_sc = 0.0
            w_flag = 1
        else:
            prev_t, prev_seq = id_last_t_seq[ident]
            delta_seq = max(1, seq - prev_seq)
            interval = (t - prev_t) / float(delta_seq)
            id_intervals[ident].append(interval)

            intervals = id_intervals[ident]
            if len(intervals) < window_W:
                temp_sc = 0.0
                w_flag = 1
            else:
                m_int = float(np.mean(intervals))
                s_int = float(np.std(intervals, ddof=1))
                cv = s_int / max(m_int, 1e-6)

                # Update CV_max over past 100 s
                if t - last_cv_t >= 0.5:
                    cut_t = t - cv_max_window_s
                    cv_history = [item for item in cv_history if item[0] >= cut_t]
                    if len(cv_history) > 0:
                        past_cv_vals = [c for (pt, c) in cv_history]
                        cv_max = max(cv_max_floor, float(np.percentile(past_cv_vals, cv_max_percentile)))
                    else:
                        cv_max = cv_max_floor
                    last_cv_t = t

                temp_sc = float(np.clip(cv / cv_max, 0.0, 1.0))
                w_flag = 0
                cv_history.append((t, cv))

        id_last_t_seq[ident] = (t, seq)

        # (c) History score (E20)
        # h_i = number of this identity's flag_ss events in the last history_window_s (60 s)
        flag_q = id_flag_times.setdefault(ident, deque())
        while len(flag_q) > 0 and flag_q[0] < t - history_window_s:
            flag_q.popleft()
        h_i = len(flag_q)
        hist_sc = compute_history_score_e20(h_i, lambda_hist=lambda_hist)

        # Update latest score tuple for this identity
        id_latest_scores[ident] = (vdf_sc, spat_sc, temp_sc, hist_sc, t)

        # (d) Dynamic weights (E21, E22)
        if t - last_w_t >= 0.5 or i == 0:
            active = [v[:4] for v in id_latest_scores.values() if t - v[4] <= 10.0]
            if len(active) >= 2:
                curr_weights = compute_dynamic_weights_e21_e22(
                    np.array(active), k_g=k_g, clip_T_g=clip_T_g, tau=weight_tau
                )
            else:
                curr_weights = np.array([0.25, 0.25, 0.25, 0.25])
            last_w_t = t

        w_v, w_sp, w_tm, w_hi = curr_weights

        # (e) Suspicion score (E23)
        ss = float(w_v * vdf_sc + w_sp * spat_sc + w_tm * temp_sc + w_hi * hist_sc)
        ss = float(np.clip(ss, 0.0, 1.0))

        # (f) Moving threshold T_ss from past values only (E24)
        tss = compute_moving_threshold_e24(b_ss, k_ss=1.0, clip_T_ss=clip_T_ss)
        fl = 1 if ss > tss else 0
        margin = float(ss - tss)

        # Push to past buffer
        b_ss.append(ss)

        # Record past flag time (Decision D7.6 history_independent_only)
        if history_independent_only:
            w_indep_sum = w_v + w_sp + w_tm
            if w_indep_sum > 0:
                w_p_v = w_v / w_indep_sum
                w_p_sp = w_sp / w_indep_sum
                w_p_tm = w_tm / w_indep_sum
            else:
                w_p_v = w_p_sp = w_p_tm = 1.0 / 3.0
            ss_nohist = float(w_p_v * vdf_sc + w_p_sp * spat_sc + w_p_tm * temp_sc)
            if ss_nohist > tss:
                flag_q.append(t)
        else:
            if fl == 1:
                flag_q.append(t)

        spatial_scores[i] = spat_sc
        temporal_scores[i] = temp_sc
        history_scores[i] = hist_sc
        warmup_flags[i] = w_flag
        w_vdfs[i] = w_v
        w_spats[i] = w_sp
        w_temps[i] = w_tm
        w_hists[i] = w_hi
        ss_vals[i] = ss
        t_ss_vals[i] = tss
        flag_ss_vals[i] = fl
        ss_margins[i] = margin

        spatial_scores[i] = spat_sc
        temporal_scores[i] = temp_sc
        history_scores[i] = hist_sc
        warmup_flags[i] = w_flag
        w_vdfs[i] = w_v
        w_spats[i] = w_sp
        w_temps[i] = w_tm
        w_hists[i] = w_hi
        ss_vals[i] = ss
        t_ss_vals[i] = tss
        flag_ss_vals[i] = fl
        ss_margins[i] = margin

    # Assign output columns
    df_joined["spatial_score"] = spatial_scores
    df_joined["temporal_score"] = temporal_scores
    df_joined["history_score"] = history_scores
    df_joined["warmup_flag"] = warmup_flags
    df_joined["w_vdf"] = w_vdfs
    df_joined["w_spatial"] = w_spats
    df_joined["w_temporal"] = w_temps
    df_joined["w_history"] = w_hists
    df_joined["ss"] = ss_vals
    df_joined["t_ss"] = t_ss_vals
    df_joined["flag_ss"] = flag_ss_vals
    df_joined["ss_margin"] = ss_margins

    return df_joined
