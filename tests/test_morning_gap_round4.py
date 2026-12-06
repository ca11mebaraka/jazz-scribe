"""One mock meeting: join, speech, chat, /scribe, protocol, LATEST, finish."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.asr import AsrConfig
from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.asr.polish import PolishOptions
from jazz_scribe.audio_path import tone_pcm
from jazz_scribe.live import LivePaths, _prepare_live_session
from jazz_scribe.llm import ProtocolBuilder, default_config, render_protocol_md
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.scribe_commands import ChatCommandsConfig
from jazz_scribe.session_id import read_latest_pointer
from jazz_scribe.transport import (
    decode_message,
    encode_chat_message_event,
    encode_message,
    encode_pcm_frame,
)


def _pcm(pid: str, seq: int) -> bytes:
    # Exact fixed window (0.5 s). A longer frame leaves a tail that finish()
    # transcribes as an extra line.
    return encode_pcm_frame(
        participant_id=pid,
        seq=seq,
        sample_rate=16_000,
        pcm16_le=tone_pcm(16_000, 0.5, amp=0.25),
    )


def test_mock_meeting_joins_speaks_chats_and_closes(tmp_path: Path) -> None:
    root = tmp_path / "Документы Jazz"
    meeting_id = "встреча утро"
    store = MeetingStore(root, meeting_id)
    controls: list[bytes] = []
    asr = MockAsrEngine(
        phrases={
            "анна": [
                "фиксация решения по релизу",
                "решили перенести релиз на пятницу",
            ]
        }
    )
    pipe = MeetingPipeline(
        store,
        asr,
        window_seconds=0.5,
        async_asr=False,
        polish=PolishOptions(enabled=False),
        chat_commands=ChatCommandsConfig(allow="any"),
        control_sender=lambda data: controls.append(data) or 1,
        chat_source="mock",
    )
    ts = "2026-12-07T07:00:00Z"
    pipe.handle_line(
        encode_message(
            "event",
            {"ts": ts, "type": "meeting_started", "detail": {"mode": "mock"}},
        )
    )
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": ts,
                "type": "participant_joined",
                "participant_id": "анна",
                "participant_name": "Анна",
            },
        )
    )
    pipe.handle_line(_pcm("анна", 0))
    spoken = store.transcript_md_path.read_text(encoding="utf-8")
    assert "Анна" in spoken
    assert "фиксация решения по релизу" in spoken
    lines_after_speech = len(store.read_transcript_segments())

    pipe.handle_line(
        encode_chat_message_event(
            message_id="c1",
            text="перенесём релиз на пятницу",
            created_at=ts,
            participant_id="анна",
            participant_name="Анна",
            source="mock",
        )
    )
    pipe.handle_line(
        encode_chat_message_event(
            message_id="c2",
            text="/scribe pause",
            created_at=ts,
            participant_id="анна",
            participant_name="Анна",
            source="mock",
        )
    )
    assert pipe.recording_state == "paused"
    pipe.handle_line(_pcm("анна", 1))
    assert len(store.read_transcript_segments()) == lines_after_speech

    pipe.handle_line(
        encode_chat_message_event(
            message_id="c3",
            text="/scribe resume",
            created_at=ts,
            participant_id="анна",
            participant_name="Анна",
            source="mock",
        )
    )
    assert pipe.recording_state == "recording"
    pipe.handle_line(_pcm("анна", 2))

    pipe.finish()
    assert pipe.recording_state == "left"
    texts = [row.get("text") for row in store.read_transcript_segments()]
    assert texts == [
        "фиксация решения по релизу",
        "решили перенести релиз на пятницу",
    ]

    builder = ProtocolBuilder(default_config(provider="none"))
    protocol = builder.build(
        transcript_lines=store.read_transcript_lines(),
        participants=store.read_participants_raw(),
    )
    store.write_protocol(protocol.to_dict(), render_protocol_md(protocol))
    protocol_md = store.protocol_md_path.read_text(encoding="utf-8")
    assert "перенести релиз на пятницу" in protocol_md
    chat = store.chat_md_path.read_text(encoding="utf-8")
    assert "перенесём релиз на пятницу" in chat

    captures = []
    for raw in controls:
        msg_type, payload = decode_message(raw)
        if msg_type == "control" and payload.get("action") == "set_pcm_capture":
            captures.append(payload.get("enabled"))
    assert captures == [False, True]

    paths = LivePaths(
        home=tmp_path,
        bridge=tmp_path / "bridge",
        meetings_root=root,
        logs_dir=tmp_path / "logs",
        env_file=tmp_path / ".env",
        browser_dir=tmp_path / "browser",
        node_exe=tmp_path / "node",
        bundle=tmp_path / "bundle",
    )
    prepared = _prepare_live_session(
        asr_config=AsrConfig(engine="mock", polish=False),
        meeting_id=meeting_id,
        host="127.0.0.1",
        port=0,
        window_seconds=0.5,
        paths=paths,
        mock=True,
        polish=PolishOptions(enabled=False),
    )
    assert not isinstance(prepared, int)
    session_id, _live_store, live_pipe, server = prepared
    try:
        assert session_id == store.meeting_id
        assert read_latest_pointer(root) == session_id
        assert texts == [row.get("text") for row in store.read_transcript_segments()]
    finally:
        live_pipe.finish()
        server.shutdown()
        server.server_close()
