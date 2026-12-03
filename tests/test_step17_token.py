"""D17.1 unlinkable profile token: quantisation and time-aware profile lookup."""
import numpy as np
import pandas as pd
from src.vdf_scoring import profile_to_token, score_vdf_dataset

TOK = {"enabled": True, "a_step": 0.20, "r_mode": "ref", "sigma_buckets": [0.10, 0.25]}


def test_token_quantises_and_hides_vehicle_values():
    a1, r1, s1 = profile_to_token(2.90e-5, 0.0011, 0.088, TOK, 0.00517)
    a2, r2, s2 = profile_to_token(2.91e-5, 0.0071, 0.069, TOK, 0.00517)
    assert (a1, r1, s1) == (a2, r2, s2)            # two different vehicles share one token
    assert r1 == 0.00517 and s1 == 0.10
    assert abs(np.log(a1 / 2.90e-5)) <= np.log1p(0.20) / 2 + 1e-12


def test_time_aware_lookup_uses_profile_valid_at_send_time():
    prof = pd.DataFrame({"phys_id": [1, 1], "t_calibrated": [1.0, 100.0], "a_v": [1e-5, 2e-5], "r_v": [0.005, 0.005],
                         "sigma_rel": [0.05, 0.05], "profile_ok": [1, 1]})
    ev = pd.DataFrame({"identity_id": ["a", "a"], "phys_id": [1, 1], "t_send": [50.0, 150.0], "T": [10000, 10000],
                       "Ta": [0.105, 0.205], "no_response": [0, 0], "in_range": [1, 1], "busy_calibrating": [0, 0],
                       "device_class": ["H", "H"], "true_speed_factor": [1.0, 1.0]})
    out = score_vdf_dataset(ev, prof, r_ref=0.005).sort_values("t_send")
    assert np.allclose(out["vdf_Te_CAL"].values, [1e-5 * 10000 + 0.005, 2e-5 * 10000 + 0.005])
