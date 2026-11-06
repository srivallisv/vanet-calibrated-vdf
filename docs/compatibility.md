# Toolchain Compatibility Matrix and Verification Evidence

This document establishes the official compatibility matrix for the software components of the VANET C1 + C2 research project: **OMNeT++ 6.0.3**, **SUMO 1.20.0**, **Veins 5.3.1**, and **Python 3.11.x**.

---

## 1. Compatibility Overview

| Component Pair | Target Version | Compatible Companion Version | Compatibility Status | Reference Source |
|---|---|---|---|---|
| **Veins <-> OMNeT++** | Veins 5.3.1 | OMNeT++ 6.0.3 | **Supported** (Officially listed) | [Veins Download & Changelog](https://veins.car2x.org/download/) |
| **Veins <-> SUMO** | Veins 5.3.1 | SUMO 1.20.0 | **Supported** (TraCI API aligned) | [Veins Download & Changelog](https://veins.car2x.org/download/) |
| **OMNeT++ <-> OS** | OMNeT++ 6.0.3 | Windows 11 (x86_64) | **Supported** (Bundled MinGW-w64 toolchain) | [OMNeT++ Releases](https://github.com/omnetpp/omnetpp/releases/tag/omnetpp-6.0.3) |
| **Python <-> ML Stack** | Python 3.11.9 | TensorFlow / Scikit-learn | **Supported** (Prebuilt Windows wheels) | [Python & TensorFlow Matrix](https://www.tensorflow.org/install/pip) |
| **Veins <-> INET** | Veins 5.3.1 | None (Standalone Mac1609_4) | **Not Needed** (Native 802.11p stack) | Project Prompt Section 4.1 |

---

## 2. Publisher Compatibility Statements (summary of the list on the page)

### 2.1 Veins 5.3.1 Compatibility with OMNeT++
According to the official **Veins Download and Changelog** page ([https://veins.car2x.org/download/](https://veins.car2x.org/download/)):

The Veins download page lists OMNeT++ versions working with Veins 5.3.1 (summary of the list on the page):
> **OMNeT++ 6.0.3, 6.1.0, 5.7.1 and older 5.x versions**

It does **NOT** list OMNeT++ 6.3.0 or OMNeT++ 6.0.2.

- **URL:** [https://veins.car2x.org/download/](https://veins.car2x.org/download/)
- **Repository Tag:** [https://github.com/sommer/veins/releases/tag/veins-5.3.1](https://github.com/sommer/veins/releases/tag/veins-5.3.1)
- **Resolution & Toolchain Switch:** Because OMNeT++ 6.0.2 is not on that list, the project switches from OMNeT++ 6.0.2 to **OMNeT++ 6.0.3** as authorized by Prompt Section 4.1 and Decision D0.5.

### 2.2 Veins 5.3.1 Compatibility with SUMO
According to the official **Veins Download and Changelog** page ([https://veins.car2x.org/download/](https://veins.car2x.org/download/)):

The Veins download page lists SUMO versions working with Veins 5.3.1 (summary of the list on the page):
> **SUMO 1.8.0 to 1.22.0**

- **URL:** [https://veins.car2x.org/download/](https://veins.car2x.org/download/)
- **Analysis:** Our pinned SUMO version is **1.20.0**, which is directly within the range of `1.8.0` to `1.22.0`. The TraCI API version implemented in SUMO 1.20.0 is natively handled by the TraCI client included in Veins 5.3.1.

### 2.3 OMNeT++ 6.0.3 Windows Support
According to the official **OMNeT++ 6.0.3 Release Announcement** ([https://omnetpp.org/](https://omnetpp.org/)):
> *"OMNeT++ 6.0.3 is a maintenance release of the OMNeT++ 6.0 simulation framework... Packages for Linux, Windows, macOS and a core-only package (without the IDE) are available."*

- **URL:** [https://github.com/omnetpp/omnetpp/releases/tag/omnetpp-6.0.3](https://github.com/omnetpp/omnetpp/releases/tag/omnetpp-6.0.3)
- **Toolchain Details:** The Windows archive (`omnetpp-6.0.3-windows-x86_64.zip`) packages a complete standalone MSYS2/MinGW-w64 toolchain (clang/gcc/make).

### 2.4 INET Framework Exclusion
Prompt Section 4.1 specifies:
> *"The project uses Veins' own IEEE 802.11p stack (Mac1609_4), so INET is not needed. Install it only if I approve, using the version that the Veins subprojects/veins_inet README names for Veins 5.3.1."*

Therefore, INET is omitted to ensure lightweight execution, determinism, and minimal attack surface.

### 2.5 Python 3.11 & Machine Learning Environment
- **Python Version:** 3.11.9 (64-bit).
- **Deep Learning Framework:** TensorFlow 2.15/2.16 CPU on Windows x86_64.
- **Model Topology Compliance (Guide Rule 13):** Exact parameter count of 40,930 trainable parameters (39,745 for base model) follows the Keras formulation (single bias vector per LSTM gate; non-trainable batch normalization running statistics).

---

## 3. Strict Verification & Fallback Protocol

Prompt Section 4.1 establishes:
> *"Compatibility rule. These versions must work together. The proof is the smoke test in 4.4, not a web page. If the Veins example fails because the TraCI API version of SUMO 1.20.0 is not accepted by Veins 5.3.1, or if Veins 5.3.1 does not build with OMNeT++:
> - do not patch Veins source code,
> - find the closest SUMO (or OMNeT++ 6.0.x) version that works, test it,
> - report it at GATE A with the exact error, and wait for my approval before you keep the change. Record the final versions in versions.txt, because the paper must report what was really used."*

In Phase 1B and 1C, compatibility will be empirically verified by running the headless Veins example simulation (`veins_launchd` + OMNeT++ Cmdenv) to ensure vehicles move and TraCI commands succeed without error.
