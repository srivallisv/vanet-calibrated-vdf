"""Step 14 experiment E6 (robustness of C1, campaigns E, F, G). Written by Claude, 2026-11-30. See docs/decisions.md D14.8.

Campaigns (all S1 Sybil, N 150, rho 0.20, Mix-1, p 0, seeds 11-15, 600 s):
  E  sigma_L in {0.05, 0.08, 0.12, 0.20}     (device noise)
  F  m_cal   in {2, 4, 6, 10}                (calibration length; m_cal 6 = E sigma_L 0.08, identical runs)
  G  sandbag in {1.5, 2.0}                   (S1 attackers slow down their calibration puzzles; reference = sandbag 1.0 = E sigma 0.08)

Stages
  --writeback : apply the deployed Step 12 pipeline (same function update_single_run_dataset, same CNN-LSTM,
                tau_S, tau_B, theta = 0.245, D12.1) to COPIES of the 50 datasets in data/eval_EFG/ (data/ is not modified).
  --analyse   : (pandas only)
      1. calibration quality from logs/<run>/profiles.csv: valid share, median |err_v| by device class, sessions per vehicle,
         profile_drift rate, attacker err_v (sandbagging makes attackers look slower: expected err_v = 1/sandbag - 1);
      2. Layer-1 VDF evidence: row-level ROC-AUC of vdf_score_FIX / _CLS / _CAL / _ORC for y_sybil (valid VDF rows after warm-up);
      3. deployed pipeline at identity level: Sybil TPR, honest FPR overall and per device class (H/M/L), F1, median delay;
         per run, aggregated per setting (mean, std over seeds), paired differences vs the reference setting (same seeds).
Outputs: results/step14_E6/*.csv and E6_summary.json
"""
from __future__ import annotations
import argparse, json, os, pickle, shutil, sys, time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--writeback", action="store_true")
ap.add_argument("--analyse", action="store_true")
ap.add_argument("--threads", type=int, default=4)
ap.add_argument("--eval-dir", default=None, help="override data/eval_EFG (testing)")
A = ap.parse_args()
for v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "TF_NUM_INTRAOP_THREADS"):
    os.environ[v] = str(A.threads)
os.environ["TF_NUM_INTEROP_THREADS"] = "1"; os.environ["PYTHONHASHSEED"] = "42"

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
DATA, RES, MODELS, LOGS = ROOT / "data", ROOT / "results", ROOT / "models", ROOT / "logs"
EVAL = Path(A.eval_dir) if A.eval_dir else DATA / "eval_EFG"
OUT = (EVAL / "_test_out") if A.eval_dir else RES / "step14_E6"
T0 = time.time()
BASE = "n150_r20_m1_aS1_p000"
SETTINGS = [  # (campaign, setting label, suffix, value)
    ("E", "sigma_L", "sig05", 0.05), ("E", "sigma_L", "sig08", 0.08), ("E", "sigma_L", "sig12", 0.12), ("E", "sigma_L", "sig20", 0.20),
    ("F", "m_cal", "mcal02", 2), ("F", "m_cal", "mcal04", 4), ("F", "m_cal", "mcal06", 6), ("F", "m_cal", "mcal10", 10),
    ("G", "sandbag", "sig08", 1.0), ("G", "sandbag", "sb15", 1.5), ("G", "sandbag", "sb20", 2.0)]
REFERENCE = {"sigma_L": "sig08", "m_cal": "mcal06", "sandbag": "sig08"}
SEEDS = [11, 12, 13, 14, 15]
METHODS = ["FIX", "CLS", "CAL", "ORC"]


def log(m):
    print(f"[{time.time() - T0:7.0f}s] {m}", flush=True)


def rid(seed, suf):
    return f"s{seed}_{BASE}_{suf}"


ALL_RUNS = sorted({rid(s, suf) for _, _, suf, _ in SETTINGS for s in SEEDS})


def writeback():
    import keras
    from src.step12_detector import update_single_run_dataset
    TH = json.load(open(MODELS / "thresholds.json"))
    model = keras.models.load_model(MODELS / "step12_cnn_lstm.keras", compile=False)
    s_info = pickle.load(open(DATA / "scaler.pkl", "rb"))
    raw_scaler = s_info["raw"] if isinstance(s_info, dict) else s_info
    EVAL.mkdir(exist_ok=True)
    rows = []
    for i, r in enumerate(ALL_RUNS, 1):
        dst = EVAL / f"{r}.parquet"
        if not (DATA / f"{r}.parquet").is_file():
            raise SystemExit(f"missing dataset {r}")
        shutil.copy2(DATA / f"{r}.parquet", dst)
        st = update_single_run_dataset(run_id=r, model=model, raw_scaler=raw_scaler, tau_s=TH["sybil"]["tau_S"],
                                       tau_b=TH["black_hole"]["tau_B"], theta=TH["trust"]["theta"], data_dir=EVAL)
        if (EVAL / f"{r}.csv").is_file():
            (EVAL / f"{r}.csv").unlink()
        rows.append(st)
        log(f"writeback {i}/{len(ALL_RUNS)} {r}")
    OUT.mkdir(exist_ok=True)
    pd.DataFrame(rows).to_csv(OUT / "writeback_log.csv", index=False)


def calib_quality(r):
    d = LOGS / r
    p = pd.read_csv(d / "profiles.csv")
    at = pd.read_csv(d / "attackers.csv")
    p = p.merge(at[["phys_id", "scenario"]], on="phys_id", how="left")
    out = {}
    for grp, g in (("honest", p[p.scenario == "S0"]), ("attacker", p[p.scenario == "S1"])):
        ok = g[g.profile_ok == 1]
        out[f"{grp}_valid_share"] = g.profile_ok.mean()
        out[f"{grp}_sessions_per_vehicle"] = len(g) / max(1, g.phys_id.nunique())
        out[f"{grp}_drift_rate"] = g.profile_drift.mean()
        out[f"{grp}_err_median"] = ok.err_v.median()
        out[f"{grp}_abs_err_median"] = ok.err_v.abs().median()
        for c in "HML":
            out[f"{grp}_abs_err_median_{c}"] = ok.loc[ok.device_class == c, "err_v"].abs().median()
    return out


def vdf_auc(df):
    out = {}
    d = df[(df.warmup_flag == 0) & (df.vdf_missing == 0)]
    for m in METHODS:
        s = d[f"vdf_score_{m}"].values
        ok = np.isfinite(s)
        y = d["y_sybil"].values[ok]
        out[f"vdf_auc_{m}"] = roc_auc_score(y, s[ok]) if 0 < y.sum() < len(y) else np.nan
    return out


def pipeline_identity(df):
    """Identity-level result of the deployed pipeline (blacklisted is sticky in update_single_run_dataset)."""
    d = df.sort_values(["identity_id", "t"], kind="mergesort")
    g = d.groupby("identity_id", sort=False)
    ident = pd.DataFrame({"y": g["y_sybil"].first(), "cls": g["device_class_true"].first(), "det": g["blacklisted"].max() > 0,
                          "t0": g["t"].first()})
    first_bl = d[d.blacklisted > 0].groupby("identity_id")["t"].first()
    ident["delay"] = first_bl.reindex(ident.index) - ident["t0"]
    tp = int((ident.det & (ident.y == 1)).sum()); fp = int((ident.det & (ident.y == 0)).sum())
    fn = int((~ident.det & (ident.y == 1)).sum()); tn = int((~ident.det & (ident.y == 0)).sum())
    P = tp / (tp + fp) if tp + fp else 0.0; R = tp / (tp + fn) if tp + fn else 0.0
    out = dict(id_tp=tp, id_fp=fp, id_fn=fn, id_tn=tn, id_prec=P, id_tpr=R, id_f1=2 * P * R / (P + R) if P + R else 0.0,
               id_fpr=fp / (fp + tn) if fp + tn else np.nan,
               id_delay_median_s=float(ident.loc[ident.det & (ident.y == 1), "delay"].median()))
    h = ident[ident.y == 0]
    for c in "HML":
        hc = h[h.cls == c]
        out[f"id_fpr_{c}"] = hc.det.mean() if len(hc) else np.nan
        out[f"n_honest_{c}"] = len(hc)
    a = ident[ident.y == 1]
    for c in "HML":
        ac = a[a.cls == c]
        out[f"id_tpr_{c}"] = ac.det.mean() if len(ac) else np.nan
    return out


def analyse():
    OUT.mkdir(exist_ok=True)
    rows = []
    for camp, setting, suf, val in SETTINGS:
        for s in SEEDS:
            r = rid(s, suf)
            rec = dict(campaign=camp, setting=setting, suffix=suf, value=val, seed=s, run_id=r)
            rec.update(calib_quality(r))
            df = pd.read_parquet(EVAL / f"{r}.parquet")
            if df["P_S"].isna().all():
                raise SystemExit(f"{r}: no pipeline output in {EVAL} (run --writeback first)")
            rec.update(vdf_auc(df))
            rec.update(pipeline_identity(df))
            rows.append(rec)
        log(f"analysed {camp} {suf}")
    R = pd.DataFrame(rows)
    R.to_csv(OUT / "E6_per_run.csv", index=False)
    num = [c for c in R.columns if c not in ("campaign", "setting", "suffix", "value", "seed", "run_id")]
    mean = R.groupby(["campaign", "setting", "value", "suffix"])[num].mean()
    std = R.groupby(["campaign", "setting", "value", "suffix"])[num].std(ddof=1).add_suffix("_std")
    pd.concat([mean, std], axis=1).reset_index().to_csv(OUT / "E6_by_setting.csv", index=False)
    # paired differences vs the reference setting of the same campaign (same seeds)
    keys = ["id_tpr", "id_fpr", "id_f1", "id_fpr_L", "vdf_auc_CAL", "vdf_auc_FIX", "honest_valid_share", "honest_abs_err_median"]
    prs = []
    for camp, setting, suf, val in SETTINGS:
        ref = REFERENCE[setting]
        if suf == ref:
            continue
        a = R[(R.setting == setting) & (R.suffix == suf)].set_index("seed")
        b = R[(R.setting == setting) & (R.suffix == ref)].set_index("seed")
        for k in keys:
            dlt = (a[k] - b[k]).dropna()
            p = wilcoxon(dlt).pvalue if len(dlt) >= 5 and (dlt != 0).any() else np.nan
            prs.append(dict(campaign=camp, setting=setting, value=val, reference=ref, metric=k, mean_diff=dlt.mean(),
                            min_diff=dlt.min(), max_diff=dlt.max(), n_seeds=len(dlt), same_sign=int(max((dlt > 0).sum(), (dlt < 0).sum())),
                            wilcoxon_p=p))
    pd.DataFrame(prs).to_csv(OUT / "E6_paired_vs_reference.csv", index=False)
    # reproducibility: E sigma 0.08 and F m_cal 6 are identical settings and seeds
    a = R[R.suffix == "sig08"].drop_duplicates("seed").set_index("seed")
    b = R[R.suffix == "mcal06"].set_index("seed")
    repro = {k: float((a[k] - b[k]).abs().max()) for k in ["id_tpr", "id_fpr", "vdf_auc_CAL", "honest_abs_err_median"]}
    json.dump(dict(reference=REFERENCE, n_runs=int(R.run_id.nunique()), reproducibility_max_abs_diff_sig08_vs_mcal06=repro,
                   note="m_cal 6 / sigma_L 0.08 / sandbag 1.0 are the same 5 runs (identical config); 5 seeds per setting, "
                        "Wilcoxon on 5 paired seeds has a minimum two-sided p of 0.0625, so report effect sizes and per-seed signs."),
              open(OUT / "E6_summary.json", "w"), indent=2)
    cols = ["id_tpr", "id_fpr", "id_fpr_H", "id_fpr_M", "id_fpr_L", "id_f1", "vdf_auc_FIX", "vdf_auc_CAL", "vdf_auc_ORC",
            "honest_valid_share", "honest_abs_err_median", "attacker_err_median"]
    with pd.option_context("display.width", 250, "display.max_columns", 40):
        print(mean[cols].round(4).to_string())
    log("E6 analysis done")


if __name__ == "__main__":
    if A.writeback:
        writeback()
    if A.analyse:
        analyse()
