"""Per-session meeting folder ids and latest pointer (portable Windows-safe)."""

from __future__ import annotations

import os
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

_LATEST_NAME = "LATEST"
_SAFE = re.compile(r"[^a-zA-Z0-9._-]+")


def sanitize_slug(value: str, *, fallback: str = "live", max_len: int = 40) -> str:
    cleaned = _SAFE.sub("-", (value or "").strip()).strip("-._")
    if not cleaned:
        return fallback
    return cleaned[:max_len]


def room_slug_from_env() -> str:
    """Best-effort room label from env (never logs secret values)."""
    for key in ("JAZZ_ROOM_ID", "JAZZ_CONFERENCE_ID"):
        raw = os.environ.get(key, "").strip()
        if raw:
            return sanitize_slug(raw)
    url = os.environ.get("JAZZ_ROOM_URL", "").strip()
    if url:
        path = urlparse(url).path.strip("/")
        if path:
            part = path.split("/")[-1]
            return sanitize_slug(part)
    return "live"


def allocate_session_id(
    *,
    room: str | None = None,
    when: datetime | None = None,
) -> str:
    """Return ``YYYY-MM-DD_HH-MM-SS_<room>`` (local time)."""
    ts = (when or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    slug = sanitize_slug(room or room_slug_from_env())
    return f"{ts}_{slug}"


def latest_pointer_path(meetings_root: Path) -> Path:
    return meetings_root / _LATEST_NAME


def write_latest_pointer(meetings_root: Path, meeting_id: str) -> Path:
    meetings_root.mkdir(parents=True, exist_ok=True)
    path = latest_pointer_path(meetings_root)
    path.write_text(meeting_id.strip() + "\n", encoding="utf-8")
    return path


def read_latest_pointer(meetings_root: Path) -> str | None:
    path = latest_pointer_path(meetings_root)
    if not path.is_file():
        return None
    value = path.read_text(encoding="utf-8").strip()
    return value or None


def resolve_meeting_id(explicit: str | None) -> str:
    """Use explicit id when set; otherwise allocate a timestamped session id."""
    if explicit and explicit.strip() and explicit.strip().lower() not in {"auto", "new"}:
        # Preserve explicit custom ids (tests / load-sim). Treat bare "live" as auto.
        if explicit.strip() != "live":
            return explicit.strip()
    return allocate_session_id()
