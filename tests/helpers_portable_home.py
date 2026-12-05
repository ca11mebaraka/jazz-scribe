"""Shared portable-layout fixture helpers for self-check / doctor tests."""

from __future__ import annotations

import json
from pathlib import Path


def make_minimal_app_home(root: Path) -> Path:
    """Create a minimal app home that passes self-check in source/CI mode."""
    home = root / "app" if root.name != "app" else root
    home.mkdir(parents=True, exist_ok=True)
    (home / "bridge").mkdir(exist_ok=True)
    (home / "bridge" / "package.json").write_text("{}", encoding="utf-8")
    models = home / "models"
    models.mkdir(exist_ok=True)
    (models / "manifest.json").write_text(
        json.dumps({"version": 1, "profiles": {"smoke": []}}),
        encoding="utf-8",
    )
    return home
