"""Step 14 experiment E4: 2 x 2 ablation (C1 x C2) and drop-one variants. Written by Claude, 2026-11-30. See D14.10.

Guide E4: V0 base (FIX VDF, 23 inputs, one output, router R3), V1 +C1 (CAL, 23, one output, R3), V2 +C2 (FIX, 29, two
outputs, BH gate, P_B in trust, R4), V3 C1+C2 (CAL, 29, two outputs, R4 = the deployed system). Setting N 150, Mix-1,
rho 0.20, mixed attackers, 10 seeds. Drop one at a time from V3: burst ratio, delay deviation, confidence weight,
black-hole gate, P_B in the trust, terminal reward.

Protocol (fair, nothing tuned on test):
  * Test runs: s08-s10 (campaign A test seeds) and NEW seeds s16-s22 (simulated here), N 150, aMIX/pMIX -> 10 seeds.
  * FIX variants: Step 10 rebuilt from the same logs with vdf_method = "FIX" (everything else identical) for all 60
    campaign A runs and the test runs (data/e4/FIX). Training windows = the Step 11 windows with the 11 VDF-dependent
    columns (13-23) replaced; alignment is verified (raw columns and labels must equal the Step 11 arrays).
  * No-confidence-weight variant: Step 10 rebuilt with n_0 -> 1e-9 (w_j = 1, BH score = p_hat); only the BH score and
    its threshold change (gate input), so the V3 model is reused (data/e4/NOW, validation and test runs).
  * Retrained models (V0, V1, V2, V3-noBR, V3-noDD): Step 12 procedure (architecture, loss E35 with the Step 11 class
    weights, Adam 1e-3, batch 256, early stopping on validation mean PR-AUC, patience 3, max 15 epochs, best weights).
    V3 = the deployed model (models/step12_cnn_lstm.keras).
  * Per variant on campaign A validation groups: tau (window F-beta 1.5) and the identity trust threshold theta
    (D12.1 rule, identity F-beta 1.5; label y_sybil for V0/V1 which have no black-hole output, y_mal otherwise).
  * Routing: replay with 500 journeys per test run (same journeys for all variants); V0/V1 -> R3_Base_NoBH (Sybil-only
    blacklist, recomputed with the variant's own tau_S), V2/V3 -> R4_ProposedDQN. Terminal reward: R4 retrained twice
    here with the same seed, with and without the +/-1 terminal reward, both evaluated on V3 detection.
  * Statistics: per test run (10 seeds), paired two-sided Wilcoxon against V3, Holm within each table.

Stages: --sim --build --windows --train --detect --route  (or --all). Each stage resumes (skips finished outputs).
--smoke: tiny plumbing test (no simulation, 1 run each, small training, separate output folders).
"""
from __future__ import annotations
import argparse, copy, json, os, pickle, shutil, sys, time
from pathlib import Path

ap = argparse.ArgumentParser()
for s in ("sim", "build", "windows", "train", "detect", "route", "all", "smoke"):
    ap.add_argument(f"--{s}", action="store_true")
ap.add_argument("--threads", type=int, default=4)
A = ap.parse_args()
if A.all:
    A.sim = A.build = A.windows = A.train = A.detect = A.route = True
for v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "TF_NUM_INTRAOP_THREADS"):
    os.environ[v] = str(A.threads)
os.environ["TF_NUM_INTEROP_THREADS"] = "1"; os.environ["PYTHONHASHSEED"] = "42"

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view
from scipy.signal import lfilter
from scipy.stats import wilcoxon
from sklearn.metrics import average_precision_score

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
DATA, MODELS, LOGS, RES = ROOT / "data", ROOT / "models", ROOT / "logs", ROOT / "results"
TAG = "smoke_" if A.smoke else ""
E4 = DATA / ("e4_smoke" if A.smoke else "e4")
FIXD, NOWD, WIN, EVD = E4 / "FIX", E4 / "NOW", E4 / "win_FIX", E4 / "eval"
OUT = RES / ("step14_E4_smoke" if A.smoke else "step14_E4")
for d in (E4, FIXD, NOWD, WIN, EVD, OUT):
    d.mkdir(parents=True, exist_ok=True)
T0 = time.time()
BETA = 1.5


def log(m):
    print(f"[{time.time() - T0:7.0f}s] {m}", flush=True)


def fbeta(p, r, b=BETA):
    return (1 + b * b) * p * r / (b * b * p + r) if p + r > 0 else 0.0


# ----------------------------------------------------------------------------------------------- runs
from src.step11_windows import get_campaign_a_run_ids
A_RUNS = get_campaign_a_run_ids()
TRAINVAL = [r for r in A_RUNS if int(r[1:3]) < 8]
NEW_SEEDS = list(range(16, 23))
TEST = [f"s{s:02d}_n150_r20_m1_aMIX_pMIX" for s in [8, 9, 10] + NEW_SEEDS]
_vr = np.load(DATA / "val_run_id.npy", allow_pickle=True).astype(str)
_vp = np.load(DATA / "val_phys_id.npy", allow_pickle=True).astype(str)
VAL_RUNPHYS = set(zip(_vr.tolist(), _vp.tolist()))
VAL_SEEDPHYS = {(int(r[1:3]), p) for r, p in VAL_RUNPHYS}
VAL_RUNS = sorted({r for r, _ in VAL_RUNPHYS})
if A.smoke:
    TRAINVAL = [A_RUNS[0]]                      # s01_n050: first run, so window pointers start at 0
    VAL_RUNS = [r for r in VAL_RUNS if r == A_RUNS[0]]
    TEST = ["s08_n150_r20_m1_aMIX_pMIX"]
    NEW_SEEDS = []


def cal_dir(rid):
    return DATA


DIRS = {"CAL": DATA, "FIX": FIXD, "NOW": NOWD}

# ----------------------------------------------------------------------------------------------- variants
ALL29 = list(range(29))
VARIANTS = {
    "V0":        dict(data="FIX", cols=list(range(23)), out=1, gate="ss",  trust="PS", model=f"{TAG}e4_V0.keras", router="R3_Base_NoBH", label="y_sybil"),
    "V1":        dict(data="CAL", cols=list(range(23)), out=1, gate="ss",  trust="PS", model=f"{TAG}e4_V1.keras", router="R3_Base_NoBH", label="y_sybil"),
    "V2":        dict(data="FIX", cols=ALL29,           out=2, gate="e34", trust="PM", model=f"{TAG}e4_V2.keras", router="R4_ProposedDQN", label="y_mal"),
    "V3":        dict(data="CAL", cols=ALL29,           out=2, gate="e34", trust="PM", model="step12_cnn_lstm.keras" if not A.smoke else "smoke_e4_V3.keras", router="R4_ProposedDQN", label="y_mal"),
    "V3-noBR":   dict(data="CAL", cols=[c for c in ALL29 if c != 27], out=2, gate="e34", trust="PM", model=f"{TAG}e4_V3noBR.keras", label="y_mal"),
    "V3-noDD":   dict(data="CAL", cols=[c for c in ALL29 if c != 28], out=2, gate="e34", trust="PM", model=f"{TAG}e4_V3noDD.keras", label="y_mal"),
    "V3-noW":    dict(data="NOW", cols=ALL29, out=2, gate="e34", trust="PM", model="V3", label="y_mal"),
    "V3-noGate": dict(data="CAL", cols=ALL29, out=2, gate="ss",  trust="PM", model="V3", label="y_mal"),
    "V3-noPB":   dict(data="CAL", cols=ALL29, out=2, gate="e34", trust="PS", model="V3", label="y_mal"),
}
TRAINED = ["V0", "V1", "V2", "V3-noBR", "V3-noDD"] + (["V3"] if A.smoke else [])


# ----------------------------------------------------------------------------------------------- stage: sim
def stage_sim():
    from scripts.run_simulation import run_sim
    import scripts.run_campaign_EFG as efg
    cfg = efg.load_config(); ch = efg.compute_config_hash(cfg)
    cc = efg.load_calibration_constants(); fe = efg.build_calibrated_frexp_evaluator(cc)
    for s in NEW_SEEDS:
        rid = f"s{s:02d}_n150_r20_m1_aMIX_pMIX"
        info = dict(run_id=rid, seed=s, N=150, rho=0.20, mix="Mix-1")
        bf = LOGS / rid / "beacons.csv"
        done = bf.is_file() and bf.stat().st_size > 0 and float(pd.read_csv(bf, usecols=["t"])["t"].max()) >= 599.9
        if not done:
            log(f"sim {rid}")
            for attempt in (1, 2):
                res = run_sim(seed=s, n=150, sim_time_s=600.0, rho=0.20, scenario="mixed", mix="Mix-1", p=1.0, run_id=rid)
                if res.get("returncode") == 0:
                    break
                if attempt == 2:
                    raise SystemExit(f"simulation {rid} failed twice")
        efg.build_step10_for_completed_run(run_info=info, cfg=cfg, config_hash=ch, calib_constants=cc, frexp_evaluator=fe)
        log(f"dataset {rid}")


# ----------------------------------------------------------------------------------------------- stage: build
def stage_build():
    import src.step10_dataset as s10
    from src.config_loader import load_config
    from src.vdf_scoring import load_calibration_constants
    from src.black_hole_monitor import build_calibrated_frexp_evaluator
    cfg = load_config(); cc = load_calibration_constants(); fe = build_calibrated_frexp_evaluator(cc)
    orig_l1 = s10.run_layer1_pipeline

    def l1_fix(*a, **k):
        k["vdf_method"] = "FIX"
        return orig_l1(*a, **k)

    # determinism check: rebuilding one CAL dataset must reproduce the stored one
    chk = OUT / "build_determinism_check.json"
    if not chk.is_file():
        rid = TEST[0]
        df = s10.build_step10_dataset_for_run(run_dir=LOGS / rid, cfg=cfg, calibration_constants=cc, frexp_evaluator=fe)
        st = pd.read_parquet(DATA / f"{rid}.parquet")
        cols = ["ss", "t_ss", "vdf_q", "bh_score", "t_bh", "fw_phat", "spatial_score", "vdf_score", "temporal_score"]
        k = ["identity_id", "seq_num"]          # rows with equal t may be stored in a different order; compare by key
        a = df.set_index(k).sort_index(); b = st.set_index(k).sort_index()
        diff = ({c: float(np.nanmax(np.abs(a[c].values.astype(float) - b[c].values.astype(float)))) for c in cols}
                if len(a) == len(b) and (a.index == b.index).all() else {"rows": [len(df), len(st)]})
        json.dump(dict(run=rid, max_abs_diff=diff), open(chk, "w"), indent=2)
        log(f"determinism check {rid}: {diff}")
        if "rows" in diff or max(diff.values()) > 1e-6:
            raise SystemExit("rebuilt CAL dataset differs from the stored one; stop (see build_determinism_check.json)")
    # FIX datasets: all train/val runs + test runs
    s10.run_layer1_pipeline = l1_fix
    for i, rid in enumerate(TRAINVAL + TEST, 1):
        dst = FIXD / f"{rid}.parquet"
        if not dst.is_file():
            df = s10.build_step10_dataset_for_run(run_dir=LOGS / rid, cfg=cfg, calibration_constants=cc, frexp_evaluator=fe)
            df.to_parquet(dst, index=False)
        log(f"FIX {i}/{len(TRAINVAL) + len(TEST)} {rid}")
    s10.run_layer1_pipeline = orig_l1
    # no-confidence-weight datasets: validation + test runs
    cfg_now = copy.deepcopy(cfg); cfg_now["black_hole"]["n_0"] = 1e-9
    for i, rid in enumerate(VAL_RUNS + TEST, 1):
        dst = NOWD / f"{rid}.parquet"
        if not dst.is_file():
            df = s10.build_step10_dataset_for_run(run_dir=LOGS / rid, cfg=cfg_now, calibration_constants=cc, frexp_evaluator=fe)
            df.to_parquet(dst, index=False)
        log(f"NOW {i}/{len(VAL_RUNS) + len(TEST)} {rid}")


# ----------------------------------------------------------------------------------------------- stage: windows
COLS29 = None
def cols29():
    global COLS29
    if COLS29 is None:
        from src.data_dictionary import get_full_29_inputs
        COLS29 = get_full_29_inputs()
    return COLS29


def raw_scaler():
    s = pickle.load(open(DATA / "scaler.pkl", "rb"))
    return s["raw"] if isinstance(s, dict) else s


def d11_cal():
    s = pickle.load(open(DATA / "scaler.pkl", "rb"))
    if isinstance(s, dict) and "vdf_q_mean" in s:
        return {k: s[k] for k in ("vdf_q_mean", "vdf_q_std", "fw_n_obs_mean", "fw_n_obs_std")}
    return dict(vdf_q_mean=1.397341012312541, vdf_q_std=0.9496861170170259, fw_n_obs_mean=14.932168294386672, fw_n_obs_std=12.650703329789728)


def stage_windows():
    """FIX training/validation windows: copy of the Step 11 arrays with columns 13-23 rebuilt from the FIX datasets."""
    done = WIN / "done.json"
    if done.is_file():
        return
    sc = raw_scaler()
    src = {sp: np.load(DATA / f"{sp}_X.npy", mmap_mode="r") for sp in ("train", "val")}
    srcy = {sp: np.load(DATA / f"{sp}_y.npy", mmap_mode="r") for sp in ("train", "val")}
    # counts (smoke: only the included runs)
    out = {}
    if A.smoke:
        cnt = {"train": 0, "val": 0}
        for rid in TRAINVAL:
            d = pd.read_parquet(FIXD / f"{rid}.parquet"); d = d[d.warmup_flag == 0]; seed = int(rid[1:3])
            for (pid, iid), g in d.groupby(["phys_id", "identity_id"]):
                if len(g) >= 7:
                    cnt["val" if (seed, str(pid)) in VAL_SEEDPHYS else "train"] += len(g) - 6
        for sp in cnt:
            out[sp] = np.lib.format.open_memmap(WIN / f"{sp}_X.npy", mode="w+", dtype=np.float32, shape=(cnt[sp], 7, 29))
            out[sp][:] = src[sp][:cnt[sp]]
    else:
        for sp in ("train", "val"):
            log(f"copy {sp}_X.npy")
            shutil.copyfile(DATA / f"{sp}_X.npy", WIN / f"{sp}_X.npy")
            out[sp] = np.load(WIN / f"{sp}_X.npy", mmap_mode="r+")
    ptr = {"train": 0, "val": 0}
    worst_raw = 0.0
    for i, rid in enumerate(TRAINVAL, 1):
        seed = int(rid[1:3])
        d = pd.read_parquet(FIXD / f"{rid}.parquet"); d = d[d["warmup_flag"] == 0]
        for (pid, iid), g in d.groupby(["phys_id", "identity_id"]):
            m = len(g)
            if m < 7:
                continue
            sp = "val" if (seed, str(pid)) in VAL_SEEDPHYS else "train"
            a, b = ptr[sp], ptr[sp] + m - 6
            w = np.swapaxes(sliding_window_view(g[cols29()].values.astype(np.float32), 7, axis=0), 1, 2)
            raw = sc.transform(w[:, :, :13].reshape(-1, 13)).reshape(-1, 7, 13)
            worst_raw = max(worst_raw, float(np.abs(raw - src[sp][a:b, :, :13]).max()))
            ylab = np.column_stack([g["y_sybil"].values[6:], g["y_bh"].values[6:]]).astype(np.int32)
            if not np.array_equal(ylab, srcy[sp][a:b]):
                raise SystemExit(f"label misalignment in {rid} ({sp} {a}:{b})")
            out[sp][a:b, :, 13:24] = w[:, :, 13:24]
            ptr[sp] = b
        if worst_raw > 1e-4:
            raise SystemExit(f"raw-column misalignment in {rid}: max abs diff {worst_raw}")
        log(f"windows {i}/{len(TRAINVAL)} {rid} (max raw diff {worst_raw:.2e})")
    for sp in out:
        if not A.smoke and ptr[sp] != len(out[sp]):
            raise SystemExit(f"window count mismatch {sp}: {ptr[sp]} vs {len(out[sp])}")
        out[sp].flush()
    # D11 statistics for the FIX vdf_q (column 23), same estimator checked on the CAL arrays
    def colstats(X, c, n):
        s = s2 = 0.0; k = 0
        for a in range(0, n, 200000):
            v = np.asarray(X[a:min(n, a + 200000), :, c], dtype=np.float64)
            s += v.sum(); s2 += (v * v).sum(); k += v.size
        mu = s / k; return mu, float(np.sqrt(s2 / k - mu * mu))
    ntr = ptr["train"]
    cal_mu, cal_sd = colstats(src["train"], 23, ntr)
    fix_mu, fix_sd = colstats(out["train"], 23, ntr)
    ref = d11_cal()
    info = dict(vdf_q_mean=fix_mu, vdf_q_std=fix_sd, fw_n_obs_mean=ref["fw_n_obs_mean"], fw_n_obs_std=ref["fw_n_obs_std"])
    json.dump(dict(fix_d11=info, cal_check=dict(recomputed=[cal_mu, cal_sd], stored=[ref["vdf_q_mean"], ref["vdf_q_std"]]),
                   counts=ptr, max_raw_diff=worst_raw), open(done, "w"), indent=2)
    log(f"FIX windows done {ptr}; D11 FIX vdf_q {fix_mu:.4f}/{fix_sd:.4f}; CAL check {cal_mu:.4f}/{cal_sd:.4f} vs stored {ref['vdf_q_mean']:.4f}/{ref['vdf_q_std']:.4f}")


def d11_info(data):
    if data == "FIX":
        return json.load(open(WIN / "done.json"))["fix_d11"]
    return d11_cal()


def scale23_24(X, info):
    X[:, :, 23] = (X[:, :, 23] - info["vdf_q_mean"]) / info["vdf_q_std"]
    X[:, :, 24] = (X[:, :, 24] - info["fw_n_obs_mean"]) / info["fw_n_obs_std"]
    return X


# ----------------------------------------------------------------------------------------------- stage: train
def stage_train():
    import tensorflow as tf, keras
    from src.step12_detector import set_reproducible_seeds
    from keras import layers

    def build_detector_model(input_shape, num_outputs):
        """Exactly the Step 12 architecture (src.step12_detector.build_detector_model), without its parameter-count
        assertion, which only covers the (7, 29) and (7, 23) two-output shapes; checked below for (7, 29, 2)."""
        from src.config_loader import load_config
        c = load_config().get("detector", {})
        inp = layers.Input(shape=input_shape, name="window_input")
        x = layers.Conv1D(int(c.get("conv1d_filters", 64)), int(c.get("conv1d_kernel", 3)), padding="valid", name="conv1d")(inp)
        x = layers.BatchNormalization(name="batch_norm")(x)
        x = layers.MaxPooling1D(pool_size=int(c.get("maxpool_size", 2)), name="maxpool")(x)
        x = layers.Dropout(float(c.get("conv_dropout", 0.3)), name="dropout_conv")(x)
        x = layers.LSTM(int(c.get("lstm_units", 64)), name="lstm")(x)
        x = layers.Dropout(float(c.get("lstm_dropout", 0.3)), name="dropout_lstm")(x)
        x = layers.Dense(int(c.get("dense_units", 32)), activation="relu", name="dense_features")(x)
        out_ = layers.Dense(num_outputs, activation="sigmoid", name="predictions")(x)
        return keras.Model(inputs=inp, outputs=out_, name="vanet_dual_head_detector")
    _chk = build_detector_model((7, 29), 2).count_params()
    _ntr = sum(int(np.prod(w.shape)) for w in build_detector_model((7, 29), 2).trainable_weights)
    if _ntr != 40930:
        raise SystemExit(f"architecture differs from Step 12 (trainable {_ntr} != 40930)")
    cw = json.load(open(DATA / "class_weights.json"))
    oS, oB = float(cw["sybil"]["omega_S"]), float(cw["black_hole"]["omega_B"])
    ytr_all = np.load(DATA / "train_y.npy").astype(np.float32); yv_all = np.load(DATA / "val_y.npy")
    for name in TRAINED:
        V = VARIANTS[name]
        path = MODELS / V["model"]
        if path.is_file():
            log(f"{name}: model exists, skipped"); continue
        set_reproducible_seeds(42)
        src = WIN if V["data"] == "FIX" else DATA
        Xtr = np.load(src / "train_X.npy", mmap_mode="r"); Xv = np.load(src / "val_X.npy", mmap_mode="r")
        ntr, nv = len(Xtr), len(Xv)
        if A.smoke:
            ntr, nv = min(ntr, 3000), min(nv, 2000)
        ytr, yv = ytr_all[:ntr], yv_all[:nv]
        info = d11_info(V["data"]); cols = V["cols"]; out = V["out"]
        Xv_ = scale23_24(np.array(Xv[:nv], dtype=np.float32), info)[:, :, cols]
        model = build_detector_model(input_shape=(7, len(cols)), num_outputs=out)
        eps = 1e-7

        def loss(y_true, y_pred):
            y = tf.cast(y_true, tf.float32); p = tf.clip_by_value(y_pred, eps, 1 - eps)
            l = -(oS * y[:, 0] * tf.math.log(p[:, 0]) + (1 - y[:, 0]) * tf.math.log(1 - p[:, 0]))
            if out == 2:
                l += -(oB * y[:, 1] * tf.math.log(p[:, 1]) + (1 - y[:, 1]) * tf.math.log(1 - p[:, 1]))
            return tf.reduce_mean(l)
        model.compile(optimizer=keras.optimizers.Adam(1e-3), loss=loss)
        order = np.random.default_rng(42).permutation(ntr)

        class Seq(keras.utils.PyDataset):
            def __init__(self): super().__init__()
            def __len__(self): return int(np.ceil(len(order) / 256))
            def __getitem__(self, i):
                ii = np.sort(order[i * 256:(i + 1) * 256])
                return scale23_24(np.array(Xtr[ii], dtype=np.float32), info)[:, :, cols], ytr[ii]

        best, best_w, wait, hist = -1, None, 0, []
        for ep in range(1, 2 if A.smoke else 16):
            h = model.fit(Seq(), epochs=1, verbose=2)
            pv = model.predict(Xv_, batch_size=8192, verbose=0)
            pr = np.mean([average_precision_score(yv[:, j], pv[:, j]) for j in range(out)])
            hist.append(dict(epoch=ep, train_loss=float(h.history["loss"][0]), val_pr_auc_mean=float(pr)))
            log(f"{name} epoch {ep}: val mean PR-AUC {pr:.4f}")
            if pr > best:
                best, best_w, wait = pr, model.get_weights(), 0
            else:
                wait += 1
                if wait >= 3:
                    break
        model.set_weights(best_w); model.save(path)
        pd.DataFrame(hist).to_csv(OUT / f"train_history_{name}.csv", index=False)
        log(f"{name} saved (best val mean PR-AUC {best:.4f})")


# ----------------------------------------------------------------------------------------------- detection helpers
MODEL_CACHE = {}
def get_model(name):
    V = VARIANTS[name]; key = V["model"] if V["model"] != "V3" else VARIANTS["V3"]["model"]
    if key not in MODEL_CACHE:
        import keras
        MODEL_CACHE[key] = keras.models.load_model(MODELS / key, compile=False)
    return MODEL_CACHE[key]


def run_scores(name, df):
    """Row-level P_S, P_B of variant `name` on dataset df (gate applied); window anchors and window probabilities."""
    V = VARIANTS[name]
    sc = raw_scaler(); info = d11_info(V["data"])
    Xs, rows = [], []
    dv = df[df["warmup_flag"] == 0]
    for _, g in dv.groupby("identity_id", sort=False):
        if len(g) >= 7:
            Xs.append(np.swapaxes(sliding_window_view(g[cols29()].values.astype(np.float32), 7, axis=0), 1, 2))
            rows.extend(g.index.values[6:])
    rows = np.array(rows, dtype=np.int64)
    ps = np.zeros(len(df)); pb = np.zeros(len(df))
    if len(rows) == 0:
        return ps, pb, rows, np.zeros((0, 2))
    X = np.vstack(Xs)
    X[:, :, :13] = sc.transform(X[:, :, :13].reshape(-1, 13)).reshape(-1, 7, 13)
    X = scale23_24(X, info)[:, :, V["cols"]]
    p = get_model(name).predict(X, batch_size=8192, verbose=0)
    p2 = np.column_stack([p[:, 0], p[:, 1] if p.shape[1] > 1 else np.zeros(len(p))])
    ss, tss, bh, tbh = (df[c].values[rows] for c in ("ss", "t_ss", "bh_score", "t_bh"))
    gate = (ss > tss) | (bh > tbh) if V["gate"] == "e34" else (ss > tss)
    ps[rows] = np.where(gate, p2[:, 0], 0.0); pb[rows] = np.where(gate, p2[:, 1], 0.0)
    return ps, pb, rows, p2


def trust_curves(name, df, ps, pb):
    V = VARIANTS[name]
    pt = ps if V["trust"] == "PS" else 1 - (1 - ps) * (1 - pb)
    tr = np.ones(len(df))
    d = df.assign(_i=np.arange(len(df))).sort_values(["identity_id", "t"], kind="mergesort")
    for _, g in d.groupby("identity_id", sort=False):
        ix = g["_i"].values
        tr[ix] = lfilter([0.3], [1, -0.7], 1 - pt[ix], zi=[0.7])[0]
    return tr


def identity_table(df, tr):
    d = df.assign(_tr=tr).sort_values(["identity_id", "t"], kind="mergesort")
    recs = []
    for iid, g in d.groupby("identity_id", sort=False):
        recs.append((int(g["y_sybil"].iloc[0]), int(g["y_bh"].iloc[0]), int(g["y_mal"].iloc[0]), g["device_class_true"].iloc[0],
                     float(g["_tr"].min()), g["t"].values, g["_tr"].values))
    return recs


def tune_theta(recs, label):
    j = {"y_sybil": 0, "y_mal": 2}[label]
    y = np.array([r[j] for r in recs]); neg_ok = np.array([r[2] == 0 or r[j] == 1 for r in recs])
    mn = np.array([r[4] for r in recs]); best = (-1, 0.5)
    for th in np.linspace(0.01, 0.99, 197):
        det = mn < th
        tp = (det & (y == 1)).sum(); fp = (det & (y == 0) & neg_ok).sum(); fn = (~det & (y == 1)).sum()
        p = tp / (tp + fp) if tp + fp else 0; r = tp / (tp + fn) if tp + fn else 0
        if fbeta(p, r) > best[0]:
            best = (fbeta(p, r), float(th))
    return best[1]


def tune_tau(y, s):
    best = (-1, 0.5)
    for c in np.linspace(0.01, 0.99, 200):
        pr = s >= c; tp = (pr & (y == 1)).sum(); fp = (pr & (y == 0)).sum()
        p = tp / (tp + fp) if tp + fp else 0; r = tp / max(1, y.sum())
        if fbeta(p, r) > best[0]:
            best = (fbeta(p, r), float(c))
    return best[1]


def load_df(name, rid, val=False):
    V = VARIANTS[name]
    d = pd.read_parquet(DIRS[V["data"]] / f"{rid}.parquet")
    if val:
        d = d[d["phys_id"].astype(str).isin({p for r, p in VAL_RUNPHYS if r == rid})]
    return d.reset_index(drop=True)


def id_metrics(recs, theta):
    rows = []
    for ys, yb, ym, cls, mn, tt, tr in recs:
        det = mn < theta
        rows.append((ys, yb, ym, cls, det, float(tt[np.argmax(tr < theta)] - tt[0]) if det else np.nan))
    d = pd.DataFrame(rows, columns=["ys", "yb", "ym", "cls", "det", "delay"])
    h = d[d.ym == 0]

    def f1(pos, neg):
        tp = (pos.det).sum(); fn = (~pos.det).sum(); fp = (neg.det).sum()
        return 2 * tp / (2 * tp + fp + fn) if tp else 0.0
    out = dict(n_honest=len(h), n_sybil=int((d.ys == 1).sum()), n_bh=int((d.yb == 1).sum()),
               fpr=h.det.mean(), sybil_tpr=d.loc[d.ys == 1, "det"].mean(), bh_tpr=d.loc[d.yb == 1, "det"].mean() if (d.yb == 1).any() else np.nan,
               mal_tpr=d.loc[d.ym == 1, "det"].mean(), f1_mal=f1(d[d.ym == 1], h), f1_sybil=f1(d[d.ys == 1], h),
               delay_median_s=float(d.loc[(d.ym == 1) & d.det, "delay"].median()),
               tp_mal=int((d.det & (d.ym == 1)).sum()), fp=int(h.det.sum()), fn_mal=int((~d.det & (d.ym == 1)).sum()))
    for c in "HML":
        out[f"fpr_{c}"] = h.loc[h.cls == c, "det"].mean() if (h.cls == c).any() else np.nan
    return out


# ----------------------------------------------------------------------------------------------- stage: detect
def stage_detect():
    thr_path = OUT / "E4_thresholds.json"
    thr = json.load(open(thr_path)) if thr_path.is_file() else {}
    rows = []
    for name, V in VARIANTS.items():
        if name not in thr:
            recs, ys, yb, ss_, sb_ = [], [], [], [], []
            for rid in VAL_RUNS:
                df = load_df(name, rid, val=True)
                if len(df) == 0:
                    continue
                ps, pb, anc, p2 = run_scores(name, df)
                recs += identity_table(df, trust_curves(name, df, ps, pb))
                ys.append(df["y_sybil"].values[anc]); yb.append(df["y_bh"].values[anc]); ss_.append(ps[anc]); sb_.append(pb[anc])
            ys, yb, ss_, sb_ = map(np.concatenate, (ys, yb, ss_, sb_))
            thr[name] = dict(theta=tune_theta(recs, V["label"]), tau_S=tune_tau(ys, ss_), tau_B=tune_tau(yb, sb_) if V["out"] == 2 else None,
                             val_identities=len(recs), label=V["label"])
            json.dump(thr, open(thr_path, "w"), indent=2)
            log(f"{name} tuned on validation: {thr[name]}")
        th = thr[name]
        for rid in TEST:
            df = load_df(name, rid)
            ps, pb, anc, p2 = run_scores(name, df)
            tr = trust_curves(name, df, ps, pb)
            m = id_metrics(identity_table(df, tr), th["theta"])
            ysw = df["y_sybil"].values[anc]; ybw = df["y_bh"].values[anc]
            m.update(w_prauc_sybil=average_precision_score(ysw, ps[anc]) if 0 < ysw.sum() < len(ysw) else np.nan,
                     w_prauc_bh=average_precision_score(ybw, pb[anc]) if (V["out"] == 2 and 0 < ybw.sum() < len(ybw)) else np.nan)
            if name == "V3" and df["blacklisted"].notna().any():      # reproduction check against the stored Step 12 output
                blv = (pd.Series(tr < th["theta"]).groupby(df["identity_id"].values).cummax()).values
                m["agree_stored_blacklist"] = float((blv.astype(int) == df["blacklisted"].fillna(0).astype(int).values).mean())
            rows.append(dict(variant=name, run_id=rid, seed=int(rid[1:3]), **m))
            # evaluation copy for the routing replay (main 2x2 variants only)
            if name in ("V0", "V1", "V2", "V3"):
                ev = EVD / name; ev.mkdir(exist_ok=True)
                bl = (pd.Series(tr < th["theta"]).groupby(df["identity_id"].values).cummax().astype(int)).values
                out = df.copy(); out["P_S"] = ps; out["P_B"] = pb; out["P_mal"] = 1 - (1 - ps) * (1 - pb); out["trust"] = tr
                out["blacklisted"] = bl; out.to_parquet(ev / f"{rid}.parquet", index=False)
        log(f"{name} evaluated on {len(TEST)} test runs")
    R = pd.DataFrame(rows); R.to_csv(OUT / "E4_detection_per_run.csv", index=False)
    summarise(R, ["f1_mal", "f1_sybil", "sybil_tpr", "bh_tpr", "fpr", "fpr_L", "w_prauc_sybil", "w_prauc_bh", "delay_median_s"], "E4_detection")


def summarise(R, metrics, stem):
    agg = R.groupby("variant")[metrics].agg(["mean", "std"])
    agg.columns = [f"{a}_{b}" for a, b in agg.columns]
    agg = agg.reindex([v for v in R.variant.unique()])
    agg.to_csv(OUT / f"{stem}_summary.csv")
    ref = R[R.variant == "V3"].set_index("run_id")
    tests = []
    for name in R.variant.unique():
        if name == "V3":
            continue
        x = R[R.variant == name].set_index("run_id")
        for m in metrics[:2]:
            dlt = (x[m] - ref[m]).dropna()
            p = wilcoxon(dlt).pvalue if len(dlt) >= 5 and (dlt != 0).any() else np.nan
            tests.append(dict(variant=name, metric=m, mean_diff_vs_V3=dlt.mean(), better_than_V3=int((dlt > 0).sum()),
                              worse_than_V3=int((dlt < 0).sum()), n=len(dlt), p=p))
    T = pd.DataFrame(tests)
    if len(T):
        for m in T.metric.unique():
            idx = T.index[(T.metric == m) & T.p.notna()]
            order = T.loc[idx, "p"].sort_values().index
            k = len(order); run = 0.0
            for i, j in enumerate(order):
                run = max(run, min(1.0, (k - i) * T.loc[j, "p"])); T.loc[j, "p_holm"] = run
    T.to_csv(OUT / f"{stem}_wilcoxon_vs_V3.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 40):
        print(agg.round(4).to_string()); print(T.round(4).to_string(index=False))


# ----------------------------------------------------------------------------------------------- stage: route
def stage_route():
    import importlib
    import src.step13_routing as sr
    rr = importlib.import_module("scripts.run_step13_routing")
    # evaluate_all_routers has a hard-coded list of all 8 routers (it needs a Q-network for every DQN router); E4
    # evaluates only the router of each system, so the list is taken from models_dict (code otherwise unchanged).
    import inspect, re
    src_f = inspect.getsource(rr.evaluate_all_routers)
    new_f, k = re.subn(r"routers = \[[^\]]*\]", "routers = list(models_dict.keys())", src_f, count=1)
    if k != 1:
        raise SystemExit("could not adapt evaluate_all_routers")
    exec(compile(new_f, "evaluate_all_routers_e4", "exec"), rr.__dict__)
    thr = json.load(open(OUT / "E4_thresholds.json"))
    orig_init = sr.ReplayRunCache.__init__
    STATE = {"dir": DATA, "tau": float(json.load(open(MODELS / "thresholds.json"))["sybil"]["tau_S"])}

    def patched_init(self, run_id, data_dir=None, logs_dir=LOGS):
        orig_init(self, run_id, data_dir=STATE["dir"] if data_dir is None else data_dir, logs_dir=logs_dir)
        if "P_S" in self.df_pq and self.df_pq["P_S"].max() > 0:       # variant's own Sybil threshold for R3_Base
            hit = (self.df_pq["P_S"] >= STATE["tau"]).astype(int)
            self.df_pq["bl_sybil"] = hit.groupby(self.df_pq["identity_id"]).cummax()
    sr.ReplayRunCache.__init__ = patched_init
    if A.smoke:
        STATE["dir"] = EVD / "V0"; c = sr.ReplayRunCache(TEST[0]); log(f"smoke: cache ok, {len(c.df_pq)} rows, bl_sybil {c.df_pq.bl_sybil.mean():.3f}"); return
    import tensorflow as tf
    routers = {}
    # terminal-reward ablation: R4 retrained twice with the same seed, with and without the terminal reward
    for tag, noterm in (("R4_retrained_ref", False), ("R4_retrained_noTerm", True)):
        p = MODELS / f"e4_router_{tag}.keras"
        if not p.is_file():
            STATE["dir"] = DATA; STATE["tau"] = float(json.load(open(MODELS / "thresholds.json"))["sybil"]["tau_S"])
            snaps = []
            for rid in [f"s{s:02d}_n{n:03d}_r20_m1_aMIX_pMIX" for s in range(1, 8) for n in (50, 150, 300)]:
                cache = sr.ReplayRunCache(rid)
                snaps += [sr.TopologySnapshot(cache, t) for t in (120.0, 240.0, 360.0, 480.0)]
            orig_sj = rr.simulate_journey

            def sj_noterm(*a, **k):
                rec = k.get("training_recorder"); res = orig_sj(*a, **k)
                if rec and rec[-1][3]:
                    st, r, nx, dn = rec[-1]; out = res.get("outcome")
                    if st is not None and isinstance(st, str):
                        r = 0.0
                    elif out == "delivered":
                        r -= 1.0
                    elif out in ("lost_channel", "dropped_intentional"):
                        r += 1.0
                    rec[-1] = (st, r, nx, dn)
                return res
            if noterm:
                rr.simulate_journey = sj_noterm
            tf.random.set_seed(rr.TF_SEED)
            m, hist = rr.train_dqn_router("R4_ProposedDQN", 11, snaps, sr.DataFrameSuccessModel(), np.random.default_rng(rr.NP_SEED))
            rr.simulate_journey = orig_sj
            m.save(p); hist.to_csv(OUT / f"router_history_{tag}.csv", index=False)
            log(f"trained {tag}")
        routers[tag] = tf.keras.models.load_model(p, compile=False)
    base = {"R3_Base_NoBH": tf.keras.models.load_model(MODELS / "router_r3_base.keras", compile=False),
            "R4_ProposedDQN": tf.keras.models.load_model(MODELS / "router_r4.keras", compile=False)}
    allj = []
    plan = [(v, VARIANTS[v]["router"], {VARIANTS[v]["router"]: base[VARIANTS[v]["router"]]}) for v in ("V0", "V1", "V2", "V3")]
    plan += [("V3", tag, {"R4_ProposedDQN": routers[tag]}) for tag in routers]
    for v, rname, mdict in plan:
        STATE["dir"] = EVD / v; STATE["tau"] = thr[v]["tau_S"]
        rr.RESULTS_DIR = OUT / f"route_raw_{v}_{rname}"; rr.RESULTS_DIR.mkdir(exist_ok=True)
        dfj, *_ = rr.evaluate_all_routers(models_dict=mdict, test_runs=TEST, clean_runs=[], success_model=sr.DataFrameSuccessModel(),
                                          n_journeys=rr.TEST_JOURNEYS)
        dfj = dfj[dfj["router"] == list(mdict)[0]].copy()
        dfj["variant"] = v; dfj["router_used"] = rname; allj.append(dfj)
        log(f"routing {v} with {rname} done")
    J = pd.concat(allj, ignore_index=True); J.to_csv(OUT / "E4_routing_journeys.csv", index=False)
    per = J.groupby(["variant", "router_used", "run_id"]).agg(pdr=("delivered", "mean"), der=("passed_blackhole", "mean"),
                                                              drops=("intentional_drops", "mean")).reset_index()
    per.to_csv(OUT / "E4_routing_per_run.csv", index=False)
    s = per.groupby(["variant", "router_used"])[["pdr", "der", "drops"]].agg(["mean", "std"])
    s.to_csv(OUT / "E4_routing_summary.csv")
    print(s.round(4).to_string())
    key = per.assign(k=per.variant + "|" + per.router_used).pivot(index="run_id", columns="k", values="pdr")
    tests = []
    ref = "V3|R4_ProposedDQN"
    for k in key.columns:
        if k != ref:
            dlt = key[k] - key[ref]
            tests.append(dict(system=k, pdr_mean_diff_vs_V3=dlt.mean(), better=int((dlt > 0).sum()), worse=int((dlt < 0).sum()),
                              p=wilcoxon(dlt).pvalue if (dlt != 0).any() else np.nan))
    pd.DataFrame(tests).to_csv(OUT / "E4_routing_wilcoxon_vs_V3.csv", index=False)
    print(pd.DataFrame(tests).round(4).to_string(index=False))


if __name__ == "__main__":
    log(f"E4 {'SMOKE ' if A.smoke else ''}train/val runs {len(TRAINVAL)}, validation runs {len(VAL_RUNS)}, test runs {TEST}")
    if A.sim and not A.smoke:
        stage_sim()
    if A.build:
        stage_build()
    if A.windows:
        stage_windows()
    if A.train:
        stage_train()
    if A.detect:
        stage_detect()
    if A.route:
        stage_route()
    log("finished")
