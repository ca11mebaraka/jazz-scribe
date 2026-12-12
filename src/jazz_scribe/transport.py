"""Local bridge↔pipeline framing (JSON lines over bytes).

IPC v1.1: same envelope as v1 (`v:1`) plus python→bridge ``control`` messages
and extended ``event.type`` values for chat / scribe. Bidirectional TCP uses
the same newline-JSON framing in both directions.
"""

from __future__ import annotations

import base64
import json
from typing import Any

PROTOCOL_VERSION = 1

# Message types (envelope ``type``).
MSG_EVENT = "event"
MSG_PCM_FRAME = "pcm_frame"
MSG_SHUTDOWN = "shutdown"
MSG_CONTROL = "control"

KNOWN_MESSAGE_TYPES = frozenset({MSG_EVENT, MSG_PCM_FRAME, MSG_SHUTDOWN, MSG_CONTROL})

# ``control.action`` values (python → bridge).
CONTROL_CHAT_SEND = "chat_send"
CONTROL_LEAVE_ROOM = "leave_room"
CONTROL_SET_PCM_CAPTURE = "set_pcm_capture"
CONTROL_SET_DISPLAY_NAME = "set_display_name"
CONTROL_ACK = "ack"

KNOWN_CONTROL_ACTIONS = frozenset(
    {
        CONTROL_CHAT_SEND,
        CONTROL_LEAVE_ROOM,
        CONTROL_SET_PCM_CAPTURE,
        CONTROL_SET_DISPLAY_NAME,
        CONTROL_ACK,
    }
)

# Extended ``event.type`` values (bridge → python); roster types remain valid.
CHAT_EVENT_TYPES = frozenset(
    {
        "chat_message",
        "chat_message_edited",
        "chat_message_deleted",
        "scribe_command",
        "scribe_note",
        "scribe_state",
        "scribe_reply",
        "chat_gap",
    }
)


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
        MSG_PCM_FRAME,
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


def encode_control(action: str, **fields: Any) -> bytes:
    """Encode a python→bridge control frame.

    Unknown ``action`` values are still framed (forward-compat); callers that
    want strict validation should check ``KNOWN_CONTROL_ACTIONS``.
    """
    if not isinstance(action, str) or not action:
        raise FramingError("control action must be non-empty string")
    payload: dict[str, Any] = {"action": action}
    payload.update(fields)
    return encode_message(MSG_CONTROL, payload)


def decode_control_payload(payload: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Return ``(action, rest)``; does not reject unknown actions."""
    action = payload.get("action")
    if not isinstance(action, str) or not action:
        raise FramingError("control payload missing action")
    rest = {k: v for k, v in payload.items() if k != "action"}
    return action, rest


def encode_chat_message_event(
    *,
    message_id: str,
    text: str,
    created_at: str,
    participant_id: str | None = None,
    participant_name: str | None = None,
    reply_to_id: str | None = None,
    is_private: bool | None = None,
    ts: str | None = None,
    source: str = "sdk",
) -> bytes:
    detail: dict[str, Any] = {
        "message_id": message_id,
        "text": text,
        "created_at": created_at,
        "source": source,
    }
    if reply_to_id is not None:
        detail["reply_to_id"] = reply_to_id
    if is_private is not None:
        detail["is_private"] = is_private
    return encode_message(
        MSG_EVENT,
        {
            "ts": ts or created_at,
            "type": "chat_message",
            "participant_id": participant_id,
            "participant_name": participant_name,
            "detail": detail,
        },
    )
