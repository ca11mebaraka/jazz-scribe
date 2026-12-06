"""Disk free-space checks and bridge log rotation helpers."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class DiskStatus:
    path: Path
    free_bytes: int
    total_bytes: int

    @property
    def free_mb(self) -> float:
        return self.free_bytes / (1024 * 1024)

    @property
    def free_gb(self) -> float:
        return self.free_bytes / (1024 * 1024 * 1024)


def disk_status(path: Path) -> DiskStatus:
    """Return free/total bytes for the filesystem containing ``path``."""
    target = path if path.exists() else path.parent
    target.mkdir(parents=True, exist_ok=True)
    usage = shutil.disk_usage(str(target))
    return DiskStatus(path=target, free_bytes=usage.free, total_bytes=usage.total)


def ensure_disk_space(
    path: Path,
    *,
    min_free_mb: float = 512.0,
) -> DiskStatus | None:
    """Return DiskStatus when below ``min_free_mb``, else None (ok)."""
    status = disk_status(path)
    if status.free_mb < min_free_mb:
        return status
    return None


def rotate_log_file(
    path: Path,
    *,
    max_bytes: int = 5 * 1024 * 1024,
    backups: int = 3,
) -> bool:
    """Rotate ``path`` when larger than ``max_bytes``. Returns True if rotated.

    Keeps ``path.1`` … ``path.{backups}`` (older indices are older files).
    """
    if backups < 1 or max_bytes < 1:
        return False
    try:
        if not path.is_file() or path.stat().st_size < max_bytes:
            return False
    except OSError:
        return False

    # Drop oldest, then shift N-1 → N, …, 1 → 2, then current → .1
    try:
        oldest = path.with_name(f"{path.name}.{backups}")
        if oldest.is_file():
            oldest.unlink()
    except OSError:
        pass
    for idx in range(backups - 1, 0, -1):
        src = path.with_name(f"{path.name}.{idx}")
        dst = path.with_name(f"{path.name}.{idx + 1}")
        if src.is_file():
            try:
                src.replace(dst)
            except OSError:
                pass
    try:
        path.replace(path.with_name(f"{path.name}.1"))
    except OSError:
        return False
    return True


def open_rotating_log(
    path: Path,
    *,
    max_bytes: int = 5 * 1024 * 1024,
    backups: int = 3,
    encoding: str = "utf-8",
):
    """Rotate if oversized, then open ``path`` for append.

    Under-threshold existing logs are preserved (process resume / live
    restart must not wipe crash forensics). Oversized files are rotated
    via :func:`rotate_log_file` first, then a fresh file is appended to.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    rotate_log_file(path, max_bytes=max_bytes, backups=backups)
    return path.open("a", encoding=encoding)
