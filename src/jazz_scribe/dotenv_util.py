"""Minimal .env loader (no third-party dependency)."""

from __future__ import annotations

import os
from pathlib import Path


def load_dotenv(path: Path, *, override: bool = False) -> list[str]:
    """Load KEY=VALUE lines into ``os.environ``.

    Does not print values. Returns list of keys that were set.
    Existing environment variables are kept unless ``override`` is True.
    """
    if not path.is_file():
        return []
    loaded: list[str] = []
    # utf-8-sig strips a leading BOM so Windows-saved .env keys stay intact.
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip().lstrip("\ufeff")
        if not key:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        if not override and key in os.environ:
            continue
        os.environ[key] = value
        loaded.append(key)
    # HF_API_KEY is accepted as an alias for HF_TOKEN (never log values).
    if "HF_TOKEN" not in os.environ or not os.environ.get("HF_TOKEN", "").strip():
        alias = os.environ.get("HF_API_KEY", "").strip()
        if alias:
            os.environ["HF_TOKEN"] = alias
            if "HF_TOKEN" not in loaded:
                loaded.append("HF_TOKEN")
    return loaded
