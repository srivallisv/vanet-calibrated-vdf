# Antigravity master prompt: VANET C1 + C2 project, from an empty folder

> **How to use this file**
> 1. Rename your folder `D:\VANET Journal` to **`D:\VANET_Journal`** (no space). OMNeT++ fails on paths with spaces.
> 2. Make a `docs\` folder inside `D:\VANET_Journal` and copy in two files: this prompt (`ANTIGRAVITY_PROMPT.md`) and `VANET_C1C2_Implementation_Guide.md`. Add the original `.docx` too if you like.
> 3. Open the folder in Antigravity, start a new agent conversation and paste only the short message below.
> 4. Fill in the three values in the **SETTINGS** block below before you start.

**Message to paste into Antigravity:**

```
Read docs/ANTIGRAVITY_PROMPT.md completely, then read docs/VANET_C1C2_Implementation_Guide.md completely.
Follow ANTIGRAVITY_PROMPT.md exactly. Stop at every GATE and wait for my reply.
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
| OMNeT++ | **6.0.3** (Windows x86_64 bundle with its MinGW/clang toolchain) | The Guide named 6.0.2, but the Veins download page lists 6.0.3 (not 6.0.2) as working with Veins 5.3.1. 6.0.3 is a bug-fix release of the same 6.0 series. Record this change in `docs/decisions.md`. | `tools\omnetpp-6.0.3\` |
| SUMO | **1.20.0** (Windows 64-bit zip, not the installer) | Named in Guide Step 0 | `tools\sumo-1.20.0\` |
| Veins | **5.3.1** (source from github.com/sommer/veins, tag `veins-5.3.1`) | Named in Guide Step 0 | `tools\veins-5.3.1\` |
| INET | **Not installed by default** | The project uses Veins' own IEEE 802.11p stack (Mac1609_4), so INET is not needed. Install it only if I approve, using the version that the Veins `subprojects/veins_inet` README names for Veins 5.3.1. | — |
| Python (project) | **3.11.9 (already installed)** | Supported by the pinned TensorFlow on Windows | venv in `.venv\` |
| Git | **Already installed** | Needed for version control (Step 0) | system |

**Compatibility rule.** These versions must work together. The proof is the integration test in 4.5, not a web page. If the Veins example fails because the TraCI API version of SUMO 1.20.0 is not accepted by Veins 5.3.1, or if Veins 5.3.1 does not build with OMNeT++ 6.0.3:
- do **not** patch Veins source code,
- find the closest SUMO (or OMNeT++ 6.0.x) version that works, test it,
- report it at the current GATE with the exact error, and wait for my approval before you keep the change. Record the final versions in `versions.txt`, because the paper must report what was really used.

### 4.2 Facts from the preflight (Phase 0 is done)

- Python 3.11.9 is already installed (user scope) and `git`, `tar` and `curl` are on PATH. **Do not install Python or Git.** Create the project venv `.venv` with the existing Python 3.11.9.
- Two stale variables exist in my environment: `SUMO_HOME=C:\VANET_Project\sumo-1.20.0` and `OMNETPP_ROOT=D:\VANET_Tools\omnetpp-6.0.2`. Both folders do not exist. Do not edit them. The env scripts must **override** `SUMO_HOME` and **clear** `OMNETPP_ROOT` before they source OMNeT++'s `setenv`. Add a check that prints the values actually in effect.
- RAM is 16 GB with about 5 GB free, and the CPU is a laptop i5-1335U (12 threads). Build with **`make -j4`**. If the build fails with an out-of-memory or "cc1plus killed" error, retry with `-j2` before reporting.
- Windows Defender is on. Builds will be slower. That is expected.

Phase 1 is split into three sub-phases. **Each one ends with a GATE. Do not start the next sub-phase before I write "continue".**

### 4.3 Phase 1A: Download and verify (no extraction, no building)

Download into `tools\_downloads\` only:

| File | Source |
|---|---|
| `omnetpp-6.0.3-windows-x86_64.zip` | github.com/omnetpp/omnetpp/releases (tag `omnetpp-6.0.3`); checksum from omnetpp.org if published |
| `sumo-win64-1.20.0.zip` | sumo.dlr.de/releases/1.20.0/ (or the eclipse-sumo GitHub release v1_20_0) |
| `veins-5.3.1.zip` (source of tag `veins-5.3.1`) | github.com/sommer/veins |

For each file:
1. Use `curl -L --fail -o <file> <url>` and resume (`-C -`) if a download is interrupted.
2. Compute the SHA-256 (`certutil -hashfile <file> SHA256` or `Get-FileHash`).
3. If the publisher gives a checksum (SUMO publishes `.sha256` files; the OMNeT++ GitHub release page may list checksums), compare them. If it does not, write "no published checksum" in the table. Never write a checksum you did not compute.
4. Test the archive without extracting: `tar -tf <file> | Select-Object -First 5` must list files.
5. Look up and quote the compatibility statements: the Veins 5.3.1 release notes and README (which OMNeT++ and SUMO versions it supports), and the TraCI API version that SUMO 1.20.0 reports. Quote the exact sentences with their URLs in `docs/compatibility.md`. If no source states compatibility, say so. The real proof comes in Phase 1C.

Write `docs/downloads.md`: file name, size, URL, computed SHA-256, published SHA-256 (or "none"), match yes/no, archive test pass/fail.

**GATE A1 (downloads).** Report `docs/downloads.md` and `docs/compatibility.md`, and any doubt about compatibility. Commit (`git commit -m "phase 1A downloads verified"`). The archives themselves are not committed (`tools/` is in `.gitignore`). Wait for my approval.

### 4.4 Phase 1B: Install and build (only after approval of 1A)

1. **Python venv.** `py -3.11 -m venv .venv`. Install into `.venv` and pin exact versions in `requirements.txt`: numpy, pandas, pyarrow, scipy, scikit-learn, tensorflow (a CPU version that supports Python 3.11 on Windows), matplotlib, pyyaml, pytest, tqdm. Run `pip check`.
2. **SUMO.** `tar -xf tools\_downloads\sumo-win64-1.20.0.zip -C tools\`. Rename the folder to `tools\sumo-1.20.0\` if needed.
3. **OMNeT++.**
   - `tar -xf` the zip into `tools\`.
   - Before building, set `WITH_OSG=no` and `WITH_OSGEARTH=no` in `configure.user`. Keep Qtenv on. Record this in `docs/decisions.md`.
   - OMNeT++ on Windows is built inside its bundled MSYS2 shell, which `mingwenv.cmd` normally opens as a new interactive window. Read `mingwenv.cmd` and the scripts it calls. Work out how to run the same environment **non-interactively** (for example the bundled `bash.exe` with the same `MSYSTEM`/`PATH` settings and `source setenv`). Put this in `tools\omnet_bash.cmd` so that you can run: `tools\omnet_bash.cmd "cd /d/VANET_Journal/tools/omnetpp-6.0.3 && ./configure && make -j4"`.
   - The first start of `mingwenv.cmd` unpacks the toolchain. If you cannot do that non-interactively, stop and ask me to double-click `mingwenv.cmd` once and tell you when it finishes. Do not work around it.
   - Run the build in the background, log to `logs\install\omnetpp_build.log`, and check the log at intervals. Record the build time.
4. **Veins.** Extract to `tools\veins-5.3.1\`. In the OMNeT++ shell: `./configure && make -j4`, logged to `logs\install\veins_build.log`. Check that the Veins library (DLL) was produced.
5. **Environment scripts.** Write `tools\env.ps1`, `tools\env.cmd` and `tools\env.sh` (see rule 4 and the preflight facts above), plus `tools\start_launchd.cmd`:
   `python tools\veins-5.3.1\bin\veins_launchd -vv -c <WORKSPACE>\tools\sumo-1.20.0\bin\sumo.exe`
   It listens on localhost port 9999. If Windows Firewall shows a dialog, tell me to click "Allow" (private networks only).
6. Write `versions.txt` (every tool and Python package with exact version, source URL and SHA-256; OS, CPU, cores, RAM) and `tools/README.md` (how to rebuild from `tools\_downloads\`).

**GATE A2 (installed).** Report: what was installed where, build times, warnings that matter (not every compiler warning), disk space used by `tools\`, the env variables in effect in a fresh terminal after sourcing `tools\env.ps1`. Commit. Wait for my approval.

### 4.5 Phase 1C: Compatibility and integration tests (only after approval of 1B)

Write `scripts\check_env.ps1`, which runs every test below from a **fresh** terminal (sourcing `tools\env.ps1` itself) and prints PASS or FAIL with the reason. Save the full output to `docs/env_check.md`.

**Each tool alone**
1. `sumo --version` reports 1.20.0. `netgenerate --version` works. `python %SUMO_HOME%\tools\randomTrips.py --help` works with the venv Python.
2. `opp_run -v` reports 6.0.3. The `samples\aloha` sample runs with Cmdenv (`-u Cmdenv`) and writes results.
3. The Veins library loads: `opp_run -l <veins lib> -n <veins src>` prints no load error.

**Tools working together (the real compatibility proof)**
4. Start `veins_launchd`, then run `tools\veins-5.3.1\examples\veins` with Cmdenv, headless, with its default configuration. PASS only if all of these hold, checked from the log and results:
   - the TraCI connection is opened and the SUMO and TraCI API versions are printed (record them),
   - no "unsupported TraCI API version" or similar error,
   - vehicles are inserted and their positions change over simulated time,
   - the run ends normally and `.sca`/`.vec` files are written.
   Save the log to `logs\install\veins_example.log`.
5. Repeat test 4 a second time to show it is repeatable (same seed gives the same scalar results).
6. Coordinate sanity (preparing defect X1): during the Veins example, take one vehicle at one time, read its SUMO position through TraCI and its OMNeT++ position, convert with Veins' own conversion, and confirm they agree within 1 m. A small temporary test module or the existing example's log output is fine. Do not modify Veins source files.

**Python and the Guide's code**
7. `import numpy, pandas, tensorflow, sklearn, yaml, pyarrow` works in `.venv`. TensorFlow prints its version and runs a small CPU computation. A tiny Keras model with the Guide's Step 12 architecture (input 7 × 29, two sigmoid outputs) reports exactly **40,930** trainable parameters, and with input 7 × 23 and one output exactly **39,745**.
8. Guide Appendix D Snippet 1 (benchmark) runs and reports a repeat spread below 10 percent. Save it to `docs/benchmark_<DEVICE_NAME>.txt`.
9. Guide Appendix D Snippet 2 prints slope 0.04, intercept 0, speed estimate 0.5, genuine-M score 0, Sybil-M score 0.95 and slowdown ratio 2.

**If something fails**, follow the compatibility rule in 4.1: do not patch Veins, find the closest working version, show me the exact error and the proposed change, and wait.

**GATE A3 (compatible and working together).** Report `docs/env_check.md` with every test PASS or FAIL, the TraCI and SUMO versions seen in the log, and the final versions in `versions.txt`. Commit and tag `toolchain-ok`. **Part II (the project itself) starts only after I approve this gate.**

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

**One step at a time (strict rule).**

You never run the whole project, and you never move on by yourself. Part II runs **one Guide step at a time, and only the step I name**:

1. I write, for example, "Execute Step 1". You execute **only that step**: its Processing, its Output, and its "Done when" tests.
2. When the step is finished (or blocked), you stop and report a **step gate**: what was built, the output files, every "Done when" check as PASS or FAIL with evidence, deviations from the Guide, and open questions.
3. You wait. You do not start, prepare or "pre-build" the next step, even if it looks small or obvious, until I write "Step N approved, execute Step N+1" (or name another step).
4. If I ask for changes to a step, you redo only that step and report its gate again.
5. Long simulation campaigns (Guide Step 14 run plan) are never started without my explicit instruction naming the campaign.

**What to show at each step gate (in addition to the "Done when" checks):**

| Guide step | Show me also |
|---|---|
| 0 | config.yaml checked against Appendix A; the 23 base columns of Section 5A in the data-dictionary generator; the no-hard-coded-parameters test |
| 1 | grid network, RSU coverage %, range test table (100/200/300/350 m), vehicle counts per N, the 1 m distance check; **the time of one run at N = 300** |
| 2 | device_classes.csv, benchmark output, class-share check |
| 3 | attackers.csv sample, attacker counts, scenario shares, k spread |
| 4 | Ta against T plot, Ta by device class, Sybil Ta ≈ κ × honest Ta, proof that no Ta = Te fallback exists |
| 5 | calibration error table (median \|err_v\| by class), share of profile_ok = 0 |
| 6 | the four-method scores under Mix-0 and Mix-2 |
| 7 | Layer-1 score ranges, T_ss range, the regression check |
| 8 | packet accounting (the four outcomes add up), p = 1 drop check |
| 9 | honest-run FR against LQ² plot and decision, BH score against n_j for p = 1 and p = 0.3, n_j histogram |
| 10 | data_dictionary.csv, manifest with SHA-256, 20 rows traced to log lines (start with a pilot: one seed, N = 150) |
| 11 | leakage_report.md, array shapes n × 7 × 29, zero group overlap; an estimate of the full campaign time and a proposal for parallel runs |
| 12 | parameter count 40,930, thresholds from validation only, FPR by device class |
| 13 | no-attack PDR near 1, R1 falls with ρ·p, R4 learning curve |
| 14 | the experiment tables, one experiment at a time, as I name them |
| 15 | statistics, tables and figures (300 dpi) |
| 16 | the one-command rebuild and the test suite passing on a fresh clone |

**At every gate,** report results as they are, including components that do not help (defect X6). Never pick the best seed or tune anything on the test seeds 8 to 10.

---

## 6. What you must not do

- Do not modify anything outside WORKSPACE.
- Do not install system-wide, use admin rights, or change system environment variables, Defender or firewall settings.
- Do not invent data, columns, results or tool versions. Do not report a test as passed without running it.
- Do not change a Guide formula, parameter or threshold without writing the reason in `docs/decisions.md` and getting my approval at the next gate.
- Do not continue past a GATE without my "continue".
- In Part II, do not execute any step I have not named, and never run several steps in one go.
