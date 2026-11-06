import subprocess
import time
import socket
import os
import sys

WORKSPACE = "D:/VANET_Journal"
LAUNCHD_PY = os.path.join(WORKSPACE, "tools", "veins-5.3.1", "bin", "veins_launchd")
SUMO_EXE = os.path.join(WORKSPACE, "tools", "sumo-1.20.0", "bin", "sumo.exe")
PYTHON_EXE = os.path.join(WORKSPACE, ".venv", "Scripts", "python.exe")
OMNET_BASH = os.path.join(WORKSPACE, "tools", "omnet_bash.cmd")
LOG_DIR = os.path.join(WORKSPACE, "logs", "install")
os.makedirs(LOG_DIR, exist_ok=True)

def wait_for_port(port=9999, timeout=10.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1.0):
                return True
        except (socket.timeout, ConnectionRefusedError, OSError):
            time.sleep(0.3)
    return False

def run_example(log_path, config="Default", extra_args=None):
    print("Starting veins_launchd daemon...")
    launchd_log_path = os.path.join(LOG_DIR, "veins_launchd.log")
    launchd_log = open(launchd_log_path, "w")
    launchd_proc = subprocess.Popen(
        [PYTHON_EXE, LAUNCHD_PY, "-vv", "-c", SUMO_EXE],
        stdout=launchd_log,
        stderr=subprocess.STDOUT
    )

    try:
        if not wait_for_port(9999, timeout=10.0):
            print("ERROR: veins_launchd did not start listening on port 9999 in time.")
            return False, ""

        print("veins_launchd is listening on port 9999. Running Veins simulation...")
        cmd_str = f"cd /d/VANET_Journal/tools/veins-5.3.1/examples/veins && ./run -u Cmdenv -c {config}"
        if extra_args:
            cmd_str += f" {extra_args}"

        t_start = time.time()
        res = subprocess.run(
            ["cmd.exe", "/c", OMNET_BASH, cmd_str],
            capture_output=True,
            text=True
        )
        duration = time.time() - t_start
        print(f"Simulation completed in {duration:.2f} s with exit code {res.returncode}")

        full_output = res.stdout + ("\n" + res.stderr if res.stderr else "")
        with open(log_path, "w", encoding="utf-8") as f:
            f.write(full_output)

        return res.returncode == 0, full_output
    finally:
        print("Stopping veins_launchd...")
        launchd_proc.terminate()
        try:
            launchd_proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            launchd_proc.kill()
        launchd_log.close()

if __name__ == "__main__":
    example_log = os.path.join(LOG_DIR, "veins_example.log")
    success, output = run_example(example_log)
    print("Example run status:", "SUCCESS" if success else "FAILED")
    sys.exit(0 if success else 1)
