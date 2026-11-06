# Project Progress Log

## Phase 0: Preflight Check
- **Status:** COMPLETED (Gate 0 reported)
- **Date:** 2026-11-05
- **Hardware/OS:** Windows 11 Build 26300, Core i5-1335U (10c/12t), 16 GB RAM, Drive D: NTFS (290 GB free).
- **Checks:** Python 3.11.9, Git, Tar, Curl verified present. Long paths enabled. Windows Defender active.
- **Findings:** Folder originally named `D:\VANET journal` (space detected). Successfully renamed to `D:\VANET_Journal` (no space).

## Phase 1A: Toolchain Download and Verification
- **Status:** COMPLETED (Gate A1 re-reported with OMNeT++ 6.0.3)
- **Date:** 2026-11-06
- **Workspace Path:** `D:\VANET_Journal` (Verified space-free; git repository intact).
- **Files Acquired & Verified in `tools\_downloads\`:**
  - `omnetpp-6.0.3-windows-x86_64.zip` (887,262,955 bytes, SHA-256: `4e770434708603b914adab742a9c02d6423edd2bfba7070cecfa541b7e2c7936`)
    - Published SHA-256: no published checksum
    - Published MD5: `67027c1cc8f5938386ec4c78de01a8f7` (EXACT MATCH)
    - Integrity Test: PASS (18,248 files verified uncorrupted via `zipfile.testzip()`)
    - Status: Active (downloaded, not yet installed)
  - `sumo-win64-1.20.0.zip` (122,830,549 bytes, SHA-256: `ADB43702A011050C62794EA4F4520BA02134EBF328357B938513F32592882621`)
    - Published SHA-256: `ADB43702A011050C62794EA4F4520BA02134EBF328357B938513F32592882621` (EXACT MATCH)
    - Integrity Test: PASS (3,700 files verified uncorrupted via `zipfile.testzip()`)
    - Status: Active (downloaded, not yet installed)
  - `veins-5.3.1.zip` (2,286,258 bytes, SHA-256: `96C2C7CEC948F882498CDC5CAFD579CD861E19C1CD1531A2C354674716527E88`)
    - Published SHA-256: no published checksum
    - Integrity Test: PASS (591 files verified uncorrupted via `zipfile.testzip()`)
    - Status: Active (downloaded, not yet installed)
  - `omnetpp-6.0.2-windows-x86_64.zip` (885,140,187 bytes, SHA-256: `0F277D39201F09742D1DFB8BE28E2D7B27E1A5799A5D8EDE094E75C97AB03DE5`)
    - Status: not used (superseded by OMNeT++ 6.0.3 per Decision D0.5)
- **Decisions Recorded:**
  - `D0.5`: OMNeT++ changed from 6.0.2 to 6.0.3 because Veins 5.3.1 download page lists 6.0.3, not 6.0.2, as working.
- **Documentation Written & Updated:**
  - `docs/compatibility.md`: Fixed exact quotation from Veins download page: "OMNeT++ 6.0.3, 6.1.0, 5.7.1 and older 5.x versions" and "SUMO 1.8.0 to 1.22.0". Does not list 6.3.0 or 6.0.2.
  - `docs/downloads.md`: Complete archive manifest with 6.0.3 active, 6.0.2 marked "not used".
  - `versions.txt`: Toolchain marked "downloaded, not yet installed", Decision D0.5 recorded.
- **Current State:** All target archives downloaded, verified, and unextracted. No tools installed or built yet.
