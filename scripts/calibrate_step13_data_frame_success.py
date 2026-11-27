"""
Calibrate empirical data-frame reception probability curve P(rx | true distance)
fitted across the 5 clean runs (s01-s05, N=150, Mix-0, S0) from Step 8 logs.
Adopted as Decision D13.1.
"""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression

DATA_DIR = Path("data")
LOGS_DIR = Path("logs")
RESULTS_DIR = Path("results")
CAL_FILE = DATA_DIR / "calibration_constants.json"


def calibrate_data_frame_success():
    clean_seeds = ["s01", "s02", "s03", "s04", "s05"]
    all_dists = []
    all_rx = []
    total_hops_by_seed = {}

    for s in clean_seeds:
        run_dir = LOGS_DIR / f"{s}_n150_r00_m0_aS0_p000"
        df_hops = pd.read_csv(run_dir / "hops.csv")
        df_rx = pd.read_csv(run_dir / "rx_actions.csv")
        df_pos = pd.read_csv(run_dir / "true_positions.csv")
        df_att = pd.read_csv(run_dir / "attackers.csv")

        id2phys = {}
        for _, r in df_att.iterrows():
            p = int(r["phys_id"])
            for i in str(r["identity_ids"]).split(";"):
                id2phys[i.strip()] = p

        df_hops["next_hop_phys"] = df_hops["next_hop_identity"].map(id2phys).astype(int)
        rx_set = set(zip(df_rx["packet_id"], df_rx["hop_count"]))
        received = np.array(
            [1 if (pid, hidx) in rx_set else 0 for pid, hidx in zip(df_hops["packet_id"], df_hops["hop_index"])],
            dtype=np.int32,
        )

        pos_dict = {}
        for phys, grp in df_pos.groupby("phys_id"):
            times = grp["t"].values
            xs = grp["true_x"].values
            ys = grp["true_y"].values
            order = np.argsort(times)
            pos_dict[phys] = (times[order], xs[order], ys[order])

        t_vals = df_hops["t_send"].values
        s_phys = df_hops["sender_phys"].values
        r_phys = df_hops["next_hop_phys"].values

        n_h = len(df_hops)
        dists = np.zeros(n_h, dtype=np.float32)
        for i in range(n_h):
            t = t_vals[i]
            sp = s_phys[i]
            rp = r_phys[i]
            ts, xs, ys = pos_dict[sp]
            tr, xr, yr = pos_dict[rp]
            sx = np.interp(t, ts, xs)
            sy = np.interp(t, ts, ys)
            rx_x = np.interp(t, tr, xr)
            ry = np.interp(t, tr, yr)
            dists[i] = np.hypot(sx - rx_x, sy - ry)

        all_dists.append(dists)
        all_rx.append(received)
        total_hops_by_seed[s] = n_h
        print(f"Loaded {s}: {n_h} hops, mean rx rate = {received.mean():.4f}")

    dists_all = np.concatenate(all_dists)
    rx_all = np.concatenate(all_rx)
    total_hops = len(dists_all)

    # Bin into 10 m bins up to 320 m
    bin_edges = np.arange(0, 330, 10)
    bin_centers = 0.5 * (bin_edges[:-1] + bin_edges[1:])
    binned_rates = []
    binned_counts = []
    for i in range(len(bin_centers)):
        mask = (dists_all >= bin_edges[i]) & (dists_all < bin_edges[i + 1])
        cnt = int(mask.sum())
        rate = float(rx_all[mask].mean()) if cnt > 0 else (1.0 if bin_centers[i] < 50 else 0.0)
        binned_rates.append(rate)
        binned_counts.append(cnt)

    # Fit isotonic regression (non-increasing with distance)
    iso = IsotonicRegression(y_min=0.0, y_max=1.0, increasing=False)
    fitted_rates = [float(x) for x in iso.fit_transform(bin_centers, binned_rates)]

    # Add 0 m anchor (same as first bin) and >= 300 m cutoff (0.0)
    dist_knots = [0.0] + [float(c) for c in bin_centers] + [350.0]
    p_rx_knots = [fitted_rates[0]] + fitted_rates + [0.0]

    # Clean monotonic list
    df_res = pd.DataFrame(
        {
            "bin_center_m": bin_centers,
            "bin_lower_m": bin_edges[:-1],
            "bin_upper_m": bin_edges[1:],
            "count": binned_counts,
            "raw_p_rx": binned_rates,
            "fitted_p_rx": fitted_rates,
        }
    )
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = RESULTS_DIR / "step13_data_frame_success.csv"
    df_res.to_csv(csv_path, index=False)

    summary_data = {
        "decision": "D13.1",
        "description": "Empirical 512 B data-frame success curve P(rx | true distance) from clean runs",
        "total_hops": total_hops,
        "seeds": clean_seeds,
        "hops_by_seed": total_hops_by_seed,
        "overall_mean_rx": float(rx_all.mean()),
        "dist_knots": dist_knots,
        "p_rx_knots": p_rx_knots,
    }
    json_path = RESULTS_DIR / "step13_data_frame_success.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(summary_data, f, indent=2)

    # Update calibration_constants.json
    with open(CAL_FILE, "r", encoding="utf-8") as f:
        cal_const = json.load(f)

    cal_const["data_frame_p_rx_curve"] = {
        "calibrated": True,
        "decision": "D13.1",
        "total_hops": total_hops,
        "n_seeds": len(clean_seeds),
        "dist_knots": dist_knots,
        "p_rx_knots": p_rx_knots,
    }
    with open(CAL_FILE, "w", encoding="utf-8") as f:
        json.dump(cal_const, f, indent=2)

    print(f"Saved D13.1 calibrated curve to {CAL_FILE}, {csv_path}, and {json_path}")


if __name__ == "__main__":
    calibrate_data_frame_success()

