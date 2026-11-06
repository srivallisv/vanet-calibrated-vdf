"""Unified single-run driver for VANET C1+C2 project.

Specification:
- Prompt line 261: driven by scripts/run_one.py --seed --N --rho --mix --scenario --p
- Writes SUMO routes, generates vehicle & attacker roster, configures run id (Guide Step 16),
  runs simulation, and verifies the vehicle-count rule (within 5% of N).
"""

from pathlib import Path
import argparse
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.run_simulation import run_sim


def main():
    parser = argparse.ArgumentParser(description="Run a single simulation experiment")
    parser.add_argument("--seed", type=int, default=1, help="Random seed (1 to 10)")
    parser.add_argument("--N", type=int, default=150, help="Target vehicle capacity (100, 150, 200, 250, 300)")
    parser.add_argument("--rho", type=float, default=0.20, help="Attacker fraction (0.0 to 0.40)")
    parser.add_argument("--mix", type=str, default="Mix-1", choices=["Mix-0", "Mix-1", "Mix-2"], help="Fleet hardware mix")
    parser.add_argument("--scenario", type=str, default="mixed", choices=["S0", "S1", "S2", "S3", "mixed"], help="Threat scenario")
    parser.add_argument("--p", type=float, default=1.0, help="Black-hole / gray-hole drop probability")
    parser.add_argument("--sim-time", type=float, default=600.0, help="Simulation duration in seconds")
    parser.add_argument("--run-id", type=str, default=None, help="Custom run ID override")
    parser.add_argument("--enable-fcd", action="store_true", default=False, help="Capture SUMO FCD output for ground truth verification")
    parser.add_argument("--port", type=int, default=9999, help="TCP port for veins_launchd")
    args = parser.parse_args()

    rho_pct = int(round(args.rho * 100))
    p_pct = int(round(args.p * 100))
    run_id = args.run_id or f"s{args.seed:02d}_n{args.N:03d}_r{rho_pct:02d}_m{args.mix}_a{args.scenario}_p{p_pct:03d}"

    fcd_path = None
    if args.enable_fcd:
        fcd_path = PROJECT_ROOT / "logs" / run_id / "fcd_output.xml"

    print(f"=== Starting Run: {run_id} ===")
    print(f"Parameters: seed={args.seed}, N={args.N}, rho={args.rho}, mix={args.mix}, scenario={args.scenario}, p={args.p}")

    result = run_sim(
        seed=args.seed,
        n=args.N,
        sim_time_s=args.sim_time,
        rho=args.rho,
        scenario=args.scenario,
        mix=args.mix,
        p=args.p,
        run_id=run_id,
        fcd_output_path=fcd_path,
        port=args.port,
    )

    print(f"Run completed with return code {result['returncode']} in {result['elapsed_seconds']:.2f} s")
    print(f"Logs directory: logs/{run_id}")
    return result["returncode"]


if __name__ == "__main__":
    sys.exit(main())
