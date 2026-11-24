"""Detailed diagnostic script for Step 8 data traffic and overhearing.
Computes items (a)-(e) requested for Problem 2 and outputs results/step08_diagnosis.json.
"""

from collections import defaultdict
from pathlib import Path
import json
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def parse_scalars_from_sca(sca_path: Path) -> dict:
    """Parse OMNeT++ stats.sca into a dictionary of {scalar_name: [values]}."""
    scalars = defaultdict(list)
    if not sca_path.exists():
        return {}
    with open(sca_path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            if line.startswith("scalar "):
                parts = line.split()
                if len(parts) >= 4:
                    module = parts[1]
                    name = parts[2]
                    try:
                        val = float(parts[3])
                        scalars[name].append((module, val))
                    except ValueError:
                        pass
    return scalars


def build_phys_mapping(df_attackers: pd.DataFrame, df_beacons: pd.DataFrame) -> dict:
    """Map identity_id to phys_id (as str)."""
    mapping = {}
    for _, row in df_attackers.iterrows():
        phys = str(row["phys_id"])
        ids_raw = str(row["identity_ids"])
        ids = [x.strip() for x in ids_raw.replace(";", ",").split(",") if x.strip()]
        for iid in ids:
            mapping[iid] = phys

    # Fallback to beacons
    if "identity_id" in df_beacons.columns and "phys_id" in df_beacons.columns:
        for _, row in df_beacons[["identity_id", "phys_id"]].drop_duplicates().iterrows():
            iid = str(row["identity_id"])
            if iid not in mapping:
                mapping[iid] = str(row["phys_id"])
    return mapping


def run_diagnosis(
    run_dir: Path,
    step7_sca_path: Path = None,
    out_json: Path = None,
) -> dict:
    print(f"Diagnosing {run_dir.name}...")
    hops_file = run_dir / "hops.csv"
    rx_file = run_dir / "rx_actions.csv"
    packets_file = run_dir / "packets.csv"
    attackers_file = run_dir / "attackers.csv"
    true_pos_file = run_dir / "true_positions.csv"
    beacons_file = run_dir / "beacons.csv"
    snapshots_file = run_dir / "v2v_snapshots.csv"
    sca_file = run_dir / "stats.sca"

    df_hops = pd.read_csv(hops_file)
    df_rx = pd.read_csv(rx_file)
    df_packets = pd.read_csv(packets_file)
    df_attackers = pd.read_csv(attackers_file)
    df_pos = pd.read_csv(true_pos_file)
    df_beacons = pd.read_csv(beacons_file)
    df_snap = pd.read_csv(snapshots_file) if snapshots_file.exists() else pd.DataFrame()

    id_to_phys = build_phys_mapping(df_attackers, df_beacons)

    # Pre-index true_positions by phys_id
    pos_by_phys = {}
    for phys, group in df_pos.groupby("phys_id"):
        pos_by_phys[str(phys)] = (
            group["t"].values,
            group["true_x"].values,
            group["true_y"].values,
        )

    def get_pos(phys_id: str, t: float):
        entry = pos_by_phys.get(str(phys_id))
        if entry is None or len(entry[0]) == 0:
            return None, None
        ts, xs, ys = entry
        idx = np.searchsorted(ts, t)
        if idx == 0:
            return xs[0], ys[0]
        if idx >= len(ts):
            return xs[-1], ys[-1]
        # Linear interpolation
        t0, t1 = ts[idx - 1], ts[idx]
        if t1 == t0:
            return xs[idx], ys[idx]
        alpha = (t - t0) / (t1 - t0)
        return xs[idx - 1] + alpha * (xs[idx] - xs[idx - 1]), ys[idx - 1] + alpha * (ys[idx] - ys[idx - 1])

    # Pre-index rx_actions by (packet_id, hop_count)
    rx_set = set(zip(df_rx["packet_id"], df_rx["hop_count"]))
    rx_action_map = dict(zip(zip(df_rx["packet_id"], df_rx["hop_count"]), df_rx["action"]))

    # Attacker set
    attacker_phys = set(df_attackers[df_attackers["scenario"].isin(["S1", "S2", "S3", "S4"])]["phys_id"].astype(str))

    # Pre-index beacon timestamps by identity_id for neighbour age
    beacon_ts_by_id = {}
    for iid, group in df_beacons.groupby("identity_id"):
        beacon_ts_by_id[str(iid)] = np.sort(group["t"].values)

    # Analyze hops
    dist_bins = ["0-100m", "100-200m", "200-300m", ">300m"]
    data_rx_by_dist = {b: {"sent": 0, "received": 0} for b in dist_bins}
    chosen_distances = []
    neighbour_ages = []

    # For honest next hops breakdown
    honest_lq_bins = ["0.0-0.2", "0.2-0.4", "0.4-0.6", "0.6-0.8", "0.8-1.0"]
    honest_by_lq = {
        b: {"sent": 0, "received": 0, "forwarded_by_rx": 0, "overheard_by_sender": 0}
        for b in honest_lq_bins
    }

    for _, row in df_hops.iterrows():
        pid = row["packet_id"]
        t_send = row["t_send"]
        s_phys = str(row["sender_phys"])
        nh_id = str(row["next_hop_identity"])
        nh_phys = id_to_phys.get(nh_id, "")
        is_dest = row["is_dest"]
        fwd_flag = row["forwarded"]
        hop_idx = row["hop_index"]
        lq = row["lq"]

        # Neighbour age
        bts = beacon_ts_by_id.get(nh_id)
        if bts is not None and len(bts) > 0:
            b_idx = np.searchsorted(bts, t_send) - 1
            if b_idx >= 0:
                age = t_send - bts[b_idx]
                neighbour_ages.append(float(age))

        # True distance
        xs, ys = get_pos(s_phys, t_send)
        xr, yr = get_pos(nh_phys, t_send)
        if xs is not None and xr is not None:
            dist = float(np.hypot(xs - xr, ys - yr))
            chosen_distances.append(dist)
            if dist < 100.0:
                dbin = "0-100m"
            elif dist < 200.0:
                dbin = "100-200m"
            elif dist < 300.0:
                dbin = "200-300m"
            else:
                dbin = ">300m"

            data_rx_by_dist[dbin]["sent"] += 1
            if (pid, hop_idx) in rx_set:
                data_rx_by_dist[dbin]["received"] += 1

        # Honest next hop breakdown (is_dest == 0)
        is_honest_nh = nh_phys not in attacker_phys and nh_phys != ""
        if is_dest == 0 and is_honest_nh:
            if lq < 0.2:
                lq_bin = "0.0-0.2"
            elif lq < 0.4:
                lq_bin = "0.2-0.4"
            elif lq < 0.6:
                lq_bin = "0.4-0.6"
            elif lq < 0.8:
                lq_bin = "0.6-0.8"
            else:
                lq_bin = "0.8-1.0"

            honest_by_lq[lq_bin]["sent"] += 1
            rx_action = rx_action_map.get((pid, hop_idx))
            if rx_action is not None:
                honest_by_lq[lq_bin]["received"] += 1
                if rx_action == "forward":
                    honest_by_lq[lq_bin]["forwarded_by_rx"] += 1
            if fwd_flag == 1:
                honest_by_lq[lq_bin]["overheard_by_sender"] += 1

    # Part a: Data vs Beacon reception ratio by distance bin
    beacon_rx_by_dist = {b: [] for b in dist_bins}
    if len(df_snap) > 0:
        for _, srow in df_snap.iterrows():
            d = srow["distance"]
            l = srow["lq"]
            if d < 100.0:
                beacon_rx_by_dist["0-100m"].append(l)
            elif d < 200.0:
                beacon_rx_by_dist["100-200m"].append(l)
            elif d < 300.0:
                beacon_rx_by_dist["200-300m"].append(l)
            else:
                beacon_rx_by_dist[">300m"].append(l)

    part_a = {
        "_note": "v2v_snapshots_windowed_lq is the windowed link quality estimate recorded in v2v_snapshots.csv, not an instantaneous beacon reception ratio for the exact sender-receiver pairs. Beacons use User Priority 3 (AC_BE in Veins 802.11p); data frames use User Priority 1 (AC_BK)."
    }
    for dbin in dist_bins:
        dsent = data_rx_by_dist[dbin]["sent"]
        drx = data_rx_by_dist[dbin]["received"]
        d_rate = (drx / dsent) if dsent > 0 else 0.0
        blist = beacon_rx_by_dist[dbin]
        b_rate = float(np.mean(blist)) if len(blist) > 0 else 0.0
        part_a[dbin] = {
            "data_frames_sent": dsent,
            "data_frames_received": drx,
            "data_reception_rate": d_rate,
            "v2v_snapshots_windowed_lq": b_rate,
            "data_to_beacon_ratio": (d_rate / b_rate) if b_rate > 0 else None,
        }

    # Part b: Chosen next hops distance & age distribution
    cdist = np.array(chosen_distances) if chosen_distances else np.array([0.0])
    cage = np.array(neighbour_ages) if neighbour_ages else np.array([0.0])
    part_b = {
        "distance_m": {
            "mean": float(np.mean(cdist)),
            "std": float(np.std(cdist)),
            "min": float(np.min(cdist)),
            "p10": float(np.percentile(cdist, 10)),
            "p25": float(np.percentile(cdist, 25)),
            "median": float(np.median(cdist)),
            "p75": float(np.percentile(cdist, 75)),
            "p90": float(np.percentile(cdist, 90)),
            "max": float(np.max(cdist)),
            "fraction_gt_200m": float(np.mean(cdist > 200.0)),
            "fraction_gt_250m": float(np.mean(cdist > 250.0)),
        },
        "time_since_last_rsu_heard_s": {
            "_note": "Measured from beacons.csv as t_send - last_rsu_rx_time. Note: sender's internal neighbour-table freshness check strictly guarantees candidate entries are <= neighbourFreshness (3.0 s).",
            "mean": float(np.mean(cage)),
            "std": float(np.std(cage)),
            "min": float(np.min(cage)),
            "p10": float(np.percentile(cage, 10)),
            "p25": float(np.percentile(cage, 25)),
            "median": float(np.median(cage)),
            "p75": float(np.percentile(cage, 75)),
            "p90": float(np.percentile(cage, 90)),
            "max": float(np.max(cage)),
        },
    }

    # Part c: MAC/PHY loss statistics from stats.sca
    cur_sca = parse_scalars_from_sca(sca_file)
    step7_sca = parse_scalars_from_sca(step7_sca_path) if step7_sca_path else {}

    def extract_stat(sca_dict, stat_name, agg="sum"):
        vals = [v for _, v in sca_dict.get(stat_name, [])]
        if not vals:
            return 0.0
        return float(np.sum(vals) if agg == "sum" else np.mean(vals))

    part_c = {
        "_baseline_note": "Step 7 baseline in E:\\VANET_Journal_backup was run pre-dither (dither_range = 0.0), commit e42ea2d (07-Nov-2026), and is included for PHY-level MAC/loss comparison only; not like-for-like with dither-0.50.",
        "current_run_with_data": {
            "snir_lost_packets_total": extract_stat(cur_sca, "SNIRLostPackets", "sum"),
            "rxtx_lost_packets_total": extract_stat(cur_sca, "RXTXLostPackets", "sum"),
            "total_lost_packets": extract_stat(cur_sca, "TotalLostPackets", "sum"),
            "dropped_packets_in_mac": extract_stat(cur_sca, "DroppedPacketsInMac", "sum"),
            "mac_collisions_total": extract_stat(cur_sca, "collisions:count", "sum"),
            "channel_busy_timeavg_mean": extract_stat(cur_sca, "channelBusy:timeavg", "mean"),
            "channel_busy_timeavg_max": float(np.max([v for _, v in cur_sca.get("channelBusy:timeavg", [(None, 0.0)])])),
            "received_broadcasts_total": extract_stat(cur_sca, "ReceivedBroadcasts", "sum"),
            "received_unicast_total": extract_stat(cur_sca, "ReceivedUnicastPackets", "sum"),
            "sent_packets_total": extract_stat(cur_sca, "SentPackets", "sum"),
            "times_into_backoff_total": extract_stat(cur_sca, "TimesIntoBackoff", "sum"),
        },
        "step7_baseline_no_data": {
            "snir_lost_packets_total": extract_stat(step7_sca, "SNIRLostPackets", "sum"),
            "rxtx_lost_packets_total": extract_stat(step7_sca, "RXTXLostPackets", "sum"),
            "total_lost_packets": extract_stat(step7_sca, "TotalLostPackets", "sum"),
            "dropped_packets_in_mac": extract_stat(step7_sca, "DroppedPacketsInMac", "sum"),
            "mac_collisions_total": extract_stat(step7_sca, "collisions:count", "sum"),
            "channel_busy_timeavg_mean": extract_stat(step7_sca, "channelBusy:timeavg", "mean"),
            "channel_busy_timeavg_max": float(np.max([v for _, v in step7_sca.get("channelBusy:timeavg", [(None, 0.0)])])) if step7_sca else 0.0,
            "received_broadcasts_total": extract_stat(step7_sca, "ReceivedBroadcasts", "sum"),
            "received_unicast_total": extract_stat(step7_sca, "ReceivedUnicastPackets", "sum"),
            "sent_packets_total": extract_stat(step7_sca, "SentPackets", "sum"),
            "times_into_backoff_total": extract_stat(step7_sca, "TimesIntoBackoff", "sum"),
        },
    }

    # Part d: Half-duplex analysis
    cur_tot_lost = part_c["current_run_with_data"]["total_lost_packets"]
    cur_rxtx_lost = part_c["current_run_with_data"]["rxtx_lost_packets_total"]
    part_d = {
        "rxtx_lost_packets_total": cur_rxtx_lost,
        "total_lost_packets": cur_tot_lost,
        "rxtx_fraction_of_losses": (cur_rxtx_lost / cur_tot_lost) if cur_tot_lost > 0 else 0.0,
        "explanation": "RXTXLostPackets is recorded by mac1609_4 whenever a packet transmission is attempted while radio is receiving or vice-versa (half-duplex collision).",
    }

    # Part e: Offered traffic load
    sim_duration = 600.0
    total_data_hops = len(df_hops)
    total_beacons = len(df_pos)
    vdf_events_file = run_dir / "vdf_events.csv"
    total_vdf_answers = len(pd.read_csv(vdf_events_file)) if vdf_events_file.exists() else 0

    data_bytes_total = total_data_hops * 512
    beacon_bytes_total = total_beacons * 100
    vdf_bytes_total = total_vdf_answers * 200

    part_e = {
        "sim_duration_s": sim_duration,
        "data_frames": {
            "total_sent": total_data_hops,
            "frames_per_sec": total_data_hops / sim_duration,
            "bytes_total": data_bytes_total,
            "kbps": (data_bytes_total * 8.0) / (sim_duration * 1000.0),
        },
        "beacon_frames": {
            "total_sent": total_beacons,
            "frames_per_sec": total_beacons / sim_duration,
            "bytes_total": beacon_bytes_total,
            "kbps": (beacon_bytes_total * 8.0) / (sim_duration * 1000.0),
        },
        "vdf_answers": {
            "total_sent": total_vdf_answers,
            "frames_per_sec": total_vdf_answers / sim_duration,
            "bytes_total": vdf_bytes_total,
            "kbps": (vdf_bytes_total * 8.0) / (sim_duration * 1000.0),
        },
        "data_to_beacon_frame_ratio": total_data_hops / total_beacons if total_beacons > 0 else 0.0,
        "data_to_beacon_load_kbps_ratio": data_bytes_total / beacon_bytes_total if beacon_bytes_total > 0 else 0.0,
    }

    # Honest forwarding breakdown
    honest_breakdown = {}
    for lbin in honest_lq_bins:
        hdata = honest_by_lq[lbin]
        sent = hdata["sent"]
        rec = hdata["received"]
        fwd = hdata["forwarded_by_rx"]
        ovh = hdata["overheard_by_sender"]

        p_reach = (rec / sent) if sent > 0 else 0.0
        p_fwd_given_reach = (fwd / rec) if rec > 0 else 0.0
        p_overhear_given_fwd = (ovh / fwd) if fwd > 0 else 0.0
        observed_fwd_rate = (ovh / sent) if sent > 0 else 0.0

        honest_breakdown[lbin] = {
            "hops_sent_to_honest": sent,
            "hops_received_by_next_hop": rec,
            "reach_ratio_p_rx": p_reach,
            "next_hop_forwards_p_fwd": p_fwd_given_reach,
            "overheard_by_sender_p_overhear": p_overhear_given_fwd,
            "observed_forwarding_rate": observed_fwd_rate,
        }

    diagnosis = {
        "run_id": run_dir.name,
        "part_a_data_vs_beacon_by_distance": part_a,
        "part_b_chosen_next_hop_dist_and_age": part_b,
        "part_c_mac_phy_stats": part_c,
        "part_d_half_duplex": part_d,
        "part_e_offered_load": part_e,
        "honest_forwarding_breakdown": honest_breakdown,
    }

    if out_json:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(diagnosis, f, indent=2)
        print(f"Saved diagnosis to {out_json}")

    return diagnosis


if __name__ == "__main__":
    run_dir = PROJECT_ROOT / "logs" / "s01_n150_r20_m1_aMIX_pMIX"
    step7_sca = Path("E:/VANET_Journal_backup/logs/s01_n150_r20_m1_aMIX_pMIX/stats.sca")
    out_json = PROJECT_ROOT / "results" / "step08_diagnosis.json"
    run_diagnosis(run_dir, step7_sca, out_json)
