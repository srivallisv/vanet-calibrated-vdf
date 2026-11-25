"""Tests for configuration compliance with Guide Appendix A and Rule 8.

Verifies:
1. config.yaml exists and contains every parameter from Guide Appendix A.
2. All parameter values, types, and ranges match the Appendix A specification.
3. Rule 8 enforcement: Code in src/ must load parameters from config, without hardcoding
   Appendix A numerical constants directly into algorithms.
"""

from pathlib import Path
import re
import pytest
from src.config_loader import load_config, get_config_path


@pytest.fixture(scope="module")
def cfg():
    """Load configuration dictionary once for all tests in module."""
    return load_config(force_reload=True)


def test_config_file_exists():
    """Verify config.yaml exists in workspace root."""
    config_path = get_config_path()
    assert config_path.is_file(), f"config.yaml does not exist at {config_path}"


def test_simulation_parameters(cfg):
    """Verify Simulation parameters (Guide Appendix A.2 updated by Decision D1.1)."""
    sim = cfg["simulation"]
    assert sim["grid_number"] == 4
    assert sim["grid_length"] == 250.0
    assert sim["speed_limit"] == 13.9
    assert sim["tls_guess"] is True
    assert sim["n_values"] == [50, 100, 150, 200, 250, 300]
    assert sim["sim_time"] == 600.0
    assert sim["warmup_time"] == 60.0
    assert sim["beacon_interval"] == 1.0
    assert sim["radio_range"] == 300.0
    assert sim["rsu_count"] == 3
    assert sim["rsu_ids"] == [0, 1, 2]
    assert sim["fog_link_delay"] == 0.002
    assert sim["seeds"] == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    assert sim["train_val_seeds"] == [1, 2, 3, 4, 5, 6, 7]
    assert sim["test_seeds"] == [8, 9, 10]
    assert sim["val_ratio"] == 0.15


def test_attackers_parameters(cfg):
    """Verify Attacker parameters (Guide Appendix A.2)."""
    atk = cfg["attackers"]
    assert atk["rho_values"] == [0.05, 0.10, 0.20, 0.30]
    assert atk["rho_default"] == 0.20
    assert atk["scenario_shares"]["S1"] == 0.25
    assert atk["scenario_shares"]["S2"] == 0.25
    assert atk["scenario_shares"]["S3"] == 0.50
    assert atk["k_values"] == [2, 3, 5]
    assert atk["p_values"] == [0.3, 0.5, 0.7, 1.0]
    assert atk["sybil_pos_offset"] == 30.0
    assert atk["sybil_speed_noise"] == 2.0
    assert atk["sybil_beacon_delay_step"] == 0.2


def test_devices_parameters(cfg):
    """Verify Device parameters (Guide Appendix A.2)."""
    dev = cfg["devices"]
    assert dev["classes"]["H"]["s"] == 1.0
    assert dev["classes"]["H"]["c"] == 4
    assert dev["classes"]["M"]["s"] == 0.5
    assert dev["classes"]["M"]["c"] == 2
    assert dev["classes"]["L"]["s"] == 0.25
    assert dev["classes"]["L"]["c"] == 1

    assert dev["mixes"]["Mix-0"] == {"H": 100, "M": 0, "L": 0}
    assert dev["mixes"]["Mix-1"] == {"H": 30, "M": 40, "L": 30}
    assert dev["mixes"]["Mix-2"] == {"H": 20, "M": 30, "L": 50}

    assert dev["sigma_dev"] == 0.10
    assert dev["sigma_L"] == 0.08
    assert dev["modulus_bits"] == 2048
    assert dev["t_ref"] > 0.0
    assert dev.get("t_ref_is_provisional") is False


def test_vdf_parameters(cfg):
    """Verify VDF parameters (Guide Appendix A.2 & Decision D4.7 difficulty scaling)."""
    vdf = cfg["vdf"]
    scale = vdf.get("difficulty_scale", 10)
    assert scale == 10
    assert vdf["T_min"] == 500 * scale
    assert vdf["T_max"] == 3000 * scale
    assert vdf["broadcast_period"] == 10.0
    assert vdf["timeout"] == 5.0
    assert vdf["weight_density"] == 0.45
    assert vdf["weight_threat"] == 0.35
    assert vdf["weight_speed"] == 0.20
    assert vdf["N_max"] == 300
    assert vdf["v_max"] == 13.9
    assert vdf["active_method"] == "CAL"  # Guide Step 6.7: default is CAL; FIX is run-level override for V0


def test_calibration_parameters(cfg):
    """Verify Calibration parameters (Guide Appendix A.2 scaled by difficulty_scale)."""
    cal = cfg["calibration"]
    scale = cfg["vdf"].get("difficulty_scale", 10)
    assert cal["T_cal"] == [100 * scale, 200 * scale, 400 * scale]
    assert cal["repeats"] == 2
    assert cal["m_cal"] == 6
    assert cal["recalibration_period"] == 300.0
    assert cal["ewma_weight_gamma_p"] == 0.3
    assert cal["drift_limit"] == 0.5
    assert cal["r_v_range"] == [0.0, 0.5]
    assert cal["delta_0"] == 0.05
    assert cal["z_tol"] == 2.0
    assert cal["epsilon"] == 1e-6


def test_layer1_parameters(cfg):
    """Verify Layer-1 parameters (Guide Appendix A.2 & Decision D4.9 d_min floor)."""
    l1 = cfg["layer1"]
    assert l1["d_min"] == 1.0
    assert l1["window_W"] == 7
    assert l1["lambda_hist"] == 0.3
    assert l1["k_g"] == 1.5
    assert l1["clip_T_g"] == [0.10, 0.95]
    assert l1["buffer_B"] == 200
    assert l1["clip_T_ss"] == [0.20, 0.80]
    assert l1["cv_max_percentile"] == 95
    assert l1["cv_max_window_s"] == 100.0
    assert l1["cv_max_floor"] == 0.05


def test_black_hole_parameters(cfg):
    """Verify Black-Hole parameters (Guide Appendix A.2)."""
    bh = cfg["black_hole"]
    assert bh["packet_interval"] == 2.0
    assert bh["packet_size_bytes"] == 512
    assert bh["dest_change_interval"] == 30.0
    assert bh["tau_fw"] == 0.3
    assert bh["hop_cap"] == 15
    assert bh["forwarding_window_W_f"] == 30.0  # D9.2 adopted after S9.1 (was 10.0 in Guide)
    assert bh["beta_prior_alpha"] == 1.0
    assert bh["beta_prior_beta"] == 1.0
    assert bh["n_0"] == 5
    assert bh["floor_FRexp"] == 0.05
    assert bh["clip_T_bh"] == [0.20, 0.80]
    assert bh["buffer_B_BH"] == 200


def test_detector_parameters(cfg):
    """Verify CNN-LSTM Detector parameters (Guide Appendix A.2)."""
    det = cfg["detector"]
    assert det["inputs_F"] == 29
    assert det["inputs_base_F"] == 23
    assert det["outputs"] == 2
    assert det["outputs_base"] == 1
    assert det["conv1d_filters"] == 64
    assert det["conv1d_kernel"] == 3
    assert det["maxpool_size"] == 2
    assert det["conv_dropout"] == 0.3
    assert det["lstm_units"] == 64
    assert det["lstm_dropout"] == 0.3
    assert det["dense_units"] == 32
    assert det["learning_rate"] == 0.001
    assert det["batch_size"] == 256
    assert det["epochs"] == 100
    assert det["patience"] == 10
    assert det["beta_fbeta"] == 1.5
    assert det["class_weight_cap"] == 10.0
    assert det["trust_past_weight"] == 0.7
    assert det["trust_new_weight"] == 0.3


def test_router_parameters(cfg):
    """Verify DQN Router parameters (Guide Appendix A.2)."""
    rtr = cfg["router"]
    assert rtr["state_size"] == 11
    assert rtr["base_state_size"] == 9
    assert rtr["hidden_layers"] == [64, 64]
    assert rtr["gamma"] == 0.95
    assert rtr["epsilon_start"] == 0.10
    assert rtr["epsilon_end"] == 0.01
    assert rtr["epsilon_decay"] == 0.999
    assert rtr["replay_buffer_size"] == 20000
    assert rtr["batch_size"] == 64
    assert rtr["target_update_steps"] == 200
    assert rtr["episodes"] == 3000
    assert rtr["reward_pdr"] == 0.40
    assert rtr["reward_delay"] == 0.25
    assert rtr["reward_baseline"] == 0.15
    assert rtr["reward_sec_risk"] == 0.20
    assert rtr["end_reward_success"] == 1.0
    assert rtr["end_reward_failure"] == -1.0
    assert rtr["test_journeys"] == 500


def test_statistics_parameters(cfg):
    """Verify Statistics parameters (Guide Appendix A.2)."""
    stat = cfg["statistics"]
    assert stat["seeds_per_comparison"] == 10
    assert stat["grid_seeds_small"] == 3
    assert stat["grid_seeds_medium"] == 5
    assert stat["significance_alpha"] == 0.05
    assert stat["p_adjust_method"] == "holm"


def test_reproducibility_parameters(cfg):
    """Verify Reproducibility seeds and run-id format (Prompt Rule 14 & Guide Step 16)."""
    rep = cfg["reproducibility"]
    assert rep["numpy_seed"] == 42
    assert rep["tensorflow_seed"] == 42
    assert rep["pythonhashseed"] == 42
    assert rep["run_id_format"] == "s{seed:02d}_n{N:03d}_r{rho_percent:02d}_m{mix}_a{scenario}_p{p_percent:03d}"


def test_no_hardcoded_parameters_in_src():
    """Rule 8: Verify no hard-coded copies of Appendix A parameters exist in src/*.py.

    This test scans all Python files in src/ (excluding data_dictionary.csv docstrings/metadata)
    to ensure implementation code does not embed magic numbers directly.
    """
    src_dir = Path(__file__).resolve().parent.parent / "src"
    py_files = list(src_dir.glob("*.py"))
    assert len(py_files) > 0, "No python source files found in src/"

    # Parameters that must not be hardcoded as magic assignment/arithmetic literals
    forbidden_patterns = [
        (r"\bW\s*=\s*7\b", "Hardcoded window W=7"),
        (r"\bW_f\s*=\s*10\b", "Hardcoded W_f=10"),
        (r"\blambda_hist\s*=\s*0\.3\b", "Hardcoded lambda_hist=0.3"),
        (r"\bgamma_p\s*=\s*0\.3\b", "Hardcoded gamma_p=0.3"),
        (r"\bz_tol\s*=\s*2(?:\.0)?\b", "Hardcoded z_tol=2.0"),
        (r"\bdelta_0\s*=\s*0\.05\b", "Hardcoded delta_0=0.05"),
        (r"\b0\.45\s*\*\s*D_n", "Hardcoded difficulty weight 0.45"),
        (r"\b0\.35\s*\*\s*L_n", "Hardcoded difficulty weight 0.35"),
        (r"\b0\.20\s*\*\s*\(1\s*-\s*S_n\)", "Hardcoded difficulty weight 0.20"),
        (r"\bfog_link_delay\s*=\s*0\.002\b", "Hardcoded fog delay 0.002"),
    ]

    violations = []
    for py_file in py_files:
        if py_file.name == "data_dictionary.py":
            # data_dictionary contains documentation strings describing equations E1-E45
            continue
        content = py_file.read_text(encoding="utf-8")
        for pattern, desc in forbidden_patterns:
            matches = re.findall(pattern, content)
            if matches:
                violations.append(f"{py_file.name}: {desc} (matched '{pattern}')")

    assert not violations, f"Rule 8 violations found:\n" + "\n".join(violations)

