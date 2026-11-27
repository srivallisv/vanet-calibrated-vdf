# Project Resume Guide: VANET Journal (C1/C2)

> **Update 2026-11-27 (Step 12 Completed; Waiting at Step 12 Gate; Do NOT Start Step 13):**
> - **Step 12 COMPLETED (2026-11-27):**
>   - Decision **D11.1** adopted: Standardized `vdf_q` (col 23) and `fw_n_obs` (col 24) on training windows ($\mu_{23}=1.3973, \sigma_{23}=0.9497; \mu_{24}=14.9322, \sigma_{24}=12.6507$) and updated `data/scaler.pkl`.
>   - Built dual-head CNN-LSTM architecture (Conv1D 64 k3, BN, MaxPool 2, Dropout 0.3, LSTM 64, Dropout 0.3, Dense 32 ReLU, Dense 2 Sigmoid); verified exactly **40,930** trainable parameters (`results/step12_model_summary.txt`).
>   - Trained model on all 2,167,800 training windows using weighted BCE loss (E35, $\omega_S = 1.7689, \omega_B = 2.6112$). Early stopping on validation mean PR-AUC triggered at epoch 11, restoring best weights from epoch 1 (val PR-AUC mean = 0.9101: Sybil 0.9698, BH 0.8505). Model saved to `models/step12_cnn_lstm.keras` (542.6 KB). History and curves saved to `results/step12_training_history.csv` and `results/step12_training_curves.png`.
>   - Tuned thresholds on validation set maximizing $F_{1.5}$ (Equation E36): $\tau_S = 0.3301$ (Val $F_{1.5} = 0.9158$, Prec = 0.9472, Rec = 0.9025) and $\tau_B = 0.4237$ (Val $F_{1.5} = 0.7935$, Prec = 0.6836, Rec = 0.8546). Saved to `models/thresholds.json` and `results/step12_thresholds.json`.
>   - Evaluated held-out test set once:
>     - Natural test standalone: Sybil $F_{1.5}=0.9040$ (AUC-ROC 0.9637, PR-AUC 0.9627), BH $F_{1.5}=0.7690$ (AUC-ROC 0.9110, PR-AUC 0.8199), Malicious $F_{1.5}=0.8743$ (AUC-ROC 0.9513, PR-AUC 0.9531, FPR 6.17%).
>     - Natural test pipeline (gated via E34): Sybil $F_{1.5}=0.8850$, BH $F_{1.5}=0.7605$, Malicious $F_{1.5}=0.8556$, Prec 91.86%, Rec 83.02%, **FPR = 4.84%** (AUC-ROC 0.9185, PR-AUC 0.9178).
>     - Balanced test copy (conference comparison): Standalone Malicious F1=91.12%, $F_{1.5}=89.99%$, AUC-ROC 0.9573, PR-AUC 0.9720; Pipeline Malicious F1=89.79%, $F_{1.5}=87.86%$, FPR 4.82%.
>   - Genuine identity FPR by device class (E43): Class H = 4.78% (9,567 / 200,273), Class M = 4.96% (13,844 / 278,965), Class L = 4.73% (9,812 / 207,254). Classes M and L are not blacklisted more often than Class H.
>   - Written $P_S, P_B, P_{mal}$ (E37), trust (E38), and blacklisted (D8) back to all 60 Campaign A dataset files (`.parquet` and `.csv`) with 0 NaNs. Updated SHA-256 checksums in `data/manifest.csv`. All 105 tests passing.
> - **Next step: Step 13** (Routing environment and DQN router — do NOT start until user explicitly approves and directs).

> **Update 2026-11-27 (Step 11 Completed; Approved):**
> - **Step 11 COMPLETED (2026-11-27):**
>   - Implemented memory-mapped streaming window extraction pipeline (`src/step11_windows.py`, `scripts/run_step11_windows.py`, `tests/test_step11_windows.py`).
>   - Scope: Campaign A (60 runs: seeds 1–10 $\times$ 6 densities $N \in \{50, 100, 150, 200, 250, 300\}$, Mix-1, $\rho = 0.20$, mixed attackers S1–S3). Campaign B (30 runs) and 7 earlier reference runs excluded (reserved for Experiment E1).
>   - Partition: Grouped by `(seed, phys_id)`. Seeds 1–7 = train + validation (5,178 train groups, 916 val groups held out, 15.0% stratified by scenario S0–S3). Seeds 8–10 = test (2,565 groups, untouched until final evaluation). Zero group or pseudonym overlap across splits.
>   - Windows: $W = 7$ consecutive beacons per identity, stride 1, never crossing identity or run boundaries; rows with `warmup_flag == 1` excluded (Decision D10.2). Array shapes:
>     - Train: $2,167,800 \times 7 \times 29$ (`data/train.npz`, 1.7 GB)
>     - Val: $359,869 \times 7 \times 29$ (`data/val.npz`, 285 MB)
>     - Test (Natural): $1,138,086 \times 7 \times 29$ (`data/test.npz`, 898 MB)
>     - Test (Balanced 50/50 Sybil): $813,624 \times 7 \times 29$ (`data/test_balanced.npz`, 642 MB)
>   - Scaling & Weights: `StandardScaler` fitted strictly on 13 raw features over training windows only (`data/scaler.pkl`). Features 14–29 unscaled in native ranges. Class weights E35 from training set: $\omega_S = 1.7689$, $\omega_B = 2.6112$ (`data/class_weights.json`).
>   - Audit: `data/split_manifest.csv` cataloged all 97 runs; `docs/leakage_report.md` documents all 5 checklist verification items. All 98 pytest tests passing.
> - **Next step: Step 12** (Train and tune dual-head CNN-LSTM — do NOT start until user explicitly approves and directs).

> **Update 2026-11-27 (Campaigns A & B Completed; Step 10 Approved for Campaign):**
> - **Campaigns A and B Completed & Verified (2026-11-27):**
>   - 90/90 simulation runs executed successfully (`jobs/03_campaign_AB.cmd`, unbuffered logging to `jobs/03_campaign_AB.log`, status `DONE`).
>   - Campaign A: 60 runs (seeds 1–10 outer, $N \in \{50, 100, 150, 200, 250, 300\}$ inner, Mix-1, $\rho = 0.20$, mixed attackers S1–S3, $p \in \{0.3, 0.5, 0.7, 1.0\}$). Total rows = 4,057,746.
>   - Campaign B: 30 runs (seeds 1–10, $N=150$, fleet mixes Mix-0, Mix-1, Mix-2, S1 only $p=0.0$, data traffic ON). Total rows = 1,894,766.
>   - Summary and pivot tables saved in `results/campaign_AB_summary.csv` and `results/campaign_A_rows_per_seed_N.csv`.
>   - Step 10 criteria verified across all 90 runs: 0 NaNs in the 29 model inputs, exact 76-column schema match with data dictionary, ground-truth label sanity ($y_{sybil}, y_{bh}, y_{mal}$). All scenarios S0–S3 verified present in every seed of Campaign A.
>   - Per-run wall-clock times: $N=50$ (~0.9 min), $N=100$ (~3.2 min), $N=150$ (~6.8 min), $N=200$ (~14.4 min), $N=250$ (~22.6 min), $N=300$ (~36.7 min).
>   - Note: Laptop sleep paused run 69 (`s03_n150_r20_m2_aS1_p000`), which resumed and completed correctly at $t = 600\text{ s}$ with full outputs.
>   - Full mirror on `E:\VANET_Journal_backup_files` verified with all 90 parquet files, 90 csv files, and raw log directories. Git tags `campaign-A` and `campaign-B` pushed to bare backup repository.
> - **Step 10 APPROVED for Campaign (2026-11-27):** Proceeding to Step 11 (Split, clean and build windows) on Campaign A.

> **Update 2026-11-25 (Step 10 Reference Runs Completed; Steps 8 and 9 Approved):**
> - **Step 8 APPROVED (2026-11-25):** CBR data packets (512 B, Δ_pkt = 2 s, >300 m destination), greedy geographic routing via time-window link quality (D8.6), black-hole dropping (scenarios S2, S3 with p in {0.3, 0.5, 0.7, 1.0}), passive watchdog overhearing (τ_fw = 0.3 s). Non-implemented extra puzzle confirmed by user (D8.5).
> - **Step 9 APPROVED (2026-11-25):** Calibrated Isotonic Regression curve for expected forwarding ratio $FR_{exp}(LQ)$ adopted across 5 clean seeds (D9.1). Forwarding observation window $W_f = 30.0\text{ s}$ adopted as default in `config.yaml` based on sensitivity check S9.1 (decision **D9.2**): improves Mix-1 beacon ROC-AUC to 0.7737, per-identity AUC to 0.7930, p=1 detection to 75.91%, and p=0.3 detection to 42.88%, with 10 s and 20 s retained for paper sensitivity analysis.
> - **Step 10 COMPLETED (2026-11-25):** Built unified dataset logging pipeline (`src/step10_dataset.py`, `scripts/run_step10_dataset.py`, `tests/test_step10_dataset.py`). Generated Parquet and CSV files for all 8 official runs (5 clean seeds s01–s05, 3 attacked seed-1 runs Mix-0/1/2) in `data/`, `data/manifest.csv` (rows, SHA-256 checksums, config hash), `docs/data_dictionary.csv`, `results/step10_spotcheck.csv` (20 of 20 random rows verified against raw simulation log lines), `results/step10_label_sanity.csv`, and independent `results/step10_rowcount_breakdown.csv`. Verified all DONE WHEN criteria: 0 NaNs across all 29 model inputs for all 394,710 post-warmup rows; dictionary and files match both ways (76 columns); all ground-truth columns isolated with role `ground_truth`; labels consistent with `attackers.csv` (Decisions **D10.1** and **D10.2**). Redundant `device_class` removed, and `warmup_flag == 1` (~9.9% of rows) exclusion rule for Step 11 windows recorded. Independent row-count accounting verified: physical vehicle-seconds post-60s = 74,820 (Mix-1), identity beacons sent post-60s = 98,964 (Mix-1), share in RSU 300m = 95.24%, beacons received before dedup = 59,929, multi-RSU dedup removed = 2,580, final dataset rows = 57,349 ($59,929 = 2,580 + 57,349$), beacon reception ratio = 58.0% (consistent with clean runs 54%–58%).
> - **Next step: Step 11** (Split, clean and build windows — do not start until user explicitly names it).

> **Update 2026-11-14 (resumed, work now done directly by Claude via job files):**
> - Open issue **F7.4 is RESOLVED** by difficulty dithering, `vdf.dither_range: 0.50` (decision **D7.7**). Mix-0 genuine flag rate FIX 2.43% / CAL 2.31% (was 12.34% / 22.19%). Network-noise term D7.8 tested, not adopted. See `results/step07_f74c_recheck_d50.json`.
> - The official seed-1 runs (standard run ids) are now the dither-0.50 runs; the 0.20 and 0.35 runs keep suffixes `_d20` / `_d35`. `data/calibration_constants.json` is recomputed from the dither-0.50 clean run (σ_fleet 0.0875, unclipped; see F7.7 for the earlier clipping).
> - New way of working: Claude writes `jobs\NN_*.cmd`; the user double-clicks it; Claude reads logs/results directly. Status files: `jobs\NN_*.status`.
> - **Next step: Step 8** (data packets, greedy forwarding, black-hole dropping, overhearing).
> - Correct run command (the old commands in section 4 used non-existent flags):
>   `.venv\Scripts\python.exe scripts\run_simulation.py --seed 1 --N 150 --rho 0.20 --scenario mixed --mix Mix-1 --run-id s01_n150_r20_m1_aMIX_pMIX`
>   (clean run: `--rho 0 --scenario S0 --mix Mix-0 --p 0 --run-id s01_n150_r00_m0_aS0_p000`).


**Status:** Project paused after **Step 7 Follow-Up (Open Issue F7.4 Investigation & Reconciliation)**.
**Date of Pause:** 2026-11-07
**Resume Target:** After 16 November 2026.

---

## 1. Last Approved Step
- **Step 7: Compute other Layer-1 scores and suspicion score (C1 Suspicion Score Level) & Open Issue F7.4 Investigation** — **COMPLETED**.
- Master git tag: `pause-after-step-7-f74b`.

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
| Step 7 Layer-1 Heuristics & Weights | D7.1 – D7.4 | ADOPTED | Deduplication (D7.1), realistic Sybil walk $\sigma_{step}=1.0\text{ m}$ (D7.2), dynamic shares weighting with $\tau=0.25$, sequence-normalized temporal score, sliding 60 s history window, VDF persistence window $n=3$ (D7.3), detection delay from first beacon & gate report saved file rule (D7.4). |
| Round Correction | D7.5 | **TESTED & REJECTED** | Common-mode delay correction tested and rejected. Sybils dominate round medians in dense rounds, pulling up $Te'$ and misflagging genuine vehicles as too fast. On Mix-2, class heterogeneity breaks FIX (Class H flag rate jumps to 29.45%). Kept as an inactive option in code; `vdf.round_correction: false` (default off). Step 6 ROC-AUC values with round correction off are the valid ones. |
| History Independent Scoring | D7.6 | **TESTED** | $h_i$ counting only independent beacons with $SS_{nohist, i} \ge T_{ss}$. Tested and evaluated (`layer1.history_independent_only: false`, default off). |
| Research Findings | F6.1 – F7.6 | RECORDED | Tight tolerance dynamics (F6.1), clean vs attack delay (F6.2), Mix-0 contention bursts (F6.3), Mix-2 Class H persistence loop (F7.1), $T_{ss}$ 0.20 floor active throughout (F7.2), Sybil spatial score and speed noise confirmation (F7.3), Mix-0 genuine flag rate gap (F7.4, OPEN ISSUE), Byzantine Sybil round inflation and fleet heterogeneity failure under FIX (F7.5), Reconciliation of Sybil $\kappa=1.0$ metrics (F7.6). |

### Open Issues for After the Pause:
- **Issue 1: Mix-0 Genuine Beacon Flag Rate Gap (Finding F7.4):**
  - On Mix-0 (`s01_n150_r20_m0_aMIX_pMIX`, 35,584 genuine beacons, `results/step07_f74b_recheck.json`): genuine flag rate under CAL is **22.19%** vs FIX **12.34%** (gap = **+9.84 points**, exceeding the 1.0 point threshold). Mean $|ss\text{ diff}|$ for genuine identities is **0.0727** (median = 0.0086, p95 = 0.4057).
  - *Cause:* In a fleet with 100% fast Class H vehicles, simultaneous puzzle answers cause persistent multi-round MAC contention bursts (up to ~135 ms). CAL's tight individual tolerance ($\delta_v \approx 0.13$) flags these contention delays, while FIX's broad fleet tolerance ($\delta_{FIX} \approx 0.26$) absorbs them.
  - Round correction (D7.5) was tested and rejected due to Sybil Byzantine median inflation. History-independent filtering (D7.6) was tested, reducing CAL to 20.16% but failing the 2% target because VDF spikes directly exceed $T_{ss}$.
  - F7.4 remains an **Open Issue** for future research. In the interim, both `vdf.round_correction` and `layer1.history_independent_only` remain `false` (default off).

---

## 3. Known Follow-Ups for Upcoming Steps

### Step 8 (Black Hole Attacker & CBR Data Traffic):
1. Implementation of CBR communications between vehicle pairs across RSU hops.
2. Greedy geographic routing, packet dropping (black-hole / gray-hole), and passive 1-hop overhearing in OMNeT++/Veins.
3. Puzzle distribution on communication requests (deferred from Step 4 per D4.4).
4. Prerequisite: Step 7 gate approved by user. Resume execution after 16 November 2026. Do NOT start Step 8 before resuming.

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

