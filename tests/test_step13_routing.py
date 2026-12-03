"""
Unit and integration tests for Step 13: Routing Environment, DQN Routers, and Baseline Routers (R1-R5).
"""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import pytest

from src.step13_routing import (
    DATA_DIR,
    CAL_FILE,
    DataFrameSuccessModel,
    build_q_model,
    FastQEvaluator,
    extract_candidate_states,
    TopologySnapshot,
    ReplayRunCache,
    simulate_journey,
)

BASE_DIR = Path(__file__).resolve().parent.parent
RESULTS_DIR = BASE_DIR / "results"
MODELS_DIR = BASE_DIR / "models"


def test_d13_1_constants():
    """Verify D13.1 calibrated empirical data-frame curve."""
    assert CAL_FILE.is_file(), f"Missing {CAL_FILE}"
    with open(CAL_FILE, "r", encoding="utf-8") as f:
        cal = json.load(f)

    assert "data_frame_p_rx_curve" in cal, "Missing data_frame_p_rx_curve in calibration constants"
    curve = cal["data_frame_p_rx_curve"]
    assert curve["calibrated"] is True
    assert curve["decision"] == "D13.1"
    assert curve["total_hops"] == 319784
    assert curve["n_seeds"] == 5

    dist_knots = np.array(curve["dist_knots"])
    p_rx_knots = np.array(curve["p_rx_knots"])

    # Monotonicity check (non-increasing)
    diffs = np.diff(p_rx_knots)
    assert np.all(diffs <= 1e-6), "P(rx) knots must be non-increasing with distance"

    # Physics check
    model = DataFrameSuccessModel(CAL_FILE)
    assert model.predict_p_rx(10.0) >= 0.99
    assert model.predict_p_rx(100.0) >= 0.90
    assert model.predict_p_rx(300.0) == 0.0
    assert model.predict_p_rx(350.0) == 0.0


def test_router_network_parameters():
    """Verify Q-network parameter counts for R3-base, R3, R4, R5."""
    m_r3_base = build_q_model(9)
    m_r3 = build_q_model(9)
    m_r4 = build_q_model(11)
    m_r5 = build_q_model(4)

    assert m_r3_base.count_params() == 4865, f"R3-base params expected 4865, got {m_r3_base.count_params()}"
    assert m_r3.count_params() == 4865, f"R3 params expected 4865, got {m_r3.count_params()}"
    assert m_r4.count_params() == 4993, f"R4 params expected 4993, got {m_r4.count_params()}"
    assert m_r5.count_params() == 4545, f"R5 params expected 4545, got {m_r5.count_params()}"


def test_fast_q_evaluator_consistency():
    """Verify FastQEvaluator produces identical outputs to Keras model."""
    m_r4 = build_q_model(11)
    fast_eval = FastQEvaluator(m_r4)

    rng = np.random.default_rng(42)
    x = rng.uniform(0.0, 1.0, size=(25, 11)).astype(np.float32)

    keras_preds = m_r4(x, training=False).numpy().flatten()
    fast_preds = fast_eval.predict_scores(x)

    np.testing.assert_allclose(keras_preds, fast_preds, atol=1e-5)


def test_baselines_plan_document():
    """Verify docs/baselines_plan.md exists and documents R5."""
    doc_path = BASE_DIR / "docs" / "baselines_plan.md"
    assert doc_path.is_file(), f"Missing {doc_path}"
    content = doc_path.read_text(encoding="utf-8")
    assert "Sensors 2023" in content or "Liu et al." in content
    assert "R5" in content
    assert "4" in content


def test_relay_accounting_excludes_endpoints():
    """Verify relay metrics strictly exclude source and destination."""
    cache = ReplayRunCache("s08_n150_r20_m1_aMIX_pMIX")
    snap = TopologySnapshot(cache, 200.0)
    success_model = DataFrameSuccessModel()
    rng = np.random.default_rng(42)

    # Pick valid pair
    valid_pairs = np.argwhere(snap.true_dist > 300.0)
    src, dst = int(valid_pairs[0][0]), int(valid_pairs[0][1])

    res = simulate_journey(
        snap=snap,
        src_idx=src,
        dst_idx=dst,
        router_name="R1b_ProgressLQ",
        success_model=success_model,
        rng=rng,
    )

    # Relay hops must be <= total hops, and if delivered, relay_hops == hops - 1
    if res["delivered"] == 1:
        assert res["relay_hops"] == res["hops"] - 1, "Relay hops should exclude destination"
    assert res["relay_blacklisted_hops"] <= res["relay_hops"]


def test_step13_artifacts_and_metrics():
    """Verify that Step 13 output files, logs, and models exist and are valid."""
    # Check all 4 models exist
    for r in ["r3_base", "r3", "r4", "r5"]:
        mp = MODELS_DIR / f"router_{r}.keras"
        assert mp.is_file(), f"Missing {mp}"

    # Check learning curves
    csv_curves = RESULTS_DIR / "step13_learning_curves.csv"
    png_curves = RESULTS_DIR / "step13_learning_curves.png"
    assert csv_curves.is_file(), f"Missing {csv_curves}"
    assert png_curves.is_file(), f"Missing {png_curves}"
    df_c = pd.read_csv(csv_curves)
    assert set(df_c["router"].unique()) == {
        "R3_Base_NoBH",
        "R3_D12_1_Filter",
        "R4_ProposedDQN",
        "R5_Liu2023",
    }
    assert df_c["episode"].max() == 3000

    # Check journeys.csv
    j_csv = RESULTS_DIR / "journeys.csv"
    assert j_csv.is_file(), f"Missing {j_csv}"
    df_j = pd.read_csv(j_csv)
    assert len(df_j) >= 92000

    expected_cols = {
        "router",
        "run_id",
        "seed",
        "N",
        "journey_id",
        "src_id",
        "dst_id",
        "route",
        "outcome",
        "hops",
        "relay_hops",
        "relay_blacklisted_hops",
        "delay_s",
        "passed_blackhole",
        "passed_blacklisted",
        "passed_unblacklisted_bh",
        "intentional_drops",
        "delivered",
    }
    assert expected_cols.issubset(set(df_j.columns))

    expected_routers = {
        "R1_Greedy",
        "R1b_ProgressLQ",
        "R2_TrustGreedy",
        "R2b_TrustProgressLQ",
        "R3_Base_NoBH",
        "R3_D12_1_Filter",
        "R4_ProposedDQN",
        "R5_Liu2023",
    }
    assert set(df_j["router"].unique()) == expected_routers

    # Check evaluation summary
    eval_csv = RESULTS_DIR / "step13_evaluation.csv"
    eval_json = RESULTS_DIR / "step13_evaluation.json"
    assert eval_csv.is_file(), f"Missing {eval_csv}"
    assert eval_json.is_file(), f"Missing {eval_json}"

    df_eval = pd.read_csv(eval_csv)
    assert set(df_eval["router"].unique()) == expected_routers
    assert set(df_eval["N"].unique()) == {50, 100, 150, 200, 250, 300}

    with open(eval_json, "r", encoding="utf-8") as f:
        ej = json.load(f)
    assert "clean_runs_sanity" in ej
    assert "r1_attack_effect" in ej
    assert "summary" in ej

    # Check decision-level analysis
    dec_json = RESULTS_DIR / "step13_decision_analysis.json"
    assert dec_json.is_file(), f"Missing {dec_json}"
    with open(dec_json, "r", encoding="utf-8") as f:
        dj = json.load(f)
    assert "routers" in dj
    assert "candidate_feature_informativeness" in dj
    assert set(dj["routers"].keys()) == expected_routers

    # Check validation risk-weight sensitivity
    sens_csv = RESULTS_DIR / "step13_risk_weight_sensitivity.csv"
    assert sens_csv.is_file(), f"Missing {sens_csv}"
    df_sens = pd.read_csv(sens_csv)
    assert set(df_sens["w_risk"].unique()) == {0.20, 0.40, 0.60}


def test_step13_validation_r4_pb():
    """Verify validation-only experiment artifacts for R4-PB vs R4 and R3-base (active or archived under D17.1)."""
    m_arch = MODELS_DIR.parent / "models_superseded_linkable_2026-12-01" / "router_r4_pb.keras"
    r_arch = RESULTS_DIR / "superseded_linkable_2026-12-01"
    m_path = MODELS_DIR / "router_r4_pb.keras"
    if not m_path.is_file() and m_arch.is_file():
        m_path = m_arch
    assert m_path.is_file(), f"Missing {m_path}"

    json_path = RESULTS_DIR / "step13_validation_r4_pb.json"
    csv_path = RESULTS_DIR / "step13_validation_r4_pb.csv"
    if not json_path.is_file() and (r_arch / "step13_validation_r4_pb.json").is_file():
        json_path = r_arch / "step13_validation_r4_pb.json"
        csv_path = r_arch / "step13_validation_r4_pb.csv"
    assert json_path.is_file(), f"Missing {json_path}"
    assert csv_path.is_file(), f"Missing {csv_path}"

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert "routers" in data
    assert set(data["routers"].keys()) == {"R3_Base_NoBH", "R4_ProposedDQN", "R4_PB"}
    for r_name in ["R3_Base_NoBH", "R4_ProposedDQN", "R4_PB"]:
        r_info = data["routers"][r_name]
        assert "validation_pdr" in r_info
        assert "dilemma_choice_rate" in r_info
        assert "drops_per_hop" in r_info

    assert "p_b_separation_at_decision_time" in data
    sep = data["p_b_separation_at_decision_time"]
    assert "honest_candidates" in sep
    assert "black_hole_candidates" in sep
    assert "p_b_roc_auc" in sep
    assert 0.50 <= sep["p_b_roc_auc"] <= 1.0

    df_runs = pd.read_csv(csv_path)
    assert len(df_runs) == 9000
    assert set(df_runs["router"].unique()) == {"R3_Base_NoBH", "R4_ProposedDQN", "R4_PB"}

