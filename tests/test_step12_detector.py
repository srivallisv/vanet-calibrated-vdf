"""Unit tests for Step 12: Detector architecture, loss, threshold tuning, and trust update.

Specification:
- Guide Step 12 (Equations E34-E38, E43)
- Model trainable parameter count must be exactly 40,930.
- Weighted BCE loss (E35).
- Threshold tuning on validation set (E36).
- Trust update (E38) and blacklist persistence (D8).
"""

import json
from pathlib import Path
import numpy as np
import pytest
import tensorflow as tf

from src.step12_detector import (
    build_detector_model,
    build_weighted_bce_loss,
    compute_f_beta,
    tune_thresholds,
    evaluate_predictions,
    evaluate_fpr_by_device_class,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RESULTS_DIR = PROJECT_ROOT / "results"
MODELS_DIR = PROJECT_ROOT / "models"


def test_detector_architecture_and_parameter_count():
    """Verify Guide Step 12 model architecture and parameter count (exactly 40,930)."""
    model = build_detector_model(input_shape=(7, 29), num_outputs=2)
    trainable_params = sum(tf.keras.backend.count_params(w) for w in model.trainable_weights)
    non_trainable_params = sum(tf.keras.backend.count_params(w) for w in model.non_trainable_weights)
    total_params = trainable_params + non_trainable_params

    assert trainable_params == 40930, f"Expected 40,930 trainable params, got {trainable_params}"
    assert non_trainable_params == 128, f"Expected 128 non-trainable BN params, got {non_trainable_params}"
    assert total_params == 41058, f"Expected 41,058 total params, got {total_params}"

    # Verify layer sequence
    layer_types = [l.__class__.__name__ for l in model.layers]
    expected_types = [
        "InputLayer",
        "Conv1D",
        "BatchNormalization",
        "MaxPooling1D",
        "Dropout",
        "LSTM",
        "Dropout",
        "Dense",
        "Dense",
    ]
    assert layer_types == expected_types, f"Layer structure mismatch: {layer_types}"


def test_weighted_bce_loss_equation_e35():
    """Verify Equation E35 weighted BCE loss calculation."""
    omega_s = 2.0
    omega_b = 3.0
    loss_fn = build_weighted_bce_loss(omega_s=omega_s, omega_b=omega_b, eps=1e-7)

    # Test case 1: perfect predictions
    y_true = tf.constant([[1.0, 0.0], [0.0, 1.0]], dtype=tf.float32)
    y_pred_perfect = tf.constant([[0.99999, 0.00001], [0.00001, 0.99999]], dtype=tf.float32)
    loss_val = float(loss_fn(y_true, y_pred_perfect))
    assert loss_val < 0.01, f"Perfect predictions should have near-zero loss, got {loss_val}"

    # Test case 2: check class weighting impact
    # Single positive Sybil sample
    y_pos_s = tf.constant([[1.0, 0.0]], dtype=tf.float32)
    y_mid = tf.constant([[0.5, 0.5]], dtype=tf.float32)
    loss_pos_s = float(loss_fn(y_pos_s, y_mid))

    # Single positive Black-Hole sample (higher weight 3.0 vs 2.0)
    y_pos_b = tf.constant([[0.0, 1.0]], dtype=tf.float32)
    loss_pos_b = float(loss_fn(y_pos_b, y_mid))

    # Since omega_b (3.0) > omega_s (2.0), loss_pos_b must be larger than loss_pos_s
    assert loss_pos_b > loss_pos_s, f"Loss for higher class weight must be greater: {loss_pos_b} vs {loss_pos_s}"


def test_f_beta_calculation():
    """Verify F-beta calculation with beta = 1.5 (Equation E36)."""
    prec = 0.8
    rec = 0.6
    fb = compute_f_beta(prec, rec, beta=1.5)
    # Manual: beta^2 = 2.25, (1 + 2.25) * 0.48 / (2.25 * 0.8 + 0.6) = 3.25 * 0.48 / (1.8 + 0.6) = 1.56 / 2.4 = 0.65
    assert abs(fb - 0.65) < 1e-4

    # Zero cases
    assert compute_f_beta(0.0, 0.0, beta=1.5) == 0.0
    assert compute_f_beta(0.0, 1.0, beta=1.5) == 0.0


def test_threshold_tuning_logic():
    """Verify threshold sweep finds optimal thresholds maximizing F-beta on validation set."""
    np.random.seed(42)
    n = 1000
    y_true = np.zeros((n, 2), dtype=np.int32)
    y_true[:200, 0] = 1  # 20% Sybil
    y_true[:150, 1] = 1  # 15% BH

    preds = np.random.uniform(0.1, 0.4, size=(n, 2))
    # Add signal
    preds[:200, 0] += np.random.uniform(0.3, 0.5, size=200)
    preds[:150, 1] += np.random.uniform(0.3, 0.5, size=150)
    preds = np.clip(preds, 0.0, 1.0)

    res = tune_thresholds(preds, y_true, beta=1.5, num_grid_points=50)
    assert 0.0 < res["sybil"]["tau_S"] < 1.0
    assert 0.0 < res["black_hole"]["tau_B"] < 1.0
    assert res["sybil"]["val_f_beta"] > 0.50
    assert res["black_hole"]["val_f_beta"] > 0.50


def test_pipeline_gating_evaluation():
    """Verify pipeline evaluation forces un-gated windows to genuine decisions."""
    y_true = np.array([[1, 0], [1, 0], [0, 1], [0, 0]])
    probs = np.array([[0.9, 0.1], [0.9, 0.1], [0.1, 0.8], [0.8, 0.8]])
    # Only index 0 and 2 are gated
    is_gated = np.array([1, 0, 1, 0])

    eval_res = evaluate_predictions(y_true, probs, is_gated, tau_s=0.5, tau_b=0.5, beta=1.5)

    # In standalone: index 3 (false positive) is predicted 1
    assert eval_res["standalone"]["P_S"]["fp"] == 1

    # In pipeline: index 3 is not gated, so prediction is forced to 0 (fp becomes 0)
    assert eval_res["pipeline"]["P_S"]["fp"] == 0
    # But index 1 (true positive) was not gated, so it becomes a false negative
    assert eval_res["pipeline"]["P_S"]["fn"] == 1


def test_fpr_by_device_class_calculation():
    """Verify FPR by device class under Equation E43."""
    y_true_mal = np.array([0, 0, 0, 0, 1, 1])
    y_pred_pipe = np.array([0, 1, 0, 0, 1, 0])
    dev_classes = np.array(["H", "H", "M", "L", "H", "M"])

    res = evaluate_fpr_by_device_class(y_true_mal, y_pred_pipe, dev_classes)
    # H: 2 genuine (indices 0, 1), 1 false positive (index 1) -> FPR = 0.5
    assert res["H"]["total_genuine"] == 2
    assert res["H"]["false_positives"] == 1
    assert abs(res["H"]["fpr"] - 0.5) < 1e-4

    # M: 1 genuine (index 2), 0 false positives -> FPR = 0.0
    assert res["M"]["total_genuine"] == 1
    assert res["M"]["false_positives"] == 0
    assert res["M"]["fpr"] == 0.0

    # L: 1 genuine (index 3), 0 false positives -> FPR = 0.0
    assert res["L"]["total_genuine"] == 1
    assert res["L"]["false_positives"] == 0
    assert res["L"]["fpr"] == 0.0


def test_step12_subepoch_curve_artifacts():
    """Verify sub-epoch curve artifacts generated under Finding F12.1 (active or archived under D17.1)."""
    arch_dir = RESULTS_DIR / "superseded_linkable_2026-12-01"
    csv_path = RESULTS_DIR / "step12_subepoch_curve.csv"
    png_path = RESULTS_DIR / "step12_subepoch_curve.png"
    if not csv_path.exists() and (arch_dir / "step12_subepoch_curve.csv").exists():
        csv_path = arch_dir / "step12_subepoch_curve.csv"
        png_path = arch_dir / "step12_subepoch_curve.png"
    assert csv_path.exists(), f"Missing {csv_path}"
    assert png_path.exists(), f"Missing {png_path}"

    import pandas as pd
    df = pd.read_csv(csv_path)
    assert len(df) == 34, f"Expected 34 checkpoints, got {len(df)}"
    expected_cols = {
        "global_step", "epoch", "batch", "fractional_epoch",
        "train_loss_rolling", "val_loss", "val_pr_auc_sybil",
        "val_pr_auc_bh", "val_pr_auc_mean"
    }
    assert expected_cols.issubset(df.columns)
    assert df["epoch"].max() == 2
    assert df["fractional_epoch"].iloc[-1] == 2.0


def test_step12_blacklist_analysis_artifacts():
    """Verify identity-level blacklisting analysis artifacts under Sensitivity S12.1."""
    rules_csv = RESULTS_DIR / "step12_blacklist_rules.csv"
    breakdown_csv = RESULTS_DIR / "step12_blacklist_breakdown.csv"
    summary_json = RESULTS_DIR / "step12_blacklist_summary.json"

    assert rules_csv.exists(), f"Missing {rules_csv}"
    assert breakdown_csv.exists(), f"Missing {breakdown_csv}"
    assert summary_json.exists(), f"Missing {summary_json}"

    import pandas as pd
    df_rules = pd.read_csv(rules_csv)
    assert len(df_rules) == 5
    expected_rules = ["Guide_D8 (m=1)", "Consecutive_m2", "Consecutive_m3", "Consecutive_m5", "Trust_Threshold"]
    assert list(df_rules["rule"]) == expected_rules

    # Check Trust threshold achieves lower test FPR than Guide D8
    d8_fpr = float(df_rules.loc[df_rules["rule"] == "Guide_D8 (m=1)", "test_fpr"].iloc[0])
    trust_fpr = float(df_rules.loc[df_rules["rule"] == "Trust_Threshold", "test_fpr"].iloc[0])
    assert trust_fpr < d8_fpr, f"Trust FPR {trust_fpr} not lower than D8 FPR {d8_fpr}"

    # Verify breakdown CSV contains all densities and scenarios
    df_bd = pd.read_csv(breakdown_csv)
    densities = set(df_bd[df_bd["category"] == "Density_N"]["subset"])
    assert densities == {"N=50", "N=100", "N=150", "N=200", "N=250", "N=300"}


def test_step12_d12_1_adopted_artifacts():
    """Verify artifacts and dataset updates under Decision D12.1 / D17.1 (Trust-Threshold Blacklist)."""
    th_path = MODELS_DIR / "thresholds.json"
    with open(th_path, "r", encoding="utf-8") as f:
        th_data = json.load(f)
    assert "trust" in th_data, "Missing 'trust' section in models/thresholds.json"
    theta = float(th_data["trust"]["theta"])
    assert 0.1 < theta < 0.5, f"Unexpected theta in models/thresholds.json: {theta}"

    final_csv = RESULTS_DIR / "step12_d12_1_final.csv"
    final_json = RESULTS_DIR / "step12_d12_1_final.json"
    assert final_csv.exists(), f"Missing {final_csv}"
    assert final_json.exists(), f"Missing {final_json}"

    import pandas as pd
    df_final = pd.read_csv(final_csv)
    d12_row = df_final[(df_final["rule"].str.startswith("D12.1")) & (df_final["category"] == "Overall")].iloc[0]
    d8_row = df_final[(df_final["rule"].str.startswith("D8")) & (df_final["category"] == "Overall")].iloc[0]

    assert 0.0 < float(d12_row["fpr"]) < 0.15, f"Unexpected D12.1 FPR: {d12_row['fpr']}"
    assert float(d12_row["tpr"]) > 0.70, f"Unexpected D12.1 TPR: {d12_row['tpr']}"
    assert float(d12_row["precision"]) > 0.80, f"Unexpected D12.1 precision: {d12_row['precision']}"
    assert 0.0 < float(d8_row["tpr"]) <= 1.0

    # Verify sample dataset has both columns with valid binary values on S0
    pq_sample = DATA_DIR / "s09_n150_r20_m1_aMIX_pMIX.parquet"
    df_sample = pd.read_parquet(pq_sample)
    assert "blacklisted" in df_sample.columns
    assert "blacklisted_d8" in df_sample.columns

    gen_sample = df_sample[df_sample["scenario"] == "S0"]
    d8_fpr_sample = gen_sample.groupby("identity_id")["blacklisted_d8"].max().mean()
    d12_fpr_sample = gen_sample.groupby("identity_id")["blacklisted"].max().mean()
    assert 0.0 <= d8_fpr_sample <= 0.5
    assert 0.0 <= d12_fpr_sample <= 0.25



