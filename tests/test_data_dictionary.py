"""Unit tests for the Data Dictionary Generator and Schema Compliance.

Specification:
- Section 5A.2: 13 base raw features
- Section 5A.3: 10 base Layer-1 columns
- Guide Step 10: 6 new C1/C2 inputs, total F = 29 model inputs, ground truth separation.
"""

from pathlib import Path
import pandas as pd
import pytest
from src.data_dictionary import (
    DATA_COLUMNS,
    generate_data_dictionary,
    get_base_23_columns,
    get_base_layer1_columns,
    get_base_raw_features,
    get_full_29_inputs,
    get_ground_truth_columns,
    get_new_6_inputs,
    to_dataframe,
)


def test_base_raw_features_count_and_names():
    """Verify exactly 13 base raw features as specified in Prompt Section 5A.2."""
    raw = get_base_raw_features()
    expected_13 = [
        "claimed_x",
        "claimed_y",
        "claimed_speed",
        "claimed_accel",
        "claimed_heading",
        "dist_to_rsu",
        "rssi_dbm",
        "beacon_interval",
        "pos_jump",
        "heading_change",
        "neighbor_count",
        "rsu_density",
        "mean_area_speed",
    ]
    assert len(raw) == 13, f"Expected 13 base raw features, got {len(raw)}: {raw}"
    assert raw == expected_13, f"Base raw feature list mismatch: {raw}"


def test_base_layer1_columns_count_and_names():
    """Verify exactly 10 base Layer-1 columns as specified in Prompt Section 5A.3."""
    l1 = get_base_layer1_columns()
    expected_10 = [
        "vdf_score",
        "spatial_score",
        "temporal_score",
        "history_score",
        "w_vdf",
        "w_spatial",
        "w_temporal",
        "w_history",
        "ss",
        "ss_margin",
    ]
    assert len(l1) == 10, f"Expected 10 base Layer-1 columns, got {len(l1)}: {l1}"
    assert l1 == expected_10, f"Base Layer-1 column list mismatch: {l1}"


def test_base_23_columns():
    """Verify V0 base feature count equals 23 (13 raw + 10 Layer-1)."""
    base23 = get_base_23_columns()
    assert len(base23) == 23, f"Expected 23 base features, got {len(base23)}"
    assert len(set(base23)) == 23, "Duplicate feature names in base 23 columns"


def test_new_6_inputs():
    """Verify 6 new C1 and C2 inputs as specified in Guide Step 10."""
    new6 = get_new_6_inputs()
    expected_6 = [
        "vdf_q",
        "fw_n_obs",
        "fw_FR",
        "fw_phat",
        "fw_BR",
        "fw_DD",
    ]
    assert len(new6) == 6, f"Expected 6 new inputs, got {len(new6)}: {new6}"
    assert new6 == expected_6, f"New inputs mismatch: {new6}"


def test_full_29_inputs():
    """Verify full feature dimensionality F = 29 (23 base + 6 new)."""
    full29 = get_full_29_inputs()
    assert len(full29) == 29, f"Expected 29 full inputs, got {len(full29)}"
    assert len(set(full29)) == 29, "Duplicate feature names in full 29 inputs"


def test_ground_truth_isolation():
    """Verify ground truth columns have role 'ground_truth' and are never model inputs."""
    gt_cols = get_ground_truth_columns()
    assert len(gt_cols) >= 5, f"Expected at least 5 ground truth columns, got {len(gt_cols)}"
    assert "scenario" in gt_cols
    assert "k_v" in gt_cols
    assert "p_drop" in gt_cols
    assert "device_class_true" in gt_cols
    assert "true_speed_factor" in gt_cols

    full29 = get_full_29_inputs()
    for col in gt_cols:
        assert col not in full29, f"Ground truth column '{col}' leaked into model inputs!"


def test_meta_columns_exist():
    """Verify essential meta columns (rsu_id, warmup_flag, phys_id, etc.) exist with role 'meta'."""
    col_dict = {col.name: col for col in DATA_COLUMNS}
    assert "rsu_id" in col_dict, "rsu_id missing from schema"
    assert col_dict["rsu_id"].role == "meta"
    assert col_dict["rsu_id"].group == "Identification"

    assert "warmup_flag" in col_dict, "warmup_flag missing from schema"
    assert col_dict["warmup_flag"].role == "meta"
    assert col_dict["warmup_flag"].group == "Identification"

    assert "phys_id" in col_dict
    assert col_dict["phys_id"].role == "meta"


def test_csv_generation(tmp_path):
    """Test generating data_dictionary.csv and verify structure and content."""
    csv_file = tmp_path / "data_dictionary.csv"
    df = generate_data_dictionary(output_csv_path=csv_file)

    assert csv_file.is_file(), "Generated CSV file does not exist"
    loaded_df = pd.read_csv(csv_file)
    assert len(loaded_df) == len(DATA_COLUMNS)

    expected_headers = ["name", "group", "meaning", "formula", "role", "unit", "range"]
    assert list(loaded_df.columns) == expected_headers

    # Check that docs/data_dictionary.csv exists in the workspace
    doc_csv = Path("docs/data_dictionary.csv")
    assert doc_csv.is_file(), "docs/data_dictionary.csv was not generated"

