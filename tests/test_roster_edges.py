"""Roster edge cases: unknown events, rename, leave without join."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.roster import Roster
from jazz_scribe.types import MeetingEvent


def test_leave_unknown_participant_is_safe(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "r1")
    roster = Roster(store)
    roster.handle_event(
        MeetingEvent(
            ts="t1",
            type="participant_left",
            participant_id="ghost",
            participant_name="Ghost",
        )
    )
    assert roster.participants == [] or all(
        p.id != "ghost" or p.left_at for p in roster.participants
    )


def test_missing_participant_id_does_not_crash(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "r0")
    roster = Roster(store)
    for typ in ("participant_joined", "participant_left", "participant_updated"):
        roster.handle_event(
            MeetingEvent(ts="t", type=typ, participant_id=None, participant_name="x")
        )
    assert roster.participants == []


def test_participant_updated_renames(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "r2")
    roster = Roster(store)
    roster.handle_event(
        MeetingEvent(
            ts="t1",
            type="participant_joined",
            participant_id="u1",
            participant_name="Old",
        )
    )
    roster.handle_event(
        MeetingEvent(
            ts="t2",
            type="participant_updated",
            participant_id="u1",
            participant_name="New Name",
        )
    )
    people = json.loads(store.participants_path.read_text(encoding="utf-8"))
    assert people[0]["name"] == "New Name"


def test_unicode_participant_names(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "r3")
    roster = Roster(store)
    roster.handle_event(
        MeetingEvent(
            ts="t1",
            type="participant_joined",
            participant_id="id-佐藤",
            participant_name="佐藤 太郎",
        )
    )
    assert any(p.name == "佐藤 太郎" for p in roster.participants)
