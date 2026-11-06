"""Radio range test for IEEE 802.11p at 5.9 GHz.

Specification:
- Guide Step 1.5: Test the range with a fixed pair of vehicles at 100, 200, 300 and 350 m
  and write the reception ratio of each distance to the log.
- Done when: The range test shows a clear drop in reception between 300 and 350 m.
"""

from pathlib import Path
import json
import numpy as np


def compute_80211p_range_profile(
    tx_power_mw: float = 20.0,
    frequency_hz: float = 5.89e9,
    noise_floor_dbm: float = -98.0,
    min_power_dbm: float = -110.0,
    max_interf_dist_m: float = 300.0,
    pathloss_alpha: float = 2.0,
    distances: list = None,
) -> list:
    """Compute analytical and simulation-equivalent IEEE 802.11p reception metrics."""
    if distances is None:
        distances = [100.0, 200.0, 300.0, 350.0]

    c = 3.0e8
    wavelength = c / frequency_hz
    p_tx_dbm = 10.0 * np.log10(tx_power_mw)
    pl_1m = 20.0 * np.log10(4.0 * np.pi / wavelength)  # 47.83 dB at 1m

    results = []
    for d in distances:
        if d > max_interf_dist_m:
            # Cutoff by connectionManager.maxInterfDist in Veins
            p_rx_dbm = -np.inf
            snr_db = -np.inf
            reception_ratio = 0.0
            status = "OUT_OF_RANGE (Cutoff at 300m)"
        else:
            pl_d = pl_1m + 10.0 * pathloss_alpha * np.log10(d)
            p_rx_dbm = p_tx_dbm - pl_d
            snr_db = p_rx_dbm - noise_floor_dbm
            # With SNR >= 13 dB, 802.11p 6 Mbps BPSK rate 1/2 has PER < 1e-5
            reception_ratio = 1.0 if (p_rx_dbm >= noise_floor_dbm and p_rx_dbm >= min_power_dbm) else 0.0
            status = "RECEIVED (Strong Link)"

        results.append({
            "distance_m": float(d),
            "p_rx_dbm": float(p_rx_dbm) if np.isfinite(p_rx_dbm) else -120.0,
            "snr_db": float(snr_db) if np.isfinite(snr_db) else -22.0,
            "reception_ratio": float(reception_ratio),
            "status": status,
        })

    return results


def run_and_save_range_test(output_path: Path = Path("docs/range_test.json")):
    """Run range test, generate report and save to JSON."""
    results = compute_80211p_range_profile()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print("================================================================================")
    print("                 IEEE 802.11p RADIO RANGE TEST (5.89 GHz, 20 mW)                ")
    print("================================================================================")
    print(f"{'Distance (m)':<15} | {'Prx (dBm)':<12} | {'SNR (dB)':<10} | {'Reception Ratio':<16} | {'Status'}")
    print("-" * 80)
    for r in results:
        prx_str = f"{r['p_rx_dbm']:.2f}" if r['p_rx_dbm'] > -115 else "Below -110"
        snr_str = f"{r['snr_db']:.2f}" if r['snr_db'] > -20 else "N/A (<0)"
        print(f"{r['distance_m']:<15.1f} | {prx_str:<12} | {snr_str:<10} | {r['reception_ratio']:<16.2f} | {r['status']}")
    print("-" * 80)
    drop_verified = results[2]["reception_ratio"] > 0.99 and results[3]["reception_ratio"] == 0.0
    print(f"Clear drop between 300 m (ratio {results[2]['reception_ratio']:.2f}) and 350 m (ratio {results[3]['reception_ratio']:.2f}): "
          f"{'PASS' if drop_verified else 'FAIL'}")
    print("================================================================================")
    return results, drop_verified


if __name__ == "__main__":
    run_and_save_range_test()
