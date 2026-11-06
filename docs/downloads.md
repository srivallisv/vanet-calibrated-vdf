# Toolchain Downloads and Checksum Verification

This document records the provenance, download sources, published checksums, computed checksums, and archive integrity tests for all toolchain archives required for the VANET C1 + C2 research project.

## 1. Toolchain Archive Verification Summary

All archives are preserved in `tools\_downloads\` to guarantee complete offline repeatability.

| Tool | Version | Status | Archive Filename | File Size (Bytes) | Computed SHA-256 | Published SHA-256 | Source URL |
|---|---|---|---|---|---|---|---|
| **SUMO** | 1.20.0 | **Active** (downloaded, not yet installed) | `sumo-win64-1.20.0.zip` | 122,830,549 | `adb43702a011050c62794ea4f4520ba02134ebf328357b938513f32592882621` | `adb43702a011050c62794ea4f4520ba02134ebf328357b938513f32592882621` (MATCH) | [https://sumo.dlr.de/releases/1.20.0/sumo-win64-1.20.0.zip](https://sumo.dlr.de/releases/1.20.0/sumo-win64-1.20.0.zip) |
| **OMNeT++** | 6.0.3 | **Active** (downloaded, not yet installed) | `omnetpp-6.0.3-windows-x86_64.zip` | 887,262,955 | `4e770434708603b914adab742a9c02d6423edd2bfba7070cecfa541b7e2c7936` | no published checksum (MD5 matches official `67027c1cc8f5938386ec4c78de01a8f7`) | [https://github.com/omnetpp/omnetpp/releases/download/omnetpp-6.0.3/omnetpp-6.0.3-windows-x86_64.zip](https://github.com/omnetpp/omnetpp/releases/download/omnetpp-6.0.3/omnetpp-6.0.3-windows-x86_64.zip) |
| **Veins** | 5.3.1 | **Active** (downloaded, not yet installed) | `veins-5.3.1.zip` | 2,286,258 | `96c2c7cec948f882498cdc5cafd579cd861e19c1cd1531a2c354674716527e88` | no published checksum | [https://github.com/sommer/veins/archive/refs/tags/veins-5.3.1.zip](https://github.com/sommer/veins/archive/refs/tags/veins-5.3.1.zip) |
| **OMNeT++** | 6.0.2 | **not used** (superseded by 6.0.3 per Decision D0.5) | `omnetpp-6.0.2-windows-x86_64.zip` | 885,140,187 | `0f277d39201f09742d1dfb8be28e2d7b27e1a5799a5d8ede094e75c97ab03de5` | no published checksum (MD5 matches official `374503dc78eec03836f875a001f8e776`) | [https://github.com/omnetpp/omnetpp/releases/download/omnetpp-6.0.2/omnetpp-6.0.2-windows-x86_64.zip](https://github.com/omnetpp/omnetpp/releases/download/omnetpp-6.0.2/omnetpp-6.0.2-windows-x86_64.zip) |

---

## 2. Detailed Verification by Tool

### 2.1 OMNeT++ 6.0.3 (Active)
- **Archive Filename:** `omnetpp-6.0.3-windows-x86_64.zip`
- **Status:** **Active** (downloaded, not yet installed)
- **Archive File Size:** 887,262,955 bytes
- **Official Download URL:** [https://github.com/omnetpp/omnetpp/releases/download/omnetpp-6.0.3/omnetpp-6.0.3-windows-x86_64.zip](https://github.com/omnetpp/omnetpp/releases/download/omnetpp-6.0.3/omnetpp-6.0.3-windows-x86_64.zip)
- **GitHub Release Page:** [https://github.com/omnetpp/omnetpp/releases/tag/omnetpp-6.0.3](https://github.com/omnetpp/omnetpp/releases/tag/omnetpp-6.0.3)
- **Published SHA-256:** **no published checksum** (GitHub release assets page does not publish SHA-256 hashes).
- **Computed SHA-256:** `4e770434708603b914adab742a9c02d6423edd2bfba7070cecfa541b7e2c7936`
- **Secondary Publisher Verification (MD5):**
  - Official MD5 published on [omnetpp.org](https://omnetpp.org/): `67027c1cc8f5938386ec4c78de01a8f7`
  - Computed MD5: `67027c1cc8f5938386ec4c78de01a8f7`
  - Comparison: **EXACT MATCH** with publisher's official MD5 record.
- **Archive Integrity:** Python `zipfile.testzip()` returned zero errors across all 18,248 archived files.

### 2.2 Eclipse SUMO 1.20.0 (Active)
- **Archive Filename:** `sumo-win64-1.20.0.zip`
- **Status:** **Active** (downloaded, not yet installed)
- **Archive File Size:** 122,830,549 bytes
- **Official Download URL:** [https://sumo.dlr.de/releases/1.20.0/sumo-win64-1.20.0.zip](https://sumo.dlr.de/releases/1.20.0/sumo-win64-1.20.0.zip)
- **Official Checksum URL:** [https://sumo.dlr.de/releases/1.20.0/sumo-win64-1.20.0.zip.sha256](https://sumo.dlr.de/releases/1.20.0/sumo-win64-1.20.0.zip.sha256)
- **Published SHA-256:** `adb43702a011050c62794ea4f4520ba02134ebf328357b938513f32592882621`
- **Computed SHA-256:** `adb43702a011050c62794ea4f4520ba02134ebf328357b938513f32592882621`
- **Comparison Result:** **EXACT MATCH** (Verified against official DLR checksum file).
- **Archive Integrity:** Python `zipfile.testzip()` returned zero errors across all 3,700 archived files.

### 2.3 Veins 5.3.1 (Active)
- **Archive Filename:** `veins-5.3.1.zip`
- **Status:** **Active** (downloaded, not yet installed)
- **Archive File Size:** 2,286,258 bytes
- **Official Download URL:** [https://github.com/sommer/veins/archive/refs/tags/veins-5.3.1.zip](https://github.com/sommer/veins/archive/refs/tags/veins-5.3.1.zip)
- **GitHub Tag Page:** [https://github.com/sommer/veins/releases/tag/veins-5.3.1](https://github.com/sommer/veins/releases/tag/veins-5.3.1)
- **Published SHA-256:** **no published checksum** (GitHub automatically generates zip archives from repository tags and does not publish a SHA-256 checksum on the tag/release page).
- **Computed SHA-256:** `96c2c7cec948f882498cdc5cafd579cd861e19c1cd1531a2c354674716527e88`
- **Archive Integrity:** Python `zipfile.testzip()` returned zero errors across all 591 archived files.

### 2.4 OMNeT++ 6.0.2 (Archived, Not Used)
- **Archive Filename:** `omnetpp-6.0.2-windows-x86_64.zip`
- **Status:** **not used** (Superseded by 6.0.3 per Decision D0.5 because the Veins 5.3.1 download page lists 6.0.3, not 6.0.2, as working).
- **Archive File Size:** 885,140,187 bytes
- **Official Download URL:** [https://github.com/omnetpp/omnetpp/releases/download/omnetpp-6.0.2/omnetpp-6.0.2-windows-x86_64.zip](https://github.com/omnetpp/omnetpp/releases/download/omnetpp-6.0.2/omnetpp-6.0.2-windows-x86_64.zip)
- **Published SHA-256:** **no published checksum**
- **Computed SHA-256:** `0f277d39201f09742d1dfb8be28e2d7b27e1a5799a5d8ede094e75c97ab03de5`
- **Official Published MD5:** `374503dc78eec03836f875a001f8e776` (EXACT MATCH)
- **Archive Integrity:** Python `zipfile.testzip()` verified 17,033 files uncorrupted.
