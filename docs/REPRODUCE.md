# Reproducing the results (Step 16)

Written by Claude, 2026-12-01. Every result of the paper is regenerated from the stored logs, datasets and models;
each step below is a script (and the Windows job that ran it, in `jobs/`, with its log). Decisions and findings:
`docs/decisions.md`; data columns: `docs/data_dictionary.csv`; tool versions and machine: `versions.txt`;
Python packages: `requirements.txt` (Python 3.11.9, TensorFlow 2.21, Keras 3.15.1).

## 0. Environment
* Windows 11, OMNeT++ 6.0.3, Veins 5.3.1, SUMO 1.20.0 (see `tools/README.md`, `versions.txt`); Python venv `.venv`.
* Build the simulator: `tools\omnet_bash.cmd "cd /d/VANET_Journal/sim && make MODE=release -j4"`.
* Tests: `.venv\Scripts\python -m pytest -q` (run automatically before every campaign; a failure stops it).
* All seeds are fixed in `config.yaml` (`simulation.seeds`, `reproducibility.numpy_seed / tensorflow_seed / pythonhashseed`).
  Run ids follow `s{seed:02d}_n{N:03d}_r{rho%:02d}_m{mix}_a{scenario}_p{p%:03d}[_suffix]`.

## 1. Simulations and datasets (Steps 1-10)
| Campaign | Runs | Script | Job |
|---|---|---|---|
| A (core, seeds 1-10, N 50-300, mixed attackers) and B (E1 fleets Mix-0/1/2, S1) | 90 | `scripts/run_campaign_AB.py` | `jobs/03_campaign_AB.cmd` |
| C (E2/E3, seeds 11-15) and D (density, seeds 11-13) | 196 | `scripts/run_campaign_CDEFG.py` | `jobs/04_campaign_CDEFG.cmd` |
| E/F/G (E6: sigma_L, m_cal, sandbagging; seeds 11-15) | 50 | `scripts/run_campaign_EFG.py` | `jobs/05, 12, 13` |
| E4 extra test seeds 16-22 | 7 | `scripts/step14_e4_ablation.py --sim` | `jobs/15_e4_ablation.cmd` |
Each run writes `logs/<run_id>/` and its Step 10 dataset `data/<run_id>.parquet` (+ `.csv`), listed with SHA-256 in
`data/manifest.csv`. Fleet constants: `data/calibration_constants.json` (clean run, `scripts/recompute_calibration_constants.py`).

## 2. Detector and routers (Steps 11-13)
`scripts/run_step11_windows.py` (windows, split, scaler, leakage report) -> `scripts/run_step12_detector.py`
(CNN-LSTM, thresholds) -> `scripts/run_step12_d12_1_final.py` (trust blacklist, theta 0.245) -> `scripts/run_step13_routing.py`
(routers R1-R5). Models and thresholds: `models/`.

## 3. Experiments (Step 14) -> `results/`
| Experiment | Script | Output |
|---|---|---|
| Part B baselines (D14.3) | `scripts/step14_partB_fair.py --out-suffix _eps150` | `results/step14B_*_eps150.*` |
| E1 hardware normalisation | `scripts/step14_e1_full.py --score --pipeline` | `results/step14_E1/` |
| E2 / E3 black-hole detection and routing | `scripts/step14_e2_e3.py --train-d3 --writeback --e2 --e3` | `results/step14_E2E3/` |
| E4 ablation | `scripts/step14_e4_ablation.py --all` | `results/step14_E4/` |
| E5 overhead | `scripts/step14_e5_overhead.py` and `--inference` | `results/step14_E5/` |
| E6 robustness | `scripts/step14_e6.py --writeback --analyse` | `results/step14_E6/` |
| E6b two-sided VDF check | `scripts/step14_e6b_undertime.py` | `results/step14_E6b/` |
| E7 router risk-weight tuning | `scripts/step14_e7_router_tuning.py --tune --test` | `results/step14_E7/` |

## 4. Paper tables and figures (Step 15) - one command
`.venv\Scripts\python scripts\step15_paper_artifacts.py --boot 1000` -> `paper_artifacts/` (tables CSV + LaTeX, figures
PNG 300 dpi + PDF, `numbers.json`, `MANIFEST.md`). Deterministic: bootstrap generators are seeded per interval.

## 5. Audit (Step 16)
`.venv\Scripts\python scripts\step16_audit.py` checks the manifest checksums, run naming, that Step 15 regenerates
identical tables, that headline numbers trace to the per-run results, fixed seeds, versions and a clean git tree;
report in `results/step16_audit.json`.

## Superseded material
Kept for audit only, never used for results: `results/superseded_partB_2026-11-28/`, `scratch/superseded_F_mcal_2026-11-30/`,
`scratch/e6b_first_pass/`, smoke-test outputs in `scratch/`.
