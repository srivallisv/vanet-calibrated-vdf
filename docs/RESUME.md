# Project Resume Guide: VANET Journal (C1/C2)

> **Update 2026-11-27 (Step 13 Correction Round Completed; Waiting at Step 13 Gate; Do NOT Start Step 14):**
> - **Step 13 COMPLETED & VERIFIED (2026-11-27):**
>   - **Relay-only Metric Accounting (Item 1):** Intermediate forwarder accounting strictly excludes journey source and destination endpoints from relay hops, blacklisted relay hops, and black-hole exposure. Equation E44 recomputed:
>     - $\text{PDR} = \frac{1}{M} \sum_{m=1}^M d_m$
>     - $\text{BAR} = 1 - \frac{\sum \text{relay\_blacklisted\_hops}}{\sum \text{relay\_hops}}$ (1.0 if zero relays)
>     - $\text{DER} = \frac{1}{M} \sum_{m=1}^M e_m$ ($e_m = 1$ if any intermediate relay was a true black-hole vehicle)
>   - **Fair Non-Learning Baselines Added (Item 2):** Evaluated R1b (progress $\times$ LQ, simulated network rule D8.6) and R2b (trust filter $\ge 0.5$ + progress $\times$ LQ) on identical 500 journeys per (seed, $N$).
>   - **Base-Pipeline R3 Trained & Added (Item 4):** Trained `R3_Base_NoBH` (9 inputs, Sybil-only persistent blacklist $\text{BL}_S$ from $P_S \ge 0.3301$, and sequential $\text{Trust}_S$ from E38) for 3,000 episodes on seeds 1–7. Saved `models/router_r3_base.keras`.
>   - **8-Router Multi-Hop Evaluation:** Evaluated all 8 routers across 18 test runs (seeds 8–10 $\times$ 6 densities) and 5 clean runs (92,000 total simulated journeys with identical per-journey seeds):
>     - **R1 (Greedy pure progress):** PDR $5.36\% \pm 0.81\%$, DER $9.51\% \pm 1.83\%$, BAR $100.0\%$, Hops $2.05 \pm 0.04$, Delay $1.24\text{ ms}$, Drop/journey $0.013$.
>     - **R1b (Progress $\times$ LQ):** PDR $18.85\% \pm 1.87\%$, DER $17.69\% \pm 2.58\%$, BAR $100.0\%$, Hops $2.61 \pm 0.10$, Delay $1.57\text{ ms}$, Drop/journey $0.088$.
>     - **R2 (Trust-greedy):** PDR $7.97\% \pm 1.14\%$, DER $10.17\% \pm 2.25\%$, BAR $100.0\%$, Hops $2.10 \pm 0.05$, Delay $1.26\text{ ms}$, Drop/journey $0.021$.
>     - **R2b (Trust $\ge 0.5$ + Progress $\times$ LQ):** PDR $18.98\% \pm 1.86\%$, DER $16.37\% \pm 3.07\%$, BAR $100.0\%$, Hops $2.62 \pm 0.11$, Delay $1.57\text{ ms}$, Drop/journey $0.074$.
>     - **R3_Base_NoBH (Sybil-only BL):** PDR $26.67\% \pm 2.34\%$, DER $27.60\% \pm 4.29\%$, BAR $99.72\% \pm 0.25\%$, Hops $5.68 \pm 0.19$, Delay $3.41\text{ ms}$, Drop/journey $0.153$.
>     - **R3_D12_1_Filter (D12.1 BL):** PDR $25.95\% \pm 2.16\%$, DER $27.83\% \pm 3.48\%$, BAR $100.0\%$, Hops $5.22 \pm 0.14$, Delay $3.13\text{ ms}$, Drop/journey $0.149$.
>     - **R4_ProposedDQN (11 inputs):** PDR $27.04\% \pm 2.27\%$, DER $27.78\% \pm 3.40\%$, BAR $100.0\%$, Hops $5.68 \pm 0.17$, Delay $3.41\text{ ms}$, Drop/journey $0.152$.
>     - **R5_Liu2023 (DRL baseline):** PDR $9.90\% \pm 0.91\%$, DER $5.93\% \pm 1.29\%$, BAR $100.0\%$, Hops $2.14 \pm 0.06$, Delay $1.28\text{ ms}$, Drop/journey $0.011$.
>   - **Decision-Level Security & Channel Loss Analysis (Item 3 & Item 5):**
>     - Security dilemma choice rate (fraction choosing BH when $\ge 1$ unblacklisted BH is in candidate pool): R4 achieves lowest rate ($11.55\%$), outperforming R3_D12_1 ($12.11\%$), R1b ($12.73\%$), and R2b ($12.50\%$).
>     - Empirical channel loss by 50 m bins: $[0,50)\text{ m}$ (0.3%–0.8%), $[50,100)\text{ m}$ (3.0%–4.1%), $[100,150)\text{ m}$ (11.7%–13.6%), $[150,200)\text{ m}$ (24.7%–29.4%), $[200,250)\text{ m}$ (45.4%–52.2%), $[250,300)\text{ m}$ (63.7%–87.9%). Confirmed that R1/R2/R5 failure is driven by taking ~280 m hops (losing 88% to channel loss).
>     - Candidate feature informativeness at decision time:
>       - `bh_score`: Honest $0.153 \pm 0.184$, Black-hole $0.276 \pm 0.264$ (1.8x higher).
>       - `fw_FR`: Honest $0.319 \pm 0.127$, Black-hole $0.263 \pm 0.150$ (lower for BH).
>       - `trust`: Honest $0.916 \pm 0.153$, Black-hole $0.844 \pm 0.229$ (lower for BH).
>   - **Validation Risk-Weight Sensitivity (Item 6):** Evaluated $w_{\text{risk}} \in \{0.20, 0.40, 0.60\}$ on validation seeds 1–7. Mean PDR = 23.83% ($w=0.20$), 24.90% ($w=0.40$), 25.80% ($w=0.60$); dilemma choice rate = 12.62% ($w=0.20$), 12.12% ($w=0.40$), 11.80% ($w=0.60$). Higher risk weight slightly suppresses dilemma choice rate with longer routes. Adopted nothing; $w_{\text{risk}} = 0.20$ retained as standard.
>   - **Finding F13.1 Recorded (2026-11-27):** On Campaign A test seeds, C2 routing features provide no measurable gain (R4 $27.04\% \pm 2.27\%$ vs R3-base $26.67\% \pm 2.34\%$ vs R3 $25.95\% \pm 2.16\%$; dilemma choice rate $11.55\%$ vs $11.63\%$ vs $12.11\%$). Root causes measured: weak $BH\_score$ separation ($0.276 \pm 0.264$ vs $0.153 \pm 0.184$) and black-hole drops representing a small fraction of failures compared to wireless channel loss. The learned routers beat the fair heuristic R1b ($18.85\%$) primarily through link-aware short hops avoiding high channel loss. Note also that BAR is $100.0\%$ for all active routers by construction because blacklisted candidates are filtered prior to action selection, rendering BAR uninformative in this operational setup.
>   - **Validation-Only Experiment (R4-PB, Adopt Nothing):** Evaluated R4-PB (11 inputs using latest detector outputs $P_B$ and $P_S$ instead of $BH\_score$ and $fw\_FR$, with risk $\max(\text{BL}, 1 - \text{Trust}, P_B)$) on seeds 1–7 (3,000 episodes):
>     - Val PDR: R3-base $26.93\%$, R4 $27.67\%$, R4-PB $29.37\%$.
>     - Dilemma choice rate: R4 $10.85\%$ (lowest), R3-base $11.39\%$, R4-PB $11.60\%$.
>     - Drops per hop: R3-base $0.0310$, R4 $0.0310$, R4-PB $0.0345$.
>     - Drops per journey: R4 $0.1433$ (lowest), R3-base $0.1490$, R4-PB $0.1617$.
>     - Decision-time $P_B$ separation: Honest $0.0649 \pm 0.1413$ vs Black-Hole $0.1830 \pm 0.3006$; Decision-Time ROC-AUC = **$0.5770$**.
>     - Conclusion: Replacing $BH\_score$ and $fw\_FR$ with raw $P_B$ does not improve security choices due to sparse gating and low decision-time ROC-AUC ($0.5770$). Adopted nothing.
>   - **Test Suite:** 115/115 pytest tests pass.
> - **Next step: Awaiting User Approval at Step 13 Gate** (Do NOT start Step 14).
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

**Step 14: Experiments & Statistical Comparison.**
- Prerequisite: Step 13 gate approved by user.
- **STOP at Step 13 gate. Do NOT start Step 14 without user instruction.**

