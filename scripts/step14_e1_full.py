"""Step 14 experiment E1 (hardware normalisation, C1), re-verified and completed by Claude, 2026-12-01. See D14.11.

Guide E1: campaign B (N 150, S1 Sybil-only, rho 0.20, Mix-0 / Mix-1 / Mix-2, 10 seeds); the four VDF methods FIX, CLS,
CAL, ORC, first the VDF score alone, then the whole pipeline. Report overall FPR, FPR by device class, fairness gap,
ROC-AUC of the VDF score, TPR at 5 % FPR, and the pipeline F1.

  --score     (pandas) VDF score alone, per identity = mean vdf_score_<method> over its rows (as in the first E1 by
              Antigravity, scripts/run_step14_baselines.py, which is reproduced as a check: threshold 0.5); plus ROC-AUC
              and TPR at 5 % FPR (threshold = 95th percentile of the honest identities' scores of the same run).
  --pipeline  (TensorFlow) whole pipeline, FIX vs CAL: the E4 systems V2 (FIX) and V3 (CAL, deployed) with their
              validation-tuned thresholds (results/step14_E4/E4_thresholds.json); campaign B Step 10 rebuilt with the
              FIX method into data/e1_FIX. CLS and ORC have no trained pipeline (only the VDF score level is compared).
Statistics: mean, std, 95 % t-interval over the 10 seeds; paired Wilcoxon CAL vs FIX (and CAL vs ORC) per mix, Holm.
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ap = argparse.ArgumentParser(); ap.add_argument("--score", action="store_true"); ap.add_argument("--pipeline", action="store_true")
ap.add_argument("--threads", type=int, default=4)
A = ap.parse_args()
import numpy as np
import pandas as pd
from scipy import stats
from scipy.stats import wilcoxon
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
DATA, LOGS, RES = ROOT / "data", ROOT / "logs", ROOT / "results"
OUT = RES / "step14_E1"; OUT.mkdir(parents=True, exist_ok=True)
FIXB = DATA / "e1_FIX"; FIXB.mkdir(exist_ok=True)
METHODS = ["FIX", "CLS", "CAL", "ORC"]
camp = pd.read_csv(RES / "campaign_AB_summary.csv"); camp = camp[camp.campaign == "B"]
RUNS = list(zip(camp.run_id, camp.mix, camp.seed.astype(int)))


def ci(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]; n = len(x)
    if n < 2:
        return (float(x.mean()) if n else np.nan, np.nan, np.nan)
    h = stats.t.ppf(0.975, n - 1) * x.std(ddof=1) / np.sqrt(n)
    return float(x.mean()), float(x.mean() - h), float(x.mean() + h)


def holm(df, col="p"):
    df = df.copy(); df["p_holm"] = np.nan
    idx = df.index[df[col].notna()]; order = df.loc[idx, col].sort_values().index; k = len(order); run = 0.0
    for i, j in enumerate(order):
        run = max(run, min(1.0, (k - i) * df.loc[j, col])); df.loc[j, "p_holm"] = run
    return df


def score_level():
    rows = []
    for rid, mix, seed in RUNS:
        d = pd.read_parquet(DATA / f"{rid}.parquet", columns=["identity_id", "device_class_true", "y_sybil"] + [f"vdf_score_{m}" for m in METHODS])
        g = d.groupby(["identity_id", "device_class_true", "y_sybil"], as_index=False)[[f"vdf_score_{m}" for m in METHODS]].mean()
        y = g.y_sybil.values; cls = g.device_class_true.values
        for m in METHODS:
            s = g[f"vdf_score_{m}"].values; fl = s >= 0.5
            h = y == 0
            fpr_c = {c: (fl[h & (cls == c)].mean() if (h & (cls == c)).any() else np.nan) for c in "HML"}
            v = [x for x in fpr_c.values() if np.isfinite(x)]
            thr5 = np.quantile(s[h], 0.95)
            rows.append(dict(run_id=rid, mix=mix, seed=seed, method=m, tpr_at_05=fl[y == 1].mean(), fpr_at_05=fl[h].mean(),
                             fpr_H=fpr_c["H"], fpr_M=fpr_c["M"], fpr_L=fpr_c["L"], fairness_gap=(max(v) - min(v)) if len(v) > 1 else 0.0,
                             roc_auc=roc_auc_score(y, s) if 0 < y.sum() < len(y) else np.nan,
                             tpr_at_fpr5=(s[y == 1] > thr5).mean(), n_honest=int(h.sum()), n_sybil=int((y == 1).sum()),
                             **{f"n_honest_{c}": int((h & (cls == c)).sum()) for c in "HML"},
                             **{f"fp_{c}": int((fl & h & (cls == c)).sum()) for c in "HML"}))
    R = pd.DataFrame(rows); R.to_csv(OUT / "E1_score_per_run.csv", index=False)
    summ = []
    for (mix, m), g in R.groupby(["mix", "method"], sort=False):
        rec = dict(mix=mix, method=m, n_seeds=len(g))
        for k in ["roc_auc", "tpr_at_fpr5", "tpr_at_05", "fpr_at_05", "fpr_H", "fpr_M", "fpr_L", "fairness_gap"]:
            mu, lo, hi = ci(g[k]); rec[f"{k}_mean"] = mu; rec[f"{k}_ci_low"] = lo; rec[f"{k}_ci_high"] = hi
        summ.append(rec)
    S = pd.DataFrame(summ); S.to_csv(OUT / "E1_score_summary.csv", index=False)
    tests = []
    for mix in R.mix.unique():
        for a, b in (("CAL", "FIX"), ("CAL", "ORC"), ("CAL", "CLS")):
            x = R[(R.mix == mix) & (R.method == a)].set_index("seed"); z = R[(R.mix == mix) & (R.method == b)].set_index("seed")
            for k in ("roc_auc", "fairness_gap", "fpr_L", "tpr_at_fpr5"):
                dl = (x[k] - z[k]).dropna()
                p = wilcoxon(dl).pvalue if len(dl) >= 5 and (dl != 0).any() else np.nan
                tests.append(dict(mix=mix, comparison=f"{a}-{b}", metric=k, median_diff=float(dl.median()), mean_diff=float(dl.mean()),
                                  pos=int((dl > 0).sum()), neg=int((dl < 0).sum()), n=len(dl), p=p))
    T = pd.DataFrame(tests)            # Holm within each family = one comparison in one mix (4 metrics)
    T = pd.concat([holm(g) for _, g in T.groupby(["mix", "comparison"], sort=False)]); T.to_csv(OUT / "E1_score_wilcoxon.csv", index=False)
    # reproduction check of the first E1 (threshold 0.5)
    old = pd.read_csv(RES / "E1_hardware_normalization.csv")
    chk = S.merge(old, on=["mix", "method"])
    diffs = {"fpr_overall": float((chk.fpr_at_05_mean - chk.fpr_overall_mean).abs().max()),
             "fairness_gap": float((chk.fairness_gap_mean_x - chk.fairness_gap_mean_y).abs().max()) if "fairness_gap_mean_x" in chk else None,
             "tpr_all": float((chk.tpr_at_05_mean - chk.tpr_all_kappa_mean).abs().max())}
    json.dump(dict(reproduction_of_first_E1_max_abs_diff=diffs), open(OUT / "E1_reproduction_check.json", "w"), indent=2)
    with pd.option_context("display.width", 250, "display.max_columns", 40):
        print(S[["mix", "method", "roc_auc_mean", "tpr_at_fpr5_mean", "fpr_at_05_mean", "fpr_L_mean", "fairness_gap_mean"]].round(4).to_string(index=False))
        print(T.round(4).to_string(index=False)); print("reproduction:", diffs)


def pipeline_level():
    sys.argv = [sys.argv[0], "--threads", str(A.threads)]
    import scripts.step14_e4_ablation as e4                       # reuse the E4 pipeline code (no stage runs on import)
    import src.step10_dataset as s10
    from src.config_loader import load_config
    from src.vdf_scoring import load_calibration_constants
    from src.black_hole_monitor import build_calibrated_frexp_evaluator
    cfg = load_config(); cc = load_calibration_constants(); fe = build_calibrated_frexp_evaluator(cc)
    orig = s10.run_layer1_pipeline

    def l1_fix(*a, **k):
        k["vdf_method"] = "FIX"; return orig(*a, **k)
    s10.run_layer1_pipeline = l1_fix
    for i, (rid, mix, seed) in enumerate(RUNS, 1):
        dst = FIXB / f"{rid}.parquet"
        if not dst.is_file():
            s10.build_step10_dataset_for_run(run_dir=LOGS / rid, cfg=cfg, calibration_constants=cc, frexp_evaluator=fe).to_parquet(dst, index=False)
        print(f"FIX dataset {i}/{len(RUNS)} {rid}", flush=True)
    s10.run_layer1_pipeline = orig
    e4.DIRS["FIX"] = FIXB
    thr = json.load(open(RES / "step14_E4" / "E4_thresholds.json"))
    rows = []
    for name, label in (("V2", "FIX"), ("V3", "CAL")):
        for rid, mix, seed in RUNS:
            df = e4.load_df(name, rid)
            ps, pb, anc, p2 = e4.run_scores(name, df)
            tr = e4.trust_curves(name, df, ps, pb)
            m = e4.id_metrics(e4.identity_table(df, tr), thr[name]["theta"])
            rows.append(dict(method=label, system=name, run_id=rid, mix=mix, seed=seed, **m))
        print(f"pipeline {label} done", flush=True)
    R = pd.DataFrame(rows); R.to_csv(OUT / "E1_pipeline_per_run.csv", index=False)
    keys = ["f1_sybil", "sybil_tpr", "fpr", "fpr_H", "fpr_M", "fpr_L"]
    summ = []
    for (mix, m), g in R.groupby(["mix", "method"], sort=False):
        rec = dict(mix=mix, method=m)
        for k in keys:
            mu, lo, hi = ci(g[k]); rec[f"{k}_mean"] = mu; rec[f"{k}_ci_low"] = lo; rec[f"{k}_ci_high"] = hi
        summ.append(rec)
    S = pd.DataFrame(summ); S.to_csv(OUT / "E1_pipeline_summary.csv", index=False)
    tests = []
    for mix in R.mix.unique():
        x = R[(R.mix == mix) & (R.method == "CAL")].set_index("seed"); z = R[(R.mix == mix) & (R.method == "FIX")].set_index("seed")
        for k in ("f1_sybil", "fpr", "fpr_L"):
            dl = (x[k] - z[k]).dropna()
            tests.append(dict(mix=mix, metric=k, median_diff=float(dl.median()), pos=int((dl > 0).sum()), neg=int((dl < 0).sum()),
                              p=wilcoxon(dl).pvalue if (dl != 0).any() else np.nan))
    T = pd.DataFrame(tests)            # Holm within each mix (3 metrics)
    T = pd.concat([holm(g) for _, g in T.groupby("mix", sort=False)]); T.to_csv(OUT / "E1_pipeline_wilcoxon.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 40):
        print(S[["mix", "method"] + [f"{k}_mean" for k in keys]].round(4).to_string(index=False)); print(T.round(4).to_string(index=False))


if __name__ == "__main__":
    if A.score:
        score_level()
    if A.pipeline:
        pipeline_level()
