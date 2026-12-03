"""Step 6: VDF score computation with four methods (FIX, CLS, CAL, ORC).

Specification:
- Guide Step 6 & Prompt Notes:
  - Methods:
    - FIX: Expected time Te = t_ref * T + r_ref (base paper fixed reference)
    - CLS: Expected time Te = (t_ref / s_cls) * T + r_ref (certificate class table)
    - CAL: Expected time Te = a_v * T + r_v if profile_ok=1, else fallback to CLS (proposed)
    - ORC: Expected time Te = (t_ref / s_v) * T + r_ref (true hardware speed oracle)
  - Relative deviation:
    - D_i = |Ta_i - Te_i| / (Te_i + epsilon) (Equation E13)
  - Tolerance:
    - delta_i = max(delta_0, z_tol * sigma_rel_i) (Equation E14)
    - For FIX, CLS, ORC: sigma_rel = sigma_fleet
    - For CAL: sigma_rel = sigma_rel_v from relative calibration residuals (Note 2)
  - VDF score:
    - VDF_score_i = clip(D_i - delta_i, 0.0, 1.0) (Equation E15)
  - Slowdown ratio:
    - q_i = Ta_i / (Te_i + epsilon) (Equation E16)
  - Rules for no_response:
    - Rule G (Guide Step 4.6): no_response = 1 gives score 1.0
    - Rule R2 (D4.10 / Note 3): no_response = 1 gives score 1.0 only if next in-range puzzle is also no_response; else missing
    - For both rules: busy_calibrating = 1 or in_range = 0 are treated as missing (vdf_missing = 1)
  - Feature joining:
    - Per identity and beacon time, latest puzzle result at most 10 s old; otherwise score 0, q = 1, vdf_missing = 1 (Guide Step 6.8).
"""

from collections import deque
from pathlib import Path
from typing import Dict, Any, Optional, Tuple
import json
import numpy as np
import pandas as pd


METHODS = ["FIX", "CLS", "CAL", "ORC"]
CLASS_SPEEDS = {"H": 1.0, "M": 0.5, "L": 0.25}


def load_calibration_constants(path: Optional[Path] = None) -> Dict[str, float]:
    """Load sigma_fleet and r_ref from data/calibration_constants.json."""
    if path is None:
        path = Path(__file__).resolve().parent.parent / "data" / "calibration_constants.json"
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"r_ref": 0.005, "sigma_fleet": 0.05}


def save_calibration_constants(constants: Dict[str, float], path: Optional[Path] = None):
    """Save sigma_fleet and r_ref to data/calibration_constants.json."""
    if path is None:
        path = Path(__file__).resolve().parent.parent / "data" / "calibration_constants.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(constants, f, indent=2)


def compute_dither_offset(puzzle_id: int, rsu_id: int, identity_id: str, dither_range: float = 0.20) -> float:
    """Deterministically compute dither offset d_i in [-dither_range, +dither_range].
    Uses 64-bit FNV-1a hash matching sim/VdfDither.h exactly.
    """
    key = f"{puzzle_id}:{rsu_id}:{identity_id}".encode("utf-8")
    h = 14695981039346656037
    fnv_prime = 1099511628211
    mask64 = 0xFFFFFFFFFFFFFFFF
    for b in key:
        h = ((h ^ b) * fnv_prime) & mask64
    rem = h % 1000000
    u = rem / 1000000.0
    return -dither_range + (2.0 * dither_range * u)


def compute_dithered_difficulty(base_t: int, puzzle_id: int, rsu_id: int, identity_id: str, dither_range: float = 0.20) -> int:
    """Compute integer dithered difficulty T_i = round(base_t * (1 + d_i))."""
    d_i = compute_dither_offset(puzzle_id, rsu_id, identity_id, dither_range)
    return int(round(base_t * (1.0 + d_i)))


def compute_expected_time(
    method: str,
    T: float,
    t_ref: float,
    r_ref: float,
    device_class: str = "H",
    true_speed: float = 1.0,
    prof_a_v: Optional[float] = None,
    prof_r_v: Optional[float] = None,
    profile_ok: int = 1,
) -> float:
    """Compute expected compute + network time Te under the specified method (E12)."""
    s_cls = CLASS_SPEEDS.get(device_class, 1.0)
    if method == "FIX":
        return t_ref * T + r_ref
    elif method == "CLS":
        return (t_ref / s_cls) * T + r_ref
    elif method == "CAL":
        if profile_ok == 1 and prof_a_v is not None and prof_a_v > 0.0 and prof_r_v is not None:
            return prof_a_v * T + prof_r_v
        else:
            # Fallback to CLS (Guide Step 5.3)
            return (t_ref / s_cls) * T + r_ref
    elif method == "ORC":
        s = true_speed if true_speed > 0.0 else s_cls
        return (t_ref / s) * T + r_ref
    else:
        raise ValueError(f"Unknown VDF method: {method}")


def compute_tolerance(
    method: str,
    delta_0: float,
    z_tol: float,
    sigma_fleet: float,
    prof_sigma_rel: Optional[float] = None,
    profile_ok: int = 1,
    cal_net_noise: bool = False,
    sigma_net_rel: float = 0.0,
) -> float:
    """Compute tolerance delta under the specified method (E14, Note 2 & Decision D7.8)."""
    if method == "CAL" and profile_ok == 1 and prof_sigma_rel is not None and prof_sigma_rel > 0.0:
        if cal_net_noise and sigma_net_rel > 0.0:
            sigma_rel = float(np.sqrt(prof_sigma_rel**2 + sigma_net_rel**2))
        else:
            sigma_rel = prof_sigma_rel
    else:
        sigma_rel = sigma_fleet
    return max(delta_0, z_tol * sigma_rel)


def _pid(x) -> str:
    """Physical-vehicle key as text; '7', 7 and 7.0 map to the same key."""
    try:
        f = float(x)
        return str(int(f)) if f.is_integer() else str(x)
    except (TypeError, ValueError):
        return str(x)


def profile_to_token(a_v: float, r_v: float, sigma_rel: float, tok: dict, r_ref: float):
    """Unlinkable profile token (D17.1): quantised slope, fleet round trip, bucketed noise."""
    step = float(np.log1p(float(tok.get("a_step", 0.10))))
    a_q = float(np.exp(np.round(np.log(a_v) / step) * step)) if a_v > 0 else a_v
    r_q = float(r_ref) if tok.get("r_mode", "ref") == "ref" else float(r_v)
    buckets = [float(b) for b in tok.get("sigma_buckets", [0.05, 0.10, 0.15, 0.25])]
    s_q = next((b for b in buckets if sigma_rel <= b), buckets[-1])
    return a_q, r_q, s_q


def score_vdf_dataset(
    df_vdf: pd.DataFrame,
    df_profiles: Optional[pd.DataFrame] = None,
    t_ref: float = 7.2635e-06,
    r_ref: float = 0.005,
    sigma_fleet: float = 0.05,
    delta_0: float = 0.05,
    z_tol: float = 2.0,
    epsilon: float = 1.0e-06,
    rule: str = "Rule_R2",
    round_correction: bool = False,
    cal_net_noise: bool = False,
    sigma_net_rel: float = 0.0,
    profile_token: Optional[dict] = None,
) -> pd.DataFrame:
    """Score all puzzle events in df_vdf under the 4 methods and specified no_response rule.

    profile_token (D17.1): if given and enabled, CAL uses the unlinkable profile token instead of the exact profile:
    a_v rounded on a logarithmic grid of relative step a_step, r_v replaced by the fleet round trip r_ref
    (r_mode 'ref'), sigma_rel rounded up to the next of sigma_buckets. The token holds no vehicle-specific value,
    so pseudonyms carrying the same token cannot be linked by the fog node. Profiles are looked up time-aware: the
    latest valid profile calibrated at or before the puzzle was sent (no profile -> CLS fallback).

    Args:
        df_vdf: DataFrame of vdf_events.csv.
        df_profiles: DataFrame of profiles.csv (optional).
        t_ref, r_ref, sigma_fleet, delta_0, z_tol, epsilon: VDF parameters.
        rule: 'Rule_R2' (Active, default) or 'Rule_G' (Sensitivity analysis).
        round_correction: Whether to apply common-mode round network delay correction.

    Returns:
        DataFrame with vdf_Te_*, vdf_D_*, vdf_delta_*, vdf_score_*, vdf_q_*, vdf_missing_* for all 4 methods.
    """
    df = df_vdf.copy()
    is_rule_r2 = rule in ["Rule_R2", "R2"]

    # Profiles per phys_id, time-ordered; looked up time-aware below (latest valid profile at or before the event)
    prof_map = {}
    tok = profile_token if (profile_token and profile_token.get("enabled", False)) else None
    if df_profiles is not None and len(df_profiles) > 0:
        valid_p = df_profiles[df_profiles["profile_ok"] == 1]
        if "t_calibrated" in valid_p.columns:
            valid_p = valid_p.sort_values("t_calibrated", kind="stable")
        for _, row in valid_p.iterrows():
            pid = _pid(row["phys_id"])
            a, r, sg = float(row["a_v"]), float(row["r_v"]), float(row.get("sigma_rel", 0.0))
            if tok is not None:
                a, r, sg = profile_to_token(a, r, sg, tok, r_ref)
            prof_map.setdefault(pid, []).append((float(row.get("t_calibrated", -1.0)), {
                "a_v": a, "r_v": r, "sigma_rel": sg, "profile_ok": 1}))

    def lookup_profile(pid, t_send):
        lst = prof_map.get(pid)
        if not lst:
            return None
        cur = None
        for t_cal, info in lst:
            if t_cal <= t_send:
                cur = info
            else:
                break
        return cur

    # Evaluate consecutive no_response for Rule R2
    # Rule R2: no_response = 1 gives score 1.0 ONLY if next in-range puzzle for same identity is ALSO no_response
    if is_rule_r2:
        df = df.sort_values(by=["identity_id", "t_send"]).reset_index(drop=True)
        # Determine consecutive no_response
        next_no_resp = df.groupby("identity_id")["no_response"].shift(-1)
        next_in_range = df.groupby("identity_id")["in_range"].shift(-1)
        # Consecutive if next event exists, is in_range, and is also no_response
        df["consecutive_no_resp"] = (df["no_response"] == 1) & (next_no_resp == 1) & (next_in_range == 1)

    round_cols = [c for c in ["rsu_id", "puzzle_id"] if c in df.columns]

    for m in METHODS:
        col_te = f"vdf_Te_{m}"
        col_d = f"vdf_D_{m}"
        col_delta = f"vdf_delta_{m}"
        col_score = f"vdf_score_{m}"
        col_q = f"vdf_q_{m}"
        col_missing = f"vdf_missing_{m}"

        raw_tes = []
        deltas = []
        answered_mask = []

        for idx, row in df.iterrows():
            in_range = int(row.get("in_range", 1))
            busy_calib = int(row.get("busy_calibrating", 0))
            no_resp = int(row.get("no_response", 0))

            if in_range == 0 or busy_calib == 1 or no_resp == 1:
                raw_tes.append(np.nan)
                deltas.append(np.nan)
                answered_mask.append(False)
                continue

            Ta = float(row["Ta"])
            T = float(row["T"])
            dev_cls = str(row.get("device_class", "H"))
            true_s = float(row.get("true_speed_factor", 1.0))
            phys = str(row.get("phys_id", ""))

            p_info = lookup_profile(_pid(phys), float(row.get("t_send", np.inf)))
            pa = p_info["a_v"] if p_info else None
            pr = p_info["r_v"] if p_info else None
            psig = p_info["sigma_rel"] if p_info else None
            pok = p_info["profile_ok"] if p_info else 0

            te = compute_expected_time(
                m, T, t_ref, r_ref,
                device_class=dev_cls,
                true_speed=true_s,
                prof_a_v=pa,
                prof_r_v=pr,
                profile_ok=pok,
            )
            delta = compute_tolerance(
                m, delta_0, z_tol, sigma_fleet,
                prof_sigma_rel=psig,
                profile_ok=pok,
                cal_net_noise=cal_net_noise,
                sigma_net_rel=sigma_net_rel,
            )
            raw_tes.append(te)
            deltas.append(delta)
            answered_mask.append(True)

        df[f"_raw_te_{m}"] = raw_tes
        df[f"_delta_{m}"] = deltas
        df[f"_answered_{m}"] = answered_mask

        # Compute e_round per round if enabled
        if round_correction and len(round_cols) > 0:
            e_rounds = np.zeros(len(df), dtype=float)
            ans_indices = df[df[f"_answered_{m}"]].index
            if len(ans_indices) > 0:
                df_ans = df.loc[ans_indices].copy()
                df_ans["res"] = df_ans["Ta"] - df_ans[f"_raw_te_{m}"]
                for _, grp in df_ans.groupby(round_cols):
                    res_vals = grp["res"].values
                    idxs = grp.index.values
                    n_grp = len(res_vals)
                    if n_grp <= 1:
                        e_rounds[idxs] = 0.0
                    else:
                        for k in range(n_grp):
                            others = np.delete(res_vals, k)
                            e_rounds[idxs[k]] = float(np.median(others))
            df[f"_e_round_{m}"] = e_rounds
        else:
            df[f"_e_round_{m}"] = 0.0

        final_tes = []
        ds = []
        final_deltas = []
        scores = []
        qs = []
        missings = []

        for idx, row in df.iterrows():
            in_range = int(row.get("in_range", 1))
            busy_calib = int(row.get("busy_calibrating", 0))
            no_resp = int(row.get("no_response", 0))

            if in_range == 0 or busy_calib == 1:
                final_tes.append(np.nan)
                ds.append(np.nan)
                final_deltas.append(np.nan)
                scores.append(0.0)
                qs.append(1.0)
                missings.append(1)
                continue

            if no_resp == 1:
                if not is_rule_r2:
                    final_tes.append(np.nan)
                    ds.append(np.nan)
                    final_deltas.append(np.nan)
                    scores.append(1.0)
                    qs.append(1.0)
                    missings.append(0)
                else:
                    is_consec = bool(row.get("consecutive_no_resp", False))
                    if is_consec:
                        final_tes.append(np.nan)
                        ds.append(np.nan)
                        final_deltas.append(np.nan)
                        scores.append(1.0)
                        qs.append(1.0)
                        missings.append(0)
                    else:
                        final_tes.append(np.nan)
                        ds.append(np.nan)
                        final_deltas.append(np.nan)
                        scores.append(0.0)
                        qs.append(1.0)
                        missings.append(1)
                continue

            # Answered event: apply round correction
            raw_te = row[f"_raw_te_{m}"]
            e_rnd = row[f"_e_round_{m}"]
            corr_te = raw_te + max(0.0, e_rnd)
            Ta = float(row["Ta"])
            delta = row[f"_delta_{m}"]

            d = abs(Ta - corr_te) / (corr_te + epsilon)
            sc = float(np.clip(d - delta, 0.0, 1.0))
            q = float(Ta / (corr_te + epsilon))

            final_tes.append(corr_te)
            ds.append(d)
            final_deltas.append(delta)
            scores.append(sc)
            qs.append(q)
            missings.append(0)

        df[col_te] = final_tes
        df[col_d] = ds
        df[col_delta] = final_deltas
        df[col_score] = scores
        df[col_q] = qs
        df[col_missing] = missings

        df.drop(columns=[f"_raw_te_{m}", f"_delta_{m}", f"_answered_{m}", f"_e_round_{m}"], inplace=True)

    return df


def apply_vdf_persistence(df_scored_vdf: pd.DataFrame, n: int = 3) -> pd.DataFrame:
    """Compute rolling median of last n in-range, scored VDF event scores per identity.

    For each identity and each method (FIX, CLS, CAL, ORC):
    The VDF score used by Layer 1 is the median of its last n in-range, scored VDF event scores.
    Hardware and concurrency slowdowns are persistent; MAC delay contention spikes are transient.
    """
    if n <= 1:
        return df_scored_vdf

    df = df_scored_vdf.copy().sort_values(by=["t_send", "identity_id"]).reset_index(drop=True)

    for m in METHODS:
        col_score = f"vdf_score_{m}"
        history: Dict[str, deque] = {}
        new_scores = []

        for idx, row in df.iterrows():
            ident = str(row["identity_id"])
            in_range = int(row.get("in_range", 1))
            busy_cal = int(row.get("busy_calibrating", 0))
            missing = int(row.get(f"vdf_missing_{m}", 0))

            if in_range == 0 or busy_cal == 1 or missing == 1:
                new_scores.append(float(row[col_score]))
                continue

            q = history.setdefault(ident, deque(maxlen=n))
            q.append(float(row[col_score]))
            new_scores.append(float(np.median(q)))

        df[col_score] = new_scores

    return df


def join_vdf_to_beacons(
    df_beacons: pd.DataFrame,
    df_scored_vdf: pd.DataFrame,
    active_method: str = "CAL",
    max_age_s: float = 10.0,
) -> pd.DataFrame:
    """Join scored VDF features to beacons per Guide Step 6.8.

    Per identity and beacon time t:
      - Uses most recent puzzle result of that identity at most max_age_s old (t - t_send <= 10.0).
      - If no result: score = 0, q = 1, Te = NaN, D = NaN, vdf_missing = 1.
    """
    b_df = df_beacons.copy().sort_values(by="t").reset_index(drop=True)
    v_df = df_scored_vdf.copy().sort_values(by="t_send").reset_index(drop=True)

    # We will perform merge_asof on identity_id and time
    # Beacon time is 't', VDF send time is 't_send'
    merged = pd.merge_asof(
        b_df,
        v_df,
        left_on="t",
        right_on="t_send",
        by="identity_id",
        direction="backward",
        suffixes=("", "_vdf"),
    )

    # Filter by max_age
    age = merged["t"] - merged["t_send"]
    valid_window = (age >= 0.0) & (age <= max_age_s)

    # Set active method columns
    for m in METHODS:
        col_score = f"vdf_score_{m}"
        col_q = f"vdf_q_{m}"
        col_te = f"vdf_Te_{m}"
        col_d = f"vdf_D_{m}"
        col_missing = f"vdf_missing_{m}"

        merged.loc[~valid_window, col_score] = 0.0
        merged.loc[~valid_window, col_q] = 1.0
        merged.loc[~valid_window, col_te] = np.nan
        merged.loc[~valid_window, col_d] = np.nan
        merged.loc[~valid_window, col_missing] = 1

    # Active method aliases
    merged["vdf_score"] = merged[f"vdf_score_{active_method}"]
    merged["vdf_q"] = merged[f"vdf_q_{active_method}"]
    merged["vdf_Te"] = merged[f"vdf_Te_{active_method}"]
    merged["vdf_D"] = merged[f"vdf_D_{active_method}"]
    merged["vdf_missing"] = merged[f"vdf_missing_{active_method}"]

    return merged

