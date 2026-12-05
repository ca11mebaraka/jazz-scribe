"""Late PCM after finish must be counted as lost, not silently dropped."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.transport import encode_pcm_frame


def test_late_pcm_after_finish_counts_lost_audio(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "late-pcm")
    store.write_meta({"source": "test"})
    pipe = MeetingPipeline(
        store,
        MockAsrEngine(),
        window_seconds=1.0,
        segment_mode="fixed",
        async_asr=True,
    )
    pipe.finish()
    pcm = b"\x00\x00" * 8_000  # 0.5s
    pipe.handle_line(
        encode_pcm_frame(
            participant_id="alice",
            seq=1,
            sample_rate=16_000,
            pcm16_le=pcm,
        )
    )
    snap = pipe.metrics_snapshot()
    assert snap["lost_audio_seconds"] == 0.5
    assert snap["asr_chunks"] == 0
    import json

    meta = json.loads(store.meta_path.read_text(encoding="utf-8"))
    assert meta["lost_audio_seconds"] == 0.5
