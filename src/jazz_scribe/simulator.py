"""Room simulator that emits IPC lines without a live SaluteJazz room."""

from __future__ import annotations

import math
import shutil
import struct
import time
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from jazz_scribe.transport import encode_chat_message_event, encode_message, encode_pcm_frame

if TYPE_CHECKING:
    from jazz_scribe.asr.base import AsrEngine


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
    lines.append(
        encode_chat_message_event(
            message_id="sim-chat-1",
            text="привет из симулятора",
            created_at="2026-12-04T10:00:03Z",
            participant_id="alice",
            participant_name="Алиса",
            source="mock",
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


def build_load_meeting_lines(
    *,
    speakers: int = 4,
    rounds: int = 5,
    sample_rate: int = 16_000,
    chunk_seconds: float = 0.5,
    overlap: bool = True,
) -> list[bytes]:
    """Synthetic N-speaker overlap load for CI / local stress (M5)."""
    if speakers < 1:
        raise ValueError("speakers must be >= 1")
    lines: list[bytes] = []
    lines.append(
        encode_message(
            "event",
            {
                "ts": "2026-12-04T12:00:00Z",
                "type": "meeting_started",
                "detail": {"room": "load-sim", "speakers": speakers, "rounds": rounds},
            },
        )
    )
    for i in range(speakers):
        pid = f"p{i}"
        lines.append(
            encode_message(
                "event",
                {
                    "ts": f"2026-12-04T12:00:{i + 1:02d}Z",
                    "type": "participant_joined",
                    "participant_id": pid,
                    "participant_name": f"Участник-{i + 1}",
                },
            )
        )

    seq = 0
    freqs = [220.0 + 40.0 * i for i in range(speakers)]
    for _round in range(rounds):
        order = range(speakers) if overlap else range(speakers)
        for i in order:
            pid = f"p{i}"
            lines.append(
                encode_pcm_frame(
                    participant_id=pid,
                    seq=seq,
                    sample_rate=sample_rate,
                    pcm16_le=_tone_pcm(sample_rate, chunk_seconds, freqs[i]),
                )
            )
            seq += 1
            if not overlap:
                continue
            # second overlapping speaker in the same round
            j = (i + 1) % speakers
            lines.append(
                encode_pcm_frame(
                    participant_id=f"p{j}",
                    seq=seq,
                    sample_rate=sample_rate,
                    pcm16_le=_tone_pcm(sample_rate, chunk_seconds, freqs[j], amplitude=0.25),
                )
            )
            seq += 1

    lines.append(
        encode_message(
            "event",
            {"ts": "2026-12-04T12:30:00Z", "type": "meeting_ended"},
        )
    )
    return lines


def run_load_simulation(
    *,
    meetings_root: Path,
    meeting_id: str,
    asr: AsrEngine,
    speakers: int = 4,
    rounds: int = 5,
    window_seconds: float = 1.0,
    chunk_seconds: float = 0.5,
    asr_profile: str = "fast",
) -> dict[str, float | int | str]:
    """Run load lines through the pipeline and return timing metrics."""
    from jazz_scribe import __version__
    from jazz_scribe.meeting_store import MeetingStore
    from jazz_scribe.pipeline import MeetingPipeline

    lines = build_load_meeting_lines(
        speakers=speakers, rounds=rounds, chunk_seconds=chunk_seconds
    )
    # Wall-clock audio budget proxy (overlap still counts as concurrent load).
    audio_seconds = float(rounds * chunk_seconds * speakers)

    store_path = meetings_root / meeting_id
    if store_path.exists():
        shutil.rmtree(store_path)

    store = MeetingStore(meetings_root, meeting_id)
    pipeline = MeetingPipeline(
        store,
        asr,
        window_seconds=window_seconds,
        asr_profile=asr_profile,
    )
    started = time.perf_counter()
    for line in lines:
        pipeline.handle_line(line)
    pipeline.finish()
    elapsed = time.perf_counter() - started
    segments = 0
    tpath = store.transcript_jsonl_path
    if tpath.exists():
        segments = sum(1 for row in tpath.open(encoding="utf-8") if row.strip())
    rtf = elapsed / audio_seconds if audio_seconds > 0 else 0.0
    metrics: dict[str, float | int | str] = {
        "speakers": speakers,
        "rounds": rounds,
        "segments_flushed": segments,
        "elapsed_seconds": round(elapsed, 4),
        "audio_seconds": round(audio_seconds, 4),
        "rtf_proxy": round(rtf, 4),
        "meeting_id": meeting_id,
        "final_asr_profile": pipeline.asr_profile,
    }
    store.write_meta(
        {
            "source": "load-sim",
            "app_version": __version__,
            **{k: v for k, v in metrics.items()},
        }
    )
    return metrics


def iter_fixture_file(path: str) -> Iterable[bytes]:
    with open(path, "rb") as fh:
        for raw in fh:
            if raw.strip():
                yield raw
