# Antigravity master prompt: VANET C1 + C2 project, from an empty folder

> **How to use this file**
> 1. Rename your folder `D:\VANET Journal` to **`D:\VANET_Journal`** (no space). OMNeT++ fails on paths with spaces.
> 2. Make a `docs\` folder inside `D:\VANET_Journal` and copy in two files: this prompt (`ANTIGRAVITY_PROMPT.md`) and `VANET_C1C2_Implementation_Guide.md`. Add the original `.docx` too if you like.
> 3. Open the folder in Antigravity, start a new agent conversation and paste only the short message below.
> 4. Fill in the three values in the **SETTINGS** block below before you start.

**Message to paste into Antigravity:**

```
Read docs/ANTIGRAVITY_PROMPT.md completely, then read docs/VANET_C1C2_Implementation_Guide.md completely.
Follow ANTIGRAVITY_PROMPT.md exactly. Start with Phase 0. Stop at every GATE and wait for my reply.
```

---

## SETTINGS (filled in by the user)

```
WORKSPACE      = D:\VANET_Journal              # this folder; must not contain spaces
DEVICE_NAME    = my-laptop                    # name of this machine for the benchmark table
```

---

## 1. Your role and the goal

You are implementing a research project end to end on this Windows machine. The full specification is `docs/VANET_C1C2_Implementation_Guide.md` (the "Guide"). It defines Steps 0 to 16, equations E1 to E45, parameters (Appendix A), worked examples (Appendix C) and tested code (Appendix D).

The work has two parts:

- **Part I (Phases 0 and 1):** install every required tool, at a compatible version, **inside this workspace**, and prove the tools work together.
- **Part II (Phases 2 to 8):** implement Guide Steps 0 to 16 in order.

The Guide is the source of truth. If this prompt and the Guide disagree about the research, the Guide wins. If the Guide is ambiguous, write the question in `docs/decisions.md` and ask me at the next GATE. Do not guess silently.

---

## 2. Rules that apply to every phase

**Installation rules**

1. Install everything into `WORKSPACE\tools\`. Do not install into `C:\Program Files` or change the system PATH or system environment variables. Do not run anything that needs administrator rights. If something truly needs admin rights, stop and tell me what to run.
2. Download only from official sources: github.com/omnetpp, omnetpp.org, sumo.dlr.de or github.com/eclipse-sumo, github.com/sommer/veins, python.org, pypi.org, git-scm.com. Check the SHA-256 or signature when the publisher provides one, and record it.
3. Save every downloaded archive in `tools\_downloads\` so that the install can be repeated offline.
4. Create environment scripts that set the variables **for the current session only**:
   - `tools\env.ps1` (PowerShell), `tools\env.cmd` (cmd), and `tools\env.sh` (for the OMNeT++ MSYS2/MinGW bash).
   - They set `SUMO_HOME`, add the SUMO `bin`, the OMNeT++ `bin` and the project venv to PATH, and set `VEINS_ROOT`.
   - Every later command must source one of these scripts first.
5. Add `tools/`, `.venv/`, `logs/`, `data/` and `models/` to `.gitignore`. Keep `tools/README.md` and the env scripts under version control.

**Long commands**

6. Builds (OMNeT++, Veins, the project) and simulation campaigns take a long time. Run them in the background with output redirected to `logs\install\<name>.log` or `logs\runs\<run_id>.log`. Check the log at intervals instead of waiting on a terminal that may time out. Report the elapsed time.

**Research rules (from the Guide)**

7. **Nothing is fabricated.** Every dataset row must come from a SUMO + Veins + OMNeT++ run in which vehicles really move. Never generate rows with random numbers, copy rows, or fill gaps with invented values. If a run fails, report it. Do not patch the output.
8. **One config file.** Every parameter of Guide Appendix A lives in `config.yaml`. Code reads from it. No Appendix A number may be hard-coded. Add a test that searches the code for hard-coded copies.
9. **Ground truth stays separate.** True labels, true device class, true speed factor, attacker type and the intentional-drop flag go into ground-truth columns or files only. They must never become a model input, a gating decision, a threshold input or a router state.
10. **Time order.** Thresholds, buffers, history counts and forwarding reports are computed in time order from past values only. Respect the 1 s reporting delay of Step 9.
11. **Split by seed and group by physical vehicle** (Guide Step 11, defect X4).
12. **Tests.** For each Step, write one test in `tests/` per "Done when" line. Use the worked examples of Guide Appendix C and the expected outputs of Appendix D as unit tests. A step is finished only when its tests pass.
13. **Deep-learning library.** Use TensorFlow/Keras for the CNN-LSTM. The Guide's parameter count (40,930 trainable; 39,745 for the base model) follows the Keras convention (one bias vector per LSTM gate, batch-norm moving statistics not trainable). PyTorch would give a different number.
14. **Seeds.** Fix the simulation seed, NumPy, TensorFlow and `PYTHONHASHSEED` from `config.yaml`.
15. **There is no base project. Everything is built from scratch.** Wherever the Guide says "keep the existing code", "the base dataset" or "the base pipeline", use Section 5A of this prompt instead. The "base system" in this project is the **V0 configuration** that you implement here (FIX VDF method, 23 inputs, one output, router R3). It is a reimplementation of the conference paper's method, not the original code.
16. **Documentation.** Keep `docs/progress.md` (what was done, when, and the result of each test), `docs/decisions.md` (every choice the Guide left open) and `docs/defects.md` (X1 to X6 and anything new you find).

**Communication**

17. At each GATE, produce a short report: what was done, the test results (pass or fail), any deviation from the Guide and why, open questions, and the next phase. Then **stop and wait** for me to write "continue".
18. If a step fails twice in the same way, stop and explain. Do not try a third workaround without asking me. Never weaken a test so that it passes.

---

## 3. Phase 0: Preflight check (install nothing yet)

Collect and write to `docs/preflight.md`:

- Windows version and build, CPU model, physical and logical cores, RAM, free disk space on the workspace drive.
- Whether `WORKSPACE` contains spaces or non-ASCII characters. This is not allowed, because OMNeT++ fails on such paths. If the folder is still named `D:\VANET Journal`, stop and ask me to rename it to `D:\VANET_Journal`. Do not rename it yourself.
- Whether drive D: is NTFS (needed for the build) and how much space is free on it.
- Path length: whether long paths are enabled (`HKLM\SYSTEM\CurrentControlSet\Control\FileSystem\LongPathsEnabled`). Read only; do not change it.
- What is already installed and on PATH: `python`/`py` (all versions), `git`, `tar`, `curl`, any existing OMNeT++, SUMO or Veins, and any existing `SUMO_HOME`.
- Whether Windows Defender real-time protection is on. It slows the OMNeT++ build a lot. Do not change it. Tell me so that I can decide whether to add a folder exclusion.

Requirements to check: at least 30 GB free (the OMNeT++ build needs about 6 to 8 GB; the campaigns need much more), at least 8 GB RAM, and Windows 10 1803 or later (for the built-in `tar` and `curl`).

**GATE 0.** Report the preflight. Wait.

---

## 4. Phase 1: Install the toolchain into `tools\`

### 4.1 Target versions

| Tool | Version | Why this version | Location |
|---|---|---|---|
| OMNeT++ | **6.0.2** (Windows x86_64 bundle with its MinGW/clang toolchain) | Named in Guide Step 0 | `tools\omnetpp-6.0.2\` |
| SUMO | **1.20.0** (Windows 64-bit zip, not the installer) | Named in Guide Step 0 | `tools\sumo-1.20.0\` |
| Veins | **5.3.1** (source from github.com/sommer/veins, tag `veins-5.3.1`) | Named in Guide Step 0 | `tools\veins-5.3.1\` |
| INET | **Not installed by default** | The project uses Veins' own IEEE 802.11p stack (Mac1609_4), so INET is not needed. Install it only if I approve, using the version that the Veins `subprojects/veins_inet` README names for Veins 5.3.1. | — |
| Python (project) | **3.11.x** | Supported by the pinned TensorFlow on Windows | `tools\python311\` (only if no 3.11 exists) and the venv in `.venv\` |
| Git | Existing install, otherwise **MinGit** (portable zip) | Needed for version control (Step 0) | `tools\mingit\` |

**Compatibility rule.** These versions must work together. The proof is the smoke test in 4.4, not a web page. If the Veins example fails because the TraCI API version of SUMO 1.20.0 is not accepted by Veins 5.3.1, or if Veins 5.3.1 does not build with OMNeT++ 6.0.2:
- do **not** patch Veins source code,
- find the closest SUMO (or OMNeT++ 6.0.x) version that works, test it,
- report it at GATE A with the exact error, and wait for my approval before you keep the change. Record the final versions in `versions.txt`, because the paper must report what was really used.

### 4.2 Install steps

1. **Git.** If `git` is missing, download MinGit (64-bit zip) into `tools\mingit\` and add it to the env scripts. Then `git init` the workspace and make a first commit with `docs/` and `.gitignore`.

2. **Python 3.11.** If no Python 3.11 is installed, download the official python.org 64-bit installer and install it for the current user only, into the workspace, without changing PATH:
   `python-3.11.x-amd64.exe /quiet InstallAllUsers=0 TargetDir=<WORKSPACE>\tools\python311 PrependPath=0 Include_launcher=0 Include_test=0`
   Then create `.venv` with it. Install the packages into `.venv` and pin them in `requirements.txt` (exact versions): numpy, pandas, pyarrow, scipy, scikit-learn, tensorflow (a CPU version that supports Python 3.11 on Windows), matplotlib, pyyaml, pytest, tqdm. Run `pip check`.

3. **SUMO 1.20.0.** Download `sumo-win64-1.20.0.zip` from the official SUMO release site and extract it to `tools\sumo-1.20.0\`. Set `SUMO_HOME` in the env scripts only. Check: `sumo --version`, `netgenerate --version`, and `python %SUMO_HOME%\tools\randomTrips.py --help` with the venv Python.

4. **OMNeT++ 6.0.2.**
   - Download `omnetpp-6.0.2-windows-x86_64.zip` from the official OMNeT++ GitHub releases. Extract it with `tar -xf` into `tools\` (faster than Expand-Archive).
   - Before you build, edit `configure.user` to set `WITH_OSG=no` and `WITH_OSGEARTH=no`. Keep Qtenv on. Record the change in `docs/decisions.md`.
   - OMNeT++ on Windows is built inside its bundled MSYS2 shell, which `mingwenv.cmd` normally opens as a new interactive window. Read `mingwenv.cmd` and the scripts it calls. Work out how to run the same environment **non-interactively** (for example the bundled `bash.exe` with the same `MSYSTEM`/`PATH` settings and `source setenv`). Put this in `tools\omnet_bash.cmd` so that you can run: `tools\omnet_bash.cmd "cd /d/VANET_Journal/tools/omnetpp-6.0.2 && ./configure && make -j<cores>"`.
   - The first start of `mingwenv.cmd` unpacks the toolchain. If you cannot do that non-interactively, stop and ask me to double-click `mingwenv.cmd` once and tell you when it finishes. Do not work around it.
   - Run the build in the background with a log. Check: `opp_run -v` and running the `samples/aloha` sample with Cmdenv.

5. **Veins 5.3.1.** Download the `veins-5.3.1` tag archive from github.com/sommer/veins into `tools\veins-5.3.1\`. In the OMNeT++ shell run `./configure && make -j<cores>`. Check that `src\libveins` (DLL) was produced.

6. **veins_launchd.** It starts SUMO for each OMNeT++ run. Start it with the venv Python:
   `python tools\veins-5.3.1\bin\veins_launchd -vv -c <WORKSPACE>\tools\sumo-1.20.0\bin\sumo.exe`
   Create `tools\start_launchd.cmd` for this. It listens on localhost port 9999, so Windows Firewall may show a dialog. Tell me to click "Allow" (private networks only) if that happens.

### 4.3 Write these files

- `versions.txt`: every tool and Python package with its exact version, the source URL, the SHA-256 of the archive, the OS and build, CPU, cores and RAM (Guide Step 0.3).
- `tools/README.md`: how to rebuild the toolchain from `tools\_downloads\` from scratch, step by step.
- `scripts/check_env.ps1`: one command that runs every check of 4.4 and prints PASS or FAIL for each.

### 4.4 Smoke tests (all must pass)

1. `sumo --version` shows 1.20.0 (or the approved fallback).
2. `opp_run -v` shows 6.0.2. The `aloha` sample runs in Cmdenv.
3. **The Veins example works end to end:** start `veins_launchd`, then run `tools\veins-5.3.1\examples\veins` with Cmdenv, headless, for its default scenario. It must connect to SUMO through TraCI, vehicles must move, and `.sca`/`.vec` results must appear. Save the console log to `logs\install\veins_example.log`.
4. Python: `import numpy, pandas, tensorflow, sklearn, yaml, pyarrow` works in `.venv`. TensorFlow prints its version and runs a small CPU computation.
5. Guide Appendix D Snippet 1 (benchmark) runs and prints a time per squaring with a repeat spread below 10 percent. Save the output to `docs/benchmark_<DEVICE_NAME>.txt`.
6. Guide Appendix D Snippet 2 prints slope 0.04, intercept 0, speed estimate 0.5, genuine-M score 0, Sybil-M score 0.95 and slowdown ratio 2.

**GATE A.** Report the versions actually installed, any compatibility fallback, the smoke-test results, the time the OMNeT++ build took, and the disk space used. Commit (`git commit -m "toolchain installed"`). Wait.

---

## 5A. From-scratch mode: what replaces the base project

### 5A.1 Changes to Guide Step 0

- Skip Step 0.1 (copying the backup zip). There is no backup.
- Step 0.2: `git init`, commit the toolchain and docs, and tag **`v0-scratch`**. Do not tag `v0-base`.
- Step 0.7 and its "Done when" (reproduce `baseline_seed01.csv`) do not apply. The regression role moves to the **V0 configuration**: once Steps 1 to 7 work, run V0 (FIX, Mix-0) on seed 1, save the output as `baseline_seed01.csv`, and add a test that later code changes reproduce it within floating-point tolerance.
- Step 7 "Done when" (FIX with Mix-0 matches the base pipeline) becomes: FIX with Mix-0 reproduces `baseline_seed01.csv`, **and** with Mix-0 the FIX and CAL outputs are almost the same (no harm from C1).
- Defects X1 to X6 are not bugs to fix but **rules to build in from the start**. Write each one in `docs/defects.md` with the test that enforces it: X1 SUMO-frame distance test, X2 no Ta = Te fallback test, X3 only E15 for the VDF score, X4 split by seed and group by phys_id, X5 one definition of every baseline, X6 report every ablation result.
- Write in `docs/decisions.md`: "No conference-paper code was available. V0 is a reimplementation from the paper's description, so absolute numbers may differ from the conference paper."

### 5A.2 The 13 base raw features

One value per (run, identity, beacon time t). They use **only what the fog node can observe**: the claimed contents of beacons and what receivers measure. Never true positions, true speeds or labels. Distances are in the SUMO frame.

| # | Column | Meaning and how to compute it | Unit |
|---|---|---|---|
| 1 | `claimed_x` | x of the claimed position in the beacon | m |
| 2 | `claimed_y` | y of the claimed position in the beacon | m |
| 3 | `claimed_speed` | Speed claimed in the beacon | m/s |
| 4 | `claimed_accel` | (claimed_speed(t) − claimed_speed(previous beacon)) / Δt | m/s² |
| 5 | `claimed_heading` | Heading claimed in the beacon | degrees, 0 to 360 |
| 6 | `dist_to_rsu` | Distance from the claimed position to the nearest RSU (ids 0, 1, 2) | m |
| 7 | `rssi_dbm` | Received signal strength of this beacon at the RSU that received it best (from the Veins PHY) | dBm |
| 8 | `beacon_interval` | Time since this identity's previous beacon was received | s |
| 9 | `pos_jump` | Distance between this and the previous claimed position | m |
| 10 | `heading_change` | Absolute change of the claimed heading since the previous beacon, wrapped to 0 to 180 | degrees |
| 11 | `neighbor_count` | Number of distinct identities whose beacons this identity's RSU area received in the last 1 s within 300 m of its claimed position | count |
| 12 | `rsu_density` | Identities heard in this RSU area in the last 1 s, divided by N_max = 300 (this is D_n of E3) | 0 to 1 |
| 13 | `mean_area_speed` | Mean claimed speed in the RSU area in the last 1 s, divided by v_max = 13.9 m/s (this is S_n of E3) | 0 to 1 |

The serving RSU id (0, 1 or 2) is logged as `rsu_id`, a meta column, not a model input. For the first beacon of an identity, the features that need a previous beacon (4, 8, 9, 10) are marked with `warmup_flag = 1` and excluded from windows.

### 5A.3 The 10 base Layer-1 columns

| # | Column | Source |
|---|---|---|
| 1 | `vdf_score` | E15 under the active method (`vdf_method` in config) |
| 2 | `spatial_score` | E18 |
| 3 | `temporal_score` | E19 |
| 4 | `history_score` | E20 (from pipeline flags only) |
| 5 | `w_vdf` | E22 weight of the VDF category at time t |
| 6 | `w_spatial` | E22 weight of the spatial category |
| 7 | `w_temporal` | E22 weight of the temporal category |
| 8 | `w_history` | E22 weight of the history category |
| 9 | `ss` | E23 suspicion score |
| 10 | `ss_margin` | ss − T_ss (E24), using T_ss computed from past values only |

`t_ss` and `flag_ss` remain analysis columns (Guide Step 10 table), not model inputs. Together with the 6 new inputs of Guide Step 10, F = 13 + 10 + 6 = 29. The base model V0 uses only these 23 columns.

Put both tables into the data-dictionary generator of Step 10 so that `data_dictionary.csv` lists them with group, meaning, formula, role, unit and range.

**These 23 definitions are fixed for this project.** If you think one is wrong or impossible in Veins 5.3.1, explain it at the next GATE. Do not change it on your own.

---

## 5. Part II: implement the Guide

Follow Guide Part 2 step by step. For each step: read its Input, Processing, Output, Done when and Common mistakes sections. Write the code. Write the tests. Run them. Record the results in `docs/progress.md`.

**Code layout:** Guide Step 16. The OMNeT++ project (the network `.ned` files, the C++ application modules and `omnetpp.ini`) goes in `sim/` and references Veins as a project dependency. The Python code goes in `src/`, one module per step.

**Simulation design (Steps 1, 3, 4, 5, 8). Implement it in the Veins application layer (C++):**

- A vehicle application that sends one beacon per second per identity. A Sybil vehicle sends its k identities from **one** Veins node (one radio), with the position offset, speed noise and beacon delay of Guide Step 3.4.
- The VDF solver model E4 to E6 in the vehicle (the answer is scheduled after the modelled compute time C_i). The fog node measures Ta = C + R (E7) from send and receive times. The old fallback Ta = Te must not exist anywhere (defect X2).
- An RSU application for ids 0, 1 and 2, and a fog-node module connected to the three RSUs by a wired link with a 2 ms delay. Use the logged positions in the SUMO frame to choose RSU positions that cover at least 90 percent of the road length.
- Calibration puzzles at registration and every 300 s (Step 5). They are solved alone and one at a time, under the long-term certificate.
- Data packets, greedy geographic forwarding, black-hole and gray-hole dropping and passive overhearing (Step 8). Drop data packets only.
- **Coordinates (defect X1):** every logged position and distance must be in the SUMO frame. Convert OMNeT++ coordinates with Veins' own conversion (`TraCIConnection::omnet2traci` or the equivalent in Veins 5.3.1). Add the hand check of Guide Step 1.7 as a test (within 1 m).
- Logging: write the raw CSV logs of Steps 1, 4, 5 and 8 directly from the modules (beacons, vdf_events, calibration, hops, link quality, true positions). Detection, trust, blacklisting and routing run **offline in Python**, not in the simulation (decision D2).
- One run is driven by `scripts/run_one.py --seed --N --rho --mix --scenario --p`. It writes the SUMO routes, the ini section and the run id of Step 16, and checks the vehicle-count rule (within 5 percent of N).

**Phases and gates:**

| Phase | Guide steps | GATE: show me |
|---|---|---|
| 2 | Step 0 in from-scratch mode (Section 5A): repository, `versions.txt`, `config.yaml`, seeds, `defects.md` | **GATE B:** config.yaml complete and checked against Appendix A; the 23 base columns of Section 5A written into the data-dictionary generator; the no-hard-coded-parameters test passing. |
| 3 | Steps 1, 2, 3 | **GATE C:** grid network, RSU coverage %, range test table (100/200/300/350 m), vehicle counts per N, the 1 m distance check, device_classes.csv, attackers.csv sample. **Time one run at N = 300** and report it. |
| 4 | Steps 4, 5, 6, 7 (C1 and Layer 1) | **GATE D:** Ta against T plot, Ta by class, the calibration error table (median \|err_v\| by class), the four-method scores under Mix-0 and Mix-2, Layer-1 score ranges, the regression check of Step 7. |
| 5 | Steps 8, 9 (C2) | **GATE E:** packet accounting (the four outcomes add up), honest-run FR against LQ² plot and decision, BH score against n_j for p = 1 and p = 0.3, n_j histogram. |
| 6 | Pilot, then Steps 10 and 11 | **GATE F:** a pilot on one seed and N = 150. data_dictionary.csv, manifest with SHA-256, 20 rows traced to log lines, leakage_report.md, array shapes n × 7 × 29. **Estimate the total campaign time** from the measured run time and the core count, and propose how many runs to execute in parallel. Do not launch the full campaigns before I approve. |
| 7 | Campaigns A to G, then Steps 12 and 13 | **GATE G:** parameter count 40,930, thresholds from validation only, FPR by device class; routing environment checks (no-attack PDR near 1, R1 falls with ρ·p, R4 learning curve). |
| 8 | Steps 14, 15, 16 | **GATE H:** all result tables E1 to E6 (mean ± SD and 95% CI over seeds, Wilcoxon + Holm), figures at 300 dpi, the one-command rebuild, and the test suite passing on a fresh clone. |

**At every gate,** report results as they are, including components that do not help (defect X6). Never pick the best seed or tune anything on the test seeds 8 to 10.

---

## 6. What you must not do

- Do not modify anything outside WORKSPACE.
- Do not install system-wide, use admin rights, or change system environment variables, Defender or firewall settings.
- Do not invent data, columns, results or tool versions. Do not report a test as passed without running it.
- Do not change a Guide formula, parameter or threshold without writing the reason in `docs/decisions.md` and getting my approval at the next gate.
- Do not continue past a GATE without my "continue".

