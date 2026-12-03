"""Step 17 (D17.1): rebuild every result with the unlinkable profile token. Written by Claude, 2026-12-01.

Why: the fog node must not link the pseudonyms of one vehicle (otherwise Sybil identities could be found by counting
pseudonyms per certificate). The CAL expected time now uses a profile token (src/vdf_scoring.profile_to_token,
config vdf.profile_token) and a time-aware profile lookup. No simulation is repeated; every dataset is rebuilt from the
stored logs and every detector, router and experiment that depends on the CAL score is rerun with its own scripts.

Stages (each writes results/step17/stages/<name>.ok; rerun resumes after the last finished stage, --from NAME forces):
  archive   copy old results/models/manifest to *_superseded_linkable_2026-12-01 and remove the caches that the
            experiment scripts would otherwise reuse (CAL-dependent models, eval copies, E4/E7 intermediate files)
  build     rebuild all datasets in data/manifest.csv from logs/ (token on), update the manifest
  windows / detector / theta / apply / d12final / routing      Steps 11-13 (theta re-tuned on validation)
  partB / e4 / e1 / e2e3 / e6 / e6b / e7                        Step 14 experiments (E5 does not use the CAL score)
"""
from __future__ import annotations
import argparse, hashlib, json, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
PY = sys.executable
RES, MODELS, DATA = ROOT / "results", ROOT / "models", ROOT / "data"
ST = RES / "step17" / "stages"; ST.mkdir(parents=True, exist_ok=True)
TAG = "superseded_linkable_2026-12-01"
ap = argparse.ArgumentParser(); ap.add_argument("--from", dest="start", default=None); ap.add_argument("--only", default=None)
A = ap.parse_args()
T0 = time.time()


def log(m):
    print(f"[{(time.time() - T0) / 60:7.1f} min] {m}", flush=True)


def run(*args):
    log("RUN " + " ".join(args))
    r = subprocess.run([PY, "-W", "ignore", "-u", *args], cwd=ROOT)
    if r.returncode != 0:
        raise SystemExit(f"stage command failed ({r.returncode}): {' '.join(args)}")


def stage_archive():
    arch_r, arch_m = RES / TAG, ROOT / f"models_{TAG}"
    arch_r.mkdir(exist_ok=True); arch_m.mkdir(exist_ok=True)
    shutil.copy2(DATA / "manifest.csv", arch_r / "manifest.csv")
    shutil.copy2(MODELS / "thresholds.json", arch_m / "thresholds.json")
    moves = [p for p in RES.iterdir() if p.name.startswith(("step12", "step13", "step14_E1", "step14_E2E3", "step14_E4",
                                                              "step14_E6", "step14_E7", "step14B"))]
    for p in moves:
        shutil.move(str(p), str(arch_r / p.name))
    for p in list(MODELS.iterdir()):
        if p.name != "thresholds.json":
            shutil.move(str(p), str(arch_m / p.name))
    for d in ("eval_CD", "eval_EFG", "e4/NOW", "e4/eval", "e4/win_FIX"):
        if (DATA / d).exists():
            shutil.move(str(DATA / d), str(DATA / f"{d.replace('/', '_')}_{TAG}"))
    log(f"archived {len(moves)} result entries and the models to {arch_r.name} / {arch_m.name}")


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


_W = {}


def _build_one(rid):
    """Worker: rebuild one dataset from its logs (token on) and write parquet + csv."""
    if not _W:
        from src.config_loader import load_config
        from src.vdf_scoring import load_calibration_constants
        from src.black_hole_monitor import build_calibrated_frexp_evaluator
        cfg = load_config(); cc = load_calibration_constants()
        _W.update(cfg=cfg, cc=cc, fe=build_calibrated_frexp_evaluator(cc))
    from src.step10_dataset import build_step10_dataset_for_run, save_dataset_artifacts
    df = build_step10_dataset_for_run(run_dir=ROOT / "logs" / rid, cfg=_W["cfg"], calibration_constants=_W["cc"], frexp_evaluator=_W["fe"])
    _, _, sp, sc = save_dataset_artifacts(df, rid, DATA)
    return rid, len(df), int(df["identity_id"].nunique()), int(df["phys_id"].nunique()), sp, sc


def stage_build():
    import pandas as pd
    from concurrent.futures import ProcessPoolExecutor, as_completed
    from src.config_loader import load_config
    cfg = load_config()
    assert cfg["vdf"]["profile_token"]["enabled"], "profile token must be enabled"
    chash = hashlib.sha256(json.dumps(cfg, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    man = pd.read_csv(DATA / "manifest.csv")
    done = RES / "step17" / "build_done.txt"
    finished = {}
    if done.is_file():                                   # lines: run_id config_hash
        for line in done.read_text().split("\n"):
            if line.strip():
                r, h = (line.split() + [""])[:2]
                finished[r] = h
    todo = [r for r in man.run_id if finished.get(r) != chash]
    log(f"build: {len(todo)} of {len(man)} datasets to rebuild (config {chash}), 4 workers")
    with ProcessPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(_build_one, r) for r in todo]
        for k, f in enumerate(as_completed(futs), 1):
            rid, rows, ids, phys, sp, sc = f.result()
            i = man.index[man.run_id == rid][0]
            man.loc[i, ["rows", "identities", "physical_vehicles", "sha256_parquet", "sha256_csv", "config_hash"]] = [rows, ids, phys, sp, sc, chash]
            man.to_csv(DATA / "manifest.csv", index=False)
            with open(done, "a") as fh:
                fh.write(f"{rid} {chash}\n")
            log(f"build {k}/{len(todo)} {rid}")


def stage_theta():
    """Write the trust threshold re-tuned on validation (Step 12 blacklist analysis) into models/thresholds.json."""
    s = json.load(open(RES / "step12_blacklist_summary.json"))
    th = json.load(open(MODELS / "thresholds.json"))
    rule = next(r for r in s["rules_comparison"] if str(r.get("rule", "")).lower().startswith("trust"))
    th["trust"] = dict(theta=round(float(s["val_theta_star"]), 4), decision="D12.1 (re-tuned on validation, D17.1)",
                       val_f_beta=rule.get("val_f_beta"), val_precision=rule.get("val_precision"), val_recall=rule.get("val_tpr"),
                       val_f1=rule.get("val_f1"), val_fpr=rule.get("val_fpr"), val_median_delay=rule.get("val_median_delay"))
    json.dump(th, open(MODELS / "thresholds.json", "w"), indent=2)
    log(f"theta = {th['trust']['theta']}")


STAGES = [
    ("hwbench", lambda: run("scripts/step17_hw_benchmark.py", "laptop")),   # first: needs a quiet machine
    ("tests", lambda: run("-m", "pytest", "-q", "-x")),
    ("archive", stage_archive),
    ("build", stage_build),
    ("windows", lambda: run("scripts/run_step11_windows.py")),
    ("detector", lambda: run("scripts/run_step12_detector.py")),
    ("blacklist", lambda: run("scripts/run_step12_blacklist_analysis.py")),
    ("theta", stage_theta),
    ("apply", lambda: run("scripts/apply_d12_1_blacklist.py")),
    ("d12final", lambda: run("scripts/run_step12_d12_1_final.py")),
    ("routing", lambda: run("scripts/run_step13_routing.py", "--retrain")),
    ("partB", lambda: run("scripts/step14_partB_fair.py", "--out-suffix", "_eps150")),
    ("e4", lambda: run("scripts/step14_e4_ablation.py", "--all")),
    ("e1", lambda: run("scripts/step14_e1_full.py", "--score", "--pipeline")),
    ("e2e3", lambda: run("scripts/step14_e2_e3.py", "--train-d3", "--writeback", "--e2", "--e3")),
    ("e6", lambda: run("scripts/step14_e6.py", "--writeback", "--analyse")),
    ("e6b", lambda: run("scripts/step14_e6b_undertime.py")),
    ("e7", lambda: run("scripts/step14_e7_router_tuning.py", "--tune", "--test")),
]

def main():
    names = [n for n, _ in STAGES]
    start = names.index(A.start) if A.start else 0
    for n, fn in STAGES[start:]:
        if A.only and n not in A.only.split(","):
            continue
        if (ST / f"{n}.ok").is_file() and not A.start:
            log(f"stage {n}: done before, skipped"); continue
        log(f"=== stage {n}")
        fn()
        (ST / f"{n}.ok").write_text(time.strftime("%Y-%m-%d %H:%M:%S"))
    log("all stages finished")


if __name__ == "__main__":
    main()
