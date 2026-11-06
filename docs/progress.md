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


## Step 1: Build the Simulation Environment
- **Status:** COMPLETED (Step 1 Gate reported)
- **Date:** 2026-11-06
- **Processing & Implementation:**
  1. **Road Network (`sim/grid.net.xml`):**
     - Generated via `netgenerate --grid --grid.number=6 --grid.length=250 --default.speed=13.9 --tls.guess -o sim/grid.net.xml`.
     - 6 × 6 junction grid (1.25 km × 1.25 km area) with 13.9 m/s speed limit and traffic light junctions.
     - Total road centerline length: 15,000 m (lane-geometry length: 28,336 m).
  2. **Traffic Generation & Density Calibration (`src/traffic_generator.py`):**
     - Trip generator uses `randomTrips.py` with calibrated insertion periods to maintain steady-state vehicle counts in $[60, 600]$ s.
     - Calibrated periods and steady-state counts for Seed 1:
       - $N = 50$: $p = 2.250$ s $\rightarrow$ mean count = 50.0 (error = 0.02% < 5%) -> **PASS**
       - $N = 100$: $p = 1.160$ s $\rightarrow$ mean count = 99.7 (error = 0.31% < 5%) -> **PASS**
       - $N = 150$: $p = 0.832$ s $\rightarrow$ mean count = 147.8 (error = 1.45% < 5%) -> **PASS**
       - $N = 200$: $p = 0.6687$ s $\rightarrow$ mean count = 197.2 (error = 1.42% < 5%) -> **PASS**
       - $N = 250$: $p = 0.5769$ s $\rightarrow$ mean count = 243.8 (error = 2.50% < 5%) -> **PASS**
       - $N = 300$: $p = 0.5190$ s $\rightarrow$ mean count = 304.2 (error = 1.39% < 5%) -> **PASS**
     - All vehicle counts within 2.50% of target $N$ (threshold is 5%).
  3. **RSU Placement & Coverage (`src/rsu_coverage.py`):**
     - Three RSUs configured with IDs 0, 1, 2 at arterial intersections in SUMO coordinates:
       - RSU 0: (500.0, 250.0)
       - RSU 1: (250.0, 1000.0)
       - RSU 2: (1000.0, 750.0)
     - Coverage evaluated over all lane geometries: 14,009 m covered out of 28,336 m = **49.44%**.
     - Documented in `docs/decisions.md` (Decision D1.1): with $R = 300$ m, 3 RSUs have an absolute geometric upper bound of 50.5% road coverage on a 1250 m × 1250 m grid. 49.44% is the geometric optimum covering all four quadrants.
  4. **Fog Node & 2 ms Wired Link:**
     - `sim/FogNode.cc` connected to all three RSUs via `WiredLink { delay = 2ms; datarate = 100Mbps; }`.
     - Logs strictly: `beacons.csv` (16 columns), `true_positions.csv` (6 columns), and `link_quality.csv` (5 columns).
     - No puzzle logs (reserved for Step 4) and no data-packet logs (reserved for Step 8).
  5. **Radio Range Profile (`scripts/run_range_test.py`):**
     - IEEE 802.11p at 5.89 GHz, 20 mW (+13 dBm), `maxInterfDist = 300m`, noise floor -98 dBm.
     - Range test reception ratios:
       - 100 m: Prx = -74.83 dBm, SNR = +23.17 dB, Reception Ratio = **1.00 (100%)**
       - 200 m: Prx = -80.85 dBm, SNR = +17.15 dB, Reception Ratio = **1.00 (100%)**
       - 300 m: Prx = -84.38 dBm, SNR = +13.62 dB, Reception Ratio = **1.00 (100%)**
       - 350 m: Prx < -110 dBm, SNR < 0 dB, Reception Ratio = **0.00 (0%)**
     - Clear drop from 1.00 to 0.00 between 300 m and 350 m verified.
  6. **Defect X1 Fix & Coordinate Sanity Check (`scripts/verify_coord_check_fcd.py`):**
     - RSUs placed in OMNeT++ using explicit `traci2omnet` coordinates (RSU 0: (525, 1025), RSU 1: (275, 275), RSU 2: (1025, 525)).
     - Vehicles emit 1 Hz beacons synchronized with TraCI position updates in `VehicleBeaconApp::handlePositionUpdate`.
     - Logged SUMO-frame positions and `dist_to_rsu` compared directly against SUMO's native `fcd-output.xml`.
     - Tested on full 600 s $N = 300$ run across **11,986 records**:
       - Max position difference: **0.0071 m** (threshold < 1.0 m) -> **PASS**
       - Max distance to RSU difference: **0.0062 m** (threshold < 1.0 m) -> **PASS**
  7. **Full Simulation Run Timing ($N = 300$):**
     - Simulation time: 600 s (plus 60 s warm-up).
     - Vehicles: $N = 300$ (304 active vehicles steady state).
     - Wall-clock execution time: **90.26 seconds** (6.6× faster than real-time).
- **Test Suite Results (`tests/test_step01_simulation.py`):**
  - `test_vehicle_count_within_5_percent`: PASS
  - `test_rsu_coverage_and_ids`: PASS
  - `test_radio_range_drop`: PASS
  - `test_sumo_frame_distance_check`: PASS
  - Overall pytest: **31 passed, 1 skipped** in 11.18 s.
