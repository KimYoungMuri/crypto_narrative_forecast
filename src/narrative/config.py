"""Load the frozen definitions and hash the file that produced them."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import yaml

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DEFINITIONS = PACKAGE_ROOT / "configs" / "frozen_definitions.yaml"
DEFAULT_PILOT_EVENTS = PACKAGE_ROOT / "configs" / "pilot_events.yaml"


def load_yaml(path: Path | str) -> dict[str, Any]:
    file_path = Path(path)
    with file_path.open("r", encoding="utf-8") as handle:
        loaded = yaml.safe_load(handle)
    if not isinstance(loaded, dict):
        raise ValueError(f"{file_path} did not contain a mapping")
    return loaded


def definitions_hash(path: Path | str = DEFAULT_DEFINITIONS) -> str:
    """SHA-256 of the definition file bytes, so a silent edit cannot match an old result."""
    payload = Path(path).read_bytes()
    return hashlib.sha256(payload).hexdigest()


def load_definitions(path: Path | str = DEFAULT_DEFINITIONS) -> dict[str, Any]:
    definitions = load_yaml(path)
    definitions["definitions_sha256"] = definitions_hash(path)
    definitions["definitions_path"] = str(Path(path))
    return definitions
