"""Step 7 Evaluation: Layer-1 Feature Extraction, Suspicion Score and Baseline Generation.

Specification:
- Guide Step 7 & ANTIGRAVITY_PROMPT.md Section 5A.1 & 5A.3
- Equations E18-E24
- Evaluates across 4 verified runs (clean Mix-0, Mix-0, Mix-1, Mix-2)
- Saves data/baseline_seed01.csv for V0 regression baseline
- Generates comprehensive gate verification metrics per User Gate Check Requirements
"""

from collections import deque
import math
from pathlib import Path
import sys
import numpy as np
import pandas as pd
import xml.etree.ElementTree as ET

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config_loader import load_config
from src.layer1_scores import (
    run_layer1_pipeline,
    compute_spatial_score_e18,
    compute_dynamic_weights_e21_e22,
)
from src.vdf_scoring import load_calibration_constants


def check_calibration_send_intervals(run_dir: Path):
    """Compare genuine vehicles' raw inter-beacon send intervals in the 2 s around each calibration with all other intervals."""
    df_tp = pd.read_csv(run_dir / "true_positions.csv")
    df_att = pd.read_csv(run_dir / "attackers.csv")
    df_cal_dt = pd.read_csv(run_dir / "calibration_details.csv")

    hon_pids = set(df_att[df_att["scenario"] == "S0"]["phys_id"])
    hon_tp = df_tp[df_tp["phys_id"].isin(hon_pids)].sort_values(by=["phys_id", "t"]).reset_index(drop=True)

    hon_tp["dt"] = hon_tp.groupby("phys_id")["t"].diff()
    hon_tp = hon_tp.dropna(subset=["dt"]).copy()

    cal_windows = {}
    for _, row in df_cal_dt.iterrows():
        p = str(row["phys_id"])
        cal_windows.setdefault(p, []).append((float(row["t_start"]) - 2.0, float(row["t_end"]) + 2.0))

    in_cal = []
    for _, row in hon_tp.iterrows():
        p = str(row["phys_id"])
        t = float(row["t"])
        c_flag = False
        if p in cal_windows:
            for ts, te in cal_windows[p]:
                if ts <= t <= te:
                    c_flag = True
                    break
        in_cal.append(c_flag)

    hon_tp["around_cal"] = in_cal
    dt_cal = hon_tp[hon_tp["around_cal"]]["dt"]
    dt_other = hon_tp[~hon_tp["around_cal"]]["dt"]
    return dt_cal, dt_other


def check_sybil_offsets(run_dir: Path):
    """Report offset distribution (j=1 vs j>=2) and offset change per beacon for Sybil identities."""
    df_b = pd.read_csv(run_dir / "beacons.csv")
    df_att = pd.read_csv(run_dir / "attackers.csv")
    syb_pids = set(df_att[df_att["scenario"].isin(["S1", "S3"])]["phys_id"])
    first_ids = {row["phys_id"]: str(row["identity_ids"]).split(";")[0] for _, row in df_att.iterrows()}

    df_tp = pd.read_csv(run_dir / "true_positions.csv")
    tp_map = {(row["phys_id"], round(float(row["pos_time"]), 1)): (row["true_x"], row["true_y"]) for _, row in df_tp.iterrows()}

    syb_b = df_b[df_b["phys_id"].isin(syb_pids)].copy()
    syb_b["is_j1"] = [row["identity_id"] == first_ids.get(row["phys_id"]) for _, row in syb_b.iterrows()]

    offsets, off_x, off_y = [], [], []
    for _, row in syb_b.iterrows():
        key = (row["phys_id"], round(float(row["pos_time"]), 1))
        if key in tp_map:
            tx, ty = tp_map[key]
            dx = row["claimed_x"] - tx
            dy = row["claimed_y"] - ty
            offsets.append(math.hypot(dx, dy))
            off_x.append(dx)
            off_y.append(dy)
        else:
            offsets.append(np.nan)
            off_x.append(np.nan)
            off_y.append(np.nan)
    syb_b["offset"] = offsets
    syb_b["off_x"] = off_x
    syb_b["off_y"] = off_y

    j1_offsets = syb_b[syb_b["is_j1"]]["offset"].dropna()
    jge2_offsets = syb_b[~syb_b["is_j1"]]["offset"].dropna()

    j_ge2 = syb_b[~syb_b["is_j1"]].drop_duplicates(subset=["identity_id", "pos_time"]).sort_values(by=["identity_id", "pos_time"]).reset_index(drop=True)
    j_ge2["doff_x"] = j_ge2.groupby("identity_id")["off_x"].diff()
    j_ge2["doff_y"] = j_ge2.groupby("identity_id")["off_y"].diff()
    j_ge2["dpos_t"] = j_ge2.groupby("identity_id")["pos_time"].diff()
    consec = j_ge2[(j_ge2["dpos_t"] >= 0.8) & (j_ge2["dpos_t"] <= 1.2)]
    steps = np.hypot(consec["doff_x"], consec["doff_y"]).dropna()

    return j1_offsets, jge2_offsets, steps


def evaluate_step07():
    print("=" * 75)
    print("       STEP 7 COMPREHENSIVE EVALUATION & GATE VERIFICATION REPORT       ")
    print("=" * 75)

    cfg = load_config()
    constants = load_calibration_constants()

    runs = {
        "clean_m0": ("s01_n150_r00_m0_aS0_p000", "Clean Mix-0 (rho=0, all Class H)"),
        "mix0": ("s01_n150_r20_m0_aMIX_pMIX", "Mix-0 (rho=0.20, all Class H)"),
        "mix1": ("s01_n150_r20_m1_aMIX_pMIX", "Mix-1 (rho=0.20, Balanced fleet)"),
        "mix2": ("s01_n150_r20_m2_aMIX_pMIX", "Mix-2 (rho=0.20, Skewed Slow fleet)"),
    }

    scored_dfs = {}

    # 1. Process all 4 runs under active CAL method (Rule R2)
    for key, (run_id, desc) in runs.items():
        run_dir = PROJECT_ROOT / "logs" / run_id
        if not run_dir.exists():
            print(f"ERROR: Run directory missing: {run_dir}")
            return

        df_beacons = pd.read_csv(run_dir / "beacons.csv")
        df_vdf = pd.read_csv(run_dir / "vdf_events.csv")
        df_prof = pd.read_csv(run_dir / "profiles.csv") if (run_dir / "profiles.csv").exists() else None
        df_att = pd.read_csv(run_dir / "attackers.csv") if (run_dir / "attackers.csv").exists() else None

        if df_att is not None:
            core_map = {"H": 4, "M": 2, "L": 1}
            df_att["c_v"] = df_att["device_class"].map(core_map).fillna(4)
            df_att["kappa"] = np.maximum(1.0, df_att["k"] / df_att["c_v"])

        print(f"Processing Layer-1 for {desc} ({run_id})...")
        df_l1_cal = run_layer1_pipeline(
            df_beacons=df_beacons,
            df_vdf=df_vdf,
            df_profiles=df_prof,
            df_attackers=df_att,
            vdf_method="CAL",
            vdf_rule="Rule_R2",
            calibration_constants=constants,
            cfg=cfg,
        )

        out_csv = run_dir / "layer1_scores.csv"
        df_l1_cal.to_csv(out_csv, index=False)
        scored_dfs[key] = df_l1_cal

    # 2. V0 Regression Baseline: Process Mix-0 under FIX method
    mix0_run_id = runs["mix0"][0]
    mix0_dir = PROJECT_ROOT / "logs" / mix0_run_id
    df_beacons_m0 = pd.read_csv(mix0_dir / "beacons.csv")
    df_vdf_m0 = pd.read_csv(mix0_dir / "vdf_events.csv")
    df_prof_m0 = pd.read_csv(mix0_dir / "profiles.csv")
    df_att_m0 = pd.read_csv(mix0_dir / "attackers.csv")
    core_map = {"H": 4, "M": 2, "L": 1}
    df_att_m0["c_v"] = df_att_m0["device_class"].map(core_map).fillna(4)
    df_att_m0["kappa"] = np.maximum(1.0, df_att_m0["k"] / df_att_m0["c_v"])

    print(f"\nGenerating V0 Baseline (FIX method on Mix-0)...")
    df_l1_fix_m0 = run_layer1_pipeline(
        df_beacons=df_beacons_m0,
        df_vdf=df_vdf_m0,
        df_profiles=df_prof_m0,
        df_attackers=df_att_m0,
        vdf_method="FIX",
        vdf_rule="Rule_R2",
        calibration_constants=constants,
        cfg=cfg,
    )
    baseline_path = PROJECT_ROOT / "data" / "baseline_seed01.csv"
    df_l1_fix_m0.to_csv(baseline_path, index=False)
    print(f"Saved V0 regression baseline: {baseline_path} ({len(df_l1_fix_m0)} rows)")

    # 3. Process Mix-2 under FIX method
    mix2_run_id = runs["mix2"][0]
    mix2_dir = PROJECT_ROOT / "logs" / mix2_run_id
    df_beacons_m2 = pd.read_csv(mix2_dir / "beacons.csv")
    df_vdf_m2 = pd.read_csv(mix2_dir / "vdf_events.csv")
    df_prof_m2 = pd.read_csv(mix2_dir / "profiles.csv")
    df_att_m2 = pd.read_csv(mix2_dir / "attackers.csv")
    df_att_m2["c_v"] = df_att_m2["device_class"].map(core_map).fillna(4)
    df_att_m2["kappa"] = np.maximum(1.0, df_att_m2["k"] / df_att_m2["c_v"])

    print(f"Processing Mix-2 under FIX method for C1 suspicion score comparison...")
    df_l1_fix_m2 = run_layer1_pipeline(
        df_beacons=df_beacons_m2,
        df_vdf=df_vdf_m2,
        df_profiles=df_prof_m2,
        df_attackers=df_att_m2,
        vdf_method="FIX",
        vdf_rule="Rule_R2",
        calibration_constants=constants,
        cfg=cfg,
    )

    # =========================================================================
    # Part A Verification: Sybil Spatial Offset & Offset Change per Beacon
    # =========================================================================
    print("\n" + "=" * 75)
    print("PART A: REALISTIC SYBIL BEHAVIOUR (OFFSETS, STEPS & SPEED NOISE)")
    print("=" * 75)
    for mix_key, mix_name in [("mix1", "Mix-1"), ("mix2", "Mix-2")]:
        rdir = PROJECT_ROOT / "logs" / runs[mix_key][0]
        j1_off, jge2_off, steps = check_sybil_offsets(rdir)
        print(f"\n{mix_name} Sybil Offset Analysis:")
        print(f"  Identity j = 1 (True position): n={len(j1_off)}, Mean={j1_off.mean():.4f} m, Median={j1_off.median():.4f} m, Max={j1_off.max():.4f} m")
        print(f"  Identity j >= 2 (30m circle):  n={len(jge2_off)}, Mean={jge2_off.mean():.4f} m, Median={jge2_off.median():.4f} m, Max={jge2_off.max():.4f} m")
        print(f"  Offset Change per Beacon (j >= 2): n={len(steps)}, Mean={steps.mean():.4f} m, Median={steps.median():.4f} m, Std={steps.std():.4f} m, Max={steps.max():.4f} m")

        # Sybil j >= 2 speed noise on true_speed > 4 m/s
        fcd_xml = rdir / "fcd_output.xml"
        df_att_cur = pd.read_csv(rdir / "attackers.csv", dtype={"phys_id": str})
        syb_cur = df_att_cur[df_att_cur["scenario"].isin(["S1", "S3"])]
        sybil_jge2_ids = set()
        for ids in syb_cur["identity_ids"]:
            for x in str(ids).split(";")[1:]:
                sybil_jge2_ids.add(x)

        tree_lookup = {}
        if fcd_xml.exists():
            tree = ET.parse(fcd_xml)
            for step in tree.getroot().findall("timestep"):
                t_val = round(float(step.get("time")), 1)
                for v in step.findall("vehicle"):
                    tree_lookup[(t_val, str(v.get("id")).strip())] = float(v.get("speed"))
        else:
            tp_csv = rdir / "true_positions.csv"
            if tp_csv.exists():
                df_tp = pd.read_csv(tp_csv, dtype={"phys_id": str})
                for _, r in df_tp.iterrows():
                    tree_lookup[(round(float(r["pos_time"]), 1), str(r["phys_id"]).strip())] = float(r["true_speed"])

        df_b_cur = scored_dfs[mix_key]
        df_jge2_b = df_b_cur[df_b_cur["identity_id"].isin(sybil_jge2_ids)]
        s_diffs = []
        for _, row in df_jge2_b.iterrows():
            vid = str(row["phys_id"]).strip()
            t_sample = float(row["pos_time"])
            key = (round(t_sample - 0.1, 1), vid)
            if key not in tree_lookup:
                key = (round(t_sample, 1), vid)
            if key in tree_lookup:
                fspeed = tree_lookup[key]
                if fspeed > 4.0:
                    s_diffs.append(float(row["claimed_speed"]) - fspeed)

        print(f"  Sybil j >= 2 Speed Noise (true_speed > 4 m/s): n={len(s_diffs)}, Mean={np.mean(s_diffs):.4f} m/s, Std={np.std(s_diffs):.4f} m/s (Target ~2.0 m/s)")
        print(f"  Sybil j >= 2 Spatial Score: p50={df_jge2_b['spatial_score'].median():.4f}, p95={df_jge2_b['spatial_score'].quantile(0.95):.4f}, Mean={df_jge2_b['spatial_score'].mean():.4f}")

    # =========================================================================
    # Check 1: Validity ([0, 1] Bounds & No NaNs; T_ss in [0.20, 0.80])
    # =========================================================================
    print("\n" + "=" * 75)
    print("CHECK 1: SCORE VALIDITY & BOUNDS")
    print("=" * 75)
    score_cols = ["spatial_score", "temporal_score", "history_score", "vdf_score", "ss"]
    all_valid = True
    for key, df in scored_dfs.items():
        for col in score_cols:
            cmin, cmax = df[col].min(), df[col].max()
            nan_cnt = df[col].isna().sum()
            if cmin < -1e-6 or cmax > 1.0 + 1e-6 or nan_cnt > 0:
                print(f"  FAIL on {key} {col}: min={cmin}, max={cmax}, NaNs={nan_cnt}")
                all_valid = False

        tss_min, tss_max = df["t_ss"].min(), df["t_ss"].max()
        tss_nan = df["t_ss"].isna().sum()
        if tss_min < 0.20 - 1e-6 or tss_max > 0.80 + 1e-6 or tss_nan > 0:
            print(f"  FAIL on {key} t_ss: min={tss_min}, max={tss_max}, NaNs={tss_nan}")
            all_valid = False

    print(f"Check 1 Status: {'PASS' if all_valid else 'FAIL'} (All scores strictly in [0, 1], 0 NaNs; T_ss in [0.20, 0.80])")

    # =========================================================================
    # Check 2: Mix-0 FIX vs CAL Output Comparison (Target: Mean < 0.05)
    # =========================================================================
    print("\n" + "=" * 75)
    print("CHECK 2: MIX-0 FIX VS CAL OUTPUT COMPARISON")
    print("=" * 75)
    df_cal_m0 = scored_dfs["mix0"]
    ss_diff = (df_cal_m0["ss"] - df_l1_fix_m0["ss"]).abs()
    mean_diff = ss_diff.mean()
    med_diff = ss_diff.median()
    p95_diff = ss_diff.quantile(0.95)
    print(f"Mean |SS_CAL - SS_FIX| on Mix-0:   {mean_diff:.4f}  (Target: < 0.05)")
    print(f"Median |SS_CAL - SS_FIX| on Mix-0: {med_diff:.4f}")
    print(f"95th percentile |diff|:            {p95_diff:.4f}")
    check2_pass = mean_diff < 0.05
    print(f"Check 2 Status: {'PASS' if check2_pass else 'FAIL'}")

    # =========================================================================
    # Check 3: Distribution (p50 and p95) of Four Scores and SS on Mix-1
    # =========================================================================
    print("\n" + "=" * 75)
    print("CHECK 3: SCORE DISTRIBUTIONS (P50 & P95) ON MIX-1")
    print("=" * 75)
    df_m1 = scored_dfs["mix1"]

    # Separate Sybil j=1 and j>=2
    df_att_m1 = pd.read_csv(PROJECT_ROOT / "logs" / runs["mix1"][0] / "attackers.csv", dtype={"phys_id": str})
    syb_m1 = df_att_m1[df_att_m1["scenario"].isin(["S1", "S3"])]
    sybil_j1_ids = set(syb_m1["identity_ids"].apply(lambda s: s.split(";")[0]))
    sybil_jge2_ids = set()
    for ids in syb_m1["identity_ids"]:
        for x in str(ids).split(";")[1:]:
            sybil_jge2_ids.add(x)

    groups = [
        ("Genuine", df_m1["y_mal"] == 0),
        ("Sybil (All Pooled)", df_m1["y_sybil"] == 1),
        ("Sybil (j = 1 True Pos)", df_m1["identity_id"].isin(sybil_j1_ids)),
        ("Sybil (j >= 2 Walk)", df_m1["identity_id"].isin(sybil_jge2_ids)),
        ("S2 (Black-Hole only)", df_m1["scenario"] == "S2"),
    ]
    for g_name, mask in groups:
        sub = df_m1[mask]
        print(f"\nGroup: {g_name} (n={len(sub)} beacons, {sub['identity_id'].nunique()} identities):")
        for col in ["vdf_score", "spatial_score", "temporal_score", "history_score", "ss"]:
            p50 = sub[col].quantile(0.50)
            p95 = sub[col].quantile(0.95)
            print(f"  {col:15s}: median (p50) = {p50:.4f}, 95th percentile (p95) = {p95:.4f}")

    # =========================================================================
    # Check 4: Mix-2 Genuine Beacon Flag Rate by Device Class (Target: CAL <= 5%)
    # =========================================================================
    print("\n" + "=" * 75)
    print("CHECK 4: MIX-2 GENUINE BEACON FLAG RATE BY DEVICE CLASS")
    print("=" * 75)
    df_cal_m2 = scored_dfs["mix2"]

    print(f"{'Class':5s} | {'Count':6s} | {'FIX (%)':8s} | {'CAL (%)':8s} | {'Fairness Gap Delta':18s} | {'Status':8s}")
    print("-" * 65)
    check4_pass = True
    cal_rates = {}
    fix_rates = {}
    for c in ["H", "M", "L"]:
        sub_fix = df_l1_fix_m2[(df_l1_fix_m2["y_mal"] == 0) & (df_l1_fix_m2["device_class"] == c)]
        sub_cal = df_cal_m2[(df_cal_m2["y_mal"] == 0) & (df_cal_m2["device_class"] == c)]
        r_fix = (sub_fix["flag_ss"] == 1).mean() * 100.0
        r_cal = (sub_cal["flag_ss"] == 1).mean() * 100.0
        fix_rates[c] = r_fix
        cal_rates[c] = r_cal
        delta = r_cal - r_fix
        c_status = "PASS" if r_cal <= 5.0 else "FAIL"
        if r_cal > 5.0:
            check4_pass = False
        print(f"  {c:3s} | {len(sub_cal):6d} | {r_fix:7.2f}% | {r_cal:7.2f}% | {delta:+17.2f}% | {c_status:8s}")

    h_gap = cal_rates["H"] - fix_rates["H"]
    print(f"\nCAL Class H vs FIX Class H difference: {h_gap:+.2f} points (Target: <= 2.0 points)")
    if h_gap > 2.0:
        check4_pass = False
    print(f"Check 4 Status: {'PASS' if check4_pass else 'FAIL'}")

    # =========================================================================
    # Check 5: Share of Genuine Identities with >10% Beacons Flagged
    # =========================================================================
    print("\n" + "=" * 75)
    print("CHECK 5: SHARE OF GENUINE IDENTITIES WITH >10% BEACONS FLAGGED (MIX-2)")
    print("=" * 75)
    print(f"{'Class':5s} | {'Identities':10s} | {'FIX (>10% flagged)':20s} | {'CAL (>10% flagged)':20s}")
    print("-" * 65)
    for c in ["H", "M", "L"]:
        sub_fix = df_l1_fix_m2[(df_l1_fix_m2["y_mal"] == 0) & (df_l1_fix_m2["device_class"] == c)]
        sub_cal = df_cal_m2[(df_cal_m2["y_mal"] == 0) & (df_cal_m2["device_class"] == c)]

        id_rates_fix = sub_fix.groupby("identity_id")["flag_ss"].mean()
        share_fix = (id_rates_fix > 0.10).mean() * 100.0

        id_rates_cal = sub_cal.groupby("identity_id")["flag_ss"].mean()
        share_cal = (id_rates_cal > 0.10).mean() * 100.0

        print(f"  {c:3s} | {sub_cal['identity_id'].nunique():10d} | {share_fix:19.2f}% | {share_cal:19.2f}%")

    # =========================================================================
    # Check 6: Sybil Identities by kappa and Index (j = 1 vs j >= 2)
    # =========================================================================
    print("\n" + "=" * 75)
    print("CHECK 6: SYBIL DETECTION BY KAPPA AND IDENTITY INDEX (J=1 VS J>=2)")
    print("=" * 75)
    first_ids_m1 = {row["phys_id"]: str(row["identity_ids"]).split(";")[0] for _, row in df_att.iterrows()}
    first_ids_m2 = {row["phys_id"]: str(row["identity_ids"]).split(";")[0] for _, row in df_att_m2.iterrows()}

    for mix_name, df, fids in [("Mix-1", df_m1, first_ids_m1), ("Mix-2", df_cal_m2, first_ids_m2)]:
        df = df.copy()
        df["is_j1"] = [row["identity_id"] == fids.get(row.get("phys_id")) for _, row in df.iterrows()]
        syb = df[df["y_sybil"] == 1]

        print(f"\n{mix_name} Sybil Identities:")
        for k_label, k_mask in [("kappa >= 1.5", syb["kappa"] >= 1.5), ("kappa == 1.0", syb["kappa"] == 1.0)]:
            for j_label, j_mask in [("j = 1 (true pos)", syb["is_j1"]), ("j >= 2 (offset)", ~syb["is_j1"])]:
                sub = syb[k_mask & j_mask]
                if len(sub) == 0:
                    continue
                flag_rate = (sub["flag_ss"] == 1).mean() * 100.0
                med_ss = sub["ss"].median()
                med_temp = sub["temporal_score"].median()
                p95_temp = sub["temporal_score"].quantile(0.95)
                print(f"  {k_label:13s} | {j_label:18s} (n={len(sub):5d}): Flag Rate = {flag_rate:6.2f}%, Median SS = {med_ss:.4f}, Temporal (p50/p95) = {med_temp:.4f}/{p95_temp:.4f}")

    # =========================================================================
    # Check 7: S2 Black-Hole Only Flag Rate
    # =========================================================================
    print("\n" + "=" * 75)
    print("CHECK 7: S2 (BLACK-HOLE ONLY) BEACON FLAG RATE")
    print("=" * 75)
    for mix_name, df in [("Mix-1", df_m1), ("Mix-2", df_cal_m2)]:
        s2_sub = df[df["scenario"] == "S2"]
        gen_sub = df[df["y_mal"] == 0]
        s2_rate = (s2_sub["flag_ss"] == 1).mean() * 100.0
        gen_rate = (gen_sub["flag_ss"] == 1).mean() * 100.0
        print(f"{mix_name}: S2 Flag Rate = {s2_rate:.2f}% (n={len(s2_sub)}) vs Genuine Flag Rate = {gen_rate:.2f}% (n={len(gen_sub)})")

    # =========================================================================
    # Check 8: Dynamic Category Weights w_g Over Time (Mix-1)
    # =========================================================================
    print("\n" + "=" * 75)
    print("CHECK 8: DYNAMIC CATEGORY WEIGHTS OVER TIME (MIX-1, TAU = 0.25)")
    print("=" * 75)
    sample_times = [60, 120, 180, 240, 300, 360, 420, 480, 540]
    print(f"{'Time (s)':8s} | {'w_VDF':7s} | {'w_Spatial':9s} | {'w_Temporal':10s} | {'w_History':9s}")
    print("-" * 55)
    for st in sample_times:
        window = df_m1[(df_m1["t"] >= st - 2.0) & (df_m1["t"] <= st + 2.0)]
        if len(window) > 0:
            wv = window["w_vdf"].mean()
            ws = window["w_spatial"].mean()
            wt = window["w_temporal"].mean()
            wh = window["w_history"].mean()
            print(f"  {st:6d} | {wv:7.4f} | {ws:9.4f} | {wt:10.4f} | {wh:9.4f}")

    # =========================================================================
    # Check 9: Raw Send Intervals Around Calibration
    # =========================================================================
    print("\n" + "=" * 75)
    print("CHECK 9: GENUINE RAW INTER-BEACON SEND INTERVALS AROUND CALIBRATION")
    print("=" * 75)
    rdir_m1 = PROJECT_ROOT / "logs" / runs["mix1"][0]
    dt_cal, dt_other = check_calibration_send_intervals(rdir_m1)
    print(f"Inter-Beacon Send Intervals in 2s Around Calibration (n={len(dt_cal)}):")
    print(f"  Median = {dt_cal.median():.6f} s, Mean = {dt_cal.mean():.6f} s, Std = {dt_cal.std():.6f} s, Min = {dt_cal.min():.6f} s, Max = {dt_cal.max():.6f} s")
    print(f"Inter-Beacon Send Intervals Outside Calibration (n={len(dt_other)}):")
    print(f"  Median = {dt_other.median():.6f} s, Mean = {dt_other.mean():.6f} s, Std = {dt_other.std():.6f} s, Min = {dt_other.min():.6f} s, Max = {dt_other.max():.6f} s")
    check9_pass = abs(dt_cal.median() - 1.0) < 0.01 and abs(dt_other.median() - 1.0) < 0.01
    print(f"Check 9 Status: {'PASS' if check9_pass else 'FAIL'} (Both exactly at 1.0s; no send deferral)")

    # =========================================================================
    # Check 10: Sensitivity Analysis on Softmax Temperature tau
    # =========================================================================
    print("\n" + "=" * 75)
    print("CHECK 10: SENSITIVITY CHECK FOR TEMPERATURE TAU (0.1, 0.25, 1.0)")
    print("=" * 75)
    for tau_val in [0.1, 0.25, 1.0]:
        cfg_copy = dict(cfg)
        cfg_copy["layer1"] = dict(cfg.get("layer1", {}))
        cfg_copy["layer1"]["weight_tau"] = tau_val
        df_tau = run_layer1_pipeline(
            df_beacons=df_beacons_m2,
            df_vdf=df_vdf_m2,
            df_profiles=df_prof_m2,
            df_attackers=df_att_m2,
            vdf_method="CAL",
            vdf_rule="Rule_R2",
            calibration_constants=constants,
            cfg=cfg_copy,
        )
        hon_sub = df_tau[df_tau["y_mal"] == 0]
        syb_sub = df_tau[df_tau["y_sybil"] == 1]
        print(f"tau = {tau_val:4.2f}:")
        print(f"  Mean Weights: w_VDF={df_tau['w_vdf'].mean():.4f}, w_Spatial={df_tau['w_spatial'].mean():.4f}, w_Temporal={df_tau['w_temporal'].mean():.4f}, w_History={df_tau['w_history'].mean():.4f}")
        print(f"  Genuine: Median SS = {hon_sub['ss'].median():.4f}, Flag Rate = {(hon_sub['flag_ss'] == 1).mean() * 100:.2f}%")
        print(f"  Sybil:   Median SS = {syb_sub['ss'].median():.4f}, Flag Rate = {(syb_sub['flag_ss'] == 1).mean() * 100:.2f}%")

    # =========================================================================
    # Check 11: VDF Persistence Analysis (n = 1, 3, 5)
    # =========================================================================
    print("\n" + "=" * 75)
    print("CHECK 11: VDF PERSISTENCE ANALYSIS (n = 1, 3, 5)")
    print("=" * 75)
    for n_val in [1, 3, 5]:
        print(f"\n--- Persistence Window n = {n_val} ---")
        cfg_n = dict(cfg)
        cfg_n["layer1"] = dict(cfg.get("layer1", {}))
        cfg_n["layer1"]["vdf_persistence_n"] = n_val

        # Mix-0 FIX vs CAL
        l1_cal_m0_n = run_layer1_pipeline(
            df_beacons=df_beacons_m0, df_vdf=df_vdf_m0, df_profiles=df_prof_m0, df_attackers=df_att_m0,
            vdf_method="CAL", vdf_rule="Rule_R2", calibration_constants=constants, cfg=cfg_n,
        )
        l1_fix_m0_n = run_layer1_pipeline(
            df_beacons=df_beacons_m0, df_vdf=df_vdf_m0, df_profiles=df_prof_m0, df_attackers=df_att_m0,
            vdf_method="FIX", vdf_rule="Rule_R2", calibration_constants=constants, cfg=cfg_n,
        )
        diff_n = np.abs(l1_cal_m0_n["ss"] - l1_fix_m0_n["ss"])
        mean_diff_n = diff_n.mean()
        pass_diff = mean_diff_n < 0.05
        print(f"Mix-0 FIX vs CAL |ss diff|: Mean = {mean_diff_n:.4f}, Median = {diff_n.median():.4f}, p95 = {diff_n.quantile(0.95):.4f} (Target < 0.05) -> {'PASS' if pass_diff else 'FAIL'}")

        # Mix-2 Genuine Flag Rate by Class
        l1_cal_m2_n = run_layer1_pipeline(
            df_beacons=df_beacons_m2, df_vdf=df_vdf_m2, df_profiles=df_prof_m2, df_attackers=df_att_m2,
            vdf_method="CAL", vdf_rule="Rule_R2", calibration_constants=constants, cfg=cfg_n,
        )
        l1_fix_m2_n = run_layer1_pipeline(
            df_beacons=df_beacons_m2, df_vdf=df_vdf_m2, df_profiles=df_prof_m2, df_attackers=df_att_m2,
            vdf_method="FIX", vdf_rule="Rule_R2", calibration_constants=constants, cfg=cfg_n,
        )
        cal_rates_n = {}
        fix_rates_n = {}
        all_cal_pass = True
        for c in ["H", "M", "L"]:
            s_fix = l1_fix_m2_n[(l1_fix_m2_n["y_mal"] == 0) & (l1_fix_m2_n["device_class"] == c)]
            s_cal = l1_cal_m2_n[(l1_cal_m2_n["y_mal"] == 0) & (l1_cal_m2_n["device_class"] == c)]
            rf = (s_fix["flag_ss"] == 1).mean() * 100.0
            rc = (s_cal["flag_ss"] == 1).mean() * 100.0
            cal_rates_n[c] = rc
            fix_rates_n[c] = rf
            if rc > 5.0:
                all_cal_pass = False
            print(f"  Mix-2 Class {c}: FIX = {rf:.2f}%, CAL = {rc:.2f}%, Gap = {rc - rf:+.2f}%")

        h_gap_n = cal_rates_n["H"] - fix_rates_n["H"]
        pass_h_gap = h_gap_n <= 2.0
        print(f"  CAL Class H vs FIX Class H gap: {h_gap_n:+.2f} points (Target <= 2.0) -> {'PASS' if pass_h_gap else 'FAIL'}")
        print(f"  All CAL <= 5%: {'PASS' if all_cal_pass else 'FAIL'}")

        # Mix-1 & Mix-2 Sybil kappa >= 1.5 detection & delay
        for mix_k, mix_n in [("mix1", "Mix-1"), ("mix2", "Mix-2")]:
            if mix_k == "mix2":
                df_eval = l1_cal_m2_n
            else:
                df_eval = run_layer1_pipeline(
                    df_beacons=pd.read_csv(PROJECT_ROOT / "logs" / runs["mix1"][0] / "beacons.csv"),
                    df_vdf=pd.read_csv(PROJECT_ROOT / "logs" / runs["mix1"][0] / "vdf_events.csv"),
                    df_profiles=pd.read_csv(PROJECT_ROOT / "logs" / runs["mix1"][0] / "profiles.csv"),
                    df_attackers=pd.read_csv(PROJECT_ROOT / "logs" / runs["mix1"][0] / "attackers.csv"),
                    vdf_method="CAL", vdf_rule="Rule_R2", calibration_constants=constants, cfg=cfg_n,
                )
            syb_k15 = df_eval[(df_eval["y_sybil"] == 1) & (df_eval["kappa"] >= 1.5)]
            f_rate = (syb_k15["flag_ss"] == 1).mean() * 100.0
            delays = []
            for ident, grp in syb_k15.groupby("identity_id"):
                t_first_b = grp["t"].min()
                fl = grp[grp["flag_ss"] == 1]
                if len(fl) > 0:
                    delays.append(fl["t"].min() - t_first_b)

            med_d = float(np.median(delays)) if len(delays) > 0 else np.nan
            p95_d = float(np.percentile(delays, 95)) if len(delays) > 0 else np.nan
            print(f"  {mix_n} Sybil kappa >= 1.5: Flag Rate = {f_rate:.2f}%, Delay p50 = {med_d:.2f} s, Delay p95 = {p95_d:.2f} s")

        # T_ss distribution on Mix-1
        df_m1_n = run_layer1_pipeline(
            df_beacons=pd.read_csv(PROJECT_ROOT / "logs" / runs["mix1"][0] / "beacons.csv"),
            df_vdf=pd.read_csv(PROJECT_ROOT / "logs" / runs["mix1"][0] / "vdf_events.csv"),
            df_profiles=pd.read_csv(PROJECT_ROOT / "logs" / runs["mix1"][0] / "profiles.csv"),
            df_attackers=pd.read_csv(PROJECT_ROOT / "logs" / runs["mix1"][0] / "attackers.csv"),
            vdf_method="CAL", vdf_rule="Rule_R2", calibration_constants=constants, cfg=cfg_n,
        )
        share_floor = (df_m1_n["t_ss"] <= 0.200001).mean() * 100.0
        print(f"  Mix-1 T_ss floor (0.20) share: {share_floor:.2f}% (p50={df_m1_n['t_ss'].median():.4f}, p95={df_m1_n['t_ss'].quantile(0.95):.4f})")

    print("\n" + "=" * 75)
    print("                      STEP 7 EVALUATION COMPLETE                       ")
    print("=" * 75)


if __name__ == "__main__":
    evaluate_step07()
