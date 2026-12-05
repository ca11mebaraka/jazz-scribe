"""MeetingStore edge cases: missing files, unicode ids, Windows-ish path chars."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.types import MeetingEvent, ParticipantRecord, TranscriptSegment


def test_read_transcript_and_participants_when_files_removed(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "m-read")
    store.transcript_md_path.unlink()
    store.participants_path.unlink()
    assert store.read_transcript_lines() == []
    assert store.read_participants_raw() == []


def test_read_participants_non_list_json(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "m-bad")
    store.participants_path.write_text('{"not": "a list"}\n', encoding="utf-8")
    assert store.read_participants_raw() == []


def test_unicode_meeting_id_and_participant(tmp_path: Path) -> None:
    meeting_id = "встреча-№1-ёлка"
    store = MeetingStore(tmp_path, meeting_id)
    store.save_participants(
        [
            ParticipantRecord(
                id="спикер-α",
                name="Анна-Мария 佐藤",
                joined_at="t0",
                left_at=None,
                rejoin_count=0,
            )
        ]
    )
    store.append_transcript_segment(
        TranscriptSegment(
            ts_start="t1",
            ts_end="t2",
            participant_id="спикер-α",
            participant_name="Анна-Мария 佐藤",
            text="Привет, мир — café",
            engine="mock",
            model="n/a",
            raw_text="привет мир cafe",
        )
    )
    store.append_event(
        MeetingEvent(ts="t3", type="note", detail={"текст": "юникод"})
    )
    assert store.path.name == meeting_id
    lines = store.read_transcript_lines()
    assert any("café" in ln or "Привет" in ln for ln in lines)
    people = store.read_participants_raw()
    assert people[0]["name"] == "Анна-Мария 佐藤"
    # meta round-trip
    store.write_meta({"meeting_id": meeting_id, "note": "тест"})
    meta = json.loads(store.meta_path.read_text(encoding="utf-8"))
    assert meta["note"] == "тест"


def test_windows_style_relative_nested_root(tmp_path: Path) -> None:
    """Path with spaces and mixed separators-style segments still works via Path."""
    root = tmp_path / "My Meetings" / "Jazz Scribe Data"
    store = MeetingStore(root, "2026-12-06_room")
    store.write_protocol({"summary": "ok", "topic": "t"}, "# t\n\nok\n")
    assert store.protocol_md_path.is_file()
    assert "Jazz Scribe Data" in str(store.path)
