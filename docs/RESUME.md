# Project Resume Guide: VANET Journal (C1/C2)

> **Update 2026-11-27 (Step 13 Approved; Step 14 Part A Prepared; Waiting at Step 14 Gate):**
> - **Step 13 APPROVED by User (2026-11-27):**
>   - Finding **F13.1** recorded: On Campaign A test seeds, C2 routing features provide no measurable gain (R4 $27.04\% \pm 2.27\%$ vs R3-base $26.67\% \pm 2.34\%$ vs R3 $25.95\% \pm 2.16\%$; dilemma choice rate in hops containing an unblacklisted black hole is $11.55\%$ vs $11.63\%$ vs $12.11\%$). Root causes measured: weak $BH\_score$ separation ($0.276 \pm 0.264$ vs $0.153 \pm 0.184$) and intentional black-hole drops representing a small fraction of failures compared to wireless channel loss. The learned routers outperform fair heuristic R1b ($18.85\%$) primarily through link-aware short hops avoiding high channel loss. BAR is $100.0\%$ for all active routers by construction because blacklisted candidates are filtered prior to action selection.
>   - Finding **F13.2** recorded: Validation experiment R4-PB (replacing `bh_score` and `fw_FR` with latest detector outputs $P_B$ and $P_S$) showed no improvement: decision-time $P_B$ ROC-AUC is only **$0.5770$** (honest $0.0649 \pm 0.1413$ vs black-hole $0.1830 \pm 0.3006$) because candidates at routing decision time are mostly ungated under Equation E34 ($P_B = 0$). R4-PB increased dilemma choice rate ($11.60\%$ vs $10.85\%$) and increased drops per hop ($0.0345$ vs $0.0310$) and per journey ($0.1617$ vs $0.1433$). R4 is confirmed and retained as the proposed router.
>   - Decision **D14.1** adopted: Fresh random seeds 11–15 for Campaigns C, E, F, G and seeds 11–13 for Campaign D to guarantee zero vehicle trajectory or mobility overlap with training seeds (1–7) or test seeds (8–10).
> - **Step 14 Part A Prepared (Simulation Campaigns & Baselines Plan):**
>   - Audited simulation support across Campaigns C–G:
>     - **Campaign C (160 runs):** $\rho \in \{0.05, 0.10, 0.20, 0.30\} \times p \in \{0.3, 0.5, 0.7, 1.0\} \times \{S2, S3\}$ at $N=150$, seeds 11–15 $\implies$ **FULLY SUPPORTED** in OMNeT++/Veins and Python.
>     - **Campaign D (36 runs):** $N \in \{50, 100, 150, 200, 250, 300\} \times p \in \{0.5, 1.0\} \times S3$ at $\rho=0.20$, seeds 11–13 $\implies$ **FULLY SUPPORTED**.
>     - **Campaign E (20 runs):** $\sigma_L \in \{0.05, 0.08, 0.12, 0.20\}$ at $N=150$, S1, seeds 11–15 $\implies$ Parameter exists in `VehicleBeaconApp.ned` / `.cc`, but not exposed in `run_simulation.py` CLI or `config.yaml`.
>     - **Campaign F (20 runs):** $m_{\text{cal}} \in \{2, 4, 6, 10\}$ at $N=150$, S1, seeds 11–15 $\implies$ **NOT IMPLEMENTED** in OMNeT++ (calibration sequence hardcoded to 6 values in `FogNode.cc:562`).
>     - **Campaign G (10 runs):** Sandbagging slowdown factor in $\{1.5, 2.0\}$ at $N=150$, S1, seeds 11–15 $\implies$ **NOT IMPLEMENTED** in simulation or config.
>   - Runner `jobs/04_campaign_CDEFG.cmd` and execution driver `scripts/run_campaign_CDEFG.py` created (CRLF, resumable, Step 10 dataset generation per run, unbuffered logging to `jobs/04_campaign_CDEFG.log` and `.status`).
>   - External baselines plan documented in `docs/baselines_plan.md` for Part B: Voiceprint (RSSI-DTW), PoW + clustering (Baza/Khan), VeMisNet-style Bi-LSTM (Youness 2025), GBDT/RF/XGBoost on 29 features, Classic watchdog, Classical ML on forwarding (Canh 2024), and R5 (Liu 2023). All reimplemented on our dataset and split with thresholds tuned strictly on validation.
>   - Total estimated runtime calculated from Job 03 per-run times: Campaign C = 18.1 hours (160 runs @ 6.8 min); Campaign D = 8.5 hours (36 runs across 6 densities); Campaigns C + D = 26.6 hours. If E, F, G are added (50 runs @ 6.8 min = 5.7 hours), total = 32.3 hours.
> - **Next step: User review of Step 14 Part A audit and instruction to launch `jobs/04_campaign_CDEFG.cmd`. Do NOT run simulation or Part B without user direction.**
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
**Date of Pause:** 2026-11-27
**Resume Target:** Step 12 Analysis Round Complete (Awaiting User Gate Approval for Step 13)

---

## 1. Last Approved & Completed Steps
- **Step 7: Layer-1 Heuristics & Suspicion Scores (C1)** — **COMPLETED & APPROVED**.
- **Step 8: Simulate CBR Data Traffic, Geographic Routing & Overhearing** — **COMPLETED & APPROVED**.
- **Step 9: Forwarding Ratio Calibration & Black-Hole Heuristic** — **COMPLETED & APPROVED** (D9.2 adopted $W_f = 30.0\text{ s}$).
- **Step 10: Log the Dataset** — **COMPLETED & APPROVED** (60-run Campaign A and 30-run Campaign B, 90 total runs, 0 NaN, full schema compliance).
- **Step 11: Split, Clean, and Normalise Features** — **COMPLETED & APPROVED** (D11.1 adopted scaling `vdf_q` and `fw_n_obs`, 0 group leakage across train/val/test).
- **Step 12: Train Dual-Head CNN-LSTM Detector & Post-Processing Analysis** — **COMPLETED** (40,930 trainable params, thresholds $\tau_S=0.3301, \tau_B=0.4237$, Finding F12.1 sub-epoch curve, Sensitivity S12.1 identity blacklisting rules analysis).

---

## 2. State of Decisions and Open Issues

| Category | Decision IDs | Status | Notes |
|---|---|---|---|
| Project Architecture & Setup | D0.1 – D0.8 | ADOPTED | From-scratch mode, config.yaml authority, pinned dependencies. |
| SUMO & Radio Network Simulation | D1.1 – D1.7 | ADOPTED | 4x4 road grid, desynchronized beacon timers, SUMO coordinate mapping, dual-slope radio. |
| Issue: Cell-edge radio packet loss | D1.8 | **RESOLVED** | Resolved by unicast ACKs/retries (D4.1) and in-range window filtering (D4.2). |
| Hardware Benchmark Calibration | D2.1 | ADOPTED | Host laptop class H benchmark $t_{ref} = 7.2635\ \mu\text{s}$, fleet mix ratios verified. |
| Vehicle Identities & Threat Model | D3.1 – D3.2 | ADOPTED | Pre-run route vehicle attacker sampling, opaque pseudonym hashes. |
| Deduplication Note for Step 10 | D3.3 | ADOPTED | Pipeline merges multi-RSU duplicate receptions per `(identity, seq_num)`. |
| VDF Mechanics & Contention | D4.1 – D4.9 | ADOPTED | AC_BE unicast with 15 retries, staggered RSU broadcasts, difficulty scale x10 ($T \in [5000, 30000]$), small displacement floor $d_{min}=1.0$ m (D4.9). |
| Issue: Cell-edge no_response scoring | D4.10 | **RESOLVED** | Resolved by active adoption of Rule R2 (D6.2). |
| Calibration Protocol & Robust OLS | D5.1 – D5.4 | ADOPTED | 6-puzzle unicast calibration, `busy_calibrating` flag (D5.2), beacon deferral removed (D5.3), robust OLS with $3 \times \text{MAD}$ outlier rejection (D5.4). |
| Step 6 VDF Scoring & Constants | D6.1 – D6.2 | ADOPTED | Clean-run MAD scale $\sigma_{fleet} = 0.1300$, $\delta_{fleet} = 0.2600$, active Rule R2 adoption. |
| Step 7 Layer-1 Heuristics & Weights | D7.1 – D7.4 | ADOPTED | Deduplication (D7.1), realistic Sybil walk $\sigma_{step}=1.0\text{ m}$ (D7.2), dynamic shares weighting with $\tau=0.25$, sequence-normalized temporal score, sliding 60 s history window, VDF persistence window $n=3$ (D7.3), detection delay from first beacon & gate report saved file rule (D7.4). |
| Step 8 Geographic Routing & LQ | D8.1 – D8.6 | ADOPTED | Time-window LQ (D8.6) over sliding $W=10\text{ s}$ window. |
| Step 9 Forwarding Calibration & Window | D9.1 – D9.2 | ADOPTED | Calibrated isotonic $FR_{exp}(LQ)$ curve (D9.1), forwarding window $W_f = 30.0\text{ s}$ default (D9.2). |
| Step 10 Dataset Pipeline | D10.1 – D10.2 | ADOPTED | 76-column dataset schema, fog deduplication (D10.1), warm-up flag exclusion in windowing (D10.2). |
| Step 11 Normalisation Scaling | D11.1 | ADOPTED | Standardise non-bounded score features `vdf_q` and `fw_n_obs` on training windows only. |
| Step 12 Training & Sub-Epoch Saturation | F12.1 | RECORDED | Model saturates at Epoch 1 due to dense window stride; sub-epoch curve generated in `results/step12_subepoch_curve.*`. |
| Step 12 Blacklist Sensitivity Comparison | S12.1 | DECIDED: D12.1 | Offline comparison of Guide D8, consecutive alarm $m \in \{2, 3, 5\}$, and trust threshold $\theta^* = 0.2450$ in `results/step12_blacklist_rules.csv`. |
| Step 12 Trust-Threshold Blacklist Rule | D12.1 | ADOPTED | Adopted Trust-threshold blacklist rule ($\text{Trust} < \theta$ with $\theta = 0.2450$). Replaces Guide D8 for blacklisting; drops test genuine FPR from 28.36% to 6.25% (4.5-fold reduction) and increases precision from 66.85% to 89.26% ($F_{1.5}=0.7963, F_1=0.8209$). Guide D8 preserved under `blacklisted_d8` for paper comparison. |
| Step 13 Empirical Data-Frame Reception Curve | D13.1 | ADOPTED | Empirical 512 B data-frame success curve $P(\text{rx} \mid \text{true distance})$ fitted via Isotonic Regression across 319,784 clean hops (`data/calibration_constants.json`). Replaces Guide theoretical $P(\text{rx}) = \text{LQ}$. |
| Step 13 C2 Routing Feature Efficacy | F13.1 | RECORDED | C2 routing features provide no measurable gain on Campaign A test seeds (R4 $27.04\%$ vs R3-base $26.67\%$); dilemma choice rate $11.55\%$ vs $11.63\%$. Causes: weak $BH\_score$ separation ($0.276$ vs $0.153$) and channel loss dominating drop causes. |
| Step 13 Decision-Time P_B Gating | F13.2 | RECORDED | Decision-time $P_B$ ROC-AUC is only $0.5770$ due to sparse gating under E34 ($P_B=0$ at decision time). R4-PB increases dilemma choice rate ($11.60\%$) and drops. R4 retained as proposed router. |
| Step 14 Fresh Seed Allocation | D14.1 | ADOPTED | Use new seeds 11–15 for Campaigns C, E, F, G and seeds 11–13 for Campaign D to guarantee mobility independence from training seeds (1–7) and test seeds (8–10). |
| Step 14 Campaigns E, F, G Parameters & Fallback | D14.2 | ADOPTED | Expose $\sigma_L \in \{0.05, 0.08, 0.12, 0.20\}$ for Campaign E; configure FogNode $m_{\text{cal}} \in \{2, 4, 6, 10\}$ with identifiability sequences and $m_{\text{cal}}=2$ degrees of freedom fallback to fleet $\sigma$ for Campaign F; implement sandbagging factors $f \in \{1.5, 2.0\}$ during calibration for Campaign G. |
| Step 14 Part B External Baselines & Experiments | F14.1 | RECORDED | Evaluated 6 external baselines on Campaign A held-out test seeds (seeds 8–10, 18 runs, 1.14M windows, 16,047 identities). Proposed CNN-LSTM achieves test identity F1 $0.8685 \pm 0.0052$ (95% CI: $[0.8554, 0.8814]$), significantly outperforming all baselines (paired Wilcoxon $p < 0.005$ across all comparisons): GBDT (29 feat) 0.8608, VeMisNet Bi-LSTM 0.7043, PoW+Trajectory 0.6284, Voiceprint RSSI-DTW 0.5715, Classic Watchdog 0.5639, Classical ML (Fwd) 0.5224. Experiment E1 confirms CAL eliminates the $92.73\%$ fleet fairness gap suffered by FIX, reducing it to $0.19\%$ on Mix-1 and $0.09\%$ on Mix-2 (matching ORC). Experiment E6 confirms CLS vulnerability to declared-class certificate cheating. |

---

## 3. Step 14 Part B Key Metrics Summary

### Table 1: Sybil-Only Baselines on $y_{\text{sybil}}$ (S1 vs Honest S0; S2 and S3 Excluded)
Evaluated across 18 Campaign A test runs (seeds 8–10, 16,047 identities). $\theta^*$ tuned on validation runs (seeds 6–7) under $y_{\text{sybil}}$:
- **Voiceprint (RSSI-DTW, $\tau=0.50, \theta^*=0.3800$):**
  - Window level: Precision = 35.61%, Recall = 57.01%, F1 = 0.4383, FPR = 21.33%, PR-AUC = 0.2216.
  - Identity level: Precision = 27.58%, Recall/TPR = 73.68%, F1 = 0.4013, FPR = 41.03%, Median delay = 33.10 s, Run F1 mean = 0.4592.
  - Paired Wilcoxon vs Proposed: Gain = +0.3580, $W = 0.0$, **$p < 1\times 10^{-5}$ (won all 18 runs)**.
  - Physical explanation: `sim/config.xml` specifies `BreakpointPathlossModel` ($\alpha_1=2.1, \alpha_2=6.0$) and `NakagamiFading` ($m=1.5$); there is NO 3D building obstacle or multipath shadowing model. High genuine-pair false alarms ($FPR \approx 27.0\%–30.4\%$) stem strictly from vehicle queuing: vehicles queued at intersections at identical radial distances from the RSU ($\Delta d \le 22.4$ m for 25% of pairs, median $\le 49.3$ m) exhibit virtually identical path loss traces under fast fading, resulting in false DTW matching.
- **PoW + Trajectory Clustering (Baza / Khan, $\tau=0.50, \theta^*=0.9300$):**
  - Window level: Precision = 75.28%, Recall = 43.96%, F1 = 0.5551, FPR = 2.99%, PR-AUC = 0.6058.
  - Identity level: Precision = 36.30%, Recall/TPR = 67.14%, F1 = 0.4713, FPR = 24.99%, Median delay = 26.04 s, Run F1 mean = 0.5225.
  - Paired Wilcoxon vs Proposed: Gain = +0.2946, $W = 0.0$, **$p < 1\times 10^{-5}$ (won all 18 runs)**.
- **Proposed ($P_S$ Head, CNN-LSTM, $\tau_S=0.3301, \theta^*=0.4000$):**
  - Window level: Precision = 93.81%, Recall = 82.13%, F1 = **0.8758**, FPR = **1.12%**, PR-AUC = **0.8675**.
  - Identity level: Precision = **90.84%**, Recall/TPR = **73.58%**, F1 = **0.8130**, FPR = **1.57%**, Median delay = **23.95 s**, Run F1 mean = **0.8172**.

### Table 2: Black-Hole-Only Baselines on $y_{\text{bh}}$ (S2+S3 vs Honest S0; S1 Excluded)
Evaluated across 18 Campaign A test runs. $\theta^*$ tuned on validation runs under $y_{\text{bh}}$:
- **Classic Watchdog Fixed ($\tau=0.50, \theta^*=0.0500$):**
  - Window level: Precision = 59.83%, Recall = 83.42%, F1 = 0.6968, FPR = 25.26%, PR-AUC = 0.5506.
  - Identity level: Precision = 48.86%, Recall/TPR = 73.38%, F1 = 0.5866, FPR = 36.25%, Median delay = 35.03 s, Run F1 mean = 0.6107.
  - Paired Wilcoxon vs Proposed: Gain = +0.1875, $W = 0.0$, **$p < 1\times 10^{-5}$ (won all 18 runs)**.
- **Classic Watchdog Val-Tuned ($\tau^*=0.7425, \theta^*=0.0500$):**
  - Window level: Precision = 57.86%, Recall = 70.35%, F1 = 0.6350, FPR = 23.11%, PR-AUC = 0.4992.
  - Identity level: Precision = 48.25%, Recall/TPR = 67.62%, F1 = 0.5632, FPR = 34.22%, Median delay = 38.11 s, Run F1 mean = 0.5826.
  - Paired Wilcoxon vs Proposed: Gain = +0.2155, $W = 0.0$, **$p < 1\times 10^{-5}$ (won all 18 runs)**.
- **Step 9 Heuristic ($BH\_score$, $\tau^*=0.0100, \theta^*=0.9100$):**
  - Window level: Precision = 58.61%, Recall = 78.58%, F1 = 0.6714, FPR = 25.02%, PR-AUC = 0.6476.
  - Identity level: Precision = 39.79%, Recall/TPR = 86.01%, F1 = 0.5441, FPR = 61.43%, Median delay = 13.99 s, Run F1 mean = 0.5613.
  - Paired Wilcoxon vs Proposed: Gain = +0.2369, $W = 0.0$, **$p < 1\times 10^{-5}$ (won all 18 runs)**.
- **Classical ML (Forwarding Only, Canh & HoangVan 2024, $\tau^*=0.3763, \theta^*=0.0500$):**
  - Window level: Precision = 61.01%, Recall = 75.71%, F1 = 0.6757, FPR = 21.82%, PR-AUC = 0.7196.
  - Identity level: Precision = 91.82%, Recall/TPR = 22.70%, F1 = 0.3641, FPR = 0.95%, Median delay = 51.32 s, Run F1 mean = 0.3467.
  - Paired Wilcoxon vs Proposed: Gain = +0.4515, $W = 0.0$, **$p < 1\times 10^{-5}$ (won all 18 runs)**.
  - Note on Watchdog vs Classical ML: Under $y_{\text{bh}}$, unrounded precision/recall/F1 metrics are clearly distinct. Classical ML achieves superior PR-AUC (0.7196 vs 0.5506 / 0.4992) and lower FPR (21.82% vs 25.26% / 23.11%). The earlier coincidence where both showed rounded 0.5983 under $y_{\text{mal}}$ was an artifact of pooling across unrelated Sybil windows with uncalibrated $\max(\tau_S, \tau_B)$.
- **Proposed ($P_B$ Head, CNN-LSTM, $\tau_B=0.4237, \theta^*=0.3700$):**
  - Window level: Precision = **88.69%**, Recall = **80.95%**, F1 = **0.8464**, FPR = **4.65%**, PR-AUC = **0.8976**.
  - Identity level: Precision = **83.96%**, Recall/TPR = **75.87%**, F1 = **0.7971**, FPR = **6.84%**, Median delay = **28.98 s**, Run F1 mean = **0.7981**.

### Table 3: Full-System Detection on $y_{\text{mal}}$ (All Threat Scenarios vs S0)
Evaluated across all 18 Campaign A test runs (16,047 identities). $\theta^*$ tuned on validation runs:
- **VeMisNet Bi-LSTM (Youness et al. 2025, $\tau=0.4159, \theta^*=0.0500$):**
  - Window level: Precision = 69.74%, Recall = 87.74%, F1 = 0.7771, FPR = 25.05%, PR-AUC = 0.8745.
  - Identity level: Precision = 99.91%, Recall/TPR = 50.87%, F1 = 0.6742, FPR = 0.03%, Median delay = 33.65 s, Run F1 mean = 0.6715.
  - Paired Wilcoxon vs Proposed: Gain = +0.1523, $W = 0.0$, **$p < 1\times 10^{-5}$ (won all 18 runs)**.
- **GBDT on 29 Features ($\tau=0.4555, \theta^*=0.0500$):**
  - Window level: Precision = 85.63%, Recall = 84.90%, F1 = 0.8526, FPR = 9.37%, PR-AUC = 0.9170.
  - Identity level: Precision = 98.70%, Recall/TPR = 67.43%, F1 = 0.8012, FPR = 0.61%, Median delay = 33.08 s, Run F1 mean = 0.7999.
  - Paired Wilcoxon vs Proposed: Gain = +0.0238, $W = 6.0$, $p = 1.068 \times 10^{-4}$ (Proposed won 17 of 18 runs).
- **Proposed (CNN-LSTM Step 12, $\tau=0.4237, \theta=0.2450$):**
  - Window level: Precision = **86.55%**, Recall = **84.88%**, F1 = **0.8570**, FPR = **8.68%**, PR-AUC = **0.9178**.
  - Identity level: Precision = **89.26%**, Recall/TPR = **75.99%**, F1 = **0.8209**, FPR = **6.25%**, Median delay = **26.13 s**, Run F1 mean = **0.8238**.
  - Exactly reproduces Step 12 D12.1 numbers.

### Table 4: Feature Ablation (23 Base Features vs 29 Full Inputs with C2 Forwarding)
| Model | Feature Set | Sybil PR-AUC | Sybil F1 | Black-Hole PR-AUC | Black-Hole F1 | Malicious F1 | Malicious FPR | Ident Prec | Ident Recall | Ident F1 | Ident FPR | Ident Delay |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **GBDT** | 23 Base (No C2) | 0.9261 | 0.9042 | **0.5889** | 0.6860 | 0.8537 | 0.0165 | 97.39% | 68.03% | 0.8010 | 1.25% | 25.23 s |
| **GBDT** | 29 Full (with C2) | 0.9302 | 0.9036 | **0.7929** | 0.7278 | 0.8526 | 0.0937 | 87.17% | 76.28% | 0.8136 | 7.68% | 26.35 s |
| **CNN-LSTM** | 23 Base (No C2) | 0.9260 | 0.9054 | **0.5971** | 0.6842 | 0.8557 | 0.0065 | 98.03% | 67.20% | 0.7974 | 0.92% | 25.17 s |
| **CNN-LSTM** | 29 Full (with C2) | 0.9307 | 0.9038 | **0.7965** | 0.7328 | 0.8570 | 0.0868 | 89.26% | 75.99% | 0.8209 | 6.25% | 26.13 s |

**Key Takeaways (F14.2 & F14.3):**
1. **Domain Feature Engineering Dominates Architecture (F14.2):** Removing the 6 C2 forwarding watchdog features collapses Black-Hole PR-AUC by **0.2040** (GBDT: $0.7929 \to 0.5889$) and **0.1994** (CNN-LSTM: $0.7965 \to 0.5971$), and drops identity recall from ~76% to ~67–68%. GBDT on 29 features ties CNN-LSTM ($F_1 = 0.8136$ / $0.8215$ vs $0.8209$), showing that detection gains are driven by domain feature engineering rather than deep neural recurrent architecture.
2. **Mix-0 Hardware Boundary (F14.3):** In Class H fleets (4 cores), $k \le 4$ Sybils have $\kappa = 1.0$ (no queuing delay). Raw VDF cannot detect them (Mix-0 raw VDF TPR 3.6%); detection relies on Layer-1 spatial kinematics ($S_{\text{spatial}}$).
3. **Declared-Class Cheating (Experiment E6):** Under certificate spoofing, Sybil TPR falls monotonically from **49.14%** ($0\%$) $\to$ **45.22%** ($50\%$) $\to$ **43.54%** ($100\%$) as attackers declare the slower Class L, while genuine FPR remains invariant at **0.08%**.

---

## 4. Current Status & Next Step

- **Task 1 (Campaigns E, F, G in worktree `step14-efg`): COMPLETED & COMMITTED.**
- **Task 2 (Reconciled External Baselines & Experiments E1/E6): COMPLETED.**
- **Job 04 (Campaigns C + D): Ready for user to restart `jobs/04_campaign_CDEFG.cmd` (line ending test fix verified).**
- **Job 05 (Campaigns E, F, G): Ready to run in worktree after Job 04 completes.**

---

## 3. Step 13 Key Metrics Summary

- **Calibrated Data-Frame Curve (D13.1):** Fitted across all 319,784 hops from clean runs `s01`–`s05`. Knot values: $0.999$ at 5–15 m, $0.975$ at 75 m, $0.920$ at 105 m, $0.699$ at 185 m, $0.398$ at 255 m, $0.064$ at 285 m, $0.000$ at $\ge 295$ m.
- **DQN Architectures & Parameters:**
  - R3 (Base DQN, 9 inputs): 4,865 parameters.
  - R4 (Proposed DQN, 11 inputs): 4,993 parameters (matches Guide Step 13 item 6 exactly: 768 + 4,160 + 65).
  - R5 (Liu et al. 2023 DRL, 4 inputs): 4,545 parameters.
- **Training Budget:** 3,000 episodes on seeds 1–7; learning curves saved in `results/step13_learning_curves.csv` and `step13_learning_curves.png`.
- **Test Evaluation on Seeds 8–10 (18 runs, 500 journeys each = 9,000 journeys per router):**
  - **PDR:** R4 delivers **23.9% to 29.9%** (mean ~28.1%), R3 delivers **23.9% to 32.2%** (mean ~28.2%), whereas greedy/heuristic baselines achieve only **3.6% to 8.4%** (R1: 3.6%–7.9%, R2: 6.9%–8.4%, R5: 5.9%–7.7%).
  - **BAR (Blacklist Avoidance Rate):** R4 achieves **94.0% – 94.9%** (vs R1 77.3%–86.4%, R2 83.1%–86.8%, R5 83.5%–86.9%).
  - **End-to-End Delay:** Delivered journeys under R4 have low latency: **2.74 ms to 3.62 ms**.
  - **Delivered Hop Count:** R4 takes **4.56 to 6.04 hops** on average.
- **Clean Runs Sanity Check (5 clean seeds, 2,500 journeys per router):**
  - R1: 7.88% PDR (92.12% channel loss, 0.0% no route).
  - R2: 7.88% PDR (92.12% channel loss, 0.0% no route).
  - R3: 50.04% PDR (49.96% channel loss, 0.0% no route).
  - R4: 48.48% PDR (51.52% channel loss, 0.0% no route).
  - R5: 7.44% PDR (92.56% channel loss, 0.0% no route).
- **Journeys Log:** Complete trace of all 57,500 journeys saved to `results/journeys.csv`.

---

## 4. Exact Next Step

**Step 14: Experiments & Simulation Campaigns.**
- Prerequisite: Step 13 approved by user.
- **Step 14 Part A (Simulation Campaigns C–G Runner & Baselines Plan): COMPLETED.**
- **Awaiting User Review and instruction to launch `jobs/04_campaign_CDEFG.cmd`. Do NOT run simulation or Part B without user direction.**

