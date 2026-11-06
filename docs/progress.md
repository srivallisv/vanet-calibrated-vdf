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
