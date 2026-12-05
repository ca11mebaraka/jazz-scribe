"""Backward compatibility: 0.1.x run_meta / transcript / events / evals state."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from jazz_scribe.cli import main
from jazz_scribe.errors_ru import EXIT_OK
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.selftest.evals_loop import EvalsState

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "compat_0_1"


def test_legacy_run_meta_loads_and_merges_metrics(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "legacy-meta")
    shutil.copy(FIXTURES / "run_meta_v0_1_0.json", store.meta_path)
    meta = store.read_meta()
    assert meta["app_version"] == "0.1.0"
    assert meta["asr"] == "mock"
    # New writer must preserve unknown/legacy keys when updating.
    merged = dict(meta)
    merged["asr_chunks"] = 0
    store.write_meta(merged)
    again = store.read_meta()
    assert again["app_version"] == "0.1.0"
    assert again["asr_chunks"] == 0


def test_legacy_run_meta_v0_1_12(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "legacy-meta-12")
    shutil.copy(FIXTURES / "run_meta_v0_1_12.json", store.meta_path)
    meta = store.read_meta()
    assert meta["app_version"] == "0.1.12"
    assert meta.get("meeting_id") == "legacy-room"


def test_legacy_transcript_jsonl_without_raw_text(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "legacy-tr")
    shutil.copy(FIXTURES / "transcript_v0_1_0.jsonl", store.transcript_jsonl_path)
    segs = store.read_transcript_segments()
    assert len(segs) == 2
    assert "raw_text" not in segs[0]  # legacy rows omit the field
    assert segs[0]["participant_name"] == "Алиса"
    assert segs[1]["text"] == "Добрый день"


def test_legacy_events_and_participants(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "legacy-ev")
    shutil.copy(FIXTURES / "events_v0_1_0.jsonl", store.events_path)
    shutil.copy(FIXTURES / "participants_v0_1_0.json", store.participants_path)
    events = store.read_events()
    assert events[0]["type"] == "meeting_started"
    people = store.read_participants_raw()
    assert people[0]["name"] == "Алиса"


def test_legacy_evals_state_without_schema_field(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    shutil.copy(FIXTURES / "evals_state_v0_1_0.json", path)
    state = EvalsState.load(path)
    assert state.schema == 1  # defaulted
    assert state.target_tier == 0
    assert state.streak_pass == 1
    assert state.last_run_id == "run-old-1"
    # Round-trip save adds schema for newer readers.
    out = tmp_path / "state-out.json"
    state.save(out)
    raw = json.loads(out.read_text(encoding="utf-8"))
    assert raw["schema"] == 1


def test_protocol_cli_reads_legacy_meeting_folder(tmp_path: Path) -> None:
    meeting = tmp_path / "legacy-proto"
    meeting.mkdir()
    shutil.copy(FIXTURES / "run_meta_v0_1_0.json", meeting / "run_meta.json")
    shutil.copy(FIXTURES / "transcript_v0_1_0.jsonl", meeting / "transcript.jsonl")
    (meeting / "transcript.md").write_text(
        "[2026-01-01T10:00:00Z] Алиса: Привет, коллеги\n"
        "[2026-01-01T10:00:06Z] Боб: Добрый день\n",
        encoding="utf-8",
    )
    shutil.copy(FIXTURES / "participants_v0_1_0.json", meeting / "participants.json")
    code = main(
        [
            "protocol",
            "--meetings-root",
            str(tmp_path),
            "--meeting-id",
            "legacy-proto",
            "--provider",
            "none",
        ]
    )
    assert code == EXIT_OK
    assert (meeting / "protocol.md").is_file()
    text = (meeting / "protocol.md").read_text(encoding="utf-8")
    assert text.strip()
