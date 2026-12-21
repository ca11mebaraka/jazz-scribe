"""In-memory participant roster with rejoin tracking and identity merge."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from jazz_scribe.chat_sanitize import sanitize_display_name
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.types import EventType, MeetingEvent, ParticipantRecord

# Name-only merge after leave→join (reconnect with a new SDK session id).
_NAME_REJOIN_WINDOW = timedelta(minutes=30)
# Join-before-left: old id often lingers a few seconds after the new session appears.
_OVERLAP_REJOIN_WINDOW = timedelta(seconds=60)

# Practical RU→Latn for display-name keys (casefold input). Not a full ISO 9 table.
_CYR_TO_LAT = {
    "а": "a",
    "б": "b",
    "в": "v",
    "г": "g",
    "д": "d",
    "е": "e",
    "ж": "zh",
    "з": "z",
    "и": "i",
    "й": "y",
    "к": "k",
    "л": "l",
    "м": "m",
    "н": "n",
    "о": "o",
    "п": "p",
    "р": "r",
    "с": "s",
    "т": "t",
    "у": "u",
    "ф": "f",
    "х": "kh",
    "ц": "ts",
    "ч": "ch",
    "ш": "sh",
    "щ": "shch",
    "ъ": "",
    "ы": "y",
    "ь": "",
    "э": "e",
    "ю": "yu",
    "я": "ya",
}


def _safe_participant_name(raw: str | None, *, fallback: str) -> str:
    """Blank, newline-only, and bidi-only names become fallback (usually the id)."""
    return sanitize_display_name(raw, fallback=fallback)


def _transliterate_token(token: str) -> str:
    return "".join(_CYR_TO_LAT.get(ch, ch) for ch in token)


def normalize_participant_name_key(name: str) -> str:
    """Casefold, ё→е, Cyrillic→Latn, sort tokens — «Имя Фамилия» ≡ «Familiya Imya»."""
    text = (name or "").casefold().replace("ё", "е")
    tokens = [_transliterate_token(t) for t in text.split() if t]
    tokens = [t for t in tokens if t]
    return " ".join(sorted(tokens))


def extract_stable_identity(detail: dict | None) -> str | None:
    """Pull a durable SDK identity from bridge event detail / snapshot."""
    if not isinstance(detail, dict):
        return None
    candidates: list[object] = [
        detail.get("identity"),
        detail.get("userId"),
        detail.get("user_id"),
        detail.get("sub"),
        detail.get("accountId"),
        detail.get("externalId"),
    ]
    user = detail.get("user")
    if isinstance(user, dict):
        candidates.extend(
            [
                user.get("id"),
                user.get("userId"),
                user.get("sub"),
                user.get("identity"),
            ]
        )
    for raw in candidates:
        if isinstance(raw, str) and raw.strip():
            return raw.strip()
    return None


def is_scribe_local_detail(detail: dict | None) -> bool:
    """Local recording bot from bridge snapshot (scribeLocal / isLocal / local)."""
    if not isinstance(detail, dict):
        return False
    return bool(detail.get("scribeLocal") or detail.get("local") or detail.get("isLocal"))


def _identities_conflict(left: str | None, right: str | None) -> bool:
    return bool(left and right and left != right)


def _parse_event_ts(ts: str | None) -> datetime | None:
    raw = (ts or "").strip()
    if not raw:
        return None
    try:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class Roster:
    def __init__(self, store: MeetingStore) -> None:
        self._store = store
        # Canonical session id → record (protocol / participants.json rows).
        self._by_id: dict[str, ParticipantRecord] = {}
        # Alias / reconnect session id → canonical id.
        self._session_to_canonical: dict[str, str] = {}
        self._identity_to_canonical: dict[str, str] = {}
        self._live_sessions: set[str] = set()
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
            identity_raw = row.get("identity")
            identity = (
                str(identity_raw).strip()
                if isinstance(identity_raw, str) and identity_raw.strip()
                else None
            )
            aliases_raw = row.get("aliases") or []
            aliases: list[str] = []
            if isinstance(aliases_raw, list):
                for a in aliases_raw:
                    s = str(a or "").strip()
                    if s and s != pid and s not in aliases:
                        aliases.append(s)
            rec = ParticipantRecord(
                id=pid,
                name=name,
                joined_at=joined_at,
                left_at=left_at,
                rejoin_count=max(0, rejoin_count),
                identity=identity,
                aliases=aliases,
            )
            self._by_id[pid] = rec
            self._session_to_canonical[pid] = pid
            for alias in aliases:
                self._session_to_canonical[alias] = pid
            if identity:
                self._identity_to_canonical[identity] = pid
        self._restore_live_sessions()

    def _restore_live_sessions(self) -> None:
        """Rebuild in-room session ids from events.jsonl after process resume.

        After overlap-merge the canonical id is often the *old* session that
        already left; the person is still present under an alias. Seeding
        ``_live_sessions`` from ``left_at is None`` would keep that canonical
        id live forever when the alias later leaves.
        """
        live: set[str] = set()
        saw_roster_event = False
        for row in self._store.read_events():
            if not isinstance(row, dict):
                continue
            typ = str(row.get("type") or "")
            pid = str(row.get("participant_id") or "").strip()
            if not pid:
                continue
            if typ == EventType.PARTICIPANT_JOINED.value:
                saw_roster_event = True
                detail = row.get("detail") if isinstance(row.get("detail"), dict) else {}
                if is_scribe_local_detail(detail):
                    continue
                live.add(pid)
            elif typ in {
                EventType.PARTICIPANT_LEFT.value,
                EventType.PARTICIPANT_KICKED.value,
            }:
                saw_roster_event = True
                live.discard(pid)
        if saw_roster_event:
            self._live_sessions = live
            return
        # Tests / truncated journals: no roster events — keep previous heuristic.
        for rec in self._by_id.values():
            if rec.left_at is None:
                self._live_sessions.add(rec.id)

    @property
    def participants(self) -> list[ParticipantRecord]:
        return list(self._by_id.values())

    def resolve_canonical_id(self, session_id: str | None) -> str | None:
        if not session_id:
            return None
        return self._session_to_canonical.get(session_id, session_id)

    def canonical_name(self, session_id: str | None) -> str | None:
        rec = self._canonical_record(session_id) if session_id else None
        return rec.name if rec is not None else None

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

    def _canonical_record(self, session_id: str) -> ParticipantRecord | None:
        canon = self._session_to_canonical.get(session_id, session_id)
        return self._by_id.get(canon)

    def _link_session(self, session_id: str, canonical_id: str) -> None:
        self._session_to_canonical[session_id] = canonical_id
        rec = self._by_id.get(canonical_id)
        if rec is None:
            return
        if session_id != canonical_id and session_id not in rec.aliases:
            rec.aliases.append(session_id)

    def _has_live_session(self, rec: ParticipantRecord) -> bool:
        if rec.id in self._live_sessions:
            return True
        return any(alias in self._live_sessions for alias in rec.aliases)

    def _find_merge_target(
        self,
        *,
        session_id: str,
        name: str,
        identity: str | None,
        event_ts: str,
    ) -> ParticipantRecord | None:
        if identity:
            canon = self._identity_to_canonical.get(identity)
            if canon and canon != session_id:
                rec = self._by_id.get(canon)
                if rec is not None:
                    return rec
        name_key = normalize_participant_name_key(name)
        if not name_key:
            return None
        join_dt = _parse_event_ts(event_ts)
        for rec in self._by_id.values():
            if rec.id == session_id or session_id in rec.aliases:
                continue
            # Never merge two currently present people on name alone.
            if rec.left_at is None:
                continue
            if _identities_conflict(rec.identity, identity):
                continue
            if normalize_participant_name_key(rec.name) != name_key:
                continue
            if join_dt is None:
                # Without parseable timestamps, name-only merge is too risky.
                continue
            left_dt = _parse_event_ts(rec.left_at)
            if left_dt is None:
                continue
            if join_dt < left_dt:
                continue
            if join_dt - left_dt > _NAME_REJOIN_WINDOW:
                continue
            return rec
        return None

    def _merge_into(
        self,
        existing: ParticipantRecord,
        *,
        session_id: str,
        name: str,
        identity: str | None,
        event_ts: str,
    ) -> None:
        existing.name = name
        existing.left_at = None
        existing.rejoin_count += 1
        if identity:
            existing.identity = identity
            self._identity_to_canonical[identity] = existing.id
        self._link_session(session_id, existing.id)

    def _on_join(self, event: MeetingEvent) -> None:
        pid = event.participant_id
        if not pid:
            return
        if is_scribe_local_detail(event.detail):
            return
        name = _safe_participant_name(event.participant_name, fallback=pid)
        identity = extract_stable_identity(event.detail)
        already_live = pid in self._live_sessions
        self._live_sessions.add(pid)

        if pid in self._session_to_canonical:
            existing = self._by_id[self._session_to_canonical[pid]]
            existing.name = name
            existing.left_at = None
            # Resume / duplicate snapshot of an already-live session is not a rejoin.
            if not already_live:
                existing.rejoin_count += 1
                existing.joined_at = event.ts
            if identity:
                existing.identity = identity
                self._identity_to_canonical[identity] = existing.id
            self._link_session(pid, existing.id)
            return

        merge = self._find_merge_target(
            session_id=pid, name=name, identity=identity, event_ts=event.ts
        )
        if merge is not None:
            self._merge_into(
                merge, session_id=pid, name=name, identity=identity, event_ts=event.ts
            )
            return

        rec = ParticipantRecord(
            id=pid,
            name=name,
            joined_at=event.ts,
            identity=identity,
        )
        self._by_id[pid] = rec
        self._session_to_canonical[pid] = pid
        if identity:
            self._identity_to_canonical[identity] = pid

    def _fold_survivor_into(
        self, canonical: ParticipantRecord, survivor: ParticipantRecord
    ) -> None:
        if survivor.identity and not canonical.identity:
            canonical.identity = survivor.identity
        if canonical.identity:
            self._identity_to_canonical[canonical.identity] = canonical.id
        canonical.name = survivor.name
        canonical.left_at = None
        canonical.rejoin_count += 1
        self._link_session(survivor.id, canonical.id)
        for alias in list(survivor.aliases):
            self._link_session(alias, canonical.id)
        self._by_id.pop(survivor.id, None)

    def _maybe_overlap_merge(self, leaving: ParticipantRecord, leave_ts: str) -> None:
        """After old id leaves, fold a unique same-name session that joined during overlap."""
        if leaving.left_at is None:
            return
        name_key = normalize_participant_name_key(leaving.name)
        if not name_key:
            return
        leave_dt = _parse_event_ts(leave_ts)
        joined_dt = _parse_event_ts(leaving.joined_at)
        if leave_dt is None or joined_dt is None:
            return
        matches: list[ParticipantRecord] = []
        for rec in self._by_id.values():
            if rec.id == leaving.id:
                continue
            if rec.left_at is not None:
                continue
            if _identities_conflict(leaving.identity, rec.identity):
                continue
            if normalize_participant_name_key(rec.name) != name_key:
                continue
            surv_join = _parse_event_ts(rec.joined_at)
            if surv_join is None:
                continue
            if surv_join < joined_dt or surv_join > leave_dt:
                continue
            if leave_dt - surv_join > _OVERLAP_REJOIN_WINDOW:
                continue
            matches.append(rec)
        if len(matches) != 1:
            return
        self._fold_survivor_into(leaving, matches[0])

    def _on_leave(self, event: MeetingEvent) -> None:
        pid = event.participant_id
        if not pid:
            return
        self._live_sessions.discard(pid)
        existing = self._canonical_record(pid)
        if existing is None:
            return
        if self._has_live_session(existing):
            existing.left_at = None
            return
        existing.left_at = event.ts
        self._maybe_overlap_merge(existing, event.ts)

    def _on_update(self, event: MeetingEvent) -> None:
        pid = event.participant_id
        if not pid:
            return
        if is_scribe_local_detail(event.detail):
            return
        existing = self._canonical_record(pid)
        if existing is None:
            return
        cleaned = _safe_participant_name(event.participant_name, fallback="")
        if cleaned:
            existing.name = cleaned
        identity = extract_stable_identity(event.detail)
        if identity:
            existing.identity = identity
            self._identity_to_canonical[identity] = existing.id
            self._link_session(pid, existing.id)
