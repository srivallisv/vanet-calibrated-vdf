"""Step 10: Log the dataset for VANET C1+C2 project.

Specification:
- Guide Step 10 (lines 1570-1674):
  - One row per (run, identity, beacon time t) after 60 s warm-up.
  - Exactly the columns in the Guide table (Identification, Ground truth, Labels,
    13 base raw, 10 base Layer-1, 6 new inputs, C1 analysis, C2 analysis, Predictions).
  - Parquet per run plus CSV copy.
  - manifest.csv with row count, SHA-256 checksums, config hash / settings.
  - data_dictionary.csv generated from code.
  - Separation of ground-truth columns (never model inputs).
  - No NaN in any of the 29 model input columns.
"""

from collections import deque
import hashlib
import json
import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
import numpy as np
import pandas as pd

from src.config_loader import load_config
from src.data_dictionary import (
    DATA_COLUMNS,
    generate_data_dictionary,
    get_full_29_inputs,
    get_ground_truth_columns,
)
from src.vdf_scoring import load_calibration_constants
from src.black_hole_monitor import (
    build_calibrated_frexp_evaluator,
    compute_black_hole_features,
)
from src.layer1_scores import run_layer1_pipeline


def compute_claimed_accel(df: pd.DataFrame) -> pd.Series:
    """Compute claimed acceleration (claimed_speed(t) - claimed_speed(t_prev)) / Delta_t per identity.
    
    Formula from data_dictionary.csv:
        claimed_accel = (claimed_speed(t) - claimed_speed(t_prev)) / Delta_t
        0.0 for the first beacon of each identity.
    """
    df_sorted = df.sort_values(by=["identity_id", "t"]).copy()
    accels = pd.Series(0.0, index=df_sorted.index, dtype=float)

    for _, group in df_sorted.groupby("identity_id"):
        if len(group) <= 1:
            continue
        speeds = group["claimed_speed"].values
        times = group["t"].values
        idxs = group.index.values

        dt = np.diff(times)
        dv = np.diff(speeds)
        # Avoid division by zero
        dt_safe = np.maximum(0.0001, dt)
        a_vals = dv / dt_safe
        # First beacon is 0.0, subsequent beacons are a_vals
        accels.loc[idxs[1:]] = a_vals

    return accels.loc[df.index]


def build_step10_dataset_for_run(
    run_dir: Path,
    cfg: Optional[dict] = None,
    calibration_constants: Optional[dict] = None,
    frexp_evaluator: Optional[Any] = None,
    warmup_s: float = 60.0,
) -> pd.DataFrame:
    """Build the single complete Step 10 dataset for a simulation run.

    Deduplicates multi-RSU beacon receptions (Decision D3.3), executes Layer-1 scoring
    under active settings (D7.7 dither 0.50, CAL method, Rule R2), executes Black-Hole
    monitoring under active settings (D9.1 calibrated FRexp, D9.2 W_f = 30 s), joins
    ground truth from attackers.csv and profiles.csv, attaches identification metadata,
    pre-allocates prediction columns for Step 12, filters post-warmup rows (t >= warmup_s),
    and enforces exact schema compliance.

    Args:
        run_dir: Path to directory containing simulation log CSVs.
        cfg: Configuration dictionary (loads config.yaml if None).
        calibration_constants: Calibration constants dictionary (loads calibration_constants.json if None).
        frexp_evaluator: Evaluator callable for calibrated FR_exp(LQ).
        warmup_s: Warmup cutoff time in seconds (default 60.0 s).

    Returns:
        DataFrame strictly adhering to DATA_COLUMNS schema for t >= warmup_s.
    """
    if cfg is None:
        cfg = load_config()
    if calibration_constants is None:
        calibration_constants = load_calibration_constants()
    if frexp_evaluator is None:
        frexp_evaluator = build_calibrated_frexp_evaluator(calibration_constants)

    run_id = run_dir.name

    # 1. Load run_settings if present, else parse run_id
    settings_file = run_dir / "run_settings.json"
    if settings_file.exists():
        with open(settings_file, "r") as f:
            r_settings = json.load(f)
        seed = int(r_settings.get("seed", 1))
        N = int(r_settings.get("N", 150))
        rho = float(r_settings.get("rho", 0.0))
        mix_id = str(r_settings.get("mix", "Mix-0"))
        scenario_tag = str(r_settings.get("scenario", "S0"))
    else:
        # Fallback parse from run_id: s01_n150_r20_m1_aMIX_pMIX
        parts = run_id.split("_")
        seed = int(parts[0].replace("s", "")) if len(parts) > 0 else 1
        N = int(parts[1].replace("n", "")) if len(parts) > 1 else 150
        rho = float(parts[2].replace("r", "")) / 100.0 if len(parts) > 2 else 0.0
        mix_id = f"Mix-{parts[3].replace('m', '')}" if len(parts) > 3 else "Mix-0"
        scenario_tag = parts[4].replace("a", "") if len(parts) > 4 else "S0"

    # 2. Load input logs
    df_beacons = pd.read_csv(run_dir / "beacons.csv")
    df_vdf = pd.read_csv(run_dir / "vdf_events.csv")
    df_prof = pd.read_csv(run_dir / "profiles.csv") if (run_dir / "profiles.csv").exists() else pd.DataFrame()
    df_att = pd.read_csv(run_dir / "attackers.csv") if (run_dir / "attackers.csv").exists() else pd.DataFrame()
    df_hops = pd.read_csv(run_dir / "hops.csv") if (run_dir / "hops.csv").exists() else pd.DataFrame()

    # Pre-sort beacons so deduplication in Layer-1 pipeline keeps the reception with best RSSI
    # (Decision D3.3: FogNode deduplication per (identity_id, seq_num))
    df_beacons = df_beacons.sort_values(
        by=["identity_id", "seq_num", "rssi_dbm"], ascending=[True, True, False]
    ).reset_index(drop=True)

    # 3. Compute claimed_accel on deduplicated beacons
    # Deduplicate view for calculating acceleration
    df_dedup_tmp = df_beacons.drop_duplicates(subset=["identity_id", "seq_num"], keep="first").copy()
    accel_series = compute_claimed_accel(df_dedup_tmp)
    df_dedup_tmp["claimed_accel"] = accel_series

    # 4. Run Layer-1 pipeline (VDF scoring with CAL method, spatial, temporal, history, weights, SS, T_ss)
    df_l1 = run_layer1_pipeline(
        df_beacons=df_dedup_tmp,
        df_vdf=df_vdf,
        df_profiles=df_prof,
        df_attackers=df_att,
        vdf_method="CAL",
        vdf_rule="Rule_R2",
        calibration_constants=calibration_constants,
        cfg=cfg,
    )

    # 5. Run Step 9 Black-Hole monitor (W_f = 30s, calibrated FRexp, BR, DD, bh_score, T_bh)
    df_bh = compute_black_hole_features(
        df_beacons=df_l1,
        df_hops=df_hops,
        cfg=cfg,
        frexp_evaluator=frexp_evaluator,
    )

    # 6. Join Profile metrics by phys_id
    t_ref = float(calibration_constants.get("t_ref", 0.000007))
    r_ref = float(calibration_constants.get("r_ref", 0.004))
    sigma_fleet = float(calibration_constants.get("sigma_fleet", 0.001))

    prof_dict = {}
    if len(df_prof) > 0:
        # Keep latest profile per phys_id
        for _, p_row in df_prof.iterrows():
            pid = str(p_row["phys_id"])
            prof_dict[pid] = {
                "a_v": float(p_row.get("a_v", t_ref)),
                "r_v": float(p_row.get("r_v", r_ref)),
                "sigma_v": float(p_row.get("sigma_v", sigma_fleet)),
                "s_hat": float(p_row.get("s_hat", 1.0)),
                "profile_ok": int(p_row.get("profile_ok", 0)),
                "profile_drift": float(p_row.get("profile_drift", 0.0)),
                "err_v": float(p_row.get("err_v", 0.0)),
            }

    # 7. Join Ground Truth / Attackers by phys_id
    att_dict = {}
    if len(df_att) > 0:
        for _, a_row in df_att.iterrows():
            pid = str(a_row["phys_id"])
            att_dict[pid] = {
                "scenario": str(a_row.get("scenario", "S0")),
                "k_v": int(a_row.get("k", 1)),
                "p_drop": float(a_row.get("p", 0.0)),
                "device_class_true": str(a_row.get("device_class", "H")),
                "device_class": str(a_row.get("device_class", "H")),
                "true_speed_factor": float(a_row.get("true_speed_factor", 1.0)),
                "y_sybil": int(a_row.get("y_sybil", 0)),
                "y_bh": int(a_row.get("y_bh", 0)),
                "y_mal": int(a_row.get("y_mal", 0)),
            }

    # 8. Assemble all columns
    n_rows = len(df_bh)
    phys_ids = df_bh["phys_id"].astype(str).values

    # Pre-allocate arrays
    col_a_v = np.zeros(n_rows, dtype=float)
    col_r_v = np.zeros(n_rows, dtype=float)
    col_sigma_v = np.zeros(n_rows, dtype=float)
    col_s_hat = np.zeros(n_rows, dtype=float)
    col_profile_ok = np.zeros(n_rows, dtype=int)
    col_profile_drift = np.zeros(n_rows, dtype=float)
    col_err_v = np.zeros(n_rows, dtype=float)

    col_scenario = []
    col_k_v = np.ones(n_rows, dtype=int)
    col_p_drop = np.zeros(n_rows, dtype=float)
    col_dev_cls_true = []
    col_dev_cls = []
    col_speed_fac = np.ones(n_rows, dtype=float)
    col_y_sybil = np.zeros(n_rows, dtype=int)
    col_y_bh = np.zeros(n_rows, dtype=int)
    col_y_mal = np.zeros(n_rows, dtype=int)

    for i in range(n_rows):
        pid = phys_ids[i]
        # Profile
        p_info = prof_dict.get(pid)
        if p_info:
            col_a_v[i] = p_info["a_v"]
            col_r_v[i] = p_info["r_v"]
            col_sigma_v[i] = p_info["sigma_v"]
            col_s_hat[i] = p_info["s_hat"]
            col_profile_ok[i] = p_info["profile_ok"]
            col_profile_drift[i] = p_info["profile_drift"]
            col_err_v[i] = p_info["err_v"]
        else:
            col_a_v[i] = t_ref
            col_r_v[i] = r_ref
            col_sigma_v[i] = sigma_fleet
            col_s_hat[i] = 1.0
            col_profile_ok[i] = 0
            col_profile_drift[i] = 0.0
            col_err_v[i] = 0.0

        # Attacker / Ground Truth
        a_info = att_dict.get(pid)
        if a_info:
            col_scenario.append(a_info["scenario"])
            col_k_v[i] = a_info["k_v"]
            col_p_drop[i] = a_info["p_drop"]
            col_dev_cls_true.append(a_info["device_class_true"])
            col_dev_cls.append(a_info["device_class"])
            col_speed_fac[i] = a_info["true_speed_factor"]
            col_y_sybil[i] = a_info["y_sybil"]
            col_y_bh[i] = a_info["y_bh"]
            col_y_mal[i] = a_info["y_mal"]
        else:
            # Honest baseline defaults
            col_scenario.append("S0")
            col_k_v[i] = 1
            col_p_drop[i] = 0.0
            col_dev_cls_true.append("H")
            col_dev_cls.append("H")
            col_speed_fac[i] = 1.0
            col_y_sybil[i] = 0
            col_y_bh[i] = 0
            col_y_mal[i] = 0

    # Assign metadata
    df_bh["run_id"] = run_id
    df_bh["seed"] = seed
    df_bh["N"] = N
    df_bh["rho"] = rho
    df_bh["mix_id"] = mix_id

    # Ground truth
    df_bh["scenario"] = col_scenario
    df_bh["k_v"] = col_k_v
    df_bh["p_drop"] = col_p_drop
    df_bh["device_class_true"] = col_dev_cls_true
    df_bh["device_class"] = col_dev_cls
    df_bh["true_speed_factor"] = col_speed_fac
    df_bh["err_v"] = col_err_v
    df_bh["busy_calibrating"] = pd.to_numeric(df_bh.get("busy_calibrating", 0), errors="coerce").fillna(0).astype(int)

    # Labels
    df_bh["y_sybil"] = col_y_sybil
    df_bh["y_bh"] = col_y_bh
    df_bh["y_mal"] = col_y_mal

    # Profile features
    df_bh["a_v"] = col_a_v
    df_bh["r_v"] = col_r_v
    df_bh["sigma_v"] = col_sigma_v
    df_bh["s_hat"] = col_s_hat
    df_bh["profile_ok"] = col_profile_ok
    df_bh["profile_drift"] = col_profile_drift

    # Fill predictions with NaN (pre-allocated for Step 12)
    df_bh["P_S"] = np.nan
    df_bh["P_B"] = np.nan
    df_bh["P_mal"] = np.nan
    df_bh["trust"] = np.nan
    df_bh["blacklisted"] = np.nan

    # 9. Filter for post-warmup only: t >= warmup_s
    df_post_warmup = df_bh[df_bh["t"] >= warmup_s].copy().reset_index(drop=True)

    # 10. Align columns exactly to DATA_COLUMNS order
    expected_cols = [c.name for c in DATA_COLUMNS]
    for col_name in expected_cols:
        if col_name not in df_post_warmup.columns:
            raise KeyError(f"Required column '{col_name}' missing from constructed dataframe!")

    df_final = df_post_warmup[expected_cols].copy()

    # Cast integer columns to int32 / int64
    int_cols = [
        "seed", "N", "seq_num", "rsu_id", "warmup_flag",
        "k_v", "busy_calibrating", "y_sybil", "y_bh", "y_mal",
        "neighbor_count", "fw_n_obs", "profile_ok", "vdf_missing",
        "flag_bh", "flag_ss",
    ]
    for ic in int_cols:
        if ic in df_final.columns:
            df_final[ic] = pd.to_numeric(df_final[ic], errors="coerce").fillna(0).astype(int)

    # Verify no NaN in any of the 29 model inputs
    full29 = get_full_29_inputs()
    for feat in full29:
        nan_count = df_final[feat].isna().sum()
        if nan_count > 0:
            raise ValueError(f"Feature '{feat}' has {nan_count} NaNs in run '{run_id}'!")

    return df_final


def save_dataset_artifacts(
    df: pd.DataFrame,
    run_id: str,
    output_dir: Path,
) -> Tuple[Path, Path, str, str]:
    """Save dataset to Parquet and CSV formats, and compute their SHA-256 checksums."""
    output_dir.mkdir(parents=True, exist_ok=True)
    parquet_path = output_dir / f"{run_id}.parquet"
    csv_path = output_dir / f"{run_id}.csv"

    # Save Parquet
    df.to_parquet(parquet_path, index=False, engine="pyarrow")
    with open(parquet_path, "rb") as f:
        sha256_parquet = hashlib.sha256(f.read()).hexdigest()

    # Save CSV
    df.to_csv(csv_path, index=False)
    with open(csv_path, "rb") as f:
        sha256_csv = hashlib.sha256(f.read()).hexdigest()

    return parquet_path, csv_path, sha256_parquet, sha256_csv


def build_manifest(manifest_records: List[Dict[str, Any]], output_path: Path) -> pd.DataFrame:
    """Build and save manifest.csv containing dataset file metadata and checksums."""
    df_manifest = pd.DataFrame(manifest_records)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df_manifest.to_csv(output_path, index=False)
    return df_manifest


def generate_spotcheck_trace(
    datasets: Dict[str, pd.DataFrame],
    runs_dir: Path,
    n_samples: int = 20,
    seed: int = 42,
    output_path: Optional[Path] = None,
) -> pd.DataFrame:
    """Spot-check 20 random rows across runs, tracing each to simulation log lines.

    Traces each sampled row to:
    - beacons.csv: reception time, claimed (x, y, speed), dist_to_rsu, rssi_dbm
    - hops.csv: forwarding count matching fw_n_obs
    - vdf_events.csv: latest puzzle response, Ta, Te
    - attackers.csv: scenario, k, p matching y_sybil, y_bh, y_mal
    """
    rng = np.random.RandomState(seed)
    all_runs = list(datasets.keys())
    
    # Stratified or uniform random sampling across runs
    samples_per_run = max(1, n_samples // len(all_runs))
    sampled_rows = []

    for r_id in all_runs:
        df_r = datasets[r_id]
        if len(df_r) == 0:
            continue
        k_pick = min(len(df_r), samples_per_run)
        chosen_indices = rng.choice(df_r.index, size=k_pick, replace=False)
        for idx in chosen_indices:
            sampled_rows.append((r_id, df_r.loc[idx]))
            if len(sampled_rows) >= n_samples:
                break
        if len(sampled_rows) >= n_samples:
            break

    # If still fewer than n_samples, fill from random runs
    while len(sampled_rows) < n_samples:
        r_id = rng.choice(all_runs)
        df_r = datasets[r_id]
        idx = rng.choice(df_r.index)
        sampled_rows.append((r_id, df_r.loc[idx]))

    # Trace each sampled row to simulation source files
    trace_records = []
    for sample_idx, (r_id, row) in enumerate(sampled_rows):
        r_dir = runs_dir / r_id
        t = float(row["t"])
        pos_t = float(row["pos_time"]) if ("pos_time" in row and not pd.isna(row["pos_time"])) else t
        ident = str(row["identity_id"])
        phys = str(row["phys_id"])
        seq = int(row["seq_num"])

        # 1. Trace to beacons.csv
        df_b = pd.read_csv(r_dir / "beacons.csv")
        b_match = df_b[(df_b["identity_id"] == ident) & (df_b["seq_num"] == seq)]
        if len(b_match) > 0:
            b_line = int(b_match.index[0]) + 2  # 1-based header + 1
            b_x = float(b_match.iloc[0]["claimed_x"])
            b_y = float(b_match.iloc[0]["claimed_y"])
            b_spd = float(b_match.iloc[0]["claimed_speed"])
            b_rsu = int(b_match.iloc[0]["rsu_id"])
            beacon_match_ok = (
                abs(b_x - float(row["claimed_x"])) < 1e-4 and
                abs(b_y - float(row["claimed_y"])) < 1e-4 and
                abs(b_spd - float(row["claimed_speed"])) < 1e-4
            )
        else:
            b_line = -1
            b_rsu = -1
            beacon_match_ok = False

        # 2. Trace to hops.csv (window W_f = 30s with 1.0s reporting delay, Guide Step 9 / E25)
        # Evaluated at pos_time (SUMO mobility event timestamp)
        df_h = pd.read_csv(r_dir / "hops.csv") if (r_dir / "hops.csv").exists() else pd.DataFrame()
        if len(df_h) > 0:
            df_h_clean = df_h[
                (df_h["next_hop_identity"] == ident) &
                (df_h["is_dest"] == 0) &
                (df_h["t_send"] > pos_t - 30.0) &
                (df_h["t_send"] <= pos_t)
            ].copy()
            if len(df_h_clean) > 0:
                t_obs = pd.to_numeric(df_h_clean["t_observed"], errors="coerce")
                t_snd = pd.to_numeric(df_h_clean["t_send"], errors="coerce")
                t_obs_filled = t_obs.fillna(t_snd + 0.3)
                t_arr = t_obs_filled + 1.0  # 1 s reporting delay (E25 / Guide Step 9)
                sub_h = df_h_clean[t_arr <= pos_t]
                hops_count = len(sub_h)
            else:
                hops_count = 0
            hops_match_ok = (hops_count == int(row["fw_n_obs"]))
        else:
            hops_count = 0
            hops_match_ok = (int(row["fw_n_obs"]) == 0)

        # 3. Trace to vdf_events.csv
        df_v = pd.read_csv(r_dir / "vdf_events.csv")
        sub_v = df_v[
            (df_v["identity_id"] == ident) &
            (df_v["t_send"] <= t) &
            (df_v["t_send"] >= t - 10.0)
        ]
        if len(sub_v) > 0:
            latest_v = sub_v.sort_values(by="t_send").iloc[-1]
            v_pid = int(latest_v["puzzle_id"])
            v_ta = float(latest_v["Ta"]) if not pd.isna(latest_v["Ta"]) else np.nan
            vdf_match_ok = True
        else:
            v_pid = -1
            v_ta = np.nan
            vdf_match_ok = (int(row["vdf_missing"]) == 1)

        # 4. Trace to attackers.csv
        df_a = pd.read_csv(r_dir / "attackers.csv") if (r_dir / "attackers.csv").exists() else pd.DataFrame()
        if len(df_a) > 0:
            a_match = df_a[df_a["phys_id"].astype(str) == phys]
            if len(a_match) > 0:
                a_row = a_match.iloc[0]
                a_scen = str(a_row["scenario"])
                a_k = int(a_row["k"])
                a_p = float(a_row["p"])
                att_match_ok = (
                    a_scen == str(row["scenario"]) and
                    a_k == int(row["k_v"]) and
                    abs(a_p - float(row["p_drop"])) < 1e-4 and
                    int(a_row["y_sybil"]) == int(row["y_sybil"]) and
                    int(a_row["y_bh"]) == int(row["y_bh"])
                )
            else:
                a_scen = "S0"
                a_k = 1
                a_p = 0.0
                att_match_ok = (str(row["scenario"]) == "S0" and int(row["y_mal"]) == 0)
        else:
            a_scen = "S0"
            a_k = 1
            a_p = 0.0
            att_match_ok = (str(row["scenario"]) == "S0" and int(row["y_mal"]) == 0)

        all_ok = beacon_match_ok and hops_match_ok and vdf_match_ok and att_match_ok

        trace_records.append({
            "sample_num": sample_idx + 1,
            "run_id": r_id,
            "t": t,
            "identity_id": ident,
            "phys_id": phys,
            "seq_num": seq,
            "beacons_line": b_line,
            "beacons_matched": beacon_match_ok,
            "hops_n_obs": hops_count,
            "fw_n_obs": int(row["fw_n_obs"]),
            "hops_matched": hops_match_ok,
            "vdf_puzzle_id": v_pid,
            "vdf_matched": vdf_match_ok,
            "att_scenario": a_scen,
            "row_scenario": str(row["scenario"]),
            "att_k": a_k,
            "row_k_v": int(row["k_v"]),
            "att_p": a_p,
            "row_p_drop": float(row["p_drop"]),
            "att_matched": att_match_ok,
            "all_sources_verified": all_ok,
        })

    df_trace = pd.DataFrame(trace_records)
    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        df_trace.to_csv(output_path, index=False)

    return df_trace

