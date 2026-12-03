"""Data Dictionary Generator and Schema Definitions for VANET C1+C2 Project.

Specification:
- docs/ANTIGRAVITY_PROMPT.md: Section 5A.2 (13 base raw features), Section 5A.3 (10 base Layer-1 columns)
- docs/VANET_C1C2_Implementation_Guide.md: Step 10 (The columns table, lines 1630-1674)

Roles:
- "meta": Identification, timing, grouping and split metadata (never model input)
- "ground_truth": True simulation states for labeling and evaluation only (never model input)
- "target": Prediction targets for supervised models
- "model_input": Input features for machine learning models (23 base or 29 full)
- "evaluation_only": Analysis metrics, intermediate scores, or ablation signals
- "gating": Decision thresholds and flags for Layer-1 / Layer-2 gating
- "prediction": Model predictions and trust state
"""

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional
import pandas as pd


@dataclass
class ColumnDef:
    name: str
    group: str
    meaning: str
    formula: str
    role: str
    unit: str
    valid_range: str
    is_base_input: bool = False
    is_full_input: bool = False


# Complete dictionary specifications
DATA_COLUMNS: List[ColumnDef] = [
    # -------------------------------------------------------------------------
    # 1. Identification / Metadata (never model input)
    # -------------------------------------------------------------------------
    ColumnDef(
        name="run_id",
        group="Identification",
        meaning="Unique simulation run identifier encoding settings",
        formula="s{seed}_n{N}_r{rho}_m{mix}_a{scenario}_p{p}",
        role="meta",
        unit="string",
        valid_range="text",
    ),
    ColumnDef(
        name="seed",
        group="Identification",
        meaning="Simulation random seed (1 to 10)",
        formula="config.simulation.seeds",
        role="meta",
        unit="integer",
        valid_range="[1, 10]",
    ),
    ColumnDef(
        name="N",
        group="Identification",
        meaning="Target network vehicle density",
        formula="config.simulation.n_values",
        role="meta",
        unit="count",
        valid_range="[50, 300]",
    ),
    ColumnDef(
        name="rho",
        group="Identification",
        meaning="Attacker ratio (share of compromised vehicles)",
        formula="config.attackers.rho_values",
        role="meta",
        unit="ratio",
        valid_range="[0.05, 0.30]",
    ),
    ColumnDef(
        name="mix_id",
        group="Identification",
        meaning="Hardware device mix identifier",
        formula="Mix-0 | Mix-1 | Mix-2",
        role="meta",
        unit="string",
        valid_range="Mix-0, Mix-1, Mix-2",
    ),
    ColumnDef(
        name="t",
        group="Identification",
        meaning="Simulation timestamp of the beacon event",
        formula="simTime() in seconds",
        role="meta",
        unit="s",
        valid_range="[60.0, 600.0]",
    ),
    ColumnDef(
        name="pos_time",
        group="Identification",
        meaning="SUMO mobility sample time of the claimed position",
        formula="last TraCI position update timestamp",
        role="meta",
        unit="s",
        valid_range="[0.0, 600.0]",
    ),
    ColumnDef(
        name="seq_num",
        group="Identification",
        meaning="Sequential beacon sequence number emitted by vehicle",
        formula="0, 1, 2, ...",
        role="meta",
        unit="integer",
        valid_range="[0, inf)",
    ),
    ColumnDef(
        name="phys_id",
        group="Identification",
        meaning="Physical vehicle identifier (unique hardware radio)",
        formula="SUMO vehicle ID / physical node ID",
        role="meta",
        unit="string",
        valid_range="alphanumeric",
    ),
    ColumnDef(
        name="identity_id",
        group="Identification",
        meaning="Beacon pseudonym identity (k per physical vehicle for Sybil)",
        formula="Pseudonym assigned by CA",
        role="meta",
        unit="string",
        valid_range="alphanumeric",
    ),
    ColumnDef(
        name="rsu_id",
        group="Identification",
        meaning="Serving roadside unit ID that received the beacon best",
        formula="arg min distance or best RSSI among RSUs {0, 1, 2}",
        role="meta",
        unit="integer",
        valid_range="{0, 1, 2}",
    ),
    ColumnDef(
        name="warmup_flag",
        group="Identification",
        meaning="Flag for first beacon of an identity or warmup period (excluded from windows)",
        formula="1 if previous beacon missing or t < 60s else 0",
        role="meta",
        unit="binary",
        valid_range="{0, 1}",
    ),

    # -------------------------------------------------------------------------
    # 2. Ground Truth (strictly separate; never model input)
    # -------------------------------------------------------------------------
    ColumnDef(
        name="scenario",
        group="Ground truth",
        meaning="True threat scenario active for this vehicle",
        formula="S0 (Honest) | S1 (Sybil) | S2 (Black-hole) | S3 (Sybil+Black-hole)",
        role="ground_truth",
        unit="string",
        valid_range="S0, S1, S2, S3",
    ),
    ColumnDef(
        name="k_v",
        group="Ground truth",
        meaning="True number of simultaneous identities used by the physical vehicle",
        formula="1 for honest, {2, 3, 5} for Sybil",
        role="ground_truth",
        unit="count",
        valid_range="{1, 2, 3, 5}",
    ),
    ColumnDef(
        name="p_drop",
        group="Ground truth",
        meaning="True packet drop probability of physical vehicle",
        formula="0.0 for honest, {0.3, 0.5, 0.7, 1.0} for black-hole/gray-hole",
        role="ground_truth",
        unit="probability",
        valid_range="[0.0, 1.0]",
    ),
    ColumnDef(
        name="device_class_true",
        group="Ground truth",
        meaning="True hardware capability class of physical OBU",
        formula="H | M | L",
        role="ground_truth",
        unit="string",
        valid_range="H, M, L",
    ),
    ColumnDef(
        name="true_speed_factor",
        group="Ground truth",
        meaning="True hidden compute speed factor of vehicle OBU",
        formula="s_v = s_cls * (1 + delta_dev), delta_dev ~ N(0, sigma_dev^2)",
        role="ground_truth",
        unit="float",
        valid_range="[0.1, 1.5]",
    ),
    ColumnDef(
        name="err_v",
        group="Ground truth",
        meaning="Relative hardware speed estimation error (evaluation only)",
        formula="(s_hat_v - s_v) / s_v",
        role="ground_truth",
        unit="ratio",
        valid_range="[-1.0, 1.0]",
    ),
    ColumnDef(
        name="busy_calibrating",
        group="Ground truth",
        meaning="Flag: vehicle was busy calibrating when regular puzzle was issued (evaluation only)",
        formula="1 if vehicle calibrating at t_send else 0",
        role="ground_truth",
        unit="binary",
        valid_range="{0, 1}",
    ),

    # -------------------------------------------------------------------------
    # 3. Target Labels (Supervised targets)
    # -------------------------------------------------------------------------
    ColumnDef(
        name="y_sybil",
        group="Labels",
        meaning="Binary label: identity belongs to a Sybil attacker (k_v > 1)",
        formula="1 if k_v > 1 else 0",
        role="target",
        unit="binary",
        valid_range="{0, 1}",
    ),
    ColumnDef(
        name="y_bh",
        group="Labels",
        meaning="Binary label: identity belongs to a packet-dropping attacker (p_drop > 0)",
        formula="1 if p_drop > 0 else 0",
        role="target",
        unit="binary",
        valid_range="{0, 1}",
    ),
    ColumnDef(
        name="y_mal",
        group="Labels",
        meaning="Binary label: identity is malicious (Sybil or Black-hole)",
        formula="y_sybil | y_bh",
        role="target",
        unit="binary",
        valid_range="{0, 1}",
    ),

    # -------------------------------------------------------------------------
    # 4. Base Raw Mobility and Radio Features (13 features - Section 5A.2)
    # -------------------------------------------------------------------------
    ColumnDef(
        name="claimed_x",
        group="Base raw features",
        meaning="x coordinate of claimed position in beacon (SUMO frame)",
        formula="Beacon payload x (SUMO frame)",
        role="model_input",
        unit="m",
        valid_range="[0.0, 1500.0]",
        is_base_input=True,
        is_full_input=True,
    ),
    ColumnDef(
        name="claimed_y",
        group="Base raw features",
        meaning="y coordinate of claimed position in beacon (SUMO frame)",
        formula="Beacon payload y (SUMO frame)",
        role="model_input",
        unit="m",
        valid_range="[0.0, 1500.0]",
        is_base_input=True,
        is_full_input=True,
    ),
    ColumnDef(
        name="claimed_speed",
        group="Base raw features",
        meaning="Speed claimed in the beacon",
        formula="Beacon payload speed",
        role="model_input",
        unit="m/s",
        valid_range="[0.0, 20.0]",
        is_base_input=True,
        is_full_input=True,
    ),
    ColumnDef(
        name="claimed_accel",
        group="Base raw features",
        meaning="Estimated acceleration from consecutive claimed speeds",
        formula="(claimed_speed(t) - claimed_speed(t_prev)) / Delta_t",
        role="model_input",
        unit="m/s^2",
        valid_range="[-10.0, 10.0]",
        is_base_input=True,
        is_full_input=True,
    ),
    ColumnDef(
        name="claimed_heading",
        group="Base raw features",
        meaning="Heading claimed in the beacon",
        formula="Beacon payload heading (0 to 360 degrees)",
        role="model_input",
        unit="degrees",
        valid_range="[0.0, 360.0]",
        is_base_input=True,
        is_full_input=True,
    ),
    ColumnDef(
        name="dist_to_rsu",
        group="Base raw features",
        meaning="Euclidean distance from claimed position to nearest RSU in SUMO frame (Defect X1)",
        formula="min_{r in {0,1,2}} sqrt((claimed_x - x_r)^2 + (claimed_y - y_r)^2)",
        role="model_input",
        unit="m",
        valid_range="[0.0, 1500.0]",
        is_base_input=True,
        is_full_input=True,
    ),
    ColumnDef(
        name="rssi_dbm",
        group="Base raw features",
        meaning="Received signal strength of beacon at best receiving RSU (Veins PHY)",
        formula="Veins Decider80211p reception power in dBm",
        role="model_input",
        unit="dBm",
        valid_range="[-110.0, -20.0]",
        is_base_input=True,
        is_full_input=True,
    ),
    ColumnDef(
        name="beacon_interval",
        group="Base raw features",
        meaning="Time elapsed since this identity's previous beacon was received",
        formula="t - t_prev",
        role="model_input",
        unit="s",
        valid_range="[0.5, 2.0]",
        is_base_input=True,
        is_full_input=True,
    ),
    ColumnDef(
        name="pos_jump",
        group="Base raw features",
        meaning="Euclidean distance between this and previous claimed position",
        formula="sqrt((claimed_x - claimed_x_prev)^2 + (claimed_y - claimed_y_prev)^2)",
        role="model_input",
        unit="m",
        valid_range="[0.0, 50.0]",
        is_base_input=True,
        is_full_input=True,
    ),
    ColumnDef(
        name="heading_change",
        group="Base raw features",
        meaning="Absolute change of claimed heading since previous beacon wrapped to [0, 180]",
        formula="|claimed_heading - claimed_heading_prev| wrapped to [0, 180]",
        role="model_input",
        unit="degrees",
        valid_range="[0.0, 180.0]",
        is_base_input=True,
        is_full_input=True,
    ),
    ColumnDef(
        name="neighbor_count",
        group="Base raw features",
        meaning="Distinct identities heard in RSU area in last 1 s within 300 m of claimed position",
        formula="count(distinct identities in RSU within 300 m in past 1 s)",
        role="model_input",
        unit="count",
        valid_range="[0, 300]",
        is_base_input=True,
        is_full_input=True,
    ),
    ColumnDef(
        name="rsu_density",
        group="Base raw features",
        meaning="Normalized identity count heard in serving RSU area in last 1 s (D_n of E3)",
        formula="identities_in_rsu_1s / N_max (N_max = 300)",
        role="model_input",
        unit="ratio",
        valid_range="[0.0, 1.0]",
        is_base_input=True,
        is_full_input=True,
    ),
    ColumnDef(
        name="mean_area_speed",
        group="Base raw features",
        meaning="Mean claimed speed in serving RSU area in last 1 s normalized by v_max (S_n of E3)",
        formula="mean(claimed_speed in RSU 1s) / v_max (v_max = 13.9 m/s)",
        role="model_input",
        unit="ratio",
        valid_range="[0.0, 1.0]",
        is_base_input=True,
        is_full_input=True,
    ),

    # -------------------------------------------------------------------------
    # 5. Base Layer-1 Columns (10 features - Section 5A.3)
    # -------------------------------------------------------------------------
    ColumnDef(
        name="vdf_score",
        group="Base Layer-1 columns",
        meaning="VDF category suspicion score under active method (E15, Defect X3)",
        formula="clip(D_i - delta_i, 0, 1) where D_i = |Ta - Te| / (Te + eps)",
        role="model_input",
        unit="score",
        valid_range="[0.0, 1.0]",
        is_base_input=True,
        is_full_input=True,
    ),
    ColumnDef(
        name="spatial_score",
        group="Base Layer-1 columns",
        meaning="Kinematic consistency suspicion score (Equation E18)",
        formula="clip(|D_obs - V_avg * Delta_t| / (V_avg * Delta_t + eps), 0, 1)",
        role="model_input",
        unit="score",
        valid_range="[0.0, 1.0]",
        is_base_input=True,
        is_full_input=True,
    ),
    ColumnDef(
        name="temporal_score",
        group="Base Layer-1 columns",
        meaning="Temporal beacon interval jitter score (Equation E19)",
        formula="std(Delta_b_1..W) / mean(Delta_b_1..W)",
        role="model_input",
        unit="score",
        valid_range="[0.0, 5.0]",
        is_base_input=True,
        is_full_input=True,
    ),
    ColumnDef(
        name="history_score",
        group="Base Layer-1 columns",
        meaning="Cumulative alarm history score (Equation E20)",
        formula="1 - exp(-lambda * h_i)",
        role="model_input",
        unit="score",
        valid_range="[0.0, 1.0]",
        is_base_input=True,
        is_full_input=True,
    ),
    ColumnDef(
        name="w_vdf",
        group="Base Layer-1 columns",
        meaning="Softmax fusion weight for VDF category at time t (Equation E22)",
        formula="exp(C_vdf - C_max) / sum_g exp(C_g - C_max)",
        role="model_input",
        unit="weight",
        valid_range="[0.0, 1.0]",
        is_base_input=True,
        is_full_input=True,
    ),
    ColumnDef(
        name="w_spatial",
        group="Base Layer-1 columns",
        meaning="Softmax fusion weight for Spatial category at time t (Equation E22)",
        formula="exp(C_spatial - C_max) / sum_g exp(C_g - C_max)",
        role="model_input",
        unit="weight",
        valid_range="[0.0, 1.0]",
        is_base_input=True,
        is_full_input=True,
    ),
    ColumnDef(
        name="w_temporal",
        group="Base Layer-1 columns",
        meaning="Softmax fusion weight for Temporal category at time t (Equation E22)",
        formula="exp(C_temporal - C_max) / sum_g exp(C_g - C_max)",
        role="model_input",
        unit="weight",
        valid_range="[0.0, 1.0]",
        is_base_input=True,
        is_full_input=True,
    ),
    ColumnDef(
        name="w_history",
        group="Base Layer-1 columns",
        meaning="Softmax fusion weight for History category at time t (Equation E22)",
        formula="exp(C_history - C_max) / sum_g exp(C_g - C_max)",
        role="model_input",
        unit="weight",
        valid_range="[0.0, 1.0]",
        is_base_input=True,
        is_full_input=True,
    ),
    ColumnDef(
        name="ss",
        group="Base Layer-1 columns",
        meaning="Multi-factor fused suspicion score (Equation E23)",
        formula="sum_g w_g * S_g",
        role="model_input",
        unit="score",
        valid_range="[0.0, 1.0]",
        is_base_input=True,
        is_full_input=True,
    ),
    ColumnDef(
        name="ss_margin",
        group="Base Layer-1 columns",
        meaning="Margin of suspicion score relative to moving threshold (Equation E24)",
        formula="ss - T_ss (using past values only)",
        role="model_input",
        unit="margin",
        valid_range="[-1.0, 1.0]",
        is_base_input=True,
        is_full_input=True,
    ),

    # -------------------------------------------------------------------------
    # 6. New C1 and C2 Inputs (6 features - Step 10 & Section 5A.3)
    # -------------------------------------------------------------------------
    ColumnDef(
        name="vdf_q",
        group="New inputs (6)",
        meaning="VDF solve slowdown ratio relative to expected time (Equation E16)",
        formula="Ta_i / (Te_i + eps)",
        role="model_input",
        unit="ratio",
        valid_range="[0.0, 10.0]",
        is_base_input=False,
        is_full_input=True,
    ),
    ColumnDef(
        name="fw_n_obs",
        group="New inputs (6)",
        meaning="Forwarding observation count handed to identity in window W_f (Equation E25)",
        formula="count(packets sent to identity j as next hop in (t - W_f, t])",
        role="model_input",
        unit="count",
        valid_range="[0, 100]",
        is_base_input=False,
        is_full_input=True,
    ),
    ColumnDef(
        name="fw_FR",
        group="New inputs (6)",
        meaning="Bayesian empirical packet forwarding ratio (Equation E26)",
        formula="(f_j + alpha) / (n_j + alpha + beta)",
        role="model_input",
        unit="ratio",
        valid_range="[0.0, 1.0]",
        is_base_input=False,
        is_full_input=True,
    ),
    ColumnDef(
        name="fw_phat",
        group="New inputs (6)",
        meaning="Link-quality adjusted estimated packet drop probability (Equation E28)",
        formula="clip(1 - FR_j / FRexp_j, 0, 1)",
        role="model_input",
        unit="probability",
        valid_range="[0.0, 1.0]",
        is_base_input=False,
        is_full_input=True,
    ),
    ColumnDef(
        name="fw_BR",
        group="New inputs (6)",
        meaning="Burst drop ratio of consecutive unforwarded packets (Equation E31)",
        formula="Lmax_j / (n_j + eps)",
        role="model_input",
        unit="ratio",
        valid_range="[0.0, 1.0]",
        is_base_input=False,
        is_full_input=True,
    ),
    ColumnDef(
        name="fw_DD",
        group="New inputs (6)",
        meaning="Relay delay deviation relative to area median delay (Equation E32)",
        formula="clip(|d_bar_j - d_tilde| / (d_tilde + eps), 0, 1)",
        role="model_input",
        unit="deviation",
        valid_range="[0.0, 1.0]",
        is_base_input=False,
        is_full_input=True,
    ),

    # -------------------------------------------------------------------------
    # 7. C1 Analysis Columns (Evaluation only)
    # -------------------------------------------------------------------------
    ColumnDef(
        name="vdf_Te_FIX",
        group="C1 analysis",
        meaning="Expected solve time under Fixed reference method (FIX)",
        formula="t_ref * T",
        role="evaluation_only",
        unit="s",
        valid_range="[0.0, 0.5]",
    ),
    ColumnDef(
        name="vdf_Te_CLS",
        group="C1 analysis",
        meaning="Expected solve time under Class-based profile method (CLS)",
        formula="(t_ref / s_cls) * T",
        role="evaluation_only",
        unit="s",
        valid_range="[0.0, 1.0]",
    ),
    ColumnDef(
        name="vdf_Te_CAL",
        group="C1 analysis",
        meaning="Expected solve time under Continuous calibration method (CAL)",
        formula="a_v * T + r_v",
        role="evaluation_only",
        unit="s",
        valid_range="[0.0, 1.0]",
    ),
    ColumnDef(
        name="vdf_Te_ORC",
        group="C1 analysis",
        meaning="Expected solve time under Oracle benchmark method (ORC)",
        formula="(t_ref / s_v) * T + R_true",
        role="evaluation_only",
        unit="s",
        valid_range="[0.0, 1.0]",
    ),
    ColumnDef(
        name="vdf_score_FIX",
        group="C1 analysis",
        meaning="VDF suspicion score under FIX method",
        formula="clip(D_FIX - delta_FIX, 0, 1)",
        role="evaluation_only",
        unit="score",
        valid_range="[0.0, 1.0]",
    ),
    ColumnDef(
        name="vdf_score_CLS",
        group="C1 analysis",
        meaning="VDF suspicion score under CLS method",
        formula="clip(D_CLS - delta_CLS, 0, 1)",
        role="evaluation_only",
        unit="score",
        valid_range="[0.0, 1.0]",
    ),
    ColumnDef(
        name="vdf_score_CAL",
        group="C1 analysis",
        meaning="VDF suspicion score under CAL method",
        formula="clip(D_CAL - delta_CAL, 0, 1)",
        role="evaluation_only",
        unit="score",
        valid_range="[0.0, 1.0]",
    ),
    ColumnDef(
        name="vdf_score_ORC",
        group="C1 analysis",
        meaning="VDF suspicion score under ORC method",
        formula="clip(D_ORC - delta_ORC, 0, 1)",
        role="evaluation_only",
        unit="score",
        valid_range="[0.0, 1.0]",
    ),
    ColumnDef(
        name="a_v",
        group="C1 analysis",
        meaning="Estimated calibration slope (time per modular squaring)",
        formula="Ordinary least squares slope from calibration puzzles (Equation E8)",
        role="evaluation_only",
        unit="s/squaring",
        valid_range="[1e-6, 1e-4]",
    ),
    ColumnDef(
        name="r_v",
        group="C1 analysis",
        meaning="Estimated calibration intercept (network round-trip time)",
        formula="Ordinary least squares intercept from calibration puzzles",
        role="evaluation_only",
        unit="s",
        valid_range="[0.0, 0.5]",
    ),
    ColumnDef(
        name="sigma_v",
        group="C1 analysis",
        meaning="Calibration residual standard deviation (noise spread)",
        formula="Standard deviation of residuals from calibration fit",
        role="evaluation_only",
        unit="s",
        valid_range="[0.0, 0.1]",
    ),
    ColumnDef(
        name="s_hat",
        group="C1 analysis",
        meaning="Estimated speed factor derived from calibration slope (Equation E9)",
        formula="t_ref / a_v",
        role="evaluation_only",
        unit="float",
        valid_range="[0.1, 2.0]",
    ),
    ColumnDef(
        name="profile_ok",
        group="C1 analysis",
        meaning="Binary flag indicating whether calibration profile meets quality criteria",
        formula="1 if R^2 > 0.95 and r_v in [0, 0.5s] else 0",
        role="evaluation_only",
        unit="binary",
        valid_range="{0, 1}",
    ),
    ColumnDef(
        name="profile_drift",
        group="C1 analysis",
        meaning="Relative drift between recalibration and initial profile",
        formula="|a_new - a_v| / a_v",
        role="evaluation_only",
        unit="ratio",
        valid_range="[0.0, 2.0]",
    ),
    ColumnDef(
        name="vdf_missing",
        group="C1 analysis",
        meaning="Binary indicator of missing or timed-out VDF response",
        formula="1 if response not received within timeout else 0",
        role="evaluation_only",
        unit="binary",
        valid_range="{0, 1}",
    ),

    # -------------------------------------------------------------------------
    # 8. C2 Analysis Columns (Gating and routing; not model inputs)
    # -------------------------------------------------------------------------
    ColumnDef(
        name="bh_score",
        group="C2 analysis",
        meaning="Composite black-hole suspicion score (Equation E30)",
        formula="w_j * fw_phat",
        role="gating",
        unit="score",
        valid_range="[0.0, 1.0]",
    ),
    ColumnDef(
        name="t_bh",
        group="C2 analysis",
        meaning="Moving decision threshold for black-hole suspicion (Equation E33)",
        formula="clip(median(B_BH) + 1.0 * MAD(B_BH), 0.20, 0.80)",
        role="gating",
        unit="threshold",
        valid_range="[0.20, 0.80]",
    ),
    ColumnDef(
        name="flag_bh",
        group="C2 analysis",
        meaning="Black-hole suspicion alarm flag for Layer-2 gating",
        formula="1 if bh_score > t_bh else 0",
        role="gating",
        unit="binary",
        valid_range="{0, 1}",
    ),
    ColumnDef(
        name="t_ss",
        group="C2 analysis",
        meaning="Moving decision threshold for multi-factor suspicion score (Equation E24)",
        formula="clip(median(B_SS) + 1.0 * MAD(B_SS), 0.20, 0.80)",
        role="gating",
        unit="threshold",
        valid_range="[0.20, 0.80]",
    ),
    ColumnDef(
        name="flag_ss",
        group="C2 analysis",
        meaning="Multi-factor suspicion alarm flag for Layer-2 gating (Equation E34)",
        formula="1 if ss > t_ss else 0",
        role="gating",
        unit="binary",
        valid_range="{0, 1}",
    ),

    # -------------------------------------------------------------------------
    # 9. Model Predictions and Trust State (Filled in Step 12 & Step 13)
    # -------------------------------------------------------------------------
    ColumnDef(
        name="P_S",
        group="Predictions",
        meaning="CNN-LSTM predicted probability of being a Sybil attacker",
        formula="Sigmoid output 1 of CNN-LSTM detector",
        role="prediction",
        unit="probability",
        valid_range="[0.0, 1.0]",
    ),
    ColumnDef(
        name="P_B",
        group="Predictions",
        meaning="CNN-LSTM predicted probability of being a Black-hole attacker",
        formula="Sigmoid output 2 of CNN-LSTM detector",
        role="prediction",
        unit="probability",
        valid_range="[0.0, 1.0]",
    ),
    ColumnDef(
        name="P_mal",
        group="Predictions",
        meaning="Combined malicious probability (Equation E37)",
        formula="1 - (1 - P_S) * (1 - P_B)",
        role="prediction",
        unit="probability",
        valid_range="[0.0, 1.0]",
    ),
    ColumnDef(
        name="trust",
        group="Predictions",
        meaning="Dynamically updated trust score (Equation E38)",
        formula="Trust(t+1) = 0.7 * Trust(t) + 0.3 * (1 - P_mal)",
        role="prediction",
        unit="score",
        valid_range="[0.0, 1.0]",
    ),
    ColumnDef(
        name="blacklisted",
        group="Predictions",
        meaning="Blacklist status flag under D12.1 (candidate dropped from routing)",
        formula="1 from first beacon where trust < theta (theta from models/thresholds.json) else 0",
        role="prediction",
        unit="binary",
        valid_range="{0, 1}",
    ),
    ColumnDef(
        name="blacklisted_d8",
        group="Predictions",
        meaning="Guide D8 single-window blacklist flag (evaluation baseline)",
        formula="1 if (P_S >= tau_S or P_B >= tau_B) observed in any previous or current window else 0",
        role="evaluation_only",
        unit="binary",
        valid_range="{0, 1}",
    ),
]


def get_column_definitions() -> List[ColumnDef]:
    """Return all registered column definitions."""
    return list(DATA_COLUMNS)


def get_base_raw_features() -> List[str]:
    """Return the 13 base raw mobility and radio feature names (Section 5A.2)."""
    return [col.name for col in DATA_COLUMNS if col.group == "Base raw features"]


def get_base_layer1_columns() -> List[str]:
    """Return the 10 base Layer-1 column names (Section 5A.3)."""
    return [col.name for col in DATA_COLUMNS if col.group == "Base Layer-1 columns"]


def get_base_23_columns() -> List[str]:
    """Return the 23 base columns for the V0 model (13 raw + 10 Layer-1)."""
    raw = get_base_raw_features()
    l1 = get_base_layer1_columns()
    assert len(raw) == 13, f"Expected 13 raw features, got {len(raw)}"
    assert len(l1) == 10, f"Expected 10 Layer-1 columns, got {len(l1)}"
    return raw + l1


def get_new_6_inputs() -> List[str]:
    """Return the 6 new C1 and C2 input column names (Step 10)."""
    return [col.name for col in DATA_COLUMNS if col.group == "New inputs (6)"]


def get_full_29_inputs() -> List[str]:
    """Return the complete 29 model input feature names (23 base + 6 new)."""
    base = get_base_23_columns()
    new6 = get_new_6_inputs()
    assert len(new6) == 6, f"Expected 6 new inputs, got {len(new6)}"
    return base + new6


def get_ground_truth_columns() -> List[str]:
    """Return ground truth column names (must NEVER be model inputs)."""
    return [col.name for col in DATA_COLUMNS if col.role == "ground_truth"]


def to_dataframe() -> pd.DataFrame:
    """Convert column definitions into a pandas DataFrame."""
    records = []
    for col in DATA_COLUMNS:
        records.append({
            "name": col.name,
            "group": col.group,
            "meaning": col.meaning,
            "formula": col.formula,
            "role": col.role,
            "unit": col.unit,
            "range": col.valid_range,
        })
    return pd.DataFrame(records)


def generate_data_dictionary(output_csv_path: Optional[Path] = None) -> pd.DataFrame:
    """Generate the data dictionary CSV and write to docs/data_dictionary.csv (and optional path)."""
    df = to_dataframe()
    default_doc_path = Path("docs/data_dictionary.csv")
    default_doc_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(default_doc_path, index=False)

    if output_csv_path is not None:
        out_p = Path(output_csv_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out_p, index=False)

    return df


if __name__ == "__main__":
    generated_df = generate_data_dictionary(Path("data/data_dictionary.csv"))
    print(f"Generated data dictionary with {len(generated_df)} columns.")
    print(f"Base 23 columns: {len(get_base_23_columns())}")
    print(f"Full 29 inputs: {len(get_full_29_inputs())}")
    print(f"Saved to docs/data_dictionary.csv and data/data_dictionary.csv")
