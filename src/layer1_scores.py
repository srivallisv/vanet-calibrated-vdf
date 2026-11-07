"""Layer-1 scoring functions for VANET C1+C2 project.

Specification:
- Guide Step 7 & Prompt Section 5A.3:
  - Equation E18: Spatial score
    Spatial_i = clip(|D_obs - V_avg * dt| / (V_avg * dt + eps), 0.0, 1.0)
    where:
      D_obs = sqrt((x2 - x1)^2 + (y2 - y1)^2)
      V_avg = 0.5 * (v1 + v2)
      dt = t2 - t1
      eps = 1e-6
- Decision D3.3 & D4.3:
  - Duplicate receptions of the same physical beacon (same identity_id and seq_num)
    preserve the spatial score computed for that beacon.
"""

import math
from typing import List, Optional
import numpy as np
import pandas as pd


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

    Args:
        x1, y1: Prior claimed coordinates (meters).
        v1: Prior claimed speed (m/s).
        t1: Prior timestamp (seconds).
        x2, y2: Current claimed coordinates (meters).
        v2: Current claimed speed (m/s).
        t2: Current timestamp (seconds).
        d_min: Small-displacement floor in meters (default 1.0 m, Decision D4.9).

    Returns:
        float: Spatial score clipped to [0.0, 1.0].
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
    """Compute offline spatial scores for every row in a beacons dataframe.

    Rows are processed per identity in chronological order. Duplicate receptions
    of the same physical beacon across multiple RSUs share the same spatial score.
    """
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
                # Duplicate reception of the exact same beacon at another RSU (Decision D3.3)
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
