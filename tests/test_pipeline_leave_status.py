from __future__ import annotations

from pathlib import Path

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.scribe_commands import ChatCommandsConfig
from jazz_scribe.transport import decode_message, encode_chat_message_event


def test_leave_confirm_sends_leave_room_control(tmp_path: Path) -> None:
    controls: list[bytes] = []
    store = MeetingStore(tmp_path, "leave1")
    pipe = MeetingPipeline(
        store,
        build_asr_engine(AsrConfig(engine="mock", vad="energy")),
        window_seconds=0.5,
        chat_commands=ChatCommandsConfig(allow="any"),
        control_sender=lambda data: controls.append(data) or 1,
        chat_source="mock",
    )
    pipe.handle_line(
        encode_chat_message_event(
            message_id="l1",
            text="/scribe leave",
            created_at="t0",
            participant_id="alice",
            participant_name="Алиса",
            source="mock",
        )
    )
    pipe.handle_line(
        encode_chat_message_event(
            message_id="l2",
            text="/scribe leave confirm",
            created_at="t1",
            participant_id="alice",
            participant_name="Алиса",
            source="mock",
        )
    )
    assert pipe.recording_state == "leaving"
    actions = []
    for raw in controls:
        msg_type, payload = decode_message(raw)
        if msg_type == "control":
            actions.append(payload["action"])
    assert "leave_room" in actions
    assert "chat_send" in actions
    events = store.events_path.read_text(encoding="utf-8")
    assert "scribe_state" in events
    assert "leaving" in events


def test_status_and_disclosure_once(tmp_path: Path) -> None:
    controls: list[bytes] = []
    store = MeetingStore(tmp_path, "status1")
    pipe = MeetingPipeline(
        store,
        build_asr_engine(AsrConfig(engine="mock", vad="energy")),
        window_seconds=0.5,
        chat_commands=ChatCommandsConfig(allow="any"),
        control_sender=lambda data: controls.append(data) or 1,
        chat_source="mock",
    )
    pipe.handle_line(
        encode_chat_message_event(
            message_id="s1",
            text="/scribe status",
            created_at="t0",
            participant_id="alice",
            participant_name="Алиса",
            source="mock",
        )
    )
    chat_sends = []
    for raw in controls:
        msg_type, payload = decode_message(raw)
        if msg_type == "control" and payload.get("action") == "chat_send":
            chat_sends.append(payload.get("text", ""))
    # disclosure + status reply
    assert len(chat_sends) >= 2
    assert any("транскрибация" in t for t in chat_sends)
    assert any("Статус:" in t for t in chat_sends)
    # second command must not re-disclose
    n = len(chat_sends)
    pipe.handle_line(
        encode_chat_message_event(
            message_id="s2",
            text="/scribe status",
            created_at="t1",
            participant_id="alice",
            participant_name="Алиса",
            source="mock",
        )
    )
    chat_sends2 = []
    for raw in controls:
        msg_type, payload = decode_message(raw)
        if msg_type == "control" and payload.get("action") == "chat_send":
            chat_sends2.append(payload.get("text", ""))
    assert len(chat_sends2) == n + 1
