"""
Step 13: Validation-Only Experiment: R4-PB vs R4 and R3-base.

Experiment Details:
- Validation seeds only (seeds 1-7), no test seeds, adopt nothing.
- R4-PB: Same architecture as R4 (11 inputs), but state uses latest detector outputs
  P_B and P_S (0 if not gated) instead of bh_score and fw_FR.
- Security risk: max(BL, 1 - Trust, P_B).
- Same training budget (3,000 episodes on seeds 1-7) and seeds as R4.
- Evaluates and compares R4-PB, R4, and R3-base on validation runs.
- Measures: PDR, dilemma choice rate, black-hole drops per hop, and P_B separation
  (mean +- std, ROC-AUC) for black holes vs honest candidates at decision time.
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
from typing import Any, Dict, List, Tuple
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
import tensorflow as tf

from src.config_loader import load_config
from src.step13_routing import (
    DATA_DIR,
    LOGS_DIR,
    MODELS_DIR,
    RESULTS_DIR,
    DataFrameSuccessModel,
    ReplayRunCache,
    TopologySnapshot,
    FastQEvaluator,
    simulate_journey,
)
from scripts.run_step13_routing import train_dqn_router

# Configuration
CFG = load_config()
REPRO_CFG = CFG.get("reproducibility", {})
ROUTER_CFG = CFG.get("router", {})

NP_SEED = int(REPRO_CFG.get("numpy_seed", 42))
TF_SEED = int(REPRO_CFG.get("tensorflow_seed", 42))
EPISODES = int(ROUTER_CFG.get("episodes", 3000))

tf.random.set_seed(TF_SEED)
np.random.seed(NP_SEED)


def main():
    print("=" * 75)
    print("Step 13 Validation-Only Experiment: R4-PB vs R4 vs R3-base")
    print("=" * 75)

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    success_model = DataFrameSuccessModel()

    # Pre-generate snapshots across representative training caches from seeds 1-7
    sampled_training_ids = [
        f"s{s:02d}_n{n:03d}_r20_m1_aMIX_pMIX" for s in range(1, 8) for n in [50, 150, 300]
    ]
    print(f"Loading training caches from seeds 1-7 ({len(sampled_training_ids)} runs)...")
    training_caches = [ReplayRunCache(rid) for rid in sampled_training_ids]
    training_snapshots: List[TopologySnapshot] = []
    for cache in training_caches:
        for t_snap in [120.0, 240.0, 360.0, 480.0]:
            training_snapshots.append(TopologySnapshot(cache, t_snap))
    print(f"Loaded {len(training_snapshots)} training snapshots.")

    rng = np.random.default_rng(NP_SEED)

    # 1. Train or Load R4-PB
    r4_pb_path = MODELS_DIR / "router_r4_pb.keras"
    if not r4_pb_path.is_file():
        print("\nTraining R4-PB (11 inputs, P_S and P_B state, max(BL, 1-Trust, P_B) risk)...")
        m_r4_pb, _ = train_dqn_router(
            router_name="R4_PB",
            input_dim=11,
            training_snapshots=training_snapshots,
            success_model=success_model,
            rng=rng,
            risk_weight=0.20,
            episodes=EPISODES,
        )
        m_r4_pb.save(r4_pb_path)
        print(f"Saved R4-PB model to {r4_pb_path}")
    else:
        print(f"\nLoading pre-trained R4-PB from {r4_pb_path}...")
        m_r4_pb = tf.keras.models.load_model(r4_pb_path)

    # Load R3-base and R4
    r3_base_path = MODELS_DIR / "router_r3_base.keras"
    r4_path = MODELS_DIR / "router_r4.keras"
    assert r3_base_path.is_file(), f"Missing {r3_base_path}"
    assert r4_path.is_file(), f"Missing {r4_path}"

    print("Loading R3-base and R4 models...")
    m_r3_base = tf.keras.models.load_model(r3_base_path)
    m_r4 = tf.keras.models.load_model(r4_path)

    models_dict = {
        "R3_Base_NoBH": m_r3_base,
        "R4_ProposedDQN": m_r4,
        "R4_PB": m_r4_pb,
    }
    fast_evaluators = {r: FastQEvaluator(m) for r, m in models_dict.items()}

    # 2. Evaluation on VALIDATION Seeds Only (Seeds 1-7)
    val_run_ids = [f"s01_n{n:03d}_r20_m1_aMIX_pMIX" for n in [50, 100, 150, 200, 250, 300]]
    val_caches = [ReplayRunCache(rid) for rid in val_run_ids]

    print(f"\nEvaluating on {len(val_run_ids)} validation runs (500 journeys each = 3,000 journeys per router)...")

    routers_to_eval = ["R3_Base_NoBH", "R4_ProposedDQN", "R4_PB"]
    results_by_router: Dict[str, Dict[str, Any]] = {
        r: {
            "delivered": 0,
            "total_journeys": 0,
            "total_hops": 0,
            "intentional_drops": 0,
            "dilemma_hops": 0,
            "dilemma_chose_bh": 0,
            "deliv_hops": [],
            "deliv_delay": [],
        }
        for r in routers_to_eval
    }

    # Track P_B candidate observations across decisions on validation set
    pb_candidates_list: List[Tuple[int, float]] = []

    per_run_rows = []

    t0 = time.time()
    for rid, cache in zip(val_run_ids, val_caches):
        parts = rid.split("_")
        n_val = int(parts[1][1:])
        print(f"  Evaluating validation run {rid} (N={n_val})...")

        run_rng = np.random.default_rng(60000 + n_val)
        t_snaps = run_rng.uniform(70.0, 580.0, size=500)
        snap_bins = np.round(t_snaps / 5.0) * 5.0
        unique_snaps = {t: TopologySnapshot(cache, t) for t in np.unique(snap_bins)}

        for j_id in range(1, 501):
            t_bin = snap_bins[j_id - 1]
            snap = unique_snaps[t_bin]
            pairs = np.argwhere(snap.true_dist > 300.0)
            if len(pairs) == 0:
                continue
            pair = pairs[int(run_rng.integers(len(pairs)))]
            src, dst = int(pair[0]), int(pair[1])

            for r_name in routers_to_eval:
                journey_rng = np.random.default_rng(400000 + j_id * 23 + n_val)
                diag_rec = {
                    "dilemma_hops_count": 0,
                    "dilemma_chose_bh_count": 0,
                }
                # Capture candidate P_B once across routers
                if r_name == "R4_PB":
                    diag_rec["p_b_candidates"] = pb_candidates_list

                res = simulate_journey(
                    snap=snap,
                    src_idx=src,
                    dst_idx=dst,
                    router_name=r_name,
                    success_model=success_model,
                    rng=journey_rng,
                    dqn_evaluator=fast_evaluators[r_name],
                    epsilon=0.0,
                    risk_weight=0.20,
                    diagnostic_recorder=diag_rec,
                )

                st = results_by_router[r_name]
                st["total_journeys"] += 1
                st["total_hops"] += res["hops"]
                st["intentional_drops"] += res["intentional_drops"]
                st["dilemma_hops"] += diag_rec["dilemma_hops_count"]
                st["dilemma_chose_bh"] += diag_rec["dilemma_chose_bh_count"]
                if res["delivered"] == 1:
                    st["delivered"] += 1
                    st["deliv_hops"].append(res["hops"])
                    st["deliv_delay"].append(res["delay_s"])

                per_run_rows.append(
                    {
                        "router": r_name,
                        "run_id": rid,
                        "N": n_val,
                        "journey_id": j_id,
                        "delivered": res["delivered"],
                        "hops": res["hops"],
                        "intentional_drops": res["intentional_drops"],
                        "passed_blackhole": res["passed_blackhole"],
                        "dilemma_hops": diag_rec["dilemma_hops_count"],
                        "dilemma_chose_bh": diag_rec["dilemma_chose_bh_count"],
                    }
                )

    print(f"Validation simulation completed in {time.time()-t0:.2f}s.")

    # 3. Compute Summary Metrics
    summary_dict = {}
    for r_name in routers_to_eval:
        st = results_by_router[r_name]
        tot_j = st["total_journeys"]
        pdr = float(st["delivered"]) / float(tot_j) if tot_j > 0 else 0.0
        d_rate = float(st["dilemma_chose_bh"]) / float(st["dilemma_hops"]) if st["dilemma_hops"] > 0 else 0.0
        drops_per_hop = float(st["intentional_drops"]) / float(st["total_hops"]) if st["total_hops"] > 0 else 0.0
        drops_per_j = float(st["intentional_drops"]) / float(tot_j) if tot_j > 0 else 0.0
        m_hops = float(np.mean(st["deliv_hops"])) if len(st["deliv_hops"]) > 0 else 0.0
        m_delay = float(np.mean(st["deliv_delay"])) if len(st["deliv_delay"]) > 0 else 0.0

        summary_dict[r_name] = {
            "validation_pdr": pdr,
            "dilemma_hops": st["dilemma_hops"],
            "dilemma_chose_bh": st["dilemma_chose_bh"],
            "dilemma_choice_rate": d_rate,
            "total_hops": st["total_hops"],
            "intentional_drops": st["intentional_drops"],
            "drops_per_hop": drops_per_hop,
            "drops_per_journey": drops_per_j,
            "mean_delivered_hops": m_hops,
            "mean_delivered_delay_s": m_delay,
        }

    # 4. P_B Separation Analysis
    pb_arr = np.array(pb_candidates_list, dtype=np.float32)
    y_true = pb_arr[:, 0].astype(int)
    p_b_scores = pb_arr[:, 1]

    honest_mask = y_true == 0
    bh_mask = y_true == 1

    honest_pb = p_b_scores[honest_mask]
    bh_pb = p_b_scores[bh_mask]

    pb_auc = float(roc_auc_score(y_true, p_b_scores))

    separation_dict = {
        "candidate_count_total": len(y_true),
        "honest_candidates": {
            "count": int(np.sum(honest_mask)),
            "mean": float(np.mean(honest_pb)),
            "std": float(np.std(honest_pb)),
        },
        "black_hole_candidates": {
            "count": int(np.sum(bh_mask)),
            "mean": float(np.mean(bh_pb)),
            "std": float(np.std(bh_pb)),
        },
        "p_b_roc_auc": pb_auc,
    }

    output_data = {
        "description": "Validation-only experiment comparing R4-PB vs R4 and R3-base (seeds 1-7)",
        "routers": summary_dict,
        "p_b_separation_at_decision_time": separation_dict,
    }

    # Save artifacts
    csv_path = RESULTS_DIR / "step13_validation_r4_pb.csv"
    json_path = RESULTS_DIR / "step13_validation_r4_pb.json"

    pd.DataFrame(per_run_rows).to_csv(csv_path, index=False)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(output_data, f, indent=2)

    print(f"\nSaved validation per-run results to {csv_path}")
    print(f"Saved summary and separation analysis to {json_path}")

    # Print Report Table
    print("\n" + "=" * 75)
    print("VALIDATION-ONLY EXPERIMENT SUMMARY TABLE")
    print("=" * 75)
    print(f"{'Router':<18} | {'Val PDR':<10} | {'Dilemma Choice Rate':<22} | {'Drops / Hop':<12} | {'Drops / J':<10}")
    print("-" * 75)
    for r_name in routers_to_eval:
        d = summary_dict[r_name]
        print(
            f"{r_name:<18} | {d['validation_pdr']*100:>8.2f}% | {d['dilemma_choice_rate']*100:>20.2f}% | {d['drops_per_hop']:>12.4f} | {d['drops_per_journey']:>10.4f}"
        )
    print("=" * 75)
    print("\nP_B SEPARATION AT DECISION TIME:")
    print(f"  Honest Candidates:     {separation_dict['honest_candidates']['mean']:.4f} +- {separation_dict['honest_candidates']['std']:.4f} (N={separation_dict['honest_candidates']['count']})")
    print(f"  Black-Hole Candidates: {separation_dict['black_hole_candidates']['mean']:.4f} +- {separation_dict['black_hole_candidates']['std']:.4f} (N={separation_dict['black_hole_candidates']['count']})")
    print(f"  Decision-Time ROC-AUC: {separation_dict['p_b_roc_auc']:.4f}")
    print("=" * 75)


if __name__ == "__main__":
    main()

