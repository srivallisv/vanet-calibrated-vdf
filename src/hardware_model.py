"""Hardware Differences Modeling for VANET C1+C2 Project.

Specification:
- Guide Step 2: Model hardware differences
  - Appendix D Snippet 1 benchmark on real device
  - Class profiles: H (s=1.0, c=4), M (s=0.5, c=2), L (s=0.25, c=1) marked 'assumed'
  - Fleet mixes:
      Mix-0 = (1.00, 0.00, 0.00)
      Mix-1 = (0.30, 0.40, 0.30)
      Mix-2 = (0.20, 0.30, 0.50)
  - Unit variation: s_v = s_class * exp(Z), Z ~ Normal(0, sigma_dev^2), sigma_dev = 0.10
  - Ground truth only: true_speed_factor, device_class_true
"""

import json
from pathlib import Path
import random
import secrets
import statistics
import time
from typing import Dict, List, Optional, Tuple, Union
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent

CLASS_PROFILES = {
    "H": {"s": 1.0, "c": 4, "status": "assumed", "description": "High-tier OBU (reference device)"},
    "M": {"s": 0.5, "c": 2, "status": "assumed", "description": "Mid-tier OBU"},
    "L": {"s": 0.25, "c": 1, "status": "assumed", "description": "Low-tier OBU"},
}

MIX_SHARES = {
    "Mix-0": {"H": 1.00, "M": 0.00, "L": 0.00},
    "Mix-1": {"H": 0.30, "M": 0.40, "L": 0.30},
    "Mix-2": {"H": 0.20, "M": 0.30, "L": 0.50},
}


def is_prime(n: int, rounds: int = 20) -> bool:
    """Miller-Rabin primality test (Guide Appendix D Snippet 1)."""
    if n < 4:
        return n in (2, 3)
    if n % 2 == 0:
        return False
    d, r = n - 1, 0
    while d % 2 == 0:
        d //= 2
        r += 1
    for _ in range(rounds):
        a = random.randrange(2, n - 1)
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def rand_prime(bits: int) -> int:
    """Generate a random prime of the given bit length."""
    while True:
        c = random.getrandbits(bits) | (1 << (bits - 1)) | 1
        if is_prime(c):
            return c


def squarings_time(n: int, T: int) -> float:
    """Measure the time in seconds to perform T sequential modular squarings modulo n."""
    x = secrets.randbelow(n - 2) + 2
    y = x
    t0 = time.perf_counter()
    for _ in range(T):
        y = (y * y) % n
    return time.perf_counter() - t0


def run_vdf_benchmark(
    n_bits: int = 2048,
    T_bench: int = 1500,
    repeats: int = 7,
    seed: Optional[int] = 42,
) -> Dict[str, Union[float, List[float], bool]]:
    """Run Guide Appendix D Snippet 1 benchmark on the host device.

    Returns:
        dict with:
            n_bits: int
            T_bench: int
            repeats: list of float (seconds per squaring for each repeat)
            t_dev: float (median time per squaring in seconds)
            t_dev_us: float (median time in microseconds)
            diffs_pct: list of float (percent deviation from median for each repeat)
            max_diff_pct: float (maximum percent deviation from median)
            all_within_10_pct: bool (Guide Done-when criterion)
    """
    if seed is not None:
        random.seed(seed)

    p = rand_prime(n_bits // 2)
    q = rand_prime(n_bits // 2)
    n_rsa = p * q

    # Warm-up (200 squarings)
    squarings_time(n_rsa, 200)

    # 7 benchmark repeats
    reps = [squarings_time(n_rsa, T_bench) / T_bench for _ in range(repeats)]
    t_dev = statistics.median(reps)
    diffs_pct = [abs(r - t_dev) / t_dev * 100.0 for r in reps]
    max_diff = max(diffs_pct)
    all_within_10 = all(d < 10.0 for d in diffs_pct)

    return {
        "n_bits": n_bits,
        "T_bench": T_bench,
        "reps_seconds": reps,
        "t_dev_seconds": t_dev,
        "t_dev_us": t_dev * 1e6,
        "diffs_from_median_pct": diffs_pct,
        "max_diff_pct": max_diff,
        "all_within_10_pct": all_within_10,
    }


def generate_device_classes_table(output_path: Optional[Path] = None) -> pd.DataFrame:
    """Generate device_classes.csv as specified in Guide Step 2.6."""
    rows = []
    for cls_name, prof in CLASS_PROFILES.items():
        rows.append({
            "class": cls_name,
            "s": prof["s"],
            "c": prof["c"],
            "status": prof["status"],
        })
    df = pd.DataFrame(rows)
    if output_path is not None:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(output_path, index=False)
    return df


def assign_device_classes_and_speeds(
    vehicle_ids: List[str],
    mix: str = "Mix-1",
    seed: int = 42,
    sigma_dev: float = 0.10,
) -> pd.DataFrame:
    """Assign ground-truth device class and hidden speed factor to vehicles.

    Guide Step 2.5:
        s_v = s_class * exp(Z) with Z ~ Normal(0, sigma_dev^2), sigma_dev = 0.10
    """
    if mix not in MIX_SHARES:
        raise ValueError(f"Unknown fleet mix '{mix}'. Valid mixes: {list(MIX_SHARES.keys())}")

    rng = np.random.default_rng(seed)
    classes = ["H", "M", "L"]
    probs = [MIX_SHARES[mix][c] for c in classes]

    drawn_classes = rng.choice(classes, size=len(vehicle_ids), p=probs)
    z_values = rng.normal(loc=0.0, scale=sigma_dev, size=len(vehicle_ids))

    records = []
    for vid, cls, z in zip(vehicle_ids, drawn_classes, z_values):
        s_class = CLASS_PROFILES[cls]["s"]
        c_cores = CLASS_PROFILES[cls]["c"]
        s_v = s_class * np.exp(z)
        records.append({
            "phys_id": str(vid),
            "device_class_true": cls,
            "cores": c_cores,
            "base_speed": s_class,
            "true_speed_factor": s_v,
        })

    return pd.DataFrame(records)


def verify_class_shares(
    n_vehicles: int = 1000,
    mix: str = "Mix-1",
    seed: int = 42,
    tolerance: float = 0.03,
) -> Tuple[Dict[str, float], Dict[str, float], bool]:
    """Verify that simulated class shares match the mix within tolerance (3 points).

    Guide Step 2 Done When:
        'Across 1,000 simulated vehicles, the class shares are within 3 points of the chosen mix.'
    """
    vids = [str(i) for i in range(n_vehicles)]
    df = assign_device_classes_and_speeds(vids, mix=mix, seed=seed)

    actual_shares = {}
    expected_shares = MIX_SHARES[mix]
    all_passed = True

    for cls in ["H", "M", "L"]:
        actual = (df["device_class_true"] == cls).mean()
        expected = expected_shares[cls]
        actual_shares[cls] = actual
        if abs(actual - expected) > tolerance:
            all_passed = False

    return actual_shares, expected_shares, all_passed

