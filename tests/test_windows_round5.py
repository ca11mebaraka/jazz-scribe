"""Windows-specific resilience: paths, CRLF, console encodings, locks, forbidden names."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest

from jazz_scribe.errors_ru import disk_full, path_not_writable
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import _console
from jazz_scribe.session_id import sanitize_meeting_folder_name
from jazz_scribe.types import MeetingEvent


@pytest.mark.parametrize(
    "title",
    [
        'Стендап: Q1/Q2 "roadmap" <draft>',
        "Планерка|sync?*",
        "CON",
        "nul.txt",
        "Встреча  " + ("." * 3),
        "a" * 200,
    ],
)
def test_meeting_titles_with_forbidden_chars_become_safe_ids(title: str) -> None:
    cleaned = sanitize_meeting_folder_name(title)
    assert cleaned
    assert not any(ch in cleaned for ch in '<>:"/\\|?*')
    assert cleaned.rstrip(" .") == cleaned
    # Must be a single path segment
    assert "/" not in cleaned and "\\" not in cleaned


def test_long_unicode_path_with_spaces(tmp_path: Path) -> None:
    # Emulate deep Windows user path (spaces + Cyrillic); stay under OS limits on Linux.
    root = tmp_path
    for part in (
        "Users",
        "Иван Иванов",
        "Documents",
        "Jazz Scribe Meetings",
        "архив 2026",
        "очень длинное имя папки " + ("я" * 40),
    ):
        root = root / part
    root.mkdir(parents=True)
    store = MeetingStore(root, "демо:комната/1")
    store.write_meta({"note": "длинный путь ✓", "path_len": len(str(store.path))})
    meta = store.read_meta()
    assert meta["note"].startswith("длинный")
    assert store.path.is_dir()


def test_crlf_transcript_and_events_round_trip(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "crlf-1")
    # Pre-seed Windows-style CRLF content (legacy / editor save).
    store.transcript_md_path.write_bytes(
        "[t0] Алиса: привет\r\n[t1] Боб: пока\r\n".encode()
    )
    store.events_path.write_bytes(
        (
            json.dumps({"ts": "t0", "type": "meeting_started", "detail": {}}, ensure_ascii=False)
            + "\r\n"
            + "{truncated\r\n"
            + json.dumps({"ts": "t1", "type": "meeting_ended", "detail": {}}, ensure_ascii=False)
            + "\r\n"
        ).encode()
    )
    lines = store.read_transcript_lines()
    assert len(lines) == 2
    assert "Алиса" in lines[0]
    events = store.read_events()
    assert len(events) == 2
    assert events[0]["type"] == "meeting_started"


@pytest.mark.parametrize("encoding", ["cp866", "cp1251", "cp1252", "utf-8"])
def test_console_encodings_never_raise(encoding: str, monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeStream:
        def __init__(self) -> None:
            self.encoding = encoding
            self.buf: list[str] = []

        def write(self, s: str) -> int:
            # Real Windows console encodes without errors=; must not raise.
            s.encode(self.encoding)
            self.buf.append(s)
            return len(s)

        def flush(self) -> None:
            return None

    fake = FakeStream()
    monkeypatch.setattr("sys.stdout", fake)
    # Must not raise UnicodeEncodeError for RU + emoji + specials.
    _console("Имя: 🔴 Jazz Scribe — тест ≈ 100% → cp866/cp1251")
    assert fake.buf
    fake.buf[0].encode(encoding)
    if encoding.casefold().replace("-", "").startswith("utf"):
        assert "🔴" in fake.buf[0]
    else:
        assert "🔴" not in fake.buf[0]


def test_cli_ensure_utf8_stdio_tolerates_cp866(monkeypatch: pytest.MonkeyPatch) -> None:
    from jazz_scribe import cli as cli_mod

    class StickyCp866:
        encoding = "cp866"

        def reconfigure(self, **kwargs) -> None:  # noqa: ANN003
            # Some Windows consoles refuse UTF-8 reconfigure.
            raise OSError("console reconfigure refused")

        def write(self, s: str) -> int:
            s.encode(self.encoding, errors="replace")
            return len(s)

        def flush(self) -> None:
            return None

    monkeypatch.setattr(cli_mod.sys, "stdout", StickyCp866())
    monkeypatch.setattr(cli_mod.sys, "stderr", StickyCp866())
    cli_mod._ensure_utf8_stdio()  # must not raise


def test_open_file_lock_surfaces_ru_error(tmp_path: Path) -> None:
    """Emulate Windows 'file in use' via chmod / PermissionError path."""
    store = MeetingStore(tmp_path, "lock-1")
    store.write_meta({"ok": True})
    meta = store.meta_path
    mode = meta.stat().st_mode
    try:
        meta.chmod(stat.S_IREAD)
        # Atomic rewrite should fail on read-only target replace in some cases;
        # force PermissionError via open.
        with pytest.raises(OSError):
            with meta.open("a", encoding="utf-8") as fh:
                fh.write("x")
        err = path_not_writable(str(meta), PermissionError(13, "denied"))
        assert "прав" in err.message.lower() or "Нет" in err.message
    finally:
        meta.chmod(mode)


def test_disk_full_ru_error_message() -> None:
    exc = OSError(28, "No space left on device")
    err = disk_full(exc, path=r"C:\Users\Иван\meetings\x")
    assert err.code == "disk_full"
    assert "meetings" in err.message or "Иван" in err.message
    assert "мест" in err.hint.lower() or "прав" in err.hint.lower()


def test_meeting_store_survives_oserror_on_fsync(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = MeetingStore(tmp_path, "fsync-1")

    def boom(_fd: int) -> None:
        raise OSError("simulated fsync fail")

    monkeypatch.setattr(os, "fsync", boom)
    store.append_event(MeetingEvent(ts="t0", type="meeting_started", detail={}))
    assert store.read_events()
