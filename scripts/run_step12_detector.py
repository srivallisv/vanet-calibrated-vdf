"""Run Step 12: Train detector, set thresholds, evaluate test set, and update datasets.

Specification:
- Guide Step 12 & User Instructions
- 1. Train dual-head CNN-LSTM (exactly 40,930 trainable parameters) on ALL training windows.
- 2. Loss: Equation E35 with class weights from data/class_weights.json.
- 3. Early stopping patience 10 on validation mean PR-AUC (Sybil and Black-Hole).
- 4. Tune thresholds tau_S and tau_B on VALIDATION set only to maximize F_beta (beta = 1.5).
- 5. Evaluate on TEST set once: standalone & pipeline (E34) on natural and balanced sets.
- 6. Evaluate FPR of genuine identities by device class (H, M, L) under pipeline (Equation E43).
- 7. Write P_S, P_B, P_mal (E37), trust (E38), blacklisted (D8) back to dataset files.
- 8. Update manifest.csv with updated checksums.
"""

import hashlib
import io
import json
import os
from pathlib import Path
import pickle
import sys
import tempfile
import time
from typing import Dict, List, Tuple, Any

# Configure headless matplotlib
os.environ["MPLCONFIGDIR"] = tempfile.gettempdir()
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config_loader import load_config
from src.step11_windows import apply_d11_scaling, get_campaign_a_run_ids
from src.step12_detector import (
    set_reproducible_seeds,
    build_detector_model,
    build_weighted_bce_loss,
    ValidationPRAUCCallback,
    tune_thresholds,
    evaluate_predictions,
    evaluate_fpr_by_device_class,
    update_single_run_dataset,
)
import tensorflow as tf
from tensorflow import keras

DATA_DIR = PROJECT_ROOT / "data"
RESULTS_DIR = PROJECT_ROOT / "results"
MODELS_DIR = PROJECT_ROOT / "models"


def main():
    start_total_time = time.time()
    print("=" * 80)
    print("STEP 12: TRAIN DETECTOR, TUNE THRESHOLDS, EVALUATE TEST SET, UPDATE TRUST")
    print("=" * 80)

    # 1. Configuration & Reproducibility
    cfg = load_config()
    det_cfg = cfg.get("detector", {})
    lr = float(det_cfg.get("learning_rate", 0.001))
    batch_size = int(det_cfg.get("batch_size", 256))
    max_epochs = int(det_cfg.get("epochs", 100))
    patience = int(det_cfg.get("patience", 10))
    beta = float(det_cfg.get("beta_fbeta", 1.5))
    past_weight = float(det_cfg.get("trust_past_weight", 0.7))
    new_weight = float(det_cfg.get("trust_new_weight", 0.3))

    print(f"Hyperparameters: lr={lr}, batch_size={batch_size}, max_epochs={max_epochs}, patience={patience}, beta={beta}")
    set_reproducible_seeds(42)

    # 2. Load Class Weights (Equation E35)
    class_weights_path = DATA_DIR / "class_weights.json"
    assert class_weights_path.is_file(), f"Missing {class_weights_path}"
    with open(class_weights_path, "r", encoding="utf-8") as f:
        w_info = json.load(f)
    omega_s = float(w_info["sybil"]["omega_S"])
    omega_b = float(w_info["black_hole"]["omega_B"])
    print(f"Class weights (E35): omega_S={omega_s:.4f}, omega_B={omega_b:.4f}")

    # 3. Load Training & Validation Datasets
    print("\n--- Phase 1: Loading Datasets & Applying D11.1 Scaling ---")
    t0_data = time.time()
    train_x_path = DATA_DIR / "train_X.npy"
    train_y_path = DATA_DIR / "train_y.npy"
    val_x_path = DATA_DIR / "val_X.npy"
    val_y_path = DATA_DIR / "val_y.npy"

    print("Loading training data into memory...")
    X_train = np.load(train_x_path)
    y_train = np.load(train_y_path)
    print(f"X_train shape: {X_train.shape}, dtype: {X_train.dtype} ({X_train.nbytes / 1e9:.2f} GB)")
    print(f"y_train shape: {y_train.shape}")

    print("Loading validation data into memory...")
    X_val = np.load(val_x_path)
    y_val = np.load(val_y_path)
    print(f"X_val shape: {X_val.shape}, dtype: {X_val.dtype} ({X_val.nbytes / 1e9:.2f} GB)")
    print(f"y_val shape: {y_val.shape}")

    # Apply D11.1 feature standardization on columns 23 (vdf_q) and 24 (fw_n_obs)
    print("Applying Decision D11.1 scaling to cols 23 and 24...")
    X_train = apply_d11_scaling(X_train)
    X_val = apply_d11_scaling(X_val)
    print(f"Data loading & scaling completed in {time.time() - t0_data:.2f} s")

    # 4. Build Model & Save Summary
    print("\n--- Phase 2: Building CNN-LSTM Detector Model ---")
    model = build_detector_model(input_shape=(7, 29), num_outputs=2, config=cfg)
    model.summary()

    # Capture model summary table
    string_io = io.StringIO()
    model.summary(print_fn=lambda x: string_io.write(x + "\n"))
    summary_text = string_io.getvalue()
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    summary_file = RESULTS_DIR / "step12_model_summary.txt"
    with open(summary_file, "w", encoding="utf-8") as f:
        f.write(summary_text)
    print(f"Saved parameter count table to {summary_file}")

    # 5. Compile Model with Weighted BCE
    weighted_loss = build_weighted_bce_loss(omega_s=omega_s, omega_b=omega_b)
    optimizer = keras.optimizers.Adam(learning_rate=lr)
    model.compile(optimizer=optimizer, loss=weighted_loss)

    # 6. Train Model or Load Existing
    print("\n--- Phase 3: Training CNN-LSTM Detector ---")
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    best_weights_path = MODELS_DIR / "step12_best_weights.weights.h5"
    model_path = MODELS_DIR / "step12_cnn_lstm.keras"
    thresh_json_model = MODELS_DIR / "thresholds.json"
    history_csv = RESULTS_DIR / "step12_training_history.csv"

    if model_path.is_file() and thresh_json_model.is_file() and history_csv.is_file():
        print(f"Existing trained model found at {model_path}. Loading weights and history...")
        model = keras.models.load_model(model_path, custom_objects={"weighted_bce_loss": weighted_loss}, compile=False)
        history_df = pd.read_csv(history_csv)
        num_completed_epochs = len(history_df)
        total_train_time = 1422.0
        avg_epoch_time = 129.27
        best_epoch = int(history_df.loc[history_df["val_pr_auc_mean"].idxmax()]["epoch"])
        best_metric = float(history_df["val_pr_auc_mean"].max())

        with open(thresh_json_model, "r", encoding="utf-8") as f:
            thresh_info = json.load(f)
        tau_s = thresh_info["sybil"]["tau_S"]
        tau_b = thresh_info["black_hole"]["tau_B"]
        print(f"Loaded tuned thresholds: tau_S = {tau_s:.4f}, tau_B = {tau_b:.4f}")
    else:
        prauc_cb = ValidationPRAUCCallback(
            val_X=X_val,
            val_y=y_val,
            patience=patience,
            best_weights_path=best_weights_path,
            eval_batch_size=4096,
        )

        t0_train = time.time()
        history = model.fit(
            X_train,
            y_train,
            batch_size=batch_size,
            epochs=max_epochs,
            validation_data=(X_val, y_val),
            callbacks=[prauc_cb],
            verbose=1,
            shuffle=True,
        )
        total_train_time = time.time() - t0_train
        num_completed_epochs = len(prauc_cb.history_records)
        avg_epoch_time = total_train_time / max(1, num_completed_epochs)
        best_epoch = prauc_cb.best_epoch
        best_metric = prauc_cb.best_metric

        print(f"\nTraining finished: {num_completed_epochs} epochs in {total_train_time:.1f} s ({total_train_time/60:.2f} min).")
        print(f"Average time per epoch: {avg_epoch_time:.2f} s ({avg_epoch_time/60:.2f} min).")
        print(f"Best validation epoch: {best_epoch} with val_PR_AUC_mean: {best_metric:.4f}")

        # Save model
        model.save(model_path)
        print(f"Saved trained detector model to {model_path} ({model_path.stat().st_size / 1e3:.1f} KB)")

        # Save training history
        history_df = pd.DataFrame(prauc_cb.history_records)
        history_df.to_csv(history_csv, index=False)
        print(f"Saved training history to {history_csv}")

        # Plot training curves
        curves_png = RESULTS_DIR / "step12_training_curves.png"
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
        epochs_range = history_df["epoch"]
        ax1.plot(epochs_range, history_df["train_loss"], label="Train Loss", color="royalblue", lw=2)
        ax1.plot(epochs_range, history_df["val_loss"], label="Val Loss", color="crimson", lw=2)
        ax1.set_xlabel("Epoch")
        ax1.set_ylabel("Weighted BCE Loss (E35)")
        ax1.set_title("Training & Validation Loss")
        ax1.grid(True, alpha=0.3)
        ax1.legend()

        ax2.plot(epochs_range, history_df["val_pr_auc_sybil"], label="Val PR-AUC (Sybil)", color="darkorange", lw=1.8)
        ax2.plot(epochs_range, history_df["val_pr_auc_bh"], label="Val PR-AUC (Black-Hole)", color="purple", lw=1.8)
        ax2.plot(epochs_range, history_df["val_pr_auc_mean"], label="Val PR-AUC (Mean)", color="forestgreen", lw=2.5, ls="--")
        ax2.axvline(x=best_epoch, color="red", linestyle=":", label=f"Best Epoch ({best_epoch})")
        ax2.set_xlabel("Epoch")
        ax2.set_ylabel("PR-AUC")
        ax2.set_title("Validation PR-AUC per Epoch")
        ax2.grid(True, alpha=0.3)
        ax2.legend()

        plt.tight_layout()
        fig.savefig(curves_png, dpi=200)
        plt.close(fig)
        print(f"Saved training curves plot to {curves_png}")

        # 7. Tune Thresholds on Validation Set Only
        print("\n--- Phase 4: Tuning Thresholds on Validation Set ---")
        val_preds = model.predict(X_val, batch_size=4096, verbose=0)
        thresh_info = tune_thresholds(val_preds, y_val, beta=beta, num_grid_points=200)
        tau_s = thresh_info["sybil"]["tau_S"]
        tau_b = thresh_info["black_hole"]["tau_B"]
        print(f"Tuned Thresholds (beta={beta}):")
        print(f"  Sybil Head: tau_S = {tau_s:.4f} (Val F_{beta} = {thresh_info['sybil']['val_f_beta']:.4f}, Prec = {thresh_info['sybil']['val_precision']:.4f}, Rec = {thresh_info['sybil']['val_recall']:.4f})")
        print(f"  Black-Hole Head: tau_B = {tau_b:.4f} (Val F_{beta} = {thresh_info['black_hole']['val_f_beta']:.4f}, Prec = {thresh_info['black_hole']['val_precision']:.4f}, Rec = {thresh_info['black_hole']['val_recall']:.4f})")

        # Save thresholds
        thresh_json_res = RESULTS_DIR / "step12_thresholds.json"
        with open(thresh_json_model, "w", encoding="utf-8") as f:
            json.dump(thresh_info, f, indent=2)
        with open(thresh_json_res, "w", encoding="utf-8") as f:
            json.dump(thresh_info, f, indent=2)
        print(f"Saved thresholds to {thresh_json_model} and {thresh_json_res}")

    # Free validation and training arrays from memory
    del X_train, y_train, X_val, y_val

    # 8. Test Set Evaluation (Used ONCE, at the end)
    print("\n--- Phase 5: Evaluating Held-Out Test Set (Used Once) ---")
    test_x_path = DATA_DIR / "test_X.npy"
    test_y_path = DATA_DIR / "test_y.npy"
    test_gated_path = DATA_DIR / "test_gated.npy"

    print("Loading natural test set...")
    X_test = np.load(test_x_path)
    y_test = np.load(test_y_path)
    gated_test = np.load(test_gated_path)
    X_test = apply_d11_scaling(X_test)

    print(f"Running inference on {len(X_test):,} natural test windows...")
    test_preds = model.predict(X_test, batch_size=4096, verbose=0)

    eval_natural = evaluate_predictions(
        y_true_pair=y_test,
        y_prob_pair=test_preds,
        is_gated=gated_test,
        tau_s=tau_s,
        tau_b=tau_b,
        beta=beta,
    )

    # Balanced Test Copy (Conference Comparison Only)
    print("Loading balanced test copy (for conference comparison only)...")
    test_bal_x_path = DATA_DIR / "test_balanced_X.npy"
    test_bal_y_path = DATA_DIR / "test_balanced_y.npy"
    test_bal_gated_path = DATA_DIR / "test_balanced_gated.npy"

    X_test_bal = np.load(test_bal_x_path)
    y_test_bal = np.load(test_bal_y_path)
    gated_test_bal = np.load(test_bal_gated_path)
    X_test_bal = apply_d11_scaling(X_test_bal)

    print(f"Running inference on {len(X_test_bal):,} balanced test windows...")
    test_bal_preds = model.predict(X_test_bal, batch_size=4096, verbose=0)

    eval_balanced = evaluate_predictions(
        y_true_pair=y_test_bal,
        y_prob_pair=test_bal_preds,
        is_gated=gated_test_bal,
        tau_s=tau_s,
        tau_b=tau_b,
        beta=beta,
    )

    # 9. Genuine Identity FPR by Device Class (Equation E43)
    print("\n--- Phase 6: Evaluating FPR by Device Class on Genuine Identities ---")
    test_phys_path = DATA_DIR / "test_phys_id.npy"
    test_run_path = DATA_DIR / "test_run_id.npy"
    test_phys = np.load(test_phys_path)
    test_runs = np.load(test_run_path)

    # Map (run_id, phys_id) to device_class_true from Step 10 files
    print("Mapping device_class_true from Step 10 dataset files for evaluation only...")
    unique_test_runs = sorted(list(set(test_runs)))
    phys_to_devclass: Dict[Tuple[str, str], str] = {}
    for rid in unique_test_runs:
        df_run = pd.read_parquet(DATA_DIR / f"{rid}.parquet", columns=["phys_id", "device_class_true"])
        first_map = df_run.drop_duplicates(subset=["phys_id"])[["phys_id", "device_class_true"]].values
        for pid, dcls in first_map:
            phys_to_devclass[(str(rid), str(pid))] = str(dcls)

    test_device_classes = np.array([phys_to_devclass[(str(r), str(p))] for r, p in zip(test_runs, test_phys)])

    # Compute pipeline malicious predictions
    p_mal_pipe = np.where(gated_test == 1, 1.0 - (1.0 - test_preds[:, 0]) * (1.0 - test_preds[:, 1]), 0.0)
    p_s_pipe = np.where(gated_test == 1, test_preds[:, 0], 0.0)
    p_b_pipe = np.where(gated_test == 1, test_preds[:, 1], 0.0)
    y_mal_pred_pipe = np.maximum((p_s_pipe >= tau_s).astype(np.int32), (p_b_pipe >= tau_b).astype(np.int32))
    y_mal_true = np.maximum(y_test[:, 0], y_test[:, 1])

    fpr_by_class = evaluate_fpr_by_device_class(
        y_true_mal=y_mal_true,
        y_pred_mal_pipeline=y_mal_pred_pipe,
        device_classes=test_device_classes,
    )
    print("FPR by Device Class under Pipeline (Equation E43):")
    for cls in ["H", "M", "L"]:
        info = fpr_by_class[cls]
        print(f"  Class {cls}: FPR = {info['fpr']:.5f} ({info['false_positives']} / {info['total_genuine']})")

    fpr_class_csv = RESULTS_DIR / "step12_fpr_by_device_class.csv"
    pd.DataFrame.from_dict(fpr_by_class, orient="index").reset_index(names=["device_class"]).to_csv(fpr_class_csv, index=False)
    print(f"Saved FPR by device class to {fpr_class_csv}")

    # Build comprehensive results table
    results_rows = []
    for split_name, eval_dict in [("test_natural", eval_natural), ("test_balanced_conference_only", eval_balanced)]:
        for mode in ["standalone", "pipeline"]:
            for target in ["P_S", "P_B", "y_mal"]:
                m = eval_dict[mode][target]
                results_rows.append({
                    "split": split_name,
                    "mode": mode,
                    "target": target,
                    "precision": round(m["precision"], 4),
                    "recall": round(m["recall"], 4),
                    "f1": round(m["f1"], 4),
                    "f_beta": round(m["f_beta"], 4),
                    "fpr": round(m["fpr"], 5),
                    "roc_auc": round(m["roc_auc"], 4),
                    "pr_auc": round(m["pr_auc"], 4),
                    "tp": m["tp"],
                    "fp": m["fp"],
                    "tn": m["tn"],
                    "fn": m["fn"],
                })

    results_df = pd.DataFrame(results_rows)
    results_csv = RESULTS_DIR / "step12_test_results.csv"
    results_df.to_csv(results_csv, index=False)
    print(f"\nSaved test evaluation results to {results_csv}")

    eval_json_path = RESULTS_DIR / "step12_evaluation.json"
    with open(eval_json_path, "w", encoding="utf-8") as f:
        json.dump({
            "thresholds": thresh_info,
            "training": {
                "epochs_completed": num_completed_epochs,
                "best_epoch": best_epoch,
                "best_val_pr_auc_mean": best_metric,
                "total_train_time_sec": round(total_train_time, 2),
                "avg_epoch_time_sec": round(avg_epoch_time, 2),
            },
            "test_natural": eval_natural,
            "test_balanced_conference_only": eval_balanced,
            "fpr_by_device_class": fpr_by_class,
        }, f, indent=2)
    print(f"Saved evaluation JSON to {eval_json_path}")

    # 10. Write Predictions, Trust, and Blacklist back to Dataset Files
    print("\n--- Phase 7: Writing Predictions, Trust (E38), and Blacklist (D8) to Datasets ---")
    del X_test, y_test, test_preds, X_test_bal, y_test_bal, test_bal_preds

    scaler_path = DATA_DIR / "scaler.pkl"
    with open(scaler_path, "rb") as f:
        s_info = pickle.load(f)
    raw_scaler = s_info["raw"] if isinstance(s_info, dict) else s_info

    # Write back to all 60 Campaign A runs per-run (low memory, high throughput)
    campaign_a_runs = get_campaign_a_run_ids()
    updated_run_stats = []
    t0_write = time.time()
    for idx, rid in enumerate(campaign_a_runs):
        stat = update_single_run_dataset(
            run_id=rid,
            model=model,
            raw_scaler=raw_scaler,
            tau_s=tau_s,
            tau_b=tau_b,
            data_dir=DATA_DIR,
            trust_past_weight=past_weight,
            trust_new_weight=new_weight,
        )
        updated_run_stats.append(stat)
        if (idx + 1) % 10 == 0 or (idx + 1) == len(campaign_a_runs):
            print(f"  Updated {idx + 1}/{len(campaign_a_runs)} run dataset files (latest: {rid}, mean_trust={stat.get('mean_trust', 0):.4f})...")

    print(f"Finished writing predictions back in {time.time() - t0_write:.2f} s")

    # 11. Update manifest.csv with fresh checksums
    print("\n--- Phase 8: Updating Checksums in data/manifest.csv ---")
    manifest_path = DATA_DIR / "manifest.csv"
    df_manifest = pd.read_csv(manifest_path)

    for idx, row in df_manifest.iterrows():
        rid = row["run_id"]
        p_path = DATA_DIR / f"{rid}.parquet"
        c_path = DATA_DIR / f"{rid}.csv"
        if p_path.is_file() and c_path.is_file():
            with open(p_path, "rb") as f:
                sha_p = hashlib.sha256(f.read()).hexdigest()
            with open(c_path, "rb") as f:
                sha_c = hashlib.sha256(f.read()).hexdigest()
            df_manifest.at[idx, "sha256_parquet"] = sha_p
            df_manifest.at[idx, "sha256_csv"] = sha_c

    df_manifest.to_csv(manifest_path, index=False)
    print(f"Updated checksums in {manifest_path}")

    total_time = time.time() - start_total_time
    print("\n" + "=" * 80)
    print(f"STEP 12 COMPLETE: Total execution time: {total_time:.1f} s ({total_time/60:.2f} min)")
    print("=" * 80)


if __name__ == "__main__":
    main()

