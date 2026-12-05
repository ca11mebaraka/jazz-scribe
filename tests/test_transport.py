from __future__ import annotations

import pytest

from jazz_scribe.transport import (
    CONTROL_CHAT_SEND,
    CONTROL_SET_PCM_CAPTURE,
    FramingError,
    KNOWN_CONTROL_ACTIONS,
    MSG_CONTROL,
    decode_control_payload,
    decode_message,
    decode_pcm_payload,
    encode_chat_message_event,
    encode_control,
    encode_message,
    encode_pcm_frame,
)


def test_roundtrip_event_frame() -> None:
    raw = encode_message("event", {"type": "meeting_started", "ts": "t0"})
    msg_type, payload = decode_message(raw)
    assert msg_type == "event"
    assert payload["type"] == "meeting_started"


def test_pcm_frame_roundtrip() -> None:
    pcm = b"\x00\x01" * 8
    raw = encode_pcm_frame(participant_id="alice", seq=3, sample_rate=16000, pcm16_le=pcm)
    msg_type, payload = decode_message(raw)
    assert msg_type == "pcm_frame"
    pid, seq, rate, out = decode_pcm_payload(payload)
    assert pid == "alice"
    assert seq == 3
    assert rate == 16000
    assert out == pcm


def test_rejects_bad_version() -> None:
    with pytest.raises(FramingError):
        decode_message(b'{"v":99,"type":"event","payload":{}}\n')


def test_control_chat_send_roundtrip() -> None:
    raw = encode_control(CONTROL_CHAT_SEND, text="⏸ пауза")
    msg_type, payload = decode_message(raw)
    assert msg_type == MSG_CONTROL
    action, rest = decode_control_payload(payload)
    assert action == CONTROL_CHAT_SEND
    assert rest["text"] == "⏸ пауза"
    assert CONTROL_CHAT_SEND in KNOWN_CONTROL_ACTIONS


def test_control_set_pcm_capture() -> None:
    raw = encode_control(CONTROL_SET_PCM_CAPTURE, enabled=False)
    _type, payload = decode_message(raw)
    action, rest = decode_control_payload(payload)
    assert action == CONTROL_SET_PCM_CAPTURE
    assert rest["enabled"] is False


def test_control_unknown_action_still_decodes() -> None:
    raw = encode_control("future_action", x=1)
    _type, payload = decode_message(raw)
    action, rest = decode_control_payload(payload)
    assert action == "future_action"
    assert rest == {"x": 1}


def test_control_missing_action_raises() -> None:
    with pytest.raises(FramingError):
        decode_control_payload({"text": "nope"})


def test_chat_message_event_helper() -> None:
    raw = encode_chat_message_event(
        message_id="m1",
        text="привет",
        created_at="2026-12-05T10:00:00Z",
        participant_id="alice",
        participant_name="Алиса",
        source="mock",
    )
    msg_type, payload = decode_message(raw)
    assert msg_type == "event"
    assert payload["type"] == "chat_message"
    assert payload["detail"]["message_id"] == "m1"
    assert payload["detail"]["source"] == "mock"
