"""Run Clean Mix-0 simulations for seeds 2, 3, 4, and 5.

Required for Step 9 item 8 FR_exp calibration on honest runs.
"""

import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
from scripts.run_simulation import run_sim


def main():
    seeds = [2, 3, 4, 5]
    for s in seeds:
        run_id = f"s{s:02d}_n150_r00_m0_aS0_p000"
        print(f"\n========================================================", flush=True)
        print(f"Starting Clean Mix-0 Seed {s}: {run_id}", flush=True)
        print(f"========================================================", flush=True)
        t0 = time.time()
        res = run_sim(
            seed=s,
            n=150,
            sim_time_s=600.0,
            rho=0.0,
            scenario="S0",
            mix="Mix-0",
            p=0.0,
            run_id=run_id,
        )
        dur = time.time() - t0
        print(f"Finished {run_id} in {dur:.2f} s (returncode: {res.get('returncode')})", flush=True)
        if res.get("returncode") != 0:
            print(f"ERROR: {run_id} failed!", flush=True)
            sys.exit(1)


if __name__ == "__main__":
    main()

