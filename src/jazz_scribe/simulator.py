"""Room simulator that emits IPC lines without a live SaluteJazz room."""

from __future__ import annotations

import math
import struct
from collections.abc import Iterable

from jazz_scribe.transport import encode_message, encode_pcm_frame


def _tone_pcm(sample_rate: int, seconds: float, freq: float, amplitude: float = 0.2) -> bytes:
    n = int(sample_rate * seconds)
    samples = []
    for i in range(n):
        value = int(amplitude * 32767 * math.sin(2 * math.pi * freq * (i / sample_rate)))
        samples.append(struct.pack("<h", value))
    return b"".join(samples)


def build_demo_meeting_lines(
    *,
    sample_rate: int = 16_000,
    chunk_seconds: float = 0.5,
) -> list[bytes]:
    """Deterministic mini-meeting: alice/bob join, speak, bob rejoin, end."""
    lines: list[bytes] = []
    lines.append(
        encode_message(
            "event",
            {"ts": "2026-12-04T10:00:00Z", "type": "meeting_started", "detail": {"room": "sim-1"}},
        )
    )
    lines.append(
        encode_message(
            "event",
            {
                "ts": "2026-12-04T10:00:01Z",
                "type": "participant_joined",
                "participant_id": "alice",
                "participant_name": "Алиса",
            },
        )
    )
    lines.append(
        encode_message(
            "event",
            {
                "ts": "2026-12-04T10:00:02Z",
                "type": "participant_joined",
                "participant_id": "bob",
                "participant_name": "Боб",
            },
        )
    )

    chunk = _tone_pcm(sample_rate, chunk_seconds, 440.0)
    seq = 0
    for _ in range(4):
        lines.append(
            encode_pcm_frame(
                participant_id="alice",
                seq=seq,
                sample_rate=sample_rate,
                pcm16_le=chunk,
            )
        )
        seq += 1
        lines.append(
            encode_pcm_frame(
                participant_id="bob",
                seq=seq,
                sample_rate=sample_rate,
                pcm16_le=_tone_pcm(sample_rate, chunk_seconds, 554.0),
            )
        )
        seq += 1

    lines.append(
        encode_message(
            "event",
            {
                "ts": "2026-12-04T10:00:20Z",
                "type": "participant_left",
                "participant_id": "bob",
                "participant_name": "Боб",
            },
        )
    )
    lines.append(
        encode_message(
            "event",
            {
                "ts": "2026-12-04T10:00:25Z",
                "type": "participant_joined",
                "participant_id": "bob",
                "participant_name": "Боб",
            },
        )
    )
    # one more bob utterance after rejoin
    lines.append(
        encode_pcm_frame(
            participant_id="bob",
            seq=seq,
            sample_rate=sample_rate,
            pcm16_le=chunk,
        )
    )
    lines.append(
        encode_message(
            "event",
            {"ts": "2026-12-04T10:01:00Z", "type": "meeting_ended"},
        )
    )
    return lines


def iter_fixture_file(path: str) -> Iterable[bytes]:
    with open(path, "rb") as fh:
        for raw in fh:
            if raw.strip():
                yield raw
