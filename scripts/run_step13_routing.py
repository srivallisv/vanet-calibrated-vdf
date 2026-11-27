"""
Step 13: Full Execution Script for DQN Router Training and Multi-Router Evaluation.

Orchestrates:
1. Training of DQN routers on seeds 1-7 (3,000 episodes each):
   - R3_Base_NoBH: Base DQN with Sybil-only blacklist and Sybil trust (9 inputs)
   - R3_D12_1_Filter: Base DQN with D12.1 blacklist filtering (9 inputs)
   - R4_ProposedDQN: Proposed DQN with joint trust, FR, and BH score (11 inputs)
   - R5_Liu2023: External DRL baseline (Liu et al., Sensors 2023) (4 inputs)
2. Generates learning curves: results/step13_learning_curves.csv and results/step13_learning_curves.png.
3. Evaluates 8 routers on 18 test runs (seeds 8-10 x 6 densities) and 5 clean runs (500 journeys each):
   - R1_Greedy (pure greedy progress)
   - R1b_ProgressLQ (progress x LQ, Decision D8.6)
   - R2_TrustGreedy (trust-greedy)
   - R2b_TrustProgressLQ (trust filter >= 0.5 + progress x LQ)
   - R3_Base_NoBH (base pipeline DQN, Sybil-only blacklist)
   - R3_D12_1_Filter (base DQN with D12.1 blacklist)
   - R4_ProposedDQN (proposed DQN)
   - R5_Liu2023 (Liu et al. 2023 DRL)
4. Logs all journeys to results/journeys.csv with relay-only accounting (excluding source and destination).
5. Produces:
   - results/step13_evaluation.csv
   - results/step13_evaluation.json
   - results/step13_decision_analysis.json (dilemma choice rates, channel loss by distance bin, feature informativeness)
   - results/step13_risk_weight_sensitivity.csv (validation-only sensitivity for w_risk in {0.20, 0.40, 0.60})
"""

import os
import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Set Matplotlib config dir to avoid sandbox permission warnings
os.environ["MPLCONFIGDIR"] = str(PROJECT_ROOT / "results" / ".mpl")

import json
import time
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
import tensorflow as tf
from tensorflow.keras import optimizers, losses, models

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.config_loader import load_config
from src.step13_routing import (
    DATA_DIR,
    LOGS_DIR,
    MODELS_DIR,
    RESULTS_DIR,
    DataFrameSuccessModel,
    ReplayRunCache,
    TopologySnapshot,
    build_q_model,
    FastQEvaluator,
    ReplayBuffer,
    simulate_journey,
)

# Global constants from config
CFG = load_config()
REPRO_CFG = CFG.get("reproducibility", {})
ROUTER_CFG = CFG.get("router", {})

NP_SEED = int(REPRO_CFG.get("numpy_seed", 42))
TF_SEED = int(REPRO_CFG.get("tensorflow_seed", 42))
EPISODES = int(ROUTER_CFG.get("episodes", 3000))
BATCH_SIZE = int(ROUTER_CFG.get("batch_size", 64))
BUFFER_SIZE = int(ROUTER_CFG.get("replay_buffer_size", 20000))
TARGET_UPDATE = int(ROUTER_CFG.get("target_update_steps", 200))
GAMMA = float(ROUTER_CFG.get("gamma", 0.95))
EPS_START = float(ROUTER_CFG.get("epsilon_start", 0.10))
EPS_END = float(ROUTER_CFG.get("epsilon_end", 0.01))
EPS_DECAY = float(ROUTER_CFG.get("epsilon_decay", 0.999))
TEST_JOURNEYS = int(ROUTER_CFG.get("test_journeys", 500))

tf.random.set_seed(TF_SEED)
np.random.seed(NP_SEED)


# ============================================================================
# 1. DQN Trainer
# ============================================================================
def train_dqn_router(
    router_name: str,
    input_dim: int,
    training_snapshots: List[TopologySnapshot],
    success_model: DataFrameSuccessModel,
    rng: np.random.Generator,
    risk_weight: float = 0.20,
    episodes: int = EPISODES,
) -> Tuple[models.Model, pd.DataFrame]:
    """Train a DQN router using replay snapshots from seeds 1-7."""
    print(f"\n--- Training {router_name} ({input_dim} inputs, {episodes} episodes, w_risk={risk_weight}) ---")
    model = build_q_model(input_dim)
    target_model = build_q_model(input_dim)
    target_model.set_weights(model.get_weights())
    fast_target = FastQEvaluator(target_model)
    fast_evaluator = FastQEvaluator(model)

    optimizer = optimizers.Adam(learning_rate=0.001)
    loss_fn = losses.Huber()
    buffer = ReplayBuffer(capacity=BUFFER_SIZE)

    @tf.function
    def train_step(states, targets):
        with tf.GradientTape() as tape:
            preds = model(states, training=True)
            loss = loss_fn(targets, preds)
        grads = tape.gradient(loss, model.trainable_variables)
        optimizer.apply_gradients(zip(grads, model.trainable_variables))
        return loss

    eps = EPS_START
    step_count = 0
    history = []
    t0 = time.time()

    for ep in range(1, episodes + 1):
        # Pick random snapshot
        snap = training_snapshots[int(rng.integers(len(training_snapshots)))]
        # Pick random source and destination with true_dist > 300 m
        valid_pairs = np.argwhere(snap.true_dist > 300.0)
        if len(valid_pairs) == 0:
            continue
        pair = valid_pairs[int(rng.integers(len(valid_pairs)))]
        src, dst = int(pair[0]), int(pair[1])

        transitions: List[Any] = []
        res = simulate_journey(
            snap=snap,
            src_idx=src,
            dst_idx=dst,
            router_name=router_name,
            success_model=success_model,
            rng=rng,
            dqn_evaluator=fast_evaluator,
            epsilon=eps,
            training_recorder=transitions,
            risk_weight=risk_weight,
        )

        # Push transitions to replay buffer
        for trans in transitions:
            buffer.push(trans[0], trans[1], trans[2], trans[3])

        # Decay epsilon
        eps = max(EPS_END, eps * EPS_DECAY)

        # Gradient update if buffer has sufficient samples
        loss_val = 0.0
        if len(buffer) >= BATCH_SIZE:
            batch = buffer.sample(BATCH_SIZE, rng)
            states = np.array([b[0] for b in batch], dtype=np.float32)
            rewards = np.array([b[1] for b in batch], dtype=np.float32)
            dones = np.array([b[3] for b in batch], dtype=bool)

            targets = rewards.copy()
            for i, b in enumerate(batch):
                if not dones[i] and b[2] is not None:
                    # Max Q over next candidate actions (Equation E41)
                    q_next = fast_target.predict_scores(b[2]).max()
                    targets[i] += GAMMA * q_next
            targets = targets[:, None]

            loss_val = float(train_step(states, targets).numpy())
            step_count += 1

            # Update target model every TARGET_UPDATE steps
            if step_count % TARGET_UPDATE == 0:
                target_model.set_weights(model.get_weights())
                fast_target = FastQEvaluator(target_model)
                fast_evaluator = FastQEvaluator(model)

        history.append(
            {
                "episode": ep,
                "router": router_name,
                "delivered": res["delivered"],
                "outcome": res["outcome"],
                "hops": res["hops"],
                "epsilon": eps,
                "loss": loss_val,
            }
        )

        if ep % 1000 == 0 or ep == episodes:
            recent_deliv = np.mean([h["delivered"] for h in history[-100:]])
            print(
                f"  Ep {ep}/{episodes} | Delivery (last 100): {recent_deliv:.3f} | Loss: {loss_val:.4f} | Eps: {eps:.4f} | Time: {time.time()-t0:.1f}s"
            )

    df_hist = pd.DataFrame(history)
    return model, df_hist


# ============================================================================
# 2. Evaluation Runner
# ============================================================================
def evaluate_all_routers(
    models_dict: Dict[str, models.Model],
    test_runs: List[str],
    clean_runs: List[str],
    success_model: DataFrameSuccessModel,
    n_journeys: int = TEST_JOURNEYS,
) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, Any], Dict[str, Any]]:
    """Evaluate all 8 routers across test and clean runs on fixed journey sets."""
    fast_evaluators = {r: FastQEvaluator(m) for r, m in models_dict.items()}
    routers = [
        "R1_Greedy",
        "R1b_ProgressLQ",
        "R2_TrustGreedy",
        "R2b_TrustProgressLQ",
        "R3_Base_NoBH",
        "R3_D12_1_Filter",
        "R4_ProposedDQN",
        "R5_Liu2023",
    ]

    all_runs = test_runs + clean_runs
    print(f"\n--- Evaluating {len(routers)} Routers on {len(all_runs)} runs ({n_journeys} journeys per run) ---")

    # Diagnostic structures for test seeds
    diagnostics_by_router: Dict[str, Dict[str, Any]] = {
        r: {
            "dilemma_hops_count": 0,
            "dilemma_chose_bh_count": 0,
            "total_hops": 0,
            "intentional_drops": 0,
            "total_journeys": 0,
            "attempts_by_bin": [0] * 6,
            "losses_by_bin": [0] * 6,
        }
        for r in routers
    }

    # Running feature statistics across candidates seen at decision time on test seeds
    feat_stats = {
        "honest": {"count": 0, "sum_bs": 0.0, "sum_sq_bs": 0.0, "sum_fr": 0.0, "sum_sq_fr": 0.0, "sum_tr": 0.0, "sum_sq_tr": 0.0},
        "bh": {"count": 0, "sum_bs": 0.0, "sum_sq_bs": 0.0, "sum_fr": 0.0, "sum_sq_fr": 0.0, "sum_tr": 0.0, "sum_sq_tr": 0.0},
        "unbl_bh": {"count": 0, "sum_bs": 0.0, "sum_sq_bs": 0.0, "sum_fr": 0.0, "sum_sq_fr": 0.0, "sum_tr": 0.0, "sum_sq_tr": 0.0},
    }

    journey_rows = []
    t0 = time.time()

    for r_idx, run_id in enumerate(all_runs, 1):
        print(f"[{r_idx}/{len(all_runs)}] Processing run {run_id}...")
        cache = ReplayRunCache(run_id)

        # Parse run metadata
        parts = run_id.split("_")
        seed_val = int(parts[0][1:])
        n_val = int(parts[1][1:])
        mix_val = parts[3]
        scen_val = parts[4]
        if len(parts) > 5 and parts[5].startswith("p") and parts[5][1:].isdigit():
            p_val = float(parts[5][1:]) / 100.0
        else:
            p_val = -1.0  # Mixed p across attacker vehicles (Campaign A)

        is_test_run = seed_val in [8, 9, 10]

        # Sample snapshot times and journey pairs with fixed per-run seed for fairness
        run_rng = np.random.default_rng(10000 + seed_val * 100 + n_val)
        t_snaps = run_rng.uniform(70.0, 580.0, size=n_journeys)

        # Cache snapshots at sampled timestamps (binned to 5s increments to avoid redundant graph builds)
        snap_bins = np.round(t_snaps / 5.0) * 5.0
        unique_snaps = {t: TopologySnapshot(cache, t) for t in np.unique(snap_bins)}

        for j_id in range(1, n_journeys + 1):
            t_bin = snap_bins[j_id - 1]
            snap = unique_snaps[t_bin]

            pairs = np.argwhere(snap.true_dist > 300.0)
            if len(pairs) == 0:
                continue
            pair = pairs[int(run_rng.integers(len(pairs)))]
            src, dst = int(pair[0]), int(pair[1])
            src_ident = snap.active_df.loc[src, "identity_id"]
            dst_ident = snap.active_df.loc[dst, "identity_id"]

            # Evaluate each router on the exact same (src, dst, channel seed)
            for r_name in routers:
                journey_rng = np.random.default_rng(200000 + j_id * 31 + seed_val)
                evaluator = fast_evaluators.get(r_name)

                # Diagnostic recorder active for test seeds
                if is_test_run:
                    diag = diagnostics_by_router[r_name]
                    # Only one router needs to record candidate features to avoid duplicate counts
                    if r_name == "R4_ProposedDQN":
                        diag_rec = {
                            "dilemma_hops_count": diag["dilemma_hops_count"],
                            "dilemma_chose_bh_count": diag["dilemma_chose_bh_count"],
                            "attempts_by_bin": diag["attempts_by_bin"],
                            "losses_by_bin": diag["losses_by_bin"],
                            "feat_stats": feat_stats,
                        }
                    else:
                        diag_rec = {
                            "dilemma_hops_count": diag["dilemma_hops_count"],
                            "dilemma_chose_bh_count": diag["dilemma_chose_bh_count"],
                            "attempts_by_bin": diag["attempts_by_bin"],
                            "losses_by_bin": diag["losses_by_bin"],
                        }
                else:
                    diag_rec = None

                res = simulate_journey(
                    snap=snap,
                    src_idx=src,
                    dst_idx=dst,
                    router_name=r_name,
                    success_model=success_model,
                    rng=journey_rng,
                    dqn_evaluator=evaluator,
                    epsilon=0.0,
                    diagnostic_recorder=diag_rec,
                )

                if is_test_run and diag_rec is not None:
                    diag["dilemma_hops_count"] = diag_rec["dilemma_hops_count"]
                    diag["dilemma_chose_bh_count"] = diag_rec["dilemma_chose_bh_count"]
                    diag["total_hops"] += res["hops"]
                    diag["intentional_drops"] += res["intentional_drops"]
                    diag["total_journeys"] += 1

                journey_rows.append(
                    {
                        "router": r_name,
                        "run_id": run_id,
                        "seed": seed_val,
                        "N": n_val,
                        "mix_id": mix_val,
                        "scenario": scen_val,
                        "p_drop": p_val,
                        "journey_id": j_id,
                        "src_id": src_ident,
                        "dst_id": dst_ident,
                        "route": res["route"],
                        "outcome": res["outcome"],
                        "hops": res["hops"],
                        "relay_hops": res["relay_hops"],
                        "relay_blacklisted_hops": res["relay_blacklisted_hops"],
                        "delay_s": res["delay_s"],
                        "passed_blackhole": res["passed_blackhole"],
                        "passed_blacklisted": res["passed_blacklisted"],
                        "passed_unblacklisted_bh": res["passed_unblacklisted_bh"],
                        "intentional_drops": res["intentional_drops"],
                        "delivered": res["delivered"],
                    }
                )

    print(f"All {len(journey_rows)} journeys simulated in {time.time()-t0:.2f}s.")
    df_journeys = pd.DataFrame(journey_rows)

    # Save journeys.csv
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    journeys_path = RESULTS_DIR / "journeys.csv"
    df_journeys.to_csv(journeys_path, index=False)
    print(f"Saved full journey traces to {journeys_path}")

    # ========================================================================
    # 3. Metric Calculations (PDR, BAR, DER, Delay, Hops)
    # ========================================================================
    df_test = df_journeys[df_journeys["seed"].isin([8, 9, 10])].copy()

    summary_rows = []
    # Group by Router and Density N
    for (r_name, n_val), grp in df_test.groupby(["router", "N"]):
        seed_stats = []
        for s_val, s_grp in grp.groupby("seed"):
            m = len(s_grp)
            pdr = float(s_grp["delivered"].mean())
            der = float(s_grp["passed_blackhole"].mean())

            # Equation E44: BAR = 1 - (relay hops through blacklisted / total relay hops)
            tot_relays = int(s_grp["relay_hops"].sum())
            bl_relays = int(s_grp["relay_blacklisted_hops"].sum())
            bar = 1.0 - (float(bl_relays) / float(tot_relays)) if tot_relays > 0 else 1.0

            deliv_grp = s_grp[s_grp["delivered"] == 1]
            mean_hops = float(deliv_grp["hops"].mean()) if len(deliv_grp) > 0 else 0.0
            mean_delay = float(deliv_grp["delay_s"].mean()) if len(deliv_grp) > 0 else 0.0
            unbl_bh = float(s_grp["passed_unblacklisted_bh"].mean())
            int_drops_per_j = float(s_grp["intentional_drops"].mean())

            seed_stats.append(
                {
                    "pdr": pdr,
                    "der": der,
                    "bar": bar,
                    "hops": mean_hops,
                    "delay": mean_delay,
                    "unbl_bh": unbl_bh,
                    "int_drops_per_j": int_drops_per_j,
                }
            )

        pdrs = [x["pdr"] for x in seed_stats]
        ders = [x["der"] for x in seed_stats]
        bars = [x["bar"] for x in seed_stats]
        hops_list = [x["hops"] for x in seed_stats]
        delays = [x["delay"] for x in seed_stats]
        unbl_bhs = [x["unbl_bh"] for x in seed_stats]
        int_drops = [x["int_drops_per_j"] for x in seed_stats]

        summary_rows.append(
            {
                "router": r_name,
                "N": n_val,
                "pdr_mean": float(np.mean(pdrs)),
                "pdr_std": float(np.std(pdrs, ddof=1)) if len(pdrs) > 1 else 0.0,
                "der_mean": float(np.mean(ders)),
                "der_std": float(np.std(ders, ddof=1)) if len(ders) > 1 else 0.0,
                "bar_mean": float(np.mean(bars)),
                "bar_std": float(np.std(bars, ddof=1)) if len(bars) > 1 else 0.0,
                "hops_mean": float(np.mean(hops_list)),
                "hops_std": float(np.std(hops_list, ddof=1)) if len(hops_list) > 1 else 0.0,
                "delay_mean_s": float(np.mean(delays)),
                "delay_std_s": float(np.std(delays, ddof=1)) if len(delays) > 1 else 0.0,
                "unblacklisted_bh_share": float(np.mean(unbl_bhs)),
                "intentional_drops_per_journey": float(np.mean(int_drops)),
            }
        )

    # Clean runs sanity check
    clean_summary = {}
    df_clean = df_journeys[df_journeys["run_id"].isin(clean_runs)].copy()
    for r_name, grp in df_clean.groupby("router"):
        clean_summary[r_name] = {
            "pdr": float(grp["delivered"].mean()),
            "mean_hops": float(grp[grp["delivered"] == 1]["hops"].mean()) if grp["delivered"].sum() > 0 else 0.0,
            "lost_channel_rate": float((grp["outcome"] == "lost_channel").mean()),
            "no_route_rate": float((grp["outcome"] == "no_route").mean()),
        }

    # Attack effect on R1 in Campaign A
    df_r1_test = df_test[df_test["router"] == "R1_Greedy"]
    r1_attack_effect = {
        "overall_pdr": float(df_r1_test["delivered"].mean()),
        "dropped_intentional_rate": float((df_r1_test["outcome"] == "dropped_intentional").mean()),
        "lost_channel_rate": float((df_r1_test["outcome"] == "lost_channel").mean()),
        "der": float(df_r1_test["passed_blackhole"].mean()),
    }

    df_summary = pd.DataFrame(summary_rows)
    eval_csv_path = RESULTS_DIR / "step13_evaluation.csv"
    df_summary.to_csv(eval_csv_path, index=False)

    eval_json_data = {
        "test_seeds": [8, 9, 10],
        "n_journeys_per_run": n_journeys,
        "clean_runs_sanity": clean_summary,
        "r1_attack_effect": r1_attack_effect,
        "summary": summary_rows,
    }
    eval_json_path = RESULTS_DIR / "step13_evaluation.json"
    with open(eval_json_path, "w", encoding="utf-8") as f:
        json.dump(eval_json_data, f, indent=2)

    # ========================================================================
    # 4. Decision-Level Security & Channel Loss Analysis (Item 3 & Item 5)
    # ========================================================================
    decision_analysis: Dict[str, Any] = {"routers": {}}
    for r_name, d in diagnostics_by_router.items():
        d_hops = d["dilemma_hops_count"]
        d_chose = d["dilemma_chose_bh_count"]
        d_rate = float(d_chose) / float(d_hops) if d_hops > 0 else 0.0

        t_hops = d["total_hops"]
        t_journeys = d["total_journeys"]
        int_drops = d["intentional_drops"]
        drops_per_hop = float(int_drops) / float(t_hops) if t_hops > 0 else 0.0
        drops_per_journey = float(int_drops) / float(t_journeys) if t_journeys > 0 else 0.0

        # Channel loss by distance bin
        bin_labels = ["[0, 50)", "[50, 100)", "[100, 150)", "[150, 200)", "[200, 250)", "[250, 300)"]
        loss_by_bin = {}
        for b_idx in range(6):
            att = d["attempts_by_bin"][b_idx]
            los = d["losses_by_bin"][b_idx]
            l_rate = float(los) / float(att) if att > 0 else 0.0
            loss_by_bin[bin_labels[b_idx]] = {
                "attempts": att,
                "losses": los,
                "loss_rate": l_rate,
            }

        decision_analysis["routers"][r_name] = {
            "dilemma_hops_count": d_hops,
            "dilemma_chose_bh_count": d_chose,
            "dilemma_choice_rate": d_rate,
            "total_hops": t_hops,
            "intentional_drops": int_drops,
            "drops_per_hop": drops_per_hop,
            "drops_per_journey": drops_per_journey,
            "channel_loss_by_distance_bin": loss_by_bin,
        }

    # Feature informativeness summary (Item 5)
    def calc_mean_std(cnt: int, s: float, sq: float) -> Tuple[float, float]:
        if cnt == 0:
            return 0.0, 0.0
        mean = s / cnt
        var = max(0.0, (sq / cnt) - (mean * mean))
        return float(mean), float(np.sqrt(var))

    feat_summary = {}
    for group_key in ["honest", "bh", "unbl_bh"]:
        st = feat_stats[group_key]
        c = st["count"]
        m_bs, std_bs = calc_mean_std(c, st["sum_bs"], st["sum_sq_bs"])
        m_fr, std_fr = calc_mean_std(c, st["sum_fr"], st["sum_sq_fr"])
        m_tr, std_tr = calc_mean_std(c, st["sum_tr"], st["sum_sq_tr"])
        feat_summary[group_key] = {
            "candidate_count": c,
            "bh_score": {"mean": m_bs, "std": std_bs},
            "fw_FR": {"mean": m_fr, "std": std_fr},
            "trust": {"mean": m_tr, "std": std_tr},
        }

    decision_analysis["candidate_feature_informativeness"] = feat_summary

    decision_json_path = RESULTS_DIR / "step13_decision_analysis.json"
    with open(decision_json_path, "w", encoding="utf-8") as f:
        json.dump(decision_analysis, f, indent=2)

    print(f"Saved evaluation summary to {eval_csv_path} and {eval_json_path}")
    print(f"Saved decision-level security analysis to {decision_json_path}")

    return df_journeys, df_summary, eval_json_data, decision_analysis


# ============================================================================
# 4. Validation Risk-Weight Sensitivity Runner (Item 6)
# ============================================================================
def run_validation_sensitivity(
    training_snapshots: List[TopologySnapshot],
    success_model: DataFrameSuccessModel,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """
    Run risk-weight sensitivity strictly on VALIDATION seeds 1-7 for w_risk in {0.20, 0.40, 0.60}.
    Adopt nothing (for exploration and reporting only).
    """
    print("\n" + "=" * 70)
    print("Running Reward Risk-Weight Sensitivity on VALIDATION Seeds 1-7 (Item 6)")
    print("=" * 70)

    # Validation runs across densities from seed 1 (Campaign A)
    val_run_ids = [f"s01_n{n:03d}_r20_m1_aMIX_pMIX" for n in [50, 100, 150, 200, 250, 300]]
    val_caches = [ReplayRunCache(rid) for rid in val_run_ids]

    sensitivity_rows = []

    for w_risk in [0.20, 0.40, 0.60]:
        print(f"\nEvaluating R4 sensitivity with w_risk = {w_risk:.2f}...")
        # Train R4 with w_risk on validation snapshots
        model_w, _ = train_dqn_router(
            router_name="R4_ProposedDQN",
            input_dim=11,
            training_snapshots=training_snapshots,
            success_model=success_model,
            rng=rng,
            risk_weight=w_risk,
            episodes=EPISODES,
        )
        fast_eval_w = FastQEvaluator(model_w)

        # Evaluate across validation runs (500 journeys each)
        for rid, cache in zip(val_run_ids, val_caches):
            parts = rid.split("_")
            n_val = int(parts[1][1:])

            run_rng = np.random.default_rng(50000 + n_val)
            t_snaps = run_rng.uniform(70.0, 580.0, size=500)
            snap_bins = np.round(t_snaps / 5.0) * 5.0
            unique_snaps = {t: TopologySnapshot(cache, t) for t in np.unique(snap_bins)}

            deliv_count = 0
            bh_count = 0
            relays_total = 0
            relays_bl = 0
            deliv_hops = []
            deliv_delay = []
            dilemma_hops = 0
            dilemma_chose_bh = 0
            int_drops = 0

            for j_id in range(1, 501):
                t_bin = snap_bins[j_id - 1]
                snap = unique_snaps[t_bin]
                pairs = np.argwhere(snap.true_dist > 300.0)
                if len(pairs) == 0:
                    continue
                pair = pairs[int(run_rng.integers(len(pairs)))]
                src, dst = int(pair[0]), int(pair[1])

                journey_rng = np.random.default_rng(300000 + j_id * 17 + n_val)
                diag_rec = {"dilemma_hops_count": 0, "dilemma_chose_bh_count": 0}

                res = simulate_journey(
                    snap=snap,
                    src_idx=src,
                    dst_idx=dst,
                    router_name="R4_ProposedDQN",
                    success_model=success_model,
                    rng=journey_rng,
                    dqn_evaluator=fast_eval_w,
                    epsilon=0.0,
                    risk_weight=w_risk,
                    diagnostic_recorder=diag_rec,
                )

                if res["delivered"] == 1:
                    deliv_count += 1
                    deliv_hops.append(res["hops"])
                    deliv_delay.append(res["delay_s"])
                if res["passed_blackhole"] == 1:
                    bh_count += 1
                relays_total += res["relay_hops"]
                relays_bl += res["relay_blacklisted_hops"]
                int_drops += res["intentional_drops"]
                dilemma_hops += diag_rec["dilemma_hops_count"]
                dilemma_chose_bh += diag_rec["dilemma_chose_bh_count"]

            pdr = float(deliv_count) / 500.0
            der = float(bh_count) / 500.0
            bar = 1.0 - (float(relays_bl) / float(relays_total)) if relays_total > 0 else 1.0
            m_hops = float(np.mean(deliv_hops)) if len(deliv_hops) > 0 else 0.0
            m_delay = float(np.mean(deliv_delay)) if len(deliv_delay) > 0 else 0.0
            d_rate = float(dilemma_chose_bh) / float(dilemma_hops) if dilemma_hops > 0 else 0.0

            sensitivity_rows.append(
                {
                    "w_risk": w_risk,
                    "validation_run": rid,
                    "N": n_val,
                    "pdr": pdr,
                    "der": der,
                    "bar": bar,
                    "hops": m_hops,
                    "delay_s": m_delay,
                    "dilemma_hops": dilemma_hops,
                    "dilemma_chose_bh": dilemma_chose_bh,
                    "dilemma_choice_rate": d_rate,
                    "intentional_drops": int_drops,
                }
            )

    df_sens = pd.DataFrame(sensitivity_rows)
    sens_path = RESULTS_DIR / "step13_risk_weight_sensitivity.csv"
    df_sens.to_csv(sens_path, index=False)
    print(f"Saved validation risk-weight sensitivity to {sens_path}")
    return df_sens


# ============================================================================
# 5. Main Pipeline Execution
# ============================================================================
def main():
    print("=" * 70)
    print("Starting Step 13: Routing Environment & Multi-Router Evaluation")
    print("=" * 70)

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    success_model = DataFrameSuccessModel()

    # Pre-generate snapshots across representative training caches for fast sampling
    sampled_training_ids = [
        f"s{s:02d}_n{n:03d}_r20_m1_aMIX_pMIX" for s in range(1, 8) for n in [50, 150, 300]
    ]
    print(f"Loading representative training run caches across seeds 1-7 ({len(sampled_training_ids)} runs)...")
    training_caches = [ReplayRunCache(rid) for rid in sampled_training_ids]
    training_snapshots: List[TopologySnapshot] = []
    for cache in training_caches:
        for t_snap in [120.0, 240.0, 360.0, 480.0]:
            training_snapshots.append(TopologySnapshot(cache, t_snap))
    print(f"Loaded {len(training_snapshots)} training snapshots.")

    # Paths for trained models
    r3_base_path = MODELS_DIR / "router_r3_base.keras"
    r3_path = MODELS_DIR / "router_r3.keras"
    r4_path = MODELS_DIR / "router_r4.keras"
    r5_path = MODELS_DIR / "router_r5.keras"

    retrain = "--retrain" in sys.argv or not (
        r3_base_path.is_file() and r3_path.is_file() and r4_path.is_file() and r5_path.is_file()
    )

    rng = np.random.default_rng(NP_SEED)

    if retrain:
        print("\nTraining DQN Routers...")
        # 1. Train R3_Base_NoBH (Sybil-only blacklist: 9 inputs)
        m3_base, hist3_base = train_dqn_router("R3_Base_NoBH", 9, training_snapshots, success_model, rng)
        m3_base.save(r3_base_path)

        # 2. Train R3_D12_1_Filter (D12.1 blacklist: 9 inputs)
        m3, hist3 = train_dqn_router("R3_D12_1_Filter", 9, training_snapshots, success_model, rng)
        m3.save(r3_path)

        # 3. Train R4_ProposedDQN (11 inputs)
        m4, hist4 = train_dqn_router("R4_ProposedDQN", 11, training_snapshots, success_model, rng)
        m4.save(r4_path)

        # 4. Train R5_Liu2023 (4 inputs)
        m5, hist5 = train_dqn_router("R5_Liu2023", 4, training_snapshots, success_model, rng)
        m5.save(r5_path)

        # Combine and save learning curves
        df_curves = pd.concat([hist3_base, hist3, hist4, hist5], ignore_index=True)
        curves_csv = RESULTS_DIR / "step13_learning_curves.csv"
        df_curves.to_csv(curves_csv, index=False)
        print(f"Saved learning curves to {curves_csv}")

        # Plot learning curves
        plt.figure(figsize=(10, 6))
        for r_name in ["R3_Base_NoBH", "R3_D12_1_Filter", "R4_ProposedDQN", "R5_Liu2023"]:
            sub_c = df_curves[df_curves["router"] == r_name].copy()
            roll_pdr = sub_c["delivered"].rolling(window=50, min_periods=1).mean()
            plt.plot(sub_c["episode"], roll_pdr, label=f"{r_name} (50-ep roll)")

        plt.title("Step 13 Router Learning Curves (Seeds 1-7, 3,000 Episodes)")
        plt.xlabel("Training Episode")
        plt.ylabel("Packet Delivery Ratio (PDR)")
        plt.grid(True, linestyle="--", alpha=0.6)
        plt.legend()
        plt.tight_layout()
        curves_png = RESULTS_DIR / "step13_learning_curves.png"
        plt.savefig(curves_png, dpi=300)
        plt.close()
        print(f"Saved learning curves plot to {curves_png}")
    else:
        print("Pre-trained models found. Loading models...")
        m3_base = tf.keras.models.load_model(r3_base_path)
        m3 = tf.keras.models.load_model(r3_path)
        m4 = tf.keras.models.load_model(r4_path)
        m5 = tf.keras.models.load_model(r5_path)
        print("Models loaded successfully.")

    # 4. Evaluation Phase across test seeds (8-10) and clean runs (1-5)
    test_run_ids = [
        f"s{s:02d}_n{n:03d}_r20_m1_aMIX_pMIX" for s in [8, 9, 10] for n in [50, 100, 150, 200, 250, 300]
    ]
    clean_run_ids = [f"s{s:02d}_n150_r00_m0_aS0_p000" for s in range(1, 6)]

    models_dict = {
        "R3_Base_NoBH": m3_base,
        "R3_D12_1_Filter": m3,
        "R4_ProposedDQN": m4,
        "R5_Liu2023": m5,
    }

    df_journeys, df_summary, eval_json, decision_analysis = evaluate_all_routers(
        models_dict=models_dict,
        test_runs=test_run_ids,
        clean_runs=clean_run_ids,
        success_model=success_model,
        n_journeys=TEST_JOURNEYS,
    )

    # 5. Validation Sensitivity Analysis (Item 6: w_risk in {0.20, 0.40, 0.60} on seeds 1-7)
    df_sens = run_validation_sensitivity(
        training_snapshots=training_snapshots,
        success_model=success_model,
        rng=rng,
    )

    print("\n" + "=" * 70)
    print("Step 13 Execution Completed Successfully.")
    print("=" * 70)


if __name__ == "__main__":
    main()
