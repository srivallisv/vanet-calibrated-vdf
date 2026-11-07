# Project Resume Guide: VANET Journal (C1/C2)

**Status:** Project paused after **Step 6 (Approved)**.
**Date of Pause:** 2026-11-07
**Resume Target:** After 16 November 2026.

---

## 1. Last Approved Step
- **Step 6: Compute VDF score with four methods (FIX, CLS, CAL, ORC) (C1 Core)** — **APPROVED**.
- Master git tag: `pause-after-step-6`.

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
| Research Findings | F6.1 – F6.3 | RECORDED | Tight tolerance dynamics (F6.1), clean vs attack $r_{ref}$ delay (F6.2), all-H MAC contention bursts in Mix-0 (F6.3). |

**Current Open Issues:** **ZERO (0)** open issues blocking execution.

---

## 3. Known Follow-Ups for Upcoming Steps

### Step 7 (Layer-1 Feature Extraction & Heuristic Baseline Scoring):
1. **Displacement Floor:** Spatial score E18 must use $d_{min} = 1.0$ m (Decision D4.9, configured at `config.yaml:layer1.d_min`) to prevent floating-point division spikes for stationary vehicles.
2. **Active no_response Rule:** Rule R2 is the default active rule (`config.yaml:vdf.no_response_rule: R2`), requiring consecutive missed in-range puzzles to trigger score 1.0. Rule G must remain accessible for sensitivity analysis.
3. **Beacon Regularity:** Vehicle beacon timers are desynchronized with no artificial deferral during calibration (Decision D5.3), preserving true inter-arrival jitter for temporal score E19.
4. **Consistency Score E20:** Mutual consistency between spatial displacement and reported speed factor.

### Step 8 (Black Hole Attacker & CBR Data Traffic):
1. Implementation of CBR communications between vehicle pairs across RSU hops.
2. Puzzle distribution on communication requests (deferred from Step 4 per D4.4).

### Step 10 (Dataset Construction & Feature Engineering):
1. **Multi-RSU Deduplication (Decision D3.3):** Beacons logged at multiple RSUs must be merged by `(identity_id, seq_num)` from the fog view before calculating rolling window features (`beacon_interval`, `neighbor_count`).
2. **Profile & VDF Joining:** Merge latest profile $err_v, a_v, r_v$ and latest VDF puzzle score within 10 s; mark missing or dropped (`busy_calibrating = 1`) events with $vdf\_missing = 1$ and $vdf\_score = 0$.

### Step 14 (Evaluation E6 - Class Cheating):
1. Finding F6.1: CLS relies on self-declared hardware class; E6 tests cheating attackers claiming slow class M/L on fast H hardware, where CAL will outperform CLS.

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

# 5. Run full test suite
pytest
```

---

## 5. Exact Next Step

**Step 8: Simulate data packets, geographic routing, packet dropping, and overhearing.**
- Reference: Guide Step 8 and Section 5A.4.
- Scope: Implement greedy forwarding, black-hole / gray-hole dropping, and passive overhearing in OMNeT++/Veins.
- Prerequisite: Step 7 gate approval from user. Do NOT start before approval.

