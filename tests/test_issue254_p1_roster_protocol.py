"""Synthetic regressions for #254 P1: roster merge + protocol guards."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.llm.extractive import build_extractive_protocol
from jazz_scribe.llm.render import render_protocol_md
from jazz_scribe.llm.types import ActionItem, Discussion, MeetingProtocol, ProtocolParticipant
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.roster import (
    Roster,
    extract_stable_identity,
    normalize_participant_name_key,
)
from jazz_scribe.types import MeetingEvent


def test_normalize_name_key_sorts_tokens() -> None:
    assert normalize_participant_name_key("P1 Synthetic") == normalize_participant_name_key(
        "Synthetic P1"
    )
    assert "ё" not in normalize_participant_name_key("Алёна Тест")


def test_roster_merge_by_identity_across_session_ids(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "roster-id")
    roster = Roster(store)
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-17T10:00:00Z",
            type="participant_joined",
            participant_id="sess-a",
            participant_name="P1 Synthetic",
            detail={"identity": "user-stable-1", "userId": "user-stable-1"},
        )
    )
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-17T10:05:00Z",
            type="participant_left",
            participant_id="sess-a",
            participant_name="P1 Synthetic",
        )
    )
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-17T10:06:00Z",
            type="participant_joined",
            participant_id="sess-b",
            participant_name="Synthetic P1",
            detail={"identity": "user-stable-1"},
        )
    )
    assert len(roster.participants) == 1
    row = roster.participants[0]
    assert row.id == "sess-a"
    assert row.rejoin_count >= 1
    assert "sess-b" in row.aliases
    assert row.identity == "user-stable-1"
    data = json.loads(store.participants_path.read_text(encoding="utf-8"))
    assert len(data) == 1
    assert data[0]["aliases"] == ["sess-b"]


def test_roster_merge_by_normalized_name_after_leave(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "roster-name")
    roster = Roster(store)
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-17T11:00:00Z",
            type="participant_joined",
            participant_id="id-a",
            participant_name="P1 Synthetic",
        )
    )
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-17T11:01:00Z",
            type="participant_left",
            participant_id="id-a",
            participant_name="P1 Synthetic",
        )
    )
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-17T11:02:00Z",
            type="participant_joined",
            participant_id="id-b",
            participant_name="Synthetic P1",
        )
    )
    assert len(roster.participants) == 1
    assert roster.participants[0].rejoin_count == 1
    assert "id-b" in roster.participants[0].aliases


def test_roster_does_not_merge_two_active_similar_names(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "roster-active")
    roster = Roster(store)
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-17T12:00:00Z",
            type="participant_joined",
            participant_id="a1",
            participant_name="Alex Synthetic",
        )
    )
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-17T12:00:01Z",
            type="participant_joined",
            participant_id="a2",
            participant_name="Synthetic Alex",
        )
    )
    assert len(roster.participants) == 2


def test_roster_rename_same_id(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "roster-rename")
    roster = Roster(store)
    roster.handle_event(
        MeetingEvent(
            ts="t1",
            type="participant_joined",
            participant_id="u1",
            participant_name="Old Synthetic",
        )
    )
    roster.handle_event(
        MeetingEvent(
            ts="t2",
            type="participant_updated",
            participant_id="u1",
            participant_name="New Synthetic",
        )
    )
    assert len(roster.participants) == 1
    assert roster.participants[0].name == "New Synthetic"


def test_extract_stable_identity_from_detail() -> None:
    assert extract_stable_identity({"userId": "u9"}) == "u9"
    assert extract_stable_identity({"user": {"id": "nested"}}) == "nested"
    assert extract_stable_identity({}) is None


def test_noisy_transcript_gets_neutral_topic() -> None:
    lines = [
        "[2026-12-17T10:00:00Z] P1 Synthetic: ну вот будет сделать потом как-то",
        "[2026-12-17T10:00:05Z] P2 Synthetic: ээ да ладно короче",
        "[2026-12-17T10:00:10Z] P1 Synthetic: lorem ipsum dolor sit amet speech fragment",
        "[2026-12-17T10:00:15Z] P2 Synthetic: ещё одна случайная устная фраза без маркеров",
    ]
    participants = [
        {"id": "p1", "name": "P1 Synthetic"},
        {"id": "p2", "name": "P2 Synthetic"},
    ]
    protocol = build_extractive_protocol(transcript_lines=lines, participants=participants)
    assert protocol.topic.startswith("Встреча ") or protocol.topic == "Без выявленной темы"
    assert protocol.topic != "будет сделать"
    assert "будет сделать" not in protocol.topic


def test_empty_action_and_discussion_not_rendered() -> None:
    protocol = MeetingProtocol(
        topic="Встреча 2026-12-17",
        participants=[ProtocolParticipant(name="P1 Synthetic")],
        summary="Кратко.",
        key_discussions=[
            Discussion(title="Основное обсуждение", points=[" ", "", "нормальный пункт"]),
        ],
        decisions=[],
        action_items=[
            ActionItem(what="", owner=None),
            ActionItem(what="   ", owner="без исполнителя"),
            ActionItem(what="подготовить отчёт", owner="P1 Synthetic"),
        ],
        open_questions=["", "что дальше?"],
        meta={"mode": "extractive"},
    )
    md = render_protocol_md(protocol)
    assert "-  " not in md.replace("- нормальный", "")
    assert md.count("- нормальный пункт") == 1
    assert "подготовить отчёт" in md
    assert "**без исполнителя**:    " not in md
    assert "- что дальше?" in md
    # No empty bullet lines under discussions / actions.
    for line in md.splitlines():
        if line.startswith("- ") and line.strip() == "-":
            raise AssertionError(f"empty bullet: {line!r}")
