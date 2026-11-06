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

# Calibrated insertion periods (seconds per vehicle) to achieve steady-state N vehicles in [60, 600] on 4x4 grid
CALIBRATED_PERIODS: Dict[int, float] = {
    50: 1.8765,
    100: 1.1062,
    150: 0.8822,
    200: 0.7457,
    250: 0.6590,
    300: 0.6030,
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
    max_retries: int = 6,
) -> Tuple[Path, float, float, bool]:
    """Generate SUMO route file using randomTrips.py, tuning insertion period until vehicle count is within 5% of N."""
    if output_rou is None:
        output_rou = Path(f"sim/routes_s{seed:02d}_n{n:03d}.rou.xml")

    output_rou.parent.mkdir(parents=True, exist_ok=True)

    def eval_p(p_val: float) -> Tuple[float, float, bool]:
        cmd = [
            sys.executable,
            str(RANDOM_TRIPS),
            "-n", str(net_file),
            "-e", str(sim_end_time),
            "-p", f"{p_val:.4f}",
            "--seed", str(seed),
            "-r", str(output_rou),
        ]
        subprocess.run(cmd, check=True, capture_output=True)
        return verify_active_vehicles(net_file, output_rou, target_n=n)

    p0 = get_period_for_n(n)
    m0, e0, ok0 = eval_p(p0)
    if ok0 and e0 <= 3.5:
        return output_rou, m0, e0, True

    # Step 1: Damped proportional adjustment
    p1 = p0 * (1.0 + 0.6 * (m0 - n) / n)
    p1 = max(0.1, min(10.0, p1))
    m1, e1, ok1 = eval_p(p1)
    if ok1 and e1 <= 3.5:
        return output_rou, m1, e1, True

    # Secant search if needed
    for _ in range(max_retries):
        if ok1 and e1 <= 4.0:
            return output_rou, m1, e1, True
        if abs(m1 - m0) < 1e-4:
            p_next = p1 * 1.05
        else:
            p_next = p1 - (m1 - n) * (p1 - p0) / (m1 - m0)
        p0, m0 = p1, m1
        p1 = max(0.1, min(10.0, p_next))
        m1, e1, ok1 = eval_p(p1)
        if ok1 and e1 <= 4.0:
            return output_rou, m1, e1, True

    return output_rou, m1, e1, e1 <= 5.0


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


def generate_and_verify_all(seeds: List[int] = None, n_values: List[int] = None, save_report: bool = True) -> List[dict]:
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
            _, mean_cnt, err_pct, passed = generate_routes_for_run(seed=seed, n=n, net_file=net_file, output_rou=rou_file)
            results.append({
                "seed": seed,
                "N": n,
                "mean_active": mean_cnt,
                "error_pct": err_pct,
                "passed": passed,
                "file": str(rou_file),
            })
            print(f"Seed {seed:02d}, N={n:03d}: mean={mean_cnt:.1f} (err={err_pct:.2f}%) -> {'PASS' if passed else 'FAIL'}")

    if save_report:
        import json
        rep_file = PROJECT_ROOT / "docs" / "traffic_density_report.json"
        rep_file.parent.mkdir(parents=True, exist_ok=True)
        with open(rep_file, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2)

    return results


if __name__ == "__main__":
    cfg = load_config()
    # Generate and verify all 10 seeds x 6 densities (60 files)
    res = generate_and_verify_all(seeds=cfg["simulation"]["seeds"], n_values=cfg["simulation"]["n_values"])
    all_passed = all(r["passed"] for r in res)
    max_err = max(r["error_pct"] for r in res)
    print(f"\nAll 60 Route Files Verification: {'ALL PASSED' if all_passed else 'SOME FAILED'} (Max error: {max_err:.2f}%)")
