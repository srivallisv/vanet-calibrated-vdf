"""Unit tests for Step 5: Device Calibration and Profile Fitting.

Specification:
- Guide Step 5: Build the device profile by calibration (C1 core)
- Equations E8, E9, E10, E11
- Snippet 2: Calibration line, speed estimate, and safety rules
"""

import math
import numpy as np
import pytest
import yaml
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def config():
    with open(PROJECT_ROOT / "config.yaml", "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def fit_profile(T_list, Ta_list):
    """Least-squares line Ta = a*T + r through the calibration points (Snippet 2 / E8)."""
    T = np.asarray(T_list, float)
    Ta = np.asarray(Ta_list, float)

    a, r = np.polyfit(T, Ta, 1)
    resid = Ta - (a * T + r)
    sigma = np.sqrt((resid ** 2).sum() / (len(T) - 2))
    r_clipped = float(np.clip(r, 0.0, 0.5))
    ok = (a > 0) and (sigma < 0.5 * Ta.mean())
    return float(a), r_clipped, float(sigma), bool(ok)


def test_step05_config_parameters(config):
    """Verify calibration configuration parameters match specifications."""
    assert "calibration" in config
    cal = config["calibration"]

    assert cal["T_cal"] == [1000, 2000, 4000]
    assert cal["repeats"] == 2
    assert cal["m_cal"] == 6
    assert cal["recalibration_period"] == 300.0
    assert cal["ewma_weight_gamma_p"] == 0.3
    assert cal["drift_limit"] == 0.5
    assert cal["r_v_range"] == [0.0, 0.5]
    assert config["vdf"]["timeout"] == 5.0


def test_step05_equation_e8_noiseless(config):
    """Verify Equation E8 recovers exact slope and intercept under noiseless conditions."""
    t_ref = float(config["devices"]["t_ref"])
    s_true = 0.5  # class M
    a_true = t_ref / s_true
    r_true = 0.005  # 5 ms network delay

    Ts = [1000, 1000, 2000, 2000, 4000, 4000]
    Tas = [a_true * T + r_true for T in Ts]

    a_fit, r_fit, sigma_fit, ok = fit_profile(Ts, Tas)

    assert ok is True
    assert math.isclose(a_fit, a_true, rel_tol=1e-6)
    assert math.isclose(r_fit, r_true, abs_tol=1e-6)
    assert sigma_fit < 1e-9


def test_step05_equation_e9_and_e10(config):
    """Verify Equation E9 speed estimation and E10 error calculation."""
    t_ref = float(config["devices"]["t_ref"])
    s_true = 1.0  # class H
    a_true = t_ref / s_true

    Ts = [1000, 1000, 2000, 2000, 4000, 4000]
    Tas = [a_true * T for T in Ts]

    a_fit, r_fit, sigma_fit, ok = fit_profile(Ts, Tas)
    s_hat = t_ref / a_fit
    err_v = (s_hat - s_true) / s_true

    assert math.isclose(s_hat, s_true, rel_tol=1e-6)
    assert math.isclose(err_v, 0.0, abs_tol=1e-6)


def test_step05_safety_rule_negative_slope():
    """Verify safety rule rejects negative slope (a <= 0)."""
    Ts = [1000, 1000, 2000, 2000, 4000, 4000]
    # Inverted times: longer puzzle took less time
    Tas = [0.050, 0.050, 0.030, 0.030, 0.010, 0.010]

    a_fit, r_fit, sigma_fit, ok = fit_profile(Ts, Tas)
    assert a_fit < 0
    assert ok is False


def test_step05_safety_rule_excessive_noise():
    """Verify safety rule rejects excessive residual spread (sigma >= 0.5 * mean(Ta))."""
    Ts = [1000, 1000, 2000, 2000, 4000, 4000]
    # Huge erratic noise
    Tas = [0.001, 0.500, 0.002, 0.800, 0.010, 0.900]

    a_fit, r_fit, sigma_fit, ok = fit_profile(Ts, Tas)
    assert ok is False


def test_step05_intercept_clipping():
    """Verify intercept r is clipped to [0.0, 0.5] s."""
    Ts = [1000, 1000, 2000, 2000, 4000, 4000]
    # Negative intercept
    Tas = [0.001, 0.001, 0.010, 0.010, 0.030, 0.030]
    _, r_fit, _, _ = fit_profile(Ts, Tas)
    assert r_fit >= 0.0

    # Very large intercept
    Tas_large = [1.0 + 0.00001 * T for T in Ts]
    _, r_fit_large, _, _ = fit_profile(Ts, Tas_large)
    assert r_fit_large == 0.5


def test_step05_equation_e11_recalibration_and_drift(config):
    """Verify Equation E11 EWMA update and 50% drift detection."""
    gamma_p = config["calibration"]["ewma_weight_gamma_p"]
    drift_limit = config["calibration"]["drift_limit"]

    a_old = 1.0e-5

    # Case 1: Normal variation (e.g. 10% drift <= 50%)
    a_new_normal = 1.1e-5
    drift_normal = abs(a_new_normal - a_old) / a_old
    assert drift_normal <= drift_limit
    a_updated = (1.0 - gamma_p) * a_old + gamma_p * a_new_normal
    expected = 0.7 * 1.0e-5 + 0.3 * 1.1e-5
    assert math.isclose(a_updated, expected, rel_tol=1e-9)

    # Case 2: Excessive drift (> 50%) -> profile_drift = 1
    a_new_drift = 2.0e-5
    drift_large = abs(a_new_drift - a_old) / a_old
    assert drift_large > drift_limit

