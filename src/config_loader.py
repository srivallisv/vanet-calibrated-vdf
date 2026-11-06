"""Configuration loader and validator for VANET C1+C2 project.

Loads parameters from config.yaml as specified in Guide Appendix A.
Enforces Rule 8: All parameters must be sourced from config.yaml.
"""

from pathlib import Path
from typing import Any, Dict
import yaml


_CONFIG_CACHE: Dict[str, Any] = None


def get_config_path() -> Path:
    """Return the absolute path to config.yaml in workspace root."""
    # Assuming this module is in src/
    workspace_root = Path(__file__).resolve().parent.parent
    config_file = workspace_root / "config.yaml"
    if not config_file.exists():
        raise FileNotFoundError(f"config.yaml not found at {config_file}")
    return config_file


def load_config(force_reload: bool = False) -> Dict[str, Any]:
    """Load and return configuration dictionary from config.yaml."""
    global _CONFIG_CACHE
    if _CONFIG_CACHE is not None and not force_reload:
        return _CONFIG_CACHE

    config_path = get_config_path()
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    # Basic schema validation against Appendix A groups
    required_groups = [
        "simulation",
        "attackers",
        "devices",
        "vdf",
        "calibration",
        "layer1",
        "black_hole",
        "detector",
        "router",
        "statistics",
        "reproducibility",
    ]
    for group in required_groups:
        if group not in cfg:
            raise ValueError(f"Missing required parameter group '{group}' in config.yaml")

    _CONFIG_CACHE = cfg
    return _CONFIG_CACHE
