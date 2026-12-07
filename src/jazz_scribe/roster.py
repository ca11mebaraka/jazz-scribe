"""In-memory participant roster with rejoin tracking."""

from __future__ import annotations

from jazz_scribe.chat_sanitize import sanitize_display_name
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.types import EventType, MeetingEvent, ParticipantRecord


def _safe_participant_name(raw: str | None, *, fallback: str) -> str:
    """Blank, newline-only, and bidi-only names become fallback (usually the id)."""
    return sanitize_display_name(raw, fallback=fallback)


class Roster:
    def __init__(self, store: MeetingStore) -> None:
        self._store = store
        self._by_id: dict[str, ParticipantRecord] = {}
        # Resume same meeting folder: seed rejoin history from disk so the
        # first join after process restart increments rejoin_count instead of
        # wiping participants.json.
        self._seed_from_store()

    def _seed_from_store(self) -> None:
        for row in self._store.read_participants_raw():
            if not isinstance(row, dict):
                continue
            pid = str(row.get("id") or "").strip()
            if not pid:
                continue
            name = _safe_participant_name(row.get("name"), fallback=pid)
            joined_at = str(row.get("joined_at") or "")
            left_raw = row.get("left_at")
            left_at = str(left_raw) if left_raw not in (None, "") else None
            try:
                rejoin_count = int(row.get("rejoin_count") or 0)
            except (TypeError, ValueError):
                rejoin_count = 0
            self._by_id[pid] = ParticipantRecord(
                id=pid,
                name=name,
                joined_at=joined_at,
                left_at=left_at,
                rejoin_count=max(0, rejoin_count),
            )

    @property
    def participants(self) -> list[ParticipantRecord]:
        return list(self._by_id.values())

    def handle_event(self, event: MeetingEvent) -> None:
        self._store.append_event(event)
        if event.type == EventType.PARTICIPANT_JOINED.value:
            self._on_join(event)
        elif event.type in {
            EventType.PARTICIPANT_LEFT.value,
            EventType.PARTICIPANT_KICKED.value,
        }:
            self._on_leave(event)
        elif event.type == EventType.PARTICIPANT_UPDATED.value:
            self._on_update(event)
        self._store.save_participants(self.participants)

    def _on_join(self, event: MeetingEvent) -> None:
        pid = event.participant_id
        if not pid:
            return
        name = _safe_participant_name(event.participant_name, fallback=pid)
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
        cleaned = _safe_participant_name(event.participant_name, fallback="")
        if cleaned:
            existing.name = cleaned
