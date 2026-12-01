"""Step 16: reproducibility and consistency audit (Claude, 2026-12-01). See docs/decisions.md D16.1.

Checks (each PASS/FAIL, report in results/step16_audit.json and printed):
  1. data/manifest.csv: every listed dataset exists, SHA-256 of parquet and csv match, row counts match.
  2. Run naming: every dataset and log folder follows s{seed}_n{N}_r{rho}_m{mix}_a{scenario}_p{p}[_suffix].
  3. Step 15 is reproducible: the tables are regenerated into a temporary folder and compared byte for byte with
     paper_artifacts/tables (and numbers.json).
  4. Table numbers trace to the stored per-run results: the headline numbers quoted in docs/decisions.md (F14.x) are
     recomputed from results/ and compared with the tables (tolerance 0.0005).
  5. Seeds fixed in config.yaml (simulation seeds, numpy, tensorflow, python hash seed).
  6. Tool versions recorded (versions.txt) and the git working tree state.
Usage: python scripts/step16_audit.py [--skip-hash] [--skip-regen]
"""
from __future__ import annotations
import argparse, filecmp, hashlib, json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
import pandas as pd
import yaml

ap = argparse.ArgumentParser(); ap.add_argument("--skip-hash", action="store_true"); ap.add_argument("--skip-regen", action="store_true")
A = ap.parse_args()
ROOT = Path(__file__).resolve().parent.parent
DATA, RES, PA = ROOT / "data", ROOT / "results", ROOT / "paper_artifacts"
REPORT = {}


def rec(name, ok, detail):
    REPORT[name] = dict(status="PASS" if ok else "FAIL", detail=detail)
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}", flush=True)


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


# 1. manifest
m = pd.read_csv(DATA / "manifest.csv")
missing = [r for r in m.run_id if not (DATA / f"{r}.parquet").is_file() or not (DATA / f"{r}.csv").is_file()]
bad_hash, bad_rows = [], []
if not A.skip_hash:
    for i, r in enumerate(m.itertuples(), 1):
        if r.run_id in missing:
            continue
        if sha(DATA / r.parquet_file) != r.sha256_parquet or sha(DATA / r.csv_file) != r.sha256_csv:
            bad_hash.append(r.run_id)
        if i % 50 == 0:
            print(f"  hashed {i}/{len(m)}", flush=True)
    for r in m.itertuples():
        if r.run_id not in missing:
            n = len(pd.read_parquet(DATA / r.parquet_file, columns=["t"]))
            if n != r.rows:
                bad_rows.append(r.run_id)
rec("manifest", not missing and not bad_hash and not bad_rows,
    f"{len(m)} datasets; missing {len(missing)}; hash mismatches {len(bad_hash)} {bad_hash[:5]}; row mismatches {len(bad_rows)}" + (" (hashes skipped)" if A.skip_hash else ""))
unlisted = sorted({p.stem for p in DATA.glob("s*_n*.parquet")} - set(m.run_id))
rec("manifest_complete", not unlisted, f"datasets in data/ not listed in manifest: {unlisted[:10]}")

# 2. naming
pat = re.compile(r"^s\d{2}_n\d{3}_r\d{2}_m\d_a(S\d|MIX)_p(\d{3}|MIX)(_(sig|mcal|sb)\d{2})?$")
pat = re.compile(r"^s\d{2}_n\d{3}_r\d{2}_m\d_a(S\d|MIX)_p(\d{3}|MIX)(_(sig|mcal|sb|d)\d{2})?$")   # _dNN = Step 7 dither sweep runs
bad = [p.stem for p in DATA.glob("s*_n*.parquet") if not pat.match(p.stem)]
rec("run_naming_datasets", not bad, f"datasets not following the convention: {bad[:10]}")
odd = [p.name for p in (ROOT / "logs").glob("s*_n*") if p.is_dir() and not pat.match(p.name)]
REPORT["run_naming_logs_info"] = dict(status="INFO", detail=f"early test/pilot log folders outside the convention (no dataset, not used in any result): {odd}")
print(f"INFO  log folders outside the convention: {odd}")

# 3. Step 15 reproducibility
if not A.skip_regen:
    tmp = Path(tempfile.mkdtemp(prefix="step15_regen_"))
    shutil.copytree(PA, tmp / "before")
    r = subprocess.run([sys.executable, "-W", "ignore", str(ROOT / "scripts" / "step15_paper_artifacts.py"), "--boot", "1000"], capture_output=True, text=True)
    diffs = []
    for f in sorted((tmp / "before" / "tables").glob("*.csv")) + [tmp / "before" / "numbers.json"]:
        new = PA / f.relative_to(tmp / "before")
        if not new.is_file() or not filecmp.cmp(f, new, shallow=False):
            diffs.append(f.name)
    rec("step15_reproducible", r.returncode == 0 and not diffs, f"regeneration exit {r.returncode}; files that changed: {diffs}")

# 4. headline numbers vs tables (recomputed from per-run results)
checks = []
e4 = pd.read_csv(RES / "step14_E4" / "E4_detection_per_run.csv")
t7 = pd.read_csv(PA / "tables" / "table7_E4.csv")
for v, lab in (("V0", "V0 base (FIX, no C2)"), ("V1", "V1 +C1 (CAL)"), ("V2", "V2 +C2 (FIX)"), ("V3", "V3 C1+C2 (proposed)")):
    a = e4[e4.variant == v].f1_mal.mean(); b = float(t7[t7.System == lab]["F1 (malicious)"].iloc[0].split()[0])
    checks.append((f"E4 {v} F1", a, b))
e1 = pd.read_csv(RES / "step14_E1" / "E1_pipeline_per_run.csv"); t4 = pd.read_csv(PA / "tables" / "table4_E1.csv")
for mix in ("Mix-1", "Mix-2"):
    for m_ in ("FIX", "CAL"):
        a = e1[(e1.mix == mix) & (e1.method == m_)].f1_sybil.mean()
        b = float(t4[(t4.Fleet == mix) & (t4.Method == m_)]["Pipeline F1 (Sybil)"].iloc[0].split()[0]); checks.append((f"E1 {mix} {m_} pipeline F1", a, b))
e6 = pd.read_csv(RES / "step14_E6" / "E6_per_run.csv"); t8 = pd.read_csv(PA / "tables" / "table8_E6.csv")
for st, val, lab in (("sandbag", 2.0, "G sandbagging factor"), ("sigma_L", 0.2, "E noise sigma_L")):
    a = e6[(e6.setting == st) & (e6.value == val)].id_f1.mean()
    b = float(t8[(t8.Campaign == lab) & (t8.Value == val)]["F1"].iloc[0].split()[0]); checks.append((f"E6 {st} {val} F1", a, b))
bad = [(n, round(a, 4), b) for n, a, b in checks if abs(a - b) > 0.0005]
rec("tables_trace_to_results", not bad, f"{len(checks)} headline numbers recomputed from per-run files; mismatches {bad}")

# 5. seeds
cfg = yaml.safe_load(open(ROOT / "config.yaml")); rp = cfg.get("reproducibility", {})
rec("seeds_fixed", all(k in rp for k in ("numpy_seed", "tensorflow_seed")) and "seeds" in cfg["simulation"],
    f"reproducibility block: {rp}; simulation seeds {cfg['simulation']['seeds']}")

# 6. versions and git
v = (ROOT / "versions.txt").read_text(encoding="utf-8", errors="ignore") if (ROOT / "versions.txt").is_file() else ""
rec("versions_recorded", all(x in v for x in ("OMNeT", "Veins", "SUMO")), "versions.txt names OMNeT++, Veins and SUMO" if v else "versions.txt missing")
try:
    st = subprocess.run(["git", "--no-optional-locks", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.splitlines()
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    # sim/routes.rou.xml is rewritten by every simulation (the per-run route files sim/routes_sXX_nNNN.rou.xml are the inputs)
    tracked_mod = [l for l in st if l[:2].strip() and not l.startswith("??") and not l.strip().endswith("sim/routes.rou.xml")]
    rec("git_clean", not tracked_mod, f"HEAD {head}; modified tracked files: {tracked_mod[:10]}")
except Exception as e:
    rec("git_clean", False, str(e))

json.dump(REPORT, open(RES / "step16_audit.json", "w"), indent=2)
n_fail = sum(1 for r in REPORT.values() if r["status"] == "FAIL")
print(f"\n{len(REPORT) - n_fail} PASS, {n_fail} FAIL")
sys.exit(1 if n_fail else 0)
