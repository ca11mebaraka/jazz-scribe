"""In-memory participant roster with rejoin tracking."""

from __future__ import annotations

from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.types import EventType, MeetingEvent, ParticipantRecord


class Roster:
    def __init__(self, store: MeetingStore) -> None:
        self._store = store
        self._by_id: dict[str, ParticipantRecord] = {}

    @property
    def participants(self) -> list[ParticipantRecord]:
        return list(self._by_id.values())

    def handle_event(self, event: MeetingEvent) -> None:
        self._store.append_event(event)
        if event.type == EventType.PARTICIPANT_JOINED.value:
            self._on_join(event)
        elif event.type == EventType.PARTICIPANT_LEFT.value:
            self._on_leave(event)
        elif event.type == EventType.PARTICIPANT_UPDATED.value:
            self._on_update(event)
        self._store.save_participants(self.participants)

    def _on_join(self, event: MeetingEvent) -> None:
        pid = event.participant_id
        if not pid:
            return
        name = event.participant_name or pid
        existing = self._by_id.get(pid)
        if existing is None:
            self._by_id[pid] = ParticipantRecord(
                id=pid,
                name=name,
                joined_at=event.ts,
            )
            return
        existing.name = name
        existing.left_at = None
        existing.rejoin_count += 1
        existing.joined_at = event.ts

    def _on_leave(self, event: MeetingEvent) -> None:
        pid = event.participant_id
        if not pid:
            return
        existing = self._by_id.get(pid)
        if existing is None:
            return
        existing.left_at = event.ts

    def _on_update(self, event: MeetingEvent) -> None:
        pid = event.participant_id
        if not pid:
            return
        existing = self._by_id.get(pid)
        if existing is None:
            return
        if event.participant_name:
            existing.name = event.participant_name
