"""Smoke test for campaigns E, F, G features (Claude, 2026-11-29). Exit code 0 only if every check passes.

Three short runs (N = 50, 120 s, seed 99, S1 attackers, rho 0.20, Mix-1):
  E: sigma_L = 0.20  -> spread of log(normalised calibration compute time) of honest vehicles ~ 0.20
  F: m_cal = 2       -> every calibration session has exactly 2 puzzles (calibration_answers / details)
  G: sandbag = 2.0   -> S1 attackers' normalised calibration compute time ~ 2x honest vehicles'
Normalised compute time per puzzle: C * s_class * true_speed_factor / T  (= t_ref * u * sandbag, E6).
"""
import json, sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.run_simulation import run_sim

S_CLASS = {"H": 1.0, "M": 0.5, "L": 0.25}
RUNS = {
    "smoke_efg_sig20": dict(sigma_l=0.20, m_cal=6, sandbag_factor=1.0),
    "smoke_efg_mcal02": dict(sigma_l=0.08, m_cal=2, sandbag_factor=1.0),
    "smoke_efg_sb20": dict(sigma_l=0.08, m_cal=6, sandbag_factor=2.0),
}
ok = True


def check(cond, msg):
    global ok
    print(("PASS " if cond else "FAIL ") + msg, flush=True)
    ok = ok and bool(cond)


def norm_compute(run):
    d = ROOT / "logs" / run
    ca = pd.read_csv(d / "calibration_answers.csv")
    at = pd.read_csv(d / "attackers.csv")
    ca = ca.merge(at[["phys_id", "scenario", "true_speed_factor", "device_class"]].rename(columns={"device_class": "cls"}),
                  on="phys_id", how="left")
    ca["nc"] = ca["C"] * ca["cls"].map(S_CLASS) * ca["true_speed_factor"] / ca["T"]
    return ca, at


for run, kw in RUNS.items():
    res = run_sim(seed=99, n=50, sim_time_s=120.0, rho=0.20, scenario="S1", mix="Mix-1", p=0.0, run_id=run, **kw)
    check(res.get("returncode") == 0, f"{run}: simulation exit code 0")
    st = json.load(open(ROOT / "logs" / run / "run_settings.json"))
    check(abs(st.get("sigma_L", -1) - kw["sigma_l"]) < 1e-9 and st.get("m_cal") == kw["m_cal"]
          and abs(st.get("sandbag_factor", -1) - kw["sandbag_factor"]) < 1e-9, f"{run}: run_settings records {kw}")

# E: noise level (within-vehicle spread removes vehicle-level speed factors; expected ~ sigma_L * sqrt(5/6))
def within_sd(c):
    h = c[c.scenario == "S0"].copy(); h["l"] = np.log(h["nc"])
    h["d"] = h["l"] - h.groupby(["phys_id", "attempt"])["l"].transform("mean")
    return h["d"].std()
ca, _ = norm_compute("smoke_efg_sig20")
cg_ref, _ = norm_compute("smoke_efg_sb20")
sd, sd8 = within_sd(ca), within_sd(cg_ref)
check(0.14 <= sd <= 0.24 and 0.05 <= sd8 <= 0.10, f"E: within-vehicle log-spread honest = {sd:.3f} at sigma_L 0.20 (expect ~0.18), {sd8:.3f} at 0.08 (expect ~0.073)")
ca8, _ = norm_compute("smoke_efg_mcal02")

# F: m_cal = 2
cnt = ca8.groupby(["phys_id", "attempt"]).size()
det = pd.read_csv(ROOT / "logs" / "smoke_efg_mcal02" / "calibration_details.csv")
check(len(cnt) > 0 and (cnt == 2).all(), f"F: puzzles per calibration session = {sorted(cnt.unique().tolist())} (expect [2])")
check(len(det) > 0 and (det["n_msgs"] == 4).all(), f"F: messages per session = {sorted(det['n_msgs'].unique().tolist())} (expect [4])")
prof = pd.read_csv(ROOT / "logs" / "smoke_efg_mcal02" / "profiles.csv")
check(len(prof) > 0 and prof["profile_ok"].mean() > 0.5, f"F: share of valid profiles with m_cal = 2 is {prof['profile_ok'].mean():.2f} (sigma fallback D14.2)")

# G: sandbagging
cg, at = norm_compute("smoke_efg_sb20")
r = cg.loc[cg.scenario == "S1", "nc"].median() / cg.loc[cg.scenario == "S0", "nc"].median()
check(1.7 <= r <= 2.3, f"G: attacker/honest normalised calibration compute time = {r:.2f} (expect ~2.0)")
check(set(at.loc[at.scenario == "S0", "sandbag_factor"]) == {1.0} and set(at.loc[at.scenario == "S1", "sandbag_factor"]) == {2.0},
      "G: sandbag factor 2.0 only on S1 attackers in attackers.csv (ground truth only)")
vdf = pd.read_csv(ROOT / "logs" / "smoke_efg_sb20" / "vdf_events.csv")
print("vdf_events columns:", list(vdf.columns))

print("ALL CHECKS PASSED" if ok else "SMOKE TEST FAILED", flush=True)
sys.exit(0 if ok else 1)
