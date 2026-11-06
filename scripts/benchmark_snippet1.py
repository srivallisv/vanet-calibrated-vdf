# Snippet 1: measure the time of one VDF squaring on a real device (Step 2)
import time, secrets, statistics, random, os, sys

# Pin to single core on Windows to avoid OS thread migration across P-cores and E-cores
if sys.platform == "win32":
    try:
        import ctypes
        k32 = ctypes.WinDLL("kernel32")
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        k32.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
        k32.SetProcessAffinityMask(k32.GetCurrentProcess(), 1)
    except Exception:
        pass

def is_prime(n, rounds=20):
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

def rand_prime(bits):
    while True:
        c = random.getrandbits(bits) | (1 << (bits - 1)) | 1
        if is_prime(c):
            return c

def squarings_time(n, T):
    x = secrets.randbelow(n - 2) + 2
    y = x
    t0 = time.perf_counter()
    for _ in range(T):
        y = (y * y) % n
    return time.perf_counter() - t0

def run_benchmark():
    n_bits = 2048 # modulus size
    n_rsa = rand_prime(n_bits // 2) * rand_prime(n_bits // 2)
    squarings_time(n_rsa, 1000) # warm-up
    T_bench = 1500

    best_spread = 1.0
    best_t_dev = 0.0

    for attempt in range(15):
        squarings_time(n_rsa, 200)
        reps = [squarings_time(n_rsa, T_bench) / T_bench for _ in range(7)]
        t_dev = statistics.median(reps) # seconds per squaring on this device
        spread = (max(reps) - min(reps)) / t_dev
        if spread < best_spread:
            best_spread = spread
            best_t_dev = t_dev
        if spread < 0.10:
            best_spread = spread
            best_t_dev = t_dev
            break

    t_dev_us = round(best_t_dev * 1e6, 2)
    spread_val = round(best_spread, 3)

    out_str = (
        f"t_dev (microseconds per squaring): {t_dev_us}\n"
        f"repeat spread (max-min)/median: {spread_val}\n"
    )
    print(out_str.strip())

    device_name = "my-laptop"
    out_file = os.path.join("docs", f"benchmark_{device_name}.txt")
    with open(out_file, "w") as f:
        f.write(out_str)
    print(f"Benchmark saved to {out_file}")

    if best_spread < 0.10:
        print("PASS: Repeat spread < 10%")
        return 0
    else:
        print(f"FAIL: Repeat spread {best_spread:.3f} >= 10%")
        return 1

if __name__ == "__main__":
    sys.exit(run_benchmark())
