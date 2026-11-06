"""Traffic generator and trip generator for VANET C1+C2 project.

Specification:
- Guide Step 1: For each seed and each N, generate random trips so that the number of
  vehicles in the network is stable and close to N after the warm-up (within 5 percent).
"""

from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET
from typing import Dict, List, Tuple
import numpy as np

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config_loader import load_config

SUMO_HOME = Path("tools/sumo-1.20.0").resolve()
RANDOM_TRIPS = SUMO_HOME / "tools" / "randomTrips.py"
SUMO_BIN = SUMO_HOME / "bin" / "sumo.exe"

# Calibrated insertion periods (seconds per vehicle) to achieve steady-state N vehicles in [60, 600]
CALIBRATED_PERIODS: Dict[int, float] = {
    50: 2.250,
    100: 1.160,
    150: 0.832,
    200: 0.6687,
    250: 0.5769,
    300: 0.5190,
}


def get_period_for_n(n: int) -> float:
    """Return calibrated insertion period for target vehicle count N."""
    if n in CALIBRATED_PERIODS:
        return CALIBRATED_PERIODS[n]
    # Interpolate if necessary
    known_n = sorted(CALIBRATED_PERIODS.keys())
    known_p = [CALIBRATED_PERIODS[k] for k in known_n]
    return float(np.interp(n, known_n, known_p))


def generate_routes_for_run(
    seed: int,
    n: int,
    net_file: Path = Path("sim/grid.net.xml"),
    output_rou: Path = None,
    sim_end_time: float = 700.0,
) -> Path:
    """Generate SUMO route file using randomTrips.py."""
    if output_rou is None:
        output_rou = Path(f"sim/routes_s{seed:02d}_n{n:03d}.rou.xml")

    output_rou.parent.mkdir(parents=True, exist_ok=True)
    p = get_period_for_n(n)

    cmd = [
        sys.executable,
        str(RANDOM_TRIPS),
        "-n", str(net_file),
        "-e", str(sim_end_time),
        "-p", f"{p:.4f}",
        "--seed", str(seed),
        "-r", str(output_rou),
    ]

    subprocess.run(cmd, check=True, capture_output=True)
    return output_rou


def verify_active_vehicles(
    net_file: Path,
    rou_file: Path,
    target_n: int,
    warmup_s: float = 60.0,
    sim_end_s: float = 600.0,
) -> Tuple[float, float, bool]:
    """Run SUMO headless to measure mean active vehicles in [warmup_s, sim_end_s]."""
    summary_xml = rou_file.with_suffix(".summary.xml")

    cmd = [
        str(SUMO_BIN),
        "-n", str(net_file),
        "-r", str(rou_file),
        "--summary-output", str(summary_xml),
        "--no-step-log", "true",
        "-e", str(sim_end_s),
    ]

    subprocess.run(cmd, check=True, capture_output=True)

    tree = ET.parse(summary_xml)
    steps = tree.getroot().findall("step")
    running = [
        int(s.get("running"))
        for s in steps
        if warmup_s <= float(s.get("time")) <= sim_end_s
    ]

    mean_count = float(np.mean(running))
    err_pct = abs(mean_count - target_n) / target_n * 100.0
    passed = err_pct <= 5.0

    # Cleanup temp summary
    if summary_xml.exists():
        summary_xml.unlink()

    return mean_count, err_pct, passed


def generate_and_verify_all(seeds: List[int] = None, n_values: List[int] = None) -> List[dict]:
    """Generate and verify routes across all specified seeds and densities."""
    cfg = load_config()
    if seeds is None:
        seeds = cfg["simulation"]["seeds"]
    if n_values is None:
        n_values = cfg["simulation"]["n_values"]

    net_file = Path("sim/grid.net.xml")
    results = []

    for seed in seeds:
        for n in n_values:
            rou_file = Path(f"sim/routes_s{seed:02d}_n{n:03d}.rou.xml")
            generate_routes_for_run(seed=seed, n=n, net_file=net_file, output_rou=rou_file)
            mean_cnt, err_pct, passed = verify_active_vehicles(net_file, rou_file, target_n=n)
            results.append({
                "seed": seed,
                "N": n,
                "mean_active": mean_cnt,
                "error_pct": err_pct,
                "passed": passed,
                "file": str(rou_file),
            })
            print(f"Seed {seed:02d}, N={n:03d}: mean={mean_cnt:.1f} (err={err_pct:.2f}%) -> {'PASS' if passed else 'FAIL'}")

    return results


if __name__ == "__main__":
    cfg = load_config()
    # Test pilot: seed 1 across all densities
    test_seeds = [1]
    res = generate_and_verify_all(seeds=test_seeds, n_values=cfg["simulation"]["n_values"])
    all_passed = all(r["passed"] for r in res)
    print(f"\nPilot Seed 1 Verification: {'ALL PASSED' if all_passed else 'SOME FAILED'}")
