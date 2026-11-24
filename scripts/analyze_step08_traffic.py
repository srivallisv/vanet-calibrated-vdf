"""Step 8 traffic and black-hole forwarding analysis script.

Analyzes hops.csv, rx_actions.csv, packets.csv, and attackers.csv across runs.
Produces results/step08_traffic.json and results/step08_traffic.csv.
"""

from pathlib import Path
import json
import sys
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def parse_attackers(att_path: Path):
    """Load attackers.csv and return identity-to-info mapping."""
    df_att = pd.read_csv(att_path)
    id_map = {}
    total_ids = 0
    sybil_ids = set()
    bh_ids = set()
    honest_ids = set()
    s2_ids = set()
    s3_ids = set()

    for _, row in df_att.iterrows():
        phys = str(row["phys_id"])
        scen = str(row["scenario"])
        p_val = float(row.get("p", 0.0))
        k_val = int(row.get("k", 1))
        y_syb = int(row.get("y_sybil", 0))
        y_bh = int(row.get("y_bh", 0))
        y_mal = int(row.get("y_mal", 0))

        raw_ids = str(row["identity_ids"]).split(";")
        for i_id in raw_ids:
            i_clean = i_id.strip()
            if not i_clean:
                continue
            total_ids += 1
            info = {
                "phys_id": phys,
                "scenario": scen,
                "p": p_val,
                "k": k_val,
                "y_sybil": y_syb,
                "y_bh": y_bh,
                "y_mal": y_mal,
                "is_honest": (y_mal == 0),
            }
            id_map[i_clean] = info
            if y_mal == 0:
                honest_ids.add(i_clean)
            if y_syb == 1:
                sybil_ids.add(i_clean)
            if y_bh == 1:
                bh_ids.add(i_clean)
            if scen == "S2":
                s2_ids.add(i_clean)
            elif scen == "S3":
                s3_ids.add(i_clean)

    return {
        "df": df_att,
        "id_map": id_map,
        "total_ids": total_ids,
        "honest_ids": honest_ids,
        "sybil_ids": sybil_ids,
        "bh_ids": bh_ids,
        "s2_ids": s2_ids,
        "s3_ids": s3_ids,
    }


def analyze_run(run_dir: Path):
    """Perform full Step 8 checks on one run directory."""
    run_id = run_dir.name
    hops_file = run_dir / "hops.csv"
    rx_file = run_dir / "rx_actions.csv"
    pkts_file = run_dir / "packets.csv"
    att_file = run_dir / "attackers.csv"

    if not (hops_file.exists() and rx_file.exists() and pkts_file.exists() and att_file.exists()):
        return None

    df_hops = pd.read_csv(hops_file)
    df_rx = pd.read_csv(rx_file)
    df_pkts = pd.read_csv(pkts_file)
    att_info = parse_attackers(att_file)
    id_map = att_info["id_map"]
    honest_ids = att_info["honest_ids"]

    # (a) Packet Accounting
    total_pkts = len(df_pkts)
    outcome_counts = df_pkts["outcome"].value_counts().to_dict()
    accounting_sum = sum(outcome_counts.values())
    accounting_match = (accounting_sum == total_pkts)

    in_flight = outcome_counts.get("in_flight", 0)
    delivered = outcome_counts.get("delivered", 0)
    dropped_int = outcome_counts.get("dropped_intentional", 0)
    lost_channel = outcome_counts.get("lost_channel", 0)
    hop_cap = outcome_counts.get("hop_cap", 0)
    no_route = outcome_counts.get("no_route", 0)

    # (b) Attacker Drop Behavior (rx_actions.csv)
    # Forwarding opportunities: action in ['drop', 'forward'] (excludes deliver)
    df_rx_opp = df_rx[df_rx["action"].isin(["drop", "forward"])].copy()
    
    # Attackers with p == 1.0
    df_p1 = df_rx_opp[df_rx_opp["p_drop"] == 1.0]
    p1_total = len(df_p1)
    p1_dropped = int((df_p1["action"] == "drop").sum()) if p1_total > 0 else 0
    p1_drop_rate = (p1_dropped / p1_total) if p1_total > 0 else 1.0
    p1_pass = (p1_drop_rate == 1.0) if p1_total > 0 else True

    # Drop fraction vs configured p
    p_drop_summary = {}
    for p_val, grp in df_rx_opp.groupby("p_drop"):
        tot = len(grp)
        drp = int((grp["action"] == "drop").sum())
        p_drop_summary[f"p_{p_val:.1f}"] = {
            "configured_p": float(p_val),
            "total_rx": tot,
            "dropped": drp,
            "observed_drop_rate": float(drp / tot) if tot > 0 else 0.0,
        }

    # (c) Honest next hops (sender view, is_dest == 0 in hops.csv)
    # Clean is_dest column (may be NaN or numeric)
    df_hops_clean = df_hops.copy()
    df_hops_clean["is_dest"] = pd.to_numeric(df_hops_clean["is_dest"], errors="coerce").fillna(0).astype(int)
    df_hops_clean["forwarded"] = pd.to_numeric(df_hops_clean["forwarded"], errors="coerce")
    df_hops_clean["lq"] = pd.to_numeric(df_hops_clean["lq"], errors="coerce")

    # Map rx_actions by (packet_id, hop_count)
    rx_action_map = dict(zip(zip(df_rx["packet_id"], df_rx["hop_count"]), df_rx["action"]))
    rx_set = set(zip(df_rx["packet_id"], df_rx["hop_count"]))

    # Honest next hops where is_dest == 0
    df_hops_honest = df_hops_clean[
        (df_hops_clean["is_dest"] == 0) &
        (df_hops_clean["next_hop_identity"].isin(honest_ids))
    ].copy()

    hop_keys = list(zip(df_hops_honest["packet_id"], df_hops_honest["hop_index"]))
    df_hops_honest["is_rx"] = [1 if k in rx_set else 0 for k in hop_keys]
    df_hops_honest["is_fwd_by_rx"] = [1 if rx_action_map.get(k) == "forward" else 0 for k in hop_keys]

    honest_fw_count = len(df_hops_honest)
    honest_fw_overall = float(df_hops_honest["forwarded"].mean()) if honest_fw_count > 0 else 0.0
    honest_fw_below_1 = (honest_fw_overall < 1.0)

    # By LQ bin
    bins = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0001]
    labels = ["0.0-0.2", "0.2-0.4", "0.4-0.6", "0.6-0.8", "0.8-1.0"]
    df_hops_honest["lq_bin"] = pd.cut(df_hops_honest["lq"], bins=bins, labels=labels, right=False)
    lq_bin_summary = {}
    bin_rates = []
    for l_label, b_grp in df_hops_honest.groupby("lq_bin", observed=False):
        b_tot = len(b_grp)
        b_rate = float(b_grp["forwarded"].mean()) if b_tot > 0 else None
        b_mean_lq = float(b_grp["lq"].mean()) if b_tot > 0 else None
        b_mean_lq_sq = float((b_grp["lq"]**2).mean()) if b_tot > 0 else None
        b_ratio = (b_rate / b_mean_lq_sq) if (b_rate is not None and b_mean_lq_sq is not None and b_mean_lq_sq > 0) else None

        rx_cnt = int(b_grp["is_rx"].sum()) if b_tot > 0 else 0
        fwd_cnt = int(b_grp["is_fwd_by_rx"].sum()) if b_tot > 0 else 0
        ovh_cnt = int((b_grp["forwarded"] == 1).sum()) if b_tot > 0 else 0

        p_rx = (rx_cnt / b_tot) if b_tot > 0 else None
        p_fwd_given_rx = (fwd_cnt / rx_cnt) if rx_cnt > 0 else None
        p_overhear_given_fwd = (ovh_cnt / fwd_cnt) if fwd_cnt > 0 else None

        lq_bin_summary[str(l_label)] = {
            "count": b_tot,
            "observed_fw_rate": b_rate,
            "mean_lq": b_mean_lq,
            "mean_lq_sq": b_mean_lq_sq,
            "ratio_obs_to_lq_sq": b_ratio,
            "p_rx": p_rx,
            "p_fwd_given_rx": p_fwd_given_rx,
            "p_overhear_given_fwd": p_overhear_given_fwd,
        }
        if b_rate is not None and b_tot >= 10:
            bin_rates.append(b_rate)

    # Check if forwarding rate increases with link quality across valid bins
    lq_monotonic = (bin_rates == sorted(bin_rates)) if len(bin_rates) >= 2 else True

    # (d) Honest vehicles never drop (rx_actions.csv)
    honest_phys = set(att_info["df"][att_info["df"]["y_mal"] == 0]["phys_id"])
    df_rx_honest = df_rx[df_rx["receiver_phys"].isin(honest_phys)]
    honest_drops = int((df_rx_honest["action"] == "drop").sum())
    honest_never_drop_pass = (honest_drops == 0)

    # (e) Sybil attraction
    # In hops.csv, count next_hop_identity selections
    total_hops_chosen = len(df_hops_clean)
    sybil_hops = int(df_hops_clean["next_hop_identity"].isin(att_info["sybil_ids"]).sum())
    s2_hops = int(df_hops_clean["next_hop_identity"].isin(att_info["s2_ids"]).sum())
    s3_hops = int(df_hops_clean["next_hop_identity"].isin(att_info["s3_ids"]).sum())

    share_sybil_hops = (sybil_hops / total_hops_chosen) if total_hops_chosen > 0 else 0.0
    share_s2_hops = (s2_hops / total_hops_chosen) if total_hops_chosen > 0 else 0.0
    share_s3_hops = (s3_hops / total_hops_chosen) if total_hops_chosen > 0 else 0.0

    total_network_ids = att_info["total_ids"]
    share_sybil_ids = (len(att_info["sybil_ids"]) / total_network_ids) if total_network_ids > 0 else 0.0
    share_s2_ids = (len(att_info["s2_ids"]) / total_network_ids) if total_network_ids > 0 else 0.0
    share_s3_ids = (len(att_info["s3_ids"]) / total_network_ids) if total_network_ids > 0 else 0.0

    sybil_attraction_ratio = (share_s3_hops / share_s3_ids) if share_s3_ids > 0 else None

    # (f) PDR, hops of delivered packets, per-hop delay
    effective_pkts = total_pkts - in_flight
    pdr = (delivered / effective_pkts) if effective_pkts > 0 else 0.0

    df_delivered = df_pkts[df_pkts["outcome"] == "delivered"]
    deliv_hops = df_delivered["hops"].dropna()
    hops_summary = {
        "mean": float(deliv_hops.mean()) if len(deliv_hops) > 0 else 0.0,
        "median": float(deliv_hops.median()) if len(deliv_hops) > 0 else 0.0,
        "min": int(deliv_hops.min()) if len(deliv_hops) > 0 else 0,
        "max": int(deliv_hops.max()) if len(deliv_hops) > 0 else 0,
        "std": float(deliv_hops.std()) if len(deliv_hops) > 1 else 0.0,
    }

    df_fw_hops = df_hops_clean[df_hops_clean["forwarded"] == 1]
    hop_delays = pd.to_numeric(df_fw_hops["hop_delay_s"], errors="coerce").dropna()
    delay_summary = {
        "mean_s": float(hop_delays.mean()) if len(hop_delays) > 0 else 0.0,
        "median_s": float(hop_delays.median()) if len(hop_delays) > 0 else 0.0,
        "p90_s": float(np.percentile(hop_delays, 90)) if len(hop_delays) > 0 else 0.0,
        "p95_s": float(np.percentile(hop_delays, 95)) if len(hop_delays) > 0 else 0.0,
    }

    # (g) Hops.csv ground truth check
    forbidden = ["is_attacker", "y_mal", "y_sybil", "y_bh", "p_drop", "scenario", "action", "ground_truth", "dropper"]
    hops_cols = [c.lower() for c in df_hops.columns]
    gt_cols_found = [c for c in hops_cols if any(f in c for f in forbidden)]
    hops_no_gt_pass = (len(gt_cols_found) == 0)

    return {
        "run_id": run_id,
        "total_packets": total_pkts,
        "accounting": {
            "sum": accounting_sum,
            "match": accounting_match,
            "delivered": delivered,
            "dropped_intentional": dropped_int,
            "lost_channel": lost_channel,
            "hop_cap": hop_cap,
            "no_route": no_route,
            "in_flight": in_flight,
        },
        "pdr": pdr,
        "attacker_p1_drop": {
            "total_rx": p1_total,
            "dropped": p1_dropped,
            "rate": p1_drop_rate,
            "pass": p1_pass,
        },
        "dropper_by_p": p_drop_summary,
        "honest_forwarding": {
            "total_hops": honest_fw_count,
            "overall_rate": honest_fw_overall,
            "below_1": honest_fw_below_1,
            "lq_monotonic": lq_monotonic,
            "by_lq_bin": lq_bin_summary,
        },
        "honest_never_drop": {
            "honest_rx_count": len(df_rx_honest),
            "honest_drops": honest_drops,
            "pass": honest_never_drop_pass,
        },
        "sybil_attraction": {
            "total_hops": total_hops_chosen,
            "total_ids": total_network_ids,
            "s2_id_share": share_s2_ids,
            "s2_hop_share": share_s2_hops,
            "s3_id_share": share_s3_ids,
            "s3_hop_share": share_s3_hops,
            "s3_attraction_ratio": sybil_attraction_ratio,
        },
        "delivered_hops": hops_summary,
        "hop_delay": delay_summary,
        "hops_no_gt": {
            "columns": list(df_hops.columns),
            "forbidden_found": gt_cols_found,
            "pass": hops_no_gt_pass,
        },
    }


def main():
    runs = [
        "s01_n150_r00_m0_aS0_p000",
        "s01_n150_r20_m0_aMIX_pMIX",
        "s01_n150_r20_m1_aMIX_pMIX",
        "s01_n150_r20_m2_aMIX_pMIX",
    ]

    all_results = {}
    csv_rows = []

    for r_id in runs:
        r_dir = PROJECT_ROOT / "logs" / r_id
        res = analyze_run(r_dir)
        if res is not None:
            all_results[r_id] = res
            ac = res["accounting"]
            ap1 = res["attacker_p1_drop"]
            h_fw = res["honest_forwarding"]
            h_nd = res["honest_never_drop"]
            syb = res["sybil_attraction"]
            deliv = res["delivered_hops"]

            csv_rows.append({
                "run_id": r_id,
                "total_pkts": res["total_packets"],
                "delivered": ac["delivered"],
                "dropped_int": ac["dropped_intentional"],
                "lost_channel": ac["lost_channel"],
                "hop_cap": ac["hop_cap"],
                "no_route": ac["no_route"],
                "in_flight": ac["in_flight"],
                "accounting_pass": ac["match"],
                "pdr": f"{res['pdr']*100:.2f}%",
                "p1_drop_rate": f"{ap1['rate']*100:.2f}%" if ap1["total_rx"] > 0 else "N/A",
                "honest_fw_rate": f"{h_fw['overall_rate']*100:.2f}%",
                "honest_lq_monotonic": h_fw["lq_monotonic"],
                "honest_drops": h_nd["honest_drops"],
                "s3_id_share": f"{syb['s3_id_share']*100:.2f}%",
                "s3_hop_share": f"{syb['s3_hop_share']*100:.2f}%",
                "s3_attraction_ratio": f"{syb['s3_attraction_ratio']:.2f}" if syb["s3_attraction_ratio"] is not None else "N/A",
                "delivered_hops_mean": f"{deliv['mean']:.2f}",
                "delivered_hops_median": f"{deliv['median']:.1f}",
                "hops_no_gt_pass": res["hops_no_gt"]["pass"],
            })

    out_json = PROJECT_ROOT / "results" / "step08_traffic.json"
    out_csv = PROJECT_ROOT / "results" / "step08_traffic.csv"
    out_json.parent.mkdir(parents=True, exist_ok=True)

    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(all_results, f, indent=2)

    df_summary = pd.DataFrame(csv_rows)
    df_summary.to_csv(out_csv, index=False)

    print(f"Saved Step 8 traffic analysis to {out_json} and {out_csv}")
    if len(df_summary) > 0:
        print("\nSummary Table:")
        print(df_summary.to_string(index=False))


if __name__ == "__main__":
    main()

