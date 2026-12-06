"""Deferred/record mode must not keep full PCM backlog in RAM."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.segmenter import AudioSegment


class _MockAsr:
    name = "mock"
    model = "m"
    cpu_threads = 1

    def transcribe(self, segment: AudioSegment) -> str:
        # Distinct per segment so catch-up rows stay unique.
        return f"seg-{segment.seq_start}"


def _pcm_half_second() -> bytes:
    return b"\x00\x01" * 8_000  # 0.5 s @ 16 kHz mono PCM16


def test_deferred_buffers_on_disk_without_ram_pcm(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "def-disk")
    pipe = MeetingPipeline(
        store,
        _MockAsr(),
        async_asr=True,
        max_queued_audio_seconds=1.0,
        auto_defer_asr=False,
    )
    pipe.enter_deferred_asr(reason="test")
    pcm = _pcm_half_second()
    for i in range(20):
        pipe._enqueue_segment(AudioSegment("p0", i, i, 16_000, pcm))

    # Soft-cap is for live ASR backlog; deferred keeps recording (no drop).
    assert pipe._overflow_drop_count == 0
    assert len(pipe._deferred_segments) == 20
    assert pipe._queued_audio_seconds == 10.0

    # PCM lives on disk; in-memory backlog must not retain full audio.
    wavs = list((store.path / "deferred_pcm").glob("*.wav"))
    assert len(wavs) == 20
    held = sum(len(seg.pcm16_le) for seg in pipe._deferred_segments)
    assert held == 0, f"deferred RAM PCM must be empty, held={held} bytes"

    pipe.finish()
    rows = [
        json.loads(line)
        for line in store.transcript_jsonl_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(rows) == 20
    assert {r["text"] for r in rows} == {f"seg-{i}" for i in range(20)}
    assert len(pipe._deferred_segments) == 0


def test_record_mode_also_releases_ram_pcm(tmp_path: Path) -> None:
    from jazz_scribe.asr.record_only import RecordOnlyAsrEngine

    store = MeetingStore(tmp_path, "rec-disk")
    pipe = MeetingPipeline(
        store,
        RecordOnlyAsrEngine(),
        async_asr=False,
        auto_defer_asr=False,
    )
    assert pipe.asr_mode == "record"
    pcm = _pcm_half_second()
    for i in range(8):
        pipe._enqueue_segment(AudioSegment("p0", i, i, 16_000, pcm))
    held = sum(len(seg.pcm16_le) for seg in pipe._deferred_segments)
    assert held == 0
    assert list((store.path / "deferred_pcm").glob("*.wav"))
    pipe.finish()
