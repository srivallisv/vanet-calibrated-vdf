"""Simulation runner for VANET C1+C2 project.

Drives OMNeT++ / Veins / SUMO headless simulation runs.
"""

from pathlib import Path
import argparse
import os
import shutil
import socket
import subprocess
import sys
import time

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
PYTHON_EXE = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
LAUNCHD_PY = PROJECT_ROOT / "tools" / "veins-5.3.1" / "bin" / "veins_launchd"
SUMO_EXE = PROJECT_ROOT / "tools" / "sumo-1.20.0" / "bin" / "sumo.exe"
OMNET_BASH = PROJECT_ROOT / "tools" / "omnet_bash.cmd"


def wait_for_port(port: int = 9999, timeout: float = 10.0) -> bool:
    """Wait for veins_launchd to listen on the given TCP port."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1.0):
                return True
        except (socket.timeout, ConnectionRefusedError, OSError):
            time.sleep(0.3)
    return False


def format_run_id(seed: int, n: int, rho: float, mix: str, scenario: str, p: float = None) -> str:
    """Generate standardized run ID according to Guide Step 16 and Prompt decisions."""
    rho_pct = int(round(rho * 100))
    mix_clean = mix.lower().replace("mix-", "").replace("mix", "")
    mix_code = f"m{mix_clean}"

    if scenario.lower() == "mixed":
        scen_code = "aMIX"
        p_code = "pMIX"
    else:
        scen_code = f"a{scenario}"
        p_pct = int(round(p * 100)) if p is not None else 100
        p_code = f"p{p_pct:03d}"

    return f"s{seed:02d}_n{n:03d}_r{rho_pct:02d}_{mix_code}_{scen_code}_{p_code}"


def run_sim(
    seed: int = 1,
    n: int = 150,
    sim_time_s: float = 600.0,
    rho: float = 0.20,
    scenario: str = "mixed",
    mix: str = "Mix-1",
    p: float = 1.0,
    sigma_l: float = None,
    m_cal: int = None,
    sandbag_factor: float = 1.0,
    run_id: str = None,
    fcd_output_path: Path = None,
    port: int = 9999,
) -> dict:
    """Execute one simulation run."""
    if run_id is None:
        run_id = format_run_id(seed=seed, n=n, rho=rho, mix=mix, scenario=scenario, p=p)

    log_dir = PROJECT_ROOT / "logs" / run_id
    log_dir.mkdir(parents=True, exist_ok=True)

    # 1. Prepare routes
    src_rou = PROJECT_ROOT / "sim" / f"routes_s{seed:02d}_n{n:03d}.rou.xml"
    if not src_rou.exists():
        from src.traffic_generator import generate_routes_for_run
        generate_routes_for_run(seed=seed, n=n, output_rou=src_rou)

    dst_rou = PROJECT_ROOT / "sim" / "routes.rou.xml"
    shutil.copyfile(src_rou, dst_rou)

    # 2. Generate vehicle and attacker roster
    from src.attackers import create_attackers_roster, save_attackers_csv, save_attackers_json
    p_vals = [p] if (p is not None and scenario != "mixed") else None
    df_attackers = create_attackers_roster(
        route_file=dst_rou,
        rho=rho,
        scenario_mode=scenario,
        p_values=p_vals,
        mix=mix,
        seed=seed,
        sandbag_factor=sandbag_factor,
    )
    save_attackers_csv(df_attackers, log_dir / "attackers.csv")
    save_attackers_json(df_attackers, log_dir / "attackers.json")

    # 2. Configure grid.sumo.cfg (with optional FCD output)
    sumo_cfg = PROJECT_ROOT / "sim" / "grid.sumo.cfg"
    fcd_xml_tag = ""
    if fcd_output_path:
        fcd_posix = str(fcd_output_path.resolve()).replace("\\", "/")
        fcd_xml_tag = f'<fcd-output value="{fcd_posix}"/>'
    
    cfg_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<configuration xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:noNamespaceSchemaLocation="http://sumo.dlr.de/xsd/sumoConfiguration.xsd">
    <input>
        <net-file value="grid.net.xml"/>
        <route-files value="routes.rou.xml"/>
    </input>
    <output>
        {fcd_xml_tag}
    </output>
    <time>
        <begin value="0"/>
        <end value="{int(sim_time_s + 100)}"/>
        <step-length value="0.1"/>
    </time>
    <processing>
        <collision.action value="none"/>
        <time-to-teleport value="-1"/>
    </processing>
</configuration>
"""
    with open(sumo_cfg, "w", encoding="utf-8") as f:
        f.write(cfg_content)

    # 3. Update launchd XML
    launchd_xml = PROJECT_ROOT / "sim" / "grid.launchd.xml"
    launchd_content = f"""<?xml version="1.0"?>
<launch>
    <copy file="grid.net.xml"/>
    <copy file="routes.rou.xml"/>
    <copy file="grid.sumo.cfg" type="config"/>
</launch>
"""
    with open(launchd_xml, "w", encoding="utf-8") as f:
        f.write(launchd_content)

    # 4. Clean previous log files in log_dir
    for fname in ["beacons.csv", "true_positions.csv", "link_quality.csv", "vdf_events.csv", "profiles.csv", "calibration_details.csv", "calibration_answers.csv", "v2v_receptions.csv", "v2v_snapshots.csv", "v2v_summary.txt", "stats.sca", "hops.csv", "rx_actions.csv", "packets.csv"]:
        fpath = log_dir / fname
        if fpath.exists():
            fpath.unlink()
    if fcd_output_path and fcd_output_path.exists():
        fcd_output_path.unlink()

    # 5. Start veins_launchd
    launchd_log = log_dir / "launchd.log"
    launchd_out = open(launchd_log, "w", encoding="utf-8")
    launchd_proc = subprocess.Popen(
        [str(PYTHON_EXE), str(LAUNCHD_PY), "-vv", "-c", str(SUMO_EXE), "-k", "-p", str(port)],
        stdout=launchd_out,
        stderr=subprocess.STDOUT,
    )

    result = {}
    try:
        time.sleep(2.0)

        # 6. Run opp_run headless
        from src.config_loader import load_config
        cfg = load_config()
        vdf_cfg = cfg.get("vdf", {})
        bh = cfg.get("black_hole", {})
        dev_cfg = cfg.get("devices", {})
        cal_cfg = cfg.get("calibration", {})
        if sigma_l is None:
            sigma_l = float(dev_cfg.get("sigma_L", 0.08))
        if m_cal is None:
            m_cal = int(cal_cfg.get("m_cal", 6))

        dither_enabled = vdf_cfg.get("dither_enabled", True)
        dither_range = float(vdf_cfg.get("dither_range", 0.20))
        # Optional override for sensitivity runs (F7.4c dither sweep); recorded in run_settings.json
        if os.environ.get("VANET_DITHER_RANGE"):
            dither_range = float(os.environ["VANET_DITHER_RANGE"])
        dither_str = "true" if dither_enabled else "false"
        import json as _json
        with open(log_dir / "run_settings.json", "w", encoding="utf-8") as _f:
            _json.dump({"run_id": run_id, "seed": seed, "N": n, "rho": rho, "mix": mix, "scenario": scenario, "p": p,
                        "sigma_L": sigma_l, "m_cal": m_cal, "sandbag_factor": sandbag_factor,
                        "dither_enabled": bool(dither_enabled), "dither_range": dither_range,
                        "started_unix": time.time()}, _f, indent=2)

        log_dir_posix = str(log_dir).replace("\\", "/")
        sim_dir_posix = str(PROJECT_ROOT / "sim").replace("\\", "/")
        opp_cmd = (
            f"cd /d/VANET_Journal/sim && "
            f"opp_run -l ../tools/veins-5.3.1/src/veins -l ./out/clang-release/vanet_sim "
            f"-n '../tools/veins-5.3.1/src/veins;.' "
            f"-u Cmdenv -c Default "
            f"--sim-time-limit={sim_time_s}s "
            f"--result-dir={log_dir_posix} "
            f"--output-scalar-file=stats.sca "
            f"--*.fog.logDir='\"{log_dir_posix}\"' "
            f"--*.fog.ditherEnabled={dither_str} "
            f"--*.fog.ditherRange={dither_range} "
            f"--*.fog.mCal={m_cal} "
            f"--*.node[*].appl.logDir='\"{log_dir_posix}\"' "
            f"--*.node[*].appl.ditherEnabled={dither_str} "
            f"--*.node[*].appl.ditherRange={dither_range} "
            f"--*.node[*].appl.sigmaL={sigma_l} "
            f"--*.node[*].appl.mCal={m_cal} "
            f"--*.node[*].appl.dataEnabled={'true' if bh.get('data_enabled', True) else 'false'} "
            f"--*.node[*].appl.dataInterval={float(bh.get('packet_interval', 2.0))}s "
            f"--*.node[*].appl.dataSizeBytes={int(bh.get('packet_size_bytes', 512))} "
            f"--*.node[*].appl.destChangeInterval={float(bh.get('dest_change_interval', 30.0))}s "
            f"--*.node[*].appl.destMinDistance={float(bh.get('dest_min_distance', 300.0))} "
            f"--*.node[*].appl.tauFw={float(bh.get('tau_fw', 0.3))}s "
            f"--*.node[*].appl.hopCap={int(bh.get('hop_cap', 15))} "
            f"--*.node[*].appl.dataStartDelay={float(bh.get('data_start_delay', 10.0))}s "
            f"--*.node[*].appl.neighbourFreshness={float(bh.get('neighbour_freshness', 3.0))}s "
            f"--*.node[*].appl.dataUserPriority={int(bh.get('data_user_priority', 1))} "
            f"--*.node[*].appl.lqMode='\"{bh.get('lq_mode', 'time_window')}\"' "
            f"--*.manager.port={port}"
        )

        t_start = time.time()
        sim_proc = subprocess.run(
            ["cmd.exe", "/c", str(OMNET_BASH), opp_cmd],
            capture_output=True,
            text=True,
        )
        t_elapsed = time.time() - t_start

        # Save run log
        run_log = log_dir / "sim.log"
        with open(run_log, "w", encoding="utf-8") as f:
            f.write(sim_proc.stdout)
            if sim_proc.stderr:
                f.write("\n=== STDERR ===\n" + sim_proc.stderr)

        result["returncode"] = sim_proc.returncode
        result["elapsed_seconds"] = t_elapsed
        result["run_id"] = run_id
        result["beacons_exist"] = (log_dir / "beacons.csv").exists()
        result["true_pos_exist"] = (log_dir / "true_positions.csv").exists()
        result["lq_exist"] = (log_dir / "link_quality.csv").exists()
        result["v2v_exist"] = (log_dir / "v2v_receptions.csv").exists()
        result["v2v_snap_exist"] = (log_dir / "v2v_snapshots.csv").exists()
        result["vdf_exist"] = (log_dir / "vdf_events.csv").exists()
        result["profiles_exist"] = (log_dir / "profiles.csv").exists()

        for fname in ["profiles.csv", "calibration_details.csv", "calibration_answers.csv"]:
            temp_f = PROJECT_ROOT / "sim" / fname
            if temp_f.exists():
                shutil.move(temp_f, log_dir / fname)

        temp_sca = PROJECT_ROOT / "sim" / "stats.sca"
        if temp_sca.exists():
            shutil.move(temp_sca, log_dir / "stats.sca")

        if fcd_output_path and not fcd_output_path.exists():
            # Check if SUMO outputted fcd inside launchd working directory
            # veins_launchd runs in a temp dir or sim/
            temp_fcd = PROJECT_ROOT / "sim" / fcd_output_path.name
            if temp_fcd.exists():
                shutil.move(temp_fcd, fcd_output_path)

    finally:
        launchd_proc.terminate()
        try:
            launchd_proc.wait(timeout=3.0)
        except subprocess.TimeoutExpired:
            launchd_proc.kill()
        launchd_out.close()

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--N", type=int, default=150)
    parser.add_argument("--sim-time", type=float, default=600.0)
    parser.add_argument("--rho", type=float, default=0.20)
    parser.add_argument("--scenario", type=str, default="mixed")
    parser.add_argument("--mix", type=str, default="Mix-1")
    parser.add_argument("--p", type=float, default=1.0)
    parser.add_argument("--sigma-l", type=float, default=None, help="VDF load noise sigma_L (E4)")
    parser.add_argument("--m-cal", type=int, default=None, help="Calibration puzzle sequence length m_cal (E8)")
    parser.add_argument("--sandbag-factor", type=float, default=1.0, help="Calibration sandbag slowdown factor (E6)")
    parser.add_argument("--run-id", type=str, default=None)
    parser.add_argument("--enable-fcd", action="store_true", default=False)
    args = parser.parse_args()

    fcd_path = None
    if args.enable_fcd:
        rid = args.run_id or format_run_id(seed=args.seed, n=args.N, rho=args.rho, mix=args.mix, scenario=args.scenario, p=args.p)
        fcd_path = PROJECT_ROOT / "logs" / rid / "fcd_output.xml"

    res = run_sim(
        seed=args.seed,
        n=args.N,
        sim_time_s=args.sim_time,
        rho=args.rho,
        scenario=args.scenario,
        mix=args.mix,
        p=args.p,
        sigma_l=args.sigma_l,
        m_cal=args.m_cal,
        sandbag_factor=args.sandbag_factor,
        run_id=args.run_id,
        fcd_output_path=fcd_path,
    )
    print(f"Run {res['run_id']} finished in {res['elapsed_seconds']:.2f} s with code {res['returncode']}")
    print(f"Outputs: beacons={res['beacons_exist']}, true_pos={res['true_pos_exist']}, lq={res['lq_exist']}")
    sys.exit(0 if res.get("returncode") == 0 else 1)
