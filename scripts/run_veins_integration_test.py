import subprocess
import time
import socket
import os
import sys
import shutil

WORKSPACE = "D:/VANET_Journal"
PYTHON_EXE = os.path.join(WORKSPACE, ".venv", "Scripts", "python.exe")
LAUNCHD_PY = os.path.join(WORKSPACE, "tools", "veins-5.3.1", "bin", "veins_launchd")
SUMO_EXE = os.path.join(WORKSPACE, "tools", "sumo-1.20.0", "bin", "sumo.exe")
OMNET_BASH = os.path.join(WORKSPACE, "tools", "omnet_bash.cmd")
LOG_DIR = os.path.join(WORKSPACE, "logs", "install")
RESULTS_DIR = os.path.join(WORKSPACE, "tools", "veins-5.3.1", "examples", "veins", "results")

def wait_for_port(port=9999, timeout=10.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1.0):
                return True
        except (socket.timeout, ConnectionRefusedError, OSError):
            time.sleep(0.3)
    return False

def run_simulation():
    # opp_run_dbg with debug logging to capture TraCI server & API version
    cmd = "cd /d/VANET_Journal/tools/veins-5.3.1/examples/veins && opp_run_dbg -l ../../src/veins -n '../../src/veins;.' -u Cmdenv -c Default --cmdenv-express-mode=false --cmdenv-log-level=debug"
    res = subprocess.run(["cmd.exe", "/c", OMNET_BASH, cmd], capture_output=True, text=True)
    return res.returncode, res.stdout + ("\n" + res.stderr if res.stderr else "")

def parse_scalars(sca_file):
    scalars = {}
    with open(sca_file, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if line.startswith("scalar ") or line.startswith("statistic "):
                parts = line.split()
                if len(parts) >= 4:
                    key = f"{parts[0]} {parts[1]} {parts[2]}"
                    val = parts[3]
                    scalars[key] = val
    return scalars

def main():
    os.makedirs(LOG_DIR, exist_ok=True)
    launchd_log_path = os.path.join(LOG_DIR, "veins_launchd.log")
    launchd_out = open(launchd_log_path, "w")

    print("[Phase 1C Tests 4 & 5] Starting veins_launchd...")
    launchd_proc = subprocess.Popen(
        [PYTHON_EXE, LAUNCHD_PY, "-vv", "-c", SUMO_EXE],
        stdout=launchd_out,
        stderr=subprocess.STDOUT
    )

    try:
        if not wait_for_port(9999, timeout=10.0):
            print("FAIL: veins_launchd failed to listen on port 9999 within 10 seconds.")
            return 1

        print("[Test 4] Running Veins example (Run 1)...")
        t0 = time.time()
        ret1, log1 = run_simulation()
        dur1 = time.time() - t0
        print(f"Run 1 completed in {dur1:.2f} s with return code {ret1}")

        example_log_path = os.path.join(LOG_DIR, "veins_example.log")
        with open(example_log_path, "w", encoding="utf-8") as f:
            f.write(log1)

        sca1_src = os.path.join(RESULTS_DIR, "Default-#0.sca")
        vec1_src = os.path.join(RESULTS_DIR, "Default-#0.vec")
        sca1_dst = os.path.join(LOG_DIR, "veins_example_run1.sca")
        shutil.copyfile(sca1_src, sca1_dst)

        # Inspect log1 for Test 4 criteria
        has_traci_open = False
        sumo_version = "UNKNOWN"
        traci_api_version = "UNKNOWN"
        for line in log1.splitlines():
            if 'TraCI server "SUMO' in line and "reports API version" in line:
                has_traci_open = True
                # Format: [DEBUG] TraCI server "SUMO 1.20.0" reports API version 21
                parts = line.split('"')
                if len(parts) >= 2:
                    sumo_version = parts[1]
                if "reports API version" in line:
                    traci_api_version = line.split("reports API version")[-1].strip()

        has_no_error = ("unsupported TraCI API version" not in log1.lower()) and ret1 == 0
        has_vehicles = ("TraCI reports 1 departed vehicles" in log1) or ("active vehicles" in log1)
        has_results = os.path.exists(sca1_src) and os.path.exists(vec1_src) and (os.path.getsize(sca1_src) > 0)

        print("\n--- TEST 4 VERIFICATION ---")
        print(f"  TraCI connection opened: {has_traci_open}")
        print(f"  SUMO Version: {sumo_version}")
        print(f"  TraCI API Version: {traci_api_version}")
        print(f"  No TraCI version error: {has_no_error}")
        print(f"  Vehicles inserted & simulated: {has_vehicles}")
        print(f"  Results generated (.sca: {os.path.getsize(sca1_src)} bytes, .vec: {os.path.getsize(vec1_src)} bytes): {has_results}")

        test4_pass = has_traci_open and (traci_api_version == "21") and has_no_error and has_vehicles and has_results
        print(f"Test 4 Result: {'PASS' if test4_pass else 'FAIL'}")

        # Test 5: Second run
        print("\n[Test 5] Running Veins example (Run 2) for repeatability check...")
        t0 = time.time()
        ret2, log2 = run_simulation()
        dur2 = time.time() - t0
        print(f"Run 2 completed in {dur2:.2f} s with return code {ret2}")

        sca2_dst = os.path.join(LOG_DIR, "veins_example_run2.sca")
        shutil.copyfile(sca1_src, sca2_dst)

        # Compare scalars
        scalars1 = parse_scalars(sca1_dst)
        scalars2 = parse_scalars(sca2_dst)

        total_scalars = len(scalars1)
        matching_scalars = sum(1 for k in scalars1 if k in scalars2 and scalars1[k] == scalars2[k])
        scalars_match = (total_scalars > 0) and (total_scalars == matching_scalars)

        print("\n--- TEST 5 VERIFICATION ---")
        print(f"  Total scalar entries: {total_scalars}")
        print(f"  Matching scalar entries: {matching_scalars}")
        print(f"  Exact scalar match: {scalars_match}")

        test5_pass = (ret2 == 0) and scalars_match
        print(f"Test 5 Result: {'PASS' if test5_pass else 'FAIL'}")

        if test4_pass and test5_pass:
            return 0
        else:
            return 1

    finally:
        print("\nStopping veins_launchd...")
        launchd_proc.terminate()
        try:
            launchd_proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            launchd_proc.kill()
        launchd_out.close()

if __name__ == "__main__":
    sys.exit(main())
