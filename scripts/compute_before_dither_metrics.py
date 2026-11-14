import json
from pathlib import Path
import sys
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

def compute_before_metrics():
    log_dir = PROJECT_ROOT / "logs" / "s01_n150_r20_m0_aMIX_pMIX"
    vdf_file = log_dir / "vdf_events.csv"
    att_file = log_dir / "attackers.csv"
    prof_file = log_dir / "profiles.csv"
    
    df_vdf = pd.read_csv(vdf_file)
    df_att = pd.read_csv(att_file)
    
    # Genuine identities: y_mal == 0 in attackers.csv
    gen_ids = set()
    for _, row in df_att[df_att["y_mal"] == 0].iterrows():
        raw_ids = str(row["identity_ids"])
        for i_id in raw_ids.split(";"):
            i_clean = i_id.strip()
            if i_clean:
                gen_ids.add(i_clean)
    
    valid = df_vdf[
        (df_vdf["valid"] == 1) &
        (df_vdf["no_response"] == 0) &
        (df_vdf["in_range"] == 1) &
        (df_vdf["busy_calibrating"] == 0)
    ].copy()
    
    spreads = []
    med_r_list = []
    round_counts = []
    round_data = []
    
    for (rsu, pid), g in valid.groupby(["rsu_id", "puzzle_id"]):
        spread = float(g["t_recv"].max() - g["t_recv"].min())
        med_r = float(g["R"].median())
        cnt = len(g)
        spreads.append(spread)
        med_r_list.append(med_r)
        round_counts.append(cnt)
        round_data.append({
            "rsu_id": int(rsu),
            "puzzle_id": int(pid),
            "count": cnt,
            "spread_s": spread,
            "median_R_s": med_r,
        })
    
    # Calculate D under FIX and CAL
    from src.vdf_scoring import score_vdf_dataset, load_calibration_constants
    consts = load_calibration_constants()
    df_prof = pd.read_csv(prof_file) if prof_file.exists() else None
    
    scored = score_vdf_dataset(
        df_vdf,
        df_profiles=df_prof,
        t_ref=consts["t_ref"],
        r_ref=consts["r_ref"],
        sigma_fleet=consts["sigma_fleet"],
        rule="Rule_R2",
        round_correction=False,
    )
    
    # Merge with round count
    round_count_map = { (r["rsu_id"], r["puzzle_id"]): r["count"] for r in round_data }
    
    scored_gen = scored[
        (scored["identity_id"].isin(gen_ids)) &
        (scored["valid"] == 1) &
        (scored["no_response"] == 0) &
        (scored["in_range"] == 1) &
        (scored["busy_calibrating"] == 0)
    ].copy()
    
    scored_gen["round_count"] = scored_gen.apply(
        lambda row: round_count_map.get((row["rsu_id"], row["puzzle_id"]), 0),
        axis=1
    )
    
    corr_fix = float(scored_gen["round_count"].corr(scored_gen["vdf_D_FIX"]))
    corr_cal = float(scored_gen["round_count"].corr(scored_gen["vdf_D_CAL"]))
    
    res = {
        "run_id": "s01_n150_r20_m0_aMIX_pMIX",
        "state": "before_dithering",
        "n_rounds": len(spreads),
        "total_valid_answers": len(valid),
        "spread_finish_times": {
            "p50_s": float(np.percentile(spreads, 50)),
            "mean_s": float(np.mean(spreads)),
            "min_s": float(np.min(spreads)),
            "max_s": float(np.max(spreads)),
        },
        "round_median_R": {
            "p50_ms": float(np.percentile(med_r_list, 50) * 1000),
            "mean_ms": float(np.mean(med_r_list) * 1000),
            "max_ms": float(np.max(med_r_list) * 1000),
        },
        "overall_R": {
            "p50_ms": float(valid["R"].median() * 1000),
            "p90_ms": float(valid["R"].quantile(0.90) * 1000),
            "p99_ms": float(valid["R"].quantile(0.99) * 1000),
            "max_ms": float(valid["R"].max() * 1000),
        },
        "corr_count_D_FIX": corr_fix,
        "corr_count_D_CAL": corr_cal,
    }
    
    out_name = sys.argv[1] if len(sys.argv) > 1 else "step07_mix0_before_dither.json"
    if len(sys.argv) > 2:
        res["state"] = sys.argv[2]
    out_path = PROJECT_ROOT / "results" / out_name
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2)
    print(f"Saved before-dithering metrics to {out_path}")
    print(json.dumps(res, indent=2))

if __name__ == "__main__":
    compute_before_metrics()
