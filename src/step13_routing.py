"""
Step 13: Routing Environment, DQN Routers, and Baseline Routers (R1, R1b, R2, R2b, R3-base, R3 D12.1, R4, R5).

Implements:
- Calibrated empirical 512 B data-frame reception model P(rx | true distance) (Decision D13.1)
- Replay environment with fixed topology per journey (Decision D9)
- Candidate filtering with active D12.1 blacklist (and Sybil-only for R3-base)
- Routers:
  * R1: Greedy geographic forwarding (pure progress)
  * R1b: Greedy with progress x LQ (network simulator rule, Decision D8.6)
  * R2: Trust-greedy forwarding (trust maximization among progress candidates)
  * R2b: Trust filter (trust >= 0.5) + progress x LQ
  * R3_Base_NoBH: Base DQN (V0 ablation: Sybil-only blacklist and trust, no BH evidence)
  * R3_D12_1_Filter: Base DQN with D12.1 candidate filtering
  * R4_ProposedDQN: Proposed DQN (11-value state, E39 risk, E40 reward, joint trust)
  * R5_Liu2023: External DRL secure forwarding baseline (Liu et al., Sensors 2023, 23(3):1204)
- Metric accounting: PDR, BAR, DER (Equation E44), delay, hops, relay-only blacklisting, decision-level dilemma choices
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
_TAU_S = None


def tau_s_from_thresholds() -> float:
    """Sybil threshold tau_S tuned on validation by Step 12 (models/thresholds.json)."""
    global _TAU_S
    if _TAU_S is None:
        th = Path(__file__).resolve().parent.parent / "models" / "thresholds.json"
        _TAU_S = float(json.load(open(th))["sybil"]["tau_S"])
    return _TAU_S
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
            "P_B",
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
            self.df_pq["P_B"] = 0.0
            self.df_pq["bl_sybil"] = 0
            self.df_pq["trust_s"] = 1.0
        else:
            self.df_pq["blacklisted"] = self.df_pq["blacklisted"].fillna(0).astype(int)
            self.df_pq["trust"] = self.df_pq["trust"].fillna(1.0).astype(float)
            self.df_pq["bh_score"] = self.df_pq["bh_score"].fillna(0.0).astype(float)
            self.df_pq["y_bh"] = self.df_pq["y_bh"].fillna(0).astype(int)
            self.df_pq["p_drop"] = self.df_pq["p_drop"].fillna(0.0).astype(float)
            self.df_pq["P_S"] = self.df_pq["P_S"].fillna(0.0).astype(float)
            self.df_pq["P_B"] = self.df_pq["P_B"].fillna(0.0).astype(float)

            # Ensure chronological order
            self.df_pq = self.df_pq.sort_values("t").reset_index(drop=True)

            # Persistent Sybil-only blacklist (tau_S from models/thresholds.json; D17.1: no hard-coded value)
            s_hit = (self.df_pq["P_S"] >= tau_s_from_thresholds()).astype(int)
            self.df_pq["bl_sybil"] = s_hit.groupby(self.df_pq["identity_id"]).cummax()

            # Sequential Sybil-only trust (Equation E38 with P_S only)
            trust_s = np.ones(len(self.df_pq), dtype=np.float32)
            for ident, grp in self.df_pq.groupby("identity_id", sort=False):
                t_val = 1.0
                for idx, ps in zip(grp.index, grp["P_S"].values):
                    t_val = 0.7 * t_val + 0.3 * (1.0 - ps)
                    trust_s[idx] = t_val
            self.df_pq["trust_s"] = trust_s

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

        pdr_vals = np.ones(self.n_nodes, dtype=np.float32)
        for i, ident in enumerate(self.active_df["identity_id"].values):
            tot = total_counts.get(ident, 0)
            if tot > 0:
                fwd = fwd_counts.get(ident, 0)
                pdr_vals[i] = float(fwd + 1) / float(tot + 1)
        self.pdr = pdr_vals

        # Sybil-only trust from sequential E38 update
        self.trust_s = self.active_df["trust_s"].values.astype(np.float32)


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
    Extract candidate feature vectors for:
    - r3_base: 9 features using bl_sybil and trust_s
    - r3: 9 features using active blacklisted and trust_s
    - r4: 11 features using active blacklisted, trust, fw_FR, and bh_score
    - r5: 4 features (delay, dist_dst, is_dest, active blacklisted)
    """
    k = len(candidates)
    if k == 0:
        return {
            "r3_base": np.zeros((0, 9), dtype=np.float32),
            "r3": np.zeros((0, 9), dtype=np.float32),
            "r4": np.zeros((0, 11), dtype=np.float32),
            "r4_pb": np.zeros((0, 11), dtype=np.float32),
            "r5": np.zeros((0, 4), dtype=np.float32),
        }

    cand_arr = np.array(candidates, dtype=int)

    dist_cand_norm = np.clip(snap.claimed_dist[curr_idx, cand_arr] / 300.0, 0.0, 1.0)
    dist_dst_norm = np.clip(snap.claimed_dist[cand_arr, dst_idx] / snap.area_diag, 0.0, 1.0)
    pdr_n = np.clip(snap.pdr[cand_arr], 0.0, 1.0)
    lq_n = np.clip(1.0 - (snap.claimed_dist[curr_idx, cand_arr] / 300.0), 0.0, 1.0)
    delay_norm_n = np.clip(snap.active_df.loc[cand_arr, "fw_DD"].values.astype(np.float32), 0.0, 1.0)
    density_norm = np.clip(snap.active_df.loc[cand_arr, "rsu_density"].values.astype(np.float32), 0.0, 1.0)
    speed_norm = np.clip(snap.active_df.loc[cand_arr, "claimed_speed"].values.astype(np.float32) / 13.9, 0.0, 1.0)

    # Active blacklist vs Sybil-only blacklist
    bl_n = snap.active_df.loc[cand_arr, "blacklisted"].values.astype(np.float32)
    bl_sybil_n = snap.active_df.loc[cand_arr, "bl_sybil"].values.astype(np.float32)

    trust_s_n = np.clip(snap.trust_s[cand_arr], 0.0, 1.0)
    trust_mal_n = np.clip(snap.active_df.loc[cand_arr, "trust"].values.astype(np.float32), 0.0, 1.0)
    fr_n = np.clip(snap.active_df.loc[cand_arr, "fw_FR"].values.astype(np.float32), 0.0, 1.0)
    bh_score_n = np.clip(snap.active_df.loc[cand_arr, "bh_score"].values.astype(np.float32), 0.0, 1.0)
    p_s_n = np.clip(snap.active_df.loc[cand_arr, "P_S"].values.astype(np.float32), 0.0, 1.0)
    p_b_n = np.clip(snap.active_df.loc[cand_arr, "P_B"].values.astype(np.float32), 0.0, 1.0)
    is_dest = (cand_arr == dst_idx).astype(np.float32)

    r3_base_mat = np.column_stack(
        [dist_cand_norm, dist_dst_norm, pdr_n, lq_n, delay_norm_n, density_norm, speed_norm, bl_sybil_n, trust_s_n]
    ).astype(np.float32)

    r3_mat = np.column_stack(
        [dist_cand_norm, dist_dst_norm, pdr_n, lq_n, delay_norm_n, density_norm, speed_norm, bl_n, trust_s_n]
    ).astype(np.float32)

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

    r4_pb_mat = np.column_stack(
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
            p_s_n,
            p_b_n,
        ]
    ).astype(np.float32)

    r5_mat = np.column_stack([delay_norm_n, dist_dst_norm, is_dest, bl_n]).astype(np.float32)

    return {"r3_base": r3_base_mat, "r3": r3_mat, "r4": r4_mat, "r4_pb": r4_pb_mat, "r5": r5_mat}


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
    risk_weight: float = 0.20,
    diagnostic_recorder: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Execute a single journey from src_idx to dst_idx across fixed snapshot snap.
    Returns journey trace and outcome metrics.
    Relay statistics strictly exclude source and destination (Item 1).
    """
    curr = src_idx
    route_indices = [curr]
    route_identities = [snap.active_df.loc[curr, "identity_id"]]
    outcome = "hop_cap"
    total_delay = 0.0

    # Relay-only metrics (excluding source and destination)
    relay_hops = 0
    relay_blacklisted_hops = 0
    passed_blackhole = 0
    passed_blacklisted = 0
    passed_unblacklisted_bh = 0
    intentional_drops = 0

    for hop in range(1, 16):
        # 1. Neighbor set: nodes within 300 m physical distance
        nbrs = [n for n in range(snap.n_nodes) if n != curr and snap.adj[curr, n]]

        # 2. Candidate filtering
        # R3_Base_NoBH uses Sybil-only blacklist; all other routers use D12.1 blacklist
        if router_name == "R3_Base_NoBH":
            cands = [n for n in nbrs if snap.active_df.loc[n, "bl_sybil"] == 0]
        else:
            cands = [n for n in nbrs if snap.active_df.loc[n, "blacklisted"] == 0]

        # 3. Progress candidates (claimed distance to destination strictly decreases)
        curr_dist_dst = snap.claimed_dist[curr, dst_idx]
        prog_cands = [n for n in cands if snap.claimed_dist[n, dst_idx] < curr_dist_dst]

        if len(prog_cands) > 0:
            pool = prog_cands
        elif len(cands) > 0:
            pool = cands
        else:
            outcome = "no_route"
            total_delay += 0.30
            if training_recorder is not None:
                training_recorder.append(("terminal", -1.0, None, True))
            break

        # Decision-level security dilemma check (Item 3 & Item 5)
        # Check if candidate pool contains at least one unblacklisted black hole
        unbl_bh_in_pool = [n for n in pool if (snap.active_df.loc[n, "y_bh"] == 1 and snap.active_df.loc[n, "blacklisted"] == 0)]
        has_dilemma = len(unbl_bh_in_pool) > 0

        if diagnostic_recorder is not None:
            if has_dilemma:
                diagnostic_recorder["dilemma_hops_count"] = diagnostic_recorder.get("dilemma_hops_count", 0) + 1
            if "feat_stats" in diagnostic_recorder:
                f_stats = diagnostic_recorder["feat_stats"]
                for n in pool:
                    is_bh = bool(snap.active_df.loc[n, "y_bh"] == 1)
                    is_bl = bool(snap.active_df.loc[n, "blacklisted"] == 1)
                    bs = float(snap.active_df.loc[n, "bh_score"])
                    fr = float(snap.active_df.loc[n, "fw_FR"])
                    tr = float(snap.active_df.loc[n, "trust"])
                    target = f_stats["bh"] if is_bh else f_stats["honest"]
                    target["count"] += 1
                    target["sum_bs"] += bs
                    target["sum_sq_bs"] += bs * bs
                    target["sum_fr"] += fr
                    target["sum_sq_fr"] += fr * fr
                    target["sum_tr"] += tr
                    target["sum_sq_tr"] += tr * tr
                    if is_bh and not is_bl:
                        u_target = f_stats["unbl_bh"]
                        u_target["count"] += 1
                        u_target["sum_bs"] += bs
                        u_target["sum_sq_bs"] += bs * bs
                        u_target["sum_fr"] += fr
                        u_target["sum_sq_fr"] += fr * fr
                        u_target["sum_tr"] += tr
                        u_target["sum_sq_tr"] += tr * tr
            elif "candidate_features" in diagnostic_recorder:
                for n in pool:
                    is_bh = int(snap.active_df.loc[n, "y_bh"] == 1)
                    is_bl = int(snap.active_df.loc[n, "blacklisted"] == 1)
                    bs = float(snap.active_df.loc[n, "bh_score"])
                    fr = float(snap.active_df.loc[n, "fw_FR"])
                    tr = float(snap.active_df.loc[n, "trust"])
                    diagnostic_recorder["candidate_features"].append((is_bh, is_bl, bs, fr, tr))
            if "p_b_candidates" in diagnostic_recorder:
                for n in pool:
                    is_bh = int(snap.active_df.loc[n, "y_bh"] == 1)
                    pb = float(snap.active_df.loc[n, "P_B"])
                    diagnostic_recorder["p_b_candidates"].append((is_bh, pb))

        # 4. Action Selection according to router policy
        chosen_cand = None
        cand_state_chosen = None

        if router_name == "R1_Greedy":
            # Pure greedy: minimize claimed distance to destination
            chosen_cand = min(pool, key=lambda n: snap.claimed_dist[n, dst_idx])

        elif router_name == "R1b_ProgressLQ":
            # R1b: Greedy with progress x LQ (network simulator rule, Decision D8.6)
            if dst_idx in pool:
                chosen_cand = dst_idx
            elif len(prog_cands) > 0:
                def score_r1b(n):
                    p = curr_dist_dst - snap.claimed_dist[n, dst_idx]
                    lq = max(0.0, 1.0 - (snap.claimed_dist[curr, n] / 300.0))
                    return p * lq
                chosen_cand = max(prog_cands, key=score_r1b)
            else:
                chosen_cand = min(pool, key=lambda n: snap.claimed_dist[n, dst_idx])

        elif router_name == "R2_TrustGreedy":
            # Pure trust-greedy: maximize sequential trust
            if dst_idx in pool:
                chosen_cand = dst_idx
            else:
                chosen_cand = max(pool, key=lambda n: (snap.active_df.loc[n, "trust"], -snap.claimed_dist[n, dst_idx]))

        elif router_name == "R2b_TrustProgressLQ":
            # R2b: Trust filter (trust >= 0.5) + progress x LQ
            if dst_idx in pool:
                chosen_cand = dst_idx
            else:
                trusted_prog = [n for n in prog_cands if snap.active_df.loc[n, "trust"] >= 0.5]
                cand_pool_r2b = trusted_prog if len(trusted_prog) > 0 else (prog_cands if len(prog_cands) > 0 else pool)
                def score_r2b(n):
                    p = max(0.0, curr_dist_dst - snap.claimed_dist[n, dst_idx])
                    lq = max(0.0, 1.0 - (snap.claimed_dist[curr, n] / 300.0))
                    return p * lq
                chosen_cand = max(cand_pool_r2b, key=score_r2b)

        elif router_name in ["R3_Base_NoBH", "R3_D12_1_Filter", "R4_ProposedDQN", "R4_PB", "R5_Liu2023"]:
            states = extract_candidate_states(snap, curr, dst_idx, pool)
            if router_name == "R3_Base_NoBH":
                key = "r3_base"
            elif router_name == "R3_D12_1_Filter":
                key = "r3"
            elif router_name == "R4_ProposedDQN":
                key = "r4"
            elif router_name == "R4_PB":
                key = "r4_pb"
            else:
                key = "r5"
            state_mat = states[key]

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

        # Check if chosen candidate fell into the black hole dilemma
        if diagnostic_recorder is not None and has_dilemma:
            if snap.active_df.loc[chosen_cand, "y_bh"] == 1:
                diagnostic_recorder["dilemma_chose_bh_count"] = diagnostic_recorder.get("dilemma_chose_bh_count", 0) + 1

        # 5. Calculate hop reward components
        hop_reward = 0.0
        pdr_v = snap.pdr[chosen_cand]
        delay_v = snap.active_df.loc[chosen_cand, "fw_DD"]

        if router_name == "R3_Base_NoBH":
            bl_sybil = float(snap.active_df.loc[chosen_cand, "bl_sybil"])
            trust_s = snap.trust_s[chosen_cand]
            base_risk = max(bl_sybil, 1.0 - trust_s)
            hop_reward = 0.40 * pdr_v - 0.25 * delay_v - 0.15 - risk_weight * base_risk

        elif router_name == "R3_D12_1_Filter":
            bl_v = float(snap.active_df.loc[chosen_cand, "blacklisted"])
            trust_s = snap.trust_s[chosen_cand]
            base_risk = max(bl_v, 1.0 - trust_s)
            hop_reward = 0.40 * pdr_v - 0.25 * delay_v - 0.15 - risk_weight * base_risk

        elif router_name == "R4_ProposedDQN":
            bl_v = float(snap.active_df.loc[chosen_cand, "blacklisted"])
            trust_mal = snap.active_df.loc[chosen_cand, "trust"]
            bh_score = snap.active_df.loc[chosen_cand, "bh_score"]
            sec_risk = max(bl_v, 1.0 - trust_mal, bh_score)  # Equation E39
            hop_reward = 0.40 * pdr_v - 0.25 * delay_v - 0.15 - risk_weight * sec_risk  # Equation E40

        elif router_name == "R4_PB":
            bl_v = float(snap.active_df.loc[chosen_cand, "blacklisted"])
            trust_mal = snap.active_df.loc[chosen_cand, "trust"]
            p_b_val = float(snap.active_df.loc[chosen_cand, "P_B"])
            sec_risk = max(bl_v, 1.0 - trust_mal, p_b_val)  # Risk with P_B
            hop_reward = 0.40 * pdr_v - 0.25 * delay_v - 0.15 - risk_weight * sec_risk

        elif router_name == "R5_Liu2023":
            bl_v = float(snap.active_df.loc[chosen_cand, "blacklisted"])
            adv = (snap.claimed_dist[curr, dst_idx] - snap.claimed_dist[chosen_cand, dst_idx]) / 300.0
            hop_reward = adv - 0.25 * delay_v - risk_weight * bl_v

        # 6. Physical hop transmission attempt (Decision D13.1)
        true_d = snap.true_dist[curr, chosen_cand]
        rx_success = success_model.sample_rx(true_d, rng)

        # Track channel loss by distance bin (Item 3)
        if diagnostic_recorder is not None and "attempts_by_bin" in diagnostic_recorder:
            bin_idx = min(5, int(true_d // 50.0))
            diagnostic_recorder["attempts_by_bin"][bin_idx] += 1
            if not rx_success:
                diagnostic_recorder["losses_by_bin"][bin_idx] += 1

        route_indices.append(chosen_cand)
        route_identities.append(snap.active_df.loc[chosen_cand, "identity_id"])

        # Relay accounting strictly for intermediate forwarders (excluding destination)
        if chosen_cand != dst_idx:
            relay_hops += 1
            if snap.active_df.loc[chosen_cand, "blacklisted"] == 1:
                relay_blacklisted_hops += 1
                passed_blacklisted = 1
            if snap.active_df.loc[chosen_cand, "y_bh"] == 1:
                passed_blackhole = 1
                if snap.active_df.loc[chosen_cand, "blacklisted"] == 0:
                    passed_unblacklisted_bh = 1

        if not rx_success:
            outcome = "lost_channel"
            total_delay += 0.30
            if training_recorder is not None and cand_state_chosen is not None:
                training_recorder.append((cand_state_chosen, hop_reward - 1.0, None, True))
            break

        total_delay += 0.0006

        if chosen_cand == dst_idx:
            outcome = "delivered"
            if training_recorder is not None and cand_state_chosen is not None:
                training_recorder.append((cand_state_chosen, hop_reward + 1.0, None, True))
            break

        # Intentional drop by black-hole vehicle
        if snap.active_df.loc[chosen_cand, "y_bh"] == 1:
            p_drop = float(snap.active_df.loc[chosen_cand, "p_drop"])
            if rng.random() < p_drop:
                outcome = "dropped_intentional"
                intentional_drops += 1
                total_delay += 0.30
                if training_recorder is not None and cand_state_chosen is not None:
                    training_recorder.append((cand_state_chosen, hop_reward - 1.0, None, True))
                break

        # Forwarded by candidate!
        # Next hop candidate set
        next_nbrs = [n for n in range(snap.n_nodes) if n != chosen_cand and snap.adj[chosen_cand, n]]
        if router_name == "R3_Base_NoBH":
            next_cands = [n for n in next_nbrs if snap.active_df.loc[n, "bl_sybil"] == 0]
        else:
            next_cands = [n for n in next_nbrs if snap.active_df.loc[n, "blacklisted"] == 0]

        next_prog = [n for n in next_cands if snap.claimed_dist[n, dst_idx] < snap.claimed_dist[chosen_cand, dst_idx]]
        next_pool = next_prog if len(next_prog) > 0 else next_cands

        if len(next_pool) > 0 and router_name in ["R3_Base_NoBH", "R3_D12_1_Filter", "R4_ProposedDQN", "R4_PB", "R5_Liu2023"]:
            next_states = extract_candidate_states(snap, chosen_cand, dst_idx, next_pool)
            if router_name == "R3_Base_NoBH":
                key = "r3_base"
            elif router_name == "R3_D12_1_Filter":
                key = "r3"
            elif router_name == "R4_ProposedDQN":
                key = "r4"
            elif router_name == "R4_PB":
                key = "r4_pb"
            else:
                key = "r5"
            next_state_mat = next_states[key]
        else:
            next_state_mat = None

        if training_recorder is not None and cand_state_chosen is not None:
            training_recorder.append((cand_state_chosen, hop_reward, next_state_mat, False))

        curr = chosen_cand

    if outcome == "hop_cap":
        total_delay += 0.30

    total_hops = len(route_indices) - 1

    return {
        "router": router_name,
        "outcome": outcome,
        "hops": total_hops,
        "relay_hops": relay_hops,
        "relay_blacklisted_hops": relay_blacklisted_hops,
        "delay_s": total_delay,
        "passed_blackhole": passed_blackhole,
        "passed_blacklisted": passed_blacklisted,
        "passed_unblacklisted_bh": passed_unblacklisted_bh,
        "intentional_drops": intentional_drops,
        "delivered": 1 if outcome == "delivered" else 0,
        "route": ";".join(route_identities),
    }
