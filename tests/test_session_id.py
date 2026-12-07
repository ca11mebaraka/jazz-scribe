from __future__ import annotations

from datetime import datetime
from pathlib import Path

from jazz_scribe.session_id import (
    allocate_session_id,
    read_latest_pointer,
    resolve_meeting_id,
    sanitize_meeting_folder_name,
    sanitize_slug,
    write_latest_pointer,
)


def test_allocate_session_id_format() -> None:
    mid = allocate_session_id(room="Room 1!", when=datetime(2026, 12, 5, 14, 30, 22))
    assert mid == "2026-12-05_14-30-22_Room-1"


def test_resolve_live_and_none_allocate(monkeypatch) -> None:
    monkeypatch.delenv("JAZZ_ROOM_ID", raising=False)
    monkeypatch.delenv("JAZZ_ROOM_URL", raising=False)
    a = resolve_meeting_id(None)
    b = resolve_meeting_id("live")
    assert a != "live"
    assert b != "live"
    assert "_" in a
    # Explicit custom id preserved.
    assert resolve_meeting_id("demo-1") == "demo-1"


def test_latest_pointer_roundtrip(tmp_path: Path) -> None:
    write_latest_pointer(tmp_path, "2026-12-05_10-00-00_live")
    assert read_latest_pointer(tmp_path) == "2026-12-05_10-00-00_live"
    assert sanitize_slug("") == "live"


def test_latest_pointer_sanitizes_traversal(tmp_path: Path) -> None:
    write_latest_pointer(tmp_path, "../../../etc/passwd")
    value = read_latest_pointer(tmp_path)
    assert value is not None
    assert ".." not in value
    assert "/" not in value
    assert "\\" not in value
    # Pointer content is a single path component under meetings_root.
    resolved = (tmp_path / value).resolve()
    assert resolved.parent == tmp_path.resolve()


def test_sanitize_truncate_is_idempotent() -> None:
    """max_len cut must not leave trailing ``.``/space/``-`` (resume re-sanitize)."""
    cases = [
        "x" * 119 + ".y",
        "x" * 119 + " y",
        "x" * 118 + "-.y",
        "x" * 119 + "-y",
        "абвгд-" * 40,
        "a" * 39 + "-b",
    ]
    for raw in cases:
        folder = sanitize_meeting_folder_name(raw, max_len=120)
        assert folder == sanitize_meeting_folder_name(folder)
        assert not folder.endswith((".", " ", "-"))
        slug = sanitize_slug(raw, max_len=40)
        assert slug == sanitize_slug(slug)
        assert not slug.endswith(("-", ".", "_"))


def test_forbidden_char_does_not_leave_a_leading_space() -> None:
    """`: A` used to become ` A`, then `A` on the next pass."""
    assert sanitize_meeting_folder_name(": A") == "A"
    assert sanitize_meeting_folder_name("  :  Анна  ") == "Анна"
    for raw in (": A", " : Анна", "A: B", "<b>Анна</b>"):
        folder = sanitize_meeting_folder_name(raw)
        assert folder == sanitize_meeting_folder_name(folder)
        assert folder == folder.strip()
        assert not folder.endswith((".", " ", "-"))


def test_meeting_folder_strips_bidi_overrides() -> None:
    """RLO in a folder name spoofs the path in Explorer; drop the marks."""
    assert sanitize_meeting_folder_name("Анна\u202e") == "Анна"
    assert sanitize_meeting_folder_name("\u202eвстреча") == "встреча"
    only = sanitize_meeting_folder_name("\u202e\u202d\u200f")
    assert only == "meeting"
    assert sanitize_meeting_folder_name(only) == only


def test_latest_pointer_matches_folder_after_long_title(tmp_path: Path) -> None:
    """Write+read LATEST must resolve the same id used as the meeting folder."""
    raw = "сессия " + ("план." * 40)  # long title; truncate near ``.``
    mid = sanitize_meeting_folder_name(raw)
    (tmp_path / mid).mkdir()
    write_latest_pointer(tmp_path, raw)
    assert read_latest_pointer(tmp_path) == mid
    assert (tmp_path / mid).is_dir()
