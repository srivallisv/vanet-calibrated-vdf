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

## 3. Step 14 External Baselines Roadmap
*(Full details and external baseline configurations for Step 14 will be documented in accordance with the Step 14 prompt instructions).*

