"""Meeting retention helpers: list and purge local meeting folders (M5)."""

from __future__ import annotations

import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class MeetingInfo:
    meeting_id: str
    path: Path
    age_days: float
    size_bytes: int


def _dir_size(path: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += (Path(root) / name).stat().st_size
            except OSError:
                continue
    return total


def _age_days(path: Path) -> float:
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return 0.0
    return max(0.0, (time.time() - mtime) / 86400.0)


def list_meetings(root: Path) -> list[MeetingInfo]:
    if not root.exists():
        return []
    out: list[MeetingInfo] = []
    for child in sorted(root.iterdir()):
        # Skip latest pointer file and other non-meeting artifacts.
        if not child.is_dir():
            continue
        if child.name.upper() == "LATEST":
            continue
        out.append(
            MeetingInfo(
                meeting_id=child.name,
                path=child,
                age_days=_age_days(child),
                size_bytes=_dir_size(child),
            )
        )
    return out


def purge_meetings(
    root: Path,
    *,
    older_than_days: float | None = None,
    meeting_ids: list[str] | None = None,
    dry_run: bool = False,
) -> list[str]:
    """Delete meeting folders by id and/or age. Returns removed meeting ids."""
    if older_than_days is None and not meeting_ids:
        raise ValueError("specify older_than_days and/or meeting_ids")
    wanted = set(meeting_ids or [])
    removed: list[str] = []
    for info in list_meetings(root):
        by_id = info.meeting_id in wanted
        by_age = older_than_days is not None and info.age_days >= older_than_days
        if meeting_ids and older_than_days is not None:
            match = by_id and by_age
        elif meeting_ids:
            match = by_id
        else:
            match = by_age
        if not match:
            continue
        if not dry_run:
            shutil.rmtree(info.path)
        removed.append(info.meeting_id)
    return removed


def is_meeting_dir_name(name: str) -> bool:
    return bool(name) and name.upper() != "LATEST"
