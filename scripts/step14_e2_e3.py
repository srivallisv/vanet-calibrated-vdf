"""Step 14 experiments E2 (black-hole detection) and E3 (routing under attack) on campaigns C and D.
Written by Claude, 2026-11-28. See docs/decisions.md D14.3/D14.4.

Design
  * Data files in data/ and data/manifest.csv are NOT modified (job 04 may still be writing).
    The Step 12 pipeline (same function update_single_run_dataset, same model, tau_S, tau_B,
    theta = 0.245) is applied to a COPY of each campaign C/D dataset in data/eval_CD/, so the
    routing replay (Step 13 ReplayRunCache) can read predictions, trust and blacklist.
  * E2 detectors (Guide Step 14): D1 fixed threshold 0.5 on the E30 BH score; D2 Layer 1 only
    (suspicion score SS vs T_ss); D3 the CNN-LSTM with the 23 base inputs and two outputs, gated
    by SS only (it cannot see forwarding); D4 the proposed pipeline (29 inputs, E34 gate, P_B).
    Window thresholds and the identity threshold theta (D12.1 trust rule) are tuned on the
    campaign A validation identities for the label y_bh; campaign C (seeds 11-15) is used once.
  * E3: the trained Step 13 routers (no retraining) on the E3 grid of campaign C
    (S2/S3, rho 0.10/0.20/0.30, p 0.5/1.0, seeds 11-15) and campaign D (N 50-300, S3, p 0.5/1.0,
    seeds 11-13), 500 journeys per run, identical journeys and channel seeds for all routers.

Stages:  --train-d3  --writeback  --e2  --e3   (or --all);  --smoke = dummy predictions (plumbing test)
"""
from __future__ import annotations
import argparse, json, os, pickle, shutil, sys, time
from pathlib import Path

ap = argparse.ArgumentParser()
for s in ("train-d3", "writeback", "e2", "e3", "all", "smoke"):
    ap.add_argument(f"--{s}", action="store_true")
ap.add_argument("--threads", type=int, default=4)
ap.add_argument("--max-runs", type=int, default=0, help="limit runs (testing)")
A = ap.parse_args()
if A.all:
    A.train_d3 = A.writeback = A.e2 = A.e3 = True
for v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "TF_NUM_INTRAOP_THREADS"):
    os.environ[v] = str(A.threads)
os.environ["TF_NUM_INTEROP_THREADS"] = "1"; os.environ["PYTHONHASHSEED"] = "42"

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view
from scipy.signal import lfilter
from sklearn.metrics import roc_auc_score, average_precision_score

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
DATA, RES, MODELS, LOGS = ROOT / "data", ROOT / "results", ROOT / "models", ROOT / "logs"
EVAL = DATA / "eval_CD"; EVAL.mkdir(exist_ok=True)
OUT = RES / "step14_E2E3"; OUT.mkdir(exist_ok=True)
BETA = 1.5
TH = json.load(open(MODELS / "thresholds.json"))
TAU_S, TAU_B, THETA = TH["sybil"]["tau_S"], TH["black_hole"]["tau_B"], TH["trust"]["theta"]
T0 = time.time()


def log(m):
    print(f"[{time.time() - T0:7.0f}s] {m}", flush=True)


def fbeta(p, r, b=BETA):
    return (1 + b * b) * p * r / (b * b * p + r) if p + r > 0 else 0.0


def parse_run(rid):
    s, n, r, m, a, p = rid.split("_")
    return dict(seed=int(s[1:]), N=int(n[1:]), rho=int(r[1:]) / 100, scenario=a[1:], p=int(p[1:]) / 100)


def campaign_runs():
    """Completed campaign C/D runs that have a Step 10 dataset (seeds >= 11, scenario S2/S3)."""
    runs = []
    for f in sorted(DATA.glob("s1[1-5]_n*_r*_m1_aS[23]_p*.parquet")):
        rid = f.stem
        runs.append(rid)
    return runs[: A.max_runs] if A.max_runs else runs


def is_C(rid):
    q = parse_run(rid); return q["N"] == 150 and q["seed"] >= 11 and q["rho"] in (0.05, 0.10, 0.20, 0.30)


def is_D(rid):
    q = parse_run(rid); return q["scenario"] == "S3" and q["rho"] == 0.20 and q["p"] in (0.5, 1.0) and q["seed"] in (11, 12, 13)


# --------------------------------------------------------------------------- models
CNN29 = CNN23 = None
def load_models():
    global CNN29, CNN23
    if A.smoke:
        return
    import keras
    CNN29 = keras.models.load_model(MODELS / "step12_cnn_lstm.keras", compile=False)
    if (MODELS / "e2_d3_cnn23.keras").is_file():
        CNN23 = keras.models.load_model(MODELS / "e2_d3_cnn23.keras", compile=False)


def predict(model, X, which):
    if A.smoke:   # deterministic dummy scores for plumbing tests only
        r = np.random.default_rng(len(X)); return r.random((len(X), 2)).astype(np.float32)
    return model.predict(X, batch_size=8192, verbose=0)


def train_d3():
    """CNN-LSTM with the 23 base inputs (13 raw + 10 Layer-1), two outputs, same architecture,
    loss E35, Adam 1e-3, batch 256, early stopping on validation mean PR-AUC (patience 3, max 15
    epochs), best weights restored - the Step 12 procedure on 23 inputs."""
    import tensorflow as tf, keras
    from src.step12_detector import build_detector_model, build_weighted_bce_loss, set_reproducible_seeds
    set_reproducible_seeds(42)
    cw = json.load(open(DATA / "class_weights.json"))
    model = build_detector_model(input_shape=(7, 23), num_outputs=2)
    model.compile(optimizer=keras.optimizers.Adam(1e-3),
                  loss=build_weighted_bce_loss(float(cw["sybil"]["omega_S"]), float(cw["black_hole"]["omega_B"])))
    from src.step11_windows import apply_d11_scaling
    Xtr = np.load(DATA / "train_X.npy", mmap_mode="r"); ytr = np.load(DATA / "train_y.npy").astype(np.float32)
    Xv = apply_d11_scaling(np.array(np.load(DATA / "val_X.npy"), dtype=np.float32))[:, :, :23]
    yv = np.load(DATA / "val_y.npy")
    order = np.random.default_rng(42).permutation(len(ytr))

    class Seq(keras.utils.PyDataset):
        def __init__(self): super().__init__()
        def __len__(self): return int(np.ceil(len(order) / 256))
        def __getitem__(self, i):
            ii = np.sort(order[i * 256:(i + 1) * 256])
            return np.array(Xtr[ii][:, :, :23], dtype=np.float32), ytr[ii]

    best, best_w, wait, hist = -1, None, 0, []
    for ep in range(1, 16):
        h = model.fit(Seq(), epochs=1, verbose=2)
        pv = model.predict(Xv, batch_size=8192, verbose=0)
        pr = 0.5 * (average_precision_score(yv[:, 0], pv[:, 0]) + average_precision_score(yv[:, 1], pv[:, 1]))
        hist.append(dict(epoch=ep, train_loss=float(h.history["loss"][0]), val_pr_auc_mean=pr))
        log(f"D3 epoch {ep}: val mean PR-AUC {pr:.4f}")
        if pr > best:
            best, best_w, wait = pr, model.get_weights(), 0
        else:
            wait += 1
            if wait >= 3:
                break
    model.set_weights(best_w)
    model.save(MODELS / "e2_d3_cnn23.keras")
    pd.DataFrame(hist).to_csv(OUT / "e2_d3_training_history.csv", index=False)
    log(f"D3 saved (best val mean PR-AUC {best:.4f})")


# --------------------------------------------------------------------------- writeback (copies)
def writeback(runs):
    from src.step12_detector import update_single_run_dataset
    s_info = pickle.load(open(DATA / "scaler.pkl", "rb"))
    raw_scaler = s_info["raw"] if isinstance(s_info, dict) else s_info
    rows = []
    for i, rid in enumerate(runs, 1):
        dst = EVAL / f"{rid}.parquet"
        if dst.is_file() and not pd.read_parquet(dst, columns=["P_S"])["P_S"].isna().all():
            continue
        shutil.copy2(DATA / f"{rid}.parquet", dst)
        if A.smoke:
            df = pd.read_parquet(dst); df["P_S"] = 0.0; df["P_B"] = 0.0; df["P_mal"] = 0.0
            df["trust"] = 1.0; df["blacklisted"] = 0; df["blacklisted_d8"] = 0; df.to_parquet(dst, index=False)
            stat = {"run_id": rid}
        else:
            stat = update_single_run_dataset(run_id=rid, model=CNN29, raw_scaler=raw_scaler, tau_s=TAU_S, tau_b=TAU_B,
                                             theta=THETA, data_dir=EVAL)
            csv = EVAL / f"{rid}.csv"
            if csv.is_file():
                csv.unlink()          # keep only the parquet copy
        rows.append(stat)
        log(f"writeback {i}/{len(runs)} {rid}")
    if rows:
        pd.DataFrame(rows).to_csv(OUT / f"writeback_log_{int(time.time())}.csv", index=False)


# --------------------------------------------------------------------------- E2
COLS29 = None
def cols29():
    global COLS29
    if COLS29 is None:
        from src.data_dictionary import get_full_29_inputs
        COLS29 = get_full_29_inputs()
    return COLS29


def run_windows(df):
    """Windows exactly as Step 11/12 (warm-up rows excluded, per identity, W = 7). Returns X (scaled), anchor rows."""
    s_info = pickle.load(open(DATA / "scaler.pkl", "rb"))
    raw_scaler = s_info["raw"] if isinstance(s_info, dict) else s_info
    from src.step11_windows import apply_d11_scaling
    Xs, rows = [], []
    dv = df[df["warmup_flag"] == 0]
    for _, g in dv.groupby("identity_id", sort=False):
        if len(g) >= 7:
            Xs.append(np.swapaxes(sliding_window_view(g[cols29()].values.astype(np.float32), 7, axis=0), 1, 2))
            rows.extend(g.index.values[6:])
    X = np.vstack(Xs)
    X[:, :, :13] = raw_scaler.transform(X[:, :, :13].reshape(-1, 13)).reshape(-1, 7, 13)
    return apply_d11_scaling(X), np.array(rows)


def detector_scores(df, X, rows):
    """Per-anchor-row scores of D1-D4 (higher = more likely black hole) and their binary decision inputs."""
    ss, tss = df["ss"].values[rows], df["t_ss"].values[rows]
    bh, tbh = df["bh_score"].values[rows], df["t_bh"].values[rows]
    g34 = (ss > tss) | (bh > tbh)
    gss = ss > tss
    p29 = predict(CNN29, X, 29)
    p23 = predict(CNN23, X[:, :, :23], 23)
    return {"D1 fixed BH score 0.5": bh, "D2 Layer 1 only (SS)": ss,
            "D3 CNN-LSTM 23 inputs": np.where(gss, p23[:, 1], 0.0),
            "D4 proposed (29 inputs, E34 gate)": np.where(g34, p29[:, 1], 0.0)}, {"D2 Layer 1 only (SS)": tss}


FIXED_TAU = {"D1 fixed BH score 0.5": 0.5}


def tune_tau(y, s):
    cands = np.unique(np.quantile(s, np.linspace(0, 1, 401))); best = (-1, 0.5); pos = max(1, y.sum())
    for c in cands:
        pr = s >= c; tp = (pr & (y == 1)).sum(); fp = (pr & (y == 0)).sum()
        p = tp / (tp + fp) if tp + fp else 0; r = tp / pos
        if fbeta(p, r) > best[0]: best = (fbeta(p, r), float(c))
    return best[1]


def identity_records(df, rows, score):
    p = np.zeros(len(df)); p[rows] = score
    recs = []
    d = df.assign(_p=p).sort_values(["identity_id", "t"], kind="mergesort")
    for iid, g in d.groupby("identity_id", sort=False):
        tr = lfilter([0.3], [1, -0.7], 1 - g["_p"].values, zi=[0.7])[0]
        recs.append((int(g["y_bh"].iloc[0]), g["t"].values, tr))
    return recs


def tune_theta(recs):
    y = np.array([r[0] for r in recs]); mn = np.array([r[2].min() for r in recs]); best = (-1, 0.5)
    for th in np.linspace(0.01, 0.99, 197):
        det = mn < th; tp = (det & (y == 1)).sum(); fp = (det & (y == 0)).sum(); fn = (~det & (y == 1)).sum()
        p = tp / (tp + fp) if tp + fp else 0; r = tp / (tp + fn) if tp + fn else 0
        if fbeta(p, r) > best[0]: best = (fbeta(p, r), float(th))
    return best[1]


def e2(runs):
    names = ["D1 fixed BH score 0.5", "D2 Layer 1 only (SS)", "D3 CNN-LSTM 23 inputs", "D4 proposed (29 inputs, E34 gate)"]
    # ---- tune on campaign A validation identities (label y_bh)
    val_groups = set(zip(np.load(DATA / "val_run_id.npy", allow_pickle=True).tolist(),
                         np.load(DATA / "val_phys_id.npy", allow_pickle=True).astype(str).tolist()))
    val_runs = sorted({r for r, _ in val_groups})
    if A.max_runs: val_runs = val_runs[:3]
    vs = {n: [] for n in names}; vy = []; vrec = {n: [] for n in names}
    for rid in val_runs:
        df = pd.read_parquet(DATA / f"{rid}.parquet")
        keep = df["phys_id"].astype(str).map(lambda x: (rid, x) in val_groups).values
        df = df[keep].reset_index(drop=True)
        if len(df) == 0: continue
        X, rows = run_windows(df)
        sc, _ = detector_scores(df, X, rows)
        vy.append(df["y_bh"].values[rows])
        for n in names:
            vs[n].append(sc[n]); vrec[n].extend(identity_records(df, rows, (sc[n] >= FIXED_TAU[n]).astype(float) if n in FIXED_TAU else sc[n]))
    vy = np.concatenate(vy)
    tau = {n: FIXED_TAU.get(n, tune_tau(vy, np.concatenate(vs[n]))) for n in names}
    theta = {n: tune_theta(vrec[n]) for n in names}
    log(f"E2 tuned on validation: tau={tau} theta={theta}")
    # ---- evaluate on campaign C (S2 and S3 runs, seeds 11-15)
    recs = []
    for rid in [r for r in runs if is_C(r)]:
        q = parse_run(rid)
        df = pd.read_parquet(DATA / f"{rid}.parquet")
        X, rows = run_windows(df)
        sc, _ = detector_scores(df, X, rows)
        y = df["y_bh"].values[rows]
        for n in names:
            s = sc[n]; pred = s >= tau[n]
            ir = identity_records(df, rows, pred.astype(float) if n in FIXED_TAU else s)
            idy = np.array([r[0] for r in ir]); det = np.array([r[2].min() < theta[n] for r in ir])
            delays = [float(r[1][np.argmax(r[2] < theta[n])] - r[1][0]) for r in ir if r[0] == 1 and r[2].min() < theta[n]]
            recs.append(dict(run_id=rid, **q, detector=n,
                             w_tp=int((pred & (y == 1)).sum()), w_fp=int((pred & (y == 0)).sum()),
                             w_fn=int((~pred & (y == 1)).sum()), w_tn=int((~pred & (y == 0)).sum()),
                             w_pr_auc=float(average_precision_score(y, s)) if 0 < y.sum() < len(y) else np.nan,
                             i_tp=int((det & (idy == 1)).sum()), i_fp=int((det & (idy == 0)).sum()),
                             i_fn=int((~det & (idy == 1)).sum()), i_tn=int((~det & (idy == 0)).sum()),
                             delay_median_s=float(np.median(delays)) if delays else np.nan))
        log(f"E2 {rid}")
    R = pd.DataFrame(recs); R.to_csv(OUT / "E2_per_run.csv", index=False)

    def agg(g):
        tp, fp, fn, tn = g.w_tp.sum(), g.w_fp.sum(), g.w_fn.sum(), g.w_tn.sum()
        itp, ifp, ifn, itn = g.i_tp.sum(), g.i_fp.sum(), g.i_fn.sum(), g.i_tn.sum()
        P = tp / (tp + fp) if tp + fp else 0; Rr = tp / (tp + fn) if tp + fn else 0
        iP = itp / (itp + ifp) if itp + ifp else 0; iR = itp / (itp + ifn) if itp + ifn else 0
        run_f1 = [2 * a / (2 * a + b + c) if a else 0 for a, b, c in zip(g.i_tp, g.i_fp, g.i_fn)]
        return pd.Series(dict(n_runs=len(g), win_prec=P, win_rec=Rr, win_f1=2 * P * Rr / (P + Rr) if P + Rr else 0,
                              win_fpr=fp / (fp + tn) if fp + tn else 0, win_pr_auc_mean=g.w_pr_auc.mean(),
                              id_prec=iP, id_tpr=iR, id_f1=2 * iP * iR / (iP + iR) if iP + iR else 0,
                              id_fpr=ifp / (ifp + itn) if ifp + itn else 0, id_f1_run_mean=np.mean(run_f1),
                              id_f1_run_std=np.std(run_f1, ddof=1) if len(run_f1) > 1 else np.nan,
                              delay_median_s=g.delay_median_s.median()))
    for keys, name in ((["detector"], "E2_overall"), (["detector", "scenario", "p"], "E2_by_p"),
                       (["detector", "scenario", "rho"], "E2_by_rho"), (["detector", "scenario", "rho", "p"], "E2_grid")):
        R.groupby(keys).apply(agg).reset_index().to_csv(OUT / f"{name}.csv", index=False)
    json.dump(dict(tau=tau, theta=theta, validation_runs=len(val_runs)), open(OUT / "E2_thresholds.json", "w"), indent=2)
    log("E2 done")


# --------------------------------------------------------------------------- E3
def e3(runs):
    import importlib
    import src.step13_routing as sr
    sr.ReplayRunCache.__init__.__defaults__ = (EVAL, LOGS)          # read the evaluation copies
    rr = importlib.import_module("scripts.run_step13_routing")
    rr.RESULTS_DIR = OUT / "E3_raw"; rr.RESULTS_DIR.mkdir(exist_ok=True)   # never overwrite Step 13 outputs
    grid = [r for r in runs if (is_C(r) and parse_run(r)["rho"] in (0.10, 0.20, 0.30) and parse_run(r)["p"] in (0.5, 1.0)) or is_D(r)]
    grid = [r for r in grid if (EVAL / f"{r}.parquet").is_file()]
    if A.smoke:
        log(f"E3 smoke: {len(grid)} grid runs selected (models not loaded in smoke mode)"); return
    import keras
    models_dict = {k: keras.models.load_model(MODELS / f, compile=False) for k, f in
                   (("R3_Base_NoBH", "router_r3_base.keras"), ("R3_D12_1_Filter", "router_r3.keras"),
                    ("R4_ProposedDQN", "router_r4.keras"), ("R5_Liu2023", "router_r5.keras"))}
    log(f"E3 on {len(grid)} runs")
    dfj, *_ = rr.evaluate_all_routers(models_dict=models_dict, test_runs=grid, clean_runs=[],
                                      success_model=sr.DataFrameSuccessModel(), n_journeys=50 if A.smoke else rr.TEST_JOURNEYS)
    meta = pd.DataFrame([dict(run_id=r, scen=parse_run(r)["scenario"], rho=parse_run(r)["rho"], p=parse_run(r)["p"],
                              campaign="C" if is_C(r) else "D") for r in grid])
    dfj = dfj.merge(meta, on="run_id", how="left")
    dfj.to_csv(OUT / "E3_journeys.csv", index=False)

    def agg(g):
        per_seed = g.groupby("seed")["delivered"].mean()
        d = g[g.delivered == 1]
        tot = g.relay_hops.sum(); bl = g.relay_blacklisted_hops.sum()
        return pd.Series(dict(journeys=len(g), pdr=g.delivered.mean(), pdr_seed_std=per_seed.std(ddof=1),
                              der=g.passed_blackhole.mean(), bar=1 - bl / tot if tot else 1.0,
                              drops_per_journey=g.intentional_drops.mean(),
                              lost_channel=(g.outcome == "lost_channel").mean(),
                              hops_delivered=d.hops.mean(), delay_delivered_s=d.delay_s.mean()))
    dfj[dfj.campaign == "C"].groupby(["router", "scen", "rho", "p"]).apply(agg).reset_index().to_csv(OUT / "E3_grid.csv", index=False)
    dfj[dfj.campaign == "D"].groupby(["router", "N", "p"]).apply(agg).reset_index().to_csv(OUT / "E3_density.csv", index=False)
    log("E3 done")


if __name__ == "__main__":
    runs = campaign_runs()
    log(f"{len(runs)} completed campaign C/D runs found")
    if A.train_d3 and not A.smoke:
        train_d3()
    load_models()
    if A.writeback:
        writeback(runs)
    if A.e2:
        if CNN23 is None and not A.smoke:
            raise SystemExit("D3 model missing: run --train-d3 first")
        e2(runs)
    if A.e3:
        e3(runs)
    log("finished")
