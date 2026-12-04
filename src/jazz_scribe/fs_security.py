"""Best-effort local filesystem hardening for sensitive artifacts."""

from __future__ import annotations

import os
from pathlib import Path


def restrict_dir(path: Path) -> None:
    """Best-effort owner-only permissions for a directory.

    Windows ACL hardening is intentionally out of scope here; on POSIX we narrow
    to 0700 and ignore chmod failures so portable flows keep working.
    """

    _chmod(path, 0o700)


def restrict_file(path: Path) -> None:
    """Best-effort owner-only permissions for a file."""

    _chmod(path, 0o600)


def _chmod(path: Path, mode: int) -> None:
    if os.name == "nt":
        return
    try:
        path.chmod(mode)
    except OSError:
        return
