# Project Resume Guide: VANET Journal (C1/C2)

**Status:** Project paused after **Step 7 Follow-Up (Open Issue F7.4 Completed)**.
**Date of Pause:** 2026-11-07
**Resume Target:** After 16 November 2026.

---

## 1. Last Approved Step
- **Step 7: Compute other Layer-1 scores and suspicion score (C1 Suspicion Score Level) & Open Issue F7.4 Follow-Up** — **COMPLETED**.
- Master git tag: `pause-after-step-7-f74`.

---

## 2. State of Decisions and Open Issues

| Category | Decision IDs | Status | Notes |
|---|---|---|---|
| Project Architecture & Setup | D0.1 – D0.8 | ADOPTED | From-scratch mode, config.yaml authority, pinned dependencies. |
| SUMO & Radio Network Simulation | D1.1 – D1.7 | ADOPTED | 4x4 road grid, desynchronized beacon timers, SUMO coordinate mapping, dual-slope radio. |
| Issue: Cell-edge radio packet loss | D1.8 | **RESOLVED** | Resolved by unicast ACKs/retries (D4.1) and in-range window filtering (D4.2). |
| Hardware Benchmark Calibration | D2.1 | ADOPTED | Host laptop class H benchmark $t_{ref} = 7.2635\ \mu\text{s}$, fleet mix ratios verified. |
| Vehicle Identities & Threat Model | D3.1 – D3.2 | ADOPTED | Pre-run route vehicle attacker sampling, opaque pseudonym hashes. |
| Deduplication Note for Step 10 | D3.3 | ADOPTED | Pipeline must merge multi-RSU duplicate receptions per `(identity, seq_num)`. |
| VDF Mechanics & Contention | D4.1 – D4.9 | ADOPTED | AC_BE unicast with 15 retries, staggered RSU broadcasts, difficulty scale x10 ($T \in [5000, 30000]$), small displacement floor $d_{min}=1.0$ m (D4.9). |
| Issue: Cell-edge no_response scoring | D4.10 | **RESOLVED** | Resolved by active adoption of Rule R2 (D6.2). |
| Calibration Protocol & Robust OLS | D5.1 – D5.4 | ADOPTED | 6-puzzle unicast calibration, `busy_calibrating` flag (D5.2), beacon deferral removed (D5.3), robust OLS with $3 \times \text{MAD}$ outlier rejection (D5.4). |
| Step 6 VDF Scoring & Constants | D6.1 – D6.2 | ADOPTED | Clean-run MAD scale $\sigma_{fleet} = 0.1300$, $\delta_{fleet} = 0.2600$, active Rule R2 adoption. |
| Step 7 Layer-1 Heuristics & Weights | D7.1 – D7.5 | ADOPTED | Deduplication (D7.1), realistic Sybil walk $\sigma_{step}=1.0\text{ m}$ (D7.2), dynamic shares weighting with $\tau=0.25$, sequence-normalized temporal score, sliding 60 s history window, VDF persistence window $n=3$ (D7.3), detection delay from first beacon & gate report saved file rule (D7.4), round correction for common-mode network delay (D7.5). |
| Research Findings | F6.1 – F7.5 | RECORDED | Tight tolerance dynamics (F6.1), clean vs attack delay (F6.2), Mix-0 contention bursts (F6.3), Mix-2 Class H persistence loop (F7.1), $T_{ss}$ 0.20 floor active throughout (F7.2), Sybil spatial score and speed noise confirmation (F7.3), Mix-0 genuine flag rate gap (F7.4), Byzantine Sybil round inflation and fleet heterogeneity failure under FIX (F7.5). |

### Summary of Open Issue F7.4 Investigation:
- **Provenance Confirmed:** Mix-0 run was verified to have been generated with current code and realistic random-walk Sybil model (`results/step07_provenance.json`).
- **Diagnosis Saved:** `results/step07_f74_causes.json`, `results/step07_f74_rounds.csv`, `results/step07_f74_correlation.json`, `results/step07_f74_consecutive_congestion.json`.
  - Confirmed strong correlation between round answer count and median $R$ ($r = 0.5668, p = 2.4 \times 10^{-16}$) and genuine $D$ ($r = 0.5188, p = 1.6 \times 10^{-13}$).
  - 48.18% of genuine identities experience $\ge 3$ consecutive rounds of high delay in dense intersection zones, preventing $n=3$ temporal filter from rejecting it.
- **Round Correction Evaluated (ON vs OFF):** Saved in `results/step07_f74_recheck.json` and `results/step07_f74_recheck.csv`.
  - With `round_correction = true`: Mix-0 FIX genuine flag rate drops from 12.34% to 0.98% (PASS $\le 2\%$), CAL drops from 22.19% to 7.26% (gap 6.28 pts, mean $|ss\text{ diff}| = 0.0381$, PASS $< 0.05$).
  - Mix-2 CAL genuine flag rate remains strictly $< 0.68\%$ across all classes (PASS $\le 5\%$).
  - Sybil detection remains high (Mix-1: 89.69%, Mix-2: 93.20%, drop $\le 1.22$ points, PASS $\le 3.0$ points).
  - ROC-AUC ordering is fully preserved ($\text{ORC} \ge \text{CAL} > \text{CLS} > \text{FIX}$).
  - Full test suite passes (72/72 tests) with updated `data/baseline_seed01.csv`.

---

## 3. Known Follow-Ups for Upcoming Steps

### Step 8 (Black Hole Attacker & CBR Data Traffic):
1. Implementation of CBR communications between vehicle pairs across RSU hops.
2. Greedy geographic routing, packet dropping (black-hole / gray-hole), and passive 1-hop overhearing in OMNeT++/Veins.
3. Puzzle distribution on communication requests (deferred from Step 4 per D4.4).

### Step 10 (Dataset Construction & Feature Engineering):
1. **Multi-RSU Deduplication (Decision D3.3):** Beacons logged at multiple RSUs must be merged by `(identity_id, seq_num)` from the fog view before calculating rolling window features (`beacon_interval`, `neighbor_count`).
2. **Profile & VDF Joining:** Merge latest profile $err_v, a_v, r_v$ and latest VDF puzzle score within 10 s; mark missing or dropped (`busy_calibrating = 1`) events with $vdf\_missing = 1$ and $vdf\_score = 0$.

### Step 14 (Evaluation E6 - Class Cheating):
1. **Class-Cheating Test E6 (Finding F6.1):** CLS relies on self-declared hardware class; E6 tests cheating attackers claiming slow class M/L on fast H hardware, where CAL will outperform CLS.
2. **Sybil Detection Delay (Decision D7.4):** Sybil detection delay must be measured strictly from the identity's first beacon timestamp (`t_first_beacon`), not from its first evaluated beacon.

### Gate Reporting Rule (Decision D7.4):
- For all future gate reports, every number in a report must come from a saved results file (e.g., `results/stepNN_*.json` or `.csv`) produced by an executable script. List the file names in the report. Do not retype numbers by hand.

---

## 4. Commands to Re-run Latest Verified Runs

All commands assume a PowerShell prompt at repository root `d:\VANET_Journal`:

```powershell
# 1. Activate environment
. tools\env.ps1

# 2. Run clean calibration baseline (Mix-0, rho=0, N=150)
python scripts\run_simulation.py --seed 1 --N 150 --rho 0.00 --mix 0 --scenario aS0 --p-drop p000

# 3. Run verified attack scenarios (Mix-0, Mix-1, Mix-2)
python scripts\run_simulation.py --seed 1 --N 150 --rho 0.20 --mix 0 --scenario aMIX --p-drop pMIX
python scripts\run_simulation.py --seed 1 --N 150 --rho 0.20 --mix 1 --scenario aMIX --p-drop pMIX
python scripts\run_simulation.py --seed 1 --N 150 --rho 0.20 --mix 2 --scenario aMIX --p-drop pMIX

# 4. Evaluate Step 6 VDF scores under Rule R2 and Rule G
python scripts\run_step06_evaluation.py

# 5. Evaluate Step 7 Layer-1 scores and generate baseline
python scripts\run_step07_evaluation.py

# 6. Run full test suite
pytest
```

---

## 5. Exact Next Step

**Step 8: Simulate data packets, geographic routing, packet dropping, and overhearing.**
- Reference: Guide Step 8 and Section 5A.4.
- Scope: Implement greedy forwarding, black-hole / gray-hole dropping, and passive overhearing in OMNeT++/Veins.
- Prerequisite: Step 7 gate approved by user. Resume execution after 16 November 2026. Do NOT start before resuming.

