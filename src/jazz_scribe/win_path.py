"""Windows extended-length paths for meeting artifacts.

MAX_PATH is about 260 characters when LongPathsEnabled is off. An absolute
path prefixed with ``\\\\?\\`` can be opened past that limit. Short paths
are left unchanged. A path that is not a drive or UNC absolute, or that
exceeds the extended limit, raises :class:`ArtifactPathError`.
"""

from __future__ import annotations

import errno
import os
from pathlib import Path

from jazz_scribe.errors_ru import path_too_long

# Start prefixing before CreateFile fails. Self-check warns at the same length.
_LEGACY_LIMIT = 240
_EXTENDED_LIMIT = 32767


class ArtifactPathError(OSError):
    """The artifact path cannot be used on Windows, even with ``\\\\?\\``."""

    def __init__(self, path: str) -> None:
        self.ru = path_too_long(path)
        super().__init__(errno.ENAMETOOLONG, self.ru.message, path)
        self.filename = path


def _logical_windows_path(text: str) -> str:
    """Drop a ``\\\\?\\`` prefix so a short path stays a normal Win32 path.

    ``Path.resolve()`` on Windows calls ``GetFinalPathNameByHandle`` and
    returns ``\\\\?\\`` even when the path is far below MAX_PATH. Keeping
    that prefix makes ``mkdir(exist_ok=True)`` raise on a folder that
    already exists.
    """
    text = text.replace("/", "\\")
    if text.startswith("\\\\?\\UNC\\"):
        return "\\\\" + text[len("\\\\?\\UNC\\") :]
    if text.startswith("\\\\?\\"):
        return text[len("\\\\?\\") :]
    return text


def ensure_dir(path: Path) -> None:
    """``mkdir -p`` that accepts an existing directory."""
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError:
        if not path.is_dir():
            raise


def ensure_artifact_path(
    path: Path,
    *,
    platform: str | None = None,
    absolute: str | None = None,
) -> Path:
    """Return ``path``, or its ``\\\\?\\`` form when Windows would reject it.

    ``platform`` and ``absolute`` exist so tests can simulate Windows without
    a Windows filesystem. Callers in the product omit them.
    """
    plat = os.name if platform is None else platform
    path = Path(path)
    if plat != "nt":
        return path
    raw = os.fspath(path).replace("/", "\\")
    if raw.startswith("\\\\?\\"):
        logical = _logical_windows_path(raw)
        if len(logical) < _LEGACY_LIMIT:
            return Path(logical)
        return Path(raw)
    if absolute is None:
        absolute = os.path.abspath(os.fspath(path))
    logical = _logical_windows_path(absolute)
    if len(logical) < _LEGACY_LIMIT:
        return path
    if logical.startswith("\\\\"):
        extended = "\\\\?\\UNC\\" + logical[2:]
    elif len(logical) >= 3 and logical[1] == ":":
        extended = "\\\\?\\" + logical
    else:
        raise ArtifactPathError(logical)
    if len(extended) > _EXTENDED_LIMIT:
        raise ArtifactPathError(logical)
    return Path(extended)
