"""Step 14 experiment E5: overhead (Claude, 2026-12-01). See docs/decisions.md D14.11.

Guide E5: (1) calibration cost: messages, bytes and time per vehicle for m_cal = 6, per calibration, and the share of
channel use at N = 300; (2) inference: CNN-LSTM latency per identity and per beacon on the CPU, and throughput at the
largest number of identities of N = 300; (3) fog memory: size of the profile table and of the forwarding counters at N = 300.

Data: campaign A logs (seeds 1-10, N 50-300, m_cal 6) and datasets. Pandas only, except --inference (TensorFlow, Windows).
Channel share is reported two ways: (a) calibration frames / all MAC frames sent by vehicles and RSUs (stats.sca
SentPackets); (b) calibration airtime per second of simulated time as a share of ONE channel's time (an upper bound:
all calibration frames counted as if on one shared channel, no spatial reuse). stats.sca totalBusyTime is summed over
all nodes (each node senses the same frames), so it is not used as the denominator. Calibration airtime from the
802.11p OFDM 6 Mbit/s frame duration (Guide/IEEE 802.11p: 40 us preamble+signal, 8 us symbols of 24 data bits,
16 service + 6 tail bits) for the logged application bytes (80 B puzzle, 96 B answer) plus 56 B of WSMP/LLC/MAC/FCS headers
(assumption, stated). Memory: entry sizes from the FogNode C++ structs (VehicleProfile, forwarding observation records)
with 64-bit doubles and 32-byte std::string objects (MSVC/libstdc++ small-string layout); assumption, stated.
"""
from __future__ import annotations
import argparse, json, math, platform, re, sys, time
from pathlib import Path
import numpy as np
import pandas as pd

ap = argparse.ArgumentParser(); ap.add_argument("--inference", action="store_true"); ap.add_argument("--threads", type=int, default=4)
A = ap.parse_args()
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
LOGS, DATA, OUT = ROOT / "logs", ROOT / "data", ROOT / "results" / "step14_E5"
OUT.mkdir(parents=True, exist_ok=True)
NS = [50, 100, 150, 200, 250, 300]
SEEDS = range(1, 11)
HDR = 56            # WSMP + LLC + MAC header + FCS bytes (assumption)
PROOF = 512         # D17.2: a deployed answer also carries y and the Wesolowski proof pi (2 x 256 B for RSA-2048)
SIM_T = 600.0


def airtime_us(app_bytes):
    bits = 16 + 8 * (app_bytes + HDR) + 6
    return 40.0 + 8.0 * math.ceil(bits / 24.0)


def sca_totals(path):
    sent = busy = 0.0; n_nodes = 0
    pat = re.compile(r"^scalar \S+\.(node|rsu)\[\d+\]\.nic\.mac1609_4 (SentPackets|totalBusyTime) (\S+)")
    with open(path) as f:
        for line in f:
            m = pat.match(line)
            if m:
                if m.group(2) == "SentPackets":
                    sent += float(m.group(3)); n_nodes += 1
                else:
                    busy += float(m.group(3))
    return sent, busy, n_nodes


def calibration_and_channel():
    rows = []
    for s in SEEDS:
        for n in NS:
            rid = f"s{s:02d}_n{n:03d}_r20_m1_aMIX_pMIX"; d = LOGS / rid
            cd = pd.read_csv(d / "calibration_details.csv")
            ok = cd[cd.profile_ok == 1]
            sent, busy, nn = sca_totals(d / "stats.sca")
            n_rsu_msgs = cd.n_msgs.sum() / 2; n_veh_msgs = cd.n_msgs.sum() / 2
            cal_air_s = (n_rsu_msgs * airtime_us(80) + n_veh_msgs * airtime_us(96 + PROOF)) * 1e-6
            ev = pd.read_csv(d / "vdf_events.csv", usecols=["valid", "no_response"])
            n_ans = int(((ev.valid == 1) & (ev.no_response == 0)).sum())          # answered regular puzzles
            reg_air_s = n_ans * airtime_us(96 + PROOF) * 1e-6
            cd = cd.assign(n_bytes=cd.n_bytes + (cd.n_msgs // 2) * PROOF)        # answers carry y and pi
            ok = cd[cd.profile_ok == 1]
            veh = cd.groupby("phys_id").agg(msgs=("n_msgs", "sum"), bytes=("n_bytes", "sum"), time_s=("duration_s", "sum"), sessions=("n_msgs", "size"))
            rows.append(dict(run_id=rid, seed=s, N=n, vehicles=len(veh), sessions=len(cd), sessions_per_vehicle=len(cd) / len(veh),
                             recalib_share=cd.is_recalib.mean(), valid_share=cd.profile_ok.mean(),
                             msgs_per_calibration=ok.n_msgs.mean(), bytes_per_calibration=ok.n_bytes.mean(),
                             time_per_calibration_s=ok.duration_s.mean(), time_per_calibration_p95_s=ok.duration_s.quantile(0.95),
                             msgs_per_vehicle=veh.msgs.mean(), bytes_per_vehicle=veh.bytes.mean(), time_per_vehicle_s=veh.time_s.mean(),
                             calib_frames=cd.n_msgs.sum(), all_frames=sent, frame_share=cd.n_msgs.sum() / sent if sent else np.nan,
                             calib_airtime_s=cal_air_s, channel_time_share=cal_air_s / SIM_T,
                             calib_airtime_ms_per_s=1000 * cal_air_s / SIM_T, mac_nodes=nn,
                             regular_answers=n_ans, regular_answer_airtime_share=reg_air_s / SIM_T))
        print(f"calibration/channel seed {s} done", flush=True)
    R = pd.DataFrame(rows); R.to_csv(OUT / "E5_calibration_per_run.csv", index=False)
    S = R.drop(columns=["run_id"]).groupby("N").agg(["mean", "std"]); S.columns = [f"{a}_{b}" for a, b in S.columns]
    S.to_csv(OUT / "E5_calibration_by_N.csv")
    return R


def fog_memory():
    # VehicleProfile: physId + deviceClass strings (2 x 32 B), 8 doubles, 3 ints, 1 bool -> padded to 8 B
    prof_entry = 2 * 32 + 8 * 8 + 3 * 4 + 1; prof_entry = int(math.ceil(prof_entry / 8) * 8)
    # forwarding observation record kept for W_f = 30 s: time, forwarded flag, link quality, delay (4 x 8 B) + identity key share
    obs_rec = 4 * 8
    id_entry = 32 + 8 * 8      # per monitored identity: key string + 8 running counters/values (n, f, FR, p_hat, BR, DD, score, t)
    rows = []
    for s in SEEDS:
        rid = f"s{s:02d}_n300_r20_m1_aMIX_pMIX"; d = LOGS / rid
        prof = pd.read_csv(d / "profiles.csv")
        hops = pd.read_csv(d / "hops.csv", usecols=["t_send", "next_hop_identity", "is_dest"])
        h = hops[hops.is_dest == 0]
        sec = np.floor(h.t_send.values).astype(int)
        per_s = np.bincount(sec, minlength=int(SIM_T) + 1)
        win = np.convolve(per_s, np.ones(30, dtype=int), mode="full")[: len(per_s)]       # records in the last 30 s
        ids_win = []
        for t in range(30, int(SIM_T) + 1, 10):
            m = (h.t_send.values > t - 30) & (h.t_send.values <= t)
            ids_win.append(h.next_hop_identity.values[m].size and len(set(h.next_hop_identity.values[m])))
        n_prof = prof.phys_id.nunique()
        rows.append(dict(run_id=rid, profile_entries=n_prof, profile_entry_bytes=prof_entry, profile_table_kib=n_prof * prof_entry / 1024,
                         fw_records_peak_30s=int(win.max()), fw_record_bytes=obs_rec, fw_ids_peak=int(max(ids_win)),
                         fw_counters_kib=(int(win.max()) * obs_rec + int(max(ids_win)) * id_entry) / 1024))
    R = pd.DataFrame(rows); R.to_csv(OUT / "E5_fog_memory_N300.csv", index=False)
    return R


def inference():
    import os
    for v in ("OMP_NUM_THREADS", "TF_NUM_INTRAOP_THREADS"):
        os.environ[v] = str(A.threads)
    import keras, tensorflow as tf
    model = keras.models.load_model(ROOT / "models" / "step12_cnn_lstm.keras", compile=False)
    # largest number of identities active in one second at N = 300 (campaign A, all seeds)
    peak = 0
    for s in SEEDS:
        d = pd.read_parquet(DATA / f"s{s:02d}_n300_r20_m1_aMIX_pMIX.parquet", columns=["t", "identity_id"])
        peak = max(peak, int(d.assign(sec=np.floor(d.t)).groupby("sec").identity_id.nunique().max()))
    X = np.load(DATA / "test_X.npy", mmap_mode="r")
    Xb = np.array(X[:max(peak, 1024)], dtype=np.float32)
    f = tf.function(lambda x: model(x, training=False))
    f(Xb[:1]); f(Xb[:peak])                    # warm-up / tracing
    single = []
    for i in range(300):
        t = time.perf_counter(); f(Xb[i:i + 1]).numpy(); single.append(time.perf_counter() - t)
    batch = []
    for _ in range(30):
        t = time.perf_counter(); f(Xb[:peak]).numpy(); batch.append(time.perf_counter() - t)
    res = dict(cpu=platform.processor(), threads=A.threads, tf=tf.__version__, peak_identities_per_second_N300=peak,
               latency_single_window_ms_median=1000 * float(np.median(single)), latency_single_window_ms_p95=1000 * float(np.percentile(single, 95)),
               batch_peak_ms_median=1000 * float(np.median(batch)), per_identity_in_batch_us=1e6 * float(np.median(batch)) / peak,
               throughput_windows_per_s=peak / float(np.median(batch)),
               realtime_margin=1.0 / float(np.median(batch)), note="one window per identity per beacon (1 Hz); margin = how many times faster than real time the peak second is processed")
    json.dump(res, open(OUT / "E5_inference.json", "w"), indent=2)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    if A.inference:
        inference()
    else:
        R = calibration_and_channel()
        M = fog_memory()
        cols = ["vehicles", "sessions_per_vehicle", "valid_share", "msgs_per_calibration", "bytes_per_calibration", "time_per_calibration_s",
                "msgs_per_vehicle", "bytes_per_vehicle", "time_per_vehicle_s", "frame_share", "channel_time_share", "calib_airtime_ms_per_s", "regular_answer_airtime_share"]
        with pd.option_context("display.width", 250, "display.max_columns", 30):
            print(R.groupby("N")[cols].mean().round(4).to_string())
            print(M.round(2).to_string(index=False)); print(M.mean(numeric_only=True).round(2).to_string())
