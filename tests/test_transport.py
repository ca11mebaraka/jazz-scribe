from __future__ import annotations

import pytest

from jazz_scribe.transport import (
    FramingError,
    decode_message,
    decode_pcm_payload,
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
