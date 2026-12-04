"""Step 15: statistics, tables and figures for the paper, generated from the stored results by one command.
Written by Claude, 2026-12-01 (Guide Step 15; D15.1).

    python scripts/step15_paper_artifacts.py [--boot 1000]

Inputs: results/step14_* and Part B results, the campaign datasets (data/, data/e4/eval) and logs (for Figure 3).
Outputs: paper_artifacts/tables/*.csv + *.tex (editable), paper_artifacts/figures/*.png (300 dpi) + *.pdf (vector),
paper_artifacts/numbers.json (every number quoted in the text), paper_artifacts/MANIFEST.md.
Statistics (Guide E45): mean over seeds, standard deviation, 95 % t-interval; paired Wilcoxon signed-rank with Holm
within each family and the median difference as effect size; AUC intervals by bootstrap over test identities grouped
by physical vehicle (--boot resamples, 1000 for the paper). Figures have no titles; a legend for more than one series;
categorical colours in a fixed order with distinct markers/hatches as secondary encoding (print and colour-blind safe).
Table 1 (comparison with related work) is written with the paper text (it needs the verified literature), not here.
"""
from __future__ import annotations
import argparse, json, re, sys
from pathlib import Path

ap = argparse.ArgumentParser(); ap.add_argument("--boot", type=int, default=1000)
ap.add_argument("--only", default="", help="comma-separated step names (testing)"); A = ap.parse_args()
import numpy as np
import pandas as pd
from scipy import stats
from scipy.stats import wilcoxon
from sklearn.metrics import roc_auc_score, average_precision_score
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
RES, DATA, LOGS = ROOT / "results", ROOT / "data", ROOT / "logs"
PA = ROOT / "paper_artifacts"; TAB = PA / "tables"; FIG = PA / "figures"
for d in (PA, TAB, FIG):
    d.mkdir(parents=True, exist_ok=True)
NUM = {}            # numbers quoted in the text
MANIFEST = []
RNG = np.random.default_rng(42)

# ------------------------------------------------------------------ style (reference categorical palette, light, fixed order)
C = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
MK = ["o", "s", "^", "D", "v", "P", "X", "*"]
HT = ["", "//", "\\\\", "xx", "..", "--", "++", "oo"]
plt.rcParams.update({"font.size": 10, "axes.labelsize": 10.5, "legend.fontsize": 9, "xtick.labelsize": 9.5, "ytick.labelsize": 9.5,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": "#e3e3e3",
                     "grid.linewidth": 0.6, "axes.axisbelow": True, "lines.linewidth": 2, "lines.markersize": 6,
                     "savefig.dpi": 300, "pdf.fonttype": 42, "font.family": "DejaVu Sans"})


def ci(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]; n = len(x)
    if n == 0:
        return np.nan, np.nan, np.nan, np.nan, 0
    m = x.mean(); s = x.std(ddof=1) if n > 1 else np.nan
    h = stats.t.ppf(0.975, n - 1) * s / np.sqrt(n) if n > 1 else np.nan
    return m, s, m - h, m + h, n


def fmt(m, lo=None, hi=None, d=3, pct=False, clip_zero=True):
    if not np.isfinite(m):
        return "n/a"
    k = 100 if pct else 1; f = f"{{:.{d - 2 if pct else d}f}}"
    eps = 0.5 * 10 ** (-(d - 2 if pct else d))
    mv = 0.0 if abs(m * k) < eps else m * k
    s = f.format(mv)
    if lo is not None and np.isfinite(lo):
        lv = (max(lo, 0.0) if clip_zero else lo) * k
        hv = hi * k
        if abs(lv) < eps:
            lv = 0.0
        if abs(hv) < eps:
            hv = 0.0
        s += f" [{f.format(lv)}, {f.format(hv)}]"
    return s


def holm(p):
    p = np.asarray(p, float); out = np.full_like(p, np.nan); ok = np.where(np.isfinite(p))[0]
    order = ok[np.argsort(p[ok])]; k = len(order); run = 0.0
    for i, j in enumerate(order):
        run = max(run, min(1.0, (k - i) * p[j])); out[j] = run
    return out


def paired(a, b):
    d = (np.asarray(a, float) - np.asarray(b, float)); d = d[np.isfinite(d)]
    p = wilcoxon(d).pvalue if len(d) >= 5 and (d != 0).any() else np.nan
    return float(np.median(d)) if len(d) else np.nan, int((d > 0).sum()), int((d < 0).sum()), len(d), p


# Symbols written as LaTeX math in the .tex tables (the CSV keeps plain text) (D16.3)
SYM = [(r"\bsigma_fleet\b", r"$\sigma_{\mathrm{fleet}}$"), (r"\bsigma_L\b", r"$\sigma_L$"), (r"\bm_cal\b", r"$m_{\mathrm{cal}}$"),
       (r"\bw_risk\b", r"$w_{\mathrm{risk}}$"), (r"\bw\*", r"$w^*$"), (r"\bt_ref\b", r"$t_{\mathrm{ref}}$"), (r"\br_ref\b", r"$r_{\mathrm{ref}}$"),
       (r"\blambda_hist\b", r"$\lambda_{\mathrm{hist}}$"), (r"\btau\b", r"$\tau$"), (r"\btau_fw\b", r"$\tau_{fw}$"), (r"\bW_f\b", r"$W_f$"),
       (r"\bn_0\b", r"$n_0$"), (r"\bP_B\b", r"$P_B$"), (r"\bP_S\b", r"$P_S$"), (r"\brho\b", r"$\rho$"), (r"(?<=\d) x (?=\d)", r"$\times$"),
       (r"(?<=\d)-(?=\d)", "--"), (r">=", r"$\geq$")]
CAPCLEAN = [(r" ?\(D1\d\.\d+\)", ""), (r"Part B protocol D14\.3", "same protocol"), (r" ?\(Defect [A-Z]\d+\)", ""),
            (r" ?\(Equation E\d+\)", ""), (r",? ?Defect [A-Z]\d+", ""), (r" ?\(E\d+\)", "")]


def tex(x, math=True):
    import re
    t = str(x)
    for a, b in CAPCLEAN:
        t = re.sub(a, b, t)
    keep = []
    if math:
        for a, b in SYM:
            t = re.sub(a, lambda m, b=b: (keep.append(b), f"\x00{len(keep) - 1}\x00")[1], t)
    t = (t.replace("\\", "\\textbackslash{}").replace("&", "\\&").replace("%", "\\%").replace("_", "\\_")
         .replace("#", "\\#").replace("$", "\\$").replace("{", "\\{").replace("}", "\\}"))
    return re.sub("\x00(\\d+)\x00", lambda m: keep[int(m.group(1))], t)


def save_table(df, name, caption, number=None, code_cols=()):
    df.to_csv(TAB / f"{name}.csv", index=False)
    wide = name in ("table10b_baselines_wilcoxon", "table11b_E7_wilcoxon")
    env = "sidewaystable" if wide else "table"
    def wrap_hdr(h):
        if len(df.columns) < 8 or len(h) <= 10 or " " not in h:
            return tex(h)
        mid = len(h) // 2
        splits = [i for i, ch in enumerate(h) if ch == " "]
        idx = min(splits, key=lambda i: abs(i - mid))
        return f"\\makecell[l]{{{tex(h[:idx])}\\\\[-1pt]{tex(h[idx + 1:])}}}"
    def fmt_cell(c, v):
        if c in code_cols:
            return f"\\texttt{{{tex(v, False)}}}"
        s = tex(v)
        if len(df.columns) >= 9 and not wide:
            m = re.match(r"^([-+]?\d+\.\d+)\s+(\[[^\]]+\])$", s)
            if m:
                return f"\\makecell[l]{{{m.group(1)}\\\\[-1.5pt]{{\\tiny {m.group(2)}}}}}"
            m2 = re.match(r"^([-+]?\d+\.\d+,\s*p=[\d.]+)$", s)
            if m2 and "," in s:
                a, b = [x.strip() for x in s.split(",", 1)]
                return f"\\makecell[l]{{{a}\\\\[-1.5pt]{{\\tiny {b}}}}}"
        return s
    with open(TAB / f"{name}.tex", "w", encoding="utf-8") as f:     # plain LaTeX (booktabs), no jinja2 dependency
        compact_seed = (name == "table15_seedboot")
        many_cols = len(df.columns) >= 8 and not wide
        pos = "" if wide else "[H]"
        f.write(f"\\begin{{{env}}}{pos}\n\\centering\n\\caption{{" + tex(caption) + "}\n\\label{tab:" + name + "}\n")
        longest = {c: max([len(str(c))] + [len(str(v)) for v in df[c]]) for c in df.columns}
        if compact_seed:
            spec = "l" * len(df.columns)
            style = "\\scriptsize\n\\setlength{\\tabcolsep}{4pt}\n\\renewcommand{\\arraystretch}{0.88}\n"
        elif many_cols:
            spec = "l" * len(df.columns)
            style = "\\scriptsize\n\\setlength{\\tabcolsep}{3pt}\n\\renewcommand{\\arraystretch}{1.02}\n"
        else:
            nlong = sum(longest[c] > 45 for c in df.columns)
            long_total = 0.36 if len(df.columns) >= 5 else 0.50
            spec = "".join(f"p{{{long_total / max(nlong, 1):.2f}\\linewidth}}" if longest[c] > 45 else "l" for c in df.columns)
            style = "\\footnotesize\n\\renewcommand{\\arraystretch}{0.92}\n" if len(df) >= 20 else "\\footnotesize\n"
        f.write(style + "\\begin{adjustbox}{max width=\\linewidth}\n\\begin{tabular}{" + spec + "}\n\\toprule\n" + " & ".join(wrap_hdr(c) for c in df.columns) + " \\\\\n\\midrule\n")
        for row in df.itertuples(index=False):
            f.write(" & ".join(fmt_cell(c, v) for c, v in zip(df.columns, row)) + " \\\\\n")
        f.write(f"\\bottomrule\n\\end{{tabular}}\n\\end{{adjustbox}}\n\\end{{{env}}}\n")
    MANIFEST.append(("Table", number, name, caption))


def save_fig(fig, name, caption, number=None):
    fig.savefig(FIG / f"{name}.png", dpi=300, bbox_inches="tight"); fig.savefig(FIG / f"{name}.pdf", bbox_inches="tight", metadata={"CreationDate": None})  # deterministic PDF (D16.2)
    plt.close(fig); MANIFEST.append(("Figure", number, name, caption))


def panels(axs, titles):
    """Panel letters (a), (b), ... with a short title above each subplot (D16.3)."""
    for i, (ax, t) in enumerate(zip(axs, titles)):
        ax.set_title(f"({chr(97 + i)}) {t}", fontsize=10, loc="left")


def boot_auc(y, s, groups, n, fn=roc_auc_score, key="auc"):
    """Bootstrap interval of an AUC, resampling groups (physical vehicles) with replacement. The generator is seeded
    from `key`, so every interval is identical whatever subset or order of steps is run (D16.1)."""
    import zlib
    RNG = np.random.default_rng(zlib.crc32(key.encode()))
    y, s, groups = np.asarray(y), np.asarray(s), np.asarray(groups)
    ug, inv = np.unique(groups, return_inverse=True)
    idx_by_g = np.split(np.argsort(inv, kind="stable"), np.cumsum(np.bincount(inv))[:-1])
    vals = []
    for _ in range(n):
        pick = RNG.integers(0, len(ug), len(ug))
        ii = np.concatenate([idx_by_g[g] for g in pick])
        if 0 < y[ii].sum() < len(ii):
            vals.append(fn(y[ii], s[ii]))
    return float(fn(y, s)), float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def log(m):
    print(m, flush=True)


# ================================================================== Table 2: simulation parameters
def table_parameters():
    import yaml
    cfg = yaml.safe_load(open(ROOT / "config.yaml"))
    cc = json.load(open(DATA / "calibration_constants.json"))
    s, a, dv, v, ca, l1, bh = (cfg[k] for k in ("simulation", "attackers", "devices", "vdf", "calibration", "layer1", "black_hole"))
    rows = [("Road network", f"{s['grid_number']} x {s['grid_number']} grid, {s['grid_length']:.0f} m blocks, speed limit {s['speed_limit']} m/s (SUMO 1.20.0)"),
            ("Simulators", "OMNeT++ 6.0.3, Veins 5.3.1, IEEE 802.11p"),
            ("Vehicles N", ", ".join(str(x) for x in s["n_values"]) + f" (default {s['n_default']})"),
            ("Simulated time / warm-up", f"{s['sim_time']:.0f} s / {s['warmup_time']:.0f} s"),
            ("Beacon interval", f"{s['beacon_interval']:.0f} s (+ up to {1000 * s['beacon_jitter_max']:.0f} ms jitter)"),
            ("Radio range / bit rate / Tx power", f"{s['radio_range']:.0f} m / {float(s['bitrate_bps']) / 1e6:.0f} Mbit/s / {s['tx_power_mw']:.0f} mW"),
            ("RSUs (fog)", f"{s['rsu_count']}, fog link delay {1000 * s['fog_link_delay']:.0f} ms"),
            ("Attacker ratio rho", ", ".join(str(x) for x in a["rho_values"]) + f" (default {a['rho_default']})"),
            ("Scenario shares (mixed)", ", ".join(f"{k} {v_}" for k, v_ in a["scenario_shares"].items())),
            ("Drop probability p", ", ".join(str(x) for x in a["p_values"])),
            ("Device classes (speed s, cores c)", "; ".join(f"{k}: s={x['s']}, c={x['c']}" for k, x in dv["classes"].items())),
            ("Fleet mixes (H/M/L %)", "; ".join(f"{k}: {x['H']}/{x['M']}/{x['L']}" for k, x in dv["mixes"].items())),
            ("Device noise sigma_L", f"{dv['sigma_L']} (E: " + ", ".join(str(x) for x in dv["sigma_L_values"]) + ")"),
            ("VDF difficulty T", f"base {v['T_min']} to {v['T_max']} (dithered {int(0.5*v['T_min'])} to {int(1.5*v['T_max'])}), broadcast every {v['broadcast_period']:.0f} s, timeout {v['timeout']:.0f} s"),
            ("Calibration", f"m_cal = {ca['m_cal']} puzzles (F: " + ", ".join(str(x) for x in ca["m_cal_values"]) + f"), recalibration every {ca['recalibration_period']:.0f} s"),
            ("Fleet constants (clean run)", f"t_ref = {cc['t_ref']:.4g} s, r_ref = {cc['r_ref']:.4g} s, sigma_fleet = {cc['sigma_fleet']:.4f}"),
            ("Layer 1", f"window W = {l1['window_W']}, lambda_hist = {l1['lambda_hist']}, softmax tau = {l1['weight_tau']}"),
            ("Data traffic", f"{bh['packet_size_bytes']} B every {bh['packet_interval']:.0f} s, hop cap {bh['hop_cap']}"),
            ("Forwarding monitor", f"W_f = {bh['forwarding_window_W_f']:.0f} s, n_0 = {bh['n_0']}, overhearing timeout {bh['tau_fw']} s"),
            ("Seeds", "1-7 training/validation, 8-10 test; 11-15 campaigns C-G; 16-22 extra test seeds (E4)")]
    save_table(pd.DataFrame(rows, columns=["Parameter", "Value"]), "table2_parameters", "Simulation and system parameters.", 2)


# ================================================================== Table 3: the 29 inputs
def table_inputs():
    d = pd.read_csv(ROOT / "docs" / "data_dictionary.csv")
    d = d[d.role == "model_input"].reset_index(drop=True)
    d["meaning"] = (d["meaning"].str.replace(" (D_n of E3)", "", regex=False)
                    .str.replace(" (S_n of E3)", "", regex=False))
    d.insert(0, "No.", range(1, len(d) + 1))
    save_table(d[["No.", "name", "group", "meaning"]].rename(columns={"name": "Input", "group": "Group", "meaning": "Meaning"}),
               "table3_inputs", "The 29 inputs of the CNN-LSTM detector (13 raw, 10 Layer-1, 6 new).", 3, code_cols=("Input",))


# ================================================================== Figure 3: why a fixed expected time fails
def figure_fixed_te():
    rid = "s01_n150_r20_m2_aS1_p000"
    ev = pd.read_csv(LOGS / rid / "vdf_events.csv"); at = pd.read_csv(LOGS / rid / "attackers.csv")
    hon = set(at.loc[at.scenario == "S0", "phys_id"].astype(str))
    ev = ev[(ev.valid == 1) & ev.phys_id.astype(str).isin(hon) & (ev.kappa <= 1.0)]
    cc = json.load(open(DATA / "calibration_constants.json"))
    fig, ax = plt.subplots(figsize=(6.2, 3.8))
    for i, (cls, lab) in enumerate((("H", "class H (fast)"), ("M", "class M"), ("L", "class L (slow)"))):
        e = ev[ev.device_class == cls].sample(min(1500, (ev.device_class == cls).sum()), random_state=1)
        ax.scatter(e["T"] / 1000, e["Ta"], s=9, alpha=0.45, color=C[i], marker=MK[i], label=lab, linewidths=0)
    T = np.linspace(ev["T"].min(), ev["T"].max(), 50)
    te = cc["t_ref"] * T + cc["r_ref"]
    ax.plot(T / 1000, te, color="#191919", lw=2, label="fixed expected time (FIX)")
    ax.fill_between(T / 1000, te, te * (1 + 2 * cc["sigma_fleet"]), color="#191919", alpha=0.12, lw=0, label=r"FIX tolerance ($+2\sigma_{\mathrm{fleet}}$)")
    ax.set_xlabel(r"puzzle difficulty $T$ (thousand squarings)"); ax.set_ylabel(r"answer time $T_a$ (s)")
    ax.legend(frameon=False, loc="upper left")
    NUM["fig3_ratio_L_over_FIX_median"] = float((ev[ev.device_class == "L"].Ta / (cc["t_ref"] * ev[ev.device_class == "L"]["T"] + cc["r_ref"])).median())
    save_fig(fig, "figure3_fixed_te", "Answer times of honest vehicles in a Mix-2 fleet (campaign B, seed 1) against puzzle difficulty. "
             "A single fixed expected time fits only the fastest class; slower honest devices exceed it.", 3)


# ================================================================== E1: Table 4 + Figure 4
def e1():
    sc = pd.read_csv(RES / "step14_E1" / "E1_score_per_run.csv")
    pl = RES / "step14_E1" / "E1_pipeline_per_run.csv"
    pl = pd.read_csv(pl) if pl.is_file() else None
    camp = pd.read_csv(RES / "campaign_AB_summary.csv"); camp = camp[camp.campaign == "B"]
    # bootstrap ROC-AUC on pooled identities per mix and method (groups = physical vehicles)
    boot = {}
    for mix, g in camp.groupby("mix"):
        frames = []
        for rid in g.run_id:
            d = pd.read_parquet(DATA / f"{rid}.parquet", columns=["identity_id", "phys_id", "y_sybil"] + [f"vdf_score_{m}" for m in ("FIX", "CLS", "CAL", "ORC")])
            x = d.groupby(["identity_id", "phys_id", "y_sybil"], as_index=False).mean(numeric_only=True); x["grp"] = rid + "|" + x.phys_id.astype(str)
            frames.append(x)
        x = pd.concat(frames)
        for m in ("FIX", "CLS", "CAL", "ORC"):
            boot[(mix, m)] = boot_auc(x.y_sybil.values, x[f"vdf_score_{m}"].values, x.grp.values, A.boot, key=f"E1|{mix}|{m}")
    rows = []
    for (mix, m), g in sc.groupby(["mix", "method"], sort=False):
        r = dict(Fleet=mix, Method=m)
        a, lo, hi = boot[(mix, m)]; r["ROC-AUC [95% bootstrap]"] = fmt(a, lo, hi)
        for k, lab in (("tpr_at_fpr5", "TPR at 5% FPR"), ("fpr_at_05", "FPR (score >= 0.5)"), ("fpr_L", "FPR class L"), ("fairness_gap", "Fairness gap")):
            mu, s, l, h, n = ci(g[k]); r[lab] = fmt(mu, l, h, 3) if np.isfinite(mu) else "n/a"
        if pl is not None and m in ("FIX", "CAL"):
            q = pl[(pl.mix == mix) & (pl.method == m)]
            mu, s, l, h, n = ci(q.f1_sybil); r["Pipeline F1 (Sybil)"] = fmt(mu, l, h)
            mu, s, l, h, n = ci(q.fpr); r["Pipeline FPR"] = fmt(mu, l, h)
        else:
            r["Pipeline F1 (Sybil)"] = r["Pipeline FPR"] = "-"
        rows.append(r)
    save_table(pd.DataFrame(rows), "table4_E1", "E1, hardware normalisation (campaign B: N 150, S1, rho 0.20, 10 seeds per fleet). "
               "Mean [95% CI over seeds]; ROC-AUC with a bootstrap interval over vehicles. Pipeline = E4 systems V2 (FIX) and V3 (CAL). n/a: Mix-0 has no class-L devices.", 4)
    # significance CAL vs FIX
    t = []
    for mix in sc.mix.unique():
        for k in ("roc_auc", "tpr_at_fpr5", "fpr_L", "fairness_gap"):
            a = sc[(sc.mix == mix) & (sc.method == "CAL")].sort_values("seed")[k].values
            b = sc[(sc.mix == mix) & (sc.method == "FIX")].sort_values("seed")[k].values
            md, pos, neg, n, p = paired(a, b); t.append(dict(Fleet=mix, Metric=k, **{"Median diff (CAL-FIX)": md, "CAL higher": pos, "CAL lower": neg, "n": n, "p": p}))
    T = pd.DataFrame(t); T["p (Holm, per fleet)"] = np.concatenate([holm(g.p.values) for _, g in T.groupby("Fleet", sort=False)])
    save_table(T.round(4), "table4b_E1_wilcoxon", "E1, paired Wilcoxon signed-rank tests CAL vs FIX over 10 seeds.", None)
    for mix in ("Mix-1", "Mix-2"):
        for m in ("FIX", "CAL"):
            NUM[f"E1_{mix}_{m}_fpr_L"] = float(sc[(sc.mix == mix) & (sc.method == m)].fpr_L.mean())
            NUM[f"E1_{mix}_{m}_auc"] = boot[(mix, m)][0]
    # Figure 4: FPR by device class and method, three fleets
    fig, axs = plt.subplots(1, 3, figsize=(10, 3.2), sharey=True)
    for ax, mix in zip(axs, ("Mix-0", "Mix-1", "Mix-2")):
        for j, m in enumerate(("FIX", "CLS", "CAL", "ORC")):
            for i, cls in enumerate("HML"):
                v = sc[(sc.mix == mix) & (sc.method == m)][f"fpr_{cls}"]
                mu, s, l, h, n = ci(v)
                if not np.isfinite(mu):
                    continue
                ax.bar(i + (j - 1.5) * 0.2, mu, 0.18, color=C[j], hatch=HT[j], edgecolor="white", linewidth=0.5, label=m if (i == 0 and mix == "Mix-1") else None)
                if np.isfinite(l):
                    ax.errorbar(i + (j - 1.5) * 0.2, mu, yerr=[[mu - max(l, 0)], [h - mu]], color="#444444", lw=1, capsize=2)
        ax.set_xticks(range(3)); ax.set_xticklabels(["class H", "class M", "class L"])
        if mix == "Mix-0":
            ax.text(1.5, 0.45, "no class-M or class-L\ndevices in Mix-0", ha="center", va="center", fontsize=9, color="#555555")
    axs[0].set_ylabel("false-positive rate on honest identities"); axs[0].set_ylim(0, 1)
    panels(axs, ("Mix-0 (100 % class H)", "Mix-1", "Mix-2"))
    fig.legend(*axs[1].get_legend_handles_labels(), loc="upper center", ncol=4, frameon=False, bbox_to_anchor=(0.5, 1.12))
    save_fig(fig, "figure4_E1_fpr_by_class", "E1: false-positive rate of the VDF score (threshold 0.5) by device class and method "
             "for three fleet mixes (mean and 95% CI over 10 seeds). Mix-0 has only class H devices.", 4)


# ================================================================== E2: Table 5 + Figure 5
DET = ["D1 fixed BH score 0.5", "D2 Layer 1 only (SS)", "D3 CNN-LSTM 23 inputs", "D4 proposed (29 inputs, E34 gate)"]
DLAB = {DET[0]: "D1 fixed BH score", DET[1]: "D2 Layer 1 only", DET[2]: "D3 CNN-LSTM, 23 inputs", DET[3]: "D4 proposed"}


def f1(tp, fp, fn):
    return 2 * tp / (2 * tp + fp + fn) if tp else 0.0


def e2():
    R = pd.read_csv(RES / "step14_E2E3" / "E2_per_run.csv")
    R["id_f1"] = [f1(a, b, c) for a, b, c in zip(R.i_tp, R.i_fp, R.i_fn)]
    R["id_tpr"] = R.i_tp / (R.i_tp + R.i_fn); R["id_fpr"] = R.i_fp / (R.i_fp + R.i_tn)
    # per seed: pooled counts over all settings of the seed (5 seeds)
    rows = []
    for det in DET:
        g = R[R.detector == det]
        per_seed = g.groupby("seed")[["i_tp", "i_fp", "i_fn", "i_tn", "w_tp", "w_fp", "w_fn", "w_tn"]].sum()
        fs = [f1(r.i_tp, r.i_fp, r.i_fn) for r in per_seed.itertuples()]
        tp = [r.i_tp / (r.i_tp + r.i_fn) for r in per_seed.itertuples()]; fp = [r.i_fp / (r.i_fp + r.i_tn) for r in per_seed.itertuples()]
        pr = g.groupby("seed").w_pr_auc.mean()
        row = dict(Detector=DLAB[det])
        for lab, v in (("Identity F1", fs), ("Identity TPR", tp), ("Identity FPR", fp), ("Window PR-AUC", pr.values)):
            mu, s, l, h, n = ci(v); row[lab] = fmt(mu, l, h)
        for p in (0.3, 0.5, 0.7, 1.0):
            q = g[(g.scenario == "S2") & (g.p == p)]
            row[f"S2 F1, p={p}"] = fmt(*ci(q.groupby("seed").apply(lambda x: f1(x.i_tp.sum(), x.i_fp.sum(), x.i_fn.sum())))[0:1])
        row["Median delay (s)"] = f"{g.delay_median_s.median():.1f}"
        rows.append(row); NUM[f"E2_{DLAB[det]}_F1"] = float(np.mean(fs))
    save_table(pd.DataFrame(rows), "table5_E2", "E2, black-hole detection (campaign C: N 150, S2 and S3, rho 0.05-0.30, p 0.3-1.0, seeds 11-15). "
               "Identity metrics pooled per seed, mean [95% CI over 5 seeds]; S2 = black holes without Sybil identities.", 5)
    t = []
    ps = R[R.detector == DET[3]].set_index("run_id").id_f1
    for det in DET[:3]:
        md, pos, neg, n, p = paired(ps.values, R[R.detector == det].set_index("run_id").id_f1.reindex(ps.index).values)
        t.append(dict(Comparison=f"D4 vs {DLAB[det]}", **{"Median diff (per run)": md, "D4 higher": pos, "D4 lower": neg, "n runs": n, "p": p}))
    T = pd.DataFrame(t); T["p (Holm)"] = holm(T.p.values); save_table(T.round(4), "table5b_E2_wilcoxon", "E2, paired Wilcoxon tests on per-run identity F1.", None)
    fig, axs = plt.subplots(1, 3, figsize=(10.5, 3.2), sharey=True)
    for ax, (scen, var, xl) in zip(axs, (("S2", "p", r"drop probability $p$"), ("S3", "p", r"drop probability $p$"), (None, "rho", r"attacker ratio $\rho$"))):
        for j, det in enumerate(DET):
            g = R[(R.detector == det) & ((R.scenario == scen) if scen else True)]
            xs = sorted(g[var].unique()); mu, lo, hi = [], [], []
            for x in xs:
                m_, s_, l_, h_, n_ = ci(g[g[var] == x].groupby("seed").apply(lambda q: f1(q.i_tp.sum(), q.i_fp.sum(), q.i_fn.sum())))
                mu.append(m_); lo.append(l_); hi.append(h_)
            ax.plot(xs, mu, marker=MK[j], color=C[j], label=DLAB[det]); ax.fill_between(xs, lo, hi, color=C[j], alpha=0.15, lw=0)
        ax.set_xlabel(xl)
    axs[0].set_ylabel("identity-level F1"); axs[0].set_ylim(0, 1)
    panels(axs, ("S2: black/gray hole", "S3: Sybil-assisted", "S2 and S3, all p"))
    fig.legend(*axs[0].get_legend_handles_labels(), loc="upper center", ncol=4, frameon=False, bbox_to_anchor=(0.5, 1.13))
    save_fig(fig, "figure5_E2", "E2: identity-level F1 of the four black-hole detectors against the drop probability p and the attacker ratio "
             "(mean and 95% CI over 5 seeds).", 5)


# ================================================================== E3: Table 6 + Figure 6
RT = ["R1_Greedy", "R2b_TrustProgressLQ", "R5_Liu2023", "R3_Base_NoBH", "R3_D12_1_Filter", "R4_ProposedDQN"]
RLAB = {"R1_Greedy": "R1 greedy", "R1b_ProgressLQ": "R1b progress-LQ", "R2_TrustGreedy": "R2 trust-greedy", "R2b_TrustProgressLQ": "R2b trust+progress-LQ",
        "R3_Base_NoBH": "R3 DQN (Sybil-only)", "R3_D12_1_Filter": "R3 DQN + blacklist", "R4_ProposedDQN": "R4 proposed DQN", "R5_Liu2023": "R5 Liu et al. 2023"}


def e3():
    J = pd.read_csv(RES / "step14_E2E3" / "E3_journeys.csv", usecols=["router", "run_id", "seed", "N", "scen", "rho", "p", "campaign", "delivered",
                                                                       "passed_blackhole", "intentional_drops", "hops", "delay_s", "outcome"])
    per = J.groupby(["campaign", "router", "run_id", "seed", "N", "scen", "rho", "p"]).agg(
        pdr=("delivered", "mean"), der=("passed_blackhole", "mean"), drops=("intentional_drops", "mean"),
        lost=("outcome", lambda s: (s == "lost_channel").mean())).reset_index()
    d = J[J.delivered == 1].groupby(["campaign", "router", "run_id"]).agg(hops=("hops", "mean"), delay=("delay_s", "mean")).reset_index()
    per = per.merge(d, on=["campaign", "router", "run_id"], how="left")
    C_ = per[per.campaign == "C"]
    seedm = C_.groupby(["router", "seed"])[["pdr", "der", "drops", "lost", "hops", "delay"]].mean().reset_index()
    rows = []
    for r in RLAB:
        g = seedm[seedm.router == r]; row = dict(Router=RLAB[r])
        for k, lab in (("pdr", "PDR"), ("drops", "Black-hole drops / journey"), ("der", "DER"), ("lost", "Channel-loss share"), ("hops", "Hops (delivered)"), ("delay", "Delay (ms)")):
            mu, s, l, h, n = ci(g[k] * (1000 if k == "delay" else 1)); row[lab] = fmt(mu, l, h, 3 if k != "delay" else 2) if k != "delay" else f"{mu:.2f}"
        rows.append(row); NUM[f"E3_{r}_PDR"] = float(g.pdr.mean())
    save_table(pd.DataFrame(rows), "table6_E3", "E3, routing under attack (campaign C grid: S2/S3, rho 0.10-0.30, p 0.5/1.0, 500 journeys per run). "
               "Mean over the grid per seed, mean [95% CI over 5 seeds].", 6)
    t = []
    a = C_[C_.router == "R4_ProposedDQN"].set_index("run_id").pdr
    for r in RLAB:
        if r == "R4_ProposedDQN":
            continue
        md, pos, neg, n, p = paired(a.values, C_[C_.router == r].set_index("run_id").pdr.reindex(a.index).values)
        t.append(dict(Comparison=f"R4 vs {RLAB[r]}", **{"Median PDR diff (per run)": md, "R4 higher": pos, "R4 lower": neg, "n runs": n, "p": p}))
    T = pd.DataFrame(t); T["p (Holm)"] = holm(T.p.values); save_table(T.round(4), "table6b_E3_wilcoxon", "E3, paired Wilcoxon tests on per-run PDR (campaign C).", None)
    fig, axs = plt.subplots(1, 3, figsize=(10.5, 3.2))
    for j, r in enumerate(RT):
        for ax, (var, k, sub) in zip(axs, (("rho", "pdr", (C_.scen == "S3") & (C_.p == 1.0)), ("rho", "drops", (C_.scen == "S3") & (C_.p == 1.0)), ("N", "pdr", None))):
            g = per[(per.campaign == "D") & (per.p == 1.0)] if var == "N" else C_[sub]
            g = g[g.router == r]; xs = sorted(g[var].unique()); mu, lo, hi = [], [], []
            for x in xs:
                m_, s_, l_, h_, n_ = ci(g[g[var] == x][k]); mu.append(m_); lo.append(l_); hi.append(h_)
            ax.plot(xs, mu, marker=MK[j], color=C[j], label=RLAB[r]); ax.fill_between(xs, lo, hi, color=C[j], alpha=0.12, lw=0)
    axs[0].set_xlabel(r"attacker ratio $\rho$ (S3, $p=1$)"); axs[0].set_ylabel("packet delivery ratio")
    axs[1].set_xlabel(r"attacker ratio $\rho$ (S3, $p=1$)"); axs[1].set_ylabel("black-hole drops per journey")
    axs[2].set_xlabel(r"vehicles $N$ (S3, $\rho=0.2$, $p=1$)"); axs[2].set_ylabel("packet delivery ratio")
    panels(axs, ("delivery", "black-hole drops", "delivery vs density"))
    fig.legend(*axs[0].get_legend_handles_labels(), loc="upper center", ncol=3, frameon=False, bbox_to_anchor=(0.5, 1.17))
    fig.tight_layout(); save_fig(fig, "figure6_E3", "E3: delivery ratio and black-hole drops under attack against the attacker ratio, and delivery "
                                 "against density (mean and 95% CI over seeds; 500 identical journeys per run for every router).", 6)


# ================================================================== E4: Table 7 + Figure (ablation)
VLAB = {"V0": "V0 base (FIX, no C2)", "V1": "V1 +C1 (CAL)", "V2": "V2 +C2 (FIX)", "V3": "V3 C1+C2 (proposed)", "V3-noBR": "V3 without burst ratio",
        "V3-noDD": "V3 without delay deviation", "V3-noW": "V3 without confidence weight", "V3-noGate": "V3 without black-hole gate", "V3-noPB": "V3 without P_B in trust"}


def e4():
    D = pd.read_csv(RES / "step14_E4" / "E4_detection_per_run.csv")
    Rt = pd.read_csv(RES / "step14_E4" / "E4_routing_per_run.csv")
    boot = {}
    for v in ("V0", "V1", "V2", "V3"):
        fr = []
        for f in sorted((DATA / "e4" / "eval" / v).glob("*.parquet")):
            d = pd.read_parquet(f, columns=["identity_id", "phys_id", "warmup_flag", "y_sybil", "y_bh", "P_S", "P_B"])
            d = d[d.warmup_flag == 0]; d = d[d.groupby("identity_id").cumcount() >= 6]
            d["grp"] = f.stem + "|" + d.phys_id.astype(str); fr.append(d)
        x = pd.concat(fr)
        boot[(v, "S")] = boot_auc(x.y_sybil.values, x.P_S.values, x.grp.values, A.boot, average_precision_score, key=f"E4|{v}|S")
        boot[(v, "B")] = boot_auc(x.y_bh.values, x.P_B.values, x.grp.values, A.boot, average_precision_score, key=f"E4|{v}|B") if v in ("V2", "V3") else (np.nan,) * 3
    rows = []; ref = D[D.variant == "V3"].set_index("run_id")
    pv = {}
    for v in VLAB:
        g = D[D.variant == v].set_index("run_id"); row = dict(System=VLAB[v])
        for k, lab in (("f1_mal", "F1 (malicious)"), ("f1_sybil", "F1 (Sybil)"), ("bh_tpr", "Black-hole TPR"), ("fpr", "FPR (honest)"), ("fpr_L", "FPR class L")):
            mu, s, l, h, n = ci(g[k]); row[lab] = fmt(mu, l, h)
        if v in ("V0", "V1", "V2", "V3"):
            a, lo, hi = boot[(v, "S")]; row["Window PR-AUC Sybil"] = fmt(a, lo, hi)
            a, lo, hi = boot[(v, "B")]; row["Window PR-AUC BH"] = fmt(a, lo, hi) if np.isfinite(a) else "-"
            rr = Rt[Rt.variant == v]; rr = rr[rr.router_used == ("R3_Base_NoBH" if v in ("V0", "V1") else "R4_ProposedDQN")]
            mu, s, l, h, n = ci(rr.pdr); row["PDR"] = fmt(mu, l, h)
            mu, s, l, h, n = ci(rr.drops); row["BH drops / journey"] = fmt(mu, l, h)
        else:
            row["Window PR-AUC Sybil"] = row["Window PR-AUC BH"] = row["PDR"] = row["BH drops / journey"] = "-"
        if v != "V3":
            md, pos, neg, n, p = paired(g.f1_mal.reindex(ref.index).values, ref.f1_mal.values); pv[v] = (md, pos, neg, p)
        rows.append(row); NUM[f"E4_{v}_F1mal"] = float(g.f1_mal.mean())
    T = pd.DataFrame(rows)
    hp = holm(np.array([pv[v][3] for v in pv])); hmap = dict(zip(pv, hp))
    T["dF1 vs V3 (median), Holm p"] = [("-" if v == "V3" else f"{pv[v][0]:+.3f}, p={hmap[v]:.3f}") for v in VLAB]
    save_table(T, "table7_E4", "E4, ablation (N 150, mixed attackers, rho 0.20, 10 test seeds 8-10 and 16-22). Mean [95% CI over seeds]; "
               "window PR-AUC with a bootstrap interval over vehicles; routing with R3 (V0, V1) or R4 (V2, V3), 500 journeys per seed; "
               "paired Wilcoxon vs V3 with Holm over the 8 comparisons. Window PR-AUC BH is dashed (-) for V0/V1 because they have no P_B head "
               "(their Black-hole TPR reflects S3 Sybil+BH identities caught via P_S).", 7)
    rt = Rt.copy(); rows = []
    for (v, r), g in rt.groupby(["variant", "router_used"], sort=False):
        row = dict(System=VLAB.get(v, v), Router=r)
        for k in ("pdr", "der", "drops"):
            mu, s, l, h, n = ci(g[k]); row[k.upper()] = fmt(mu, l, h)
        rows.append(row)
    save_table(pd.DataFrame(rows), "table7b_E4_routing", "E4, routing of the ablation systems, including R4 retrained with and without the terminal reward.", None)
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.6), gridspec_kw=dict(width_ratios=[1.6, 1]))
    order = list(VLAB)
    for i, v in enumerate(order):
        g = D[D.variant == v]; mu, s, l, h, n = ci(g.f1_mal)
        j = order.index(v) if v in ("V0", "V1", "V2", "V3") else 4
        axs[0].barh(i, mu, color=C[min(j, 7)], hatch=HT[min(j, 7)], edgecolor="white", height=0.7)
        axs[0].errorbar(mu, i, xerr=[[mu - l], [h - mu]], color="#444444", lw=1, capsize=2)
    axs[0].set_yticks(range(len(order))); axs[0].set_yticklabels([VLAB[v] for v in order]); axs[0].invert_yaxis()
    axs[0].set_xlabel("identity-level F1 (malicious)"); axs[0].set_xlim(0.4, 0.9)
    for i, v in enumerate(("V0", "V1", "V2", "V3")):
        rr = Rt[(Rt.variant == v) & (Rt.router_used == ("R3_Base_NoBH" if v in ("V0", "V1") else "R4_ProposedDQN"))]
        mu, s, l, h, n = ci(rr.pdr); axs[1].bar(i, mu, color=C[i], hatch=HT[i], edgecolor="white", width=0.7)
        axs[1].errorbar(i, mu, yerr=[[mu - l], [h - mu]], color="#444444", lw=1, capsize=2)
    axs[1].set_xticks(range(4)); axs[1].set_xticklabels(["V0\n(R3)", "V1\n(R3)", "V2\n(R4)", "V3\n(R4)"]); axs[1].set_ylabel("packet delivery ratio")
    panels(axs, ("detection", "routing (single trained router)"))
    fig.tight_layout(); save_fig(fig, "figure8_E4", "E4 ablation: identity-level F1 of the four systems and the drop-one variants of V3, and the "
                                 "delivery ratio of the four systems (mean and 95% CI over 10 seeds).", 8)


# ================================================================== E5: overhead figure + table
def e5():
    R = pd.read_csv(RES / "step14_E5" / "E5_calibration_per_run.csv"); M = pd.read_csv(RES / "step14_E5" / "E5_fog_memory_N300.csv")
    inf = json.load(open(RES / "step14_E5" / "E5_inference.json"))
    rows = []
    for n, g in R.groupby("N"):
        row = dict(N=n)
        for k, lab, sc in (("msgs_per_vehicle", "Messages / vehicle", 1), ("bytes_per_vehicle", "Bytes / vehicle", 1), ("time_per_vehicle_s", "Session wall time / vehicle (s)", 1),
                           ("frame_share", "Calibration share of frames (%)", 100), ("channel_time_share", "Network channel airtime (%)", 100)):
            mu, s, l, h, n_ = ci(g[k] * sc); row[lab] = f"{mu:.2f} [{l:.2f}, {h:.2f}]"
        rows.append(row)
    save_table(pd.DataFrame(rows), "table9_E5_calibration", "E5, calibration overhead per cumulative vehicle over 600 s (m_cal 6) and network-wide channel airtime share, mean [95% CI over 10 seeds].", 9)
    mem = pd.DataFrame([("Profile table (N 300)", f"{M.profile_table_kib.mean():.0f} KiB ({M.profile_entries.mean():.0f} entries)"),
                        ("Forwarding counters, W_f 30 s (N 300)", f"{M.fw_counters_kib.mean():.0f} KiB (peak {M.fw_records_peak_30s.mean():.0f} records)"),
                        ("CNN-LSTM latency, one window", f"{inf['latency_single_window_ms_median']:.2f} ms (p95 {inf['latency_single_window_ms_p95']:.2f} ms)"),
                        ("CNN-LSTM, peak second at N 300", f"{inf['peak_identities_per_second_N300']} identities in {inf['batch_peak_ms_median']:.1f} ms "
                                                           f"({inf['per_identity_in_batch_us']:.1f} us each), {inf['realtime_margin']:.0f}x real time"),
                        ("CPU", f"{inf['cpu']}, {inf['threads']} threads, TensorFlow {inf['tf']}")], columns=["Item", "Value"])
    save_table(mem, "table9b_E5_fog", "E5, fog memory and detector inference cost.", None)
    NUM.update({"E5_N300_frame_share": float(R[R.N == 300].frame_share.mean()), "E5_N300_channel_time": float(R[R.N == 300].channel_time_share.mean()),
                "E5_latency_ms": inf["latency_single_window_ms_median"], "E5_realtime_margin": inf["realtime_margin"]})
    fig, axs = plt.subplots(1, 2, figsize=(8.5, 3.0))
    for ax, (k, lab, sc) in zip(axs, (("calib_airtime_ms_per_s", "calibration airtime (ms per s)", 1), ("frame_share", "calibration share of MAC frames (%)", 100))):
        mu, lo, hi = [], [], []
        xs = sorted(R.N.unique())
        for n in xs:
            m_, s_, l_, h_, n_ = ci(R[R.N == n][k] * sc); mu.append(m_); lo.append(l_); hi.append(h_)
        ax.plot(xs, mu, marker="o", color=C[0]); ax.fill_between(xs, lo, hi, color=C[0], alpha=0.15, lw=0)
        ax.set_xlabel(r"vehicles $N$"); ax.set_ylabel(lab); ax.set_ylim(bottom=0)
    panels(axs, ("airtime", "share of frames"))
    fig.tight_layout(); save_fig(fig, "figure7_E5", "E5: calibration airtime and share of MAC frames against density (m_cal 6, mean and 95% CI over 10 seeds).", 7)


# ================================================================== E6: Table 8 + figure
def e6():
    R = pd.read_csv(RES / "step14_E6" / "E6_per_run.csv"); B = pd.read_csv(RES / "step14_E6b" / "E6b_per_run_f1.csv")
    Bres = pd.read_csv(RES / "step14_E6b" / "E6b_results.csv")
    key = {("sigma_L", "sig05"): "E_sig05", ("sigma_L", "sig08"): "E_sig08_ref", ("sigma_L", "sig12"): "E_sig12", ("sigma_L", "sig20"): "E_sig20",
           ("m_cal", "mcal02"): "F_mcal02", ("m_cal", "mcal04"): "F_mcal04", ("m_cal", "mcal06"): "E_sig08_ref", ("m_cal", "mcal10"): "F_mcal10",
           ("sandbag", "sig08"): "E_sig08_ref", ("sandbag", "sb15"): "G_sb15", ("sandbag", "sb20"): "G_sb20"}
    rows = []
    for (st, val, suf), g in R.groupby(["setting", "value", "suffix"], sort=False):
        row = {"Campaign": {"sigma_L": "E noise sigma_L", "m_cal": "F calibration length m_cal", "sandbag": "G sandbagging factor"}[st], "Value": val}
        for k, lab in (("honest_valid_share", "Valid profiles"), ("honest_abs_err_median", "Median |speed error|"), ("vdf_auc_FIX", "VDF AUC FIX"),
                       ("vdf_auc_CAL", "VDF AUC CAL"), ("id_tpr", "Sybil TPR"), ("id_fpr", "FPR"), ("id_f1", "F1")):
            mu, s, l, h, n = ci(g[k]); row[lab] = fmt(mu, l, h)
        b = B[B.set == key[(st, suf)] + "_recal"]
        mu, s, l, h, n = ci(b.f1_u); row["F1 with two-sided check"] = fmt(mu, l, h)
        rb = Bres[(Bres.set == key[(st, suf)]) & (Bres.variant == "recalibrated_LOSO")]
        row["FPR with check"] = fmt(float(rb.u_fpr.iloc[0])) if len(rb) else "-"
        rows.append(row)
    save_table(pd.DataFrame(rows), "table8_E6", "E6, robustness of C1 (N 150, S1, rho 0.20, seeds 11-15): device noise, calibration length and "
               "calibration sandbagging; the two-sided VDF check with its threshold re-calibrated on honest vehicles of the other four seeds (leave-one-seed-out). "
               "Mean [95% CI over 5 seeds].", 8)
    fig, axs = plt.subplots(1, 3, figsize=(10.5, 3.2), sharey=True)
    for ax, (st, xl) in zip(axs, (("sigma_L", r"device noise $\sigma_L$"), ("m_cal", r"calibration puzzles $m_{\mathrm{cal}}$"), ("sandbag", r"sandbagging factor $\eta$"))):
        g = R[R.setting == st]; xs = sorted(g.value.unique())
        for j, (lab, getter) in enumerate((("pipeline (trust blacklist only)", lambda x, s=st: R[(R.setting == s) & (R.value == x)].id_f1),
                                           ("with two-sided VDF check", lambda x, s=st: B[B.set == key[(s, R[(R.setting == s) & (R.value == x)].suffix.iloc[0])] + "_recal"].f1_u))):
            mu, lo, hi = [], [], []
            for x in xs:
                m_, s_, l_, h_, n_ = ci(getter(x)); mu.append(m_); lo.append(l_); hi.append(h_)
            ax.plot(xs, mu, marker=MK[j], color=C[j], label=lab); ax.fill_between(xs, lo, hi, color=C[j], alpha=0.15, lw=0)
        ax.set_xlabel(xl)
    axs[0].set_ylabel("identity-level F1 (Sybil)")
    panels(axs, ("device noise", "calibration length", "sandbagging"))
    fig.legend(*axs[0].get_legend_handles_labels(), loc="upper center", ncol=2, frameon=False, bbox_to_anchor=(0.5, 1.13))
    save_fig(fig, "figure9_E6", "E6: Sybil detection F1 against device noise, calibration length and calibration sandbagging, without and "
             "with the two-sided VDF check (mean and 95% CI over 5 seeds).", 9)


# ================================================================== Part B: comparison with baselines
def baselines():
    suf = "_eps150" if (RES / "step14B_sybil_eps150.csv").is_file() else ""
    out = []
    m_map = {"Step 9 BH_score (heuristic)": "Heuristic BH_j score"}
    for t, lab in (("sybil", "Sybil (y_sybil)"), ("blackhole", "Black hole (y_bh)"), ("full", "All malicious (y_mal)")):
        d = pd.read_csv(RES / f"step14B_{t}{suf}.csv")
        for r in d.itertuples():
            out.append({"Target": lab, "Method": m_map.get(r.method, r.method), "Window PR-AUC": f"{r.win_pr_auc:.3f}", "Identity F1": f"{r.id_f1:.3f}",
                        "Identity FPR": f"{r.id_fpr:.3f}", "Seed F1 mean [95% CI]": f"{r.seed_f1_mean:.3f} [{r.seed_f1_ci95_low:.3f}, {r.seed_f1_ci95_high:.3f}]",
                        "Median delay (s)": f"{r.id_delay_median_s:.1f}" if np.isfinite(r.id_delay_median_s) else "-"})
    save_table(pd.DataFrame(out), "table10_baselines", "Comparison with re-implemented baselines on the campaign-A test set (3 independent test seeds, 18 runs; validation-tuned thresholds, trajectory eps grid to 150 m).", 10)
    w = []
    for t in ("sybil", "blackhole", "full"):
        x = pd.read_csv(RES / f"step14B_{t}_wilcoxon{suf}.csv")
        x["method"] = x["method"].replace(m_map)
        x.insert(0, "Target", t); w.append(x)
    save_table(pd.concat(w), "table10b_baselines_wilcoxon", "Baselines, exploratory per-run Wilcoxon summary (18 runs across 3 test seeds; see text for seed-level framing).", None)


# ================================================================== Figures 1 and 2: schematics
def box(ax, x, y, w, h, text, fc, fs=8.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.04", fc=fc, ec="#555555", lw=1))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs)


def arrow(ax, x1, y1, x2, y2, col="#444444", ls="-"):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color=col, lw=1.2, linestyle=ls))


def schematics():
    # Figure 0: end-to-end system architecture (placed in Section 1)
    fig, ax = plt.subplots(figsize=(10.5, 4.35)); ax.set_xlim(-0.05, 10.55); ax.set_ylim(-0.2, 4.30); ax.axis("off")
    L, M, R_, CA_C, ATT_C = "#dbe9fa", "#fde3d4", "#d5f3ec", "#ede7f6", "#fbe4e4"
    # Zone backgrounds
    ax.add_patch(FancyBboxPatch((0.05, -0.08), 2.30, 4.18, boxstyle="round,pad=0.02,rounding_size=0.08", fc="#fafafa", ec="#aaaaaa", lw=1, ls="--"))
    ax.text(1.20, 3.84, "Vehicular Network\n(SUMO / Veins / 802.11p)", ha="center", va="center", fontsize=8.2, weight="bold", color="#444444")
    ax.add_patch(FancyBboxPatch((3.00, 2.82), 4.40, 1.28, boxstyle="round,pad=0.02,rounding_size=0.08", fc="#f8f6fc", ec="#8e7cc3", lw=1, ls="--"))
    ax.text(5.20, 3.92, "Trusted Certificate Authority (CA)", ha="center", va="center", fontsize=8.2, weight="bold", color="#5b4b8a")
    ax.add_patch(FancyBboxPatch((2.75, -0.08), 4.85, 2.68, boxstyle="round,pad=0.02,rounding_size=0.08", fc="#fafcff", ec="#5c8ab8", lw=1, ls="--"))
    ax.text(5.18, 2.42, "RSU + Fog Security Engine (no Cert-to-Pseudonym map)", ha="center", va="center", fontsize=8.0, weight="bold", color="#2f5c8f")
    ax.add_patch(FancyBboxPatch((7.95, -0.08), 2.50, 4.18, boxstyle="round,pad=0.02,rounding_size=0.08", fc="#f7fbf9", ec="#4f9d8c", lw=1, ls="--"))
    ax.text(9.20, 3.90, "Enforcement & Routing", ha="center", va="center", fontsize=8.2, weight="bold", color="#2b6b5e")

    # Zone boxes
    box(ax, 0.18, 2.05, 2.04, 1.35, "Honest OBUs\n(Classes H, M, L)\n1 Hz beacons, VDF proofs,\npacket relaying", "#eef4fc", fs=7.8)
    box(ax, 0.18, 0.22, 2.04, 1.42, "Insider Attackers\nS1: Sybil  |  S2: BH/GH\nS3: Sybil-BH\nCalibration sandbagging", ATT_C, fs=7.8)
    box(ax, 3.16, 2.90, 4.08, 0.84, "Long-term Certs & Short-lived Pseudonyms\nHolds Cert $\\leftrightarrow$ Pseudonym mapping\nsolely for revocation ($D_{\\mathrm{rev}}$)", CA_C, fs=7.6)
    box(ax, 2.90, 1.18, 2.12, 1.04, "C1: VDF Calibration\nOLS fit $\\to$ blind-signed\ncoarse token $(\\tilde a_v, r_{\\mathrm{ref}}, \\tilde\\sigma)$\n+ two-sided $q_i < q_{\\mathrm{low}}$", L, fs=7.6)
    box(ax, 2.90, 0.06, 2.12, 0.98, "C2: Forwarding Monitor\nOverheard relays $\\to$\n$FR_{\\exp}(LQ)$ normalisation\n$\\to \\mathrm{BH}_j$ + Layer-1 gate", M, fs=7.6)
    box(ax, 5.32, 0.48, 2.12, 1.38, "Joint Detector & Trust\n$7\\times 29$ window $\\to$\nCNN-LSTM (or GBDT)\n$\\to P_S, P_B \\to \\mathrm{Trust}_i$", R_, fs=7.6)
    box(ax, 8.10, 2.25, 2.20, 1.14, "Blacklist & Revocation\n$\\mathrm{Trust}_i < 0.255$ or $q_i < q_{\\mathrm{low}}$\nCA revokes all pseudonyms\nof physical attacker", "#f4ecd6", fs=7.6)
    box(ax, 8.10, 0.42, 2.20, 1.24, "Risk-Aware DQN Router\nTrace-driven next-hop\nselection using $\\mathrm{Trust}_n$,\n$FR_n^{(60)}$, $\\mathrm{BH}_n$, $DD_n$", R_, fs=7.6)

    # Arrows
    arrow(ax, 3.16, 3.30, 2.22, 2.95, col="#5b4b8a", ls="--")
    ax.text(2.68, 3.32, "certs &\npseudonyms", ha="center", va="bottom", fontsize=6.6, color="#5b4b8a",
            bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.85))
    arrow(ax, 2.22, 2.38, 2.90, 1.88)
    arrow(ax, 2.22, 1.15, 2.90, 1.52)
    arrow(ax, 2.22, 0.65, 2.90, 0.50)
    arrow(ax, 5.02, 1.70, 5.32, 1.36)
    arrow(ax, 5.02, 0.55, 5.32, 0.94)
    arrow(ax, 7.44, 1.50, 8.10, 2.70)
    arrow(ax, 8.10, 3.05, 7.24, 3.32, col="#b34d00", ls="--")
    ax.text(7.68, 3.35, "revoke\nreport", ha="center", va="bottom", fontsize=6.6, color="#b34d00",
            bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.85))
    arrow(ax, 7.44, 1.00, 8.10, 1.02)
    arrow(ax, 9.20, 2.25, 9.20, 1.66)
    save_fig(fig, "figure0_architecture", "End-to-end system architecture and workflow: vehicles interact over 802.11p; the CA manages certificates and revocation "
             "only; the RSU/fog engine executes C1 VDF calibration with coarse profile tokens, C2 link-quality-normalised forwarding monitoring, and dual-head detection.", 0)

    # Figure 1: processing pipeline at the fog node (D16.3: no internal step codes, symbols as in the text)
    fig, ax = plt.subplots(figsize=(10, 3.7)); ax.set_xlim(0, 10); ax.set_ylim(-0.25, 3.45); ax.axis("off")
    L, M, R_ = "#dbe9fa", "#fde3d4", "#d5f3ec"
    ax.add_patch(FancyBboxPatch((1.95, -0.15), 8.0, 3.5, boxstyle="round,pad=0.02,rounding_size=0.06", fc="none", ec="#999999", lw=1, ls="--"))
    ax.text(9.9, 3.22, "fog node", ha="right", va="center", fontsize=9, style="italic", color="#666666")
    box(ax, 0.05, 1.0, 1.55, 1.9, "Vehicles\n(via RSUs):\nbeacons,\nVDF answers,\noverheard\nforwarding\nreports", "#eeeeee")
    box(ax, 2.15, 2.35, 2.0, 0.8, "C1: calibration\n$\\to$ coarse profile token\n$(\\tilde a_v, r_{\\mathrm{ref}}, \\tilde\\sigma)$", L)
    box(ax, 2.15, 1.25, 2.0, 0.8, "Layer 1: calibrated VDF,\nspatial, temporal and\nhistory scores $\\to SS_i$", L)
    box(ax, 2.15, 0.05, 2.0, 0.9, "C2: forwarding monitor\n$FR_j,\\ \\hat p_j,\\ BR_j,\\ DD_j$\n$\\to \mathrm{BH}_j$", M)
    box(ax, 4.55, 1.0, 1.55, 1.2, "Gate\n$SS_i > T_{ss}$\nor\n$\mathrm{BH}_i > T_{bh}$", "#f4ecd6")
    box(ax, 6.45, 1.0, 1.55, 1.2, "CNN-LSTM\n29 inputs, $W=7$\n$\\to P_S,\\ P_B$", R_)
    box(ax, 8.35, 1.85, 1.5, 1.0, "Trust and\nblacklist\n($\\theta = " + f"{json.load(open(ROOT / 'models' / 'thresholds.json'))['trust']['theta']:.3f}" + "$)", R_)
    box(ax, 8.35, 0.2, 1.5, 1.0, "R4 risk-aware\nDQN router", R_)
    arrow(ax, 1.65, 2.5, 2.15, 2.75); arrow(ax, 1.65, 1.95, 2.15, 1.65); arrow(ax, 1.65, 1.3, 2.15, 0.5)
    arrow(ax, 3.15, 2.35, 3.15, 2.05); arrow(ax, 4.15, 1.65, 4.55, 1.65); arrow(ax, 4.15, 0.5, 4.55, 1.2)
    arrow(ax, 6.1, 1.6, 6.45, 1.6); arrow(ax, 8.0, 1.8, 8.35, 2.3); arrow(ax, 9.1, 1.85, 9.1, 1.2)
    arrow(ax, 4.15, 0.3, 8.35, 0.45, col="#c0602a", ls="--")
    ax.text(6.2, 0.18, "$FR_n$, $\mathrm{BH}_n$ (router state)", ha="center", fontsize=7.5, color="#c0602a")
    save_fig(fig, "figure1_pipeline", "The pipeline at the fog node: the calibrated VDF score (C1) enters Layer 1, the forwarding monitor (C2) "
             "adds black-hole evidence; the gate passes identities to the CNN-LSTM, whose outputs drive the trust blacklist and the router.", 1)

    # Figure 2: threat model sketches
    HON, ATT, GH, RSU = "#257de0", "#d63a3a", "#f3b0b0", "#555555"
    fig, axs = plt.subplots(1, 3, figsize=(10.5, 2.9))
    def road(ax):
        ax.set_xlim(0, 10); ax.set_ylim(0.4, 5.8); ax.axis("off"); ax.set_aspect("equal")
        ax.add_patch(plt.Rectangle((0, 2.2), 10, 1.6, fc="#f0f0f0", ec="none")); ax.plot([0, 10], [3, 3], color="#bbbbbb", lw=1, ls=(0, (4, 3)))
        ax.plot([5], [5.2], marker="^", ms=11, color=RSU); ax.text(5.45, 5.2, "RSU + fog", fontsize=7.5, va="center")
    def car(ax, x, y, col, hollow=False, lab=None):
        ax.add_patch(FancyBboxPatch((x - 0.45, y - 0.25), 0.9, 0.5, boxstyle="round,pad=0.02,rounding_size=0.12",
                                    fc="white" if hollow else col, ec=col, lw=1.4, ls="--" if hollow else "-"))
        if lab: ax.text(x, y - 0.6, lab, ha="center", va="top", fontsize=7.5)
    def pkt(ax, x1, y1, x2, y2, col="#333333", ls="-"):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color=col, lw=1.1, linestyle=ls, shrinkA=8, shrinkB=8))
    # S1
    ax = axs[0]; road(ax)
    car(ax, 1.2, 2.6, HON); car(ax, 8.6, 3.4, HON); car(ax, 3.0, 2.6, ATT, lab="attacker")
    for x, y in ((5.2, 3.4), (6.6, 2.6), (7.6, 3.4)):
        car(ax, x, y, ATT, hollow=True); ax.plot([3.45, x - 0.45], [2.6, y], color=ATT, lw=0.8, ls=":")
    ax.text(6.4, 1.6, "fake identities at\nfake positions", ha="center", fontsize=7.5, color=ATT)
    pkt(ax, 3.0, 2.9, 4.9, 5.0, col=RSU, ls="--"); ax.text(1.6, 4.55, "VDF answers for\nall $k$ identities", fontsize=7.5)
    ax.set_title("(a) S1: Sybil", fontsize=10, loc="left")
    # S2
    ax = axs[1]; road(ax)
    car(ax, 1.2, 2.6, HON, lab="source"); car(ax, 5.0, 2.6, ATT, lab="relay"); car(ax, 8.8, 2.6, HON, lab="destination")
    pkt(ax, 1.2, 2.6, 5.0, 2.6); ax.plot([6.0, 7.6], [2.6, 2.6], color="#999999", lw=1.1, ls=":")
    ax.text(6.8, 2.6, "$\\times$", ha="center", va="center", fontsize=16, color=ATT)
    ax.text(5.0, 0.95, "drops each forwarded packet with\nprobability $p$ ($p=1$ black hole, $p<1$ gray hole)", ha="center", fontsize=7.5, color=ATT)
    ax.set_title("(b) S2: black / gray hole", fontsize=10, loc="left")
    # S3
    ax = axs[2]; road(ax)
    car(ax, 1.0, 2.6, HON, lab="source"); car(ax, 3.8, 2.6, ATT, lab="attacker"); car(ax, 9.0, 2.6, HON, lab="destination")
    for x, y in ((6.0, 3.4), (7.2, 2.6)):
        car(ax, x, y, ATT, hollow=True); ax.plot([4.25, x - 0.45], [2.6, y], color=ATT, lw=0.8, ls=":")
    pkt(ax, 1.0, 2.6, 6.0, 3.4, col="#333333")
    ax.text(6.0, 4.3, "fake identity near the\ndestination attracts routes", ha="center", fontsize=7.5, color=ATT)
    ax.text(5.0, 0.95, "the attacker drops the packets its\nidentities receive with probability $p$", ha="center", fontsize=7.5, color=ATT)
    ax.set_title("(c) S3: Sybil-assisted black hole", fontsize=10, loc="left")
    from matplotlib.patches import Patch
    hs = [Patch(fc=HON, ec=HON, label="honest vehicle"), Patch(fc=ATT, ec=ATT, label="malicious device"),
          Patch(fc="white", ec=ATT, ls="--", label="Sybil (fake) identity")]
    fig.legend(handles=hs, loc="lower center", ncol=3, frameon=False, bbox_to_anchor=(0.5, -0.03), fontsize=8.5)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    save_fig(fig, "figure2_threat_model", "Threat model: (a) Sybil identities, (b) black and gray holes, (c) Sybil-assisted black holes.", 2)


# ================================================================== E7: router risk-weight tuning
def e7():
    d = RES / "step14_E7"
    if not (d / "E7_test_wilcoxon.csv").is_file():
        log("E7 results not available yet - skipped"); return
    V = pd.read_csv(d / "E7_validation_summary.csv"); sel = json.load(open(d / "E7_selection.json"))
    V.insert(0, "Selected", ["*" if abs(w - sel["w_star"]) < 1e-9 else "" for w in V.w])
    V = V.rename(columns={"w": "w_risk", "pdr": "PDR", "drops": "Black-hole drops / journey", "der": "DER", "lost": "Channel-loss share",
                          "pdr_sd_over_seeds": "PDR s.d. over training seeds"})
    save_table(V.round(3), "table11a_E7_validation", "E7, R4 risk weight w_risk on validation (campaign A seeds 5-7, N 100 and 250; mean over 3 "
               "training seeds); * marks the selected weight.", None)
    P = pd.read_csv(d / "E7_test_per_run_mean_over_training_seeds.csv"); rows = []
    for (st, sy), g in P.groupby(["set", "system"]):
        w_lab = f"R4 (w* = {sel['w_star']:.2f})" if sy == f"R4_w{sel['w_star']:.2f}" else (f"R4 (w = {sy.split('_w')[-1]})" if "_w" in sy else sy)
        row = {"Test set": {"E4": "E4 test seeds (mixed attackers)", "C": "Campaign C (S3, p = 1)"}[st],
               "Router": {"R3_Base": "R3 (Sybil-only)"}.get(sy, w_lab)}
        for k, lab in (("pdr", "PDR"), ("drops", "Black-hole drops / journey"), ("der", "DER"), ("lost", "Channel-loss share")):
            mu, s_, l, h, n = ci(g[k]); row[lab] = fmt(mu, l, h)
        rows.append(row); NUM[f"E7_{st}_{sy}_PDR"] = float(g.pdr.mean())
    save_table(pd.DataFrame(rows), "table11_E7", f"E7, routers on the test runs after tuning (w* = {sel['w_star']} selected on validation); "
               "each value is first averaged over 3 training seeds per run, then mean [95% CI over runs].", 11)
    W = pd.read_csv(d / "E7_test_wilcoxon.csv"); W["p (Holm, per set)"] = np.concatenate([holm(g.p.values) for _, g in W.groupby("set", sort=False)])
    save_table(W.round(4), "table11b_E7_wilcoxon", "E7, paired Wilcoxon tests per test run.", None)

# ================================================================== Step 17 (review response): VDF benchmark, token, LQ, revocation, seeds
def step17():
    S17 = RES / "step17"
    # VDF construction measured on real processors (scripts/step17_hw_benchmark.py)
    rows = []
    for f, lab in (("hw_benchmark_cloud-xeon.json", "Cloud server (Intel Xeon, 2 vCPU)"), ("hw_benchmark_laptop.json", "Laptop (Intel hybrid, 12 logical)")):
        if not (S17 / f).is_file():
            continue
        b = json.load(open(S17 / f)); c = b["concurrency"]
        k_c = next((x for x in c if x["k"] == b["logical_cpus"]), c[-1]); k_2c = c[-1]
        rows.append({"Platform": lab, "Squaring (us)": f"{b['per_squaring_us']:.2f}", "R2 of Ta = aT + r": f"{b['r2_linear']:.3f}",
                     "Relative spread": f"{b['rel_residual_sd']:.3f}", "Proof / evaluation time": f"{b['prove_over_eval']:.2f}",
                     "Verification (ms)": f"{b['verify_ms_median']:.1f}", "Proofs verified": "all" if b["all_proofs_verified"] else "NO",
                     "Slowdown k = c": f"{k_c['slowdown']:.2f} (model {k_c['model_kappa']:.1f})",
                     "Slowdown k = 2c": f"{k_2c['slowdown']:.2f} (model {k_2c['model_kappa']:.1f})"})
        NUM[f"hw_{f[13:-5]}_rel_spread"] = b["rel_residual_sd"]; NUM[f"hw_{f[13:-5]}_verify_ms"] = b["verify_ms_median"]
    if rows:
        save_table(pd.DataFrame(rows), "table13_vdf_benchmark", "Wesolowski VDF (RSA-2048, pure Python integers) measured on two real processors: "
                   "time per squaring, linearity of the evaluation time in T (T = 5,000 to 30,000, 5 repetitions each), relative spread of the "
                   "evaluation time around the fit, cost of the proof relative to the evaluation, verification time, and the slowdown of one "
                   "puzzle when k puzzles run at once on c logical cores (model: max(1, k/c)).", 13)
    if (S17 / "token_anonymity_summary.json").is_file():
        t = json.load(open(S17 / "token_anonymity_summary.json"))
        NUM.update({f"token_{k}": v for k, v in t.items()})
    if (S17 / "lq_validation_hops.csv").is_file():
        h = pd.read_csv(S17 / "lq_validation_hops.csv"); w = pd.read_csv(S17 / "lq_validation_windows.csv")
        sm = json.load(open(S17 / "lq_validation_summary.json")); NUM.update({f"lq_{k}": v for k, v in sm.items() if k != "runs"})
        fig, axs = plt.subplots(1, 2, figsize=(10, 3.4))
        hh = h[h.hops >= 100]
        axs[0].plot(hh["bin"] + 0.05, hh.observed_fr, marker="o", color=C[0], label="observed, honest relays (test seeds)")
        axs[0].plot(hh["bin"] + 0.05, hh.frexp, marker="s", color=C[1], label=r"$FR_{\exp}(LQ)$ fitted on attack-free runs")
        axs[0].set_xlabel("link quality LQ (beacon reception share)"); axs[0].set_ylabel("overheard forwarding ratio"); axs[0].legend(frameon=False, fontsize=8)
        for j, (g, d) in enumerate(w[w.windows >= 50].groupby("group")):
            axs[1].plot(d["bin"] + 0.05, d.share_phat_gt_05, marker=MK[j], color=C[j], label=g)
        axs[1].set_xlabel("link quality LQ"); axs[1].set_ylabel(r"share of 30 s windows with $\hat p > 0.5$"); axs[1].legend(frameon=False, fontsize=8)
        panels(axs, ("expected vs observed forwarding", "drop-probability alarms"))
        fig.tight_layout(); save_fig(fig, "figure10_lq_validation", "Validation of the link-quality normalisation on held-out runs (campaign A, seeds 8-10): "
                                     "(a) observed forwarding of honest relays against the expected ratio fitted on attack-free runs; (b) share of "
                                     "30 s windows with an estimated drop probability above 0.5, for honest relays and black holes of each p.", 10)
    if (S17 / "revocation_summary.csv").is_file():
        R = pd.read_csv(S17 / "revocation_per_run.csv"); rows = []
        for dl, g in R.groupby("delay", sort=False):
            rec = {"CA revocation delay": "none (per pseudonym)" if str(dl) == "none" else f"{float(dl):.0f} s"}
            for k, lab in (("tpr", "TPR (malicious)"), ("fpr", "FPR (honest)"), ("f1", "F1 (malicious)"),
                           ("attacker_beacons_after_detection_active", "Attacker beacons still accepted after first detection")):
                mu, s_, l, hi_, n = ci(g[k]); rec[lab] = fmt(mu, l, hi_)
            rows.append(rec)
        save_table(pd.DataFrame(rows), "table14_revocation", "CA revocation across pseudonyms on the ten E4 test seeds (deployed system V3): "
                   "once any pseudonym of a vehicle is blacklisted, the CA revokes the certificate and all its pseudonyms after the given delay. "
                   "Mean [95% CI over seeds].", 14)
        for dl, g in R.groupby("delay"):
            NUM[f"revocation_{dl}_f1"] = float(g.f1.mean()); NUM[f"revocation_{dl}_tpr"] = float(g.tpr.mean()); NUM[f"revocation_{dl}_leak"] = float(g.attacker_beacons_after_detection_active.mean())
    if (S17 / "seed_cluster_bootstrap.csv").is_file():
        B = pd.read_csv(S17 / "seed_cluster_bootstrap.csv")
        exp_map = {"PartB sybil": "Cam. A (Sybil)", "PartB blackhole": "Cam. A (BH)", "PartB full": "Cam. A (all)",
                   "E2 campaign C": "E2 (Cam. C)", "E4 ablation": "E4 (10 seeds)",
                   "E1 Mix-0": "E1 (Mix-0)", "E1 Mix-1": "E1 (Mix-1)", "E1 Mix-2": "E1 (Mix-2)",
                   "E7 C": "E7 (Cam. C)", "E7 E4": "E7 (E4)"}
        raw_exp = (B.experiment + " " + B.table.astype(str)).map(lambda s: exp_map.get(s, s))
        comp_clean = B.comparison.astype(str).str.replace("Step 9 BH_score (heuristic)", "Heuristic BH_j score", regex=False)
        T = pd.DataFrame({"Study": raw_exp, "Comparison": comp_clean, "Metric": B.metric,
                          "Mean diff [95% seed CI]": [fmt(m, l, h, clip_zero=False) for m, l, h in zip(B.mean_diff, B.ci_low, B.ci_high)],
                          "Seeds +/-": B.seeds_positive.astype(str) + "/" + B.seeds_negative.astype(str), "Runs (seeds)": B.n_runs.astype(str) + " (" + B.n_seeds.astype(str) + ")"})
        save_table(T, "table15_seedboot", "Seed-clustered bootstrap of the main paired comparisons (10,000 resamples of whole seeds); seeds +/-: "
                   "number of seeds in which the mean difference is positive / negative.", 15)
    if (S17 / "fpr_upper_bounds.csv").is_file():
        U = pd.read_csv(S17 / "fpr_upper_bounds.csv")
        for _, r in U.iterrows():
            NUM[f"fprub_{r.fleet}_{r.method}_{r.cls}"] = dict(fp=int(r.fp), n=int(r.n), upper95=float(r.upper95))
    S18 = RES / "step18"
    if (S18 / "cls_spoofing_summary.csv").is_file():
        Cs = pd.read_csv(S18 / "cls_spoofing_summary.csv")
        keep = ["CLS_honest_slow", "CLS_spoofL_slow", "CLS_honest_sym", "CLS_spoofMatch_sym", "CAL"]
        vmap = {"CLS_honest_slow": "CLS honest (one-sided slow)", "CLS_spoofL_slow": "CLS spoof Class L (one-sided slow)",
                "CLS_honest_sym": "CLS honest (symmetric)", "CLS_spoofMatch_sym": "CLS matched spoof (symmetric)",
                "CAL": "CAL coarse token (class-agnostic)"}
        Csub = Cs[Cs["variant"].isin(keep)].copy()
        Csub["_ord"] = Csub["variant"].map({k: i for i, k in enumerate(keep)})
        Csub = Csub.sort_values(["mix", "_ord"])
        t16 = []
        for r in Csub.itertuples():
            t16.append({"Fleet": r.mix, "Method": vmap[r.variant],
                        "ROC-AUC": fmt(r.roc_auc_mean, r.roc_auc_ci_low, r.roc_auc_ci_high),
                        "TPR at 5% FPR": fmt(r.tpr_at_fpr5_mean, r.tpr_at_fpr5_ci_low, r.tpr_at_fpr5_ci_high),
                        "TPR at 0.5": fmt(r.tpr_at_05_mean, r.tpr_at_05_ci_low, r.tpr_at_05_ci_high),
                        "Honest FPR": fmt(r.fpr_all_mean, r.fpr_all_ci_low, r.fpr_all_ci_high)})
        save_table(pd.DataFrame(t16), "table16_cls_spoofing", "Declared-class spoofing on campaign B (S1, 10 seeds per fleet): "
                   "falsely claiming Class L defeats a one-sided slow latency check, while a matched class spoof evades symmetric CLS without extra slowdown work; CAL ignores declared class.", 16)
    if (S18 / "lq_strat_CamA_test_by_lq.csv").is_file() and (S18 / "lq_strat_CamA_test_by_N.csv").is_file():
        la = pd.read_csv(S18 / "lq_strat_CamA_test_by_lq.csv")
        na = pd.read_csv(S18 / "lq_strat_CamA_test_by_N.csv")
        t17 = []
        for r in la.itertuples():
            t17.append({"Stratum": f"LQ in {r.lq_bin}", "Honest windows": f"{int(r.windows):,}", "Mean LQ": f"{r.mean_lq:.3f}",
                        "Raw watchdog (1-FR > 0.5)": f"{r.raw_wd_gt05:.3f}", "phat > 0.5": f"{r.phat_gt05:.3f}", "BH_j > 0.5": f"{r.bh_score_gt05:.3f}"})
        for r in na.itertuples():
            t17.append({"Stratum": f"Density N = {int(r.N)}", "Honest windows": f"{int(r.windows):,}", "Mean LQ": f"{r.mean_lq:.3f}",
                        "Raw watchdog (1-FR > 0.5)": f"{r.raw_wd_gt05:.3f}", "phat > 0.5": f"{r.phat_gt05:.3f}", "BH_j > 0.5": f"{r.bh_score_gt05:.3f}"})
        save_table(pd.DataFrame(t17), "table17_lq_strat", "Honest 30 s forwarding-monitor false-positive rates stratified by link-quality bin and vehicle density N on the 18 held-out campaign-A test runs (41,883 honest windows).", 17)
    if (S18 / "cls_spoofing_summary.csv").is_file() and (S18 / "lq_strat_CamA_test_by_N.csv").is_file():
        Cs = pd.read_csv(S18 / "cls_spoofing_summary.csv")
        na = pd.read_csv(S18 / "lq_strat_CamA_test_by_N.csv")
        nd = pd.read_csv(S18 / "lq_strat_CamD_by_N.csv") if (S18 / "lq_strat_CamD_by_N.csv").is_file() else None
        fig, axs = plt.subplots(1, 2, figsize=(10.5, 3.3))
        fleets = ["Mix-0", "Mix-1", "Mix-2"]
        xs = np.arange(len(fleets))
        vars_plot = [("CLS_honest_slow", "CLS honest (slow check)"), ("CLS_spoofL_slow", "CLS spoof Class L (slow check)"),
                     ("CLS_spoofMatch_sym", "CLS matched spoof (sym.)"), ("CAL", "CAL coarse token")]
        w_bar = 0.19
        for j, (vkey, vlab) in enumerate(vars_plot):
            sub = Cs[Cs["variant"] == vkey].set_index("mix").reindex(fleets)
            mu = sub["roc_auc_mean"].values
            err = [mu - sub["roc_auc_ci_low"].values, sub["roc_auc_ci_high"].values - mu]
            axs[0].bar(xs + (j - 1.5) * w_bar, mu, width=w_bar, color=C[j], hatch=HT[j], edgecolor="white", label=vlab)
            axs[0].errorbar(xs + (j - 1.5) * w_bar, mu, yerr=err, fmt="none", ecolor="#444444", lw=0.9, capsize=2)
        axs[0].set_xticks(xs); axs[0].set_xticklabels(fleets); axs[0].set_ylim(0, 1.05); axs[0].set_ylabel("VDF ROC-AUC"); axs[0].legend(frameon=False, fontsize=7.2, loc="lower right")
        axs[1].plot(na["N"], na["raw_wd_gt05"], marker="o", ls="--", color=C[3], label="Raw watchdog (Cam. A)")
        axs[1].plot(na["N"], na["phat_gt05"], marker="s", color=C[1], label=r"LQ-norm $\hat{p}_j > 0.5$ (Cam. A)")
        axs[1].plot(na["N"], na["bh_score_gt05"], marker="^", color=C[0], label=r"Conf.-weighted $BH_j > 0.5$ (Cam. A)")
        if nd is not None:
            axs[1].plot(nd["N"], nd["bh_score_gt05"], marker="d", ls=":", color=C[2], label=r"Conf.-weighted $BH_j > 0.5$ (Cam. D)")
        axs[1].set_xlabel("vehicles $N$"); axs[1].set_ylabel("honest 30 s false-alarm share"); axs[1].set_ylim(0, 1.05); axs[1].legend(frameon=False, fontsize=7.2, loc="center right")
        panels(axs, ("declared-class VDF spoofing", "forwarding alarms across density"))
        fig.tight_layout()
        save_fig(fig, "figure11_cls_lq", "Peer-review robustness checks: (a) declared-class spoofing across fleets (campaign B, S1); (b) honest 30 s forwarding-monitor false alarms vs vehicle density N.", 11)
    if (S18 / "bilstm_es_summary.csv").is_file():
        bs = pd.read_csv(S18 / "bilstm_es_summary.csv")
        for r in bs.itertuples():
            NUM[f"bilstm_es_{r.table}_f1"] = float(r.id_f1)
            NUM[f"bilstm_es_{r.table}_fpr"] = float(r.id_fpr)
            NUM[f"bilstm_es_{r.table}_prauc"] = float(r.win_pr_auc)
    if (S18 / "coord_ablation_e4_summary.csv").is_file() and (S18 / "coord_ablation_e4_comparison.json").is_file():
        ca = pd.read_csv(S18 / "coord_ablation_e4_summary.csv")
        cc_ = json.load(open(S18 / "coord_ablation_e4_comparison.json"))
        r_nc = ca[ca["variant"].str.contains("noCoord")].iloc[0]
        NUM["coord_ablation_V3noCoord_f1_mal"] = float(r_nc.f1_mal_mean)
        NUM["coord_ablation_V3noCoord_fpr"] = float(r_nc.fpr_mean)
        NUM["coord_ablation_diff"] = float(cc_["mean_diff_V3_minus_noCoord"])
        NUM["coord_ablation_p"] = float(cc_["wilcoxon_p"])



if __name__ == "__main__":
    steps = [("Figures 1-2", schematics), ("Table 2", table_parameters), ("Table 3", table_inputs), ("Figure 3", figure_fixed_te), ("E1", e1),
             ("E2", e2), ("E3", e3), ("E4", e4), ("E5", e5), ("E6", e6), ("E7", e7), ("baselines", baselines), ("step17", step17)]
    only = [x for x in A.only.split(",") if x]
    for name, fn in steps:
        if only and name not in only:
            continue
        fn(); log(f"done {name}")
    if only:
        sys.exit(0)
    json.dump(NUM, open(PA / "numbers.json", "w"), indent=2, default=float)
    with open(PA / "MANIFEST.md", "w", encoding="utf-8") as f:
        f.write("# Paper artifacts (generated by scripts/step15_paper_artifacts.py; do not edit by hand)\n\n")
        f.write("Table 1 (comparison with related work) is written with the paper text.\n\n| Kind | No. | File | Caption |\n|---|---|---|---|\n")
        for kind, no, name, cap in MANIFEST:
            f.write(f"| {kind} | {no if no else 'supp.'} | {name} | {cap} |\n")
    log("all done")
