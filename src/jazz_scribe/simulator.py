"""Room simulator that emits IPC lines without a live SaluteJazz room."""

from __future__ import annotations

import math
import os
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


def _silence_pcm(sample_rate: int, seconds: float) -> bytes:
    return b"\x00\x00" * int(sample_rate * seconds)


def _noise_pcm(sample_rate: int, seconds: float, amplitude: float = 0.15) -> bytes:
    """Deterministic pseudo-noise (music/noise stand-in for VAD/hallucination tests)."""
    n = int(sample_rate * seconds)
    samples = []
    state = 0x12345679
    for i in range(n):
        state = (1103515245 * state + 12345) & 0x7FFFFFFF
        # Mix broadband noise with a few inharmonic tones (music-ish).
        noise = ((state / 0x7FFFFFFF) * 2.0 - 1.0) * amplitude
        tone = 0.05 * math.sin(2 * math.pi * (110 + (i % 7) * 37) * (i / sample_rate))
        value = int(max(-1.0, min(1.0, noise + tone)) * 32767)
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
    """Current resident set size in MiB (VmRSS on Linux; not ru_maxrss HWM)."""
    from jazz_scribe.asr.runtime_memory import rss_mb

    return rss_mb()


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


def _dir_size_bytes(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += (Path(root) / name).stat().st_size
            except OSError:
                continue
    return total


def build_long_meeting_lines(
    *,
    speakers: int = 3,
    meeting_minutes: float = 150.0,
    audio_budget_minutes: float = 8.0,
    sample_rate: int = 16_000,
    chunk_seconds: float = 0.5,
    long_utterance_seconds: float = 30.0,
) -> list[bytes]:
    """Accelerated 2–3 h meeting: sparse PCM + one long utterance (>25 s).

    Wall-clock meeting span is ``meeting_minutes``; only ``audio_budget_minutes``
    of PCM is generated so CI/night runs stay fast while still stressing queue,
    file growth, and GigaAM longform stitching.
    """
    speakers = max(1, int(speakers))
    lines: list[bytes] = []
    lines.append(
        encode_message(
            "event",
            {
                "ts": "2026-12-06T08:00:00Z",
                "type": "meeting_started",
                "detail": {
                    "room": "long-sim",
                    "meeting_minutes": meeting_minutes,
                    "audio_budget_minutes": audio_budget_minutes,
                    "accelerated": True,
                },
            },
        )
    )
    for i in range(speakers):
        lines.append(
            encode_message(
                "event",
                {
                    "ts": f"2026-12-06T08:00:{i + 1:02d}Z",
                    "type": "participant_joined",
                    "participant_id": f"p{i}",
                    "participant_name": f"Участник-{i + 1}",
                },
            )
        )

    # Spread short overlapping bursts across the synthetic timeline.
    budget_s = max(chunk_seconds, float(audio_budget_minutes) * 60.0)
    bursts = max(1, int(budget_s / (chunk_seconds * speakers)))
    seq = 0
    freqs = [220.0 + 35.0 * i for i in range(speakers)]
    for b in range(bursts):
        for i in range(speakers):
            lines.append(
                encode_pcm_frame(
                    participant_id=f"p{i}",
                    seq=seq,
                    sample_rate=sample_rate,
                    pcm16_le=_tone_pcm(sample_rate, chunk_seconds, freqs[i]),
                )
            )
            seq += 1
            j = (i + 1) % speakers
            lines.append(
                encode_pcm_frame(
                    participant_id=f"p{j}",
                    seq=seq,
                    sample_rate=sample_rate,
                    pcm16_le=_tone_pcm(
                        sample_rate, chunk_seconds, freqs[j], amplitude=0.22
                    ),
                )
            )
            seq += 1
        # Occasional rejoin mid-meeting (network flap proxy).
        if b > 0 and b % max(1, bursts // 4) == 0 and speakers >= 2:
            lines.append(
                encode_message(
                    "event",
                    {
                        "ts": "2026-12-06T09:00:00Z",
                        "type": "participant_left",
                        "participant_id": "p1",
                        "participant_name": "Участник-2",
                    },
                )
            )
            lines.append(
                encode_message(
                    "event",
                    {
                        "ts": "2026-12-06T09:00:05Z",
                        "type": "participant_joined",
                        "participant_id": "p1",
                        "participant_name": "Участник-2",
                    },
                )
            )

    # One continuous long utterance for GigaAM >25 s stitch path.
    long_s = max(26.0, float(long_utterance_seconds))
    # Emit as successive PCM frames that the fixed/VAD segmenter may flush as one
    # large segment when using a large window, or as many windows — engine still
    # sees long AudioSegment when tests enqueue directly; here we also append a
    # single fat frame for pipeline sync/async paths with large window_seconds.
    long_pcm = _tone_pcm(sample_rate, long_s, 440.0, amplitude=0.15)
    # Split into 1 s frames so ingest stays realistic, then rely on segmenter window.
    frame_s = 1.0
    frame_bytes = int(sample_rate * frame_s) * 2
    for off in range(0, len(long_pcm), frame_bytes):
        chunk = long_pcm[off : off + frame_bytes]
        if not chunk:
            continue
        lines.append(
            encode_pcm_frame(
                participant_id="p0",
                seq=seq,
                sample_rate=sample_rate,
                pcm16_le=chunk,
            )
        )
        seq += 1

    lines.append(
        encode_message(
            "event",
            {
                "ts": "2026-12-06T10:30:00Z",
                "type": "meeting_ended",
                "detail": {"meeting_minutes": meeting_minutes},
            },
        )
    )
    return lines


def run_long_meeting_emulation(
    *,
    meetings_root: Path,
    meeting_id: str,
    asr: AsrEngine,
    speakers: int = 3,
    meeting_minutes: float = 150.0,
    audio_budget_minutes: float = 8.0,
    window_seconds: float = 20.0,
    chunk_seconds: float = 0.5,
    long_utterance_seconds: float = 30.0,
    asr_profile: str = "fast",
    max_queued_audio_seconds: float = 300.0,
    async_asr: bool = True,
    segment_mode: str = "fixed",
    resume: bool = False,
    cpu_contention_threads: int = 0,
) -> dict[str, float | int | str | None]:
    """Accelerated long meeting stress (RAM, lag, artifact size, longform stitch)."""
    from jazz_scribe import __version__
    from jazz_scribe.asr.runtime_memory import release_asr_caches
    from jazz_scribe.meeting_store import MeetingStore
    from jazz_scribe.pipeline import MeetingPipeline

    lines = build_long_meeting_lines(
        speakers=speakers,
        meeting_minutes=meeting_minutes,
        audio_budget_minutes=audio_budget_minutes,
        chunk_seconds=chunk_seconds,
        long_utterance_seconds=long_utterance_seconds,
    )
    store_path = meetings_root / meeting_id
    if store_path.exists() and not resume:
        shutil.rmtree(store_path)
    store = MeetingStore(meetings_root, meeting_id)
    pipeline = MeetingPipeline(
        store,
        asr,
        window_seconds=window_seconds,
        asr_profile=asr_profile,
        async_asr=async_asr,
        max_queued_audio_seconds=max_queued_audio_seconds,
        segment_mode=segment_mode,
    )
    stop_contention = _start_cpu_contention(cpu_contention_threads)
    rss_before = _rss_mb()
    peak_rss = rss_before
    rss_samples: list[float] = []
    latencies_ms: list[float] = []
    line_count = 0
    started = time.perf_counter()
    try:
        # Drop line refs as we go so PCM bytes are not pinned for the whole run.
        while lines:
            line = lines.pop(0)
            line_count += 1
            t0 = time.perf_counter()
            pipeline.handle_line(line)
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            if line_count % 64 == 0:
                release_asr_caches()
                now_rss = _rss_mb()
                if now_rss is not None:
                    peak_rss = max(peak_rss or 0.0, now_rss)
                    rss_samples.append(now_rss)
        pipeline.finish()
    finally:
        stop_contention()
    elapsed = time.perf_counter() - started
    now_rss = _rss_mb()
    if now_rss is not None:
        peak_rss = max(peak_rss or 0.0, now_rss)
        rss_samples.append(now_rss)
    snap = pipeline.metrics_snapshot()
    latencies_ms.sort()
    p95 = latencies_ms[int(0.95 * (len(latencies_ms) - 1))] if latencies_ms else 0.0
    artifacts_bytes = _dir_size_bytes(store.path)
    growth_mb = None
    if rss_before is not None and peak_rss is not None:
        growth_mb = round(max(0.0, peak_rss - rss_before), 2)
    plateau = _rss_plateau_stats(rss_samples)
    metrics: dict[str, float | int | str | None] = {
        "mode": "long-meeting-emulator",
        "speakers": speakers,
        "meeting_minutes": meeting_minutes,
        "audio_budget_minutes": audio_budget_minutes,
        "long_utterance_seconds": long_utterance_seconds,
        "lines": line_count,
        "elapsed_seconds": round(elapsed, 4),
        "meeting_id": meeting_id,
        "resume": resume,
        "cpu_contention_threads": cpu_contention_threads,
        "asr_engine": getattr(asr, "name", None),
        "asr_model": getattr(asr, "model", None),
        "peak_rss_mb": round(peak_rss, 2) if peak_rss is not None else None,
        "rss_before_mb": round(rss_before, 2) if rss_before is not None else None,
        "rss_growth_mb": growth_mb,
        "rss_plateau_delta_mb": plateau.get("plateau_delta_mb"),
        "rss_second_half_mean_mb": plateau.get("second_half_mean_mb"),
        "rss_first_half_mean_mb": plateau.get("first_half_mean_mb"),
        "ingest_latency_p50_ms": round(latencies_ms[len(latencies_ms) // 2], 3)
        if latencies_ms
        else None,
        "ingest_latency_p95_ms": round(p95, 3),
        "median_rtf": snap.get("median_rtf"),
        "p50_latency_ms": snap.get("p50_latency_ms"),
        "max_latency_ms": snap.get("max_latency_ms"),
        "latency_sample_count": snap.get("latency_sample_count"),
        "max_queue_lag_seconds": snap.get("max_queue_lag_seconds"),
        "lost_audio_seconds": snap.get("lost_audio_seconds"),
        "asr_chunks": snap.get("asr_chunks"),
        "asr_errors": snap.get("asr_errors"),
        "max_queue_depth": snap.get("max_queue_depth"),
        "overflow_drop_count": snap.get("overflow_drop_count"),
        "asr_timeouts": snap.get("asr_timeouts"),
        "asr_mode": snap.get("asr_mode"),
        "artifacts_bytes": artifacts_bytes,
        "artifacts_mb": round(artifacts_bytes / (1024 * 1024), 3),
        "transcript_bytes": store.transcript_md_path.stat().st_size
        if store.transcript_md_path.is_file()
        else 0,
        "events_bytes": store.events_path.stat().st_size if store.events_path.is_file() else 0,
    }
    store.write_meta(
        {
            "source": "long-meeting-sim",
            "app_version": __version__,
            **{k: v for k, v in metrics.items()},
        }
    )
    return metrics


def build_mixed_language_lines(
    *,
    speakers: int = 4,
    sample_rate: int = 16_000,
    chunk_seconds: float = 0.5,
    rounds: int = 6,
) -> tuple[list[bytes], dict[str, str]]:
    """RU+EN speakers for language-router stress (half RU, half EN)."""
    speakers = max(2, int(speakers))
    lang_by: dict[str, str] = {}
    lines: list[bytes] = []
    lines.append(
        encode_message(
            "event",
            {
                "ts": "2026-12-06T12:00:00Z",
                "type": "meeting_started",
                "detail": {"room": "mixed-ru-en", "languages": ["ru", "en"]},
            },
        )
    )
    for i in range(speakers):
        lang = "ru" if i < (speakers + 1) // 2 else "en"
        pid = f"p{i}"
        lang_by[pid] = lang
        name = f"RU-{i + 1}" if lang == "ru" else f"EN-{i + 1}"
        lines.append(
            encode_message(
                "event",
                {
                    "ts": f"2026-12-06T12:00:{i + 1:02d}Z",
                    "type": "participant_joined",
                    "participant_id": pid,
                    "participant_name": name,
                    "detail": {"language": lang},
                },
            )
        )
    freqs = [220.0 + 40.0 * i for i in range(speakers)]
    seq = 0
    for _ in range(max(1, rounds)):
        for i in range(speakers):
            lines.append(
                encode_pcm_frame(
                    participant_id=f"p{i}",
                    seq=seq,
                    sample_rate=sample_rate,
                    pcm16_le=_tone_pcm(sample_rate, chunk_seconds, freqs[i]),
                )
            )
            seq += 1
    lines.append(
        encode_message(
            "event",
            {"ts": "2026-12-06T12:30:00Z", "type": "meeting_ended", "detail": {}},
        )
    )
    return lines, lang_by


def run_contention_emulation(
    *,
    meetings_root: Path,
    meeting_id: str,
    asr: AsrEngine,
    speakers: int = 4,
    rounds: int = 8,
    window_seconds: float = 1.0,
    chunk_seconds: float = 0.5,
    asr_profile: str = "fast",
    max_queued_audio_seconds: float = 120.0,
    async_asr: bool = True,
    cpu_contention_threads: int = 8,
    mixed_language: bool = False,
) -> dict[str, float | int | str | None]:
    """4 concurrent tracks under CPU contention (Chromium/LLM proxy: N busy threads)."""
    from jazz_scribe import __version__
    from jazz_scribe.meeting_store import MeetingStore
    from jazz_scribe.pipeline import MeetingPipeline

    lang_by: dict[str, str] = {}
    if mixed_language:
        lines, lang_by = build_mixed_language_lines(
            speakers=speakers, chunk_seconds=chunk_seconds, rounds=rounds
        )
        setter = getattr(asr, "set_participant_language", None)
        if callable(setter):
            for pid, lang in lang_by.items():
                setter(pid, lang)
    else:
        lines = build_load_meeting_lines(
            speakers=speakers, rounds=rounds, chunk_seconds=chunk_seconds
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
        async_asr=async_asr,
        max_queued_audio_seconds=max_queued_audio_seconds,
        segment_mode="fixed",
    )
    stop = _start_cpu_contention(cpu_contention_threads)
    rss_before = _rss_mb()
    peak_rss = rss_before
    started = time.perf_counter()
    try:
        for i, line in enumerate(lines):
            pipeline.handle_line(line)
            if i % 32 == 0:
                now = _rss_mb()
                if now is not None:
                    peak_rss = max(peak_rss or 0.0, now)
        pipeline.finish()
    finally:
        stop()
    elapsed = time.perf_counter() - started
    snap = pipeline.metrics_snapshot()
    growth = None
    if rss_before is not None and peak_rss is not None:
        growth = round(max(0.0, peak_rss - rss_before), 2)
    metrics: dict[str, float | int | str | None] = {
        "mode": "contention-emulator",
        "speakers": speakers,
        "rounds": rounds,
        "mixed_language": mixed_language,
        "language_map": ",".join(f"{k}:{v}" for k, v in sorted(lang_by.items())) or None,
        "cpu_contention_threads": cpu_contention_threads,
        "elapsed_seconds": round(elapsed, 4),
        "meeting_id": meeting_id,
        "asr_engine": getattr(asr, "name", None),
        "asr_model": getattr(asr, "model", None),
        "peak_rss_mb": round(peak_rss, 2) if peak_rss is not None else None,
        "rss_before_mb": round(rss_before, 2) if rss_before is not None else None,
        "rss_growth_mb": growth,
        "median_rtf": snap.get("median_rtf"),
        "max_queue_lag_seconds": snap.get("max_queue_lag_seconds"),
        "lost_audio_seconds": snap.get("lost_audio_seconds"),
        "asr_chunks": snap.get("asr_chunks"),
        "asr_errors": snap.get("asr_errors"),
        "max_queue_depth": snap.get("max_queue_depth"),
        "overflow_drop_count": snap.get("overflow_drop_count"),
        "queued_audio_seconds": snap.get("queued_audio_seconds"),
    }
    store.write_meta(
        {
            "source": "contention-sim",
            "app_version": __version__,
            **{k: v for k, v in metrics.items() if k != "language_map"},
            "language_map": lang_by or None,
        }
    )
    return metrics


def _rss_plateau_stats(samples: list[float]) -> dict[str, float | None]:
    if len(samples) < 4:
        return {
            "first_half_mean_mb": None,
            "second_half_mean_mb": None,
            "plateau_delta_mb": None,
        }
    mid = len(samples) // 2
    first = samples[:mid]
    second = samples[mid:]
    first_mean = sum(first) / len(first)
    second_mean = sum(second) / len(second)
    return {
        "first_half_mean_mb": round(first_mean, 2),
        "second_half_mean_mb": round(second_mean, 2),
        "plateau_delta_mb": round(second_mean - first_mean, 2),
    }


def _start_cpu_contention(n_threads: int):
    """Spin N daemon threads (Chromium + LLM CPU competition proxy). Returns stopper."""
    import threading

    n = max(0, int(n_threads))
    if n <= 0:
        return lambda: None
    stop = threading.Event()

    def _burn() -> None:
        x = 0.0
        while not stop.is_set():
            # Tight float work — keeps cores busy without allocating.
            for i in range(10_000):
                x = (x + i) * 1.0000001
            if x > 1e20:
                x = 0.0

    threads = [
        threading.Thread(target=_burn, name=f"cpu-contend-{i}", daemon=True)
        for i in range(n)
    ]
    for t in threads:
        t.start()

    def _stop() -> None:
        stop.set()
        for t in threads:
            t.join(timeout=2.0)

    return _stop


def build_resilience_load_lines(
    *,
    speakers: int = 32,
    sample_rate: int = 16_000,
    chunk_seconds: float = 0.5,
    rapid_churn: int = 8,
    speaker_switch_seconds: float = 2.5,
    silence_minutes: float = 0.5,
    loud_amplitude: float = 0.9,
    quiet_amplitude: float = 0.005,
    include_noise: bool = True,
    include_network_flap: bool = True,
) -> list[bytes]:
    """30+ participants, rapid churn, silence→speech, loud/quiet, noise, reconnect flap.

    ``silence_minutes`` is accelerated (default 0.5 ≈ long idle without wall-clock 30 min).
    Pass ``silence_minutes=30`` for a true 30+ minute silence span when needed.
    """
    speakers = max(2, int(speakers))
    lines: list[bytes] = []
    lines.append(
        encode_message(
            "event",
            {
                "ts": "2026-12-06T14:00:00Z",
                "type": "meeting_started",
                "detail": {
                    "room": "resilience-load",
                    "speakers": speakers,
                    "silence_minutes": silence_minutes,
                },
            },
        )
    )
    for i in range(speakers):
        lines.append(
            encode_message(
                "event",
                {
                    "ts": f"2026-12-06T14:00:{(i % 50):02d}Z",
                    "type": "participant_joined",
                    "participant_id": f"p{i}",
                    "participant_name": f"Участник-{i + 1}",
                },
            )
        )

    # Rapid join/leave churn on the last few participants.
    for c in range(max(0, rapid_churn)):
        pid = f"p{(speakers - 1 - (c % min(5, speakers)))}"
        lines.append(
            encode_message(
                "event",
                {
                    "ts": "2026-12-06T14:05:00Z",
                    "type": "participant_left",
                    "participant_id": pid,
                    "participant_name": pid,
                },
            )
        )
        lines.append(
            encode_message(
                "event",
                {
                    "ts": "2026-12-06T14:05:01Z",
                    "type": "participant_joined",
                    "participant_id": pid,
                    "participant_name": pid,
                },
            )
        )

    if include_network_flap:
        lines.append(
            encode_message(
                "event",
                {
                    "ts": "2026-12-06T14:06:00Z",
                    "type": "bridge_reconnected",
                    "detail": {"attempt": 2, "reason": "network_flap", "resumed": True},
                },
            )
        )
        # Duplicate join after reconnect must bump rejoin_count, not create a 2nd row.
        lines.append(
            encode_message(
                "event",
                {
                    "ts": "2026-12-06T14:06:01Z",
                    "type": "participant_joined",
                    "participant_id": "p0",
                    "participant_name": "Участник-1",
                },
            )
        )

    seq = 0
    # Fast speaker switches every ~2–3 s across a subset of speakers.
    switches = max(4, int(12 / max(0.5, speaker_switch_seconds)))
    for s in range(switches):
        pid = f"p{s % min(8, speakers)}"
        lines.append(
            encode_pcm_frame(
                participant_id=pid,
                seq=seq,
                sample_rate=sample_rate,
                pcm16_le=_tone_pcm(
                    sample_rate, speaker_switch_seconds, 220.0 + 15 * (s % 5), amplitude=0.2
                ),
            )
        )
        seq += 1

    # Long silence (no PCM) then speech — VAD must not hang.
    lines.append(
        encode_message(
            "event",
            {
                "ts": "2026-12-06T14:20:00Z",
                "type": "bridge_status",
                "detail": {"phase": "long_silence", "minutes": silence_minutes},
            },
        )
    )
    # One silent frame (not 30 min of zeros — that would bloat fixtures); span is in the event.
    lines.append(
        encode_pcm_frame(
            participant_id="p0",
            seq=seq,
            sample_rate=sample_rate,
            pcm16_le=_silence_pcm(sample_rate, min(2.0, max(0.5, silence_minutes))),
        )
    )
    seq += 1
    lines.append(
        encode_pcm_frame(
            participant_id="p0",
            seq=seq,
            sample_rate=sample_rate,
            pcm16_le=_tone_pcm(sample_rate, 1.0, 440.0, amplitude=0.25),
        )
    )
    seq += 1

    # Very loud / very quiet speech proxies.
    lines.append(
        encode_pcm_frame(
            participant_id="p1",
            seq=seq,
            sample_rate=sample_rate,
            pcm16_le=_tone_pcm(sample_rate, 1.0, 330.0, amplitude=loud_amplitude),
        )
    )
    seq += 1
    lines.append(
        encode_pcm_frame(
            participant_id="p2" if speakers > 2 else "p0",
            seq=seq,
            sample_rate=sample_rate,
            pcm16_le=_tone_pcm(sample_rate, 1.0, 500.0, amplitude=quiet_amplitude),
        )
    )
    seq += 1

    if include_noise:
        lines.append(
            encode_pcm_frame(
                participant_id="p0",
                seq=seq,
                sample_rate=sample_rate,
                pcm16_le=_noise_pcm(sample_rate, 1.5, amplitude=0.2),
            )
        )
        seq += 1

    lines.append(
        encode_message(
            "event",
            {
                "ts": "2026-12-06T15:00:00Z",
                "type": "meeting_ended",
                "detail": {"speakers": speakers},
            },
        )
    )
    return lines


def run_resilience_load(
    *,
    meetings_root: Path,
    meeting_id: str,
    asr: AsrEngine,
    speakers: int = 32,
    window_seconds: float = 1.0,
    asr_profile: str = "fast",
    async_asr: bool = True,
    max_queued_audio_seconds: float = 120.0,
    silence_minutes: float = 0.5,
) -> dict[str, float | int | str | None]:
    """Drive resilience load lines through the pipeline; return metrics."""
    from jazz_scribe import __version__
    from jazz_scribe.meeting_store import MeetingStore
    from jazz_scribe.pipeline import MeetingPipeline

    lines = build_resilience_load_lines(
        speakers=speakers, silence_minutes=silence_minutes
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
        async_asr=async_asr,
        max_queued_audio_seconds=max_queued_audio_seconds,
        segment_mode="fixed",
    )
    started = time.perf_counter()
    for line in lines:
        pipeline.handle_line(line)
    pipeline.finish()
    elapsed = time.perf_counter() - started
    snap = pipeline.metrics_snapshot()
    roster = store.read_participants_raw()
    metrics: dict[str, float | int | str | None] = {
        "mode": "resilience-load",
        "speakers": speakers,
        "lines": len(lines),
        "elapsed_seconds": round(elapsed, 4),
        "meeting_id": meeting_id,
        "participant_rows": len(roster),
        "rejoin_total": sum(int(p.get("rejoin_count") or 0) for p in roster),
        "median_rtf": snap.get("median_rtf"),
        "p50_latency_ms": snap.get("p50_latency_ms"),
        "max_latency_ms": snap.get("max_latency_ms"),
        "latency_sample_count": snap.get("latency_sample_count"),
        "max_queue_lag_seconds": snap.get("max_queue_lag_seconds"),
        "lost_audio_seconds": snap.get("lost_audio_seconds"),
        "asr_chunks": snap.get("asr_chunks"),
        "asr_errors": snap.get("asr_errors"),
        "overflow_drop_count": snap.get("overflow_drop_count"),
        "peak_rss_mb": snap.get("peak_rss_mb"),
        "rss_mb": snap.get("rss_mb"),
    }
    store.write_meta(
        {
            "source": "resilience-load",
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
