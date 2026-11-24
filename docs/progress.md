# Project Progress Log

## Phase 0: Preflight Check
- **Status:** COMPLETED (Gate 0 reported)
- **Date:** 2026-11-05
- **Hardware/OS:** Windows 11 Build 26300, Core i5-1335U (10c/12t), 16 GB RAM, Drive D: NTFS (290 GB free).
- **Checks:** Python 3.11.9, Git, Tar, Curl verified present. Long paths enabled. Windows Defender active.
- **Findings:** Folder originally named `D:\VANET journal` (space detected). Successfully renamed to `D:\VANET_Journal` (no space).

## Phase 1A: Toolchain Download and Verification
- **Status:** COMPLETED & APPROVED (Gate A1 reported)
- **Date:** 2026-11-06
- **Workspace Path:** `D:\VANET_Journal` (Verified space-free; git repository intact).
- **Files Acquired & Verified in `tools\_downloads\`:**
  - `omnetpp-6.0.3-windows-x86_64.zip` (887,262,955 bytes, SHA-256: `4e770434708603b914adab742a9c02d6423edd2bfba7070cecfa541b7e2c7936`, MD5: `67027c1cc8f5938386ec4c78de01a8f7` [MATCH], Integrity: PASS)
  - `sumo-win64-1.20.0.zip` (122,830,549 bytes, SHA-256: `ADB43702A011050C62794EA4F4520BA02134EBF328357B938513F32592882621` [MATCH], Integrity: PASS)
  - `veins-5.3.1.zip` (2,286,258 bytes, SHA-256: `96C2C7CEC948F882498CDC5CAFD579CD861E19C1CD1531A2C354674716527E88`, Integrity: PASS)
  - `omnetpp-6.0.2-windows-x86_64.zip` (885,140,187 bytes, retained in downloads, marked not used per Decision D0.5)
- **Git Commit:** `91a502d` ("phase 1A approved").

## Phase 1B: Toolchain Extraction, Build and Environment Setup
- **Status:** COMPLETED (Gate A2 reported)
- **Date:** 2026-11-06
- **Python Virtual Environment (`.venv`):**
  - Created with Python 3.11.9.
  - Installed packages: `numpy==2.4.6`, `pandas==3.1.1`, `pyarrow==26.0.1`, `scipy==1.17.1`, `scikit-learn==1.9.1`, `tensorflow==2.21.0` (CPU), `matplotlib==3.11.2`, `pyyaml==6.0.3`, `pytest==9.2.0`, `tqdm==4.70.1`.
  - Verification: `pip check` returned 0 broken requirements. Exact versions pinned in `requirements.txt`.
- **SUMO 1.20.0 Extraction:**
  - Extracted to `tools\sumo-1.20.0\`. Verified: `sumo.exe --version` reports `Eclipse SUMO sumo Version 1.20.0`.
- **OMNeT++ 6.0.3 Toolchain & Build:**
  - Extracted to `tools\omnetpp-6.0.3\`.
  - Extracted MinGW-w64 toolchain and dependencies non-interactively via `7za.exe` and patched via `qtbinpatcher.exe`.
  - Configured `configure.user` with `WITH_OSG=no` and `WITH_OSGEARTH=no`.
  - `./configure` executed successfully with clang 14.0.6.
  - Built with `make -j4` in background: **10 minutes 18 seconds** (Elapsed: `00:10:18.62`).
  - Output verified: `opp_run -v` reports `OMNeT++ Version: 6.0.3, build: 240223-17fcae5ef3`.
- **Veins 5.3.1 Build:**
  - Extracted to `tools\veins-5.3.1\`.
  - Configured via `./configure` and built with `make -j4`: **2 minutes 26 seconds** (Elapsed: `00:02:26.87`).
  - Output verified: `tools\veins-5.3.1\src\libveins.dll` (1.8 MB release) and `libveins_dbg.dll` (89.8 MB debug) successfully generated.
- **Environment Scripts & Launchers:**
  - `tools\env.ps1`: Clears `OMNETPP_ROOT`, sets `SUMO_HOME`, adds `tools\sumo-1.20.0\bin`, `tools\omnetpp-6.0.3\bin`, and `.venv\Scripts` to `PATH`.
  - `tools\env.cmd`: Equivalent setup for Command Prompt sessions.
  - `tools\env.sh`: Sourcing script for MSYS2 bash sessions.
  - `tools\omnet_bash.cmd`: Non-interactive wrapper for OMNeT++ MinGW environment.
  - `tools\start_launchd.cmd`: Command script to start `veins_launchd` with SUMO 1.20.0 and `.venv` Python.
  - `tools/README.md`: Updated step-by-step rebuild instructions.
- **Tools Disk Footprint:** 7.01 GB total in `tools/` (including 1.9 GB offline zip archives in `tools\_downloads\`).

## Phase 1C: Compatibility and Integration Verification
- **Status:** COMPLETED (Gate A3 reported)
- **Date:** 2026-11-06
- **Test Harness:** `scripts\check_env.ps1` executed from clean terminal context sourcing `tools\env.ps1`. Full log documented in `docs/env_check.md`.
- **Results Across All 9 Verification Tests:**
  1. **Test 1 (SUMO Standalone):** PASS (`sumo` reports 1.20.0, `netgenerate` reports 1.20.0, `randomTrips.py --help` operational with `.venv` Python).
  2. **Test 2 (OMNeT++ Standalone):** PASS (`opp_run -v` reports 6.0.3, `samples\aloha` runs headless with Cmdenv and writes output results).
  3. **Test 3 (Veins Library Loading):** PASS (`opp_run -l ... -n ... -h classes` loads `libveins.dll` with 0 load errors and registers all classes).
  4. **Test 4 (Veins + SUMO Integration Run 1):** PASS (`veins_launchd` started on port 9999, TraCI handshake verified with SUMO 1.20.0 and TraCI API 21, zero API version errors, vehicles simulated, and `Default-#0.sca` (588 KB) / `Default-#0.vec` (983 KB) written).
  5. **Test 5 (Deterministic Repeatability Run 2):** PASS (Identical default seed rerun; 2,238 / 2,238 scalar metrics match 100% identically between Run 1 and Run 2).
  6. **Test 6 (Coordinate Sanity / Defect X1):** PASS (External test module `tests\coord_check\CoordCheckApp.cc` queried vehicle `flow0.0` at $t = 5.0$ s: SUMO position `(646836.2294, 5493228.2623)` vs converted OMNeT++ position `(646836.2294, 5493228.2623)` gives 0.0000 m difference, which is $< 1.0$ m; zero modifications to Veins source files).
  7. **Test 7 (Python Packages & Step 12 Architecture):** PASS (Imports verified, TensorFlow 2.21.0 CPU computation verified, Full CNN-LSTM model with input $7 \times 29$ reports exactly **40,930** trainable parameters; Base model with input $7 \times 23$ reports exactly **39,745** trainable parameters).
  8. **Test 8 (Guide Appendix D Snippet 1 Benchmark):** PASS (VDF squaring benchmark on host CPU achieved median $8.39\ \mu\text{s}$ per squaring with repeat spread $8.0\% < 10\%$; saved to `docs/benchmark_my-laptop.txt`).
  9. **Test 9 (Guide Appendix D Snippet 2 Calibration & VDF):** PASS (Slope 0.04, Intercept 0.0, speed estimate 0.5, genuine-M score 0.0, Sybil-M score 0.95, slowdown ratio 2.0 all match expected outputs exactly).


## Step 0: Freeze Base Project & Prepare Workspace (From-Scratch Mode)
- **Status:** COMPLETED (Step 0 Gate reported)
- **Date:** 2026-11-06
- **Workspace Layout (Guide Step 16):**
  - Created directories: `sim/`, `src/`, `tests/`, `data/`, `profiles/`, `models/`, `results/`, `paper_artifacts/`, `docs/`.
- **Master Configuration (`config.yaml`):**
  - Populated all parameters from Guide Appendix A under standard groups: `simulation`, `attackers`, `devices`, `vdf`, `calibration`, `layer1`, `black_hole`, `detector`, `router`, `statistics`.
  - Defined seeds 1 to 10 (`train_val_seeds: [1..7]`, `test_seeds: [8..10]`, `val_ratio: 0.15`).
  - Set default active VDF method to `FIX` (base V0 configuration).
- **Decisions Log (`docs/decisions.md`):**
  - Verified Decision D0.1: *"No conference-paper code was available. V0 is a reimplementation from the paper's description, so absolute numbers may differ from the conference paper."*
- **Built-in Architectural Rules (`docs/defects.md`):**
  - Formulated defects X1 to X6 as design requirements with enforcing tests:
    - X1: SUMO-frame distance test (`dist_to_rsu`).
    - X2: No `Ta = Te` fallback test.
    - X3: Only E15 for the VDF score.
    - X4: Split by seed and group by physical vehicle (`phys_id`).
    - X5: One definition of every baseline.
    - X6: Report every ablation result.
- **Data Dictionary Generator (`src/data_dictionary.py`):**
  - Implemented generator producing `docs/data_dictionary.csv` (72 columns registered).
  - Explicitly registered the 13 base raw features (Section 5A.2) and 10 base Layer-1 columns (Section 5A.3).
  - Registered the 6 new C1/C2 inputs (Step 10), giving full model input dimensionality $F = 29$ (and base $F = 23$).
  - Ensured strict separation of ground-truth columns (`scenario`, `k_v`, `p_drop`, `device_class_true`, `true_speed_factor`).
  - Added meta columns `rsu_id` and `warmup_flag`.
- **Configuration Loader (`src/config_loader.py`):**
  - Created centralized configuration access module to enforce Rule 8 across codebase.
- **Test Suite (`tests/`):**
  - `tests/test_config.py` (12 tests): verified all Appendix A parameters and verified zero hardcoded magic numbers in `src/`.
  - `tests/test_data_dictionary.py` (8 tests): verified column counts, naming, base 23 columns, full 29 inputs, and ground truth isolation.
  - `tests/test_defects.py` (7 tests): verified math and static code enforcement for X1 to X6.
  - Test run: 27 / 27 PASSED (`pytest`).
- **Git Version Control:**
  - Tagged: `v0-scratch`.


## Step 0 Fixes (Pre-Step 1 Gate Cleanup)
- **Status:** COMPLETED & APPROVED
- **Date:** 2026-11-06
- **Fixes Applied:**
  1. `config.yaml`: Default `active_method` set to `CAL` as specified in Guide Step 6.7; `FIX` is used only by V0 runs as a run-level override. Documented in `docs/decisions.md` (Decision D0.7).
  2. X6 ablation schema: Expanded from 8 rows to the full 10-row schema in `tests/test_defects.py` (V0, V1, V2, V3, plus the 6 drop-one ablation runs of Guide Step 14 E4: no burst ratio, no delay deviation, no confidence weight, no black-hole gate, no P_B in trust, no terminal reward).
  3. `t_ref` in `config.yaml`: Marked with `t_ref_is_provisional: true` (provisional value 8.39 µs from Phase 1C Snippet 1 benchmark; to be definitively set in Step 2).
  4. Supplemental parameters: Documented rationales for all non-Appendix A parameters in `docs/decisions.md` (Decision D0.8: maxpool_size, carrier_frequency, tx_power_mw, bitrate_bps, val_ratio, bootstrap_resamples, seeds, run_id_format, t_ref).
  5. Reproducibility & run-id format: Added explicit seeds (`numpy_seed: 42`, `tensorflow_seed: 42`, `pythonhashseed: 42`) and standard run ID format string template to `config.yaml`.
  6. Later-step tests: Marked `test_rule_x2_solver_produces_variance` as `@pytest.mark.skip(reason="Requires Step 4 VDF solver model implementation")`.
- **Test Suite Result:** 27 passed, 1 skipped.
- **Git Commit:** `621b7d1` ("step 0 fixes: cal default, 10-row ablation, provisional t_ref, seed configs").


## Step 1: Build Simulation Environment on 4x4 Grid with Nakagami Fading
- **Status:** COMPLETED (Step 1 Gate reported)
- **Date:** 2026-11-06
- **Implementation & Verifications:**
  1. **Road Network & Grid Geometry:**
     - 4x4 junction grid with 250 m block lengths ($750\text{ m} \times 750\text{ m}$) generated via SUMO `netgenerate --grid --grid.number=4 --grid.length=250 --default.speed=13.9 --tls.guess -o sim/grid.net.xml`.
     - 3 RSUs configured with IDs 0, 1, 2 placed at SUMO coordinates:
       - RSU 0: `(150.0, 250.0)` (OMNeT++: `(175.0, 525.0)`)
       - RSU 1: `(500.0, 600.0)` (OMNeT++: `(525.0, 175.0)`)
       - RSU 2: `(550.0, 200.0)` (OMNeT++: `(575.0, 575.0)`)
     - Radio range: 300 m nominal. Speed limit: 13.9 m/s.
     - **Exact RSU Coverage:** **91.40%** (10,395.1 m covered out of 11,372.8 m total road length), satisfying the $\ge 90\%$ requirement (Report: `sim/rsu_positions.json`).
     - Decision D1.1 updated in `docs/decisions.md`.
  2. **Radio Channel with Fading & Gradual Drop (Decision D1.4):**
     - Configured `SimplePathlossModel` ($\alpha = 2.35$) combined with `NakagamiFading` ($m = 1.5$ for $d < 80$ m, $m = 0.75$ for $d \ge 80$ m) in `sim/config.xml`.
     - `connectionManager.maxInterfDist` set to 500 m (eliminates hard 300 m cutoff and captures distant interference).
     - Receiver sensitivity `minPowerLevel = -89dBm`, fixed 9 dB above `-98dBm` noise floor. Transmit power: 20 mW (+13.01 dBm) at 5.89 GHz (6 Mbps BPSK 1/2).
     - **Empirical Radio Range Test Profile (`docs/range_test.json`, 2,000 beacons/distance):**
       - 100 m: Prx = -78.43 dBm, SNR = +19.57 dB, Reception Ratio = **74.7%** (High reception)
       - 150 m: Prx = -82.57 dBm, SNR = +15.43 dB, Reception Ratio = **54.1%**
       - 200 m: Prx = -85.51 dBm, SNR = +12.49 dB, Reception Ratio = **35.4%**
       - 250 m: Prx = -87.79 dBm, SNR = +10.21 dB, Reception Ratio = **20.2%**
       - 300 m: Prx = -89.65 dBm, SNR = +8.35 dB, Reception Ratio = **8.9%** (Clearly reduced, non-zero)
       - 350 m: Prx = -91.22 dBm, SNR = +6.78 dB, Reception Ratio = **3.0%** (Near zero)
  3. **Traffic Density Tuning Across All 60 Configurations (`docs/traffic_density_report.json`):**
     - Damped proportional-integral secant solver implemented in `src/traffic_generator.py`.
     - All 10 seeds $\times$ 6 densities ($N \in \{50, 100, 150, 200, 250, 300\}$) verified in SUMO headless:
       - Every configuration achieves vehicle count within 5% of target $N$.
       - Maximum error across all 60 configurations is **3.65%** (all 60 PASS).
  4. **Fog Node & 2 ms Wired Link:**
     - `sim/VanetGridScenario.ned` connects `rsu[0]`, `rsu[1]`, `rsu[2]` to simple module `fog: FogNode` via `WiredLink { delay = 2ms; datarate = 100Mbps; }`.
     - Logs strictly: `beacons.csv` (16 columns), `true_positions.csv` (6 columns), and `link_quality.csv` (5 columns).
  5. **Static Logger Stream (Decision D1.5):**
     - `VehicleBeaconApp` refactored to use a single shared static `std::ofstream truePosLog` stream, ensuring synchronized single-header CSV logging and 1 row per vehicle-second without disk-buffer interleaving.
  6. **Full Simulation Run Timing & Accounting ($N = 300$, `logs/s01_n300_step1_4x4`):**
     - Wall-clock execution time: **531.14 seconds** (8 minutes 51 seconds).
     - Vehicles in route file: 1,161.
     - Vehicles inserted into simulation: 954.
     - Vehicle-seconds after warm-up ($t \ge 60$ s): **164,699** ($\bar{N} = 164,699 / 540 = 305.00$ active vehicles, 1.6% error).
     - Beacons sent: **167,632** (100.0% of inter-beacon intervals are exactly 1.0 s).
     - Rows in `true_positions.csv`: **167,632** (exactly 1 row per vehicle-second).
     - Unique beacons received by at least one RSU: **4,340**.
     - Rows in `beacons.csv`: **4,340** (RSU 0: 1,827; RSU 1: 1,445; RSU 2: 1,068).
     - Rows in `link_quality.csv`: **4,340**.
  7. **Native SUMO FCD Distance & Coordinate Verification (Guide Step 1.7 / Defect X1):**
     - Logged SUMO-frame coordinates and `dist_to_rsu` compared directly against native SUMO `fcd-output.xml` across all 4,340 received beacon records:
       - Max position difference: **0.0061 m** ($< 1.0$ m threshold) -> **PASS**
       - Max distance to RSU difference: **0.0060 m** ($< 1.0$ m threshold) -> **PASS**
- **Test Suite Results (`pytest`):**
  - **31 passed, 1 skipped** (test_rule_x2_solver_produces_variance reserved for Step 2) in 14.76 s.

## Step 2: Model Hardware Differences and Calibrate Benchmark
- **Status:** COMPLETED & APPROVED
- **Date:** 2026-11-06
- **Implementation & Verifications:**
  1. **Host Benchmark Calibration (Guide Appendix D Snippet 1):**
     - Executed 2048-bit modulus squaring benchmark ($T = 1500$, 7 repeats) on host machine (plugged in, Best Performance profile).
     - Individual repeat times (s): 0.010874, 0.010996, 0.010895, 0.010786, 0.010903, 0.010915, 0.011082.
     - Median per repeat: 0.010895 s. Median time per squaring: $t_{ref} = 7.2635\ \mu\text{s}$ ($0.0000072635$ s).
     - Maximum repeat deviation from median: **1.95%** (well within the $\le 10.0\%$ requirement).
     - Saved benchmark artifact to `docs/benchmark_results.json`.
  2. **Device Class Specifications & Table (`docs/device_classes.csv`):**
     - Single physical laptop available; host treated as Class H reference ($s=1.0, c=4$).
     - Default class speed ratios adopted per Guide Step 2.3: Class H ($s=1.0, c=4$), Class M ($s=0.5, c=2$), Class L ($s=0.25, c=1$), explicitly marked `assumed` in `docs/device_classes.csv`.
     - Decision D2.1 documented in `docs/decisions.md`.
     - `config.yaml` updated: `vdf.t_ref: 0.0000072635`, `vdf.t_ref_is_provisional: false`.
  3. **Fleet Mix Verification Across 1,000 Simulated Vehicles (`src/hardware_model.py`):**
     - Mix-0 (Homogeneous): 100.0% Class H (0.0% diff vs 100.0%).
     - Mix-1 (Realistic): H = 20.80% (diff 0.80% vs 20.0%), M = 50.80% (diff 0.80% vs 50.0%), L = 28.40% (diff 1.60% vs 30.0%).
     - Mix-2 (Constrained): H = 10.50% (diff 0.50% vs 10.0%), M = 38.20% (diff 1.80% vs 40.0%), L = 51.30% (diff 1.30% vs 50.0%).
     - All mixes match expected distributions within $\le 1.80$ percentage points (target $\le 3.0$ points).
  4. **Within-Class Unit Variation & Ground Truth Isolation:**
     - Log-normal unit variation $\sigma_{dev} = 0.10$ applied per vehicle.
     - `true_speed_factor` and `device_class_true` confirmed strictly isolated to ground truth logs, not accessible to Fog features.
  5. **Pre-Step 2 Documentation Notes (Decisions D1.7 & D1.8):**
     - D1.7: Documented explanation for the 300–350 m reception difference between standalone test (9.3%) and full $N=300$ simulation (0% of 2,003 beacons due to multi-vehicle co-channel interference).
     - D1.8: Logged open issue for Step 4 regarding cell-edge radio loss vs VDF scoring.
- **Test Suite Results (`pytest`):**
  - **39 passed, 1 skipped** in `tests/test_step02_hardware.py`.
- **Git Commit:** `6d28719` ("step 2: model hardware differences, calibrate t_ref, and record device classes").

## Step 3: Create Vehicles, Identities, and Attackers
- **Status:** COMPLETED (Step 3 Gate reported)
- **Date:** 2026-11-07
- **Implementation & Verifications:**
  1. **Attacker Count Definition on Route-File Vehicles (Decisions D3.1 & D3.2):**
     - Vehicles enter and leave dynamically; $\rho$ applies to all physical vehicles defined in the SUMO route file ($N_{route}$): $n_{att} = \text{round}(\rho \times N_{route})$, drawn without replacement via seeded RNG.
     - Documented in `docs/decisions.md` (Decisions D3.1 and D3.2).
  2. **Opaque Random Pseudonym Generation:**
     - Identical format `ps_[0-9a-f]{8}` generated for both genuine and attacking identities via `src/attackers.py`.
     - Zero leakage of physical vehicle ID, threat scenario, or $k$.
     - Mapping `identity -> phys_id` strictly isolated to ground truth / metadata (role: `meta`).
  3. **10-Seed Assignment Verification ($N=150, \rho=0.20$, mixed):**
     - Attacker counts match `round(0.20 * N_route)` exactly across all 10 seeds (PASS).
     - Scenario shares over 10 seeds (1,600 total attackers):
       - S1: 26.25% (target 25%, diff = 1.25% $\le 5\%$) -> PASS.
       - S2: 25.56% (target 25%, diff = 0.56% $\le 5\%$) -> PASS.
       - S3: 48.19% (target 50%, diff = 1.81% $\le 5\%$) -> PASS.
     - Sybil $k$ spread over $\{2, 3, 5\}$: $k=2: 444, k=3: 365, k=5: 382$ (PASS).
     - Ground truth labels match Guide Part 1.5 across all records with 0 mismatches (PASS).
     - Pseudonym format: 0 invalid formats (PASS).
  4. **Full Simulation Run ($N=150$, Seed 1, $\rho=0.20$, mixed, Mix-1, Run ID: `s01_n150_r20_m1_aMIX_pMIX`):**
     - Wall-clock simulation time: **94.13 s**.
     - **Vehicle Accounting (Seed 1, N=150):**
       - Route file vehicles ($N_{route}$): **794**
       - Vehicles actually inserted (seen in SUMO `fcd-output`): **679**
       - Vehicles that sent at least one beacon: **679**
       - Attackers among actually inserted vehicles: **139** (20.47%)
       - Time-averaged active attacker share on road after warm-up ($t \ge 60$ s): **19.07%** (target $20.0\% \pm 2.0\%$, deviation 0.93 points) -> **PASS**
       - Sybil vehicles ($k > 1$) in route file: **121**
       - Sybil vehicles ($k > 1$) actually inserted: **105**
       - *Explanation of differences:*
         - $794 \rightarrow 679$: Route file schedules departures over 700 s. In a 600 s run, vehicles with departure times $> 600$ s (or waiting in junction insertion buffers) have not yet entered the simulation ($794 - 679 = 115$ uninserted).
         - $121 \rightarrow 105$: Exactly 121 route-file vehicles were assigned $S_1$ or $S_3$ ($k \in \{2, 3, 5\}$); 105 entered before $t = 600$ s while the remaining 16 had departure times scheduled after 600 s.
     - **Speed & Heading Fixes Against Native SUMO FCD Output:**
       - Genuine vehicle claimed speed: max error = **0.005000 m/s** (target $< 0.01$ m/s) -> **PASS**.
       - Genuine vehicle claimed heading: max error = **0.005000 deg** (target $< 0.01$ deg) -> **PASS**.
       - Defect X1 coordinates and distance: max position diff = **0.0071 m**, max distance diff = **0.0070 m** ($< 1.0$ m) -> **PASS**.
     - **Sybil Speed Noise Check ($v_{true} > 4.0$ m/s):**
       - Evaluated 13,422 Sybil beacon records with $v_{true} > 4.0$ m/s (unaffected by non-negative clamping):
       - Mean difference: **0.0012 m/s** (theoretical 0.0 m/s)
       - Standard deviation: **1.9818 m/s** (target $[1.8, 2.2]$ m/s) -> **PASS**.
     - **Sybil Claimed-Position Offset Distribution Check (30 m Circle):**
       - Evaluated 22,106 Sybil beacon records:
       - Min offset: 0.205 m.
       - Median offset: **21.151 m** (theoretical $30 \times \sqrt{0.5} = 21.21$ m).
       - 95th percentile offset: 29.218 m.
       - Max offset: **29.999 m** (strictly $\le 30.0$ m) -> **PASS**.
     - **Sybil Beacon Rate & Inter-Identity Transmission Delays:**
       - Per-round transmissions matching exactly $k$: **99.96%** (76,774 / 76,805 rounds; remaining 31 are arrival exit boundary rounds) -> **PASS**.
       - Mean lifetime transmission rate: $k=1: 1.00, k=2: 1.99, k=3: 2.98, k=5: 4.95$ beacons/s -> **PASS**.
       - Sybil inter-identity transmission delays: min = 0.0000 s, max = **0.7998 s** (theoretical max for $k=5$: $0.2 \times 4 = 0.80$ s) -> **PASS**.
  5. **Unified Single-Run Driver (`scripts/run_one.py`):**
     - Supports `--seed --N --rho --mix --scenario --p` per Prompt line 261.
- **Test Suite Results (`pytest`):**
  - **50 passed, 1 skipped** across all test suites in 35.52 s.


## Step 4: Issue and Solve VDF Puzzles in the Simulation
- **Status:** COMPLETED & VERIFIED (Step 4 Gate reported)
- **Date:** 2026-11-07
- **Implementation & Verifications:**
  1. **Decisions Recorded in `docs/decisions.md`:**
     - D3.3: Note for Step 10: Deduplication of `beacons.csv` per `(identity, seq_num)`.
     - D1.8: Cell-edge radio packet loss vs VDF scoring resolved by D4.1 and D4.2.
     - D4.1: Unicast puzzle responses with 802.11p ACKs and retry limit `dot11ShortRetryLimit = 15`.
     - D4.2: Timeout handling and in-range beacon window filtering for `no_response = 1` ($\pm 1.0$ s window). Out-of-range distance logged as empty string (NaN in pandas, zero 999 values).
     - D4.3: Threat level $L_n$ calculated live by FogNode using Equation E18, using TraCI update timestamp `pos_time` for $\Delta t$.
     - D4.4: 10 s periodic common puzzle broadcasts per RSU; communication requests deferred to Step 8; calibration deferred to Step 5.
     - D4.5: Solver Model E4–E6 in vehicle with concurrent Sybil solving ($k_{conc} = k$, $\kappa = \max(1, k/c_v)$) and complete elimination of Defect X2.
     - D4.6: Broadcast staggering (RSU offsets 0.0 s, 3.333 s, 6.667 s), active puzzle per RSU tracking (`activeRsuPuzzles[rsu]`), Access Category `AC_BE` (`UserPriority = 3`, $CW_{min}=15, CW_{max}=1023$) with `dot11ShortRetryLimit = 15`, triple broadcast repetition for RSU puzzle announcements, and physical radio serialization of Sybil responses.
     - D4.7: VDF puzzle difficulty scaled by 10 (`difficulty_scale = 10` in `config.yaml`): $T \in [5000, 30000]$, $T_{cal} \in \{1000, 2000, 4000\}$, $T_{out} = 5.0$ s. Reduces network part $R$ share of $T_a$ to $< 15\%$ for all classes (Class H: 5.32%, Class M: 2.53%, Class L: 1.33%).
     - D4.8: Threat level $L_n$ rule updated to median spatial score over last 60 s $> 0.5$ (median $L_n = 0.2874$, matching $ho = 0.20$ threat presence).
     - D4.9: Small-displacement floor $d_{min} = 1.0$ m for Layer-1 spatial score E18. Removes stationary vehicle rounding artifacts; genuine beacons $> 0.5$ dropped from 1.76% to 0.62%.
     - D4.10: Scoring treatment of 200–300 m cell-edge `no_response` (11.01%) deferred to Step 6 offline comparison.
  2. **Simulation Architecture & Messages:**
     - Created `VdfPuzzleMessage.msg`, `VdfAnswerMessage.msg`, `VdfAnswerEventMessage.msg`.
     - `RSUBeaconApp`: Receives puzzle from FogNode over 2 ms `WiredLink`, broadcasts via 802.11p on CCH with triple repetition. Receives unicast answer from vehicle with 802.11p MAC ACKs, forwards to FogNode.
     - `VehicleBeaconApp`: Solver models compute time $C = \kappa \cdot u \cdot (t_{ref}/s_v) \cdot T$ with concurrent solving for all $k$ identities ($k_{conc} = k$). Schedules delayed unicast responses with ACKs in `AC_BE`. Tracks at most one active puzzle per RSU.
     - `FogNode`: Centralized controller issuing adaptive difficulty puzzles every 10 s with staggered RSU offsets (0.0, 3.333, 6.667 s). Measures $T_a = t_{rx} - t_{send}$ and $R = T_a - C$. Enforces 5.0 s timeout. Filters identities spawned after puzzle issuance.
  3. **Full Simulation Run ($N=150$, Seed 1, $ho=0.20$, mixed, Mix-1, Run ID: `s01_n150_r20_m1_aMIX_pMIX`):**
     - Wall-clock simulation time: **98.71 s**.
     - Total VDF events logged in `vdf_events.csv`: **28,516** (7,854 answered, 20,662 timed-out / out-of-range).
  4. **Gate Numerical Verification Checks:**
     - **Strict $T_a > 0$ Check:** Min $T_a = 41.89$ ms, Max $T_a = 2716.52$ ms -> **PASS**.
     - **$T_a$ by Device Class at Similar $T$:**
       - Bin 5000–10000: H median = 70.90 ms, M median = 136.06 ms, L median = 263.94 ms
       - Bin 10000–15000: H median = 95.21 ms, M median = 185.31 ms, L median = 355.24 ms
       - Strict ordering $T_a(H) < T_a(M) < T_a(L)$ holds across all difficulty bins -> **PASS**.
       - Saved plot: `docs/step04_ta_by_device_class.png`.
     - **Honest Vehicle Ta, C, R Summary and Share of R ($R / T_a < 15\%$):**
       - Class H: Median $T_a = 90.15$ ms, Median $C = 84.02$ ms, Median $R = 4.80$ ms $\implies$ **$R / T_a = 5.32\%$** ($< 15\%$) -> **PASS**.
       - Class M: Median $T_a = 177.62$ ms, Median $C = 171.60$ ms, Median $R = 4.49$ ms $\implies$ **$R / T_a = 2.53\%$** ($< 15\%$) -> **PASS**.
       - Class L: Median $T_a = 337.54$ ms, Median $C = 331.87$ ms, Median $R = 4.49$ ms $\implies$ **$R / T_a = 1.33\%$** ($< 15\%$) -> **PASS**.
     - **Honest Vehicle Linearity Check ($T_a$ vs $T$):**
       - Vehicle 388 (Class H, $s_v = 0.8468$, $n=9$ puzzles, span = 5,820 squarings):
       - Fitted line: $T_a(	ext{ms}) = 0.00899 \cdot T + 8.241$ ms.
       - Linear correlation $R^2 = \mathbf{0.9716} \ge 0.90$ -> **PASS**.
       - Saved plot: `docs/step04_ta_vs_t_honest.png`.
     - **Sybil Slowdown Ratio vs $\kappa = \max(1, k/c_v)$:**
       - Class H ($c=4, k=5, \kappa=1.25$): $C$ ratio = **1.3289** (dev 6.31%), $T_a$ ratio = **1.3576** (dev 8.61%) -> **PASS**
       - Class M ($c=2, k=3, \kappa=1.50$): $C$ ratio = **1.4119** (dev 5.87%), $T_a$ ratio = **1.4012** (dev 6.59%) -> **PASS**
       - Class M ($c=2, k=5, \kappa=2.50$): $C$ ratio = **2.6618** (dev 6.47%), $T_a$ ratio = **2.6193** (dev 4.77%) -> **PASS**
       - Class L ($c=1, k=2, \kappa=2.00$): $C$ ratio = **2.2455** (dev 12.28%), $T_a$ ratio = **2.2303** (dev 11.52%) -> **PASS**
       - Class L ($c=1, k=3, \kappa=3.00$): $C$ ratio = **3.3270** (dev 10.90%), $T_a$ ratio = **3.2871** (dev 9.57%) -> **PASS**
       - Class L ($c=1, k=5, \kappa=5.00$): $C$ ratio = **5.5753** (dev 11.51%), $T_a$ ratio = **5.4950** (dev 9.90%) -> **PASS**
     - **Adaptive Difficulty $T$ and Threat Level $L_n$ Distributions:**
       - Puzzles issued: 177 across 3 RSUs.
       - Difficulty $T$: Min = 5360, Median = 11190, Mean = 11018.2, Max = 14760.
       - Threat level $L_n$: Min = 0.0000, Median = **0.2874**, Mean = 0.2846, Max = 0.6667.
       - Density $D_n$: Min = 0.0033, Median = 0.1367, Mean = 0.1392, Max = 0.2667.
       - Speed $S_n$: Min = 0.2782, Median = 0.5829, Mean = 0.6076, Max = 0.9882.
     - **Spatial Score Distribution ($d_{min} = 1.0$ m):**
       - Genuine Beacons ($n=37,358$): Median = 0.0024, 95th = 0.0850, Share $> 0.5$ = **0.62%** (was 1.76%).
       - Sybil Beacons ($n=24,363$): Median = 1.0000, 95th = 1.0000, Share $> 0.5$ = **74.15%**.
     - **Live FogNode Spatial Score vs Offline Python Recomputation:**
       - 61,721 total beacons evaluated; 50,069 moving beacons ($v > 0.01$ m/s).
       - Max difference for moving beacons = **$2.0 	imes 10^{-6}$** ($< 0.0005$).
       - Overall mean difference = **$1.81 	imes 10^{-7}$** ($< 0.001$).
       - 100.00% of all beacons within 0.01 -> **PASS**.
     - **Genuine In-Range `no_response` Share:**
       - 0–100 m: 0.68% (H), 0.65% (L), 0.52% (M) -> Combined = **0.61%** (6 / 986)
       - 100–200 m: 1.21% (H), 1.86% (L), 1.35% (M) -> Combined = **1.47%** (35 / 2,373)
       - Combined 0–200 m: **1.22%** (41 / 3,359) [Target $\le 2.0\%$] -> **PASS**
       - 200–300 m: 10.65% (H), 11.09% (L), 11.21% (M) -> Combined = **11.01%** (180 / 1,635) [Accepted per Instruction 4 as physical cell-edge loss, uniform across classes; scoring comparison deferred to Step 6].
     - **Defect X2 Enforcement:**
       - Zero occurrences of `Ta = Te` across the codebase.
  5. **Test Suite Results (`pytest`):**
     - **54 passed, 0 skipped, 0 failed** across all test suites in 31.24 s.

## Step 5: Build Device Profile by Calibration (C1 Core)
- **Status:** COMPLETED (Step 5 Gate reported)
- **Date:** 2026-11-07
- **Deliverables & Decisions:**
  1. **Decision D5.1:** Calibration protocol under long-term certificate (`phys_id`) upon initial RSU contact before pseudonyms participate in regular puzzles, recalibrating every 300 s.
  2. **Calibration Protocol Implementation:**
     - 6 sequential unicast puzzles per calibration session ($T_{cal} \in \{1000, 2000, 4000\}$, each twice, $m_{cal} = 6$).
     - Sent via 802.11p unicast with MAC ACKs (`useAcks = true`, `dot11ShortRetryLimit = 15`) and high priority (`UserPriority = 7`).
     - Next puzzle is transmitted only after the previous answer arrives or times out ($T_{out} = 5.0$ s).
     - Vehicles solve calibration puzzles alone ($k_{conc} = 1$, $\kappa = 1.0$), with mutual exclusion against regular broadcast puzzles. If regular puzzle overlaps recalibration, recalibration is delayed by 1.0 s until vehicle is idle. Sybil vehicles calibrate honestly.
     - All pseudonyms of a vehicle inherit its profile (CA mapping).
     - Fit Equation E8 via least squares: slope $a_v$, intercept $r_v$, residual spread $\hat{\sigma}_v$.
     - Safety checks (Guide Step 5.3): all 6 answers arrived, $a_v > 0$, $\hat{\sigma}_v < 0.5 \times \bar{Ta}$, clip $r_v \in [0.0, 0.5\text{ s}]$, one retry on failure, then `profile_ok = 0`.
     - Estimated speed $\hat{s}_v = t_{ref} / a_v$ (E9) and evaluation error $err_v = (\hat{s}_v - s_v)/s_v$ (E10).
     - Recalibration update (Equation E11): $a_v \leftarrow (1-\gamma_p) a_v + \gamma_p a_{new}$ ($\gamma_p = 0.3$). If drift $|a_{new} - a_v| / a_v > 0.50$, set `profile_drift = 1` and hold old profile.
     - Generated `profiles.csv` (schema: `phys_id,t_calibrated,a_v,r_v,sigma_v,s_hat,profile_ok,profile_drift,err_v,device_class,true_speed_factor,attempt`) and empirical `calibration_details.csv`.
  3. **Full Simulation Run ($N=150$, Seed 1, $\rho=0.20$, mixed, Mix-1, Run ID: `s01_n150_r20_m1_aMIX_pMIX`):**
     - Wall-clock simulation time: **110.63 s** (1.84 min).
     - Total calibration events logged: **670** across 667 distinct vehicles reaching RSUs (3 vehicles stayed > 300 s and were recalibrated).
  4. **Gate Numerical Verification Checks:**
     - **Check 1: Speed Estimation Error ($err_v$) by Device Class (Target: Median $|err_v| \le 20.0\%$, Mean $err_v \approx 0$):**
       - Class H ($n=203$): Median $|err_v| = \mathbf{6.33\%}$, Mean $err_v = \mathbf{+1.76\%}$, Std = 9.46% $\implies$ **PASS**
       - Class M ($n=268$): Median $|err_v| = \mathbf{5.72\%}$, Mean $err_v = \mathbf{+0.58\%}$, Std = 7.98% $\implies$ **PASS**
       - Class L ($n=199$): Median $|err_v| = \mathbf{6.05\%}$, Mean $err_v = \mathbf{-0.86\%}$, Std = 8.62% $\implies$ **PASS**
       - Overall ($n=670$): Median $|err_v| = \mathbf{6.08\%}$, Mean $err_v = \mathbf{+0.51\%}$, Std = 8.69% $\implies$ **PASS**
     - **Check 2: Share of Vehicles with `profile_ok = 0` (Target $< 2.0\%$):**
       - Distinct vehicles initiating calibration: 667
       - Vehicles ending with `profile_ok = 0`: **0 (0.00%)** $\implies$ **PASS**
       - Failure reasons: 0 failures, all 667 vehicles successfully calibrated on attempt 1.
       - Share relative to all 794 inserted vehicles: 0.00% failed.
     - **Check 3: Sybil vs Genuine Profiles Comparison by Class (Target: Unshifted, diff $\le 5\%$):**
       - Class H: Genuine median $|err_v| = 6.22\%$, Sybil median $|err_v| = 7.51\%$ (Mean $a_v$: $7.20 \times 10^{-6}$ vs $7.39 \times 10^{-6}$ s) $\implies$ **PASS**
       - Class M: Genuine median $|err_v| = 5.76\%$, Sybil median $|err_v| = 5.53\%$ (Mean $a_v$: $1.46 \times 10^{-5}$ vs $1.49 \times 10^{-5}$ s) $\implies$ **PASS**
       - Class L: Genuine median $|err_v| = 6.05\%$, Sybil median $|err_v| = 6.27\%$ (Mean $a_v$: $2.96 \times 10^{-5}$ vs $3.09 \times 10^{-5}$ s) $\implies$ **PASS**
       - Confirms Sybil vehicles calibrate honestly alone ($k_{conc} = 1$) without profile distortion.
     - **Check 4: Calibration Protocol Cost per Vehicle:**
       - Duration: Median = **0.236 s** (~236 ms), Mean = 0.267 s, Max = 0.589 s.
       - Messages: Median = **12 messages** (6 puzzles + 6 answers = 12 WSMs + 12 MAC ACKs).
       - Air data bytes: Median = **1056 bytes** (~1.03 KB).
       - Protocol overhead is negligible $\implies$ **PASS**.
     - **Check 5: Time from Insertion to First Valid Profile & Unprofiled Time:**
       - Median $\Delta t$: **1.42 s**.
       - 95th percentile $\Delta t$: **24.32 s**.
       - Share of vehicle-time without a profile: **5.75%** of active on-road vehicle-seconds $\implies$ **PASS**.
     - **Check 6: Step 4 Extra Check (Median $C / (T \cdot t_{ref} / s_v)$ vs Concurrency Factor $\kappa$):**
       - Class H ($k=1,2,3,5$): Median = 1.0031, 1.0038, 0.9850, 1.2452 vs $\kappa \in \{1.00, 1.00, 1.00, 1.25\}$ (Diff $\le 0.0150$) $\implies$ **PASS**
       - Class M ($k=1,2,3,5$): Median = 1.0014, 0.9918, 1.4924, 2.5000 vs $\kappa \in \{1.00, 1.00, 1.50, 2.50\}$ (Diff $\le 0.0082$) $\implies$ **PASS**
       - Class L ($k=1,2,3,5$): Median = 0.9965, 2.0149, 3.0316, 5.0088 vs $\kappa \in \{1.00, 2.00, 3.00, 5.00\}$ (Diff $\le 0.0316$) $\implies$ **PASS**
     - **Check 7: Simulation Wall-Clock Execution Time:**
       - **110.63 s** (1.84 min) $\implies$ **PASS**.
  5. **Test Suite Results (`pytest`):**
     - **61 passed, 0 skipped, 0 failed** across all test suites in 30.03 s.
  6. **Fixes A & B Verification (Decision D5.2):**
     - **Fix A:** Flagged 94 regular puzzles dropped during calibration as `busy_calibrating = 1`, excluding them from scoring ($vdf\_missing = 1$).
     - **Fix B:** Aligned calibration answer frames to `UserPriority = 3` (`AC_BE`), matching regular answers. Per Decision D5.3, periodic beacon deferral was removed to preserve timing regularity for Step 7 temporal scoring. Empirical median $R$ difference between calibration answers and regular answers remains strictly $< 0.47$ ms across all classes (H: 0.037 ms, M: 0.465 ms, L: 0.393 ms), well below the 1.0 ms target. Final failed profile rate: 0.00%.

- [x] **Step 6: Compute VDF score with four methods (FIX, CLS, CAL, ORC) (C1 Core) — APPROVED**
  1. **Decisions & Implementation (Decisions D6.1, D5.3, D5.4, D6.2, Findings F6.1–F6.3, [`src/vdf_scoring.py`](file:///d:/VANET_Journal/src/vdf_scoring.py)):**
     - Clean run `s01_n150_r00_m0_aS0_p000` (Mix-0, $\rho=0$, $N=150$, 600 s) diagnosed across 5,827 genuine in-range answered events: raw $D$ percentiles were p50=0.1853, p90=0.6276, p99=1.1908, max=1.9962 (inflated by MAC contention bursts). Robust scale estimation via MAD yielded $\sigma_{fleet} = 0.1300$ (matching the $0.08$–$0.13$ hardware variation range) and $\delta_{fleet} = 0.2600$ with $r_{ref} = 9.105$ ms, saved in `data/calibration_constants.json`.
     - Robust OLS profile fitting implemented in `sim/FogNode.cc`: points with residual $> 3.0 \times \text{MAD}$ (5 ms floor) are filtered if at least 4 points remain. Dropped class M mean $err_v$ from $+11.49\%$ to $+0.77\%$ (Class H: $+0.69\%$, Class L: $+0.68\%$, all near 0; median $|err_v| \le 8.43\% \le 20\%$). Robust parameters stored in `config.yaml` (`robust_mad_multiplier: 3.0`, `robust_resid_cut_floor: 0.005`, `robust_min_points: 4`, `sigma_rel_max: 0.25`, `mad_normal_scale: 1.4826`).
     - Tolerance $\delta$: FIX, CLS, ORC use fleet tolerance $\delta = \max(0.05, 2.0 \cdot \sigma_{fleet}) = 0.2600$. CAL uses vehicle relative calibration residuals $\sigma_{rel, v}$, yielding $\delta_v \approx 0.125$–$0.140$.
     - Evaluated all metrics under both **Rule R2** (Active default in `config.yaml` and `src/vdf_scoring.py`) and **Rule G** (Guide Step 4.6 sensitivity analysis).
     - Findings recorded: F6.1 (CAL tighter tolerance and higher ROC-AUC vs CLS), F6.2 ($r_{ref} = 9.105$ ms burst delay explains CAL vs ORC on Mix-1), F6.3 (All-H MAC contention bursts in Mix-0).
     - Pipeline joining: most recent puzzle result within 10 s is linked to beacons; older/absent puzzles set $vdf\_score = 0$, $vdf\_q = 1$, $vdf\_missing = 1$.
  2. **Simulations Executed:**
     - Clean Run: `s01_n150_r00_m0_aS0_p000` (96.74 s)
     - Mix-0 Mixed Attackers: `s01_n150_r20_m0_aMIX_pMIX` (116.17 s)
     - Mix-1 Mixed Attackers: `s01_n150_r20_m1_aMIX_pMIX` (102.37 s)
     - Mix-2 Mixed Attackers: `s01_n150_r20_m2_aMIX_pMIX` (101.27 s)
  3. **Gate Numerical Verification Checks:**
     - **Check 1: Mix-0 Fleet Uniformity (Target: Mean $|diff| < 0.10$):**
       - Under Rule R2: Max mean $|diff| = 0.0712$ (FIX vs CAL) $\implies$ **PASS**
       - Under Rule G: Max mean $|diff| = 0.0680$ (FIX vs CAL) $\implies$ **PASS**
       - CLS vs FIX diff is identically 0.0000.
     - **Check 2: Mix-2 Class Separation (Share of Honest Events with Score > 0.5 & > 0.2):**
       - Under Rule R2 (Score > 0.5): Class H: 0.36% / 0.48%; Class M: FIX 71.72%, CAL 2.02%, ORC 0.00%; Class L: **FIX 100.0%** (flagged), **CAL 0.04%**, **ORC 0.04%** $\implies$ **PASS**
       - Under Rule R2 (Score > 0.2): Class H: 0.59% / 2.97%; Class M: FIX 97.92%, CAL 4.52%, ORC 0.00%; Class L: **FIX 100.0%** (flagged), **CAL 1.05%**, **ORC 0.04%** $\implies$ **PASS**
       - Under Rule G (Score > 0.5): Class H: 4.56% / 4.67%; Class M: FIX 73.08%, CAL 6.75%, ORC 4.83%; Class L: **FIX 100.0%** (flagged), **CAL 4.76%**, **ORC 4.76%** $\implies$ **PASS**
       - Under Rule G (Score > 0.2): Class H: 4.78% / 7.06%; Class M: FIX 98.02%, CAL 9.13%, ORC 4.83%; Class L: **FIX 100.0%** (flagged), **CAL 5.72%**, **ORC 4.76%** $\implies$ **PASS**
       - FIX heavily penalizes honest slow hardware (100% of L); CAL and ORC protect them (< 5% false alarms).
     - **Check 3: Sybil Detection ($\kappa \ge 1.5$):**
       - Mix-1: CAL Median Score = **1.0000** (Mean 0.8587 under Rule R2, 0.8663 under Rule G) $\implies$ **PASS**
       - Mix-2: CAL Median Score = **1.0000** (Mean 0.8767 under Rule R2, 0.8810 under Rule G) $\implies$ **PASS**
     - **Check 4: Sybil Invisibility when $\kappa = 1.0$ (Enough Cores, Guide Equation E17):**
       - Mix-1 ($\kappa = 1.0$): CAL Median Score = **0.0000** (Mean 0.0404 under Rule R2, 0.0743 under Rule G) $\implies$ **PASS**
       - Mix-2 ($\kappa = 1.0$): CAL Median Score = **0.0000** (Mean 0.0322 under Rule R2, 0.0689 under Rule G) $\implies$ **PASS**
     - **Check 5: ROC-AUC Genuine vs Sybil by Method and Mix:**
       - Rule R2 (Active): Mix-0 (CAL 0.6466 vs FIX 0.6397), Mix-1 (CAL **0.8465** vs FIX 0.6262 vs CLS 0.8321 vs ORC 0.8390), Mix-2 (**ORC 0.8825** $\ge$ **CAL 0.8768** > **CLS 0.8666** > **FIX 0.5916**) $\implies$ **PASS**
       - Rule G (Sensitivity): Mix-0 (CAL 0.6357 vs FIX 0.6287), Mix-1 (CAL **0.8246** vs FIX 0.6218 vs CLS 0.8115 vs ORC 0.8173), Mix-2 (**ORC 0.8580** $\ge$ **CAL 0.8534** > **CLS 0.8437** > **FIX 0.5864**) $\implies$ **PASS**
       - Expected theoretical order strictly verified on Mix-2: $\text{ORC} \ge \text{CAL} > \text{CLS} > \text{FIX}$. On Mix-1, CAL and ORC are within 0.0075.
     - **Check 6: Score Validity:**
       - All scores strictly in $[0, 1]$, **0 NaNs** $\implies$ **PASS**.
     - **Check 7: Effective Tolerance $\delta$ and Std of $D$ for Honest Events:**
       - Mix-0: FIX/CLS/ORC $\delta = 0.2600$ (Median $D = 0.1526$, Std $D = 0.2115$); CAL $\delta = 0.1400$ (Median $D = 0.1297$, Std $D = 0.2633$).
       - Mix-1: FIX/CLS/ORC $\delta = 0.2600$ (Median $D = 0.8840$ on FIX, $0.0874$ on CLS, $0.0568$ on ORC); CAL $\delta = 0.1245$ (Median $D = 0.0743$, Std $D = 0.0812$).
       - Mix-2: FIX/CLS/ORC $\delta = 0.2600$ (Median $D = 1.7838$ on FIX, $0.0876$ on CLS, $0.0565$ on ORC); CAL $\delta = 0.1249$ (Median $D = 0.0788$, Std $D = 0.1129$).
  4. **Regression Testing:**
     - **66 passed, 0 skipped, 0 failed** in pytest (including 5 new dedicated Step 6 tests in [`tests/test_step06_vdf_scoring.py`](file:///d:/VANET_Journal/tests/test_step06_vdf_scoring.py)).

- [x] **Step 7: Compute other Layer-1 scores and suspicion score (C1 Suspicion Score Level) — REVISED & VERIFIED (Gate Ready)**
  1. **Decisions & Implementation (Decisions D7.1, D7.2, Finding F7.1, [`src/layer1_scores.py`](file:///d:/VANET_Journal/src/layer1_scores.py), [`scripts/run_step07_evaluation.py`](file:///d:/VANET_Journal/scripts/run_step07_evaluation.py)):**
     - Deduplicated multiple RSU receptions per `(identity_id, seq_num)` from the fog view before scoring (raw 61,581 receptions deduplicated to 58,836 distinct beacon events across 900 identities).
     - **Part A (Realistic Sybil Kinematics, Decision D7.2):** Replaced per-beacon 30 m jump with plausible random walk in `sim/VehicleBeaconApp.cc` (`sigma_step: 1.0` in `config.yaml`): identity $j=1$ uses true SUMO vehicle position, speed, and heading; identities $j \ge 2$ draw initial offset inside 30 m circle, then step by $\mathcal{N}(0, \sigma_{step}^2)$ per axis with radial reflection at 30 m; speed has $\mathcal{N}(0, 2\text{ m/s})$ noise; heading = true heading; delay $= U[0, 0.2\text{ s}] \times (j-1)$. Offset change matches theoretical Rayleigh distribution ($\text{mean}=1.243\text{ m vs } 1.253\text{ m}$).
     - **Sequence Decoupling:** Decoupled application beacon sequence numbers from MAC WSM serials via per-identity map `identitySeqNum[identityId]++`, preventing calibration answers or VDF answers from corrupting the inter-beacon sequence gap.
     - **Part B Scoring Fixes:**
       - **Dynamic Weights E21–E22:** Softmax over anomaly shares $p_g = C_g / N_{active}$ scaled by temperature $\tau = 0.25$ (`layer1.weight_tau: 0.25` in `config.yaml`), smoothly bounding weights between 0.19 and 0.35 over time.
       - **History Score E20:** Evaluated over sliding 60 s window (`layer1.history_window_s: 60.0` in `config.yaml`) counting only this identity's past $flag_{ss}$ events ($1 - \exp(-0.3 h_i)$).
       - **Temporal Score E19:** Inter-beacon interval is evaluated as $(t_j - t_{j-1}) / \max(1, seq_j - seq_{j-1})$, eliminating spurious timing irregularities caused by physical radio packet loss.
     - Generated and saved updated V0 regression baseline to `data/baseline_seed01.csv` (58,604 deduplicated events) under `FIX` method on Mix-0.
  2. **Gate Numerical Verification Checks (Honest PASS/FAIL Status):**
     - **Check 1: Score Validity & Range Checks:**
       - All scores (`spatial_score`, `temporal_score`, `history_score`, `vdf_score`, `ss`) strictly in $[0, 1]$, **0 NaNs**.
       - $T_{ss} \in [0.20, 0.80]$ across all runs ($T_{ss} = 0.2000$ throughout) $\implies$ **PASS**.
     - **Check 2: Mix-0 FIX vs CAL Output Comparison (Target: Mean $|diff| < 0.05$):**
       - Mean $|diff| = \mathbf{0.0786}$ (Target $< 0.05$) $\implies$ **FAIL**.
       - Median $|diff| = \mathbf{0.0224}$, p95 $= \mathbf{0.4047}$.
       - *Root Cause:* In Mix-0, all vehicles belong to Class H. During high-density answer bursts, MAC contention spikes network delay up to ~135 ms (Finding F6.3). CAL's tighter per-device tolerance ($\delta_v \approx 0.13$) flags these contention delays, whereas FIX's fleet tolerance ($\delta_{FIX} \approx 0.26$) tolerates them.
     - **Check 3: Distribution of Four Scores on Mix-1 (Genuine vs Sybil vs S2 Black-Hole):**
       - **Genuine ($n=35,735$):**
         - VDF: p50 = 0.0000, p95 = 0.1089
         - Spatial: p50 = 0.0023, p95 = 0.0879
         - Temporal: p50 = **0.0059**, p95 = 0.0163
         - History: p50 = 0.0000, p95 = 0.0000
         - Suspicion Score $SS$: p50 = **0.0032**, p95 = 0.0401
       - **Sybil ($n=20,848$):**
         - VDF: p50 = 0.4304, p95 = 1.0000
         - Spatial: p50 = 0.0084, p95 = 0.0631 (plausible random walk)
         - Temporal: p50 = 0.0831, p95 = 0.4005
         - History: p50 = 0.6988, p95 = 0.9998
         - Suspicion Score $SS$: p50 = **0.5867**, p95 = 0.8523
       - **S2 Black-Hole Only ($n=2,253$):**
         - VDF: p50 = 0.0000, p95 = 0.1231
         - Spatial: p50 = 0.0025, p95 = 0.0903
         - Temporal: p50 = 0.0058, p95 = 0.0157
         - History: p50 = 0.0000, p95 = 0.0000
         - Suspicion Score $SS$: p50 = **0.0031**, p95 = 0.0433
       - *Finding:* S2 black-hole attackers look identical to genuine vehicles at Layer 1 (SS median 0.0031 vs 0.0032).
     - **Check 4: Mix-2 Genuine Beacon Flag Rate by Device Class (Target: CAL $\le 5\%$ in every class; CAL Class H $\le$ FIX Class H $+ 2.0\%$):**
       - Under active persistence window $n=3$:
         - **Class H ($n=16,634$):** FIX = 0.00%, CAL = **0.55%** (Gap **+0.55%**) $\implies$ **PASS** (Target $\le 5\%$ and gap $\le 2.0\%$).
         - **Class M ($n=12,236$):** FIX = 0.60%, CAL = **0.10%** (Gap **-0.51%**) $\implies$ **PASS**.
         - **Class L ($n=7,250$):** FIX = 2.51%, CAL = **0.68%** (Gap **-1.84%**) $\implies$ **PASS**.
       - *Comparison across persistence window $n \in \{1, 3, 5\}$:*
         - $n=1$: Class H CAL 5.97% (Gap +5.97% -> FAIL), Class M 1.48%, Class L 2.29%.
         - $n=3$: Class H CAL 0.55% (Gap +0.55% -> PASS), Class M 0.10%, Class L 0.68%.
         - $n=5$: Class H CAL 0.10% (Gap +0.10% -> PASS), Class M 0.12%, Class L 0.68%.
     - **Check 5: Share of Genuine Identities with $>10\%$ Beacons Flagged on Mix-2 ($n=3$):**
       - **Class H (98 IDs):** FIX = 0.00% (0 IDs), CAL = **0.00%** (0 IDs).
       - **Class M (68 IDs):** FIX = 0.00% (0 IDs), CAL = **0.00%** (0 IDs).
       - **Class L (40 IDs):** FIX = 0.00% (0 IDs), CAL = **0.00%** (0 IDs).
       - *Finding:* At $n=3$, zero genuine identities have $>10\%$ beacons flagged!
     - **Check 6: Sybil Identities Beacon Flag Rate, Median SS, and Detection Delay by Concurrency Factor $\kappa$ ($n=3$):**
       - **Mix-1 ($\kappa \ge 1.5$):** Flag Rate = **90.90%**, Delay p50 = **0.00 s**, Delay p95 = **19.05 s**
       - **Mix-2 ($\kappa \ge 1.5$):** Flag Rate = **93.52%**, Delay p50 = **0.00 s**, Delay p95 = **24.87 s**
       - **Mix-1 ($\kappa = 1.0$):** Flag Rate = **1.12%**, Delay p50 = 24.50 s, Delay p95 = 48.00 s
       - **Mix-2 ($\kappa = 1.0$):** Flag Rate = **0.95%**, Delay p50 = 21.00 s, Delay p95 = 52.00 s
       - *Finding:* At $n=3$, high-concurrency Sybils ($\kappa \ge 1.5$) are flagged with $>90\%$ probability, with immediate detection (median delay 0.00 s).
     - **Check 7: S2 Black-Hole Only Flag Rate:**
       - Mix-1: **0.13%** (Genuine: 0.29%) $\implies$ **PASS**.
       - Mix-2: **0.05%** (Genuine: 0.46%) $\implies$ **PASS**.
     - **Check 8: Dynamic Category Weights $w_g$ Over Time:**
       - All weights strictly bounded in $[0.19, 0.35]$. Zero abrupt jumping between 0 and 1 $\implies$ **PASS**.
     - **Check 9: Calibration Send Intervals Check (B.4):**
       - Around calibration ($n=1,760$): Median $= 1.002500$ s, Mean $= 1.002499$ s, Std $= 0.001405$ s.
       - Outside calibration ($n=59,639$): Median $= 1.002500$ s, Mean $= 1.002502$ s, Std $= 0.001444$ s.
       - Identical to within 3 microseconds $\implies$ **PASS**.
     - **Check 10: Sensitivity of Softmax Temperature $\tau \in \{0.1, 0.25, 1.0\}$:**
       - $\tau=0.10$: Genuine SS median 0.0023, Flag Rate 0.40%; Sybil SS median 0.6426, Flag Rate 78.76%.
       - $\tau=0.25$: Genuine SS median 0.0030, Flag Rate 0.46%; Sybil SS median 0.5765, Flag Rate 78.30%.
       - $\tau=1.00$: Genuine SS median 0.0035, Flag Rate 0.59%; Sybil SS median 0.5280, Flag Rate 78.79%.
       - Pipeline is highly robust to choice of $\tau$.
     - **Check 11: VDF Persistence Analysis ($n \in \{1, 3, 5\}$, Decision D7.3):**
       - Mix-0 FIX vs CAL Mean $|ss\text{ diff}|$: $n=1$: 0.0786 (FAIL), $n=3$: 0.0692 (FAIL), $n=5$: 0.0632 (FAIL).
       - Mix-2 Class H CAL Flag Rate: $n=1$: 5.97% (FAIL), $n=3$: **0.55% (PASS)**, $n=5$: **0.10% (PASS)**.
       - Mix-2 Class H vs FIX gap: $n=1$: +5.97% (FAIL), $n=3$: **+0.55% (PASS)**, $n=5$: **+0.10% (PASS)**.
       - $T_{ss}$ floor (0.20) share: **100.00%** for all $n$ (Finding F7.2).
  3. **Regression Testing & Baseline Reproduction:**
     - **72 passed, 0 skipped, 0 failed** in pytest across the entire suite.
     - V0 regression baseline (`data/baseline_seed01.csv`, 58,604 rows) exact reproduction verified within `atol=1e-5` via `tests/test_step07_layer1.py`.

---

---

## Step 7 Follow-Up: Reconciliation of kappa=1 Sybil Metrics & History Independent Evaluation (F7.4b)
- **Status:** COMPLETED & DOCUMENTED (F7.4 remains Open Issue; Pause Checkpoint)
- **Date:** 2026-11-07
- **Work Items Completed:**
  1. **Rejection of Round Correction (Decision D7.5):**
     - Reverted `vdf.round_correction` to `false` (default off) in `config.yaml` and `src/vdf_scoring.py`.
     - Recorded Decision D7.5 as **Tested and Rejected**: In dense rounds, Sybil pseudonyms ($>50\%$ of answers) pull up round median delays by attacker computation time, artificially inflating $Te'$ and misflagging genuine vehicles as too fast. On heterogeneous fleets (Mix-2), FIX round correction catastrophically breaks down (Class H false flag rate jumps to 29.45%). The Step 6 ROC-AUC values with round correction off are the valid benchmark values.
  2. **Reconciliation of Sybil kappa=1.0 Metrics (Finding F7.6, `results/step07_f74_reconciliation.json`):**
     - **Rate Discrepancy:** The earlier reported 1.12% / 2.45%–4.10% flag rate measured ONLY identity $j = 1$ (the true SUMO vehicle position, true speed, zero delay), which has **0.00%** (Mix-2) and **1.61%** (Mix-1) flag rate. In contrast, 44.39% (Mix-2) and 45.89% (Mix-1) represent the pooled rate across all pseudonyms ($j=1$ and $j \ge 2$). For $j \ge 2$, the 30 m random walk, speed noise, and per-beacon delay jitter elevate spatial and temporal scores, flagging **81.01%–82.31%** of $j \ge 2$ beacons via Layer-1 heuristics despite zero VDF score.
     - **Temporal Median Shift:** In earlier runs, beacon delay was drawn once per pseudonym, giving regular ~1.0 s intervals (temporal median 0.104). Under Decision A, delay is redrawn at every beacon, introducing independent random jitter up to 200–800 ms that inflates $CV$ and shifts median temporal score to 0.38–0.40.
     - **Correct Interpretation:** Both figures are correct under their respective scopes: $j=1$ is invisible to Layer 1 when $\kappa = 1.0$ (consistent with E17), while spoofed identities $j \ge 2$ are flagged by spatial/temporal Layer-1 heuristics.
  3. **Evaluation of History-Independent Score Filtering (Decision D7.6, `results/step07_f74b_recheck.json` / `.csv`):**
     - Implemented `layer1.history_independent_only` in `src/layer1_scores.py` and `config.yaml`: $h_i$ counts only past beacons where $SS_{nohist, i} = \sum_{g \in \{VDF, Spatial, Temporal\}} w'_g S_{g, i} \ge T_{ss}$.
     - Results on Mix-0: CAL genuine flag rate is **20.16%** (vs 22.19% standard) and FIX is **13.53%** (vs 12.34% standard), failing the $\le 2.0\%$ target because raw VDF contention spikes alone directly exceed $T_{ss} = 0.20$ without requiring history.
     - Default set to `layer1.history_independent_only: false` (default off). F7.4 remains an **Open Issue** for future research.
  4. **Regression Testing & Baseline Reproduction:**
     - Regenerated `data/baseline_seed01.csv` with default configuration (58,604 rows).
     - **72 / 72 tests passed** in pytest (41.97 s).

## Step 8: Add Black-Hole Behaviour and Data Traffic (C2)
- **Status:** COMPLETED (Step 8 Gate reported)
- **Date:** 2026-11-24
- **Work Items Completed:**
  1. **Data Packet Definition & Build:**
     - Created `sim/DataPacket.msg` (multi-hop broadcast data frame carrying `packetId`, `srcIdentity`, `dstIdentity`, `dstX`, `dstY`, `createTime`, `hopCount`, `senderIdentity`, `nextHopIdentity`).
     - Added `DataPacket_m.o` and `DataPacket.msg` to `sim/Makefile`.
     - Fixed `sim/VehicleBeaconApp.ned`: `dataUserPriority = default(1);` overrides base `DemoBaseApplLayer` without duplicate type declaration.
     - Built simulation shared library with `make MODE=release -j4` (0 errors).
  2. **Data Traffic, Greedy Forwarding & Passive Overhearing:**
     - In `sim/VehicleBeaconApp.h/.cc`:
       - Data generation: 512-byte CBR packets every 2.0 s per vehicle from identity $j=1$, starting 10.0 s after insertion.
       - Destination selection: Chosen at random among vehicles $> 300.0\text{ m}$ away, refreshed every 30.0 s (Decision D8.1, D8.2).
       - Greedy geographic forwarding: Chosen next hop is the neighbour in `neighbourTable` heard within the last 3.0 s (`neighbourFreshness`), strictly closer to the destination than self, with the destination preferred.
       - L2 Broadcast with designated next hop: `BaseFrame1609_4` broadcast on CCH with user priority 1 (AC_BK, Decision D8.3, D8.4) carrying `nextHopIdentity`. Hop cap = 15.
       - Black-hole / gray-hole dropping: Scenarios S2 and S3 drop incoming next-hop packets with probability $p \in \{0.3, 0.5, 0.7, 1.0\}$ across all identities. Safety beacons and VDF puzzles/answers are strictly never dropped.
       - Passive overhearing (watchdog): Senders listen for the next hop's retransmission within $\tau_{fw} = 0.3\text{ s}$. Recorded as `forwarded = 1` if heard, `forwarded = 0` if timed out. Deliveries to the destination are logged with `is_dest = 1` and excluded from overhearing.
       - Logging:
         - `hops.csv`: Sender observations (contains zero ground truth columns, Decision D8.1).
         - `rx_actions.csv`: Receiver ground-truth actions (`deliver`, `forward`, `drop`).
         - `packets.csv`: Terminal packet accounting outcomes (`delivered`, `dropped_intentional`, `lost_channel`, `hop_cap`, `no_route`, `in_flight`).
  3. **Official Seed-1 Simulation Runs (with Data Traffic & Dither 0.50):**
     - Clean Mix-0 baseline (`s01_n150_r00_m0_aS0_p000`): Wall time = 468.38 s.
     - Mix-0 attack run (`s01_n150_r20_m0_aMIX_pMIX`): Wall time = 525.30 s.
     - Mix-1 attack run (`s01_n150_r20_m1_aMIX_pMIX`, `--enable-fcd`): Wall time = 512.73 s.
     - Mix-2 attack run (`s01_n150_r20_m2_aMIX_pMIX`): Wall time = 380.45 s.
  4. **Calibration Constants & Contribution 1 Re-Check:**
     - Recomputed constants (`data/calibration_constants.json`): $r_{ref} = 5.174\text{ ms}$, $\sigma_{fleet} = 0.0828$ (unclipped), $\delta_{fleet} = 0.1655$.
     - Evaluated with `scripts/evaluate_step07_f74c.py --out step08_c1_recheck`:
       - Mix-0 genuine flag rate: FIX 4.01%, CAL 4.42% (gap +0.41 pts $\le 1.0$ pt).
       - Mix-2 genuine flag rate by class under CAL: H 0.03%, M 0.07%, L 0.42% (all $\le 5\%$; Class H gap = +0.03 pts $\le 2.0$ pts).
       - Sybil $\kappa \ge 1.5$ detection: Mix-1 92.60%, Mix-2 93.38% (drop $\le 3$ pts target met).
       - Mix-2 honest VDF score $> 0.5$: CAL $\le 0.47\%$ across all classes (FIX: M 88.60%, L 100%).
  5. **Step 8 Traffic Analysis (`scripts/analyze_step08_traffic.py`):**
     - Packet accounting: 100% exact match between created packets and outcomes across all runs.
     - Attackers with $p=1$: 100.00% of received non-destination packets dropped.
     - Dropper drop rates track configured $p$ accurately (p=0.3: 29.2%, p=0.5: 51.1%, p=0.7: 69.7%, p=1.0: 100.0%).
     - Honest vehicles: exactly 0 drops in `rx_actions.csv`.
     - Honest forwarding rate (sender view): 18.6%–19.0% (< 1.0).
     - Hops ground truth isolation: `hops.csv` contains zero ground truth columns.
  6. **Regression Testing & Baseline Regeneration:**
     - Regenerated V0 baseline (`data/baseline_seed01.csv`, 58,498 rows).
     - Full test suite: **72 passed, 0 failed, 0 skipped** (including the two FCD tests).

---
- **Current Milestone:** Step 7 and Open Issue F7.4 investigation completed; project paused until after 16 November 2026.
- **Git Checkpoint:** Tagged `pause-after-step-7-f74b`.
- **Backup Created:** Mirror repository at `E:\VANET_Journal_backup` updated with latest logs, code, docs, and results.
- **Next Task:** Step 8 (Data packets, routing, packet dropping, overhearing) — strictly on hold until resumption after 16 November 2026.

