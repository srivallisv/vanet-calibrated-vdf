# Built-in Rules and Defects Registry (X1 to X6)

As specified in Guide Section 1.7 and Prompt Section 5A.1, defects X1 to X6 are design requirements built into the codebase from the start.

| ID | Title / Rule | Description & Enforcement Mechanism | Enforcing Test |
|---|---|---|---|
| **X1** | Distance Frame Consistency | All vehicle and RSU positions and distances must be computed strictly in the SUMO coordinate frame (`dist_to_rsu`). OMNeT++ coordinates must be mapped via `TraCIConnection::omnet2traci`. | `tests/test_step01_sumo_coordinates.py`: Hand check verifies vehicle-to-RSU distance within 1 m of ground truth. |
| **X2** | Active VDF Solver Model | The VDF solver model (E4 to E6) must be fully executed. The fallback `Ta = Te` must not exist anywhere in the codebase. Solve time `Ta = C + R` must be measured from simulated transmission and reception events. | `tests/test_step04_vdf_solver.py`: Asserts `Ta != Te` and verifies modeled computation variance across hardware classes. |
| **X3** | Single VDF Score Definition | VDF suspicion score must strictly follow equation E15 (Algorithm 2 form with tolerance `delta_vdf = 0.05`), avoiding discrepancies between paper text and pseudo-code. | `tests/test_step06_vdf_score.py`: Verifies E15 outputs against Appendix C & D expected values. |
| **X4** | Seed Splitting & Physical Vehicle Grouping | Dataset partitioning must split by simulation seed (train: seeds 1-7, val: seed 8, test: seeds 9-10) and group by physical vehicle (`phys_id`). Pseudonyms of a single physical vehicle must never appear across split boundaries. | `tests/test_step11_data_split.py`: Asserts zero overlap in `phys_id` between train, validation, and test sets. |
| **X5** | Unified Baseline Definitions | Baseline models (e.g., standalone CNN-LSTM, Layer-1 only, etc.) must have exactly one canonical definition and use identical data partitions and evaluation procedures. | `tests/test_step14_baselines.py`: Verifies all comparison models are trained and tested on the exact same seed splits. |
| **X6** | Full Ablation Reporting | All ablation configurations (base, +C1, +C2, +C1+C2, individual category filters) must be reported completely and objectively regardless of whether an intermediate combination helps or hurts performance. | `tests/test_step14_ablation.py`: Validates complete reporting for all rows of Table E4 without selective omission. |

