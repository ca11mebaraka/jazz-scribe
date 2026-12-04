from __future__ import annotations

import json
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
