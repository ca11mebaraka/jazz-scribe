from __future__ import annotations

from pathlib import Path

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.scribe_commands import ChatCommandsConfig
from jazz_scribe.transport import (
    decode_message,
    encode_chat_message_event,
    encode_message,
    encode_pcm_frame,
)


def _pipe(tmp_path: Path, controls: list[bytes]) -> MeetingPipeline:
    store = MeetingStore(tmp_path, "pause1")
    return MeetingPipeline(
        store,
        build_asr_engine(AsrConfig(engine="mock", vad="energy")),
        window_seconds=0.5,
        names={"alice": "Алиса"},
        chat_commands=ChatCommandsConfig(allow="any"),
        control_sender=lambda data: controls.append(data) or 1,
        chat_source="mock",
    )


def test_pause_drops_pcm_but_keeps_chat(tmp_path: Path) -> None:
    controls: list[bytes] = []
    pipe = _pipe(tmp_path, controls)
    pcm = b"\x00\x40" * 8000
    pipe.handle_line(
        encode_pcm_frame(participant_id="alice", seq=0, sample_rate=16000, pcm16_le=pcm)
    )
    pipe.handle_line(
        encode_chat_message_event(
            message_id="c1",
            text="/scribe pause",
            created_at="2026-12-05T12:00:00Z",
            participant_id="alice",
            participant_name="Алиса",
            source="mock",
        )
    )
    assert pipe.recording_state == "paused"
    # PCM while paused must not feed ASR (no new segments from silence drop path).
    before = pipe.store.transcript_md_path.read_text(encoding="utf-8")
    pipe.handle_line(
        encode_pcm_frame(participant_id="alice", seq=1, sample_rate=16000, pcm16_le=pcm)
    )
    after = pipe.store.transcript_md_path.read_text(encoding="utf-8")
    assert after == before
    # Chat still written for a normal message while paused.
    pipe.handle_line(
        encode_chat_message_event(
            message_id="c2",
            text="всё ещё пишем чат",
            created_at="2026-12-05T12:00:05Z",
            participant_id="alice",
            participant_name="Алиса",
            source="mock",
        )
    )
    chat = pipe.store.chat_jsonl_path.read_text(encoding="utf-8")
    assert "всё ещё пишем чат" in chat
    events = pipe.store.events_path.read_text(encoding="utf-8")
    assert "scribe_state" in events
    assert "paused" in events
    assert "scribe_command" in events
    assert any(b"set_pcm_capture" in c and b"false" in c for c in controls)


def test_resume_restores_pcm_and_state(tmp_path: Path) -> None:
    controls: list[bytes] = []
    pipe = _pipe(tmp_path, controls)
    pipe.pause_recording()
    assert pipe.recording_state == "paused"
    pipe.handle_line(
        encode_chat_message_event(
            message_id="c3",
            text="/scribe resume",
            created_at="2026-12-05T12:01:00Z",
            participant_id="alice",
            participant_name="Алиса",
            source="mock",
        )
    )
    assert pipe.recording_state == "recording"
    assert any(b"set_pcm_capture" in c and b"true" in c for c in controls)
    pcm = b"\x00\x40" * 8000
    pipe.handle_line(
        encode_pcm_frame(participant_id="alice", seq=2, sample_rate=16000, pcm16_le=pcm)
    )
    pipe.finish()
    # finish left state
    assert pipe.recording_state == "left"


def test_acl_deny_does_not_pause(tmp_path: Path) -> None:
    controls: list[bytes] = []
    store = MeetingStore(tmp_path, "acl1")
    pipe = MeetingPipeline(
        store,
        build_asr_engine(AsrConfig(engine="mock", vad="energy")),
        window_seconds=0.5,
        chat_commands=ChatCommandsConfig(allow="whitelist", whitelist_names=["Николай"]),
        control_sender=lambda data: controls.append(data) or 1,
    )
    pipe.handle_line(
        encode_chat_message_event(
            message_id="c4",
            text="/scribe pause",
            created_at="t",
            participant_id="alice",
            participant_name="Алиса",
            source="mock",
        )
    )
    assert pipe.recording_state == "recording"
    events = store.events_path.read_text(encoding="utf-8")
    assert '"accepted": false' in events or '"accepted":false' in events


def test_mock_bridge_style_control_frames(tmp_path: Path) -> None:
    """Inject chat_message like mock-bridge; expect control set_pcm_capture."""
    controls: list[bytes] = []
    pipe = _pipe(tmp_path, controls)
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": "t0",
                "type": "chat_message",
                "participant_id": "alice",
                "participant_name": "Алиса",
                "detail": {
                    "message_id": "m",
                    "text": "/scribe pause",
                    "created_at": "t0",
                    "source": "mock",
                },
            },
        )
    )
    assert pipe.recording_state == "paused"
    assert controls
    actions = []
    for raw in controls:
        msg_type, payload = decode_message(raw)
        assert msg_type == "control"
        actions.append(payload["action"])
    assert "set_pcm_capture" in actions
    assert "set_display_name" in actions
    pcm = next(
        p
        for p in (decode_message(c)[1] for c in controls)
        if p["action"] == "set_pcm_capture"
    )
    assert pcm["enabled"] is False
