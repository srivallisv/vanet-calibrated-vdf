"""
Step 13: Full Execution Script for DQN Router Training and Multi-Router Evaluation.

Orchestrates:
1. Training of R3 (Base DQN), R4 (Proposed DQN), and R5 (Liu et al. 2023 DRL) on seeds 1-7 (3,000 episodes each).
2. Generates learning curves: results/step13_learning_curves.csv and results/step13_learning_curves.png.
3. Evaluates R1, R2, R3, R4, R5 across 18 test runs (seeds 8-10 x 6 densities) and 5 clean seeds (500 journeys each).
4. Logs all journeys to results/journeys.csv.
5. Produces summary evaluation tables: results/step13_evaluation.csv and results/step13_evaluation.json.
"""

import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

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
    training_caches: List[ReplayRunCache],
    success_model: DataFrameSuccessModel,
    rng: np.random.Generator,
) -> Tuple[models.Model, pd.DataFrame]:
    """Train a DQN router for EPISODES episodes using replay snapshots from seeds 1-7."""
    print(f"\n--- Training {router_name} ({input_dim} inputs, {EPISODES} episodes) ---")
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

    # Pre-generate snapshots across training caches to avoid re-parsing
    print("Pre-generating training snapshots across seeds 1-7...")
    snapshots: List[TopologySnapshot] = []
    for cache in training_caches:
        for t_snap in [120.0, 240.0, 360.0, 480.0]:
            snapshots.append(TopologySnapshot(cache, t_snap))
    print(f"Loaded {len(snapshots)} training snapshots.")

    for ep in range(1, EPISODES + 1):
        # Pick random snapshot
        snap = snapshots[int(rng.integers(len(snapshots)))]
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

        if ep % 500 == 0 or ep == EPISODES:
            recent_deliv = np.mean([h["delivered"] for h in history[-100:]])
            print(
                f"  Ep {ep}/{EPISODES} | Delivery (last 100): {recent_deliv:.3f} | Loss: {loss_val:.4f} | Eps: {eps:.4f} | Time: {time.time()-t0:.1f}s"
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
) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    """Evaluate R1, R2, R3, R4, R5 across test and clean runs on fixed journey sets."""
    fast_evaluators = {r: FastQEvaluator(m) for r, m in models_dict.items()}
    routers = ["R1_Greedy", "R2_TrustGreedy", "R3_BaseDQN", "R4_ProposedDQN", "R5_Liu2023"]

    all_runs = test_runs + clean_runs
    print(f"\n--- Evaluating 5 Routers on {len(all_runs)} runs ({n_journeys} journeys per run) ---")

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
                # Local seed per journey ensures exact same channel/drop realization
                journey_rng = np.random.default_rng(200000 + j_id * 31 + seed_val)

                evaluator = fast_evaluators.get(r_name)
                res = simulate_journey(
                    snap=snap,
                    src_idx=src,
                    dst_idx=dst,
                    router_name=r_name,
                    success_model=success_model,
                    rng=journey_rng,
                    dqn_evaluator=evaluator,
                    epsilon=0.0,
                )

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
                        "delay_s": res["delay_s"],
                        "passed_blackhole": res["passed_blackhole"],
                        "passed_blacklisted": res["passed_blacklisted"],
                        "passed_unblacklisted_bh": res["passed_unblacklisted_bh"],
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
    # Only test runs (seeds 8-10) for primary metrics
    df_test = df_journeys[df_journeys["seed"].isin([8, 9, 10])].copy()

    summary_rows = []
    # Group by Router and Density N
    for (r_name, n_val), grp in df_test.groupby(["router", "N"]):
        # Per-seed metrics for mean +/- std
        seed_stats = []
        for s_val, s_grp in grp.groupby("seed"):
            m = len(s_grp)
            pdr = float(s_grp["delivered"].mean())
            der = float(s_grp["passed_blackhole"].mean())

            # BAR = 1 - (hops through blacklisted / total hops)
            tot_hops = int(s_grp["hops"].sum())
            # Count hops through blacklisted
            bl_hops = int(s_grp["passed_blacklisted"].sum())
            bar = 1.0 - (float(bl_hops) / float(tot_hops)) if tot_hops > 0 else 1.0

            deliv_grp = s_grp[s_grp["delivered"] == 1]
            mean_hops = float(deliv_grp["hops"].mean()) if len(deliv_grp) > 0 else 0.0
            mean_delay = float(deliv_grp["delay_s"].mean()) if len(deliv_grp) > 0 else 0.0
            unbl_bh = float(s_grp["passed_unblacklisted_bh"].mean())

            seed_stats.append(
                {
                    "pdr": pdr,
                    "der": der,
                    "bar": bar,
                    "hops": mean_hops,
                    "delay": mean_delay,
                    "unbl_bh": unbl_bh,
                }
            )

        pdrs = [x["pdr"] for x in seed_stats]
        ders = [x["der"] for x in seed_stats]
        bars = [x["bar"] for x in seed_stats]
        hops_list = [x["hops"] for x in seed_stats]
        delays = [x["delay"] for x in seed_stats]
        unbl_bhs = [x["unbl_bh"] for x in seed_stats]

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

    print(f"Saved evaluation summary to {eval_csv_path} and {eval_json_path}")
    return df_journeys, df_summary, eval_json_data


# ============================================================================
# 4. Main Pipeline Execution
# ============================================================================
def main():
    print("=" * 70)
    print("Starting Step 13: Routing Environment & DQN Router (R1 - R5)")
    print("=" * 70)

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    success_model = DataFrameSuccessModel()

    # Check if models already trained
    r3_path = MODELS_DIR / "router_r3.keras"
    r4_path = MODELS_DIR / "router_r4.keras"
    r5_path = MODELS_DIR / "router_r5.keras"

    retrain = "--retrain" in sys.argv or not (r3_path.is_file() and r4_path.is_file() and r5_path.is_file())

    if retrain:
        # Training runs: seeds 1-7 (Campaign A, N in {50, 100, 150, 200, 250, 300})
        training_run_ids = []
        for s in range(1, 8):
            for n in [50, 100, 150, 200, 250, 300]:
                training_run_ids.append(f"s{s:02d}_n{n:03d}_r20_m1_aMIX_pMIX")

        # Load representative training caches for fast sampling
        print(f"Loading training run caches across seeds 1-7 ({len(training_run_ids)} runs)...")
        sampled_training_ids = [
            f"s{s:02d}_n{n:03d}_r20_m1_aMIX_pMIX" for s in range(1, 8) for n in [50, 150, 300]
        ]
        training_caches = [ReplayRunCache(rid) for rid in sampled_training_ids]
        print(f"Loaded {len(training_caches)} training caches.")

        rng = np.random.default_rng(NP_SEED)

        # 1. Train R3 (Base DQN: 9 inputs)
        m3, hist3 = train_dqn_router("R3_BaseDQN", 9, training_caches, success_model, rng)
        m3.save(r3_path)

        # 2. Train R4 (Proposed DQN: 11 inputs)
        m4, hist4 = train_dqn_router("R4_ProposedDQN", 11, training_caches, success_model, rng)
        m4.save(r4_path)

        # 3. Train R5 (Liu et al. 2023 DRL: 4 inputs)
        m5, hist5 = train_dqn_router("R5_Liu2023", 4, training_caches, success_model, rng)
        m5.save(r5_path)

        # Combine and save learning curves
        df_curves = pd.concat([hist3, hist4, hist5], ignore_index=True)
        curves_csv = RESULTS_DIR / "step13_learning_curves.csv"
        df_curves.to_csv(curves_csv, index=False)
        print(f"Saved learning curves to {curves_csv}")

        # Plot learning curves
        plt.figure(figsize=(10, 6))
        for r_name in ["R3_BaseDQN", "R4_ProposedDQN", "R5_Liu2023"]:
            sub_c = df_curves[df_curves["router"] == r_name].copy()
            # 50-episode rolling delivery rate
            roll_pdr = sub_c["delivered"].rolling(window=50, min_periods=1).mean()
            plt.plot(sub_c["episode"], roll_pdr, label=f"{r_name} (PDR 50-ep roll)")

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
        m3 = tf.keras.models.load_model(r3_path)
        m4 = tf.keras.models.load_model(r4_path)
        m5 = tf.keras.models.load_model(r5_path)
        print("Models loaded successfully.")

    # 4. Evaluation Phase
    test_run_ids = [
        f"s{s:02d}_n{n:03d}_r20_m1_aMIX_pMIX" for s in [8, 9, 10] for n in [50, 100, 150, 200, 250, 300]
    ]
    clean_run_ids = [f"s{s:02d}_n150_r00_m0_aS0_p000" for s in range(1, 6)]

    models_dict = {
        "R3_BaseDQN": m3,
        "R4_ProposedDQN": m4,
        "R5_Liu2023": m5,
    }

    df_journeys, df_summary, eval_json = evaluate_all_routers(
        models_dict=models_dict,
        test_runs=test_run_ids,
        clean_runs=clean_run_ids,
        success_model=success_model,
        n_journeys=TEST_JOURNEYS,
    )

    print("\n" + "=" * 70)
    print("Step 13 Execution Completed Successfully.")
    print("=" * 70)


if __name__ == "__main__":
    main()

