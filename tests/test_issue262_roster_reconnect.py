"""Synthetic regressions for #262: overlap rejoin, script change, scribeLocal."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.asr.polish import PolishOptions
from jazz_scribe.llm.extractive import build_extractive_protocol
from jazz_scribe.llm.render import render_protocol_md
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.roster import Roster, normalize_participant_name_key
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.types import MeetingEvent


class _FixedPhraseAsr:
    name = "mock"
    model = "fixed"
    cpu_threads = 1

    def transcribe(self, segment: AudioSegment) -> str:
        return "synthetic utterance after reconnect"


def test_normalize_name_key_transliterates_cyrillic_latin() -> None:
    assert normalize_participant_name_key("Фамилия Имя") == normalize_participant_name_key(
        "Familiya Imya"
    )
    assert normalize_participant_name_key("Имя Фамилия") == normalize_participant_name_key(
        "Familiya Imya"
    )


def test_roster_overlap_join_before_left_same_name(tmp_path: Path) -> None:
    """New session id arrives 12s before participant_left of the old id."""
    store = MeetingStore(tmp_path, "overlap-same")
    roster = Roster(store)
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-21T10:00:00Z",
            type="participant_joined",
            participant_id="sess-1",
            participant_name="P1 Synthetic",
        )
    )
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-21T10:13:38Z",
            type="participant_joined",
            participant_id="sess-2",
            participant_name="P1 Synthetic",
        )
    )
    # While both ids are live, keep two rows (two different people may share a name).
    assert len(roster.participants) == 2
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-21T10:13:50Z",
            type="participant_left",
            participant_id="sess-1",
            participant_name="P1 Synthetic",
        )
    )
    assert len(roster.participants) == 1
    row = roster.participants[0]
    assert row.id == "sess-1"
    assert row.rejoin_count == 1
    assert "sess-2" in row.aliases
    assert row.left_at is None
    assert roster.resolve_canonical_id("sess-2") == "sess-1"


def test_roster_overlap_cyrillic_then_latin_name(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "overlap-script")
    roster = Roster(store)
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-21T11:00:00Z",
            type="participant_joined",
            participant_id="b3",
            participant_name="Фамилия Имя",
        )
    )
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-21T11:00:05Z",
            type="participant_left",
            participant_id="b3",
            participant_name="Фамилия Имя",
        )
    )
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-21T11:00:06Z",
            type="participant_joined",
            participant_id="b4",
            participant_name="Фамилия Имя",
        )
    )
    assert len(roster.participants) == 1
    assert roster.participants[0].rejoin_count == 1
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-21T11:02:30Z",
            type="participant_joined",
            participant_id="b5",
            participant_name="Familiya Imya",
        )
    )
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-21T11:02:34Z",
            type="participant_left",
            participant_id="b4",
            participant_name="Фамилия Имя",
        )
    )
    assert len(roster.participants) == 1
    row = roster.participants[0]
    assert row.id == "b3"
    assert "b4" in row.aliases
    assert "b5" in row.aliases
    assert row.left_at is None


def test_roster_does_not_merge_overlap_when_identities_differ(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "overlap-ids")
    roster = Roster(store)
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-21T12:00:00Z",
            type="participant_joined",
            participant_id="a1",
            participant_name="Alex Synthetic",
            detail={"userId": "user-one"},
        )
    )
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-21T12:00:10Z",
            type="participant_joined",
            participant_id="a2",
            participant_name="Alex Synthetic",
            detail={"userId": "user-two"},
        )
    )
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-21T12:00:20Z",
            type="participant_left",
            participant_id="a1",
            participant_name="Alex Synthetic",
        )
    )
    assert len(roster.participants) == 2


def test_identity_overlap_leave_does_not_mark_canonical_left(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "id-overlap")
    roster = Roster(store)
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-21T13:00:00Z",
            type="participant_joined",
            participant_id="old",
            participant_name="P1 Synthetic",
            detail={"identity": "stable-1"},
        )
    )
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-21T13:10:00Z",
            type="participant_joined",
            participant_id="new",
            participant_name="P1 Synthetic",
            detail={"identity": "stable-1"},
        )
    )
    assert len(roster.participants) == 1
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-21T13:10:08Z",
            type="participant_left",
            participant_id="old",
            participant_name="P1 Synthetic",
        )
    )
    assert roster.participants[0].left_at is None
    assert roster.resolve_canonical_id("new") == "old"


def test_scribe_local_bot_excluded_from_protocol_participants(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "bot-roster")
    roster = Roster(store)
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-21T14:00:00Z",
            type="participant_joined",
            participant_id="bot-1",
            participant_name=" Протоколист (запись)",
            detail={"scribeLocal": True, "bot": True, "isLocal": True, "local": True},
        )
    )
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-21T14:00:01Z",
            type="participant_joined",
            participant_id="p1",
            participant_name="P1 Synthetic",
        )
    )
    names = [p.name for p in roster.participants]
    assert names == ["P1 Synthetic"]
    protocol = build_extractive_protocol(
        transcript_lines=["[2026-12-21T14:00:02Z] P1 Synthetic: synthetic utterance one"],
        participants=store.read_participants_raw(),
    )
    md = render_protocol_md(protocol)
    people = md.split("## Участники", 1)[1].split("##", 1)[0]
    assert "Протоколист" not in people
    assert "P1 Synthetic" in people


def test_pipeline_transcript_uses_canonical_id_after_overlap_merge(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "overlap-asr")
    pipe = MeetingPipeline(
        store,
        _FixedPhraseAsr(),
        window_seconds=0.5,
        segment_mode="fixed",
        async_asr=False,
        auto_defer_asr=False,
        polish=PolishOptions(enabled=False),
    )
    pipe.handle_event_payload(
        {
            "ts": "2026-12-21T15:00:00Z",
            "type": "participant_joined",
            "participant_id": "sess-1",
            "participant_name": "P1 Synthetic",
        }
    )
    pipe.handle_event_payload(
        {
            "ts": "2026-12-21T15:13:38Z",
            "type": "participant_joined",
            "participant_id": "sess-2",
            "participant_name": "P1 Synthetic",
        }
    )
    pipe.handle_event_payload(
        {
            "ts": "2026-12-21T15:13:50Z",
            "type": "participant_left",
            "participant_id": "sess-1",
            "participant_name": "P1 Synthetic",
        }
    )
    pipe._transcribe_and_flush(
        AudioSegment(
            participant_id="sess-2",
            seq_start=0,
            seq_end=1,
            sample_rate=16_000,
            pcm16_le=b"\x00\x10" * 1600,
            captured_at="2026-12-21T15:14:00Z",
        )
    )
    rows = store.read_jsonl_objects(store.transcript_jsonl_path)
    assert rows
    assert rows[-1]["participant_id"] == "sess-1"
    assert rows[-1]["participant_name"] == "P1 Synthetic"


def test_roster_restart_after_overlap_alias_leave_closes_participant(tmp_path: Path) -> None:
    """Resume must not keep a merged person present after the live alias leaves."""
    store = MeetingStore(tmp_path, "overlap-resume")
    roster = Roster(store)
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-21T16:00:00Z",
            type="participant_joined",
            participant_id="sess-1",
            participant_name="P1 Synthetic",
        )
    )
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-21T16:13:38Z",
            type="participant_joined",
            participant_id="sess-2",
            participant_name="P1 Synthetic",
        )
    )
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-21T16:13:50Z",
            type="participant_left",
            participant_id="sess-1",
            participant_name="P1 Synthetic",
        )
    )
    assert roster.participants[0].left_at is None
    assert roster.participants[0].rejoin_count == 1

    resumed = Roster(store)
    resumed.handle_event(
        MeetingEvent(
            ts="2026-12-21T16:14:00Z",
            type="participant_joined",
            participant_id="sess-2",
            participant_name="P1 Synthetic",
        )
    )
    assert resumed.participants[0].rejoin_count == 1
    assert resumed.participants[0].left_at is None
    resumed.handle_event(
        MeetingEvent(
            ts="2026-12-21T16:40:00Z",
            type="participant_left",
            participant_id="sess-2",
            participant_name="P1 Synthetic",
        )
    )
    assert len(resumed.participants) == 1
    assert resumed.participants[0].id == "sess-1"
    assert resumed.participants[0].left_at == "2026-12-21T16:40:00Z"
