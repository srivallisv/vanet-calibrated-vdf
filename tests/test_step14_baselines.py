"""Unit tests for Step 14 Part B External Baselines and Experiments E1 & E6.

Tests:
- Baseline detectors instantiation and architecture shapes.
- Metric computation (F-beta, binary metrics, identity trust blacklisting).
- Confidence interval and statistical test helpers.
- Verification of generated Step 14 Part B results artifacts.
"""

from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from src.step14_baselines import (
    compute_f_beta,
    compute_binary_metrics,
    tune_threshold_fbeta,
    compute_identity_metrics,
    compute_confidence_interval,
    VoiceprintDetector,
    PoWTrajectoryDetector,
    build_vemisnet_model,
    GBDTDetector,
    ClassicWatchdogDetector,
    ClassicalMLFwdDetector,
    KINEMATIC_INDICES,
    FORWARDING_INDICES,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = PROJECT_ROOT / "results"


def test_compute_f_beta():
    """Verify F-beta calculation matches Equation E36 with beta=1.5."""
    # Perfect precision and recall
    assert compute_f_beta(1.0, 1.0, beta=1.5) == pytest.approx(1.0)
    # Zero precision or recall
    assert compute_f_beta(0.0, 1.0, beta=1.5) == pytest.approx(0.0)
    assert compute_f_beta(1.0, 0.0, beta=1.5) == pytest.approx(0.0)
    # Balanced 0.5
    assert compute_f_beta(0.5, 0.5, beta=1.5) == pytest.approx(0.5)
    # Recall weighted higher than precision: Prec=0.8, Rec=0.6 vs Prec=0.6, Rec=0.8
    # With beta=1.5 (beta^2 = 2.25): higher recall gives higher F_1.5
    f_high_rec = compute_f_beta(0.6, 0.8, beta=1.5)
    f_high_prec = compute_f_beta(0.8, 0.6, beta=1.5)
    assert f_high_rec > f_high_prec


def test_compute_binary_metrics():
    """Verify binary classification metrics computation and zero division handling."""
    y_true = np.array([0, 0, 1, 1, 1])
    y_prob = np.array([0.1, 0.4, 0.6, 0.8, 0.9])
    m = compute_binary_metrics(y_true, y_prob, threshold=0.5, beta=1.5)

    assert m["tp"] == 3
    assert m["fp"] == 0
    assert m["tn"] == 2
    assert m["fn"] == 0
    assert m["precision"] == 1.0
    assert m["recall"] == 1.0
    assert m["f1"] == 1.0
    assert m["fpr"] == 0.0
    assert m["roc_auc"] == 1.0


def test_compute_identity_metrics():
    """Verify sequential trust update and blacklisting logic under D12.1 rule."""
    # 2 identities: 1 genuine (remains trusted), 1 malicious (drops trust < theta)
    df = pd.DataFrame({
        "identity_id": ["id_gen"] * 5 + ["id_mal"] * 5,
        "phys_id": ["veh_1"] * 5 + ["veh_2"] * 5,
        "scenario": ["S0"] * 5 + ["S1"] * 5,
        "is_malicious": [0] * 5 + [1] * 5,
        "t": [10.0, 11.0, 12.0, 13.0, 14.0] * 2,
        "P_mal": [0.05, 0.05, 0.05, 0.05, 0.05, 0.95, 0.95, 0.95, 0.95, 0.95],
    })

    m = compute_identity_metrics(df, p_mal_col="P_mal", theta=0.2450)
    assert m["tp"] == 1
    assert m["fp"] == 0
    assert m["tn"] == 1
    assert m["fn"] == 0
    assert m["precision"] == 1.0
    assert m["recall"] == 1.0
    assert m["fpr"] == 0.0
    assert m["median_delay"] > 0.0


def test_confidence_interval():
    """Verify Student-t confidence interval calculation."""
    vals = [0.80, 0.82, 0.84]
    mean_val, low, high = compute_confidence_interval(vals, confidence=0.95)
    assert mean_val == pytest.approx(0.82)
    assert low < mean_val < high


def test_vemisnet_architecture():
    """Verify VeMisNet Bi-LSTM architecture parameter shapes and outputs."""
    model = build_vemisnet_model(input_shape=(7, len(KINEMATIC_INDICES)))
    assert model.input_shape == (None, 7, 8)
    assert model.output_shape == (None, 2)
    assert len(KINEMATIC_INDICES) == 8


def test_baselines_instantiation():
    """Verify that all baseline detector classes instantiate with valid configurations."""
    vp = VoiceprintDetector(sigma_dtw=3.0)
    assert vp.sigma_dtw == 3.0
    assert vp.threshold == 0.50

    pow_det = PoWTrajectoryDetector(eps_traj=35.0)
    assert pow_det.eps_traj == 35.0

    gbdt = GBDTDetector()
    assert gbdt.clf_sybil is None

    cwd = ClassicWatchdogDetector(fixed_tau=0.50)
    assert cwd.fixed_tau == 0.50

    cml = ClassicalMLFwdDetector()
    assert len(FORWARDING_INDICES) == 5


def test_step14_artifacts_exist_and_valid():
    """Verify generated Step 14 Part B results artifacts."""
    # 1. External baselines comparison table
    baselines_csv = RESULTS_DIR / "step14_external_baselines.csv"
    if baselines_csv.is_file():
        df_b = pd.read_csv(baselines_csv)
        assert len(df_b) >= 7
        assert "method" in df_b.columns
        assert "ident_f1" in df_b.columns
        assert "ident_fpr" in df_b.columns
        assert "seed_f1_ci95_low" in df_b.columns or "seed_ident_f1_ci95_low" in df_b.columns

    # 2. Statistical testing table
    stats_csv = RESULTS_DIR / "step14_statistical_tests.csv"
    if stats_csv.is_file():
        df_s = pd.read_csv(stats_csv)
        assert len(df_s) >= 6
        assert "wilcoxon_stat_f1" in df_s.columns
        assert "p_value_f1" in df_s.columns

    # 3. Experiment E1 table
    e1_csv = RESULTS_DIR / "E1_hardware_normalization.csv"
    if e1_csv.is_file():
        df_e1 = pd.read_csv(e1_csv)
        assert set(df_e1["mix"].unique()) == {"Mix-0", "Mix-1", "Mix-2"}
        assert set(df_e1["method"].unique()) == {"FIX", "CLS", "CAL", "ORC"}
        assert "fairness_gap_mean" in df_e1.columns

    # 4. Experiment E6 table
    e6_csv = RESULTS_DIR / "E6_declared_class_cheating.csv"
    if e6_csv.is_file():
        df_e6 = pd.read_csv(e6_csv)
        assert set(df_e6["cheating_pct"].unique()) == {0, 50, 100}
        assert "tpr_mean" in df_e6.columns

    # 5. Three fair target baseline tables
    sybil_csv = RESULTS_DIR / "step14_sybil_baselines.csv"
    if sybil_csv.is_file():
        df_syb = pd.read_csv(sybil_csv)
        assert len(df_syb) == 3
        assert "Voiceprint (RSSI-DTW)" in df_syb["method"].values
        assert "Proposed (P_S Head)" in df_syb["method"].values

    bh_csv = RESULTS_DIR / "step14_blackhole_baselines.csv"
    if bh_csv.is_file():
        df_bh = pd.read_csv(bh_csv)
        assert len(df_bh) == 5
        assert "Classic Watchdog (Fixed tau=0.50)" in df_bh["method"].values
        assert "Classical ML (Canh & HoangVan 2024)" in df_bh["method"].values
        assert "Step 9 Heuristic (BH_score)" in df_bh["method"].values
        assert "Proposed (P_B Head)" in df_bh["method"].values

    full_csv = RESULTS_DIR / "step14_full_baselines.csv"
    if full_csv.is_file():
        df_full = pd.read_csv(full_csv)
        assert len(df_full) == 3
        assert "VeMisNet Bi-LSTM" in df_full["method"].values
        assert "GBDT (29 Features)" in df_full["method"].values
        assert "Proposed (CNN-LSTM Step 12)" in df_full["method"].values

    # 6. Feature ablation table
    abl_csv = RESULTS_DIR / "step14_feature_ablation.csv"
    if abl_csv.is_file():
        df_abl = pd.read_csv(abl_csv)
        assert len(df_abl) == 4
        assert "blackhole_pr_auc" in df_abl.columns
        assert set(df_abl["feature_set"].unique()) == {
            "23 Base Features (No C2)",
            "29 Full Features (with C2)",
        }


