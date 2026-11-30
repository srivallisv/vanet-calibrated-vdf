"""Step 14 E6b: two-sided VDF check against calibration sandbagging (Claude, 2026-11-30). See docs/decisions.md D14.9.

Idea (physical lower bound): after calibration, an honest device cannot answer regular VDF puzzles much FASTER than its
own calibrated profile predicts; it only scatters around vdf_q = Ta / Ta_expected = 1 with its device noise. An attacker
that slowed down its calibration puzzles (sandbagging) obtains a slow profile and then, whenever it solves a puzzle for
few identities at once, answers implausibly fast (vdf_q << 1). The deployed model never saw such answers (vdf_q < 1 is
honest-looking for it), so this check is added as a rule next to the D12.1 trust blacklist (the model, thresholds and
every earlier result stay unchanged).

Under-time rule U(q_low, n_min): an identity is blacklisted at the time its n_min-th distinct VDF answer with
vdf_q < q_low arrives (answers after warm-up with a valid VDF value; a new answer = a change of vdf_q within the identity).
Final decision = D12.1 blacklist OR U.

Tuning WITHOUT any sandbagging data: n_min = 2 (one outlier tolerated); q_low = the largest value on the grid whose
ADDED honest false-positive rate (honest identities flagged by U but not by D12.1) on the campaign A validation groups
(seeds 1-7, the Step 11 validation split) is <= 1.0 %. Sensitivity for n_min 1 and 3 is reported.

Evaluation (each set used once): campaign A test (seeds 8-10, data/), campaigns C and D (data/eval_CD), campaigns E/F/G
(data/eval_EFG). Identity level: Sybil TPR (y_sybil), malicious TPR (y_mal), honest FPR, F1 (on y_sybil for E/F/G,
y_mal for A/C/D), median delay; D12.1 alone vs D12.1 + U.
Outputs: results/step14_E6b/*.csv, E6b_summary.json.  Pandas only (no TensorFlow).
"""
from __future__ import annotations
import json, sys, time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "results" / "step14_E6b"; OUT.mkdir(parents=True, exist_ok=True)
T0 = time.time()
GRID = np.round(np.arange(0.40, 0.9001, 0.01), 2)
FPR_BUDGET = 0.010
COLS = ["identity_id", "phys_id", "t", "warmup_flag", "vdf_missing", "vdf_q", "y_sybil", "y_mal", "blacklisted",
        "scenario", "seed", "N", "rho", "device_class_true"]


def log(m):
    print(f"[{time.time() - T0:6.0f}s] {m}", flush=True)


def identities(path, keep_groups=None, run_id=None):
    """One record per identity: labels, D12.1 first blacklist time, sorted times of its low answers' vdf_q values."""
    d = pd.read_parquet(path, columns=COLS)
    if keep_groups is not None:
        keep = {ph for (rr, ph) in keep_groups if rr == run_id}
        d = d[d["phys_id"].astype(str).isin(keep).values]
    d = d.sort_values(["identity_id", "t"], kind="mergesort")
    recs = []
    for iid, g in d.groupby("identity_id", sort=False):
        t0 = g["t"].iloc[0]
        bl = g.loc[g["blacklisted"] > 0, "t"]
        v = g[(g["warmup_flag"] == 0) & (g["vdf_missing"] == 0) & np.isfinite(g["vdf_q"])]
        q = v["vdf_q"].values; tt = v["t"].values
        new = np.r_[True, np.diff(q) != 0] if len(q) else np.zeros(0, bool)   # distinct answers
        recs.append(dict(run_id=run_id, identity_id=iid, y_sybil=int(g["y_sybil"].iloc[0]), y_mal=int(g["y_mal"].iloc[0]),
                         cls=g["device_class_true"].iloc[0], t0=t0, t_bl=float(bl.iloc[0]) if len(bl) else np.nan,
                         aq=q[new], at=tt[new]))
    return recs


def u_time(rec, q_low, n_min):
    hit = np.flatnonzero(rec["aq"] < q_low)
    return float(rec["at"][hit[n_min - 1]]) if len(hit) >= n_min else np.nan


def evaluate(recs, q_low, n_min, label):
    rows = []
    for r in recs:
        tu = u_time(r, q_low, n_min) if q_low is not None else np.nan
        tdet = np.nanmin([r["t_bl"], tu]) if np.isfinite(r["t_bl"]) or np.isfinite(tu) else np.nan
        rows.append((r["run_id"], r[label], r["y_mal"], r["cls"], np.isfinite(tdet), tdet - r["t0"], np.isfinite(tu) and not np.isfinite(r["t_bl"])))
    df = pd.DataFrame(rows, columns=["run_id", "y", "y_mal", "cls", "det", "delay", "u_only"])
    return df


def summary(df):
    tp = int((df.det & (df.y == 1)).sum()); fp = int((df.det & (df.y_mal == 0)).sum())
    fn = int((~df.det & (df.y == 1)).sum()); tn = int((~df.det & (df.y_mal == 0)).sum())
    P = tp / (tp + fp) if tp + fp else 0.0; R = tp / (tp + fn) if tp + fn else 0.0
    h = df[df.y_mal == 0]
    out = dict(tpr=R, fpr=fp / (fp + tn) if fp + tn else np.nan, prec=P, f1=2 * P * R / (P + R) if P + R else 0.0,
               delay_median_s=float(df.loc[df.det & (df.y == 1), "delay"].median()),
               u_only_honest=int((h.u_only).sum()), n_honest=len(h), n_pos=int((df.y == 1).sum()))
    for c in "HML":
        out[f"fpr_{c}"] = h.loc[h.cls == c, "det"].mean() if (h.cls == c).any() else np.nan
    return out


def per_run_f1(df):
    return {rid: summary(g)["f1"] for rid, g in df.groupby("run_id")}


# ------------------------------------------------------------------ campaign A validation (tuning, honest only)
val_groups = set(zip(np.load(DATA / "val_run_id.npy", allow_pickle=True).tolist(),
                     np.load(DATA / "val_phys_id.npy", allow_pickle=True).astype(str).tolist()))
val_runs = sorted({r for r, _ in val_groups})
VAL = []
for r in val_runs:
    VAL += identities(DATA / f"{r}.parquet", val_groups, r)
log(f"validation: {len(val_runs)} runs, {len(VAL)} identities")
hon = [r for r in VAL if r["y_mal"] == 0]
tune_rows, chosen = [], {}
for n_min in (1, 2, 3):
    for q in GRID:
        added = np.mean([np.isfinite(u_time(r, q, n_min)) and not np.isfinite(r["t_bl"]) for r in hon])
        tune_rows.append(dict(n_min=n_min, q_low=q, added_honest_fpr_val=added))
    ok = [x for x in tune_rows if x["n_min"] == n_min and x["added_honest_fpr_val"] <= FPR_BUDGET]
    chosen[n_min] = max(x["q_low"] for x in ok) if ok else None
pd.DataFrame(tune_rows).to_csv(OUT / "E6b_tuning_validation.csv", index=False)
log(f"chosen q_low per n_min (added honest FPR <= {FPR_BUDGET:.1%} on validation): {chosen}")
N_MAIN = 2

# ------------------------------------------------------------------ evaluation sets
def load_set(paths):
    R = []
    for p in paths:
        R += identities(p, run_id=p.stem)
    return R

SETS = {}
test_runs = sorted({str(x) for x in np.load(DATA / "test_run_id.npy", allow_pickle=True).tolist()})
SETS["A_test"] = (load_set([DATA / f"{r}.parquet" for r in test_runs]), "y_mal"); log(f"A test {len(test_runs)} runs")
SETS["CD"] = (load_set(sorted((DATA / "eval_CD").glob("*.parquet"))), "y_mal"); log("C/D loaded")
efg = sorted((DATA / "eval_EFG").glob("*.parquet"))
for key, pat in (("E_sig05", "_sig05"), ("E_sig08_ref", "_sig08"), ("E_sig12", "_sig12"), ("E_sig20", "_sig20"),
                 ("F_mcal02", "_mcal02"), ("F_mcal04", "_mcal04"), ("F_mcal10", "_mcal10"), ("G_sb15", "_sb15"), ("G_sb20", "_sb20")):
    SETS[key] = (load_set([p for p in efg if p.stem.endswith(pat)]), "y_sybil")
log("E/F/G loaded")

res, seeds = [], []
for name, (recs, label) in SETS.items():
    base = evaluate(recs, None, N_MAIN, label)
    sb = summary(base); f1b = per_run_f1(base)
    for n_min in (1, 2, 3):
        if chosen[n_min] is None:
            continue
        df = evaluate(recs, chosen[n_min], n_min, label)
        s = summary(df); f1u = per_run_f1(df)
        res.append(dict(set=name, label=label, n_min=n_min, q_low=chosen[n_min], main=(n_min == N_MAIN),
                        **{f"base_{k}": v for k, v in sb.items()}, **{f"u_{k}": v for k, v in s.items()}))
        if n_min == N_MAIN:
            for rid in f1b:
                seeds.append(dict(set=name, run_id=rid, f1_base=f1b[rid], f1_u=f1u[rid]))
    log(f"evaluated {name}")

# Recalibrated variant (E/F/G): like sigma_fleet, the threshold is a deployment constant that must match the fleet's
# noise level. For each setting and each seed, q_low is re-tuned (same rule: added honest FPR <= 1 %, n_min 2) on the
# HONEST identities of the other 4 seeds of the same setting (leave-one-seed-out; no attacker data used).
def seed_of(rid):
    return int(rid.split("_")[0][1:])

for name, (recs, label) in SETS.items():
    if name in ("A_test", "CD"):
        continue
    parts, qs = [], []
    for sd in sorted({seed_of(r["run_id"]) for r in recs}):
        hon_o = [r for r in recs if seed_of(r["run_id"]) != sd and r["y_mal"] == 0]
        ok = [q for q in GRID if np.mean([np.isfinite(u_time(r, q, N_MAIN)) and not np.isfinite(r["t_bl"]) for r in hon_o]) <= FPR_BUDGET]
        q = max(ok) if ok else None; qs.append(q)
        parts.append(evaluate([r for r in recs if seed_of(r["run_id"]) == sd], q, N_MAIN, label))
    df = pd.concat(parts, ignore_index=True); s = summary(df); f1u = per_run_f1(df)
    sb = summary(evaluate(recs, None, N_MAIN, label))
    res.append(dict(set=name, label=label, n_min=N_MAIN, q_low=float(np.mean([q for q in qs if q is not None])), main=False,
                    variant="recalibrated_LOSO", q_low_per_seed=str(qs),
                    **{f"base_{k}": v for k, v in sb.items()}, **{f"u_{k}": v for k, v in s.items()}))
    for rid in f1u:
        seeds.append(dict(set=name + "_recal", run_id=rid, f1_base=per_run_f1(evaluate([r for r in recs if r["run_id"] == rid], None, N_MAIN, label))[rid], f1_u=f1u[rid]))
    log(f"recalibrated {name}: q_low per seed {qs}")

R = pd.DataFrame(res); R["variant"] = R.get("variant", pd.Series(dtype=object)).fillna("fixed_campaignA")
R.to_csv(OUT / "E6b_results.csv", index=False)
S = pd.DataFrame(seeds); S.to_csv(OUT / "E6b_per_run_f1.csv", index=False)
json.dump(dict(fpr_budget_validation=FPR_BUDGET, n_min_main=N_MAIN, q_low_chosen={str(k): v for k, v in chosen.items()},
               validation_runs=len(val_runs), validation_honest_identities=len(hon),
               note="Rule tuned on honest campaign A validation identities only; no sandbagging data used for tuning."),
          open(OUT / "E6b_summary.json", "w"), indent=2)
cols = ["set", "variant", "n_min", "q_low", "base_tpr", "u_tpr", "base_fpr", "u_fpr", "base_f1", "u_f1", "u_fpr_L", "base_delay_median_s", "u_delay_median_s"]
with pd.option_context("display.width", 250, "display.max_columns", 30):
    print(R[cols].round(4).to_string(index=False))
    print(S.groupby("set").apply(lambda g: pd.Series(dict(runs=len(g), mean_diff=(g.f1_u - g.f1_base).mean(),
                                                         better=int((g.f1_u > g.f1_base).sum()), worse=int((g.f1_u < g.f1_base).sum())))).round(4))
log("done")
