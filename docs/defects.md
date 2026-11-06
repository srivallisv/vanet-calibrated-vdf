# Built-in Architectural Rules & Defects Registry (X1 to X6)

As specified in Guide Section 1.7 and Prompt Section 5A.1, defects X1 to X6 identified from the conference paper and dataset review are not bugs to fix in legacy code, but **mandatory architectural rules built in from the start**. Every rule has an associated test or enforcement mechanism.

---

## Registry of Built-in Rules (X1 to X6)

| Defect ID | Architectural Rule | Description & Reason | Enforcing Test / Verification |
|---|---|---|---|
| **X1** | **SUMO-frame distance test** | All vehicle and RSU positions and distances (`dist_to_rsu`) must be computed and logged strictly in the SUMO coordinate frame. When coordinates originate in OMNeT++, they must be converted using Veins' coordinate conversion (`TraCIConnection::omnet2traci`). In Step 1, logged coordinates must agree with SUMO's native `fcd-output` within 1 m. | `tests/test_step01_sumo_coordinates.py`: Hand check comparing logged positions and `dist_to_rsu` against SUMO's own `fcd-output` within 1.0 m tolerance. |
| **X2** | **No Ta = Te fallback test** | The VDF solver model (Equations E4 to E6) must be fully executed by vehicles, scheduling response arrival after modeled compute time $C_i$ and network RTT $R_i$ ($Ta_i = C_i + R_i$). The old fallback $Ta = Te$ must never exist anywhere in the C++ or Python code. | `tests/test_step04_vdf_solver.py` and `tests/test_defects.py`: Static code search confirming zero occurrences of `Ta = Te` or equivalent bypass, plus runtime test verifying $Ta \neq Te$ across device classes. |
| **X3** | **Only E15 for the VDF score** | The VDF suspicion score must strictly use equation E15 (Algorithm 2 form with tolerance $\delta_i = \max(\delta_0, z_{\text{tol}} \cdot \sigma_{\text{rel},i})$: $\text{VDF\_score}_i = \text{clip}(D_i - \delta_i, 0, 1)$). The conflicting formulation in the paper text ($\min(1, \|Ta - Te\| / (Te + \varepsilon))$) must not be used. | `tests/test_step06_vdf_score.py` and `tests/test_defects.py`: Unit test verifying exact compliance with E15, tolerance clipping, and Appendix C/D test vectors. |
| **X4** | **Split by seed and group by phys_id** | Dataset partitioning must split by simulation environment seed (seeds 1 to 7 for train/val; seeds 8 to 10 held out strictly for final test) and group by physical vehicle (`phys_id`). Pseudonyms of the same attacker vehicle must never appear in both training and test sets. | `tests/test_step11_data_split.py` and `tests/test_defects.py`: Leakage verification asserting zero intersection of `phys_id` across train, validation, and test splits. |
| **X5** | **One definition of every baseline** | Baseline models (e.g., standalone CNN-LSTM, Layer-1 only, Temporal only, R1-R3 routers) must have exactly one canonical definition and must be trained and evaluated under the exact same seed splits and data partitions as the proposed system. | `tests/test_step14_baselines.py`: Verifies uniform configuration, identical splits, and reproducible metrics for all comparison baselines. |
| **X6** | **Report every ablation result** | All ablation configurations (e.g., Layer-1 only, Temporal only, base model, +C1, +C2, +C1+C2) must be completely and objectively reported in Table E4 and text, regardless of whether intermediate components show higher or lower metrics. Negative or anomalous findings must not be omitted or hidden. | `tests/test_step14_ablation.py`: Validates that evaluation scripts output and report all rows of the ablation matrix without selective filtering. |

---

## Status of Enforcement

- **X1**: Built into coordinate handling architecture. Verified in Phase 1C integration test (0.0000 m difference) and enforced in Step 1 against SUMO `fcd-output`.
- **X2**: Built into `tests/test_defects.py` (codebase scanner checking no `Ta = Te` assignment) and verified during Step 4 implementation.
- **X3**: Formulated in `src/vdf_score.py` and verified against Appendix C and D test cases.
- **X4**: Seed definitions pinned in `config.yaml` (`train_val_seeds: [1..7]`, `test_seeds: [8..10]`). Split function enforces grouping by `(seed, phys_id)`.
- **X5**: Centralized baseline configurations in `config.yaml`.
- **X6**: Reporting scripts in Step 14 will generate complete evaluation tables automatically.
