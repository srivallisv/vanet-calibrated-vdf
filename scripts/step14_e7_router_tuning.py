"""Step 14 E7: tuning the R4 risk weight on validation, then one test (Claude, 2026-12-01). See docs/decisions.md D14.12.

Why: in E3/E4 the black-hole-aware router R4 had fewer black-hole drops but about 3 points lower PDR than the Sybil-only
router R3_Base (more channel losses). R4's per-hop reward E40 is 0.40*PDR - 0.25*delay - 0.15 - w_risk*sec_risk with
w_risk = 0.20 fixed in Step 13 (not tuned). The Step 13 validation sensitivity (w 0.2/0.4/0.6, one training seed) showed
validation PDR rising with w (0.238 / 0.249 / 0.258), so the grid is extended and tuned properly.

Protocol (pre-registered here, test used once):
  * Grid w_risk in {0.0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.5}; each trained with 3 training seeds (42, 43, 44), 3,000 episodes on
    the Step 13 training snapshots (seeds 1-7, N 50/150/300) - identical procedure to Step 13.
  * Validation: campaign A runs of seeds 5-7 at N 100 and 250 (not used for training snapshots), 300 journeys each,
    deployed Step 12 detection. Selection criterion: highest mean validation PDR over the 3 training seeds (delivery is
    the routing goal; black-hole drops already lower PDR).
  * R3_Base_NoBH is retrained with the same 3 training seeds (w 0.2, its Step 13 setting) so training variance is the
    same for both routers.
  * Test: E4 test seeds (8-10, 16-22; N 150, mixed attackers; V3 = deployed detection) and the campaign C runs with p 1.0
    (S2/S3, rho 0.10/0.20/0.30, seeds 11-15), 500 journeys per run, identical journeys for every model. Report PDR,
    black-hole drops, DER per run (mean over the 3 training seeds), paired Wilcoxon R4(w*) vs R3_Base and vs R4(0.2).
Stages: --tune, --test (resumable). --smoke: 2 grid values, 1 seed, 50 episodes, 1 run, 20 journeys.
"""
from __future__ import annotations
import argparse, importlib, inspect, json, os, re, sys, time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--tune", action="store_true"); ap.add_argument("--test", action="store_true"); ap.add_argument("--smoke", action="store_true")
ap.add_argument("--threads", type=int, default=4)
A = ap.parse_args()
for v in ("OMP_NUM_THREADS", "TF_NUM_INTRAOP_THREADS"):
    os.environ[v] = str(A.threads)
import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
DATA, MODELS, LOGS, RES = ROOT / "data", ROOT / "models", ROOT / "logs", ROOT / "results"
TAG = "smoke_" if A.smoke else ""
OUT = RES / f"{TAG}step14_E7"; OUT.mkdir(parents=True, exist_ok=True)
MD = MODELS / f"{TAG}e7"; MD.mkdir(parents=True, exist_ok=True)
GRID = [0.0, 1.0] if A.smoke else [0.0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.5]
SEEDS = [42] if A.smoke else [42, 43, 44]
EPIS = 50 if A.smoke else None
VAL_RUNS = ["s05_n100_r20_m1_aMIX_pMIX"] if A.smoke else [f"s{s:02d}_n{n:03d}_r20_m1_aMIX_pMIX" for s in (5, 6, 7) for n in (100, 250)]
VAL_J = 20 if A.smoke else 300
TEST_E4 = [f"s{s:02d}_n150_r20_m1_aMIX_pMIX" for s in [8, 9, 10] + list(range(16, 23))]
TEST_C = [f"s{s}_n150_r{r:02d}_m1_a{sc}_p100" for s in range(11, 16) for r in (10, 20, 30) for sc in ("S2", "S3")]
if A.smoke:
    TEST_E4, TEST_C = TEST_E4[:1], []
TEST_J = 20 if A.smoke else 500
T0 = time.time()


def log(m):
    print(f"[{time.time() - T0:7.0f}s] {m}", flush=True)


import tensorflow as tf
import src.step13_routing as sr
rr = importlib.import_module("scripts.run_step13_routing")
src_f = inspect.getsource(rr.evaluate_all_routers)          # evaluate only the routers passed in (as in E4, D14.10)
new_f, k = re.subn(r"routers = \[[^\]]*\]", "routers = list(models_dict.keys())", src_f, count=1)
assert k == 1
new_f = new_f.replace("json.dump(", "_e7_json_dump(")             # numpy integers in the summary JSON (small runs)
rr.__dict__["_e7_json_dump"] = lambda obj, f, **kw: json.dump(obj, f, default=lambda o: o.item() if hasattr(o, "item") else str(o), **{k_: v_ for k_, v_ in kw.items() if k_ != "default"})
exec(compile(new_f, "evaluate_all_routers_e7", "exec"), rr.__dict__)
orig_init = sr.ReplayRunCache.__init__
STATE = {"dir": DATA}


def patched_init(self, run_id, data_dir=None, logs_dir=LOGS):
    orig_init(self, run_id, data_dir=STATE["dir"] if data_dir is None else data_dir, logs_dir=logs_dir)
sr.ReplayRunCache.__init__ = patched_init
SNAPS = None


def snapshots():
    global SNAPS
    if SNAPS is None:
        STATE["dir"] = DATA; SNAPS = []
        for rid in [f"s{s:02d}_n{n:03d}_r20_m1_aMIX_pMIX" for s in range(1, 8) for n in (50, 150, 300)]:
            c = sr.ReplayRunCache(rid); SNAPS += [sr.TopologySnapshot(c, t) for t in (120.0, 240.0, 360.0, 480.0)]
    return SNAPS


def train(router, dim, w, seed):
    p = MD / f"{router}_w{w:.2f}_s{seed}.keras"
    if p.is_file():
        return tf.keras.models.load_model(p, compile=False)
    tf.random.set_seed(seed); np.random.seed(seed)
    kw = dict(risk_weight=w) if EPIS is None else dict(risk_weight=w, episodes=EPIS)
    m, h = rr.train_dqn_router(router, dim, snapshots(), sr.DataFrameSuccessModel(), np.random.default_rng(seed), **kw)
    m.save(p); h.to_csv(OUT / f"history_{router}_w{w:.2f}_s{seed}.csv", index=False)
    log(f"trained {router} w={w} seed={seed}")
    return m


def evaluate(router, model, runs, data_dir, n_j, tag):
    STATE["dir"] = data_dir
    rr.RESULTS_DIR = OUT / "raw" / tag; rr.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    dfj, *_ = rr.evaluate_all_routers(models_dict={router: model}, test_runs=runs, clean_runs=[], success_model=sr.DataFrameSuccessModel(), n_journeys=n_j)
    dfj = dfj[dfj.router == router]
    return dfj.groupby("run_id").agg(pdr=("delivered", "mean"), drops=("intentional_drops", "mean"), der=("passed_blackhole", "mean"),
                                     lost=("outcome", lambda s: (s == "lost_channel").mean())).reset_index()


def stage_tune():
    vp = OUT / "E7_validation.csv"
    V = pd.read_csv(vp) if vp.is_file() else pd.DataFrame(columns=["w", "seed", "run_id", "pdr", "drops", "der", "lost"])
    for w in GRID:
        for seed in SEEDS:
            if ((V.w == w) & (V.seed == seed)).any():
                continue
            m = train("R4_ProposedDQN", 11, w, seed)
            r = evaluate("R4_ProposedDQN", m, VAL_RUNS, DATA, VAL_J, f"val_w{w}_s{seed}"); r["w"] = w; r["seed"] = seed
            V = pd.concat([V, r], ignore_index=True); V.to_csv(vp, index=False)
            log(f"validation w={w} seed={seed}: PDR {r.pdr.mean():.4f} drops {r.drops.mean():.4f}")
    S = V.groupby("w")[["pdr", "drops", "der", "lost"]].mean()
    S["pdr_sd_over_seeds"] = V.groupby(["w", "seed"]).pdr.mean().groupby("w").std()
    S.to_csv(OUT / "E7_validation_summary.csv")
    w_star = float(S.pdr.idxmax())
    json.dump(dict(w_star=w_star, criterion="max mean validation PDR over 3 training seeds", grid=GRID), open(OUT / "E7_selection.json", "w"), indent=2)
    print(S.round(4).to_string()); log(f"selected w* = {w_star}")


def stage_test():
    w_star = json.load(open(OUT / "E7_selection.json"))["w_star"]
    systems = [("R3_Base_NoBH", 9, 0.2, "R3_Base"), ("R4_ProposedDQN", 11, 0.2, "R4_w0.20")]
    if abs(w_star - 0.2) > 1e-9:
        systems.append(("R4_ProposedDQN", 11, w_star, f"R4_w{w_star:.2f}"))
    tp = OUT / "E7_test_per_run.csv"
    T = pd.read_csv(tp) if tp.is_file() else pd.DataFrame(columns=["system", "seed", "set", "run_id"])
    for router, dim, w, name in systems:
        for seed in SEEDS:
            for setname, runs, ddir in (("E4", TEST_E4, DATA / "e4" / "eval" / "V3"), ("C", TEST_C, DATA / "eval_CD")):
                if not runs or ((T.system == name) & (T.seed == seed) & (T.set == setname)).any():
                    continue
                m = train(router, dim, w, seed)
                r = evaluate(router, m, runs, ddir, TEST_J, f"test_{name}_s{seed}_{setname}"); r["system"] = name; r["seed"] = seed; r["set"] = setname
                T = pd.concat([T, r], ignore_index=True); T.to_csv(tp, index=False)
                log(f"test {name} seed={seed} {setname}: PDR {r.pdr.mean():.4f} drops {r.drops.mean():.4f}")
    per = T.groupby(["set", "system", "run_id"])[["pdr", "drops", "der", "lost"]].mean().reset_index()   # mean over training seeds
    per.to_csv(OUT / "E7_test_per_run_mean_over_training_seeds.csv", index=False)
    summ = per.groupby(["set", "system"])[["pdr", "drops", "der", "lost"]].agg(["mean", "std"]); summ.to_csv(OUT / "E7_test_summary.csv")
    print(summ.round(4).to_string())
    tests = []
    names = [s[3] for s in systems]
    for setname in per.set.unique():
        x = per[per.set == setname].pivot(index="run_id", columns="system")
        for a, b in [(n, "R3_Base") for n in names if n != "R3_Base"] + ([(names[-1], "R4_w0.20")] if len(names) == 3 else []):
            for k in ("pdr", "drops"):
                d = (x[k][a] - x[k][b]).dropna()
                tests.append(dict(set=setname, comparison=f"{a} - {b}", metric=k, mean_diff=d.mean(), median_diff=d.median(),
                                  pos=int((d > 0).sum()), neg=int((d < 0).sum()), n=len(d), p=wilcoxon(d).pvalue if (d != 0).any() and len(d) >= 5 else np.nan))
    pd.DataFrame(tests).to_csv(OUT / "E7_test_wilcoxon.csv", index=False); print(pd.DataFrame(tests).round(4).to_string(index=False))


if __name__ == "__main__":
    if A.tune:
        stage_tune()
    if A.test:
        stage_test()
    log("finished")
