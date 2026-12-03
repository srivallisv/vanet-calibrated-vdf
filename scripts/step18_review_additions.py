"""Step 18 peer-review additions (offline, zero new SUMO simulations):
  --cls-spoof       A: Declared-class spoofing under CLS on Campaign B S1 (30 runs)
  --lq-strat        B: Forwarding-monitor honest false positives stratified by LQ bin and density N
  --bilstm-es       C: Retrain VeMisNet-style Bi-LSTM baseline with early stopping (max 15 epochs, patience 3)
  --coord-ablation  D: Train & evaluate 26-feature coordinate-free CNN-LSTM (drops claimed_x, claimed_y, dist_to_rsu)
  --all             Run A + B + C + D
"""
from __future__ import annotations

import argparse
import json
import os
import pickle
import sys
import time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--cls-spoof", action="store_true")
ap.add_argument("--lq-strat", action="store_true")
ap.add_argument("--bilstm-es", action="store_true")
ap.add_argument("--coord-ablation", action="store_true")
ap.add_argument("--all", action="store_true")
ap.add_argument("--threads", type=int, default=4)
A = ap.parse_args()
if A.all:
    A.cls_spoof = A.lq_strat = A.bilstm_es = A.coord_ablation = True

for v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "TF_NUM_INTRAOP_THREADS"):
    os.environ[v] = str(A.threads)
os.environ["TF_NUM_INTEROP_THREADS"] = "1"
os.environ["PYTHONHASHSEED"] = "42"

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view
from scipy import stats
from scipy.signal import lfilter
from scipy.stats import wilcoxon
from sklearn.metrics import average_precision_score, roc_auc_score

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
DATA, MODELS, LOGS, RES = ROOT / "data", ROOT / "models", ROOT / "logs", ROOT / "results"
OUT = RES / "step18"
OUT.mkdir(parents=True, exist_ok=True)
T0 = time.time()


def log(msg: str) -> None:
    print(f"[{time.time() - T0:7.0f}s] {msg}", flush=True)


def ci95(x):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 2:
        return (float(x.mean()) if n else np.nan, np.nan, np.nan)
    h = stats.t.ppf(0.975, n - 1) * x.std(ddof=1) / np.sqrt(n)
    return float(x.mean()), float(x.mean() - h), float(x.mean() + h)


# ============================================================================== A: CLS spoofing
def run_cls_spoofing() -> None:
    from src.config_loader import load_config
    from src.vdf_scoring import (
        CLASS_SPEEDS,
        apply_vdf_persistence,
        join_vdf_to_beacons,
        load_calibration_constants,
        score_vdf_dataset,
    )

    cfg = load_config()
    cc = load_calibration_constants()
    ab = pd.read_csv(RES / "campaign_AB_summary.csv")
    b_runs = ab[ab.campaign == "B"].copy()
    cal_net = bool(cfg.get("vdf", {}).get("cal_net_noise", False))
    s_net = float(cc.get("sigma_net_rel", 0.0))

    def eval_method(df_bcn_lbl: pd.DataFrame, df_sc: pd.DataFrame, mix: str, seed: int, label: str, slow_only: bool = False):
        sc = df_sc.copy()
        if slow_only:
            q = sc["vdf_q_CLS"].values
            dlt = sc["vdf_delta_CLS"].values
            miss = sc["vdf_missing_CLS"].values
            slow_s = np.where(np.isfinite(q), np.clip(np.maximum(0.0, q - 1.0) - dlt, 0.0, 1.0), np.where(miss == 1, 1.0, 0.0))
            sc["vdf_score_CLS"] = np.where((sc["vdf_missing_CLS"].values == 1) & (sc["vdf_score_CLS"].values >= 1.0 - 1e-12), 1.0, slow_s)
        sc_p = apply_vdf_persistence(sc, n=3)
        j = join_vdf_to_beacons(df_bcn_lbl[["identity_id", "seq_num", "t"]], sc_p, active_method="CLS", max_age_s=10.0)
        j = j.merge(df_bcn_lbl[["identity_id", "seq_num", "device_class_true", "y_sybil"]], on=["identity_id", "seq_num"], how="inner")
        j["vdf_score_CLS"] = j["vdf_score_CLS"].fillna(0.0)
        g = j.groupby(["identity_id", "device_class_true", "y_sybil"], as_index=False)["vdf_score_CLS"].mean()
        y = g["y_sybil"].values
        s = g["vdf_score_CLS"].values
        h = y == 0
        thr5 = np.quantile(s[h], 0.95)
        cls = g["device_class_true"].values
        fpr_c = {c: (float((s[h & (cls == c)] >= 0.5).mean()) if (h & (cls == c)).any() else np.nan) for c in "HML"}
        vals = [v for v in fpr_c.values() if np.isfinite(v)]
        return dict(
            mix=mix,
            seed=seed,
            variant=label,
            roc_auc=float(roc_auc_score(y, s)),
            tpr_at_05=float((s[y == 1] >= 0.5).mean()),
            tpr_at_fpr5=float((s[y == 1] > thr5).mean()),
            fpr_all=float((s[h] >= 0.5).mean()),
            fpr_H=fpr_c["H"],
            fpr_M=fpr_c["M"],
            fpr_L=fpr_c["L"],
            fairness_gap=(max(vals) - min(vals)) if len(vals) > 1 else 0.0,
        )

    rows = []
    max_repro_diff = 0.0
    for idx, (_, r) in enumerate(b_runs.iterrows(), 1):
        rid, mix, seed = r["run_id"], r["mix"], int(r["seed"])
        att = pd.read_csv(LOGS / rid / "attackers.csv")
        att_pids = set(att[att["scenario"] == "S1"]["phys_id"].astype(str))
        vdf = pd.read_csv(LOGS / rid / "vdf_events.csv")
        bcn = pd.read_csv(LOGS / rid / "beacons.csv", usecols=["identity_id", "seq_num", "t"])
        bcn = bcn.sort_values(["identity_id", "seq_num", "t"]).drop_duplicates(["identity_id", "seq_num"], keep="first")
        pq = pd.read_parquet(DATA / f"{rid}.parquet", columns=["identity_id", "seq_num", "t", "device_class_true", "y_sybil", "vdf_score_CLS", "vdf_score_CAL"])
        bcn_lbl = bcn.merge(pq[["identity_id", "seq_num", "device_class_true", "y_sybil"]], on=["identity_id", "seq_num"], how="inner")

        # 1) Honest declaration
        sc_hon = score_vdf_dataset(vdf, t_ref=cc["t_ref"], r_ref=cc["r_ref"], sigma_fleet=cc["sigma_fleet"],
                                   cal_net_noise=cal_net, sigma_net_rel=s_net)
        rows.append(eval_method(bcn_lbl, sc_hon, mix, seed, "CLS_honest_sym", slow_only=False))
        rows.append(eval_method(bcn_lbl, sc_hon, mix, seed, "CLS_honest_slow", slow_only=True))

        # Reproduction check on stored vdf_score_CLS
        g_stored = pq.groupby(["identity_id", "device_class_true", "y_sybil"], as_index=False)["vdf_score_CLS"].mean()
        r_chk = rows[-2]["roc_auc"] - float(roc_auc_score(g_stored["y_sybil"], g_stored["vdf_score_CLS"]))
        max_repro_diff = max(max_repro_diff, abs(r_chk))

        # 2) All Sybil attackers declare Class L (s_cls = 0.25)
        vdf_L = vdf.copy()
        is_att = vdf_L["phys_id"].astype(str).isin(att_pids)
        vdf_L.loc[is_att, "device_class"] = "L"
        sc_spL = score_vdf_dataset(vdf_L, t_ref=cc["t_ref"], r_ref=cc["r_ref"], sigma_fleet=cc["sigma_fleet"],
                                   cal_net_noise=cal_net, sigma_net_rel=s_net)
        rows.append(eval_method(bcn_lbl, sc_spL, mix, seed, "CLS_spoofL_sym", slow_only=False))
        rows.append(eval_method(bcn_lbl, sc_spL, mix, seed, "CLS_spoofL_slow", slow_only=True))

        # 3) Smart matched class spoof: attacker declares slowest class <= true concurrent effective speed (minimises |1/s_cls - kappa/s_true|)
        vdf_M = vdf.copy()
        eff_slowdown = vdf_M["kappa"].astype(float) / np.maximum(vdf_M["true_speed_factor"].astype(float), 1e-6)
        cls_names = np.array(["H", "M", "L"])
        cls_inv = np.array([1.0 / CLASS_SPEEDS["H"], 1.0 / CLASS_SPEEDS["M"], 1.0 / CLASS_SPEEDS["L"]])  # 1, 2, 4
        # Pick declared class minimising |cls_inv - eff_slowdown| among classes >= true slowdown (or closest)
        best_idx = np.argmin(np.abs(eff_slowdown.values[:, None] - cls_inv[None, :]), axis=1)
        vdf_M.loc[is_att, "device_class"] = cls_names[best_idx[is_att]]
        sc_spM = score_vdf_dataset(vdf_M, t_ref=cc["t_ref"], r_ref=cc["r_ref"], sigma_fleet=cc["sigma_fleet"],
                                   cal_net_noise=cal_net, sigma_net_rel=s_net)
        rows.append(eval_method(bcn_lbl, sc_spM, mix, seed, "CLS_spoofMatch_sym", slow_only=False))
        rows.append(eval_method(bcn_lbl, sc_spM, mix, seed, "CLS_spoofMatch_slow", slow_only=True))

        # 4) Proposed CAL (unlinkable token, invariant to declared class)
        g_cal = pq.groupby(["identity_id", "device_class_true", "y_sybil"], as_index=False)["vdf_score_CAL"].mean()
        y, s = g_cal["y_sybil"].values, g_cal["vdf_score_CAL"].values
        h = y == 0
        thr5 = np.quantile(s[h], 0.95)
        cls = g_cal["device_class_true"].values
        fpr_c = {c: (float((s[h & (cls == c)] >= 0.5).mean()) if (h & (cls == c)).any() else np.nan) for c in "HML"}
        vals = [v for v in fpr_c.values() if np.isfinite(v)]
        rows.append(dict(mix=mix, seed=seed, variant="CAL", roc_auc=float(roc_auc_score(y, s)),
                         tpr_at_05=float((s[y == 1] >= 0.5).mean()), tpr_at_fpr5=float((s[y == 1] > thr5).mean()),
                         fpr_all=float((s[h] >= 0.5).mean()), fpr_H=fpr_c["H"], fpr_M=fpr_c["M"], fpr_L=fpr_c["L"],
                         fairness_gap=(max(vals) - min(vals)) if len(vals) > 1 else 0.0))
        if idx % 10 == 0:
            log(f"CLS spoofing processed {idx}/{len(b_runs)}")

    R = pd.DataFrame(rows)
    R.to_csv(OUT / "cls_spoofing_per_run.csv", index=False)
    summ = []
    for (mix, var), g in R.groupby(["mix", "variant"], sort=False):
        rec = dict(mix=mix, variant=var, n_seeds=len(g))
        for k in ["roc_auc", "tpr_at_fpr5", "tpr_at_05", "fpr_all", "fpr_L", "fairness_gap"]:
            mu, lo, hi = ci95(g[k])
            rec[f"{k}_mean"], rec[f"{k}_ci_low"], rec[f"{k}_ci_high"] = mu, lo, hi
        summ.append(rec)
    S = pd.DataFrame(summ)
    S.to_csv(OUT / "cls_spoofing_summary.csv", index=False)
    log(f"CLS spoofing done (max AUC diff vs stored parquet CLS={max_repro_diff:.2e})")
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(S[["mix", "variant", "roc_auc_mean", "tpr_at_fpr5_mean", "tpr_at_05_mean", "fpr_all_mean", "fpr_L_mean", "fairness_gap_mean"]].round(4).to_string(index=False))


# ============================================================================== B: LQ x N stratification
def run_lq_stratification() -> None:
    from src.black_hole_monitor import build_calibrated_frexp_evaluator
    from src.vdf_scoring import load_calibration_constants

    fe = build_calibrated_frexp_evaluator(load_calibration_constants())
    sm = pd.read_csv(DATA / "split_manifest.csv")
    cd = pd.read_csv(RES / "campaign_CDEFG_summary.csv")
    a_test = sm[(sm.campaign == "A") & (sm.split_role == "test")].copy()
    d_runs = cd[cd.campaign == "D"].copy()
    datasets = [("CamA_test", a_test["run_id"].tolist()), ("CamD", d_runs["run_id"].tolist())]

    edges = [0.0, 0.5, 0.7, 0.85, 1.01]
    labels = ["[0.0,0.5)", "[0.5,0.7)", "[0.7,0.85)", "[0.85,1.0]"]

    all_summaries = []
    for tag, run_ids in datasets:
        win_parts = []
        for rid in run_ids:
            N_val = int(rid.split("_")[1][1:])
            att = pd.read_csv(LOGS / rid / "attackers.csv")
            bh_ids = set()
            for _, a in att.iterrows():
                if int(a.y_bh) == 1:
                    for iid in str(a.identity_ids).split(";"):
                        bh_ids.add(iid)
            h = pd.read_csv(LOGS / rid / "hops.csv", usecols=["t_send", "next_hop_identity", "lq", "forwarded", "is_dest"])
            h = h[(h.is_dest == 0) & h.lq.notna() & (h.t_send >= 60.0)]
            h = h[~h.next_hop_identity.isin(bh_ids)].copy()
            h["win"] = (h.t_send // 30).astype(int)
            g = h.groupby(["next_hop_identity", "win"]).agg(n=("forwarded", "size"), f=("forwarded", "sum"), lq=("lq", "mean")).reset_index()
            g = g[g.n >= 5].copy()
            fr = (g.f + 1.0) / (g.n + 2.0)
            exp_ = np.array([fe(x) for x in g.lq.values])
            phat = np.clip(1.0 - fr / exp_, 0.0, 1.0)
            w_conf = 1.0 - np.exp(-g.n.values / 5.0)
            g["N"] = N_val
            g["run_id"] = rid
            g["fr"] = fr
            g["phat"] = phat
            g["bh_score"] = w_conf * phat
            g["raw_watchdog"] = 1.0 - fr
            win_parts.append(g)
        W = pd.concat(win_parts, ignore_index=True)
        W["lq_bin"] = pd.cut(W["lq"], bins=edges, labels=labels, right=False)

        for grp_cols, grp_name in [(["lq_bin"], "by_lq"), (["N"], "by_N"), (["lq_bin", "N"], "by_lq_N")]:
            agg = W.groupby(grp_cols, observed=True).agg(
                windows=("phat", "size"),
                mean_n_obs=("n", "mean"),
                mean_lq=("lq", "mean"),
                raw_wd_gt05=("raw_watchdog", lambda x: float((x > 0.5).mean())),
                phat_gt05=("phat", lambda x: float((x > 0.5).mean())),
                bh_score_gt05=("bh_score", lambda x: float((x > 0.5).mean())),
            ).reset_index()
            agg.to_csv(OUT / f"lq_strat_{tag}_{grp_name}.csv", index=False)
            if grp_name in ("by_lq", "by_N"):
                log(f"{tag} {grp_name}:\n" + agg.round(4).to_string(index=False))
        all_summaries.append(dict(
            dataset=tag,
            runs=len(run_ids),
            honest_windows=int(len(W)),
            raw_wd_gt05=float((W.raw_watchdog > 0.5).mean()),
            phat_gt05=float((W.phat > 0.5).mean()),
            bh_score_gt05=float((W.bh_score > 0.5).mean()),
        ))
    pd.DataFrame(all_summaries).to_csv(OUT / "lq_strat_overall.csv", index=False)
    log("LQ x N stratification done")


# ============================================================================== C: Bi-LSTM early stopping
def run_bilstm_early_stopping() -> None:
    import tensorflow as tf
    from tensorflow.keras import layers, models
    from sklearn.metrics import precision_score, recall_score
    from src.step11_windows import apply_d11_scaling

    tf.random.set_seed(42)
    rng = np.random.default_rng(42)
    KIN = [0, 1, 2, 3, 4, 7, 8, 9]
    BETA = 1.5

    def fbeta(p, r):
        return (1 + BETA * BETA) * p * r / (BETA * BETA * p + r) if p + r > 0 else 0.0

    def d11(X):
        return apply_d11_scaling(np.array(X, dtype=np.float32, copy=True))

    def load_split(name, mmap=False):
        X = np.load(DATA / f"{name}_X.npy", mmap_mode="r" if mmap else None)
        meta = {k: np.load(DATA / f"{name}_{k}.npy", allow_pickle=True)
                for k in ("y", "run_id", "identity_id", "phys_id", "t", "gated", "bh_score", "seed")}
        return X, meta

    log("Bi-LSTM ES: loading splits")
    Xv_raw, MV = load_split("val")
    Xt_raw, MT = load_split("test")
    Xv = d11(Xv_raw)[:, :, KIN]
    Xt = d11(Xt_raw)[:, :, KIN]
    del Xv_raw, Xt_raw

    Xtr_m = np.load(DATA / "train_X.npy", mmap_mode="r")
    ytr = np.load(DATA / "train_y.npy").astype(np.float32)
    yv = MV["y"]
    ws, wb = (json.load(open(DATA / "class_weights.json"))[k] for k in ("sybil", "black_hole"))
    om_s, om_b = float(ws["omega_S"]), float(wb["omega_B"])

    def wbce(y_true, y_pred):
        e = 1e-7
        y_pred = tf.clip_by_value(y_pred, e, 1 - e)
        y_true = tf.cast(y_true, y_pred.dtype)
        ls = -(om_s * y_true[:, 0] * tf.math.log(y_pred[:, 0]) + (1 - y_true[:, 0]) * tf.math.log(1 - y_pred[:, 0]))
        lb = -(om_b * y_true[:, 1] * tf.math.log(y_pred[:, 1]) + (1 - y_true[:, 1]) * tf.math.log(1 - y_pred[:, 1]))
        return tf.reduce_mean(ls + lb)

    model_path = MODELS / "baseline_vemisnet_es.keras"
    hist_path = OUT / "bilstm_es_history.csv"
    if model_path.is_file() and hist_path.is_file():
        vm = tf.keras.models.load_model(model_path, compile=False)
        log("Loaded existing Bi-LSTM ES model")
    else:
        inp = layers.Input(shape=(7, len(KIN)))
        h = layers.Bidirectional(layers.LSTM(64))(inp)
        h = layers.Dropout(0.3)(h)
        h = layers.Dense(32, activation="relu")(h)
        vm = models.Model(inp, layers.Dense(2, activation="sigmoid")(h))
        vm.compile(optimizer=tf.keras.optimizers.Adam(1e-3), loss=wbce)
        order = rng.permutation(len(ytr))

        class Seq(tf.keras.utils.Sequence):
            def __len__(self):
                return int(np.ceil(len(order) / 256))

            def __getitem__(self, i):
                ii = np.sort(order[i * 256:(i + 1) * 256])
                return d11(Xtr_m[ii])[:, :, KIN], ytr[ii]

        best, best_w, wait, hist = -1.0, None, 0, []
        for ep in range(1, 16):
            h_fit = vm.fit(Seq(), epochs=1, verbose=2)
            pv = vm.predict(Xv, batch_size=8192, verbose=0)
            pr_s = float(average_precision_score(yv[:, 0], pv[:, 0]))
            pr_b = float(average_precision_score(yv[:, 1], pv[:, 1]))
            pr_m = 0.5 * (pr_s + pr_b)
            hist.append(dict(epoch=ep, train_loss=float(h_fit.history["loss"][0]), val_pr_auc_sybil=pr_s, val_pr_auc_bh=pr_b, val_pr_auc_mean=pr_m))
            log(f"Bi-LSTM ES epoch {ep}: val PR-AUC mean={pr_m:.4f} (S={pr_s:.4f}, B={pr_b:.4f})")
            if pr_m > best:
                best, best_w, wait = pr_m, vm.get_weights(), 0
            else:
                wait += 1
                if wait >= 3:
                    break
        vm.set_weights(best_w)
        vm.save(model_path)
        pd.DataFrame(hist).to_csv(hist_path, index=False)

    qv = vm.predict(Xv, batch_size=8192, verbose=0)
    qt = vm.predict(Xt, batch_size=8192, verbose=0)

    # Evaluate identically to scripts/step14_partB_fair.py
    VAL_RUNS = sorted(set(MV["run_id"].tolist()))
    TEST_RUNS = sorted(set(MT["run_id"].tolist()))
    COLS = ["run_id", "seed", "N", "t", "phys_id", "identity_id", "y_sybil", "y_bh", "y_mal"]
    RUNDF = {}
    for rid in VAL_RUNS + TEST_RUNS:
        d = pd.read_parquet(DATA / f"{rid}.parquet", columns=COLS).sort_values(["identity_id", "t"], kind="mergesort").reset_index(drop=True)
        d["tk"] = np.round(d["t"].values, 3)
        RUNDF[rid] = d
    VAL_GROUPS = set(zip(MV["run_id"].tolist(), MV["phys_id"].astype(str).tolist()))

    def window_rows(meta, runs):
        idx = np.full(len(meta["t"]), -1, dtype=np.int64)
        for rid in runs:
            m = np.where(meta["run_id"] == rid)[0]
            d = RUNDF[rid]
            key = pd.DataFrame({"identity_id": meta["identity_id"][m], "tk": np.round(meta["t"][m].astype(np.float64), 3), "w": m})
            j = key.merge(d.reset_index()[["index", "identity_id", "tk"]], on=["identity_id", "tk"], how="left")
            if j["index"].isna().any():
                miss = j["index"].isna().values
                for wi, (iid, tk) in zip(j["w"].values[miss], zip(j["identity_id"].values[miss], j["tk"].values[miss])):
                    g = d.index[d["identity_id"].values == iid]
                    idx[wi] = g[np.argmin(np.abs(d.loc[g, "t"].values - tk))]
            ok = ~j["index"].isna().values
            idx[j["w"].values[ok]] = j["index"].values[ok].astype(np.int64)
        return idx

    ROW_V = window_rows(MV, VAL_RUNS)
    ROW_T = window_rows(MT, TEST_RUNS)

    def tune_tau(y, s):
        cands = np.unique(np.quantile(s, np.linspace(0, 1, 401)))
        best = (-1.0, 0.5)
        pos = y.sum()
        for c in cands:
            pred = s >= c
            tp = int((pred & (y == 1)).sum())
            fp = int((pred & (y == 0)).sum())
            p = tp / (tp + fp) if tp + fp else 0.0
            r = tp / pos if pos else 0.0
            fb = fbeta(p, r)
            if fb > best[0]:
                best = (fb, float(c))
        return best[1]

    def id_table(runs, meta, rows_arr, score, label, val_filter):
        recs = []
        for rid in runs:
            d = RUNDF[rid]
            p = np.zeros(len(d), dtype=np.float64)
            m = meta["run_id"] == rid
            p[rows_arr[m]] = score[m]
            p = np.nan_to_num(p)
            for iid, g in d.groupby("identity_id", sort=False):
                if val_filter and (rid, str(g["phys_id"].iloc[0])) not in VAL_GROUPS:
                    continue
                ix = g.index.values
                tr = lfilter([0.3], [1, -0.7], 1.0 - p[ix], zi=[0.7])[0]
                recs.append((rid, int(g["seed"].iloc[0]), iid, int(g[label].iloc[0]), float(tr.min()), g["t"].values, tr))
        return recs

    def tune_theta(recs):
        y = np.array([r[3] for r in recs])
        mt = np.array([r[4] for r in recs])
        best = (-1.0, 0.5)
        for th in np.linspace(0.01, 0.99, 197):
            det = mt < th
            tp = int((det & (y == 1)).sum())
            fp = int((det & (y == 0)).sum())
            fn = int((~det & (y == 1)).sum())
            p = tp / (tp + fp) if tp + fp else 0.0
            r = tp / (tp + fn) if tp + fn else 0.0
            if fbeta(p, r) > best[0]:
                best = (fbeta(p, r), float(th))
        return best[1]

    out_rows, pr_rows = [], []
    targets = [
        ("sybil", "y_sybil", yv[:, 0], yv_t := MT["y"][:, 0], qv[:, 0], qt[:, 0]),
        ("blackhole", "y_bh", yv[:, 1], MT["y"][:, 1], qv[:, 1], qt[:, 1]),
        ("full", "y_mal", yv.max(1), MT["y"].max(1), 1 - (1 - qv[:, 0]) * (1 - qv[:, 1]), 1 - (1 - qt[:, 0]) * (1 - qt[:, 1])),
    ]
    for tname, lbl, y_v, y_t, sv, st in targets:
        tau = tune_tau(y_v, sv)
        pr_auc = float(average_precision_score(y_t, st))
        theta = tune_theta(id_table(VAL_RUNS, MV, ROW_V, sv, lbl, True))
        recs = id_table(TEST_RUNS, MT, ROW_T, st, lbl, False)
        df_id = pd.DataFrame([(r[0], r[1], r[3], r[4] < theta, float(r[5][np.argmax(r[6] < theta)] - r[5][0]) if r[4] < theta else np.nan)
                              for r in recs], columns=["run_id", "seed", "y", "det", "delay"])
        tp = int((df_id.det & (df_id.y == 1)).sum())
        fp = int((df_id.det & (df_id.y == 0)).sum())
        fn = int((~df_id.det & (df_id.y == 1)).sum())
        tn = int((~df_id.det & (df_id.y == 0)).sum())
        p = tp / (tp + fp) if tp + fp else 0.0
        r = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * p * r / (p + r) if p + r else 0.0
        fpr = fp / (fp + tn) if fp + tn else 0.0
        per_seed = []
        for s_id, g in df_id.groupby("seed"):
            stp = int((g.det & (g.y == 1)).sum()); sfp = int((g.det & (g.y == 0)).sum()); sfn = int((~g.det & (g.y == 1)).sum())
            per_seed.append(2 * stp / max(1, 2 * stp + sfp + sfn))
        for rid, g in df_id.groupby("run_id"):
            rtp = int((g.det & (g.y == 1)).sum()); rfp = int((g.det & (g.y == 0)).sum()); rfn = int((~g.det & (g.y == 1)).sum())
            pr_rows.append(dict(table=tname, method="VeMisNet-style Bi-LSTM (ES)", run_id=rid, seed=int(g.seed.iloc[0]),
                                f1=2 * rtp / max(1, 2 * rtp + rfp + rfn)))
        mu, lo, hi = ci95(per_seed)
        dl = float(df_id.loc[df_id.det & (df_id.y == 1), "delay"].median())
        out_rows.append(dict(table=tname, method="VeMisNet-style Bi-LSTM (ES)", win_tau=tau, win_pr_auc=pr_auc,
                             id_theta=theta, id_prec=p, id_tpr=r, id_f1=f1, id_fpr=fpr,
                             seed_f1_mean=mu, seed_f1_ci95_low=lo, seed_f1_ci95_high=hi, id_delay_median_s=dl))
    pd.DataFrame(out_rows).to_csv(OUT / "bilstm_es_summary.csv", index=False)
    pd.DataFrame(pr_rows).to_csv(OUT / "bilstm_es_per_run.csv", index=False)
    log("Bi-LSTM ES done")
    print(pd.DataFrame(out_rows).round(4).to_string(index=False))


# ============================================================================== D: 26-feature coordinate-free CNN-LSTM
def run_coord_ablation() -> None:
    import tensorflow as tf
    import keras
    from keras import layers
    from src.data_dictionary import get_full_29_inputs
    from src.step11_windows import get_campaign_a_run_ids
    from src.step12_detector import set_reproducible_seeds

    COLS29 = get_full_29_inputs()
    COLS26 = [c for c in range(29) if c not in (0, 1, 5)]  # drop claimed_x, claimed_y, dist_to_rsu
    BETA = 1.5

    def fbeta(p, r):
        return (1 + BETA * BETA) * p * r / (BETA * BETA * p + r) if p + r > 0 else 0.0

    sc_obj = pickle.load(open(DATA / "scaler.pkl", "rb"))
    sc = sc_obj["raw"] if isinstance(sc_obj, dict) else sc_obj
    d11_info = ({k: sc_obj[k] for k in ("vdf_q_mean", "vdf_q_std", "fw_n_obs_mean", "fw_n_obs_std")}
                if isinstance(sc_obj, dict) and "vdf_q_mean" in sc_obj else
                dict(vdf_q_mean=1.397341012312541, vdf_q_std=0.9496861170170259,
                     fw_n_obs_mean=14.932168294386672, fw_n_obs_std=12.650703329789728))

    def scale23_24(X):
        X[:, :, 23] = (X[:, :, 23] - d11_info["vdf_q_mean"]) / d11_info["vdf_q_std"]
        X[:, :, 24] = (X[:, :, 24] - d11_info["fw_n_obs_mean"]) / d11_info["fw_n_obs_std"]
        return X

    model_path = MODELS / "e4_V3noCoord.keras"
    hist_path = OUT / "train_history_V3noCoord.csv"
    cw = json.load(open(DATA / "class_weights.json"))
    oS, oB = float(cw["sybil"]["omega_S"]), float(cw["black_hole"]["omega_B"])

    if model_path.is_file() and hist_path.is_file():
        model = keras.models.load_model(model_path, compile=False)
        log("Loaded existing V3-noCoord model")
    else:
        set_reproducible_seeds(42)
        Xtr = np.load(DATA / "train_X.npy", mmap_mode="r")
        Xv = np.load(DATA / "val_X.npy", mmap_mode="r")
        ytr = np.load(DATA / "train_y.npy").astype(np.float32)
        yv = np.load(DATA / "val_y.npy")
        Xv_ = scale23_24(np.array(Xv, dtype=np.float32))[:, :, COLS26]

        from src.config_loader import load_config
        c = load_config().get("detector", {})
        inp = layers.Input(shape=(7, len(COLS26)), name="window_input")
        x = layers.Conv1D(int(c.get("conv1d_filters", 64)), int(c.get("conv1d_kernel", 3)), padding="valid", name="conv1d")(inp)
        x = layers.BatchNormalization(name="batch_norm")(x)
        x = layers.MaxPooling1D(pool_size=int(c.get("maxpool_size", 2)), name="maxpool")(x)
        x = layers.Dropout(float(c.get("conv_dropout", 0.3)), name="dropout_conv")(x)
        x = layers.LSTM(int(c.get("lstm_units", 64)), name="lstm")(x)
        x = layers.Dropout(float(c.get("lstm_dropout", 0.3)), name="dropout_lstm")(x)
        x = layers.Dense(int(c.get("dense_units", 32)), activation="relu", name="dense_features")(x)
        out_ = layers.Dense(2, activation="sigmoid", name="predictions")(x)
        model = keras.Model(inputs=inp, outputs=out_, name="vanet_dual_head_detector_nocoord")

        eps = 1e-7

        def loss(y_true, y_pred):
            y = tf.cast(y_true, tf.float32)
            p = tf.clip_by_value(y_pred, eps, 1 - eps)
            l = -(oS * y[:, 0] * tf.math.log(p[:, 0]) + (1 - y[:, 0]) * tf.math.log(1 - p[:, 0]))
            l += -(oB * y[:, 1] * tf.math.log(p[:, 1]) + (1 - y[:, 1]) * tf.math.log(1 - p[:, 1]))
            return tf.reduce_mean(l)

        model.compile(optimizer=keras.optimizers.Adam(1e-3), loss=loss)
        order = np.random.default_rng(42).permutation(len(Xtr))

        class Seq(keras.utils.PyDataset):
            def __init__(self):
                super().__init__()

            def __len__(self):
                return int(np.ceil(len(order) / 256))

            def __getitem__(self, i):
                ii = np.sort(order[i * 256:(i + 1) * 256])
                return scale23_24(np.array(Xtr[ii], dtype=np.float32))[:, :, COLS26], ytr[ii]

        best, best_w, wait, hist = -1.0, None, 0, []
        for ep in range(1, 16):
            h = model.fit(Seq(), epochs=1, verbose=2)
            pv = model.predict(Xv_, batch_size=8192, verbose=0)
            pr_s = float(average_precision_score(yv[:, 0], pv[:, 0]))
            pr_b = float(average_precision_score(yv[:, 1], pv[:, 1]))
            pr = 0.5 * (pr_s + pr_b)
            hist.append(dict(epoch=ep, train_loss=float(h.history["loss"][0]), val_pr_auc_sybil=pr_s, val_pr_auc_bh=pr_b, val_pr_auc_mean=pr))
            log(f"V3-noCoord epoch {ep}: val mean PR-AUC {pr:.4f}")
            if pr > best:
                best, best_w, wait = pr, model.get_weights(), 0
            else:
                wait += 1
                if wait >= 3:
                    break
        model.set_weights(best_w)
        model.save(model_path)
        pd.DataFrame(hist).to_csv(hist_path, index=False)

    # Validation tuning (exact Step 14 E4 protocol)
    _vr = np.load(DATA / "val_run_id.npy", allow_pickle=True).astype(str)
    _vp = np.load(DATA / "val_phys_id.npy", allow_pickle=True).astype(str)
    VAL_RUNPHYS = set(zip(_vr.tolist(), _vp.tolist()))
    VAL_RUNS = sorted({r for r, _ in VAL_RUNPHYS})

    def score_df(df):
        Xs, rows = [], []
        dv = df[df["warmup_flag"] == 0]
        for _, g in dv.groupby("identity_id", sort=False):
            if len(g) >= 7:
                Xs.append(np.swapaxes(sliding_window_view(g[COLS29].values.astype(np.float32), 7, axis=0), 1, 2))
                rows.extend(g.index.values[6:])
        rows = np.array(rows, dtype=np.int64)
        ps, pb = np.zeros(len(df)), np.zeros(len(df))
        if len(rows) == 0:
            return ps, pb, rows
        X = np.vstack(Xs)
        X[:, :, :13] = sc.transform(X[:, :, :13].reshape(-1, 13)).reshape(-1, 7, 13)
        X = scale23_24(X)[:, :, COLS26]
        p = model.predict(X, batch_size=8192, verbose=0)
        gate = (df["ss"].values[rows] > df["t_ss"].values[rows]) | (df["bh_score"].values[rows] > df["t_bh"].values[rows])
        ps[rows] = np.where(gate, p[:, 0], 0.0)
        pb[rows] = np.where(gate, p[:, 1], 0.0)
        return ps, pb, rows

    def trust_curves(df, ps, pb):
        pt = 1.0 - (1.0 - ps) * (1.0 - pb)
        tr = np.ones(len(df))
        d = df.assign(_i=np.arange(len(df))).sort_values(["identity_id", "t"], kind="mergesort")
        for _, g in d.groupby("identity_id", sort=False):
            ix = g["_i"].values
            tr[ix] = lfilter([0.3], [1, -0.7], 1.0 - pt[ix], zi=[0.7])[0]
        return tr

    def id_table(df, tr):
        d = df.assign(_tr=tr).sort_values(["identity_id", "t"], kind="mergesort")
        recs = []
        for _, g in d.groupby("identity_id", sort=False):
            recs.append((int(g["y_sybil"].iloc[0]), int(g["y_bh"].iloc[0]), int(g["y_mal"].iloc[0]),
                         g["device_class_true"].iloc[0], float(g["_tr"].min()), g["t"].values, g["_tr"].values))
        return recs

    def eval_recs(recs, theta):
        rows_m = []
        for ys, yb, ym, cls, mn, tt, tr in recs:
            det = mn < theta
            rows_m.append((ys, yb, ym, cls, det, float(tt[np.argmax(tr < theta)] - tt[0]) if det else np.nan))
        d = pd.DataFrame(rows_m, columns=["ys", "yb", "ym", "cls", "det", "delay"])
        h = d[d.ym == 0]

        def f1(pos, neg):
            tp = int(pos.det.sum()); fn = int((~pos.det).sum()); fp = int(neg.det.sum())
            return 2 * tp / (2 * tp + fp + fn) if tp else 0.0

        return dict(
            n_honest=len(h),
            fpr=float(h.det.mean()),
            fpr_L=float(h.loc[h.cls == "L", "det"].mean()) if (h.cls == "L").any() else np.nan,
            sybil_tpr=float(d.loc[d.ys == 1, "det"].mean()),
            bh_tpr=float(d.loc[d.yb == 1, "det"].mean()) if (d.yb == 1).any() else np.nan,
            mal_tpr=float(d.loc[d.ym == 1, "det"].mean()),
            f1_mal=f1(d[d.ym == 1], h),
            f1_sybil=f1(d[d.ys == 1], h),
            delay_median_s=float(d.loc[(d.ym == 1) & d.det, "delay"].median()),
        )

    recs_v, ys_v, yb_v, ss_v, sb_v = [], [], [], [], []
    for rid in VAL_RUNS:
        df = pd.read_parquet(DATA / f"{rid}.parquet")
        df = df[df["phys_id"].astype(str).isin({p for r, p in VAL_RUNPHYS if r == rid})].reset_index(drop=True)
        if len(df) == 0:
            continue
        ps, pb, anc = score_df(df)
        recs_v += id_table(df, trust_curves(df, ps, pb))
        ys_v.append(df["y_sybil"].values[anc]); yb_v.append(df["y_bh"].values[anc]); ss_v.append(ps[anc]); sb_v.append(pb[anc])
    ys_v, yb_v, ss_v, sb_v = map(np.concatenate, (ys_v, yb_v, ss_v, sb_v))

    def tune_th(recs):
        y = np.array([r[2] for r in recs]); mn = np.array([r[4] for r in recs]); best = (-1.0, 0.5)
        for th in np.linspace(0.01, 0.99, 197):
            det = mn < th
            tp = int((det & (y == 1)).sum()); fp = int((det & (y == 0)).sum()); fn = int((~det & (y == 1)).sum())
            p = tp / (tp + fp) if tp + fp else 0.0; r = tp / (tp + fn) if tp + fn else 0.0
            if fbeta(p, r) > best[0]:
                best = (fbeta(p, r), float(th))
        return best[1]

    def tune_tau(y, s):
        best = (-1.0, 0.5)
        for c in np.linspace(0.01, 0.99, 200):
            pr = s >= c; tp = int((pr & (y == 1)).sum()); fp = int((pr & (y == 0)).sum())
            p = tp / (tp + fp) if tp + fp else 0.0; r = tp / max(1, y.sum())
            if fbeta(p, r) > best[0]:
                best = (fbeta(p, r), float(c))
        return best[1]

    theta = tune_th(recs_v)
    tau_S = tune_tau(ys_v, ss_v)
    tau_B = tune_tau(yb_v, sb_v)
    json.dump(dict(theta=theta, tau_S=tau_S, tau_B=tau_B, cols_dropped=["claimed_x", "claimed_y", "dist_to_rsu"]),
              open(OUT / "coord_ablation_thresholds.json", "w"), indent=2)
    log(f"V3-noCoord tuned: theta={theta:.4f}, tau_S={tau_S:.4f}, tau_B={tau_B:.4f}")

    # Evaluate on 10-seed E4 test set
    E4_TEST = [f"s{s:02d}_n150_r20_m1_aMIX_pMIX" for s in [8, 9, 10] + list(range(16, 23))]
    e4_rows = []
    for rid in E4_TEST:
        df = pd.read_parquet(DATA / f"{rid}.parquet")
        ps, pb, anc = score_df(df)
        m = eval_recs(id_table(df, trust_curves(df, ps, pb)), theta)
        ysw, ybw = df["y_sybil"].values[anc], df["y_bh"].values[anc]
        m.update(w_prauc_sybil=float(average_precision_score(ysw, ps[anc])),
                 w_prauc_bh=float(average_precision_score(ybw, pb[anc])),
                 variant="V3-noCoord", run_id=rid, seed=int(rid[1:3]))
        e4_rows.append(m)
    RE4 = pd.DataFrame(e4_rows)
    RE4.to_csv(OUT / "coord_ablation_e4_per_run.csv", index=False)

    # Compare against V3 in E4_detection_per_run.csv
    e4_ref = pd.read_csv(RES / "step14_E4" / "E4_detection_per_run.csv")
    v3 = e4_ref[e4_ref.variant == "V3"].set_index("run_id")
    nc = RE4.set_index("run_id")
    diff = (v3["f1_mal"] - nc["f1_mal"]).dropna()
    _, p_w = wilcoxon(diff) if (diff != 0).any() else (0.0, 1.0)
    summ = []
    for lbl, g in [("V3 (29 inputs)", e4_ref[e4_ref.variant == "V3"]), ("V3-noCoord (26 inputs)", RE4)]:
        rec = dict(variant=lbl, n_seeds=len(g))
        for k in ["f1_mal", "f1_sybil", "sybil_tpr", "bh_tpr", "fpr", "fpr_L", "w_prauc_sybil", "w_prauc_bh", "delay_median_s"]:
            rec[f"{k}_mean"] = float(g[k].mean())
            rec[f"{k}_std"] = float(g[k].std(ddof=1))
        summ.append(rec)
    summ_df = pd.DataFrame(summ)
    summ_df.to_csv(OUT / "coord_ablation_e4_summary.csv", index=False)
    json.dump(dict(mean_diff_V3_minus_noCoord=float(diff.mean()), seeds_V3_better=int((diff > 0).sum()),
                   seeds_noCoord_better=int((diff < 0).sum()), wilcoxon_p=float(p_w)),
              open(OUT / "coord_ablation_e4_comparison.json", "w"), indent=2)
    log(f"V3-noCoord E4 done: F1_mal={RE4.f1_mal.mean():.4f} vs V3={v3.f1_mal.mean():.4f} (diff={diff.mean():+.4f}, p={p_w:.4f})")
    print(summ_df.round(4).to_string(index=False))


if __name__ == "__main__":
    if A.cls_spoof:
        run_cls_spoofing()
    if A.lq_strat:
        run_lq_stratification()
    if A.bilstm_es:
        run_bilstm_early_stopping()
    if A.coord_ablation:
        run_coord_ablation()

