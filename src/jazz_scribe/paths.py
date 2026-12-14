"""Portable app/model paths (no admin; user profile)."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def resolve_app_home(explicit: Path | None = None) -> Path:
    """Return writable app home under the user profile (or CWD override)."""
    if explicit is not None:
        return explicit.expanduser().resolve()
    env = os.environ.get("JAZZ_SCRIBE_HOME")
    if env:
        return Path(env).expanduser().resolve()
    # macOS: Application Support (before LOCALAPPDATA/XDG so darwin is explicit).
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "jazz-scribe"
    # Windows portable default when LOCALAPPDATA is set; else XDG-style / cwd.
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return Path(local) / "jazz-scribe"
    xdg = os.environ.get("XDG_DATA_HOME")
    if xdg:
        return Path(xdg) / "jazz-scribe"
    return Path.home() / ".local" / "share" / "jazz-scribe"


def faster_whisper_download_root(app_home: Path | None = None) -> Path:
    """CTranslate2/HF weights for faster-whisper under app home (no admin)."""
    root = resolve_app_home(app_home) / "models" / "faster-whisper"
    root.mkdir(parents=True, exist_ok=True)
    return root
