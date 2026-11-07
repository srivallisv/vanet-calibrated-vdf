"""Step 3 Verification Script: Vehicle, Identity, and Attacker Assignment.

Validates:
1. Attacker counts over 10 seeds (N=150, rho=0.20, mixed): n_att == round(rho * N_inserted).
2. Scenario shares S1/S2/S3 within 5 percentage points of 0.25/0.25/0.50 averaged over 10 seeds.
3. k spread over {2, 3, 5} for Sybil scenarios (S1, S3).
4. Ground truth label table matches Guide Part 1.5 exactly for S0..S3.
5. Opaque random pseudonym format identical for genuine and attacking vehicles.
"""

from pathlib import Path
import re
import sys
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.attackers import create_attackers_roster, get_inserted_vehicle_ids


def verify_10_seed_assignments():
    print("=== Step 3: Assignment Checks Over 10 Seeds (N=150, rho=0.20, mixed) ===")
    
    seed_results = []
    all_k_s1_s3 = []
    label_mismatches = 0
    opaque_format_regex = re.compile(r"^ps_[0-9a-f]{8}$")
    invalid_ids = []

    for seed in range(1, 11):
        rou_file = PROJECT_ROOT / "sim" / f"routes_s{seed:02d}_n150.rou.xml"
        assert rou_file.exists(), f"Route file missing: {rou_file}"
        
        df = create_attackers_roster(
            route_file=rou_file,
            rho=0.20,
            scenario_mode="mixed",
            mix="Mix-1",
            seed=seed,
        )

        n_inserted = len(df)
        expected_att = int(round(0.20 * n_inserted))
        actual_att = int((df["scenario"] != "S0").sum())

        count_pass = (expected_att == actual_att)

        s_counts = df[df["scenario"] != "S0"]["scenario"].value_counts().to_dict()
        s1 = s_counts.get("S1", 0)
        s2 = s_counts.get("S2", 0)
        s3 = s_counts.get("S3", 0)

        # Collect k for S1 and S3
        k_s1_s3 = df[df["scenario"].isin(["S1", "S3"])]["k"].tolist()
        all_k_s1_s3.extend(k_s1_s3)

        # Check label table per Guide Part 1.5
        for _, row in df.iterrows():
            scen = row["scenario"]
            ys = row["y_sybil"]
            yb = row["y_bh"]
            ym = row["y_mal"]
            if scen == "S0" and (ys != 0 or yb != 0 or ym != 0):
                label_mismatches += 1
            elif scen == "S1" and (ys != 1 or yb != 0 or ym != 1):
                label_mismatches += 1
            elif scen == "S2" and (ys != 0 or yb != 1 or ym != 1):
                label_mismatches += 1
            elif scen == "S3" and (ys != 1 or yb != 1 or ym != 1):
                label_mismatches += 1

            # Check opaque pseudonyms
            ids = str(row["identity_ids"]).split(";")
            for id_str in ids:
                if not opaque_format_regex.match(id_str):
                    invalid_ids.append(id_str)

        seed_results.append({
            "seed": seed,
            "n_inserted": n_inserted,
            "expected_att": expected_att,
            "actual_att": actual_att,
            "count_pass": count_pass,
            "S1": s1,
            "S2": s2,
            "S3": s3,
            "att_total": actual_att,
        })

    df_res = pd.DataFrame(seed_results)
    print("\n--- Per-Seed Attacker Count Table ---")
    print(df_res[["seed", "n_inserted", "expected_att", "actual_att", "count_pass", "S1", "S2", "S3"]].to_string(index=False))

    all_counts_pass = df_res["count_pass"].all()
    print(f"\n1. Attacker count check: {'PASS' if all_counts_pass else 'FAIL'} (all 10 seeds match round(rho * N_inserted))")

    # Scenario shares over all 10 seeds
    total_att = df_res["att_total"].sum()
    tot_s1 = df_res["S1"].sum()
    tot_s2 = df_res["S2"].sum()
    tot_s3 = df_res["S3"].sum()

    share_s1 = tot_s1 / total_att
    share_s2 = tot_s2 / total_att
    share_s3 = tot_s3 / total_att

    s1_diff = abs(share_s1 - 0.25)
    s2_diff = abs(share_s2 - 0.25)
    s3_diff = abs(share_s3 - 0.50)

    shares_pass = (s1_diff <= 0.05) and (s2_diff <= 0.05) and (s3_diff <= 0.05)
    print(f"\n2. Scenario shares over 10 seeds (total attackers = {total_att}):")
    print(f"   S1 share: {share_s1:.4f} (target 0.25, diff = {s1_diff*100:.2f}%)")
    print(f"   S2 share: {share_s2:.4f} (target 0.25, diff = {s2_diff*100:.2f}%)")
    print(f"   S3 share: {share_s3:.4f} (target 0.50, diff = {s3_diff*100:.2f}%)")
    print(f"   Scenario shares check: {'PASS' if shares_pass else 'FAIL'} (all within 5 points)")

    # k spread
    k_counts = pd.Series(all_k_s1_s3).value_counts().to_dict()
    has_all_k = set(k_counts.keys()) == {2, 3, 5}
    print(f"\n3. Sybil k spread over {{2, 3, 5}}: {k_counts}")
    print(f"   k spread check: {'PASS' if has_all_k else 'FAIL'}")

    # Ground truth labels
    print(f"\n4. Ground truth label check: {'PASS' if label_mismatches == 0 else 'FAIL'} (mismatches = {label_mismatches})")

    # Opaque pseudonyms
    print(f"\n5. Opaque pseudonym format check: {'PASS' if len(invalid_ids) == 0 else 'FAIL'} (invalid count = {len(invalid_ids)})")

    overall_pass = all_counts_pass and shares_pass and has_all_k and (label_mismatches == 0) and (len(invalid_ids) == 0)
    return {
        "overall_pass": overall_pass,
        "seed_table": df_res,
        "shares": {"S1": share_s1, "S2": share_s2, "S3": share_s3},
        "k_counts": k_counts,
    }


if __name__ == "__main__":
    res = verify_10_seed_assignments()
    if not res["overall_pass"]:
        sys.exit(1)

