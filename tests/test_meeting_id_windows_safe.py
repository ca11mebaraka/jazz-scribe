"""Windows-forbidden meeting folder characters are sanitized (Unicode kept)."""

from __future__ import annotations

from pathlib import Path, PureWindowsPath

from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.session_id import resolve_meeting_id, sanitize_meeting_folder_name


def test_sanitize_replaces_forbidden_keeps_unicode() -> None:
    assert sanitize_meeting_folder_name("демо:комната/1") == "демо-комната-1"
    assert "ёлка" in sanitize_meeting_folder_name("встреча-ёлка")
    assert sanitize_meeting_folder_name("a<b>c|d?e*") == "a-b-c-d-e"
    assert sanitize_meeting_folder_name("CON") == "meeting"
    assert sanitize_meeting_folder_name("nul.txt") == "meeting"
    assert sanitize_meeting_folder_name("  ..  ") == "meeting"


def test_sanitize_is_valid_windows_path_segment() -> None:
    raw = 'room<>:"/\\|?*name'
    cleaned = sanitize_meeting_folder_name(raw)
    # PureWindowsPath should treat cleaned as a single name component
    p = PureWindowsPath("C:/meetings") / cleaned
    assert p.name == cleaned
    assert ":" not in cleaned
    assert "/" not in cleaned
    assert "\\" not in cleaned


def test_meeting_store_sanitizes_id(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "bad:id/with\\slash")
    assert store.meeting_id == "bad-id-with-slash"
    assert store.path.name == "bad-id-with-slash"
    assert store.path.is_dir()


def test_resolve_meeting_id_sanitizes_explicit() -> None:
    assert resolve_meeting_id("live:room") == "live-room"
    assert resolve_meeting_id("auto").count("_") >= 2  # timestamped
