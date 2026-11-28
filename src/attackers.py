"""Vehicle, Identity, and Attacker Generator for VANET C1+C2 Project.

Specification:
- Guide Step 3: Create vehicles, identities and attackers
- Guide Part 1.5: Threat scenarios S0 to S3 and ground truth labels (y_sybil, y_bh, y_mal)
- Prompt Section 5A & User Request:
  - rho applies to all physical vehicles inserted in the run: n_att = round(rho * N_inserted)
  - Opaque random pseudonyms with identical format for genuine and attacking vehicles
  - Sybil identities k in {2, 3, 5}
  - Attackers draw device class and true speed factor from the same fleet mix as genuine vehicles
"""

from pathlib import Path
import json
import xml.etree.ElementTree as ET
from typing import Dict, List, Optional, Tuple
import numpy as np
import pandas as pd

from src.hardware_model import assign_device_classes_and_speeds, MIX_SHARES

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_SCENARIO_SHARES = {"S1": 0.25, "S2": 0.25, "S3": 0.50}
DEFAULT_K_VALUES = [2, 3, 5]
DEFAULT_P_VALUES = [0.3, 0.5, 0.7, 1.0]


def get_inserted_vehicle_ids(route_file: Path) -> List[str]:
    """Parse a SUMO .rou.xml file to extract all physical vehicle IDs in insertion order."""
    tree = ET.parse(route_file)
    root = tree.getroot()
    return [v.get("id") for v in root.findall("vehicle")]


def generate_opaque_pseudonym(rng: np.random.Generator) -> str:
    """Generate an opaque random pseudonym ID (e.g. ps_a8f102c4).

    Identical format for both genuine and attacking identities so that no
    identity string reveals the vehicle, attacker type, or k.
    """
    hex_val = f"{rng.integers(0, 0xFFFFFFFF):08x}"
    return f"ps_{hex_val}"


def create_attackers_roster(
    route_file: Path,
    rho: float = 0.20,
    scenario_mode: str = "mixed",
    scenario_shares: Optional[Dict[str, float]] = None,
    k_values: Optional[List[int]] = None,
    p_values: Optional[List[float]] = None,
    mix: str = "Mix-1",
    seed: int = 1,
    sigma_dev: float = 0.10,
    sandbag_factor: float = 1.0,
) -> pd.DataFrame:
    """Create the full physical vehicle, pseudonym identity, and attacker roster for a simulation run.

    Returns:
        pd.DataFrame with columns:
            phys_id, identity_ids, k, scenario, p, device_class, true_speed_factor, y_sybil, y_bh, y_mal
    """
    if scenario_shares is None:
        scenario_shares = DEFAULT_SCENARIO_SHARES
    if k_values is None:
        k_values = DEFAULT_K_VALUES
    if p_values is None:
        p_values = DEFAULT_P_VALUES

    phys_ids = get_inserted_vehicle_ids(route_file)
    n_inserted = len(phys_ids)
    n_att = int(round(rho * n_inserted))

    rng = np.random.default_rng(seed)

    # 1. Select attacking vehicles without replacement
    attacker_indices = set(rng.choice(n_inserted, size=n_att, replace=False))

    # 2. Draw hardware profiles for ALL vehicles from the chosen fleet mix
    df_hw = assign_device_classes_and_speeds(phys_ids, mix=mix, seed=seed, sigma_dev=sigma_dev)
    hw_map = {row["phys_id"]: (row["device_class_true"], row["true_speed_factor"]) for _, row in df_hw.iterrows()}

    # 3. Scenario distribution for attackers
    scenarios = ["S1", "S2", "S3"]
    probs = [scenario_shares[s] for s in scenarios]
    prob_sum = sum(probs)
    probs = [p / prob_sum for p in probs]

    used_pseudonyms = set()

    def get_unique_pseudonym() -> str:
        while True:
            pseudo = generate_opaque_pseudonym(rng)
            if pseudo not in used_pseudonyms:
                used_pseudonyms.add(pseudo)
                return pseudo

    records = []
    for idx, pid in enumerate(phys_ids):
        dev_class, true_speed = hw_map[pid]

        if idx in attacker_indices:
            # Attacking vehicle
            if scenario_mode == "mixed":
                scen = str(rng.choice(scenarios, p=probs))
            else:
                scen = scenario_mode

            # Assign k (Sybil identities)
            if scen in ("S1", "S3"):
                k = int(rng.choice(k_values))
            else:
                k = 1

            # Assign p (packet drop probability)
            if scen in ("S2", "S3"):
                p = float(rng.choice(p_values))
            else:
                p = 0.0

            # Derive ground truth labels per Guide Part 1.5
            y_sybil = 1 if k >= 2 else 0
            y_bh = 1 if p > 0.0 else 0
            y_mal = max(y_sybil, y_bh)
            sb = float(sandbag_factor) if (scen == "S1" or scenario_mode == "S1") else 1.0
        else:
            # Genuine vehicle (S0)
            scen = "S0"
            k = 1
            p = 0.0
            y_sybil = 0
            y_bh = 0
            y_mal = 0
            sb = 1.0

        # Generate k opaque pseudonyms
        identities = [get_unique_pseudonym() for _ in range(k)]
        identities_str = ";".join(identities)

        records.append({
            "phys_id": str(pid),
            "identity_ids": identities_str,
            "k": k,
            "scenario": scen,
            "p": round(p, 4),
            "device_class": dev_class,
            "true_speed_factor": round(true_speed, 6),
            "y_sybil": y_sybil,
            "y_bh": y_bh,
            "y_mal": y_mal,
            "sandbag_factor": round(sb, 2),
        })

    return pd.DataFrame(records)


def save_attackers_csv(df: pd.DataFrame, output_path: Path) -> None:
    """Save attackers dataframe to attackers.csv."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)


def save_attackers_json(df: pd.DataFrame, output_path: Path) -> None:
    """Save vehicle configuration lookup to JSON for OMNeT++ / Veins simulation."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    lookup = {}
    for _, row in df.iterrows():
        lookup[str(row["phys_id"])] = {
            "k": int(row["k"]),
            "scenario": str(row["scenario"]),
            "p": float(row["p"]),
            "identities": str(row["identity_ids"]).split(";"),
            "sandbag_factor": float(row.get("sandbag_factor", 1.0)),
        }
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(lookup, f, indent=2)

