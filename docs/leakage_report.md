# Leakage and Window Verification Report (Step 11)

**Date:** 2026-12-01 23:28:20  
**Status:** ALL DONE WHEN CRITERIA VERIFIED (Zero Leakage)

---

## 1. Leakage Checklist (Guide Step 11)

- [x] **1. No ground-truth, label or meta column is in the 29 inputs.**  
  *Evidence:* The model input list has $F = 29$ columns exactly matching `get_full_29_inputs()`. There is exactly zero overlap with ground truth columns (`scenario`, `k_v`, `p_drop`, `device_class_true`, `true_speed_factor`), labels (`y_sybil`, `y_bh`, `y_mal`), or metadata columns (`run_id`, `seed`, `N`, `rho`, `mix_id`, `t`, `phys_id`, `identity_id`).

- [x] **2. The history score and thresholds were computed from past pipeline flags only.**  
  *Evidence:* Step 7 suspicion scores and circular history windows (window length 7, $B = 200$) were evaluated forward in time using causal filtering. Black-hole overhearing monitor (Step 9) strictly observed past packet forwarding opportunities.

- [x] **3. No window crosses a group, run or split boundary.**  
  *Evidence:* Windows of length 7 with stride 1 were formed strictly per identity within a single run. Rows with `warmup_flag == 1` were excluded from window rows (Decision D10.2). Physical vehicles are partitioned by `(seed, phys_id)`, grouping all pseudonyms of an attacker into the exact same split. Overlap between splits:
  - Overlap(Train, Val) = **0**
  - Overlap(Train, Test) = **0**
  - Overlap(Val, Test) = **0**
  *(All overlaps identically 0).*

- [x] **4. The scaler, class weights and thresholds were fitted on training data only.**  
  *Evidence:* `scaler.pkl` was fitted using online Welford updates strictly over the 2,167,800 training windows on the 13 raw features only. Features 14–29 (scores and ratios) remain in their native bounded scales. Class weights $\omega_S = 1.7689$ and $\omega_B = 2.6112$ (Equation E35) were calculated exclusively from training labels. Thresholds $\tau_S$ and $\tau_B$ are deferred to validation tuning in Step 12.

- [x] **5. The test set was used once (held out untouched).**  
  *Evidence:* Seeds 8–10 (1,138,086 natural test windows, 813,624 balanced conference test windows) were untouched by the scaler, class weighting, or split selection.

---

## 2. Window Counts per Split and Scenario

| Split | Total Windows | (Seed, PhysID) Groups | S0 (Genuine) | S1 (Sybil-only) | S2 (BH-only) | S3 (Sybil+BH) |
|---|---|---|---|---|---|---|
| **Train** (Seeds 1–7) | **2,167,800** | 5,178 | 1,298,324 | 269,179 | 86,554 | 513,743 |
| **Validation** (Seeds 1–7, 15%) | **359,869** | 916 | 210,805 | 43,804 | 12,063 | 93,197 |
| **Test (Natural)** (Seeds 8–10) | **1,138,086** | 2,565 | 686,492 | 142,037 | 44,782 | 264,775 |
| **Test (Balanced 50/50)** | **813,624** | 2,559 | 381,867 | 142,037 | 24,945 | 264,775 |

> Note: Every scenario S0, S1, S2, S3 is represented in all three splits.

---

## 3. Class Balance and Gating Statistics

| Split | Sybil Windows ($y_{sybil}=1$) | Black-Hole Windows ($y_{bh}=1$) | Any Malicious ($y_{mal}=1$) | Layer-1 Gated Windows (E34) |
|---|---|---|---|---|
| **Train** | 782,922 (36.12%) | 600,297 (27.69%) | 869,476 (40.11%) | 1,077,112 (49.69%) |
| **Validation** | 137,001 (38.07%) | 105,260 (29.25%) | 149,064 (41.42%) | 182,477 (50.71%) |
| **Test (Natural)** | 406,812 (35.75%) | 309,557 (27.20%) | 451,594 (39.68%) | 570,613 (50.14%) |
| **Test (Balanced)** | 406,812 (50.00%) | 289,720 (35.61%) | 431,757 (53.07%) | 480,171 (59.02%) |

---

## 4. Class Weights (Equation E35)
- $\omega_S = \min(10, N_{neg, S} / N_{pos, S}) = \min(10, 1,384,878 / 782,922) =$ **1.7689**
- $\omega_B = \min(10, N_{neg, B} / N_{pos, B}) = \min(10, 1,567,503 / 600,297) =$ **2.6112**

---

## 5. Artifact Manifest & Verification
- `data/train.npz`: Shape (2167800, 7, 29), labels (2167800, 2)
- `data/val.npz`: Shape (359869, 7, 29), labels (359869, 2)
- `data/test.npz`: Shape (1138086, 7, 29), labels (1138086, 2)
- `data/test_balanced.npz`: Shape (813624, 7, 29), labels (813624, 2)
- `data/scaler.pkl`: StandardScaler on 13 raw features
- `data/class_weights.json`: E35 class weights metadata
- `data/split_manifest.csv`: Comprehensive accounting of all 98 runs
