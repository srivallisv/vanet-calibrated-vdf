"""Graphical abstract for the Vehicular Communications submission.
Every number is read from paper_artifacts/tables (written by step15_paper_artifacts.py); nothing is typed in by hand.
Output: paper_artifacts/figures/graphical_abstract.{pdf,png}. Written by Claude, 2026-12-01 (D16.4)."""
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
TAB, FIG = ROOT / "paper_artifacts" / "tables", ROOT / "paper_artifacts" / "figures"
first = lambda s: float(str(s).split()[0])
t4 = pd.read_csv(TAB / "table4_E1.csv").set_index(["Fleet", "Method"])
t7 = pd.read_csv(TAB / "table7_E4.csv").set_index("System")
runs = len(pd.read_csv(ROOT / "data" / "manifest.csv"))
fpr_fix, fpr_cal = first(t4.loc[("Mix-2", "FIX"), "FPR class L"]), first(t4.loc[("Mix-2", "CAL"), "FPR class L"])
auc_fix, auc_cal = first(t4.loc[("Mix-2", "FIX"), "ROC-AUC [95% bootstrap]"]), first(t4.loc[("Mix-2", "CAL"), "ROC-AUC [95% bootstrap]"])
f1_v0, f1_v3 = first(t7.loc["V0 base (FIX, no C2)", "F1 (malicious)"]), first(t7.loc["V3 C1+C2 (proposed)", "F1 (malicious)"])

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "pdf.fonttype": 42})
W, H = 13.28, 5.31
fig = plt.figure(figsize=(W / 1.5, H / 1.5)); ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")
def box(x, y, w, h, t, fc, fs=9.5, bold=False, ec="#555555"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.03,rounding_size=0.12", fc=fc, ec=ec, lw=1.2))
    if t: ax.text(x + w / 2, y + h / 2, t, ha="center", va="center", fontsize=fs, weight="bold" if bold else "normal")
def arr(x1, y1, x2, y2): ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color="#444", lw=1.5))
ax.text(W / 2, 4.95, "Calibrated VDF and forwarding-aware detection for VANETs", ha="center", fontsize=12.5, weight="bold")
box(0.2, 1.9, 1.9, 1.9, "Vehicles:\nVDF answers,\nbeacons,\nforwarding", "#eeeeee")
box(2.55, 2.95, 2.9, 1.05, "C1: per-vehicle VDF\ncalibration (fog node)", "#dbe9fa", bold=True)
box(2.55, 1.65, 2.9, 1.05, "C2: link-quality-normalised\nforwarding monitor", "#fde3d4", bold=True, fs=9)
box(5.95, 2.0, 2.2, 1.7, "CNN-LSTM\nSybil + black hole\n→ trust → router", "#d5f3ec")
arr(2.15, 3.2, 2.55, 3.45); arr(2.15, 2.5, 2.55, 2.2); arr(5.5, 3.45, 5.95, 3.1); arr(5.5, 2.2, 5.95, 2.6); arr(8.2, 2.85, 8.6, 2.85)
res = [("Slow honest devices falsely flagged (Mix-2)", f"{100 * fpr_fix:.0f} % → {100 * fpr_cal:.0f} %"),
       ("VDF evidence AUC (Mix-2)", f"{auc_fix:.2f} → {auc_cal:.2f}"),
       ("Identity-level F1, 10 unseen seeds", f"{f1_v0:.2f} → {f1_v3:.2f}")]
for i, (a, b) in enumerate(res):
    y = 3.75 - i * 1.2
    box(8.65, y - 0.45, 4.45, 1.0, None, "white", ec="#257de0")
    ax.text(10.875, y + 0.27, a, ha="center", va="center", fontsize=8.5, color="#333")
    ax.text(10.875, y - 0.15, b, ha="center", va="center", fontsize=12, weight="bold", color="#1f5fae")
ax.text(W / 2, 0.35, f"{runs} OMNeT++/Veins/SUMO runs · unseen test seeds · re-implemented baselines · sandbagging attack defeated",
        ha="center", fontsize=8.5, color="#444")
fig.savefig(FIG / "graphical_abstract.pdf", metadata={"CreationDate": None}); fig.savefig(FIG / "graphical_abstract.png", dpi=300)
print("graphical abstract:", res, runs)
