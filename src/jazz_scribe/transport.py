"""Local bridge↔pipeline framing (JSON lines over bytes).

Versioned message envelope used for WebSocket or stdio IPC.
"""

from __future__ import annotations

import base64
import json
from typing import Any

PROTOCOL_VERSION = 1


class FramingError(ValueError):
    """Invalid IPC frame."""


def encode_message(
    msg_type: str, payload: dict[str, Any], *, version: int = PROTOCOL_VERSION
) -> bytes:
    envelope = {"v": version, "type": msg_type, "payload": payload}
    return (json.dumps(envelope, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def decode_message(line: bytes | str) -> tuple[str, dict[str, Any]]:
    if isinstance(line, bytes):
        text = line.decode("utf-8")
    else:
        text = line
    text = text.strip()
    if not text:
        raise FramingError("empty frame")
    try:
        envelope = json.loads(text)
    except json.JSONDecodeError as exc:
        raise FramingError(f"invalid json: {exc}") from exc
    if not isinstance(envelope, dict):
        raise FramingError("envelope must be object")
    if envelope.get("v") != PROTOCOL_VERSION:
        raise FramingError(f"unsupported protocol version: {envelope.get('v')}")
    msg_type = envelope.get("type")
    payload = envelope.get("payload")
    if not isinstance(msg_type, str) or not msg_type:
        raise FramingError("missing type")
    if not isinstance(payload, dict):
        raise FramingError("payload must be object")
    return msg_type, payload


def encode_pcm_frame(
    *,
    participant_id: str,
    seq: int,
    sample_rate: int,
    pcm16_le: bytes,
) -> bytes:
    return encode_message(
        "pcm_frame",
        {
            "participant_id": participant_id,
            "seq": seq,
            "sample_rate": sample_rate,
            "encoding": "pcm_s16le",
            "data_b64": base64.b64encode(pcm16_le).decode("ascii"),
        },
    )


def decode_pcm_payload(payload: dict[str, Any]) -> tuple[str, int, int, bytes]:
    try:
        participant_id = payload["participant_id"]
        seq = int(payload["seq"])
        sample_rate = int(payload["sample_rate"])
        if payload.get("encoding") != "pcm_s16le":
            raise FramingError("unsupported pcm encoding")
        pcm = base64.b64decode(payload["data_b64"], validate=True)
    except (KeyError, TypeError, ValueError) as exc:
        raise FramingError(f"invalid pcm payload: {exc}") from exc
    return participant_id, seq, sample_rate, pcm
