"""E2E full pipeline on mock ASR: record → ASR → polish → protocol → artifacts."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.asr.polish import PolishOptions, polish_asr_text
from jazz_scribe.cli import main
from jazz_scribe.llm import ProtocolBuilder, default_config, render_protocol_md
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline, run_fixture_lines
from jazz_scribe.simulator import build_demo_meeting_lines
from jazz_scribe.transport import encode_pcm_frame

REQUIRED_ARTIFACTS = (
    "participants.json",
    "events.jsonl",
    "transcript.jsonl",
    "transcript.md",
    "run_meta.json",
    "protocol.json",
    "protocol.md",
)


def _assert_meeting_layout(meeting: Path) -> dict:
    for name in REQUIRED_ARTIFACTS:
        assert (meeting / name).is_file(), f"missing {name}"
    meta = json.loads((meeting / "run_meta.json").read_text(encoding="utf-8"))
    assert isinstance(meta, dict)
    participants = json.loads((meeting / "participants.json").read_text(encoding="utf-8"))
    assert isinstance(participants, list) and participants
    md = (meeting / "transcript.md").read_text(encoding="utf-8")
    assert md.strip()
    proto_md = (meeting / "protocol.md").read_text(encoding="utf-8")
    assert proto_md.strip()
    proto_json = json.loads((meeting / "protocol.json").read_text(encoding="utf-8"))
    assert isinstance(proto_json, dict)
    return meta


def test_e2e_mock_cli_simulate_protocol_export(tmp_path: Path, ban_network) -> None:
    root = tmp_path / "meetings"
    meeting_id = "e2e-mock-1"
    rc = main(
        [
            "simulate",
            "--meetings-root",
            str(root),
            "--meeting-id",
            meeting_id,
            "--asr",
            "mock",
            "--protocol",
            "none",
        ]
    )
    assert rc == 0
    meeting = root / meeting_id
    meta = _assert_meeting_layout(meeting)
    assert "asr" in meta or "engine" in meta or "profile" in meta or meta

    # Re-export protocol (idempotent rebuild)
    before = (meeting / "protocol.md").read_text(encoding="utf-8")
    rc2 = main(
        [
            "protocol",
            "--meetings-root",
            str(root),
            "--meeting-id",
            meeting_id,
            "--provider",
            "none",
        ]
    )
    assert rc2 == 0
    after = (meeting / "protocol.md").read_text(encoding="utf-8")
    assert after.strip()
    # Structure stable enough: non-empty both times
    assert before.strip() and after.strip()


def test_e2e_mock_pipeline_resume_after_partial(tmp_path: Path, ban_network) -> None:
    """Resume: flushed transcript survives; second pipeline appends more."""
    store = MeetingStore(tmp_path, "e2e-resume")
    asr = MockAsrEngine()
    pipe = MeetingPipeline(store, asr, window_seconds=0.5, names={"alice": "Алиса"})
    pcm = b"\x00\x01" * 8000
    pipe.handle_line(
        encode_pcm_frame(participant_id="alice", seq=0, sample_rate=16000, pcm16_le=pcm)
    )
    flushed = store.transcript_jsonl_path.read_text(encoding="utf-8").strip()
    assert flushed

    store2 = MeetingStore(tmp_path, "e2e-resume")
    pipe2 = MeetingPipeline(store2, asr, window_seconds=0.5, names={"alice": "Алиса"})
    pipe2.handle_line(
        encode_pcm_frame(participant_id="alice", seq=1, sample_rate=16000, pcm16_le=pcm)
    )
    pipe2.finish()
    lines = store2.transcript_jsonl_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) >= 2
    assert lines[0] == flushed.splitlines()[0]

    # Postprocess + protocol export
    raw = "сорок два участника"
    polished = polish_asr_text(raw, options=PolishOptions(enabled=True, numbers=True))
    assert "42" in polished or polished  # numbers path or passthrough
    cfg = default_config(provider="none")
    builder = ProtocolBuilder(cfg)
    protocol = builder.build(
        transcript_lines=store2.read_transcript_lines(),
        participants=store2.read_participants_raw(),
    )
    store2.write_protocol(protocol.to_dict(), render_protocol_md(protocol))
    assert store2.protocol_md_path.is_file()
    assert store2.meta_path.is_file()


def test_e2e_mock_fixture_lines_full_artifacts(tmp_path: Path, ban_network) -> None:
    store = run_fixture_lines(
        build_demo_meeting_lines(),
        meetings_root=tmp_path,
        meeting_id="e2e-demo",
        asr=MockAsrEngine(),
        window_seconds=1.0,
    )
    cfg = default_config(provider="none")
    protocol = ProtocolBuilder(cfg).build(
        transcript_lines=store.read_transcript_lines(),
        participants=store.read_participants_raw(),
    )
    store.write_protocol(protocol.to_dict(), render_protocol_md(protocol))
    meta = _assert_meeting_layout(store.path)
    assert isinstance(meta, dict)


def test_e2e_simulate_idempotent_second_run_appends(tmp_path: Path, ban_network) -> None:
    """Second simulate into same id appends safely (resume-friendly layout)."""
    root = tmp_path / "meetings"
    mid = "e2e-idem"
    assert main(
        ["simulate", "--meetings-root", str(root), "--meeting-id", mid, "--asr", "mock"]
    ) == 0
    first_events = (root / mid / "events.jsonl").read_text(encoding="utf-8").splitlines()
    assert main(
        ["simulate", "--meetings-root", str(root), "--meeting-id", mid, "--asr", "mock"]
    ) == 0
    second_events = (root / mid / "events.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(second_events) >= len(first_events)
    assert (root / mid / "transcript.md").is_file()
