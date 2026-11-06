import subprocess
import time
import os
import sys

WORKSPACE = "D:/VANET_Journal"
PYTHON_EXE = os.path.join(WORKSPACE, ".venv", "Scripts", "python.exe")
LAUNCHD_PY = os.path.join(WORKSPACE, "tools", "veins-5.3.1", "bin", "veins_launchd")
SUMO_EXE = os.path.join(WORKSPACE, "tools", "sumo-1.20.0", "bin", "sumo.exe")
OMNET_BASH = os.path.join(WORKSPACE, "tools", "omnet_bash.cmd")
COORD_LOG = os.path.join(WORKSPACE, "logs", "install", "coord_check.txt")

def main():
    print("[Test 6] Starting coordinate sanity check...")
    if os.path.exists(COORD_LOG):
        os.remove(COORD_LOG)

    p = subprocess.Popen([PYTHON_EXE, LAUNCHD_PY, "-vv", "-c", SUMO_EXE], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)
    try:
        cmd = """cd /d/VANET_Journal/tools/veins-5.3.1/examples/veins && opp_run -l ../../src/veins -l ../../../../tests/coord_check/out/clang-release/coordcheck -n '../../src/veins;../../../../tests/coord_check;.' -u Cmdenv -c Default --\\*.node\\[*\\].applType=\\"CoordCheckApp\\" --sim-time-limit=10s"""
        res = subprocess.run(["cmd.exe", "/c", OMNET_BASH, cmd], capture_output=True, text=True)
        if res.returncode != 0:
            print("ERROR: OMNeT++ run failed with return code", res.returncode)
            if res.stderr:
                print("STDERR:", res.stderr)
            return 1

        if not os.path.exists(COORD_LOG):
            print(f"ERROR: Coordinate check file {COORD_LOG} was not created.")
            return 1

        data = {}
        with open(COORD_LOG, "r") as f:
            for line in f:
                parts = line.strip().split(":", 1)
                if len(parts) == 2:
                    data[parts[0].strip()] = parts[1].strip()

        veh_id = data.get("VEHICLE_ID", "UNKNOWN")
        sim_time = data.get("TIME", "UNKNOWN")
        sumo_pos = data.get("SUMO_POS", "UNKNOWN")
        omnet_pos = data.get("OMNET_POS", "UNKNOWN")
        converted_pos = data.get("CONVERTED_POS", "UNKNOWN")
        diff_str = data.get("DIFF_M", "999")
        diff = float(diff_str)

        print("\n--- TEST 6 VERIFICATION ---")
        print(f"  Vehicle ID:       {veh_id}")
        print(f"  Simulation Time:  {sim_time} s")
        print(f"  SUMO Position:    ({sumo_pos})")
        print(f"  OMNeT++ Position: ({omnet_pos})")
        print(f"  Converted Pos:    ({converted_pos})")
        print(f"  Difference:       {diff:.4f} m")

        if diff < 1.0:
            print(f"Test 6 Result: PASS (Difference {diff:.4f} m < 1.0 m)")
            return 0
        else:
            print(f"Test 6 Result: FAIL (Difference {diff:.4f} m >= 1.0 m)")
            return 1
    finally:
        p.kill()

if __name__ == "__main__":
    sys.exit(main())
