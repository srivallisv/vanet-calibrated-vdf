"""Step 14 Part B (rebuilt by Claude, 2026-11-28): fair comparison with external baselines.

Protocol (documented for the paper, see docs/decisions.md D14.3):
  * Data: campaign A windows of Step 11 (train = seeds 1-7 train groups, val = seeds 1-7
    validation groups, test = seeds 8-10). Every method scores EVERY validation and test
    window on its own; no method borrows the Layer-1 gate or the calibrated VDF score of
    the proposed pipeline, except the row explicitly labelled "Proposed (pipeline)".
  * Learned baselines are trained on the same 2,167,800 training windows as the proposed
    CNN-LSTM (GBDT on the flattened 7x29 window; VeMisNet-style Bi-LSTM on the 8 kinematic
    inputs, 1 epoch like the selected CNN-LSTM epoch; random forest on the forwarding inputs).
  * Thresholds: window threshold tau (max F-beta, beta 1.5, on validation windows) and the
    identity blacklist threshold theta of the D12.1 trust rule (max identity F-beta on the
    validation identities) are tuned per method and per target. Test seeds are used once.
  * Targets: Sybil table (label y_sybil), black-hole table (label y_bh), full-system table
    (label y_mal, score 1-(1-P_S)(1-P_B)), so each baseline is judged on what it detects.
  * Identity level: trust T(0)=1, T <- 0.7 T + 0.3 (1 - p) over every beacon row of the
    identity after warm-up (rows that are not window anchors have p = 0), blacklisted when
    T < theta; delay from the identity's first row.
  * Statistics: identity-level F1 per test run (18 runs), paired two-sided Wilcoxon against
    "Proposed (standalone)", Holm correction within each table; seed mean +- std and 95% CI.

Usage: python scripts/step14_partB_fair.py [--quick] [--skip-tf] [--threads 4]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--quick", action="store_true", help="small subset for a smoke test")
ap.add_argument("--skip-tf", action="store_true", help="skip TensorFlow models (smoke test only)")
ap.add_argument("--threads", type=int, default=4)
ap.add_argument("--out-suffix", default="")
ARGS = ap.parse_args()
for v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "TF_NUM_INTRAOP_THREADS"):
    os.environ[v] = str(ARGS.threads)
os.environ["TF_NUM_INTEROP_THREADS"] = "1"
os.environ["PYTHONHASHSEED"] = "42"

import numpy as np
import pandas as pd
from scipy.signal import lfilter
from scipy.stats import wilcoxon, t as t_dist
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.metrics import roc_auc_score, average_precision_score

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
DATA = ROOT / "data"
RES = ROOT / "results"
MODELS = ROOT / "models"
BETA = 1.5
KIN = [0, 1, 2, 3, 4, 7, 8, 9]          # claimed x, y, speed, accel, heading, beacon_interval, pos_jump, heading_change
FWD = [24, 25, 26, 27, 28]              # fw_n_obs, fw_FR, fw_phat, fw_BR, fw_DD
SEED = 42
rng = np.random.default_rng(SEED)
T0 = time.time()
LOG = []


def log(msg):
    line = f"[{time.time() - T0:7.0f}s] {msg}"
    print(line, flush=True)
    LOG.append(line)


def fbeta(p, r, b=BETA):
    return (1 + b * b) * p * r / (b * b * p + r) if (p + r) > 0 else 0.0


def prf(tp, fp, fn, tn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    fpr = fp / (fp + tn) if fp + tn else 0.0
    return p, r, f1, fbeta(p, r), fpr


def tune_tau(y, s):
    """Threshold maximising F-beta on validation scores (candidate = score quantiles)."""
    y = np.asarray(y).astype(int); s = np.asarray(s, dtype=np.float64)
    cands = np.unique(np.quantile(s, np.linspace(0, 1, 401)))
    best = (-1.0, 0.5)
    pos = y.sum()
    for c in cands:
        pred = s >= c
        tp = int((pred & (y == 1)).sum()); fp = int((pred & (y == 0)).sum())
        p = tp / (tp + fp) if tp + fp else 0.0
        r = tp / pos if pos else 0.0
        fb = fbeta(p, r)
        if fb > best[0]:
            best = (fb, float(c))
    return best[1]


def window_metrics(y, s, tau):
    y = np.asarray(y).astype(int); s = np.asarray(s, dtype=np.float64)
    pred = s >= tau
    tp = int((pred & (y == 1)).sum()); fp = int((pred & (y == 0)).sum())
    fn = int((~pred & (y == 1)).sum()); tn = int((~pred & (y == 0)).sum())
    p, r, f1, fb, fpr = prf(tp, fp, fn, tn)
    try:
        roc = roc_auc_score(y, s); pr = average_precision_score(y, s)
    except ValueError:
        roc = pr = float("nan")
    return dict(win_tau=tau, win_prec=p, win_rec=r, win_f1=f1, win_fbeta=fb, win_fpr=fpr,
                win_roc_auc=roc, win_pr_auc=pr)


# ----------------------------------------------------------------------------- data
def load_split(name, mmap=False):
    X = np.load(DATA / f"{name}_X.npy", mmap_mode="r" if mmap else None)
    meta = {k: np.load(DATA / f"{name}_{k}.npy", allow_pickle=True)
            for k in ("y", "run_id", "identity_id", "phys_id", "t", "gated", "bh_score", "seed")}
    return X, meta


def d11(X):
    from src.step11_windows import apply_d11_scaling
    return apply_d11_scaling(np.array(X, dtype=np.float32, copy=True))


log("loading validation and test windows")
Xv_raw, MV = load_split("val")
Xt_raw, MT = load_split("test")
if ARGS.quick:
    keep_runs_v = sorted(set(MV["run_id"].tolist()))[:4]
    keep_runs_t = sorted(set(MT["run_id"].tolist()))[:3]
    mv = np.isin(MV["run_id"], keep_runs_v); mt = np.isin(MT["run_id"], keep_runs_t)
    Xv_raw = Xv_raw[mv]; MV = {k: v[mv] for k, v in MV.items()}
    Xt_raw = Xt_raw[mt]; MT = {k: v[mt] for k, v in MT.items()}
Xv = d11(Xv_raw); Xt = d11(Xt_raw)
del Xv_raw, Xt_raw
VAL_RUNS = sorted(set(MV["run_id"].tolist())); TEST_RUNS = sorted(set(MT["run_id"].tolist()))
log(f"val windows {len(Xv):,} in {len(VAL_RUNS)} runs; test windows {len(Xt):,} in {len(TEST_RUNS)} runs")

# per-run parquet tables (rows after warm-up = every beacon row of Step 10)
COLS = ["run_id", "seed", "N", "t", "phys_id", "identity_id", "rsu_id", "warmup_flag", "scenario",
        "y_sybil", "y_bh", "y_mal", "claimed_x", "claimed_y", "rssi_dbm", "rsu_density"]
RUNDF = {}
for rid in VAL_RUNS + TEST_RUNS:
    d = pd.read_parquet(DATA / f"{rid}.parquet", columns=COLS)
    d = d.sort_values(["identity_id", "t"], kind="mergesort").reset_index(drop=True)
    d["tk"] = np.round(d["t"].values, 3)
    RUNDF[rid] = d
log("loaded run tables")

# validation identities = identities of the validation physical groups (seed, phys_id)
VAL_GROUPS = set(zip(MV["run_id"].tolist(), MV["phys_id"].astype(str).tolist()))


def window_rows(meta, runs):
    """Map each window (run, identity, t) to its row index in RUNDF[run]."""
    idx = np.full(len(meta["t"]), -1, dtype=np.int64)
    for rid in runs:
        m = np.where(meta["run_id"] == rid)[0]
        if len(m) == 0:
            continue
        d = RUNDF[rid]
        key = pd.DataFrame({"identity_id": meta["identity_id"][m], "tk": np.round(meta["t"][m].astype(np.float64), 3), "w": m})
        j = key.merge(d.reset_index()[["index", "identity_id", "tk"]], on=["identity_id", "tk"], how="left")
        if j["index"].isna().any():
            # float32 rounding: fall back to nearest time within the identity
            miss = j["index"].isna().values
            for wi, (iid, tk) in zip(j["w"].values[miss], zip(j["identity_id"].values[miss], j["tk"].values[miss])):
                g = d.index[d["identity_id"].values == iid]
                k = g[np.argmin(np.abs(d.loc[g, "t"].values - tk))]
                idx[wi] = k
        ok = ~j["index"].isna().values
        idx[j["w"].values[ok]] = j["index"].values[ok].astype(np.int64)
    assert (idx >= 0).all(), "unmapped windows"
    return idx


ROW_V = window_rows(MV, VAL_RUNS)
ROW_T = window_rows(MT, TEST_RUNS)
log("mapped windows to beacon rows")

# ----------------------------------------------------------------------------- methods
SCORES = {}   # name -> {"val": {"S": arr|None, "B": arr|None}, "test": {...}, "note": str}


def add(name, vS, vB, tS, tB, note):
    SCORES[name] = {"val": {"S": vS, "B": vB}, "test": {"S": tS, "B": tB}, "note": note}
    log(f"scored: {name}")


def predict_keras(model, X, bs=8192):
    return model.predict(X, batch_size=bs, verbose=0)


if not ARGS.skip_tf:
    import tensorflow as tf
    tf.random.set_seed(SEED)
    cnn = tf.keras.models.load_model(MODELS / "step12_cnn_lstm.keras", compile=False)
    pv = predict_keras(cnn, Xv); pt = predict_keras(cnn, Xt)
    add("Proposed (standalone)", pv[:, 0], pv[:, 1], pt[:, 0], pt[:, 1],
        "Step 12 CNN-LSTM on every window (no Layer-1 gate)")
    gv = MV["gated"].astype(bool); gt = MT["gated"].astype(bool)
    add("Proposed (pipeline)", np.where(gv, pv[:, 0], 0), np.where(gv, pv[:, 1], 0),
        np.where(gt, pt[:, 0], 0), np.where(gt, pt[:, 1], 0),
        "Step 12 pipeline: CNN-LSTM only on windows passing the E34 gate (as in D12.1)")

# training data (memory-mapped)
Xtr_m = np.load(DATA / "train_X.npy", mmap_mode="r")
ytr = np.load(DATA / "train_y.npy")
n_train = len(ytr)
if ARGS.quick:
    sel = np.sort(rng.choice(n_train, 60000, replace=False))
else:
    sel = np.arange(n_train)
TRAIN_NOTE = f"{len(sel):,} training windows"


def train_rows(cols_fn, chunk=200000):
    """Materialise selected training rows through cols_fn in chunks (keeps RAM bounded)."""
    parts = []
    for a in range(0, len(sel), chunk):
        blk = d11(Xtr_m[sel[a:a + chunk]])
        parts.append(cols_fn(blk))
    return np.concatenate(parts)


# GBDT on flattened 7x29 windows (both heads)
log("GBDT: building flattened training matrix")
try:
    Ftr = train_rows(lambda b: b.reshape(len(b), -1).astype(np.float32))
    gb_note = f"GBDT (HistGradientBoosting) on flattened 7x29 windows, {TRAIN_NOTE}"
except MemoryError:
    sel_gb = np.sort(rng.choice(n_train, 1_000_000, replace=False))
    Ftr = np.concatenate([d11(Xtr_m[sel_gb[a:a + 200000]]).reshape(-1, 203) for a in range(0, len(sel_gb), 200000)])
    gb_note = "GBDT on flattened windows, 1,000,000 training windows (MemoryError fallback)"
ysel = ytr[sel] if len(Ftr) == len(sel) else ytr[sel_gb]
gbS = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.1, max_leaf_nodes=63, early_stopping=False, random_state=SEED)
gbB = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.1, max_leaf_nodes=63, early_stopping=False, random_state=SEED)
gbS.fit(Ftr, ysel[:, 0]); log("GBDT Sybil head trained")
gbB.fit(Ftr, ysel[:, 1]); log("GBDT black-hole head trained")
del Ftr
Fv = Xv.reshape(len(Xv), -1); Ft = Xt.reshape(len(Xt), -1)
add("GBDT (7x29 flattened)", gbS.predict_proba(Fv)[:, 1], gbB.predict_proba(Fv)[:, 1],
    gbS.predict_proba(Ft)[:, 1], gbB.predict_proba(Ft)[:, 1], gb_note + " (same 29 inputs as proposed)")
del Fv, Ft

# Random forest on forwarding inputs (Canh & HoangVan 2024 style), black-hole head
log("RF on forwarding inputs")
Rtr = train_rows(lambda b: b[:, -1, FWD].astype(np.float32))
rf = RandomForestClassifier(n_estimators=100, max_depth=12, min_samples_leaf=20, n_jobs=ARGS.threads, random_state=SEED)
rf.fit(Rtr, ytr[sel, 1]); del Rtr
add("Classical ML on forwarding features (RF)", None, rf.predict_proba(Xv[:, -1, FWD])[:, 1],
    None, rf.predict_proba(Xt[:, -1, FWD])[:, 1], f"random forest on fw_n_obs, fw_FR, fw_phat, fw_BR, fw_DD of the last beacon, {TRAIN_NOTE}")

# VeMisNet-style Bi-LSTM on kinematic inputs (both heads)
if not ARGS.skip_tf:
    log("VeMisNet-style Bi-LSTM")
    from tensorflow.keras import layers, models
    ws, wb = (json.load(open(DATA / "class_weights.json"))[k] for k in ("sybil", "black_hole"))
    om_s, om_b = float(ws["omega_S"]), float(wb["omega_B"])

    def wbce(y_true, y_pred):
        e = 1e-7; y_pred = tf.clip_by_value(y_pred, e, 1 - e); y_true = tf.cast(y_true, y_pred.dtype)
        ls = -(om_s * y_true[:, 0] * tf.math.log(y_pred[:, 0]) + (1 - y_true[:, 0]) * tf.math.log(1 - y_pred[:, 0]))
        lb = -(om_b * y_true[:, 1] * tf.math.log(y_pred[:, 1]) + (1 - y_true[:, 1]) * tf.math.log(1 - y_pred[:, 1]))
        return tf.reduce_mean(ls + lb)

    inp = layers.Input(shape=(7, len(KIN)))
    h = layers.Bidirectional(layers.LSTM(64))(inp)
    h = layers.Dropout(0.3)(h); h = layers.Dense(32, activation="relu")(h)
    vm = models.Model(inp, layers.Dense(2, activation="sigmoid")(h))
    vm.compile(optimizer=tf.keras.optimizers.Adam(1e-3), loss=wbce)
    order = rng.permutation(len(sel))

    class Seq(tf.keras.utils.Sequence):
        def __len__(self):
            return int(np.ceil(len(order) / 256))

        def __getitem__(self, i):
            ii = np.sort(sel[order[i * 256:(i + 1) * 256]])
            return d11(Xtr_m[ii])[:, :, KIN], ytr[ii].astype(np.float32)

    vm.fit(Seq(), epochs=1, verbose=2)
    vm.save(MODELS / "baseline_vemisnet_fair.keras")
    qv = predict_keras(vm, Xv[:, :, KIN]); qt = predict_keras(vm, Xt[:, :, KIN])
    add("VeMisNet-style Bi-LSTM", qv[:, 0], qv[:, 1], qt[:, 0], qt[:, 1],
        f"Bi-LSTM(64) on 8 kinematic inputs, 1 epoch, E35 class weights, {TRAIN_NOTE}")

# Classic watchdog (no link-quality correction): score = 1 - forwarding ratio
fr_v = np.clip(Xv[:, -1, 25], 0, 1); fr_t = np.clip(Xt[:, -1, 25], 0, 1)
add("Classic watchdog (1 - FR)", None, 1 - fr_v, None, 1 - fr_t, "Marti et al. style: shortfall of the raw forwarding ratio, no LQ correction")

# Step 9 heuristic black-hole score
add("Step 9 BH_score (heuristic)", None, MV["bh_score"].astype(np.float64), None, MT["bh_score"].astype(np.float64),
    "E30 black-hole score with the D9.1 calibrated expectation (part of our C2, shown for reference)")


# Voiceprint (Yao et al.): DTW between z-normalised RSSI series of identities heard by the same RSU
def dtw_matrix(Z):
    """All-pairs DTW (L1 local cost) between equal-length rows of Z, vectorised. Returns n x n."""
    n, L = Z.shape
    C = np.abs(Z[:, None, :, None] - Z[None, :, None, :])          # n,n,L,L
    D = np.full((n, n, L + 1, L + 1), np.inf, dtype=np.float32)
    D[:, :, 0, 0] = 0
    for i in range(1, L + 1):
        for j in range(1, L + 1):
            D[:, :, i, j] = C[:, :, i - 1, j - 1] + np.minimum(np.minimum(D[:, :, i - 1, j], D[:, :, i, j - 1]), D[:, :, i - 1, j - 1])
    M = D[:, :, L, L]
    np.fill_diagonal(M, np.inf)
    return M


def pair_min_distance(rid, kind):
    """Per beacon row: min distance to any other identity at the same (second, RSU) [voiceprint]
    or same second [trajectory]; NaN where the identity has < 7 rows so far. Also returns
    the density used by Voiceprint's threshold."""
    d = RUNDF[rid]
    dmin = np.full(len(d), np.nan, dtype=np.float32)
    feats = {}
    valid = d["warmup_flag"].values == 0
    for iid, g in d[valid].groupby("identity_id", sort=False):
        if len(g) < 7:
            continue
        ix = g.index.values
        if kind == "vp":
            r = g["rssi_dbm"].values.astype(np.float32)
            for k in range(6, len(g)):
                s = r[k - 6:k + 1]; feats[ix[k]] = (s - s.mean()) / (s.std() + 1e-3)
        else:
            xy = g[["claimed_x", "claimed_y"]].values.astype(np.float32)
            for k in range(6, len(g)):
                feats[ix[k]] = xy[k - 6:k + 1]
    rows = np.array(sorted(feats.keys()))
    if len(rows) == 0:
        return dmin
    sec = np.round(d["t"].values[rows]).astype(int)
    key = sec * 10 + d["rsu_id"].values[rows].astype(int) if kind == "vp" else sec
    for kv in np.unique(key):
        grp = rows[key == kv]
        if len(grp) < 2:
            continue
        if kind == "vp":
            Z = np.stack([feats[r] for r in grp]).astype(np.float32)
            M = dtw_matrix(Z)
        else:
            P = np.stack([feats[r] for r in grp])                       # n,7,2
            M = np.sqrt(((P[:, None] - P[None]) ** 2).sum(-1)).max(-1)  # max point-wise distance (aligned discrete Frechet bound)
            np.fill_diagonal(M, np.inf)
        dmin[grp] = M.min(1)
    return dmin


def per_window(arr_by_run, meta, rows):
    out = np.zeros(len(rows), dtype=np.float64)
    for rid, a in arr_by_run.items():
        m = meta["run_id"] == rid
        out[m] = a[rows[m]]
    return out


log("Voiceprint and trajectory distances")
VP = {rid: pair_min_distance(rid, "vp") for rid in VAL_RUNS + TEST_RUNS}
TR = {rid: pair_min_distance(rid, "tr") for rid in VAL_RUNS + TEST_RUNS}
vp_v = per_window(VP, MV, ROW_V); vp_t = per_window(VP, MT, ROW_T)
tr_v = per_window(TR, MV, ROW_V); tr_t = per_window(TR, MT, ROW_T)
den_v = per_window({r: RUNDF[r]["rsu_density"].values for r in VAL_RUNS}, MV, ROW_V)
den_t = per_window({r: RUNDF[r]["rsu_density"].values for r in TEST_RUNS}, MT, ROW_T)
ysv = MV["y"][:, 0]
# Voiceprint threshold tau(den) = k*den + b fitted on validation windows (paper: LDA; here F-beta grid)
best = (-1, 0.0, 1.0)
fin = np.isfinite(vp_v)
for b in np.quantile(vp_v[fin], np.linspace(0.01, 0.6, 60)):
    for k in np.linspace(-2.0, 2.0, 21) * float(np.nanstd(vp_v[fin])):
        pred = fin & (vp_v <= k * den_v + b)
        tp = int((pred & (ysv == 1)).sum()); fp = int((pred & (ysv == 0)).sum())
        p = tp / (tp + fp) if tp + fp else 0; r = tp / max(1, ysv.sum())
        if fbeta(p, r) > best[0]:
            best = (fbeta(p, r), k, b)
_, VK, VB = best


def vp_score(dm, den):
    s = np.where(np.isfinite(dm), np.exp(-(dm / (VK * den + VB + 1e-6))), 0.0)
    return np.clip(s, 0, 1)


add("Voiceprint (RSSI-DTW)", vp_score(vp_v, den_v), None, vp_score(vp_t, den_t), None,
    f"DTW on z-normalised 7-beacon RSSI series per (second, RSU); tau = {VK:.4f}*density + {VB:.4f} fitted on validation; score exp(-d/tau)")
# Trajectory clustering (Baza et al. / Khan et al.): identities whose claimed trajectories overlap within eps
EPS = [5, 10, 15, 20, 30, 40, 60, 80, 100, 150]   # extended 2026-12-01 (D14.11): eps* hit the old 60 m edge
best = (-1, 20)
for e in EPS:
    pred = np.isfinite(tr_v) & (tr_v <= e)
    tp = int((pred & (ysv == 1)).sum()); fp = int((pred & (ysv == 0)).sum())
    p = tp / (tp + fp) if tp + fp else 0; r = tp / max(1, ysv.sum())
    if fbeta(p, r) > best[0]:
        best = (fbeta(p, r), e)
EPS_STAR = best[1]
tr_score = lambda dm: np.where(np.isfinite(dm), np.exp(-dm / EPS_STAR), 0.0)
add("Trajectory clustering (PoW+location)", tr_score(tr_v), None, tr_score(tr_t), None,
    f"min max-pointwise distance between claimed 7-beacon trajectories at the same second; eps* = {EPS_STAR} m on validation (DBSCAN MinPts=2 equivalent)")


# ----------------------------------------------------------------------------- identity evaluation
def identity_table(runs, meta, rows, score, label, val_filter):
    """Per identity: label, min trust, first crossing time per theta (computed later)."""
    recs = []
    for rid in runs:
        d = RUNDF[rid]
        p = np.zeros(len(d), dtype=np.float64)
        m = meta["run_id"] == rid
        p[rows[m]] = score[m]
        p = np.nan_to_num(p)
        for iid, g in d.groupby("identity_id", sort=False):
            if val_filter and (rid, str(g["phys_id"].iloc[0])) not in VAL_GROUPS:
                continue
            ix = g.index.values
            x = 1.0 - p[ix]
            tr = lfilter([0.3], [1, -0.7], x, zi=[0.7])[0]      # T_n = 0.7 T_{n-1} + 0.3 x_n, T_{-1} = 1
            recs.append((rid, int(g["seed"].iloc[0]), int(g["N"].iloc[0]), iid, int(g[label].iloc[0]),
                         float(tr.min()), g["t"].values, tr))
    return recs


def tune_theta(recs):
    y = np.array([r[4] for r in recs]); mt = np.array([r[5] for r in recs])
    best = (-1, 0.5)
    for th in np.linspace(0.01, 0.99, 197):
        det = mt < th
        tp = int((det & (y == 1)).sum()); fp = int((det & (y == 0)).sum()); fn = int((~det & (y == 1)).sum())
        p = tp / (tp + fp) if tp + fp else 0; r = tp / (tp + fn) if tp + fn else 0
        if fbeta(p, r) > best[0]:
            best = (fbeta(p, r), float(th))
    return best[1]


def identity_eval(recs, theta):
    rows = []
    for rid, seed, N, iid, y, mn, tt, tr in recs:
        det = mn < theta
        delay = float(tt[np.argmax(tr < theta)] - tt[0]) if det else np.nan
        rows.append((rid, seed, N, y, det, delay))
    df = pd.DataFrame(rows, columns=["run_id", "seed", "N", "y", "det", "delay"])

    def summ(g):
        tp = int((g.det & (g.y == 1)).sum()); fp = int((g.det & (g.y == 0)).sum())
        fn = int((~g.det & (g.y == 1)).sum()); tn = int((~g.det & (g.y == 0)).sum())
        return prf(tp, fp, fn, tn), (tp, fp, fn, tn)

    (p, r, f1, fb, fpr), cm = summ(df)
    dl = df.loc[df.det & (df.y == 1), "delay"].dropna()
    per_run = {rid: summ(g)[0][2] for rid, g in df.groupby("run_id")}
    per_seed = [summ(g)[0][2] for _, g in df.groupby("seed")]
    return dict(id_theta=theta, id_prec=p, id_tpr=r, id_f1=f1, id_fbeta=fb, id_fpr=fpr,
                id_tp=cm[0], id_fp=cm[1], id_fn=cm[2], id_tn=cm[3],
                id_delay_median_s=float(dl.median()) if len(dl) else np.nan,
                id_delay_p90_s=float(dl.quantile(0.9)) if len(dl) else np.nan), per_run, per_seed


def holm(pvals):
    order = np.argsort(pvals); m = len(pvals); adj = np.empty(m); run = 0.0
    for k, i in enumerate(order):
        run = max(run, min(1.0, (m - k) * pvals[i])); adj[i] = run
    return adj


TABLES = {
    "sybil": dict(label="y_sybil", col=0, head="S",
                  methods=["Proposed (standalone)", "Proposed (pipeline)", "GBDT (7x29 flattened)", "VeMisNet-style Bi-LSTM",
                           "Voiceprint (RSSI-DTW)", "Trajectory clustering (PoW+location)"]),
    "blackhole": dict(label="y_bh", col=1, head="B",
                      methods=["Proposed (standalone)", "Proposed (pipeline)", "GBDT (7x29 flattened)", "VeMisNet-style Bi-LSTM",
                               "Classical ML on forwarding features (RF)", "Classic watchdog (1 - FR)", "Step 9 BH_score (heuristic)"]),
    "full": dict(label="y_mal", col=None, head="M",
                 methods=["Proposed (standalone)", "Proposed (pipeline)", "GBDT (7x29 flattened)", "VeMisNet-style Bi-LSTM"]),
}


def get_score(name, split, head):
    s = SCORES[name][split]
    if head == "M":
        if s["S"] is None or s["B"] is None:
            return None
        return 1 - (1 - np.asarray(s["S"])) * (1 - np.asarray(s["B"]))
    return None if s[head] is None else np.asarray(s[head], dtype=np.float64)


SUMMARY = {"protocol": __doc__, "voiceprint": {"k": VK, "b": VB}, "trajectory_eps_m": EPS_STAR, "notes": {}}
suffix = ARGS.out_suffix + ("_quick" if ARGS.quick else "")
for tname, cfg in TABLES.items():
    rows, runf1 = [], {}
    yv = MV["y"][:, cfg["col"]] if cfg["col"] is not None else MV["y"].max(1)
    yt = MT["y"][:, cfg["col"]] if cfg["col"] is not None else MT["y"].max(1)
    for name in cfg["methods"]:
        if name not in SCORES:
            continue
        sv, st = get_score(name, "val", cfg["head"]), get_score(name, "test", cfg["head"])
        if sv is None:
            continue
        tau = tune_tau(yv, sv)
        wm = window_metrics(yt, st, tau)
        theta = tune_theta(identity_table(VAL_RUNS, MV, ROW_V, sv, cfg["label"], True))
        im, per_run, per_seed = identity_eval(identity_table(TEST_RUNS, MT, ROW_T, st, cfg["label"], False), theta)
        sd = np.std(per_seed, ddof=1) if len(per_seed) > 1 else np.nan
        half = t_dist.ppf(0.975, len(per_seed) - 1) * sd / np.sqrt(len(per_seed)) if len(per_seed) > 1 else np.nan
        rows.append(dict(table=tname, method=name, **wm, **im, seed_f1_mean=float(np.mean(per_seed)), seed_f1_std=float(sd),
                         seed_f1_ci95_low=float(np.mean(per_seed) - half), seed_f1_ci95_high=float(np.mean(per_seed) + half),
                         run_f1_mean=float(np.mean(list(per_run.values()))), note=SCORES[name]["note"]))
        runf1[name] = per_run
        log(f"[{tname}] {name}: win F1 {wm['win_f1']:.4f} PR-AUC {wm['win_pr_auc']:.4f} | id F1 {im['id_f1']:.4f} FPR {im['id_fpr']:.4f} theta {theta:.3f}")
    T = pd.DataFrame(rows)
    T.to_csv(RES / f"step14B_{tname}{suffix}.csv", index=False)
    pd.DataFrame([dict(table=tname, method=m, run_id=r, f1=v) for m, pr in runf1.items() for r, v in pr.items()]).to_csv(
        RES / f"step14B_{tname}_per_run{suffix}.csv", index=False)          # D17.3: per-run F1 for the seed-clustered bootstrap
    ref = "Proposed (standalone)"
    st_rows, ps = [], []
    if ref in runf1:
        for name, pr in runf1.items():
            if name == ref:
                continue
            common = sorted(set(pr) & set(runf1[ref]))
            a = np.array([runf1[ref][r] for r in common]); b = np.array([pr[r] for r in common])
            try:
                w, p = wilcoxon(a, b, alternative="two-sided")
            except ValueError:
                w, p = np.nan, 1.0
            st_rows.append(dict(table=tname, reference=ref, method=name, n_runs=len(common), ref_run_f1_mean=a.mean(),
                                method_run_f1_mean=b.mean(), diff=a.mean() - b.mean(), ref_wins=int((a > b).sum()),
                                wilcoxon_W=w, p_value=p))
            ps.append(p)
        if st_rows:
            adj = holm(np.array(ps))
            for r, pa in zip(st_rows, adj):
                r["p_holm"] = pa; r["significant_0.05_holm"] = bool(pa < 0.05)
        pd.DataFrame(st_rows).to_csv(RES / f"step14B_{tname}_wilcoxon{suffix}.csv", index=False)

SUMMARY["log"] = LOG
json.dump(SUMMARY, open(RES / f"step14B_summary{suffix}.json", "w"), indent=2, default=str)
log("done")
