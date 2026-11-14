"""Step 7 follow-up F7.4c: evaluate difficulty dithering (D7.7) and, as an offline variant,
the CAL network-noise tolerance term (D7.8, cal_net_noise).

Reads the four seed-1, N=150 runs (clean Mix-0, Mix-0, Mix-1, Mix-2), which must have been
produced with dither_enabled = true. Compares against the pre-dithering reference saved in
results/step07_f74b_recheck.json (mode hist_indep_FALSE).

Writes results/step07_f74c_recheck.json and results/step07_f74c_recheck.csv.
All numbers in the gate report must come from these files.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config_loader import load_config
from src.vdf_scoring import load_calibration_constants, score_vdf_dataset, METHODS
from src.layer1_scores import run_layer1_pipeline

RUNS = {
    "mix0": "s01_n150_r20_m0_aMIX_pMIX",
    "mix1": "s01_n150_r20_m1_aMIX_pMIX",
    "mix2": "s01_n150_r20_m2_aMIX_pMIX",
}
CORE_MAP = {"H": 4, "M": 2, "L": 1}


def load_run(rname):
    rdir = PROJECT_ROOT / "logs" / rname
    b = pd.read_csv(rdir / "beacons.csv", dtype={"phys_id": str})
    v = pd.read_csv(rdir / "vdf_events.csv", dtype={"phys_id": str})
    p = pd.read_csv(rdir / "profiles.csv", dtype={"phys_id": str})
    a = pd.read_csv(rdir / "attackers.csv", dtype={"phys_id": str})
    a["c_v"] = a["device_class"].map(CORE_MAP).fillna(4)
    a["kappa"] = np.maximum(1.0, a["k"] / a["c_v"])
    return {"beacons": b, "vdf": v, "profiles": p, "attackers": a}


def pct(mask_series):
    return float(mask_series.mean() * 100.0) if len(mask_series) else float("nan")


def run_integrity(data, rname):
    v = data["vdf"]
    rounds = v.groupby(["rsu_id", "puzzle_id"])["T"].nunique()
    return {
        "run_id": rname,
        "vdf_rows": int(len(v)),
        "beacon_rows": int(len(data["beacons"])),
        "max_t_send_s": float(v["t_send"].max()),
        "rounds": int(len(rounds)),
        "rounds_with_dithered_T": int((rounds > 1).sum()),
    }


def step5_calibration(data):
    p = data["profiles"]
    if "profile_ok" in p.columns:
        p = p[p["profile_ok"] == 1]
    out = {}
    for c in ["H", "M", "L"]:
        e = p[p["device_class"] == c]["err_v"].astype(float)
        out[c] = {"n": int(len(e)),
                  "median_abs_err_pct": float(e.abs().median() * 100.0) if len(e) else None,
                  "mean_err_pct": float(e.mean() * 100.0) if len(e) else None}
    present = [c for c in ["H", "M", "L"] if out[c]["n"] > 0]  # Mix-0 has class H only
    out["pass"] = all(out[c]["median_abs_err_pct"] <= 20.0 and abs(out[c]["mean_err_pct"]) <= 5.0 for c in present)
    return out


def no_response_by_distance(data):
    v = data["vdf"]
    a = data["attackers"]
    mal = a.set_index("phys_id")["y_mal"].to_dict()
    g = v[(v["phys_id"].map(lambda x: mal.get(str(x), 0)) == 0) & (v["in_range"] == 1) & (v["busy_calibrating"] == 0)].copy()
    g = g[g["dist_to_rsu"].notna()]
    bins = [(0, 100), (100, 200), (200, 300)]
    out = {}
    for lo, hi in bins:
        s = g[(g["dist_to_rsu"] >= lo) & (g["dist_to_rsu"] < hi)]
        out[f"{lo}-{hi}m"] = {"n": int(len(s)), "no_response_pct": pct(s["no_response"] == 1)}
    return out


def vdf_level(data, constants, cal_net_noise):
    kw = {k: constants[k] for k in ["t_ref", "r_ref", "sigma_fleet"]}
    sv = score_vdf_dataset(data["vdf"], df_profiles=data["profiles"], rule="Rule_R2", round_correction=False,
                           cal_net_noise=cal_net_noise, sigma_net_rel=float(constants.get("sigma_net_rel", 0.0)), **kw)
    a = data["attackers"]
    mal = a.set_index("phys_id")["y_mal"].to_dict()
    syb = a.set_index("phys_id")["y_sybil"].to_dict()
    sv["is_attacker"] = [mal.get(str(p), 0) for p in sv["phys_id"]]
    sv["is_sybil"] = [syb.get(str(p), 0) for p in sv["phys_id"]]
    aucs, honest_gt05 = {}, {}
    for m in METHODS:
        ok = (sv[f"vdf_missing_{m}"] == 0) & ((sv["is_attacker"] == 0) | (sv["is_sybil"] == 1))
        sub = sv[ok]
        aucs[m] = round(float(roc_auc_score(sub["is_sybil"], sub[f"vdf_score_{m}"])), 4) if sub["is_sybil"].nunique() == 2 else None
        gen = sv[(sv["is_attacker"] == 0) & (sv[f"vdf_missing_{m}"] == 0)]
        honest_gt05[m] = {c: pct(gen[gen["device_class"] == c][f"vdf_score_{m}"] > 0.5) for c in ["H", "M", "L"]}
    return aucs, honest_gt05


def layer1_metrics(loaded, constants, cfg, cal_net_noise):
    cfg_eval = dict(cfg)
    cfg_eval["vdf"] = dict(cfg.get("vdf", {}))
    cfg_eval["vdf"]["round_correction"] = False
    cfg_eval["vdf"]["cal_net_noise"] = cal_net_noise
    cfg_eval["layer1"] = dict(cfg.get("layer1", {}))
    cfg_eval["layer1"]["history_independent_only"] = False

    def l1(key, method):
        d = loaded[key]
        return run_layer1_pipeline(d["beacons"], d["vdf"], d["profiles"], d["attackers"], vdf_method=method,
                                   vdf_rule="Rule_R2", calibration_constants=constants, cfg=cfg_eval)

    res = {}
    m0c, m0f = l1("mix0", "CAL"), l1("mix0", "FIX")
    gc, gf = m0c[m0c["y_mal"] == 0], m0f[m0f["y_mal"] == 0]
    res["mix0"] = {"FIX_rate_pct": pct(gf["flag_ss"] == 1), "CAL_rate_pct": pct(gc["flag_ss"] == 1),
                   "mean_abs_ss_diff_genuine": float(np.abs(gc["ss"].values - gf["ss"].values).mean())
                   if len(gc) == len(gf) else None}
    res["mix0"]["gap_points"] = res["mix0"]["CAL_rate_pct"] - res["mix0"]["FIX_rate_pct"]
    res["mix0"]["pass"] = bool(res["mix0"]["CAL_rate_pct"] <= 2.0 and res["mix0"]["FIX_rate_pct"] <= 2.0
                               and res["mix0"]["gap_points"] <= 1.0)

    m2c, m2f = l1("mix2", "CAL"), l1("mix2", "FIX")
    cal_r = {c: pct(m2c[(m2c["y_mal"] == 0) & (m2c["device_class"] == c)]["flag_ss"] == 1) for c in ["H", "M", "L"]}
    fix_r = {c: pct(m2f[(m2f["y_mal"] == 0) & (m2f["device_class"] == c)]["flag_ss"] == 1) for c in ["H", "M", "L"]}
    res["mix2"] = {"CAL_rates": cal_r, "FIX_rates": fix_r, "class_H_gap_points": cal_r["H"] - fix_r["H"],
                   "pass": bool(all(cal_r[c] <= 5.0 for c in cal_r) and cal_r["H"] - fix_r["H"] <= 2.0)}

    m1c = l1("mix1", "CAL")
    syb = {}
    for name, df, key in [("Mix-1", m1c, "mix1"), ("Mix-2", m2c, "mix2")]:
        first = {str(r["phys_id"]): str(r["identity_ids"]).split(";")[0] for _, r in loaded[key]["attackers"].iterrows()}
        is_j1 = df["identity_id"].astype(str).values == df["phys_id"].astype(str).map(first).values
        df = df.assign(is_j1=is_j1)
        s15 = df[(df["y_sybil"] == 1) & (df["kappa"] >= 1.5)]
        s10 = df[(df["y_sybil"] == 1) & (df["kappa"] == 1.0)]
        syb[name] = {"kappa_ge_1_5_all": pct(s15["flag_ss"] == 1),
                     "kappa_eq_1_0_j1": pct(s10[s10["is_j1"]]["flag_ss"] == 1),
                     "kappa_eq_1_0_jge2": pct(s10[~s10["is_j1"]]["flag_ss"] == 1)}
    res["sybil"] = syb
    return res


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--suffix", default="", help="run-id suffix, e.g. _d35 for dither_range 0.35")
    ap.add_argument("--constants", default=None, help="calibration constants json (relative to project root)")
    ap.add_argument("--out", default="step07_f74c_recheck", help="output file stem in results/")
    args = ap.parse_args()
    for k in list(RUNS):
        RUNS[k] = RUNS[k] + args.suffix
    cfg = load_config()
    for k, r in RUNS.items():
        rs = PROJECT_ROOT / "logs" / r / "run_settings.json"
        print(r, json.load(open(rs)) if rs.exists() else "run_settings.json missing")
    if args.constants:
        constants = json.load(open(PROJECT_ROOT / args.constants))
    else:
        constants = load_calibration_constants()
    loaded = {k: load_run(r) for k, r in RUNS.items()}
    ref_path = PROJECT_ROOT / "results" / "step07_f74b_recheck.json"
    ref = json.load(open(ref_path))["hist_indep_FALSE"]

    out = {"suffix": args.suffix, "description": "F7.4c: difficulty dithering (D7.7) and optional CAL network-noise term (D7.8)",
           "calibration_constants": constants,
           "integrity": {k: run_integrity(loaded[k], RUNS[k]) for k in RUNS},
           "step5_calibration": {k: step5_calibration(loaded[k]) for k in RUNS},
           "no_response_genuine_by_distance": {k: no_response_by_distance(loaded[k]) for k in RUNS},
           "pre_dither_reference": {"source": str(ref_path.name),
                                    "mix0": ref["check1_mix0_genuine"], "mix2": ref["check2_mix2_by_class"],
                                    "sybil": ref["check3_sybil_detection"]["rates"],
                                    "auc": {m: v["aucs"] for m, v in ref["check4_roc_auc"]["mixes"].items()}},
           "variants": {}}
    rows = []
    for label, cnn in [("dither", False), ("dither_plus_cal_net_noise", True)]:
        l1m = layer1_metrics(loaded, constants, cfg, cnn)
        aucs, hon = {}, {}
        for key, name in [("mix0", "Mix-0"), ("mix1", "Mix-1"), ("mix2", "Mix-2")]:
            aucs[name], hon[name] = vdf_level(loaded[key], constants, cnn)
        auc_ok = all(aucs[n]["ORC"] >= aucs[n]["CAL"] - 0.015 and aucs[n]["CAL"] > aucs[n]["CLS"] > aucs[n]["FIX"]
                     for n in ["Mix-1", "Mix-2"])
        pre15 = {n: ref["check3_sybil_detection"]["rates"][n]["kappa_ge_1_5_all"] for n in ["Mix-1", "Mix-2"]}
        drop = {n: pre15[n] - l1m["sybil"][n]["kappa_ge_1_5_all"] for n in pre15}
        l1m["sybil"]["drop_vs_pre_dither_points"] = drop
        l1m["sybil"]["pass"] = bool(all(d <= 3.0 for d in drop.values()))
        out["variants"][label] = {"cal_net_noise": cnn, "layer1": l1m, "roc_auc": aucs, "auc_order_pass": bool(auc_ok),
                                  "vdf_honest_share_gt_0_5_by_class": hon}
        rows.append({"variant": label, "mix0_FIX_pct": l1m["mix0"]["FIX_rate_pct"], "mix0_CAL_pct": l1m["mix0"]["CAL_rate_pct"],
                     "mix0_pass": l1m["mix0"]["pass"], "mix2_CAL_H": l1m["mix2"]["CAL_rates"]["H"],
                     "mix2_CAL_M": l1m["mix2"]["CAL_rates"]["M"], "mix2_CAL_L": l1m["mix2"]["CAL_rates"]["L"],
                     "mix2_FIX_H": l1m["mix2"]["FIX_rates"]["H"], "mix2_pass": l1m["mix2"]["pass"],
                     "mix1_syb_k15": l1m["sybil"]["Mix-1"]["kappa_ge_1_5_all"],
                     "mix2_syb_k15": l1m["sybil"]["Mix-2"]["kappa_ge_1_5_all"], "sybil_pass": l1m["sybil"]["pass"],
                     "auc_mix1": json.dumps(aucs["Mix-1"]), "auc_mix2": json.dumps(aucs["Mix-2"]), "auc_pass": auc_ok})
        print(label, json.dumps(rows[-1], indent=1))
    with open(PROJECT_ROOT / "results" / f"{args.out}.json", "w") as f:
        json.dump(out, f, indent=2, default=float)
    pd.DataFrame(rows).to_csv(PROJECT_ROOT / "results" / f"{args.out}.csv", index=False)
    print(f"Saved results/{args.out}.json and .csv")


if __name__ == "__main__":
    main()
