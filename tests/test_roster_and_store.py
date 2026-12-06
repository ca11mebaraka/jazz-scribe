from __future__ import annotations

import json
import os
import stat
from pathlib import Path

from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.roster import Roster
from jazz_scribe.types import MeetingEvent


def test_rejoin_updates_participants(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "m1")
    roster = Roster(store)
    roster.handle_event(
        MeetingEvent(
            ts="t1",
            type="participant_joined",
            participant_id="bob",
            participant_name="Боб",
        )
    )
    roster.handle_event(
        MeetingEvent(
            ts="t2",
            type="participant_left",
            participant_id="bob",
            participant_name="Боб",
        )
    )
    roster.handle_event(
        MeetingEvent(
            ts="t3",
            type="participant_joined",
            participant_id="bob",
            participant_name="Боб",
        )
    )
    bob = next(p for p in roster.participants if p.id == "bob")
    assert bob.rejoin_count == 1
    assert bob.left_at is None
    data = json.loads(store.participants_path.read_text(encoding="utf-8"))
    assert data[0]["rejoin_count"] == 1
    events = store.events_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(events) == 3


def test_meeting_store_chat_header_uses_sanitized_id(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "evil\n# injected")
    text = store.chat_md_path.read_text(encoding="utf-8")
    title = text.splitlines()[0]
    # Newline in raw id must not create a second markdown heading line.
    assert title.startswith("# Чат встречи ")
    assert "\n" not in title
    assert store.meeting_id == title.removeprefix("# Чат встречи ").strip()
    assert "\n" not in store.meeting_id


def test_roster_seeds_from_disk_on_process_resume(tmp_path: Path) -> None:
    """New Roster/MeetingPipeline on the same folder must keep rejoin history."""
    store = MeetingStore(tmp_path, "roster-resume")
    first = Roster(store)
    first.handle_event(
        MeetingEvent(
            ts="t1",
            type="participant_joined",
            participant_id="p0",
            participant_name="Алиса",
        )
    )
    first.handle_event(
        MeetingEvent(
            ts="t2",
            type="participant_left",
            participant_id="p0",
            participant_name="Алиса",
        )
    )
    second = Roster(store)
    second.handle_event(
        MeetingEvent(
            ts="t3",
            type="participant_joined",
            participant_id="p0",
            participant_name="Алиса",
        )
    )
    row = json.loads(store.participants_path.read_text(encoding="utf-8"))[0]
    assert row["rejoin_count"] == 1
    assert row["left_at"] is None
    alice = next(p for p in second.participants if p.id == "p0")
    assert alice.rejoin_count == 1


def test_meeting_store_uses_private_permissions_on_posix(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "secure")
    store.append_event(
        MeetingEvent(ts="t1", type="meeting_started", detail={"mode": "test"})
    )
    store.append_transcript_segment(
        type(
            "Segment",
            (),
            {
                "to_dict": lambda self: {"participant_id": "alice", "text": "hi"},
                "markdown_line": lambda self: "- alice: hi",
            },
        )()
    )
    store.write_protocol({"summary": "hi"}, "# protocol\n")

    if os.name == "nt":
        return

    assert stat.S_IMODE(store.path.stat().st_mode) == 0o700
    assert stat.S_IMODE(store.participants_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(store.events_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(store.transcript_jsonl_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(store.transcript_md_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(store.chat_md_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(store.protocol_json_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(store.protocol_md_path.stat().st_mode) == 0o600
