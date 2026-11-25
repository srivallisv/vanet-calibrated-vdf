"""Black-hole detection and forwarding monitor for VANET C1+C2 project (Step 9).

Implements Equations E25 - E33 from Guide Step 9:
- E25: Counts n_j (forwarding opportunities) and f_j (successful forwards) in window W_f = 10s
- E26: Forwarding ratio FR_j = (f_j + alpha) / (n_j + alpha + beta)
- E27: Expected ratio FRexp_j = max(0.05, LQ_j^2) [or calibrated curve]
- E28: Estimated drop probability p_hat_j = clip(1 - FR_j / FRexp_j, 0, 1)
- E29: Confidence weight w_j = 1 - exp(-n_j / n_0)
- E30: Black-hole score BH_score_j = w_j * p_hat_j
- E31: Burst ratio BR_j = L_max_j / (n_j + epsilon)
- E32: Delay deviation DD_j = clip(|d_bar_j - d_tilde| / (d_tilde + epsilon), 0, 1)
- E33: Moving threshold T_bh = clip(median(B_BH) + 1.0 * MAD(B_BH), 0.20, 0.80)
"""

from collections import deque
import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Callable, Any
import numpy as np
import pandas as pd

from src.config_loader import load_config


def compute_burst_ratio_e31(forwarded_seq: List[int], epsilon: float = 1e-6) -> float:
    """Compute burst ratio BR_j according to Guide Equation E31.

    L_max_j: longest run of consecutive unforwarded packets (0s) among the n_j packets.
    BR_j = L_max_j / (n_j + epsilon).
    """
    n = len(forwarded_seq)
    if n == 0:
        return 0.0

    max_run = 0
    curr_run = 0
    for f in forwarded_seq:
        if f == 0:
            curr_run += 1
            if curr_run > max_run:
                max_run = curr_run
        else:
            curr_run = 0
    return float(max_run / (n + epsilon))


def compute_delay_deviation_e32(
    delays_j: List[float],
    area_median_delay: float,
    epsilon: float = 1e-6,
) -> float:
    """Compute delay deviation DD_j according to Guide Equation E32.

    DD_j = clip(|d_bar_j - d_tilde| / (d_tilde + epsilon), 0, 1).
    """
    if len(delays_j) == 0:
        return 0.0
    d_bar = float(np.mean(delays_j))
    if area_median_delay <= 0:
        return 0.0
    val = abs(d_bar - area_median_delay) / (area_median_delay + epsilon)
    return float(np.clip(val, 0.0, 1.0))


def compute_moving_threshold_e33(
    b_bh_buffer: deque,
    k_bh: float = 1.0,
    clip_T_bh: Tuple[float, float] = (0.20, 0.80),
) -> float:
    """Compute moving threshold T_bh according to Guide Equation E33 from past B_BH buffer."""
    if len(b_bh_buffer) == 0:
        return clip_T_bh[0]
    b_arr = np.array(b_bh_buffer)
    med = np.median(b_arr)
    mad = np.median(np.abs(b_arr - med))
    raw_tbh = med + k_bh * mad
    return float(np.clip(raw_tbh, clip_T_bh[0], clip_T_bh[1]))


def build_calibrated_frexp_evaluator(calibration_data: Optional[Dict[str, Any]]) -> Optional[Callable[[float], float]]:
    """Build a callable evaluator for calibrated FR_exp(LQ) from calibration_constants.json.

    Supports piecewise linear knots or isotonic step function.
    """
    if not calibration_data or "frexp_calibration" not in calibration_data:
        return None

    cal_entry = calibration_data["frexp_calibration"]
    if not isinstance(cal_entry, dict) or not cal_entry.get("calibrated", False):
        return None

    x_knots = np.array(cal_entry.get("x_knots", []), dtype=float)
    y_knots = np.array(cal_entry.get("y_knots", []), dtype=float)
    y_min = float(cal_entry.get("floor_frexp", 0.05))

    if len(x_knots) < 2 or len(x_knots) != len(y_knots):
        return None

    def evaluate(lq: float) -> float:
        val = np.interp(lq, x_knots, y_knots)
        return float(max(y_min, val))

    return evaluate


def compute_black_hole_features(
    df_beacons: pd.DataFrame,
    df_hops: pd.DataFrame,
    cfg: Optional[dict] = None,
    frexp_evaluator: Optional[Callable[[float], float]] = None,
) -> pd.DataFrame:
    """Run Step 9 Black-Hole Forwarding Monitor pipeline.

    Computes:
      fw_n_obs, fw_FR, fw_phat, fw_BR, fw_DD, bh_score, t_bh, flag_bh
    for every row in df_beacons.
    """
    if cfg is None:
        cfg = load_config()

    bh_cfg = cfg.get("black_hole", {})
    w_f = float(bh_cfg.get("forwarding_window_W_f", 10.0))
    alpha = float(bh_cfg.get("beta_prior_alpha", 1.0))
    beta = float(bh_cfg.get("beta_prior_beta", 1.0))
    n_0 = float(bh_cfg.get("n_0", 5.0))
    floor_frexp = float(bh_cfg.get("floor_FRexp", 0.05))
    clip_t_bh = tuple(bh_cfg.get("clip_T_bh", [0.20, 0.80]))
    buf_size = int(bh_cfg.get("buffer_B_BH", 200))
    epsilon = 1e-6
    report_delay = 1.0  # Fog node receives observer reports with up to 1 s delay

    # 1. Prepare hops
    # Exclude destination hops (not forwarding candidates)
    df_hops_clean = df_hops[df_hops["is_dest"] == 0].copy()
    if "t_observed" in df_hops_clean.columns and not df_hops_clean["t_observed"].isna().all():
        t_obs = pd.to_numeric(df_hops_clean["t_observed"], errors="coerce")
        # For non-forwarded hops t_observed might be empty; fallback to t_send + tau_fw
        t_send = pd.to_numeric(df_hops_clean["t_send"], errors="coerce")
        t_obs_filled = t_obs.fillna(t_send + 0.3)
        df_hops_clean["t_arrive"] = t_obs_filled + report_delay
    else:
        df_hops_clean["t_arrive"] = df_hops_clean["t_send"] + 0.3 + report_delay

    # Convert numeric fields
    df_hops_clean["t_send"] = pd.to_numeric(df_hops_clean["t_send"], errors="coerce").fillna(0.0)
    df_hops_clean["t_arrive"] = pd.to_numeric(df_hops_clean["t_arrive"], errors="coerce").fillna(0.0)
    df_hops_clean["forwarded"] = pd.to_numeric(df_hops_clean["forwarded"], errors="coerce").fillna(0).astype(int)
    df_hops_clean["lq"] = pd.to_numeric(df_hops_clean["lq"], errors="coerce").fillna(0.0)
    df_hops_clean["hop_delay_s"] = pd.to_numeric(df_hops_clean["hop_delay_s"], errors="coerce").fillna(0.0)

    # Pre-index hops by next_hop_identity
    hops_by_target: Dict[str, Dict[str, np.ndarray]] = {}
    for nh_id, grp in df_hops_clean.groupby("next_hop_identity"):
        grp_sorted = grp.sort_values(by="t_send")
        hops_by_target[str(nh_id)] = {
            "t_send": grp_sorted["t_send"].values,
            "t_arrive": grp_sorted["t_arrive"].values,
            "forwarded": grp_sorted["forwarded"].values,
            "lq": grp_sorted["lq"].values,
            "hop_delay_s": grp_sorted["hop_delay_s"].values,
        }

    # Pre-index forwarded hops for area median delay (E32)
    df_fwd = df_hops_clean[df_hops_clean["forwarded"] == 1].sort_values(by="t_send")
    fwd_t_send = df_fwd["t_send"].values
    fwd_t_arrive = df_fwd["t_arrive"].values
    fwd_delays = df_fwd["hop_delay_s"].values

    # 2. Iterate beacons in chronological order
    actual_t_col = "pos_time" if "pos_time" in df_beacons.columns else ("t" if "t" in df_beacons.columns else "pos_time")
    df_beacons_sorted = df_beacons.sort_values(by=[actual_t_col, "identity_id"]).copy()

    b_bh = deque(maxlen=buf_size)

    n_rows = len(df_beacons_sorted)
    res_n_obs = np.zeros(n_rows, dtype=int)
    res_fr = np.full(n_rows, 0.5, dtype=float)
    res_phat = np.zeros(n_rows, dtype=float)
    res_br = np.zeros(n_rows, dtype=float)
    res_dd = np.zeros(n_rows, dtype=float)
    res_bh_score = np.zeros(n_rows, dtype=float)
    res_t_bh = np.full(n_rows, clip_t_bh[0], dtype=float)
    res_flag_bh = np.zeros(n_rows, dtype=int)

    # Process beacons
    for i, (_, row) in enumerate(df_beacons_sorted.iterrows()):
        t = float(row[actual_t_col])
        ident = str(row["identity_id"])

        t_window_start = t - w_f

        # Global median relay delay in area in window (E32)
        area_median_delay = 0.0006  # default nominal 802.11p MAC delay (0.6 ms)
        if len(fwd_t_send) > 0:
            idx0 = np.searchsorted(fwd_t_send, t_window_start, side="right")
            idx1 = np.searchsorted(fwd_t_send, t, side="right")
            if idx1 > idx0:
                sub_arr = fwd_t_arrive[idx0:idx1]
                sub_delays = fwd_delays[idx0:idx1]
                avail_mask = (sub_arr <= t) & (sub_delays > 0.0)
                if np.any(avail_mask):
                    area_median_delay = float(np.median(sub_delays[avail_mask]))

        # Look up observations for this identity
        target_data = hops_by_target.get(ident)
        if target_data is None or len(target_data["t_send"]) == 0:
            # No observations: defaults
            n_j = 0
            fr_j = 0.5
            phat_j = 0.0
            br_j = 0.0
            dd_j = 0.0
            bh_score_j = 0.0
        else:
            ts_arr = target_data["t_send"]
            ta_arr = target_data["t_arrive"]
            fw_arr = target_data["forwarded"]
            lq_arr = target_data["lq"]
            dl_arr = target_data["hop_delay_s"]

            # Filter window: t - W_f < t_send <= t AND t_arrive <= t
            idx_start = np.searchsorted(ts_arr, t_window_start, side="right")
            idx_end = np.searchsorted(ts_arr, t, side="right")
            if idx_end > idx_start:
                sub_ta = ta_arr[idx_start:idx_end]
                mask = sub_ta <= t
                n_j = int(np.sum(mask))
                if n_j > 0:
                    sub_fw = fw_arr[idx_start:idx_end][mask]
                    sub_lq = lq_arr[idx_start:idx_end][mask]
                    sub_dl = dl_arr[idx_start:idx_end][mask]

                    f_j = int(np.sum(sub_fw))
                    # E26: Forwarding ratio
                    fr_j = float((f_j + alpha) / (n_j + alpha + beta))

                    # E27: Expected ratio
                    lq_j = float(np.mean(sub_lq))
                    if frexp_evaluator is not None:
                        frexp_j = float(frexp_evaluator(lq_j))
                    else:
                        frexp_j = float(max(floor_frexp, lq_j ** 2))

                    # E28: Estimated drop probability
                    phat_j = float(np.clip(1.0 - (fr_j / frexp_j), 0.0, 1.0))

                    # E29: Confidence weight
                    w_j = float(1.0 - math.exp(-n_j / n_0))

                    # E30: Black-hole score
                    bh_score_j = float(w_j * phat_j)

                    # E31: Burst ratio
                    br_j = compute_burst_ratio_e31(sub_fw.tolist(), epsilon=epsilon)

                    # E32: Delay deviation
                    j_fwd_delays = sub_dl[(sub_fw == 1) & (sub_dl > 0.0)].tolist()
                    dd_j = compute_delay_deviation_e32(j_fwd_delays, area_median_delay, epsilon=epsilon)
                else:
                    n_j = 0
                    fr_j = 0.5
                    phat_j = 0.0
                    br_j = 0.0
                    dd_j = 0.0
                    bh_score_j = 0.0
            else:
                n_j = 0
                fr_j = 0.5
                phat_j = 0.0
                br_j = 0.0
                dd_j = 0.0
                bh_score_j = 0.0

        # E33: Moving threshold
        t_bh_j = compute_moving_threshold_e33(b_bh, k_bh=1.0, clip_T_bh=clip_t_bh)
        flag_bh_j = 1 if bh_score_j > t_bh_j else 0

        # Update circular buffer
        b_bh.append(bh_score_j)

        res_n_obs[i] = n_j
        res_fr[i] = fr_j
        res_phat[i] = phat_j
        res_br[i] = br_j
        res_dd[i] = dd_j
        res_bh_score[i] = bh_score_j
        res_t_bh[i] = t_bh_j
        res_flag_bh[i] = flag_bh_j

    df_out = df_beacons_sorted.copy()
    df_out["fw_n_obs"] = res_n_obs
    df_out["fw_FR"] = res_fr
    df_out["fw_phat"] = res_phat
    df_out["fw_BR"] = res_br
    df_out["fw_DD"] = res_dd
    df_out["bh_score"] = res_bh_score
    df_out["t_bh"] = res_t_bh
    df_out["flag_bh"] = res_flag_bh

    # Reorder back to original index
    return df_out.loc[df_beacons.index]

