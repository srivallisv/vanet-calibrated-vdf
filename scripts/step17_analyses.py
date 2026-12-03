"""Step 17 analyses for the review response (D17.3). Written by Claude, 2026-12-01.

  --token        anonymity of the profile token: vehicles per token value in every run (logs/*/profiles.csv)
  --lq           validation of FR_exp(LQ) on held-out runs (campaign A test seeds 8-10, never used for the fit):
                 observed data-frame forwarding of honest relays vs FR_exp, and the share of 30 s windows with
                 p_hat > 0.5 for honest relays and for attackers, per link-quality bin
  --revocation   CA revocation across pseudonyms (needs the rebuilt E4 V3 datasets): delay D in {1, 5, 30} s
  --seedboot     seed-clustered bootstrap of the main paired comparisons (needs the rebuilt results)
  --fprbound     95 % upper bounds for false-positive rates observed as 0
Outputs in results/step17/.
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
LOGS, DATA, RES = ROOT / "logs", ROOT / "data", ROOT / "results"
OUT = RES / "step17"; OUT.mkdir(parents=True, exist_ok=True)
ap = argparse.ArgumentParser()
for s in ("token", "lq", "revocation", "seedboot", "fprbound"):
    ap.add_argument(f"--{s}", action="store_true")
ap.add_argument("--evdir", default=None); ap.add_argument("--thr", default=None)
A = ap.parse_args()


def token_anonymity():
    from src.config_loader import load_config
    from src.vdf_scoring import profile_to_token, load_calibration_constants
    tok = load_config()["vdf"]["profile_token"]; rref = float(load_calibration_constants()["r_ref"])
    man = pd.read_csv(DATA / "manifest.csv")
    rows = []
    for rid in man.run_id:
        p = pd.read_csv(LOGS / rid / "profiles.csv")
        p = p[p.profile_ok == 1]
        if p.empty:
            continue
        t = [profile_to_token(a, r, s, tok, rref) for a, r, s in zip(p.a_v, p.r_v, p.sigma_rel)]
        p = p.assign(tok=[f"{a:.6e}|{s}" for a, _, s in t])
        last = p.groupby("phys_id").tail(1)                        # token held at the end of the run
        size = last.groupby("tok").phys_id.nunique()
        anon = last.tok.map(size)
        # concurrent anonymity: vehicles that answer puzzles in the same 30 s window and hold the same token
        ev = pd.read_csv(LOGS / rid / "vdf_events.csv", usecols=["phys_id", "t_send", "no_response", "in_range"])
        ev = ev[(ev.in_range == 1) & (ev.no_response == 0)]
        ev = ev.assign(win=(ev.t_send // 30).astype(int)).drop_duplicates(["phys_id", "win"])
        tok_of = dict(zip(last.phys_id, last.tok))
        ev = ev[ev.phys_id.isin(tok_of)].assign(tok=lambda d: d.phys_id.map(tok_of))
        conc = ev.groupby(["win", "tok"]).phys_id.transform("nunique")
        rows.append(dict(run_id=rid, vehicles=len(last), tokens=len(size), anon_median=float(anon.median()),
                         anon_p10=float(anon.quantile(0.10)), unique_share=float((anon == 1).mean()),
                         conc_anon_median=float(conc.median()) if len(conc) else np.nan,
                         conc_unique_share=float((conc == 1).mean()) if len(conc) else np.nan))
    R = pd.DataFrame(rows); R.to_csv(OUT / "token_anonymity_per_run.csv", index=False)
    S = dict(runs=len(R), anon_median_of_medians=float(R.anon_median.median()), anon_median_mean=float(R.anon_median.mean()),
             unique_share_mean=float(R.unique_share.mean()), unique_share_max=float(R.unique_share.max()),
             tokens_mean=float(R.tokens.mean()), vehicles_mean=float(R.vehicles.mean()),
             conc_anon_median_mean=float(R.conc_anon_median.mean()), conc_unique_share_mean=float(R.conc_unique_share.mean()))
    json.dump(S, open(OUT / "token_anonymity_summary.json", "w"), indent=2); print(S)


def lq_validation():
    from src.vdf_scoring import load_calibration_constants
    from src.black_hole_monitor import build_calibrated_frexp_evaluator
    fe = build_calibrated_frexp_evaluator(load_calibration_constants())
    runs = [f"s{s:02d}_n{n:03d}_r20_m1_aMIX_pMIX" for s in (8, 9, 10) for n in (50, 100, 150, 200, 250, 300)]
    hop_rows, win_rows = [], []
    for rid in runs:
        att = pd.read_csv(LOGS / rid / "attackers.csv")
        idmap = {}
        for _, a in att.iterrows():
            for i in str(a.identity_ids).split(";"):
                idmap[i] = (int(a.y_bh), float(a.p) if a.y_bh else 0.0, a.scenario)
        h = pd.read_csv(LOGS / rid / "hops.csv", usecols=["t_send", "next_hop_identity", "lq", "forwarded", "is_dest"])
        h = h[(h.is_dest == 0) & h.lq.notna()]
        lab = h.next_hop_identity.map(lambda i: idmap.get(i, (0, 0.0, "S0")))
        h = h.assign(y_bh=[x[0] for x in lab], p=[x[1] for x in lab], run_id=rid)
        h["bin"] = np.minimum((h.lq * 10).astype(int), 9) / 10
        hop_rows.append(h)
        h["win"] = (h.t_send // 30).astype(int)
        g = h.groupby(["next_hop_identity", "win"]).agg(n=("forwarded", "size"), f=("forwarded", "sum"), lq=("lq", "mean"),
                                                        y_bh=("y_bh", "first"), p=("p", "first")).reset_index()
        g = g[g.n >= 5]
        fr = (g.f + 1) / (g.n + 2); exp_ = np.array([fe(x) for x in g.lq])
        g["phat"] = np.clip(1 - fr / exp_, 0, 1); g["bin"] = np.minimum((g.lq * 10).astype(int), 9) / 10; g["run_id"] = rid
        win_rows.append(g)
    H = pd.concat(hop_rows, ignore_index=True); W = pd.concat(win_rows, ignore_index=True)
    hon = H[H.y_bh == 0].groupby("bin").agg(hops=("forwarded", "size"), observed_fr=("forwarded", "mean")).reset_index()
    hon["frexp"] = [fe(b + 0.05) for b in hon.bin]; hon["abs_err"] = (hon.observed_fr - hon.frexp).abs()
    hon.to_csv(OUT / "lq_validation_hops.csv", index=False)
    W["group"] = np.where(W.y_bh == 0, "honest", "attacker p=" + W.p.round(1).astype(str))
    alarm = W.groupby(["group", "bin"]).agg(windows=("phat", "size"), share_phat_gt_05=("phat", lambda x: float((x > 0.5).mean())),
                                            phat_mean=("phat", "mean")).reset_index()
    alarm.to_csv(OUT / "lq_validation_windows.csv", index=False)
    S = dict(runs=runs, honest_hops=int((H.y_bh == 0).sum()),
             weighted_abs_error=float((hon.abs_err * hon.hops).sum() / hon.hops.sum()),
             honest_windows=int((W.y_bh == 0).sum()), honest_share_phat_gt_05=float((W[W.y_bh == 0].phat > 0.5).mean()),
             attacker_share_phat_gt_05={str(g): float((d.phat > 0.5).mean()) for g, d in W[W.y_bh == 1].assign(pr=lambda x: x.p.round(1)).groupby('pr')})
    json.dump(S, open(OUT / "lq_validation_summary.json", "w"), indent=2); print(json.dumps({k: v for k, v in S.items() if k != "runs"}, indent=1))
    print(hon.round(3).to_string()); print(alarm.round(3).to_string())


def revocation():
    """CA revocation across pseudonyms on the E4 test seeds (V3 = deployed system, data/e4/eval/V3)."""
    d = Path(A.evdir) if A.evdir else DATA / "e4" / "eval" / "V3"
    thr = Path(A.thr) if A.thr else RES / "step14_E4" / "E4_thresholds.json"
    THETA = float(json.load(open(thr))["V3"]["theta"])
    rows, per_run = [], []
    for f in sorted(d.glob("*.parquet")):
        # same identity definition as E4 (all rows of an identity; detected when its trust falls below the V3 theta)
        x = pd.read_parquet(f, columns=["run_id", "seed", "t", "phys_id", "identity_id", "y_mal", "trust"])
        ids = x.groupby("identity_id").agg(phys=("phys_id", "first"), y=("y_mal", "max"), t_first=("t", "min"), t_last=("t", "max"))
        bl = x[x.trust < THETA].groupby("identity_id").t.min()
        ids["t_bl"] = bl.reindex(ids.index)
        veh_t = ids.groupby("phys").t_bl.min()                     # first blacklisting of any pseudonym of the vehicle
        for D in (None, 1.0, 5.0, 30.0):
            if D is None:
                tb = ids.t_bl
            else:
                tv = ids.phys.map(veh_t) + D
                tb = pd.concat([ids.t_bl, tv.where(tv <= ids.t_last)], axis=1).min(axis=1)   # revoked while still active
            flag = tb.notna()
            mal, hon = ids.y == 1, ids.y == 0
            tp, fp, fn = int((flag & mal).sum()), int((flag & hon).sum()), int((~flag & mal).sum())
            # attacker airtime left after its vehicle was first caught: share of its beacons after veh_t that are not excluded
            xa = x[x.y_mal == 1].assign(tv=lambda z: z.phys_id.map(veh_t), tb=lambda z: z.identity_id.map(tb))
            after = xa[xa.t > xa.tv]
            leak = float(((after.tb.isna()) | (after.t < after.tb)).mean()) if len(after) else np.nan
            per_run.append(dict(run_id=f.stem, seed=int(x.seed.iloc[0]), delay=("none" if D is None else D), tp=tp, fp=fp, fn=fn,
                                honest=int(hon.sum()), malicious=int(mal.sum()),
                                tpr=tp / max(1, int(mal.sum())), fpr=fp / max(1, int(hon.sum())),
                                f1=2 * tp / max(1, 2 * tp + fp + fn), attacker_beacons_after_detection_active=leak,
                                honest_vehicles_excluded=int(ids[hon & flag].phys.nunique())))
    R = pd.DataFrame(per_run); R.to_csv(OUT / "revocation_per_run.csv", index=False)
    S = R.groupby("delay")[["tpr", "fpr", "f1", "attacker_beacons_after_detection_active", "honest_vehicles_excluded"]].agg(["mean", "std"])
    S.columns = [f"{a}_{b}" for a, b in S.columns]; S.to_csv(OUT / "revocation_summary.csv"); print(S.round(4).to_string())


def cluster_boot(diff, seeds, n=10000, key="x"):
    """Mean paired difference with a 95 % bootstrap interval that resamples whole seeds (runs of one seed together)."""
    import zlib
    rng = np.random.default_rng(zlib.crc32(key.encode()))
    df = pd.DataFrame(dict(d=diff, s=seeds)).dropna()
    us = df.s.unique(); grp = {k: g.d.values for k, g in df.groupby("s")}
    bs = []
    for _ in range(n):
        pick = rng.choice(us, len(us), replace=True)
        bs.append(np.concatenate([grp[k] for k in pick]).mean())
    by_seed = df.groupby("s").d.mean()
    return dict(mean_diff=float(df.d.mean()), ci_low=float(np.percentile(bs, 2.5)), ci_high=float(np.percentile(bs, 97.5)),
                n_runs=len(df), n_seeds=len(us), seeds_positive=int((by_seed > 0).sum()), seeds_negative=int((by_seed < 0).sum()))


def seed_of(rid):
    return int(str(rid)[1:3])


def seedboot():
    rows = []
    # Part B: proposed (standalone) minus each method, identity F1 per run
    for t in ("sybil", "blackhole", "full"):
        f = RES / f"step14B_{t}_per_run_eps150.csv"
        if not f.is_file():
            continue
        P = pd.read_csv(f).pivot(index="run_id", columns="method", values="f1")
        ref = "Proposed (standalone)"
        for m in P.columns:
            if m != ref:
                rows.append(dict(experiment="PartB", table=t, comparison=f"{ref} - {m}", metric="identity F1",
                                 **cluster_boot(P[ref] - P[m], [seed_of(r) for r in P.index], key=f"B{t}{m}")))
    # E2: D4 minus each detector, identity F1 per run
    f = RES / "step14_E2E3" / "E2_per_run.csv"
    if f.is_file():
        E = pd.read_csv(f); E["f1"] = 2 * E.i_tp / (2 * E.i_tp + E.i_fp + E.i_fn).replace(0, np.nan)
        P = E.pivot(index="run_id", columns="detector", values="f1"); ref = [c for c in P.columns if c.startswith("D4")][0]
        for m in P.columns:
            if m != ref:
                rows.append(dict(experiment="E2", table="campaign C", comparison=f"D4 - {m}", metric="identity F1",
                                 **cluster_boot(P[ref] - P[m], [seed_of(r) for r in P.index], key=f"E2{m}")))
    # E4: V3 minus each variant, F1 (malicious) per run
    f = RES / "step14_E4" / "E4_detection_per_run.csv"
    if f.is_file():
        P = pd.read_csv(f).pivot(index="run_id", columns="variant", values="f1_mal")
        for m in P.columns:
            if m != "V3":
                rows.append(dict(experiment="E4", table="ablation", comparison=f"V3 - {m}", metric="F1 (malicious)",
                                 **cluster_boot(P["V3"] - P[m], [seed_of(r) for r in P.index], key=f"E4{m}")))
    # E1 pipeline: CAL minus FIX per fleet
    f = RES / "step14_E1" / "E1_pipeline_per_run.csv"
    if f.is_file():
        E = pd.read_csv(f)
        for mix, g in E.groupby("mix"):
            for met in ("f1_sybil", "fpr"):
                P = g.pivot(index="run_id", columns="method", values=met)
                rows.append(dict(experiment="E1", table=mix, comparison="CAL - FIX", metric=met,
                                 **cluster_boot(P["CAL"] - P["FIX"], [seed_of(r) for r in P.index], key=f"E1{mix}{met}")))
    # E7: R4 minus R3 per run (mean over training seeds)
    f = RES / "step14_E7" / "E7_test_per_run_mean_over_training_seeds.csv"
    if f.is_file():
        E = pd.read_csv(f)
        for st, g in E.groupby("set"):
            for met in ("pdr", "drops"):
                P = g.pivot(index="run_id", columns="system", values=met)
                r4 = [c for c in P.columns if c.startswith("R4")][0]; r3 = [c for c in P.columns if c.startswith("R3")][0]
                rows.append(dict(experiment="E7", table=st, comparison=f"{r4} - {r3}", metric=met,
                                 **cluster_boot(P[r4] - P[r3], [seed_of(r) for r in P.index], key=f"E7{st}{met}")))
    R = pd.DataFrame(rows); R.to_csv(OUT / "seed_cluster_bootstrap.csv", index=False); print(R.round(4).to_string())


def fprbound():
    """Rule-of-three style exact 95 % upper bound (Clopper-Pearson) for false-positive rates observed as 0."""
    from scipy.stats import beta
    rows = []
    f = RES / "step14_E1" / "E1_score_per_run.csv"
    if f.is_file():
        E = pd.read_csv(f)
        for (mix, m), g in E.groupby(["mix", "method"]):
            for c in "HML":
                k, n = f"fp_{c}", f"n_honest_{c}"
                if k in g and n in g and g[n].sum() > 0:
                    x, N = int(g[k].sum()), int(g[n].sum())
                    rows.append(dict(source="E1 score", fleet=mix, method=m, cls=c, fp=x, n=N, fpr=x / N,
                                     upper95=float(beta.ppf(0.95, x + 1, N - x)) if x < N else 1.0))
    R = pd.DataFrame(rows); R.to_csv(OUT / "fpr_upper_bounds.csv", index=False); print(R.round(4).to_string())


if __name__ == "__main__":
    if A.token:
        token_anonymity()
    if A.lq:
        lq_validation()
    if A.revocation:
        revocation()
    if A.seedboot:
        seedboot()
    if A.fprbound:
        fprbound()
