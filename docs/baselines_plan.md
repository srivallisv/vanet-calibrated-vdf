# Baseline Evaluation Plan (Part II: Steps 13 and 14)

This document specifies the routing baselines and external benchmark models evaluated in the project, tracking implementation details, state formulations, reward functions, and experimental assumptions.

---

## 1. Summary of Evaluated Routers

| Router | Type | State Size | Primary Optimization Metric / Mechanism | Reference |
| :--- | :--- | :---: | :--- | :--- |
| **R1** | Heuristic Baseline | — | Greedy geographic forward progress (GPSR principle) | Base paper baseline / Karp & Kung (2000) |
| **R2** | Heuristic Baseline | — | Dynamic trust score maximization among progress candidates | Trust-greedy baseline |
| **R3** | Deep Q-Network | 9 | Base 9-value state, base reward ($r_{\text{hop}}$), Sybil trust only ($\text{Trust}_S$) | Base paper DRL method |
| **R4** | Deep Q-Network | 11 | Proposed 11-value state, E39 security risk, E40 reward, joint trust ($\text{Trust}_{\text{mal}}$) | Contribution 2 (Proposed) |
| **R5** | External DRL Baseline | 4 | 4-value state (delay, distance to dest, dest flag, malicious flag), secure forwarding reward | Liu et al. (Sensors 2023, 23(3):1204) |

---

## 2. External Baseline: R5 (Liu et al., Sensors 2023)

### 2.1 Citation & Scope
- **Citation:** Boya Liu, Guoai Xu, Guosheng Xu, Chenyu Wang, and Peiliang Zuo, *"Deep Reinforcement Learning-Based Intelligent Security Forwarding Strategy for VANET,"* *Sensors*, vol. 23, no. 3, p. 1204, Feb. 2023. DOI: [10.3390/s23031204](https://doi.org/10.3390/s23031204).
- **Scope:** Introduced as an external state-of-the-art DRL secure routing benchmark in Step 13. Evaluated on identical environments, seeds, and training budgets as R3 and R4.

### 2.2 State Space ($S \in \mathbb{R}^4$)
For each candidate forwarding neighbor $n$, the state observed by R5 is a 4-dimensional normalized vector:
1. `delay_norm_n`: Normalized per-hop forwarding delay (or relay delay deviation in $[0, 1]$).
2. `dist_to_dest_norm`: Normalized distance from candidate $n$ to destination ($d(n, \text{dst}) / \text{diag}_{\text{area}}$).
3. `is_dest`: Binary destination indicator ($1.0$ if candidate is the destination vehicle, else $0.0$).
4. `malicious_flag`: Binary malicious/untrusted indicator ($1.0$ if identity is marked blacklisted under D12.1, else $0.0$).

### 2.3 Action Selection & Candidate Filtering
- **Candidate Filtering:** Consistent with the replay environment and fair comparison with R1–R4, candidate selection is filtered through the active D12.1 blacklist ($\text{BL}_n = 0$).
- **Action Selection:** The agent scores each available candidate in the candidate pool via the Q-network and selects the candidate with the highest predicted Q-value:
  $$a^* = \arg\max_{n \in \mathcal{A}} Q(s_n)$$
  with $\epsilon$-greedy exploration during training ($\epsilon: 0.10 \to 0.01$).

### 2.4 Reward Function
The per-hop reward balances forwarding progress against latency and security risk, with identical terminal rewards for fair multi-hop evaluation:
- **Per-hop Reward:**
  $$r_{\text{hop}} = \frac{d(\text{curr}, \text{dst}) - d(n, \text{dst})}{300.0} - 0.25 \cdot \text{delay\_norm}_n - 0.20 \cdot \text{malicious\_flag}_n$$
- **Terminal Reward:**
  $$r_{\text{end}} = \begin{cases} +1.0 & \text{if packet is successfully delivered to destination} \\ -1.0 & \text{if packet is dropped (black-hole), lost (channel loss), or reaches hop cap (15 hops)} \end{cases}$$

### 2.5 Neural Network Architecture & Training Budget
- **Architecture:** Feedforward Q-network with 4 inputs, two hidden layers of 64 units (ReLU activations), and 1 scalar output:
  - Input: 4
  - Hidden 1: 64 units (ReLU) $\implies 4 \times 64 + 64 = 320$ parameters
  - Hidden 2: 64 units (ReLU) $\implies 64 \times 64 + 64 = 4,160$ parameters
  - Output: 1 unit (linear) $\implies 64 \times 1 + 1 = 65$ parameters
  - Total parameters: **4,545 trainable parameters**.
- **Training Budget & Hyperparameters:**
  - Episodes: 3,000 (trained on seeds 1–7)
  - Discount factor: $\gamma = 0.95$
  - Exploration: $\epsilon = 0.10$, decay rate 0.999 per episode, floor $\epsilon_{\min} = 0.01$
  - Target Network Update: Hard update every 200 steps
  - Optimizer: Adam ($\text{lr} = 0.001$), Huber loss
  - Replay Buffer: 20,000 transitions, mini-batch size 64

### 2.6 Documented Assumptions
1. **Malicious Detection Interface:** Liu et al. (2023) assume a local security detection mechanism flags malicious/untrusted nodes. In our environment, the D12.1 blacklist flag ($\text{BL}_n$) is provided as this malicious indicator, keeping candidate filtering and security signals identical across all routers.
2. **Channel Model:** Evaluated under the project's empirical data-frame reception model $P(\text{rx} \mid d)$ (Decision D13.1) and fixed topology snapshots (Decision D9).
3. **Terminal Reward Alignment:** The terminal reward ($\pm 1.0$) is applied identically to R3, R4, and R5, ensuring learning signals penalize packet drops and channel dropouts consistently.

---

## 3. Step 14 Part B External Baselines Plan

### 3.1 Strict Evaluation Methodology & The Single Golden Rule
To ensure rigorous, fair, and scientifically honest comparative evaluation, the following strict protocol applies to all external baselines:
1. **Identical Dataset & Partitioning:** All models are trained and evaluated directly on our generated VANET dataset using the exact same split defined in Step 11:
   - **Training Set:** Grouped vehicles/identities from Seeds 1–7 (excluding 15% stratified validation groups).
   - **Validation Set:** Stratified validation groups from Seeds 1–7 (used exclusively for model selection and threshold tuning).
   - **Held-Out Test Set:** All identities from Seeds 8–10 (18 runs across 6 densities, 16,047 identities), touched strictly once for final evaluation.
2. **Threshold Tuning on Validation Only:** All decision thresholds (e.g. classification cutoffs, DTW distance thresholds, clustering radii, watchdog ratios) must be tuned strictly on the validation set (maximizing $F_{1.5}$ or precision/recall objective). Zero thresholds may be tuned or selected on test seeds.
3. **Literature Number Separation:** Any performance figures reported in the original published papers (which evaluate different datasets, e.g., synthetic traces, VeReMi datasets, or custom simulators) must NEVER be mixed directly into our main results tables. All literature reported numbers appear exclusively in a separate "Different Dataset / Literature Reference" table with explicit disclaimers of differing network models, topologies, and threat intensities.

---

### 3.2 Specification of External Baselines

#### Baseline 1: Voiceprint (Yao et al., IEEE TVT 2018 / 2019)
- **Reference:** H. Yao et al., *"Voiceprint: A Physical-Layer Approach for Sybil Attack Detection in Vehicular Networks,"* IEEE Transactions on Vehicular Technology.
- **Mechanism:** Physical-layer RSSI sequence similarity matching using Dynamic Time Warping (DTW).
- **Implementation on Our Data:**
  - Evaluates multi-RSU RSSI reception profiles across consecutive beacons.
  - For any pair of active identities $i$ and $j$ heard in overlapping time windows, computes the pairwise DTW distance between their normalized RSSI time series observed at serving and neighboring RSUs.
  - If $\text{DTW}(RSSI_i, RSSI_j) < \tau_{\text{dtw}}$, the identities are classified as originating from the same physical transmitter (Sybil attack).
  - Threshold $\tau_{\text{dtw}}$ is calibrated strictly on validation groups.

#### Baseline 2: PoW + Location Trajectory Clustering (Baza et al. 2020 / Khan et al. 2021)
- **Reference:** M. Baza et al., *"Blockchain-Based Firmware Update and PoW Detection for Connected Vehicles,"* IEEE TVT; M. A. Khan et al., *"Trajectory Similarity and Clustering for Sybil Detection,"* IEEE Access.
- **Mechanism:** Discrete Fréchet distance on claimed GPS trajectories combined with DBSCAN density clustering and Proof-of-Work (PoW) verification delay.
- **Implementation on Our Data:**
  - Trajectory clustering: For pairs of vehicles in overlapping time spans, calculates the discrete Fréchet distance over recent beacon coordinate sequences $((x_1, y_1), \dots, (x_W, y_W))$.
  - Cluster formation: Groups identities using DBSCAN with neighborhood radius $\epsilon_{\text{frechet}}$ and min-samples $k_{\min} = 2$. Identities within the same spatial cluster are flagged as potential Sybils.
  - PoW verification: Combines trajectory clustering with VDF/PoW response time checks ($Ta_i > T_{\text{pow}}$) to filter out co-located genuine vehicles (e.g., platooning or traffic jams).
  - Hyperparameters ($\epsilon_{\text{frechet}}, \text{MinPts}$) tuned on validation set.

#### Baseline 3: VeMisNet-style Bi-LSTM (Youness et al., JSAN 2025)
- **Reference:** H. Youness et al., *"VeMisNet: Bidirectional LSTM-Based Misbehavior Detection Network for Vehicular Ad-Hoc Networks,"* Journal of Sensor and Actuator Networks, 2025.
- **Mechanism:** Deep sequential learning using Bidirectional Long Short-Term Memory (Bi-LSTM) layers on raw vehicular kinematic features.
- **Implementation on Our Data:**
  - Input: 7-timestep sequences ($W=7$) of kinematic observables: claimed position ($x, y$), speed ($v$), heading ($\theta$), acceleration, position jump ($\Delta p$), and heading change ($\Delta \theta$).
  - Architecture: Input $(7 \times 8) \to \text{Bidirectional}(\text{LSTM}(64)) \to \text{Dropout}(0.3) \to \text{Dense}(32, \text{ReLU}) \to \text{Dense}(2, \text{Sigmoid})$.
  - Objective: Dual-head prediction of Sybil ($y_{\text{sybil}}$) and Black-Hole ($y_{\text{bh}}$) using identical class weights as Step 12.
  - Thresholds: $\tau_S^{\text{bilstm}}, \tau_B^{\text{bilstm}}$ tuned on validation $F_{1.5}$.

#### Baseline 4: Gradient Boosted Trees / Random Forest / XGBoost on Flat 29 Features
- **Reference:** Standard competitive tabular ML benchmarks (Chen & Guestrin 2016, Breiman 2001).
- **Mechanism:** Non-recurrent tree ensemble learning on the complete 29-dimensional feature space.
- **Implementation on Our Data:**
  - Features: The full 29 standardized model inputs at the latest anchor frame ($t_W$) of each window (or flattened $7 \times 29 = 203$ vector).
  - Models:
    1. **Random Forest:** 100 trees, max depth 15, balanced class weights.
    2. **XGBoost / LightGBM:** 150 boosting rounds, learning rate 0.05, max depth 6, scale pos weight matching Step 11 class weights.
  - Purpose: Ablates the value of recurrent temporal modeling (Conv1D + LSTM) against tree ensembles on identical features.

#### Baseline 5: Classic Watchdog (Marti et al. / Traditional Forwarding Monitor)
- **Reference:** S. Marti, T. J. Giuli, K. Lai, and M. Baker, *"Mitigating routing misbehavior in mobile ad hoc networks,"* MobiCom 2000.
- **Mechanism:** Heuristic overhearing monitor with fixed forwarding ratio threshold ($\text{FR} < \tau_{\text{wd}}$) and NO link-quality ($LQ$) or channel attenuation correction.
- **Implementation on Our Data:**
  - Evaluates observed forwarding ratio $\text{FR}_{\text{obs}} = \frac{n_{\text{fwd}}}{n_{\text{recv}}}$ over observation window $W_f = 30\text{ s}$ for nodes with $n_{\text{recv}} \ge n_0$.
  - Flags node as black-hole if $\text{FR}_{\text{obs}} < \tau_{\text{wd}}$ (standard literature default $\tau_{\text{wd}} = 0.50$ and validation-tuned $\tau_{\text{wd}}^*$).
  - Demonstrates the severe false positive penalty of naive watchdogs in realistic fading channels (where honest high-distance hops suffer channel drops misinterpreted as intentional drops).

#### Baseline 6: Classical ML on Forwarding Features (Canh & HoangVan 2024)
- **Reference:** T. Canh and X. HoangVan, *"Machine Learning-Based Forwarding Misbehavior Detection in Vehicular Networks,"* IEEE Access / Computer Networks, 2024.
- **Mechanism:** Support Vector Machine (SVM) and Random Forest classifiers operating strictly on forwarding statistics.
- **Implementation on Our Data:**
  - Feature Space (5 features): Local forwarding evidence only: `fw_n_obs`, `fw_FR`, `fw_phat`, `fw_BR`, `fw_DD`. (Excludes hardware VDF and spatial kinematics).
  - Classifier: SVM (RBF kernel, $C=1.0, \gamma=\text{'scale'}$) and Random Forest (50 trees).
  - Target: Black-hole label $y_{\text{bh}}$.
  - Demonstrates the diagnostic capability of forwarding features in isolation vs when fused with spatio-temporal and hardware trust signals.

#### Baseline 7: R5 Secure DRL Router (Liu et al., Sensors 2023)
- **Reference:** B. Liu et al., Sensors 2023 (fully specified in Section 2 above).
- **Mechanism:** 4-state Deep Q-Network evaluating per-hop delay, destination distance, and security risk.
- **Status:** Already implemented in `src/step13_routing.py`, trained for 3,000 episodes on seeds 1–7 (`models/router_r5.keras`), and evaluated on all 18 test runs.

---

### 3.3 Comparative Summary Table of Part B Baselines

| Baseline Name | Paper / Reference | Attack Target | Input Features / Modality | Classifier / Mechanism | Calibration & Tuning Protocol |
| :--- | :--- | :---: | :--- | :--- | :--- |
| **Voiceprint** | Yao et al. (IEEE TVT) | Sybil (C1) | Multi-RSU RSSI time series | Pairwise DTW distance | Threshold $\tau_{\text{dtw}}$ tuned on Val $F_{1.5}$ |
| **PoW + Trajectory** | Baza et al. / Khan et al. | Sybil (C1) | Trajectory coords $(x,y)$ + VDF delay $Ta$ | Fréchet distance + DBSCAN + PoW cutoff | $\epsilon, \text{MinPts}, T_{\text{pow}}$ tuned on Val |
| **VeMisNet Bi-LSTM** | Youness et al. (JSAN 2025) | Sybil & BH | 7-step kinematic sequence (8 features) | Bidirectional LSTM (64 units) | Val early stopping, $\tau_S, \tau_B$ on Val $F_{1.5}$ |
| **GBDT / XGBoost** | Chen & Guestrin / Breiman | Sybil & BH | Full 29 flat features | Gradient Boosted Trees / Random Forest | Validation hyperparameter search |
| **Classic Watchdog** | Marti et al. (MobiCom 2000) | Black-Hole (C2) | Observed forwarding ratio $FR_{\text{obs}}$ | Fixed threshold ($\tau=0.50$ & Val-tuned) | Threshold tuned on Val; no LQ correction |
| **Classical ML (Fwd)**| Canh & HoangVan (2024) | Black-Hole (C2) | 5 forwarding features (`fw_*`) | SVM (RBF) & Random Forest | Hyperparameters & threshold on Val |
| **R5 DRL Router** | Liu et al. (Sensors 2023) | Routing Under Attack | 4-state vector (`delay`, `dist`, `dest`, `BL`) | Deep Q-Network (64x64, 4,545 params) | 3,000 episodes on Seeds 1–7 |
| **Proposed (C1+C2)** | **Our Framework** | **Sybil, BH, Routing** | **29 spatio-temporal-fwd-VDF features** | **Conv1D-LSTM (40,930 params) + R4 DQN** | **Val tuned: $\tau_S=0.3301, \tau_B=0.4237, \theta=0.2450$** |

---

### 3.4 Separate Literature Reporting Protocol ("Different Dataset" Table)
Because published literature numbers were evaluated on synthetic simulators, static grids, or VeReMi datasets without realistic hardware heterogeneity (C1) or dynamic wireless link fading (C2), direct numerical placement in our primary experimental table would be invalid.
In the final paper (Step 15), a dedicated literature comparison table will present:
1. Baseline literature paper title, author, and year.
2. Dataset / Simulation environment used in original paper (e.g. VeReMi synthetic, NS-3 with fixed range, custom OMNeT++ without 802.11p contention).
3. Reported original metrics (Accuracy, F1, Detection Delay) directly citing the source.
4. Reimplemented performance on our open, realistic dataset under identical train/validation/test partitions.
5. Explicit analytical commentary explaining discrepancies (e.g., why Classic Watchdog F1 collapses from 95% in literature to <40% under realistic 802.11p channel fading).


