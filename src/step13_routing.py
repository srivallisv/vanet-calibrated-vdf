"""
Step 13: Routing Environment, DQN Routers, and Baseline Routers (R1-R5).

Implements:
- Calibrated empirical 512 B data-frame reception model P(rx | true distance) (Decision D13.1)
- Replay environment with fixed topology per journey (Decision D9)
- Candidate filtering with active D12.1 blacklist
- Routers:
  * R1: Greedy geographic forwarding (base paper baseline)
  * R2: Trust-greedy forwarding (trust maximization among progress candidates)
  * R3: Base DQN (9-value state, base reward, Sybil trust only, terminal reward)
  * R4: Proposed DQN (11-value state, E39 security risk, E40 reward, joint trust, terminal reward)
  * R5: External DRL secure forwarding baseline (Liu et al., Sensors 2023, 23(3):1204)
- Metric accounting: PDR, BAR, DER (Equation E44), delay, hops
"""

from pathlib import Path
import json
import math
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
import tensorflow as tf
from tensorflow.keras import layers, models, optimizers, losses

from src.config_loader import load_config

DATA_DIR = Path("data")
LOGS_DIR = Path("logs")
MODELS_DIR = Path("models")
RESULTS_DIR = Path("results")
CAL_FILE = DATA_DIR / "calibration_constants.json"


# ============================================================================
# 1. Empirical Data-Frame Reception Model (Decision D13.1)
# ============================================================================
class DataFrameSuccessModel:
    """Empirical 512 B data-frame reception probability model P(rx | true distance)."""

    def __init__(self, cal_path: Path = CAL_FILE):
        with open(cal_path, "r", encoding="utf-8") as f:
            cal = json.load(f)
        p_rx_curve = cal.get("data_frame_p_rx_curve")
        if not p_rx_curve:
            raise ValueError(f"Missing 'data_frame_p_rx_curve' in {cal_path}")

        self.dist_knots = np.array(p_rx_curve["dist_knots"], dtype=np.float32)
        self.p_rx_knots = np.array(p_rx_curve["p_rx_knots"], dtype=np.float32)

    def predict_p_rx(self, true_dist_m: float) -> float:
        """Return empirical P(rx | true distance) via linear knot interpolation."""
        if true_dist_m <= self.dist_knots[0]:
            return float(self.p_rx_knots[0])
        if true_dist_m >= self.dist_knots[-1]:
            return 0.0
        return float(np.interp(true_dist_m, self.dist_knots, self.p_rx_knots))

    def sample_rx(self, true_dist_m: float, rng: np.random.Generator) -> bool:
        """Sample binary frame reception over the air."""
        p = self.predict_p_rx(true_dist_m)
        return bool(rng.random() < p)


# ============================================================================
# 2. Replay Environment & Topology Snapshots (Decision D9)
# ============================================================================
class ReplayRunCache:
    """Pre-loaded cached data for a single simulation run for fast replay access."""

    def __init__(self, run_id: str, data_dir: Path = DATA_DIR, logs_dir: Path = LOGS_DIR):
        self.run_id = run_id
        pq_path = data_dir / f"{run_id}.parquet"
        if not pq_path.is_file():
            raise FileNotFoundError(f"Missing dataset parquet: {pq_path}")

        # Columns to load from parquet
        cols = [
            "t",
            "identity_id",
            "phys_id",
            "claimed_x",
            "claimed_y",
            "claimed_speed",
            "rsu_density",
            "fw_FR",
            "fw_DD",
            "bh_score",
            "trust",
            "blacklisted",
            "y_bh",
            "p_drop",
            "P_S",
        ]
        self.df_pq = pd.read_parquet(pq_path, columns=cols)

        # Handle clean runs without Step 12 predictions
        if self.df_pq["blacklisted"].isna().all():
            self.df_pq["blacklisted"] = 0
            self.df_pq["trust"] = 1.0
            self.df_pq["bh_score"] = 0.0
            self.df_pq["y_bh"] = 0
            self.df_pq["p_drop"] = 0.0
            self.df_pq["P_S"] = 0.0
        else:
            self.df_pq["blacklisted"] = self.df_pq["blacklisted"].fillna(0).astype(int)
            self.df_pq["trust"] = self.df_pq["trust"].fillna(1.0).astype(float)
            self.df_pq["bh_score"] = self.df_pq["bh_score"].fillna(0.0).astype(float)
            self.df_pq["y_bh"] = self.df_pq["y_bh"].fillna(0).astype(int)
            self.df_pq["p_drop"] = self.df_pq["p_drop"].fillna(0.0).astype(float)
            self.df_pq["P_S"] = self.df_pq["P_S"].fillna(0.0).astype(float)

        # Load true physical vehicle positions
        tp_path = logs_dir / run_id / "true_positions.csv"
        df_tp = pd.read_csv(tp_path, usecols=["t", "phys_id", "true_x", "true_y"])
        self.pos_map: Dict[int, Tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
        for phys, grp in df_tp.groupby("phys_id"):
            times = grp["t"].values
            xs = grp["true_x"].values
            ys = grp["true_y"].values
            order = np.argsort(times)
            self.pos_map[int(phys)] = (times[order], xs[order], ys[order])

        # Load observable forwarding records for 60s rolling PDR
        hops_path = logs_dir / run_id / "hops.csv"
        df_hops = pd.read_csv(hops_path, usecols=["t_send", "next_hop_identity", "forwarded", "is_dest"])
        # Non-destination hops with observable outcome
        df_hops_fwd = df_hops[df_hops["is_dest"] == 0].copy()
        df_hops_fwd["fwd"] = pd.to_numeric(df_hops_fwd["forwarded"], errors="coerce").fillna(0).astype(int)
        self.hops_t = df_hops_fwd["t_send"].values
        self.hops_id = df_hops_fwd["next_hop_identity"].values
        self.hops_fwd = df_hops_fwd["fwd"].values


class TopologySnapshot:
    """Frozen graph topology at time t_snap (Decision D9)."""

    def __init__(self, cache: ReplayRunCache, t_snap: float, area_diag: float = 1414.21356):
        self.t_snap = t_snap
        self.area_diag = area_diag

        # Active identities in [t_snap - 2.0, t_snap]
        sub = cache.df_pq[(cache.df_pq["t"] >= t_snap - 2.0) & (cache.df_pq["t"] <= t_snap)]
        if len(sub) == 0:
            # Fallback to closest beacon
            idx_closest = (cache.df_pq["t"] - t_snap).abs().argsort()[:50]
            sub = cache.df_pq.iloc[idx_closest]

        self.active_df = sub.sort_values("t").groupby("identity_id").last().reset_index()
        self.n_nodes = len(self.active_df)

        # True physical positions (for channel reception and physical distance check)
        txs = np.zeros(self.n_nodes, dtype=np.float32)
        tys = np.zeros(self.n_nodes, dtype=np.float32)
        for i, phys in enumerate(self.active_df["phys_id"].values):
            if phys in cache.pos_map:
                ts, xs, ys = cache.pos_map[phys]
                txs[i] = np.interp(t_snap, ts, xs)
                tys[i] = np.interp(t_snap, ts, ys)
            else:
                txs[i] = self.active_df.loc[i, "claimed_x"]
                tys[i] = self.active_df.loc[i, "claimed_y"]

        self.true_x = txs
        self.true_y = tys

        # True physical pairwise distance matrix
        self.true_dist = np.hypot(txs[:, None] - txs[None, :], tys[:, None] - tys[None, :])

        # Claimed coordinates and claimed distance matrix
        cxs = self.active_df["claimed_x"].values.astype(np.float32)
        cys = self.active_df["claimed_y"].values.astype(np.float32)
        self.claimed_x = cxs
        self.claimed_y = cys
        self.claimed_dist = np.hypot(cxs[:, None] - cxs[None, :], cys[:, None] - cys[None, :])

        # Physical transmission range adjacency (<= 300.0 m true distance)
        self.adj = (self.true_dist <= 300.0) & ~np.eye(self.n_nodes, dtype=bool)

        # Observable delivery ratio PDR_n over [t_snap - 60.0, t_snap - 1.0]
        # (respecting 1.0 s overhearing reporting delay)
        t_min = t_snap - 60.0
        t_max = t_snap - 1.0
        mask = (cache.hops_t >= t_min) & (cache.hops_t <= t_max)
        sub_hops_id = cache.hops_id[mask]
        sub_hops_fwd = cache.hops_fwd[mask]

        fwd_counts: Dict[str, int] = {}
        total_counts: Dict[str, int] = {}
        for hid, f in zip(sub_hops_id, sub_hops_fwd):
            total_counts[hid] = total_counts.get(hid, 0) + 1
            if f == 1:
                fwd_counts[hid] = fwd_counts.get(hid, 0) + 1

        # Compute smoothed PDR_n = (F_n + 1) / (N_n + 1) -> 1.0 when unobserved
        pdr_vals = np.ones(self.n_nodes, dtype=np.float32)
        for i, ident in enumerate(self.active_df["identity_id"].values):
            tot = total_counts.get(ident, 0)
            if tot > 0:
                fwd = fwd_counts.get(ident, 0)
                pdr_vals[i] = float(fwd + 1) / float(tot + 1)
        self.pdr = pdr_vals

        # Sybil-only trust: Trust_S updated with 1 - P_S
        ps_vals = self.active_df["P_S"].values.astype(np.float32)
        self.trust_s = np.clip(1.0 - ps_vals, 0.0, 1.0)


# ============================================================================
# 3. Router Feature Extractors
# ============================================================================
def extract_candidate_states(
    snap: TopologySnapshot,
    curr_idx: int,
    dst_idx: int,
    candidates: List[int],
) -> Dict[str, np.ndarray]:
    """
    Extract candidate feature vectors for R3 (9 values), R4 (11 values), and R5 (4 values).
    All features scaled to [0, 1].
    """
    k = len(candidates)
    if k == 0:
        return {"r3": np.zeros((0, 9), dtype=np.float32), "r4": np.zeros((0, 11), dtype=np.float32), "r5": np.zeros((0, 4), dtype=np.float32)}

    cand_arr = np.array(candidates, dtype=int)

    # 1. Claimed distance to candidate / 300.0 m
    dist_cand_norm = np.clip(snap.claimed_dist[curr_idx, cand_arr] / 300.0, 0.0, 1.0)

    # 2. Claimed distance from candidate to destination / area diagonal
    dist_dst_norm = np.clip(snap.claimed_dist[cand_arr, dst_idx] / snap.area_diag, 0.0, 1.0)

    # 3. Delivery ratio PDR_n of candidate over last 60 s
    pdr_n = np.clip(snap.pdr[cand_arr], 0.0, 1.0)

    # 4. Link quality LQ_n proxy from claimed distance
    lq_n = np.clip(1.0 - (snap.claimed_dist[curr_idx, cand_arr] / 300.0), 0.0, 1.0)

    # 5. Normalized delay: relay delay deviation fw_DD
    delay_norm_n = np.clip(snap.active_df.loc[cand_arr, "fw_DD"].values.astype(np.float32), 0.0, 1.0)

    # 6. Normalized density around candidate
    density_norm = np.clip(snap.active_df.loc[cand_arr, "rsu_density"].values.astype(np.float32), 0.0, 1.0)

    # 7. Claimed speed / 13.9 m/s
    speed_norm = np.clip(snap.active_df.loc[cand_arr, "claimed_speed"].values.astype(np.float32) / 13.9, 0.0, 1.0)

    # 8. Blacklist flag BL_n
    bl_n = snap.active_df.loc[cand_arr, "blacklisted"].values.astype(np.float32)

    # 9. Trust scores: Sybil trust for R3, Joint trust (E38) for R4
    trust_s_n = np.clip(snap.trust_s[cand_arr], 0.0, 1.0)
    trust_mal_n = np.clip(snap.active_df.loc[cand_arr, "trust"].values.astype(np.float32), 0.0, 1.0)

    # 10. Forwarding ratio fw_FR (for R4)
    fr_n = np.clip(snap.active_df.loc[cand_arr, "fw_FR"].values.astype(np.float32), 0.0, 1.0)

    # 11. Black-hole score bh_score (for R4)
    bh_score_n = np.clip(snap.active_df.loc[cand_arr, "bh_score"].values.astype(np.float32), 0.0, 1.0)

    # Destination indicator (for R5)
    is_dest = (cand_arr == dst_idx).astype(np.float32)

    # Build matrix for R3: 9 features
    r3_mat = np.column_stack(
        [dist_cand_norm, dist_dst_norm, pdr_n, lq_n, delay_norm_n, density_norm, speed_norm, bl_n, trust_s_n]
    ).astype(np.float32)

    # Build matrix for R4: 11 features
    r4_mat = np.column_stack(
        [
            dist_cand_norm,
            dist_dst_norm,
            pdr_n,
            lq_n,
            delay_norm_n,
            density_norm,
            speed_norm,
            bl_n,
            trust_mal_n,
            fr_n,
            bh_score_n,
        ]
    ).astype(np.float32)

    # Build matrix for R5 (Liu et al. 2023): 4 features
    r5_mat = np.column_stack([delay_norm_n, dist_dst_norm, is_dest, bl_n]).astype(np.float32)

    return {"r3": r3_mat, "r4": r4_mat, "r5": r5_mat}


# ============================================================================
# 4. Neural Network Q-Models & Fast Forward Passes
# ============================================================================
def build_q_model(input_dim: int) -> models.Model:
    """Build Feedforward Q-network with 2 hidden layers of 64 units."""
    inp = layers.Input(shape=(input_dim,))
    x = layers.Dense(64, activation="relu")(inp)
    x = layers.Dense(64, activation="relu")(x)
    out = layers.Dense(1, activation=None)(x)
    return models.Model(inputs=inp, outputs=out)


class FastQEvaluator:
    """Ultra-fast NumPy forward evaluation using extracted model weights."""

    def __init__(self, model: models.Model):
        self.w1, self.b1, self.w2, self.b2, self.w3, self.b3 = model.get_weights()

    def predict_scores(self, x: np.ndarray) -> np.ndarray:
        """Evaluate Q-values for candidate state matrix (K x D)."""
        h1 = np.maximum(0.0, x @ self.w1 + self.b1)
        h2 = np.maximum(0.0, h1 @ self.w2 + self.b2)
        q = (h2 @ self.w3 + self.b3).flatten()
        return q


# ============================================================================
# 5. Replay Buffer for DQN
# ============================================================================
class ReplayBuffer:
    """Fixed-capacity circular replay buffer for DQN transitions."""

    def __init__(self, capacity: int = 20000):
        self.capacity = capacity
        self.buffer: List[Tuple[np.ndarray, float, Optional[np.ndarray], bool]] = []
        self.pos = 0

    def push(
        self,
        state: np.ndarray,
        reward: float,
        next_candidate_states: Optional[np.ndarray],
        done: bool,
    ):
        transition = (state, reward, next_candidate_states, done)
        if len(self.buffer) < self.capacity:
            self.buffer.append(transition)
        else:
            self.buffer[self.pos] = transition
        self.pos = (self.pos + 1) % self.capacity

    def sample(self, batch_size: int, rng: np.random.Generator) -> List[Any]:
        indices = rng.choice(len(self.buffer), size=batch_size, replace=False)
        return [self.buffer[i] for i in indices]

    def __len__(self) -> int:
        return len(self.buffer)


# ============================================================================
# 6. Journey Simulation Function
# ============================================================================
def simulate_journey(
    snap: TopologySnapshot,
    src_idx: int,
    dst_idx: int,
    router_name: str,
    success_model: DataFrameSuccessModel,
    rng: np.random.Generator,
    dqn_evaluator: Optional[FastQEvaluator] = None,
    q_network: Optional[models.Model] = None,
    epsilon: float = 0.0,
    training_recorder: Optional[List[Any]] = None,
) -> Dict[str, Any]:
    """
    Execute a single journey from src_idx to dst_idx across fixed snapshot snap.
    Returns journey trace and outcome metrics.
    """
    curr = src_idx
    route_indices = [curr]
    route_identities = [snap.active_df.loc[curr, "identity_id"]]
    outcome = "hop_cap"
    hops = 0
    total_delay = 0.0
    passed_blackhole = 0
    passed_blacklisted = 0
    passed_unblacklisted_bh = 0

    # Initial check on source
    if snap.active_df.loc[curr, "y_bh"] == 1:
        passed_blackhole = 1
        if snap.active_df.loc[curr, "blacklisted"] == 0:
            passed_unblacklisted_bh = 1
    if snap.active_df.loc[curr, "blacklisted"] == 1:
        passed_blacklisted = 1

    for hop in range(1, 16):
        # 1. Neighbor set: nodes within 300 m physical distance
        nbrs = [n for n in range(snap.n_nodes) if n != curr and snap.adj[curr, n]]

        # 2. Candidate filtering: non-blacklisted neighbors (D12.1 rule)
        cands = [n for n in nbrs if snap.active_df.loc[n, "blacklisted"] == 0]

        # 3. Progress candidates (claimed distance to destination strictly decreases)
        curr_dist_dst = snap.claimed_dist[curr, dst_idx]
        prog_cands = [n for n in cands if snap.claimed_dist[n, dst_idx] < curr_dist_dst]

        if len(prog_cands) > 0:
            pool = prog_cands
        elif len(cands) > 0:
            pool = cands  # Fallback: non-blacklisted without progress
        else:
            outcome = "no_route"
            total_delay += 0.30  # Timeout
            if training_recorder is not None:
                training_recorder.append(("terminal", -1.0, None, True))
            break

        # 4. Action Selection according to router policy
        chosen_cand = None
        cand_state_chosen = None

        if router_name == "R1_Greedy":
            # Pick candidate minimizing claimed distance to destination
            chosen_cand = min(pool, key=lambda n: snap.claimed_dist[n, dst_idx])

        elif router_name == "R2_TrustGreedy":
            # Pick candidate maximizing sequential trust (tie-break by closest to destination)
            chosen_cand = max(pool, key=lambda n: (snap.active_df.loc[n, "trust"], -snap.claimed_dist[n, dst_idx]))

        elif router_name in ["R3_BaseDQN", "R4_ProposedDQN", "R5_Liu2023"]:
            # Extract state matrix
            states = extract_candidate_states(snap, curr, dst_idx, pool)
            key = "r3" if router_name == "R3_BaseDQN" else ("r4" if router_name == "R4_ProposedDQN" else "r5")
            state_mat = states[key]

            # Epsilon-greedy exploration during training
            if epsilon > 0.0 and rng.random() < epsilon:
                pick_idx = int(rng.integers(len(pool)))
            else:
                if dqn_evaluator is not None:
                    q_vals = dqn_evaluator.predict_scores(state_mat)
                elif q_network is not None:
                    q_vals = q_network(state_mat, training=False).numpy().flatten()
                else:
                    raise ValueError("No Q-network or evaluator provided for DQN router")
                pick_idx = int(np.argmax(q_vals))

            chosen_cand = pool[pick_idx]
            cand_state_chosen = state_mat[pick_idx]

        # 5. Calculate hop reward components
        hop_reward = 0.0
        pdr_v = snap.pdr[chosen_cand]
        delay_v = snap.active_df.loc[chosen_cand, "fw_DD"]
        bl_v = float(snap.active_df.loc[chosen_cand, "blacklisted"])

        if router_name == "R3_BaseDQN":
            trust_s = snap.trust_s[chosen_cand]
            base_risk = max(bl_v, 1.0 - trust_s)
            hop_reward = 0.40 * pdr_v - 0.25 * delay_v - 0.15 - 0.20 * base_risk

        elif router_name == "R4_ProposedDQN":
            trust_mal = snap.active_df.loc[chosen_cand, "trust"]
            bh_score = snap.active_df.loc[chosen_cand, "bh_score"]
            sec_risk = max(bl_v, 1.0 - trust_mal, bh_score)  # Equation E39
            hop_reward = 0.40 * pdr_v - 0.25 * delay_v - 0.15 - 0.20 * sec_risk  # Equation E40

        elif router_name == "R5_Liu2023":
            adv = (snap.claimed_dist[curr, dst_idx] - snap.claimed_dist[chosen_cand, dst_idx]) / 300.0
            hop_reward = adv - 0.25 * delay_v - 0.20 * bl_v

        # 6. Physical hop transmission attempt (Decision D13.1)
        true_d = snap.true_dist[curr, chosen_cand]
        rx_success = success_model.sample_rx(true_d, rng)

        hops += 1
        route_indices.append(chosen_cand)
        route_identities.append(snap.active_df.loc[chosen_cand, "identity_id"])

        # Track black-hole exposure
        if snap.active_df.loc[chosen_cand, "y_bh"] == 1:
            passed_blackhole = 1
            if snap.active_df.loc[chosen_cand, "blacklisted"] == 0:
                passed_unblacklisted_bh = 1
        if snap.active_df.loc[chosen_cand, "blacklisted"] == 1:
            passed_blacklisted = 1

        if not rx_success:
            # Channel loss: frame failed over the air
            outcome = "lost_channel"
            total_delay += 0.30  # Timeout
            if training_recorder is not None and cand_state_chosen is not None:
                training_recorder.append((cand_state_chosen, hop_reward - 1.0, None, True))
            break

        # Reached chosen candidate: nominal propagation delay
        total_delay += 0.0006

        # Check if delivered to destination
        if chosen_cand == dst_idx:
            outcome = "delivered"
            if training_recorder is not None and cand_state_chosen is not None:
                training_recorder.append((cand_state_chosen, hop_reward + 1.0, None, True))
            break

        # Check intentional drop by black-hole vehicle
        if snap.active_df.loc[chosen_cand, "y_bh"] == 1:
            p_drop = float(snap.active_df.loc[chosen_cand, "p_drop"])
            if rng.random() < p_drop:
                outcome = "dropped_intentional"
                total_delay += 0.30  # Timeout
                if training_recorder is not None and cand_state_chosen is not None:
                    training_recorder.append((cand_state_chosen, hop_reward - 1.0, None, True))
                break

        # Forwarded by candidate!
        # Next hop candidate set
        next_nbrs = [n for n in range(snap.n_nodes) if n != chosen_cand and snap.adj[chosen_cand, n]]
        next_cands = [n for n in next_nbrs if snap.active_df.loc[n, "blacklisted"] == 0]
        next_prog = [n for n in next_cands if snap.claimed_dist[n, dst_idx] < snap.claimed_dist[chosen_cand, dst_idx]]
        next_pool = next_prog if len(next_prog) > 0 else next_cands

        if len(next_pool) > 0 and router_name in ["R3_BaseDQN", "R4_ProposedDQN", "R5_Liu2023"]:
            next_states = extract_candidate_states(snap, chosen_cand, dst_idx, next_pool)
            key = "r3" if router_name == "R3_BaseDQN" else ("r4" if router_name == "R4_ProposedDQN" else "r5")
            next_state_mat = next_states[key]
        else:
            next_state_mat = None

        if training_recorder is not None and cand_state_chosen is not None:
            training_recorder.append((cand_state_chosen, hop_reward, next_state_mat, False))

        curr = chosen_cand

    if outcome == "hop_cap":
        total_delay += 0.30

    return {
        "router": router_name,
        "outcome": outcome,
        "hops": hops,
        "delay_s": total_delay,
        "passed_blackhole": passed_blackhole,
        "passed_blacklisted": passed_blacklisted,
        "passed_unblacklisted_bh": passed_unblacklisted_bh,
        "delivered": 1 if outcome == "delivered" else 0,
        "route": ";".join(route_identities),
    }

