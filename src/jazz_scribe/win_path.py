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
    raw = os.fspath(path)
    if raw.startswith("\\\\?\\"):
        return path
    if absolute is None:
        absolute = os.path.abspath(raw)
    absolute = absolute.replace("/", "\\")
    if absolute.startswith("\\\\?\\"):
        return Path(absolute)
    if len(absolute) < _LEGACY_LIMIT:
        return path
    if absolute.startswith("\\\\"):
        extended = "\\\\?\\UNC\\" + absolute[2:]
    elif len(absolute) >= 3 and absolute[1] == ":":
        extended = "\\\\?\\" + absolute
    else:
        raise ArtifactPathError(absolute)
    if len(extended) > _EXTENDED_LIMIT:
        raise ArtifactPathError(absolute)
    return Path(extended)
