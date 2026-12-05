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


def _rss_mb() -> float | None:
    """Best-effort resident set size in MiB (Linux/macOS; None if unavailable)."""
    try:
        import resource

        usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        # Linux: KiB; macOS: bytes.
        import sys

        if sys.platform == "darwin":
            return float(usage) / (1024 * 1024)
        return float(usage) / 1024.0
    except Exception:  # noqa: BLE001
        return None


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
    async_asr: bool = False,
    sample_rate: int = 16_000,
    max_queued_audio_seconds: float = 300.0,
    measure_ram: bool = False,
) -> dict[str, float | int | str | None]:
    """Run load lines through the pipeline and return timing / stress metrics."""
    from jazz_scribe import __version__
    from jazz_scribe.meeting_store import MeetingStore
    from jazz_scribe.pipeline import MeetingPipeline

    lines = build_load_meeting_lines(
        speakers=speakers,
        rounds=rounds,
        chunk_seconds=chunk_seconds,
        sample_rate=sample_rate,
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
        async_asr=async_asr,
        max_queued_audio_seconds=max_queued_audio_seconds,
    )
    rss_before = _rss_mb() if measure_ram else None
    peak_rss = rss_before
    started = time.perf_counter()
    for i, line in enumerate(lines):
        pipeline.handle_line(line)
        if measure_ram and i % 16 == 0:
            now_rss = _rss_mb()
            if now_rss is not None:
                peak_rss = max(peak_rss or 0.0, now_rss)
    pipeline.finish()
    elapsed = time.perf_counter() - started
    if measure_ram:
        now_rss = _rss_mb()
        if now_rss is not None:
            peak_rss = max(peak_rss or 0.0, now_rss)
    segments = 0
    tpath = store.transcript_jsonl_path
    if tpath.exists():
        segments = sum(1 for row in tpath.open(encoding="utf-8") if row.strip())
    rtf = elapsed / audio_seconds if audio_seconds > 0 else 0.0
    snap = pipeline.metrics_snapshot()
    metrics: dict[str, float | int | str | None] = {
        "speakers": speakers,
        "rounds": rounds,
        "segments_flushed": segments,
        "elapsed_seconds": round(elapsed, 4),
        "audio_seconds": round(audio_seconds, 4),
        "rtf_proxy": round(rtf, 4),
        "meeting_id": meeting_id,
        "final_asr_profile": pipeline.asr_profile,
        "sample_rate": sample_rate,
        "async_asr": async_asr,
        "median_rtf": snap.get("median_rtf"),
        "max_queue_lag_seconds": snap.get("max_queue_lag_seconds"),
        "lost_audio_seconds": snap.get("lost_audio_seconds"),
        "asr_chunks": snap.get("asr_chunks"),
        "asr_errors": snap.get("asr_errors"),
        "max_queue_depth": snap.get("max_queue_depth"),
        "overflow_drop_count": snap.get("overflow_drop_count"),
        "peak_rss_mb": round(peak_rss, 2) if peak_rss is not None else None,
        "rss_before_mb": round(rss_before, 2) if rss_before is not None else None,
        "latency_proxy_ms": round(elapsed * 1000.0 / max(1, segments), 2)
        if segments
        else None,
    }
    store.write_meta(
        {
            "source": "load-sim",
            "app_version": __version__,
            **{k: v for k, v in metrics.items()},
        }
    )
    return metrics


def build_stress_meeting_lines(
    *,
    speakers: int = 3,
    duration_minutes: float = 5.0,
    sample_rate: int = 16_000,
    chunk_seconds: float = 0.5,
    include_empty_tracks: bool = True,
    include_rejoin: bool = True,
    unusual_rate_frames: bool = True,
) -> list[bytes]:
    """Long synthetic meeting without SaluteJazz (night QA / stress emulator)."""
    rounds = max(1, int((duration_minutes * 60.0) / max(chunk_seconds, 0.1) / max(speakers, 1)))
    lines = build_load_meeting_lines(
        speakers=speakers,
        rounds=rounds,
        sample_rate=sample_rate,
        chunk_seconds=chunk_seconds,
        overlap=True,
    )
    # Inject edge cases near the middle of the stream.
    mid = max(2, len(lines) // 2)
    injected: list[bytes] = []
    if include_empty_tracks:
        injected.append(
            encode_pcm_frame(
                participant_id="p0",
                seq=90_000,
                sample_rate=sample_rate,
                pcm16_le=b"",
            )
        )
    if unusual_rate_frames:
        injected.append(
            encode_pcm_frame(
                participant_id="p0",
                seq=90_001,
                sample_rate=48_000,
                pcm16_le=_tone_pcm(48_000, chunk_seconds, 330.0),
            )
        )
    if include_rejoin and speakers >= 2:
        injected.append(
            encode_message(
                "event",
                {
                    "ts": "2026-12-06T00:30:00Z",
                    "type": "participant_left",
                    "participant_id": "p1",
                    "participant_name": "Участник-2",
                },
            )
        )
        injected.append(
            encode_message(
                "event",
                {
                    "ts": "2026-12-06T00:30:05Z",
                    "type": "participant_joined",
                    "participant_id": "p1",
                    "participant_name": "Участник-2",
                },
            )
        )
    return lines[:mid] + injected + lines[mid:]


def run_stress_simulation(
    *,
    meetings_root: Path,
    meeting_id: str,
    asr: AsrEngine,
    speakers: int = 3,
    duration_minutes: float = 5.0,
    window_seconds: float = 1.0,
    chunk_seconds: float = 0.5,
    asr_profile: str = "fast",
    max_queued_audio_seconds: float = 60.0,
) -> dict[str, float | int | str | None]:
    """Stress emulator: async backlog + RAM peak + lag without real SaluteJazz."""
    from jazz_scribe import __version__
    from jazz_scribe.meeting_store import MeetingStore
    from jazz_scribe.pipeline import MeetingPipeline

    lines = build_stress_meeting_lines(
        speakers=speakers,
        duration_minutes=duration_minutes,
        chunk_seconds=chunk_seconds,
    )
    store_path = meetings_root / meeting_id
    if store_path.exists():
        shutil.rmtree(store_path)
    store = MeetingStore(meetings_root, meeting_id)
    pipeline = MeetingPipeline(
        store,
        asr,
        window_seconds=window_seconds,
        asr_profile=asr_profile,
        async_asr=True,
        max_queued_audio_seconds=max_queued_audio_seconds,
    )
    rss_before = _rss_mb()
    peak_rss = rss_before
    latencies_ms: list[float] = []
    started = time.perf_counter()
    for i, line in enumerate(lines):
        t0 = time.perf_counter()
        pipeline.handle_line(line)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        if i % 32 == 0:
            now_rss = _rss_mb()
            if now_rss is not None:
                peak_rss = max(peak_rss or 0.0, now_rss)
    pipeline.finish()
    elapsed = time.perf_counter() - started
    now_rss = _rss_mb()
    if now_rss is not None:
        peak_rss = max(peak_rss or 0.0, now_rss)
    snap = pipeline.metrics_snapshot()
    latencies_ms.sort()
    p95 = latencies_ms[int(0.95 * (len(latencies_ms) - 1))] if latencies_ms else 0.0
    metrics: dict[str, float | int | str | None] = {
        "mode": "stress-emulator",
        "speakers": speakers,
        "duration_minutes": duration_minutes,
        "lines": len(lines),
        "elapsed_seconds": round(elapsed, 4),
        "meeting_id": meeting_id,
        "peak_rss_mb": round(peak_rss, 2) if peak_rss is not None else None,
        "rss_before_mb": round(rss_before, 2) if rss_before is not None else None,
        "ingest_latency_p50_ms": round(latencies_ms[len(latencies_ms) // 2], 3)
        if latencies_ms
        else None,
        "ingest_latency_p95_ms": round(p95, 3),
        "median_rtf": snap.get("median_rtf"),
        "max_queue_lag_seconds": snap.get("max_queue_lag_seconds"),
        "lost_audio_seconds": snap.get("lost_audio_seconds"),
        "asr_chunks": snap.get("asr_chunks"),
        "asr_errors": snap.get("asr_errors"),
        "max_queue_depth": snap.get("max_queue_depth"),
        "overflow_drop_count": snap.get("overflow_drop_count"),
    }
    store.write_meta(
        {
            "source": "stress-sim",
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
