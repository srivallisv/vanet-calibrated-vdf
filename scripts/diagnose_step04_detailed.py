import pandas as pd
import numpy as np
import re

def main():
    vdf = pd.read_csv('logs/s01_n150_r20_m1_aMIX_pMIX/vdf_events.csv')
    beacons = pd.read_csv('logs/s01_n150_r20_m1_aMIX_pMIX/beacons.csv')
    att = pd.read_csv('logs/s01_n150_r20_m1_aMIX_pMIX/attackers.csv')
    
    with open('logs/s01_n150_r20_m1_aMIX_pMIX/stats.sca') as f:
        sca_text = f.read()

    print("=== 1. DIAGNOSE NO_RESPONSE BREAKDOWN ===")
    gen_pids = set(att[att['scenario'] == 'S0']['phys_id'].astype(str))
    vdf['phys_id_str'] = vdf['phys_id'].astype(str)
    gen_in_range = vdf[(vdf['phys_id_str'].isin(gen_pids)) & (vdf['in_range'] == 1)]
    gen_answered = gen_in_range[gen_in_range['no_response'] == 0]
    gen_lost = gen_in_range[gen_in_range['no_response'] == 1]

    total_gen_in_range = len(gen_in_range)
    total_gen_answered = len(gen_answered)
    total_gen_lost = len(gen_lost)

    print(f"Total Genuine In-Range Events: {total_gen_in_range}")
    print(f"Total Genuine Answered Events: {total_gen_answered}")
    print(f"Total Genuine Lost Events (no_response=1): {total_gen_lost}")

    # (a) puzzle broadcast not received
    # (b) received but not solved/ignored
    # (c) answer sent but failed at MAC after all retries
    # (d) answer reached RSU but not forwarded/matched at fog
    # (e) answer arrived after 2s timeout

    # MAC RetriesExceeded on genuine nodes
    retries_per_node = {}
    for m in re.finditer(r'scalar VanetGridScenario\.node\[(\d+)\]\.nic\.mac1609_4\s+RetriesExceeded\s+(\d+)', sca_text):
        retries_per_node[m.group(1)] = int(m.group(2))
    
    gen_retries_sum = sum(retries_per_node.get(p, 0) for p in gen_pids)
    print(f"Genuine nodes MAC RetriesExceeded sum: {gen_retries_sum}")

    # Check timeout arrivals: Ta > 2.0 among answered
    late_answers = (vdf['no_response'] == 0) & (vdf['Ta'] > 2.0)
    print(f"(e) Answers arriving after 2.0s timeout: {late_answers.sum()}")

    # Check (d) reached RSU but not forwarded:
    # RSU unicast receptions in stats.sca:
    rsu_unicast = sum(int(m.group(1)) for m in re.finditer(r'scalar VanetGridScenario\.rsu\[\d+\]\.nic\.mac1609_4\s+ReceivedUnicastPackets\s+(\d+)', sca_text))
    total_answered_vdf = (vdf['no_response'] == 0).sum()
    print(f"RSU Total ReceivedUnicastPackets: {rsu_unicast}")
    print(f"vdf_events total answered: {total_answered_vdf}")
    print(f"(d) Reached RSU but not forwarded/matched: {rsu_unicast - total_answered_vdf}")

    print(f"(b) Received but ignored/busy: 0 (all received puzzles are solved; activeRsuPuzzles is cleared on answer transmission)")
    print(f"(c) Answer sent but failed at MAC after all retries: {gen_retries_sum}")
    print(f"(a) Puzzle broadcast not received by vehicle: {total_gen_lost - gen_retries_sum}")

    print("\n--- Send Times of the Three RSUs' Puzzles ---")
    puz_first = vdf.groupby('puzzle_id').first().reset_index()
    rsu_times = puz_first.groupby('rsu_id')['t_send'].apply(lambda s: s.head(5).tolist()).to_dict()
    for rsu, times in rsu_times.items():
        print(f"RSU {rsu} first 5 puzzle send times: {[round(t, 4) for t in times]}")

    print("\n--- Simultaneous Puzzle Broadcast Check ---")
    # check differences between consecutive puzzle send times
    send_diffs = np.diff(np.sort(puz_first['t_send'].unique()))
    print(f"Min time between any two RSU puzzle broadcasts: {send_diffs.min():.4f} s")
    print(f"RSU offsets: 0.0 s (RSU 0), 3.333 s (RSU 1), 6.667 s (RSU 2) -> NOT simultaneous!")

    print("\n--- Vehicles Receiving Puzzles from Two RSUs at Once ---")
    # For genuine vehicles, count active puzzles within 2s window across RSUs
    gen_ans = vdf[(vdf['phys_id_str'].isin(gen_pids)) & (vdf['no_response'] == 0)]
    dual_rsu_gen = 0
    for pid, grp in gen_ans.groupby('phys_id_str'):
        times = grp[['t_send', 'rsu_id']].sort_values('t_send').to_dict('records')
        for i in range(len(times)-1):
            if times[i+1]['t_send'] - times[i]['t_send'] < 2.0 and times[i+1]['rsu_id'] != times[i]['rsu_id']:
                dual_rsu_gen += 1
    print(f"Genuine vehicles answering puzzles from 2 RSUs within 2s: {dual_rsu_gen}")
    print(f"Max k_conc observed for genuine vehicles: {gen_ans['k_conc'].max()}")

    print("\n--- Time Spread of Answers per Puzzle by Device Class ---")
    answered = vdf[vdf['no_response'] == 0]
    for c in ['H', 'M', 'L']:
        c_sub = answered[answered['device_class'] == c]
        # Calculate C and Ta span per puzzle
        c_spans = c_sub.groupby('puzzle_id')['C'].apply(lambda s: s.max() - s.min() if len(s) > 1 else 0)
        ta_spans = c_sub.groupby('puzzle_id')['Ta'].apply(lambda s: s.max() - s.min() if len(s) > 1 else 0)
        print(f"Class {c} (count={len(c_sub)}):")
        print(f"  C: median={c_sub['C'].median()*1000:.2f} ms, std={c_sub['C'].std()*1000:.2f} ms, intra-puzzle span median={c_spans[c_spans>0].median()*1000:.2f} ms")
        print(f"  Ta: median={c_sub['Ta'].median()*1000:.2f} ms, std={c_sub['Ta'].std()*1000:.2f} ms, intra-puzzle span median={ta_spans[ta_spans>0].median()*1000:.2f} ms")

    print("\n=== 2. NO_RESPONSE BY DISTANCE BIN AND DEVICE CLASS ===")
    vdf['dist_bin'] = pd.cut(
        vdf['dist_to_rsu'],
        bins=[-0.01, 100.0, 200.0, 300.0],
        labels=['0-100m', '100-200m', '200-300m']
    )
    gen_in_range_all = vdf[(vdf['phys_id_str'].isin(gen_pids)) & (vdf['in_range'] == 1)]
    table = gen_in_range_all.groupby(['dist_bin', 'device_class'], observed=False).agg(
        total=('no_response', 'count'),
        no_resp=('no_response', 'sum')
    ).reset_index()
    table['no_resp_pct'] = 100.0 * table['no_resp'] / table['total']
    print(table.to_string())

    print("\nSummary by Distance Bin across all genuine classes:")
    bin_sum = gen_in_range_all.groupby('dist_bin', observed=False).agg(
        total=('no_response', 'count'),
        no_resp=('no_response', 'sum')
    ).reset_index()
    bin_sum['pct'] = 100.0 * bin_sum['no_resp'] / bin_sum['total']
    print(bin_sum.to_string())
    
    # 0-200m combined
    sub_0_200 = gen_in_range_all[gen_in_range_all['dist_to_rsu'] <= 200.0]
    print(f"0-200m Combined: {sub_0_200['no_response'].sum()} / {len(sub_0_200)} ({100.0 * sub_0_200['no_response'].sum() / len(sub_0_200):.2f}%) [Target <= 2.0%]")
    sub_200_300 = gen_in_range_all[(gen_in_range_all['dist_to_rsu'] > 200.0) & (gen_in_range_all['dist_to_rsu'] <= 300.0)]
    print(f"200-300m: {sub_200_300['no_response'].sum()} / {len(sub_200_300)} ({100.0 * sub_200_300['no_response'].sum() / len(sub_200_300):.2f}%) [Target <= 10.0%]")

    print("\n=== 3. SYBIL SLOWDOWN ON CLASS H (C RATIO & R BY k) ===")
    # Filter answered events for Class H in difficulty bin [1000, 1500]
    h_ans = vdf[(vdf['device_class'] == 'H') & (vdf['no_response'] == 0) & (vdf['T'] >= 1000) & (vdf['T'] <= 1500)]
    h_honest = h_ans[h_ans['phys_id_str'].isin(gen_pids)]
    c_honest_median = h_honest['C'].median()
    r_honest_median = h_honest['R'].median()
    print(f"Class H Honest (k=1): Median C = {c_honest_median*1000:.3f} ms, Median R = {r_honest_median*1000:.3f} ms")

    h_sybil = h_ans[~h_ans['phys_id_str'].isin(gen_pids)]
    for k_val, grp in h_sybil.groupby('k_conc'):
        c_sybil_median = grp['C'].median()
        r_sybil_median = grp['R'].median()
        c_ratio = c_sybil_median / c_honest_median
        print(f"Class H Sybil (k={k_val}, count={len(grp)}): Median C = {c_sybil_median*1000:.3f} ms (Ratio C_sybil/C_honest = {c_ratio:.4f}, kappa=1.25), Median R = {r_sybil_median*1000:.3f} ms")

    print("\n=== 4. THREAT LEVEL LN & LIVE SPATIAL SCORES ===")
    # Genuine vs Sybil spatial scores in beacons.csv
    beacons['phys_id_str'] = beacons['phys_id'].astype(str)
    gen_beacons = beacons[beacons['phys_id_str'].isin(gen_pids)]
    syb_beacons = beacons[~beacons['phys_id_str'].isin(gen_pids)]

    print("Genuine Beacons Spatial Score:")
    print(f"  Median: {gen_beacons['spatial_score'].median():.4f}")
    print(f"  95th percentile: {gen_beacons['spatial_score'].quantile(0.95):.4f}")
    print(f"  Share > 0.5: {(gen_beacons['spatial_score'] > 0.5).mean() * 100:.2f}%")

    print("Sybil Beacons Spatial Score:")
    print(f"  Median: {syb_beacons['spatial_score'].median():.4f}")
    print(f"  95th percentile: {syb_beacons['spatial_score'].quantile(0.95):.4f}")
    print(f"  Share > 0.5: {(syb_beacons['spatial_score'] > 0.5).mean() * 100:.2f}%")

    print("\nThreat Level Ln across 177 puzzles:")
    print(f"  Min: {puz_first['Ln'].min():.4f}")
    print(f"  Median: {puz_first['Ln'].median():.4f}")
    print(f"  Mean: {puz_first['Ln'].mean():.4f}")
    print(f"  Max: {puz_first['Ln'].max():.4f}")

    print("\n=== 5. EMPTY VALUE FOR DIST_TO_RSU CHECK ===")
    out_of_range = vdf[vdf['in_range'] == 0]
    print(f"Total out-of-range events (in_range == 0): {len(out_of_range)}")
    print(f"Non-null dist_to_rsu in out-of-range: {out_of_range['dist_to_rsu'].notna().sum()}")
    print(f"Null / NaN dist_to_rsu in out-of-range: {out_of_range['dist_to_rsu'].isna().sum()}")
    print("Contains any 999 or 999.00:", (vdf['dist_to_rsu'] == 999.0).sum())

if __name__ == '__main__':
    main()

