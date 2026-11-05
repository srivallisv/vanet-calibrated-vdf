# Phase 0 Preflight Report

**Date & Time:** 2026-11-05
**Device Name:** my-laptop
**Workspace:** D:\VANET journal

---

## 1. System Specifications & Preflight Requirements

| Requirement | Target / Threshold | Measured Value | Status |
|---|---|---|---|
| **OS Version** | Windows 10 1803+ (for native tar/curl) | Windows 11 Home Single Language (Build 26300.9818, DisplayVersion 26H2) | **PASS** |
| **CPU Model** | Multi-core x86_64 | 13th Gen Intel(R) Core(TM) i5-1335U | **PASS** |
| **CPU Cores** | >= 4 logical cores recommended | 10 Physical Cores (2P + 8E), 12 Logical Processors | **PASS** |
| **System RAM** | >= 8 GB RAM | 15.65 GB Total (~16 GB) / 4.85 GB Available | **PASS** |
| **Workspace Drive** | NTFS Filesystem | Drive D: (NTFS) | **PASS** |
| **Free Disk Space** | >= 30 GB free on Drive D: | 291.18 GB Free (out of 326.08 GB total) | **PASS** |
| **Long Paths** | `LongPathsEnabled = 1` | `HKLM\...\LongPathsEnabled = 1` | **PASS** |
| **Path Space Check** | No spaces or non-ASCII characters | `D:\VANET journal` (contains a space) | **ACTION REQUIRED** |

---

## 2. Tools on PATH & Environment Variables

| Component | Status | Details / Path |
|---|---|---|
| `python` | **FOUND** | Python 3.11.9 (`C:\Users\SRIVALLI\AppData\Local\Programs\Python\Python311\python.exe`) |
| `py` | **FOUND** | Python Launcher (`C:\Users\SRIVALLI\AppData\Local\Programs\Python\Launcher\py.exe`) |
| `git` | **FOUND** | Git 64-bit (`C:\Program Files\Git\cmd\git.exe`) |
| `tar` | **FOUND** | Native Windows tar (`C:\WINDOWS\system32\tar.exe`) |
| `curl` | **FOUND** | Native Windows curl (`C:\WINDOWS\system32\curl.exe`) |
| `sumo` | **NOT FOUND** | Will be installed into `tools\sumo-1.20.0\` in Phase 1 |
| `netgenerate` | **NOT FOUND** | Will be provided by SUMO 1.20.0 |
| `opp_run` | **NOT FOUND** | Will be installed into `tools\omnetpp-6.0.2\` in Phase 1 |
| `veins` | **NOT FOUND** | Will be installed into `tools\veins-5.3.1\` in Phase 1 |
| `SUMO_HOME` | Stale variable | Set to non-existent `C:\VANET_Project\sumo-1.20.0` (will be overridden by `tools\env.*`) |
| `OMNETPP_ROOT` | Stale variable | Set to non-existent `D:\VANET_Tools\omnetpp-6.0.2` (will be overridden by `tools\env.*`) |
| `VEINS_ROOT` | Not set | Will be set by `tools\env.*` to `tools\veins-5.3.1` |

---

## 3. Windows Defender Status

- **Status:** **Active / Enabled** (`IsServiceRunning = 1`, `DisableAntiVirus = 0`).
- **Impact:** Real-time protection scans newly created C++ object files and headers, which significantly slows down OMNeT++ and Veins compilation.
- **Recommendation:** User may consider adding a folder exclusion for `D:\VANET_Journal` in Windows Defender settings to accelerate builds. (Per rule 1, the agent will not modify Defender settings).

---

## 4. Identified Blockers & User Actions Before Phase 1

1. **Rename Workspace Folder (MANDATORY):**
   The folder is currently named `D:\VANET journal`. OMNeT++'s build system and MSYS2 tools break on paths containing spaces.
   - Please close any applications accessing `D:\VANET journal`, rename the folder to **`D:\VANET_Journal`** (with an underscore), and reopen the workspace in Antigravity.
2. **Missing Implementation Guide (MANDATORY):**
   The specification document `docs/VANET_C1C2_Implementation_Guide.md` (and/or original `.docx`) must be placed in the `docs\` folder inside the workspace before Phase 1 / Part II can proceed.

