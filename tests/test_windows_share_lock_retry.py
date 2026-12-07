"""Windows share-lock / antivirus hold risks, mocked on Linux."""

from __future__ import annotations

import errno
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from jazz_scribe.chat_store import ChatRecord
from jazz_scribe.meeting_store import (
    MeetingStore,
    _is_transient_share_lock,
    _replace_with_share_retry,
)
from jazz_scribe.types import MeetingEvent, TranscriptSegment


def _sharing_oserror() -> OSError:
    """Emulate WinError 32 (file in use by antivirus / Explorer)."""
    exc = OSError(errno.EACCES, "Permission denied")
    exc.winerror = 32  # type: ignore[attr-defined]
    return exc


def test_is_transient_share_lock_detects_winerror_32() -> None:
    assert _is_transient_share_lock(_sharing_oserror())
    assert _is_transient_share_lock(OSError(errno.EACCES, "denied"))
    assert not _is_transient_share_lock(OSError(errno.ENOENT, "missing"))
    assert not _is_transient_share_lock(ValueError("nope"))


def test_replace_retries_then_succeeds(tmp_path: Path) -> None:
    target = tmp_path / "run_meta.json"
    tmp = tmp_path / "run_meta.json.tmp"
    target.write_text('{"generation": 1}\n', encoding="utf-8")
    tmp.write_text('{"generation": 2}\n', encoding="utf-8")
    calls = {"n": 0}
    real_replace = os.replace

    def flaky_replace(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        calls["n"] += 1
        if calls["n"] < 3:
            raise _sharing_oserror()
        real_replace(src, dst)

    with patch("jazz_scribe.meeting_store.os.replace", side_effect=flaky_replace):
        _replace_with_share_retry(tmp, target, attempts=5, base_delay_s=0.001)

    assert calls["n"] == 3
    assert '"generation": 2' in target.read_text(encoding="utf-8")
    assert not tmp.exists()


def test_replace_exhausts_retries(tmp_path: Path) -> None:
    target = tmp_path / "protocol.json"
    tmp = tmp_path / "protocol.json.tmp"
    target.write_text("{}", encoding="utf-8")
    tmp.write_text('{"ok": true}', encoding="utf-8")

    with patch(
        "jazz_scribe.meeting_store.os.replace",
        side_effect=_sharing_oserror(),
    ):
        with pytest.raises(OSError) as ei:
            _replace_with_share_retry(tmp, target, attempts=3, base_delay_s=0.001)
    assert getattr(ei.value, "winerror", None) == 32


def test_write_meta_retries_locked_replace(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "share-meta")
    store.write_meta({"generation": 1})
    calls = {"n": 0}
    real_replace = os.replace

    def flaky_replace(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        calls["n"] += 1
        if calls["n"] < 2:
            raise _sharing_oserror()
        real_replace(src, dst)

    with patch("jazz_scribe.meeting_store.os.replace", side_effect=flaky_replace):
        store.write_meta({"generation": 2, "note": "после AV"})

    assert store.read_meta()["generation"] == 2
    assert calls["n"] >= 2
    assert not (store.meta_path.with_name(store.meta_path.name + ".tmp")).exists()


def test_write_meta_cleans_tmp_after_permanent_replace_failure(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "share-fail")
    store.write_meta({"generation": 1})
    with patch(
        "jazz_scribe.meeting_store.os.replace",
        side_effect=_sharing_oserror(),
    ):
        with pytest.raises(OSError):
            store.write_meta({"generation": 99})
    tmp = store.meta_path.with_name(store.meta_path.name + ".tmp")
    assert not tmp.exists()
    assert store.read_meta()["generation"] == 1


def test_orphan_atomic_tmp_cleaned_on_store_open(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "orphan-tmp")
    meta_tmp = store.meta_path.with_name(store.meta_path.name + ".tmp")
    proto_tmp = store.protocol_json_path.with_name(store.protocol_json_path.name + ".tmp")
    meta_tmp.write_text("{incomplete", encoding="utf-8")
    proto_tmp.write_text("{incomplete", encoding="utf-8")
    # Re-open same meeting folder: known atomic orphans must go.
    store2 = MeetingStore(tmp_path, "orphan-tmp")
    assert store2.meeting_id == store.meeting_id
    assert not meta_tmp.exists()
    assert not proto_tmp.exists()


def test_append_retries_when_antivirus_holds_file(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "av-hold")
    store.append_event(MeetingEvent(ts="t0", type="meeting_started", detail={}))
    opens = {"n": 0}
    real_open = Path.open

    def flaky_open(self: Path, *args: object, **kwargs: object):  # noqa: ANN001
        # Only flake the events.jsonl append path (text "a").
        mode = args[0] if args else kwargs.get("mode", "r")
        if self.name == "events.jsonl" and mode == "a":
            opens["n"] += 1
            if opens["n"] < 3:
                raise _sharing_oserror()
        return real_open(self, *args, **kwargs)

    with patch.object(Path, "open", flaky_open):
        store.append_event(MeetingEvent(ts="t1", type="meeting_ended", detail={"ok": True}))

    assert opens["n"] >= 3
    lines = [
        ln
        for ln in store.events_path.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    assert len(lines) == 2


def _segment(text: str) -> TranscriptSegment:
    return TranscriptSegment(
        ts_start="2026-12-07T04:30:00Z",
        ts_end="2026-12-07T04:30:02Z",
        participant_id="анна",
        participant_name="Анна",
        text=text,
        engine="mock",
        model="mock",
    )


def test_transcript_md_retries_onedrive_share_lock(tmp_path: Path, monkeypatch) -> None:
    """WinError 32 on transcript.md must not drop the line."""
    monkeypatch.setattr("jazz_scribe.meeting_store.time.sleep", lambda _s: None)
    store = MeetingStore(tmp_path / "OneDrive" / "Документы", "встреча")
    opens = {"n": 0}
    real_open = Path.open

    def flaky_open(self: Path, *args: object, **kwargs: object):  # noqa: ANN001
        mode = args[0] if args else kwargs.get("mode", "r")
        if self.name == "transcript.md" and mode == "a":
            opens["n"] += 1
            if opens["n"] < 3:
                raise _sharing_oserror()
        return real_open(self, *args, **kwargs)

    with patch.object(Path, "open", flaky_open):
        store.append_transcript_segment(_segment("перенесём релиз на пятницу"))

    assert opens["n"] >= 3
    text = store.transcript_md_path.read_text(encoding="utf-8")
    assert "перенесём релиз на пятницу" in text
    assert "Анна" in text


def test_transcript_md_share_lock_still_raises_when_it_persists(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr("jazz_scribe.meeting_store.time.sleep", lambda _s: None)
    store = MeetingStore(tmp_path, "onedrive-stuck")
    real_open = Path.open

    def locked_open(self: Path, *args: object, **kwargs: object):  # noqa: ANN001
        mode = args[0] if args else kwargs.get("mode", "r")
        if self.name == "transcript.md" and mode == "a":
            raise _sharing_oserror()
        return real_open(self, *args, **kwargs)

    with patch.object(Path, "open", locked_open):
        with pytest.raises(OSError) as ei:
            store.append_transcript_segment(_segment("эта строка не должна исчезнуть молча"))
    assert getattr(ei.value, "winerror", None) == 32
    assert "эта строка" not in store.transcript_md_path.read_text(encoding="utf-8")


def _chat(text: str, message_id: str = "m1") -> ChatRecord:
    return ChatRecord(
        ts="2026-12-07T04:31:00Z",
        message_id=message_id,
        participant_id="анна",
        participant_name="Анна",
        text=text,
    )


def test_chat_md_retries_onedrive_share_lock(tmp_path: Path, monkeypatch) -> None:
    """WinError 32 on chat.md uses the same retry as transcript.md."""
    monkeypatch.setattr("jazz_scribe.meeting_store.time.sleep", lambda _s: None)
    store = MeetingStore(tmp_path / "OneDrive" / "Документы", "чат")
    opens = {"n": 0}
    real_open = Path.open

    def flaky_open(self: Path, *args: object, **kwargs: object):  # noqa: ANN001
        mode = args[0] if args else kwargs.get("mode", "r")
        if self.name == "chat.md" and mode == "a":
            opens["n"] += 1
            if opens["n"] < 3:
                raise _sharing_oserror()
        return real_open(self, *args, **kwargs)

    with patch.object(Path, "open", flaky_open):
        assert store.append_chat(_chat("пауза на пять минут")) is True

    assert opens["n"] >= 3
    text = store.chat_md_path.read_text(encoding="utf-8")
    assert "пауза на пять минут" in text
    assert "Анна" in text


def test_chat_md_share_lock_still_raises_when_it_persists(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr("jazz_scribe.meeting_store.time.sleep", lambda _s: None)
    store = MeetingStore(tmp_path, "chat-stuck")
    real_open = Path.open

    def locked_open(self: Path, *args: object, **kwargs: object):  # noqa: ANN001
        mode = args[0] if args else kwargs.get("mode", "r")
        if self.name == "chat.md" and mode == "a":
            raise _sharing_oserror()
        return real_open(self, *args, **kwargs)

    with patch.object(Path, "open", locked_open):
        with pytest.raises(OSError) as ei:
            store.append_chat(_chat("эта реплика чата не должна исчезнуть молча"))
    assert getattr(ei.value, "winerror", None) == 32
    assert "эта реплика чата" not in store.chat_md_path.read_text(encoding="utf-8")
