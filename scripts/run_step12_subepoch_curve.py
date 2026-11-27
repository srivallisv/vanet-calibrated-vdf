"""Generate sub-epoch learning curve for Step 12 CNN-LSTM detector.

Specification:
- User Request (2026-11-27) & Finding F12.1
- Train a separate copy of the detector with identical settings and seed (seed 42, lr 0.001, batch 256, E35 loss).
- Train for 2 epochs over all 2,167,800 training windows.
- Evaluate validation PR-AUC (Sybil, Black-Hole, Mean) and validation loss every ~500 batches.
- Output: results/step12_subepoch_curve.csv and results/step12_subepoch_curve.png.
- Note: Does NOT replace or overwrite models/step12_cnn_lstm.keras.
"""

import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from typing import Dict, List, Any

# Configure headless matplotlib
os.environ["MPLCONFIGDIR"] = tempfile.gettempdir()
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config_loader import load_config
from src.step11_windows import apply_d11_scaling
from src.step12_detector import (
    set_reproducible_seeds,
    build_detector_model,
    build_weighted_bce_loss,
)
import tensorflow as tf
from tensorflow import keras

DATA_DIR = PROJECT_ROOT / "data"
RESULTS_DIR = PROJECT_ROOT / "results"


class SubEpochEvaluatorCallback(keras.callbacks.Callback):
    """Callback to evaluate validation metrics every eval_freq batches."""

    def __init__(
        self,
        val_X: np.ndarray,
        val_y: np.ndarray,
        eval_freq: int = 500,
        total_steps_per_epoch: int = 8468,
        eval_batch_size: int = 4096,
    ):
        super().__init__()
        self.val_X = val_X
        self.val_y = val_y
        self.eval_freq = eval_freq
        self.total_steps_per_epoch = total_steps_per_epoch
        self.eval_batch_size = eval_batch_size
        self.records: List[Dict[str, Any]] = []
        self.global_step = 0
        self.batch_losses: List[float] = []

    def on_train_batch_end(self, batch: int, logs: Dict[str, Any] = None):
        self.global_step += 1
        loss = float(logs.get("loss", 0.0)) if logs else 0.0
        self.batch_losses.append(loss)

        is_last_batch = (batch + 1 == self.total_steps_per_epoch)
        if (batch + 1) % self.eval_freq == 0 or is_last_batch:
            t0_eval = time.time()
            val_preds = self.model.predict(self.val_X, batch_size=self.eval_batch_size, verbose=0)
            pr_auc_s = float(average_precision_score(self.val_y[:, 0], val_preds[:, 0]))
            pr_auc_b = float(average_precision_score(self.val_y[:, 1], val_preds[:, 1]))
            val_pr_auc_mean = 0.5 * (pr_auc_s + pr_auc_b)

            val_loss = float(self.model.evaluate(self.val_X, self.val_y, batch_size=self.eval_batch_size, verbose=0))
            train_loss_mean = float(np.mean(self.batch_losses[-self.eval_freq:]))

            current_epoch = (self.global_step - 1) // self.total_steps_per_epoch + 1
            batch_num = batch + 1
            eval_duration = time.time() - t0_eval

            rec = {
                "global_step": self.global_step,
                "epoch": current_epoch,
                "batch": batch_num,
                "fractional_epoch": round(self.global_step / self.total_steps_per_epoch, 4),
                "train_loss_rolling": round(train_loss_mean, 5),
                "val_loss": round(val_loss, 5),
                "val_pr_auc_sybil": round(pr_auc_s, 5),
                "val_pr_auc_bh": round(pr_auc_b, 5),
                "val_pr_auc_mean": round(val_pr_auc_mean, 5),
            }
            self.records.append(rec)
            print(
                f"[Step {self.global_step:5d} / Ep {current_epoch} (Batch {batch_num:4d})] "
                f"TrainLoss: {train_loss_mean:.4f} | ValLoss: {val_loss:.4f} | "
                f"PR-AUC (Sybil: {pr_auc_s:.4f}, BH: {pr_auc_b:.4f}, Mean: {val_pr_auc_mean:.4f}) | "
                f"eval: {eval_duration:.1f}s",
                flush=True,
            )


def main():
    t0_start = time.time()
    print("=" * 80)
    print("STEP 12 SUB-EPOCH LEARNING CURVE EVALUATION (Finding F12.1)")
    print("=" * 80, flush=True)

    # 1. Configuration & Reproducibility
    cfg = load_config()
    det_cfg = cfg.get("detector", {})
    lr = float(det_cfg.get("learning_rate", 0.001))
    batch_size = int(det_cfg.get("batch_size", 256))
    eval_epochs = 2
    eval_freq = 500

    set_reproducible_seeds(42)

    # 2. Class Weights
    class_weights_path = DATA_DIR / "class_weights.json"
    with open(class_weights_path, "r", encoding="utf-8") as f:
        w_info = json.load(f)
    omega_s = float(w_info["sybil"]["omega_S"])
    omega_b = float(w_info["black_hole"]["omega_B"])

    # 3. Load Data
    print("Loading training and validation data...", flush=True)
    X_train = np.load(DATA_DIR / "train_X.npy")
    y_train = np.load(DATA_DIR / "train_y.npy")
    X_val = np.load(DATA_DIR / "val_X.npy")
    y_val = np.load(DATA_DIR / "val_y.npy")

    X_train = apply_d11_scaling(X_train)
    X_val = apply_d11_scaling(X_val)

    steps_per_epoch = int(np.ceil(len(X_train) / batch_size))
    print(f"Dataset loaded: {len(X_train):,} train windows, {len(X_val):,} val windows. Steps/epoch = {steps_per_epoch}.", flush=True)

    # 4. Build Separate Model Copy
    print("Building separate detector copy...", flush=True)
    model = build_detector_model(input_shape=(7, 29), num_outputs=2, config=cfg)
    weighted_loss = build_weighted_bce_loss(omega_s=omega_s, omega_b=omega_b)
    optimizer = keras.optimizers.Adam(learning_rate=lr)
    model.compile(optimizer=optimizer, loss=weighted_loss)

    # 5. Train for 2 Epochs with Sub-Epoch Checkpoints
    print(f"Starting 2-epoch training with validation check every {eval_freq} batches...", flush=True)
    evaluator_cb = SubEpochEvaluatorCallback(
        val_X=X_val,
        val_y=y_val,
        eval_freq=eval_freq,
        total_steps_per_epoch=steps_per_epoch,
        eval_batch_size=4096,
    )

    model.fit(
        X_train,
        y_train,
        batch_size=batch_size,
        epochs=eval_epochs,
        callbacks=[evaluator_cb],
        verbose=0,
        shuffle=True,
    )

    total_time = time.time() - t0_start
    print(f"\nSub-epoch training completed in {total_time:.1f} s ({total_time / 60:.2f} min).", flush=True)

    # 6. Save CSV
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = RESULTS_DIR / "step12_subepoch_curve.csv"
    df_curve = pd.DataFrame(evaluator_cb.records)
    df_curve.to_csv(csv_path, index=False)
    print(f"Saved sub-epoch curve data to {csv_path} ({len(df_curve)} checkpoints)", flush=True)

    # 7. Plot Learning Curve
    png_path = RESULTS_DIR / "step12_subepoch_curve.png"
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))

    steps = df_curve["fractional_epoch"]

    # Panel 1: Loss
    ax1.plot(steps, df_curve["train_loss_rolling"], label="Train Loss (Rolling 500)", color="royalblue", lw=2)
    ax1.plot(steps, df_curve["val_loss"], label="Val Loss (Full Val Set)", color="crimson", lw=2)
    ax1.axvline(x=1.0, color="gray", linestyle=":", label="Epoch 1 Boundary")
    ax1.set_xlabel("Epochs")
    ax1.set_ylabel("Weighted BCE Loss (E35)")
    ax1.set_title("Sub-Epoch Loss Trajectory (Finding F12.1)")
    ax1.grid(True, alpha=0.3)
    ax1.legend()

    # Panel 2: PR-AUC
    ax2.plot(steps, df_curve["val_pr_auc_sybil"], label="Val PR-AUC (Sybil)", color="darkorange", lw=1.8)
    ax2.plot(steps, df_curve["val_pr_auc_bh"], label="Val PR-AUC (Black-Hole)", color="purple", lw=1.8)
    ax2.plot(steps, df_curve["val_pr_auc_mean"], label="Val PR-AUC (Mean)", color="forestgreen", lw=2.5, ls="--")
    best_idx = df_curve["val_pr_auc_mean"].idxmax()
    best_step = df_curve.loc[best_idx, "fractional_epoch"]
    best_score = df_curve.loc[best_idx, "val_pr_auc_mean"]
    ax2.plot(best_step, best_score, marker="o", markersize=8, color="red", label=f"Peak: {best_score:.4f} (Ep {best_step:.2f})")
    ax2.axvline(x=1.0, color="gray", linestyle=":", label="Epoch 1 Boundary")
    ax2.set_xlabel("Epochs")
    ax2.set_ylabel("Validation PR-AUC")
    ax2.set_title("Sub-Epoch Validation PR-AUC Trajectory")
    ax2.grid(True, alpha=0.3)
    ax2.legend()

    plt.tight_layout()
    fig.savefig(png_path, dpi=200)
    plt.close(fig)
    print(f"Saved sub-epoch curve plot to {png_path}", flush=True)


if __name__ == "__main__":
    main()

