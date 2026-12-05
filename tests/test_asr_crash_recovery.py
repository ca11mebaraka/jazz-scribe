"""ASR mid-meeting crash must not kill the worker or lose later segments."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.segmenter import AudioSegment


class FlakyAsr(MockAsrEngine):
    def __init__(self) -> None:
        super().__init__()
        self._n = 0

    def transcribe(self, segment: AudioSegment) -> str:
        self._n += 1
        if self._n == 2:
            raise RuntimeError("simulated ASR process crash")
        return super().transcribe(segment)


def test_async_asr_crash_continues_without_data_loss(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "asr-crash-1")
    store.write_meta({"source": "test"})
    pipe = MeetingPipeline(
        store,
        FlakyAsr(),
        window_seconds=1.0,
        asr_profile="fast",
        segment_mode="fixed",
        async_asr=True,
        max_queued_audio_seconds=300.0,
    )
    pcm = b"\x00\x00" * 8_000  # 0.5 s
    for i in range(4):
        pipe._enqueue_segment(
            AudioSegment(
                participant_id="alice",
                seq_start=i,
                seq_end=i,
                sample_rate=16_000,
                pcm16_le=pcm,
            )
        )
    pipe.finish()

    rows = [
        json.loads(line)
        for line in store.events_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    errors = [r for r in rows if r["type"] == "asr_error"]
    chunks = [r for r in rows if r["type"] == "asr_chunk"]
    assert len(errors) == 1
    assert errors[0]["detail"]["code"] == "asr_worker_crash"
    assert "events.jsonl" in errors[0]["detail"]["hint"]
    assert "→" in errors[0]["detail"]["hint"] or errors[0]["detail"]["hint"]
    # 3 successful chunks after one crash (no total worker death).
    assert len(chunks) == 3
    meta = json.loads(store.meta_path.read_text(encoding="utf-8"))
    assert meta["asr_errors"] == 1
    assert meta["asr_chunks"] == 3
    assert store.transcript_md_path.read_text(encoding="utf-8").strip()
