"""
Unit and integration tests for Step 13: Routing Environment, DQN Routers, and Baseline Routers.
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
    """Verify Q-network parameter counts for R3, R4, R5."""
    m_r3 = build_q_model(9)
    m_r4 = build_q_model(11)
    m_r5 = build_q_model(4)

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
    assert "4" in content  # 4-value state


def test_step13_artifacts_and_metrics():
    """Verify that Step 13 output files, logs, and models exist and are valid."""
    # Check models exist
    for r in ["r3", "r4", "r5"]:
        mp = MODELS_DIR / f"router_{r}.keras"
        assert mp.is_file(), f"Missing {mp}"

    # Check learning curves
    csv_curves = RESULTS_DIR / "step13_learning_curves.csv"
    png_curves = RESULTS_DIR / "step13_learning_curves.png"
    assert csv_curves.is_file(), f"Missing {csv_curves}"
    assert png_curves.is_file(), f"Missing {png_curves}"
    df_c = pd.read_csv(csv_curves)
    assert set(df_c["router"].unique()) == {"R3_BaseDQN", "R4_ProposedDQN", "R5_Liu2023"}
    assert df_c["episode"].max() == 3000

    # Check journeys.csv
    j_csv = RESULTS_DIR / "journeys.csv"
    assert j_csv.is_file(), f"Missing {j_csv}"
    df_j = pd.read_csv(j_csv)
    assert len(df_j) >= 57500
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
        "delay_s",
        "passed_blackhole",
        "passed_blacklisted",
        "passed_unblacklisted_bh",
        "delivered",
    }
    assert expected_cols.issubset(set(df_j.columns))

    # Check evaluation summary
    eval_csv = RESULTS_DIR / "step13_evaluation.csv"
    eval_json = RESULTS_DIR / "step13_evaluation.json"
    assert eval_csv.is_file(), f"Missing {eval_csv}"
    assert eval_json.is_file(), f"Missing {eval_json}"

    df_eval = pd.read_csv(eval_csv)
    assert set(df_eval["router"].unique()) == {
        "R1_Greedy",
        "R2_TrustGreedy",
        "R3_BaseDQN",
        "R4_ProposedDQN",
        "R5_Liu2023",
    }
    assert set(df_eval["N"].unique()) == {50, 100, 150, 200, 250, 300}

    with open(eval_json, "r", encoding="utf-8") as f:
        ej = json.load(f)
    assert "clean_runs_sanity" in ej
    assert "r1_attack_effect" in ej
    assert "summary" in ej
