"""Generate per-bin table of forwarding rate vs link quality for Clean Mix-0 and Mix-1.

Outputs results/step08_fr_vs_lq.csv.
"""

from pathlib import Path
import pandas as pd
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent

def main():
    bins = [0.0, 0.5, 0.7, 0.85, 0.95, 1.0001]
    labels = ['0.0-0.5', '0.5-0.7', '0.7-0.85', '0.85-0.95', '0.95-1.0']

    rows = []

    # 1. Clean Mix-0 (all honest nodes)
    clean_hops = PROJECT_ROOT / "logs" / "s01_n150_r00_m0_aS0_p000" / "hops.csv"
    if clean_hops.exists():
        df0 = pd.read_csv(clean_hops)
        df0 = df0[df0["is_dest"] == 0]
        df0["bin"] = pd.cut(df0["lq"], bins=bins, labels=labels, right=False)
        for b, g in df0.groupby("bin", observed=False):
            n = len(g)
            mlq = float(g["lq"].mean()) if n > 0 else 0.0
            mlq2 = float((g["lq"]**2).mean()) if n > 0 else 0.0
            fr = float(g["forwarded"].mean()) if n > 0 else 0.0
            ratio = fr / mlq2 if mlq2 > 0 else 0.0
            rows.append({
                "run": "clean_Mix-0",
                "subset": "all_honest",
                "bin": str(b),
                "n": n,
                "mean_lq": round(mlq, 4),
                "mean_lq_sq": round(mlq2, 4),
                "fr": round(fr, 4),
                "fr_over_lq_sq": round(ratio, 4),
            })

    # 2. Mix-1: All hops
    m1_hops = PROJECT_ROOT / "logs" / "s01_n150_r20_m1_aMIX_pMIX" / "hops.csv"
    m1_att = PROJECT_ROOT / "logs" / "s01_n150_r20_m1_aMIX_pMIX" / "attackers.csv"
    if m1_hops.exists():
        df1 = pd.read_csv(m1_hops)
        df1 = df1[df1["is_dest"] == 0]
        df1["bin"] = pd.cut(df1["lq"], bins=bins, labels=labels, right=False)
        for b, g in df1.groupby("bin", observed=False):
            n = len(g)
            mlq = float(g["lq"].mean()) if n > 0 else 0.0
            mlq2 = float((g["lq"]**2).mean()) if n > 0 else 0.0
            fr = float(g["forwarded"].mean()) if n > 0 else 0.0
            ratio = fr / mlq2 if mlq2 > 0 else 0.0
            rows.append({
                "run": "Mix-1",
                "subset": "all_hops",
                "bin": str(b),
                "n": n,
                "mean_lq": round(mlq, 4),
                "mean_lq_sq": round(mlq2, 4),
                "fr": round(fr, 4),
                "fr_over_lq_sq": round(ratio, 4),
            })

        # 3. Mix-1: Honest next hops only
        if m1_att.exists():
            df_att = pd.read_csv(m1_att)
            honest_ids = set()
            for _, r in df_att[df_att["y_mal"] == 0].iterrows():
                for iid in str(r["identity_ids"]).split(";"):
                    if iid.strip():
                        honest_ids.add(iid.strip())
            df1_h = df1[df1["next_hop_identity"].isin(honest_ids)]
            for b, g in df1_h.groupby("bin", observed=False):
                n = len(g)
                mlq = float(g["lq"].mean()) if n > 0 else 0.0
                mlq2 = float((g["lq"]**2).mean()) if n > 0 else 0.0
                fr = float(g["forwarded"].mean()) if n > 0 else 0.0
                ratio = fr / mlq2 if mlq2 > 0 else 0.0
                rows.append({
                    "run": "Mix-1",
                    "subset": "honest_only",
                    "bin": str(b),
                    "n": n,
                    "mean_lq": round(mlq, 4),
                    "mean_lq_sq": round(mlq2, 4),
                    "fr": round(fr, 4),
                    "fr_over_lq_sq": round(ratio, 4),
                })

    out_df = pd.DataFrame(rows)
    out_path = PROJECT_ROOT / "results" / "step08_fr_vs_lq.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(out_path, index=False)
    print(f"Saved {out_path} with {len(out_df)} rows:\n")
    print(out_df.to_string(index=False))

if __name__ == "__main__":
    main()

