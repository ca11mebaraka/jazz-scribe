"""Per-session meeting folder ids and latest pointer (portable Windows-safe)."""

from __future__ import annotations

import os
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

_LATEST_NAME = "LATEST"
_SAFE = re.compile(r"[^a-zA-Z0-9._-]+")
# NTFS / Windows CreateFile forbidden characters (keep Unicode letters intact).
_WIN_FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
# Bidi overrides spoof the folder name in Explorer the same way they spoof chat.
_BIDI = re.compile("[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]")
_WIN_RESERVED = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def sanitize_slug(value: str, *, fallback: str = "live", max_len: int = 40) -> str:
    cleaned = _SAFE.sub("-", (value or "").strip()).strip("-._")
    if not cleaned:
        return fallback
    # Truncate then re-strip: ``cleaned[:max_len]`` alone can leave a trailing
    # ``-``/``.``/`_` and break idempotency (LATEST / resume re-sanitize).
    out = cleaned[:max_len].strip("-._")
    return out or fallback


def sanitize_meeting_folder_name(
    value: str,
    *,
    fallback: str = "meeting",
    max_len: int = 120,
) -> str:
    """Make a meeting folder id safe on Windows without stripping Cyrillic/Unicode.

    Replaces ``<>:"/\\|?*`` and control chars with ``-``, trims trailing dots/spaces
    (invalid on Win32), and rejects reserved device names (``CON``, ``NUL``, …).
    """
    cleaned = _BIDI.sub("", value or "")
    cleaned = _WIN_FORBIDDEN.sub("-", cleaned.strip()).rstrip(" .")
    # Neutralize parent-dir tokens so LATEST / folder joins cannot traverse.
    # Strip dots before and after that replacement: `Анна...` must not
    # become `Анна-` on the first pass and `Анна` on the second, and
    # `.\x08` must not become `.` (the current directory).
    cleaned = cleaned.replace("..", "-")
    # `: A` becomes `- A`. strip("-") leaves the space, and the next pass
    # trims it, so the id is not stable. Drop end whitespace in the same pass.
    cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-").strip().rstrip(" .")
    if not cleaned or cleaned.strip(".") == "":
        return fallback
    # A max_len cut can end on `.`, space, or `-` (`А`*119 + `.хвост`,
    # or `x`*118 + `-.y` → cut leaves `-.`). Strip all three in one pass:
    # `.strip("-").rstrip(" .")` alone leaves a trailing `-` after removing `.`.
    cleaned = cleaned[:max_len].rstrip(" .-").strip("-").strip()
    if not cleaned or cleaned.strip(".") == "":
        return fallback
    stem = cleaned.split(".")[0].upper()
    if stem in _WIN_RESERVED:
        return fallback
    return cleaned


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
    meetings_root: Path | None = None,
) -> str:
    """Return ``YYYY-MM-DD_HH-MM-SS_<room>`` (local time).

    When ``meetings_root`` already holds that folder (a second start in the
    same second, or the system clock jumped backwards), append ``-2``, ``-3``,
    … so the new meeting does not resume the old transcript.
    """
    ts = (when or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    slug = sanitize_slug(room or room_slug_from_env())
    base = f"{ts}_{slug}"
    if meetings_root is None:
        return base
    root = Path(meetings_root)
    candidate = base
    n = 2
    while (root / candidate).exists():
        suffix = f"-{n}"
        trimmed = base[: 120 - len(suffix)].rstrip("-")
        candidate = f"{trimmed}{suffix}"
        n += 1
        if n > 100:
            break
    return candidate


def latest_pointer_path(meetings_root: Path) -> Path:
    return meetings_root / _LATEST_NAME


def write_latest_pointer(meetings_root: Path, meeting_id: str) -> Path:
    meetings_root.mkdir(parents=True, exist_ok=True)
    path = latest_pointer_path(meetings_root)
    safe_id = sanitize_meeting_folder_name(meeting_id.strip())
    path.write_text(safe_id + "\n", encoding="utf-8")
    return path


def read_latest_pointer(meetings_root: Path) -> str | None:
    path = latest_pointer_path(meetings_root)
    if not path.is_file():
        return None
    value = path.read_text(encoding="utf-8").strip()
    if not value:
        return None
    # Defense in depth: older pointers may predate sanitization on write.
    return sanitize_meeting_folder_name(value)


def resolve_meeting_id(
    explicit: str | None,
    *,
    meetings_root: Path | None = None,
) -> str:
    """Use explicit id when set; otherwise allocate a timestamped session id."""
    if explicit and explicit.strip() and explicit.strip().lower() not in {"auto", "new"}:
        # Preserve explicit custom ids (tests / load-sim). Treat bare "live" as auto.
        if explicit.strip() != "live":
            return sanitize_meeting_folder_name(explicit.strip())
    return allocate_session_id(meetings_root=meetings_root)
