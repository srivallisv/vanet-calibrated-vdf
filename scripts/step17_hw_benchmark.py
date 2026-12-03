"""Step 17 (D17.2): real-hardware check of the VDF timing model. Written by Claude, 2026-12-01.

Measures on the machine it runs on (pure Python integers, as for t_ref):
 1. Wesolowski VDF over an RSA-2048 group: evaluation y = x^(2^T) mod n, proof pi = x^floor(2^T / l) for a 128-bit
    hash-derived prime l, verification pi^l * x^(2^T mod l) == y; times for T = 5,000 ... 30,000, proof and
    verification cost, linearity of the answer time in T (fit Ta = a T + r, R^2) and per-answer noise.
 2. Concurrency slowdown: k processes evaluate the same puzzle at once (k = 1 ... 2c); measured slowdown per process
    against the model kappa = max(1, k / c) of Eq. (2).
Output: results/step17/hw_benchmark_<host>.json. Run on a quiet machine (no other heavy job).
"""
from __future__ import annotations
import hashlib, json, os, platform, random, statistics, sys, time
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results" / "step17"; OUT.mkdir(parents=True, exist_ok=True)
RNG = random.Random(20261201)


def is_probable_prime(n, rounds=40):
    if n < 4:
        return n in (2, 3)
    for p in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        if n % p == 0:
            return n == p
    d, s = n - 1, 0
    while d % 2 == 0:
        d //= 2; s += 1
    for _ in range(rounds):
        a = RNG.randrange(2, n - 2); x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(s - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True


def random_prime(bits):
    while True:
        c = RNG.getrandbits(bits) | (1 << (bits - 1)) | 1
        if is_probable_prime(c):
            return c


def hash_to_group(seed: bytes, n: int) -> int:
    out, i = b"", 0
    while len(out) * 8 < n.bit_length() + 128:
        out += hashlib.sha256(seed + i.to_bytes(4, "big")).digest(); i += 1
    return int.from_bytes(out, "big") % n


def hash_to_prime(x: int, y: int, bits=128) -> int:
    i = 0
    while True:
        h = int.from_bytes(hashlib.sha256(b"prime" + x.to_bytes(256, "big") + y.to_bytes(256, "big") + i.to_bytes(4, "big")).digest()[: bits // 8], "big")
        h |= (1 << (bits - 1)) | 1
        if is_probable_prime(h):
            return h
        i += 1


def evaluate(x, T, n):
    y = x
    for _ in range(T):
        y = y * y % n
    return y


def prove(x, T, l, n):
    """Wesolowski proof by long division on the fly: pi = x^floor(2^T / l)."""
    pi, r = 1, 1
    for _ in range(T):
        b, r = divmod(2 * r, l)
        pi = pi * pi % n
        if b:
            pi = pi * x % n
    return pi


def verify(x, y, pi, T, l, n):
    return pow(pi, l, n) * pow(x, pow(2, T, l), n) % n == y


def part1(n):
    rows = []
    for T in (5000, 10000, 15000, 20000, 25000, 30000):
        for rep in range(5):
            x = hash_to_group(f"FID|VID|{T}|{rep}".encode(), n)
            t = time.perf_counter(); y = evaluate(x, T, n); te = time.perf_counter() - t
            l = hash_to_prime(x, y)
            t = time.perf_counter(); pi = prove(x, T, l, n); tp = time.perf_counter() - t
            t = time.perf_counter(); ok = verify(x, y, pi, T, l, n); tv = time.perf_counter() - t
            rows.append(dict(T=T, rep=rep, eval_s=te, prove_s=tp, verify_ms=tv * 1e3, ok=bool(ok)))
    return rows


def summarise(rows):
    Ts = [r["T"] for r in rows]; Ys = [r["eval_s"] for r in rows]
    mT, mY = statistics.fmean(Ts), statistics.fmean(Ys)
    a = sum((t - mT) * (y - mY) for t, y in zip(Ts, Ys)) / sum((t - mT) ** 2 for t in Ts); r0 = mY - a * mT
    ss_res = sum((y - (a * t + r0)) ** 2 for t, y in zip(Ts, Ys)); ss_tot = sum((y - mY) ** 2 for y in Ys)
    rel = [abs(y - (a * t + r0)) / (a * t + r0) for t, y in zip(Ts, Ys)]
    return dict(per_squaring_us=a * 1e6, intercept_ms=r0 * 1e3, r2_linear=1 - ss_res / ss_tot,
               rel_residual_sd=statistics.pstdev([(y - (a * t + r0)) / (a * t + r0) for t, y in zip(Ts, Ys)]),
               rel_residual_max=max(rel), all_proofs_verified=all(r["ok"] for r in rows),
               prove_over_eval=statistics.fmean(r["prove_s"] / r["eval_s"] for r in rows),
               verify_ms_median=statistics.median(r["verify_ms"] for r in rows),
               verify_ms_max=max(r["verify_ms"] for r in rows), proof_bytes=256, rows=rows)


def worker(args):
    x, T, n = args
    t0 = time.perf_counter(); evaluate(x, T, n); return time.perf_counter() - t0


def main():
    host = (sys.argv[1] if len(sys.argv) > 1 else platform.node()) or "host"
    c = os.cpu_count() or 1
    t0 = time.time()
    while True:
        p, q = random_prime(1024), random_prime(1024); n = p * q
        if n.bit_length() == 2048:
            break
    res = dict(host=host, platform=platform.platform(), processor=platform.processor(), python=sys.version.split()[0],
               logical_cpus=c, modulus_bits=n.bit_length(), modulus_generation_s=round(time.time() - t0, 2))
    # 1. evaluation, proof and verification (in a worker process, like the concurrency test)
    with Pool(1) as pool:
        rows = pool.apply(part1, (n,))
    res.update(summarise(rows))
    # 2. concurrency slowdown; every timing in worker processes (same scheduling class), median of 3 repetitions
    T = 20000; x = hash_to_group(b"concurrency", n)
    with Pool(1) as pool:
        pool.map(worker, [(x, 2000, n)])                     # warm-up
        base = statistics.median(pool.map(worker, [(x, T, n)] * 3))
    conc = []
    for k in sorted({1, 2, 3, 4, c // 2 or 1, c, c + c // 2, 2 * c}):
        reps = []
        with Pool(k) as pool:
            for _ in range(3):
                reps.append(pool.map(worker, [(x, T, n)] * k))
        times = sorted(reps, key=lambda t: statistics.fmean(t))[1]
        conc.append(dict(k=k, mean_s=statistics.fmean(times), slowdown=statistics.fmean(times) / base,
                         slowdown_max=max(times) / base, model_kappa=max(1.0, k / c)))
    res.update(single_eval_s=base, concurrency=conc)
    path = OUT / f"hw_benchmark_{host}.json"
    json.dump(res, open(path, "w"), indent=2)
    print(json.dumps({k: v for k, v in res.items() if k != "rows"}, indent=2))


if __name__ == "__main__":
    main()
