"""Benchmark one simulation run at N = 300 (seed 1, Mix-1, rho = 0.20, mixed attackers).

Measures:
- Wall-clock time
- Peak RAM usage
- Disk usage of the resulting log directory
- Run completion and packet accounting verification

Saves output to results/step10_benchmark_n300.json.
"""

from pathlib import Path
import ctypes
import json
import os
import sys
import threading
import time

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.run_simulation import run_sim, format_run_id

class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ('dwLength', ctypes.c_ulong),
        ('dwMemoryLoad', ctypes.c_ulong),
        ('ullTotalPhys', ctypes.c_ulonglong),
        ('ullAvailPhys', ctypes.c_ulonglong),
        ('ullTotalPageFile', ctypes.c_ulonglong),
        ('ullAvailPageFile', ctypes.c_ulonglong),
        ('ullTotalVirtual', ctypes.c_ulonglong),
        ('ullAvailVirtual', ctypes.c_ulonglong),
        ('ullAvailExtendedVirtual', ctypes.c_ulonglong),
    ]

def get_avail_phys_bytes() -> int:
    stat = MEMORYSTATUSEX()
    stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
    return int(stat.ullAvailPhys)

def get_total_phys_bytes() -> int:
    stat = MEMORYSTATUSEX()
    stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
    return int(stat.ullTotalPhys)

def get_dir_size_bytes(directory: Path) -> int:
    total = 0
    if not directory.exists():
        return 0
    for entry in directory.rglob('*'):
        if entry.is_file():
            total += entry.stat().st_size
    return total


def main():
    seed = 1
    n = 300
    rho = 0.20
    mix = "Mix-1"
    scenario = "mixed"
    run_id = format_run_id(seed=seed, n=n, rho=rho, mix=mix, scenario=scenario)
    log_dir = PROJECT_ROOT / "logs" / run_id

    print(f"=== Benchmarking N=300 Simulation Run ===")
    print(f"Run ID: {run_id}")
    print(f"Parameters: seed={seed}, N={n}, rho={rho}, mix={mix}, scenario={scenario}")

    total_ram = get_total_phys_bytes()
    initial_avail_ram = get_avail_phys_bytes()
    initial_used_ram = total_ram - initial_avail_ram
    print(f"Total Physical RAM: {total_ram / (1024**3):.2f} GB")
    print(f"Initial Available RAM: {initial_avail_ram / (1024**3):.2f} GB")

    stop_event = threading.Event()
    min_avail_ram = [initial_avail_ram]
    max_used_ram = [initial_used_ram]

    def monitor():
        while not stop_event.is_set():
            avail = get_avail_phys_bytes()
            used = total_ram - avail
            if avail < min_avail_ram[0]:
                min_avail_ram[0] = avail
            if used > max_used_ram[0]:
                max_used_ram[0] = used
            time.sleep(0.5)

    monitor_thread = threading.Thread(target=monitor, daemon=True)
    monitor_thread.start()

    t_start = time.time()
    try:
        sim_res = run_sim(
            seed=seed,
            n=n,
            sim_time_s=600.0,
            rho=rho,
            scenario=scenario,
            mix=mix,
            run_id=run_id,
        )
    finally:
        stop_event.set()
        monitor_thread.join(timeout=2.0)

    t_wall = time.time() - t_start

    # Calculations
    peak_delta_ram_mb = max(0, (max_used_ram[0] - initial_used_ram) / (1024**2))
    disk_size_bytes = get_dir_size_bytes(log_dir)
    disk_size_mb = disk_size_bytes / (1024**2)

    # Verification of output files
    packets_file = log_dir / "packets.csv"
    beacons_file = log_dir / "beacons.csv"
    tp_file = log_dir / "true_positions.csv"

    has_packets = packets_file.exists() and packets_file.stat().st_size > 0
    has_beacons = beacons_file.exists() and beacons_file.stat().st_size > 0
    has_tp = tp_file.exists() and tp_file.stat().st_size > 0

    # Check max simulation time from packets or beacons
    max_t_sim = 0.0
    if has_beacons:
        import pandas as pd
        df_b = pd.read_csv(beacons_file, usecols=["t"])
        if len(df_b) > 0:
            max_t_sim = float(df_b["t"].max())

    benchmark_data = {
        "run_id": run_id,
        "seed": seed,
        "N": n,
        "rho": rho,
        "mix": mix,
        "scenario": scenario,
        "wall_clock_seconds": round(t_wall, 2),
        "wall_clock_minutes": round(t_wall / 60.0, 2),
        "sim_returncode": sim_res.get("returncode", -1),
        "total_ram_gb": round(total_ram / (1024**3), 2),
        "initial_avail_ram_gb": round(initial_avail_ram / (1024**3), 2),
        "min_avail_ram_gb": round(min_avail_ram[0] / (1024**3), 2),
        "peak_ram_delta_mb": round(peak_delta_ram_mb, 2),
        "disk_usage_mb": round(disk_size_mb, 2),
        "disk_usage_bytes": disk_size_bytes,
        "has_packets_csv": has_packets,
        "has_beacons_csv": has_beacons,
        "has_true_positions_csv": has_tp,
        "max_sim_time_s": max_t_sim,
        "finished_at_600s": max_t_sim >= 595.0,
    }

    out_json = PROJECT_ROOT / "results" / "step10_benchmark_n300.json"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(benchmark_data, f, indent=2)

    print("\n=== Benchmark Results ===")
    print(f"Wall-clock time: {benchmark_data['wall_clock_seconds']} s ({benchmark_data['wall_clock_minutes']} min)")
    print(f"Peak RAM increase: {benchmark_data['peak_ram_delta_mb']} MB")
    print(f"Disk usage: {benchmark_data['disk_usage_mb']} MB")
    print(f"Simulation return code: {benchmark_data['sim_returncode']}")
    print(f"Finished at t=600s: {benchmark_data['finished_at_600s']} (max t = {max_t_sim:.2f} s)")
    print(f"Saved to: {out_json}")


if __name__ == "__main__":
    main()

