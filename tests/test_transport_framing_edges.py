"""IPC framing edge cases / adversarial decode inputs."""

from __future__ import annotations

import json

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from jazz_scribe.transport import PROTOCOL_VERSION, FramingError, decode_message, encode_message


def test_encode_decode_roundtrip_unicode() -> None:
    raw = encode_message(
        "event",
        {
            "ts": "t0",
            "type": "note",
            "detail": {"текст": "café — 日本語"},
        },
    )
    assert isinstance(raw, bytes)
    msg_type, payload = decode_message(raw)
    assert msg_type == "event"
    assert payload["detail"]["текст"].startswith("café")


def test_decode_rejects_bad_frames() -> None:
    with pytest.raises(FramingError, match="empty"):
        decode_message(b"\n")
    with pytest.raises(FramingError, match="invalid json"):
        decode_message("{not json")
    with pytest.raises(FramingError, match="object"):
        decode_message("[]")
    with pytest.raises(FramingError, match="version"):
        decode_message(json.dumps({"v": 999, "type": "x", "payload": {}}))
    with pytest.raises(FramingError, match="type"):
        decode_message(json.dumps({"v": PROTOCOL_VERSION, "type": "", "payload": {}}))
    with pytest.raises(FramingError, match="payload"):
        decode_message(json.dumps({"v": PROTOCOL_VERSION, "type": "event", "payload": []}))


@given(st.binary(min_size=0, max_size=64))
@settings(max_examples=40, deadline=None)
def test_decode_fuzz_bytes_never_crashes_hard(data: bytes) -> None:
    try:
        decode_message(data)
    except (FramingError, UnicodeDecodeError):
        pass
