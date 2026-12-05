"""run_meta.json ASR metrics (issue #52)."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.segmenter import AudioSegment


def test_finish_writes_median_rtf_and_cpu_threads(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "meta-metrics")
    store.write_meta({"source": "test", "app_version": "0.0.0"})
    asr = build_asr_engine(AsrConfig(engine="mock", profile="fast"))
    asr.set_profile("fast")
    pipe = MeetingPipeline(
        store,
        asr,
        window_seconds=1.0,
        asr_profile="fast",
        segment_mode="fixed",
        async_asr=False,
    )
    pcm = b"\x00\x00" * 16_000  # 1s
    for _ in range(3):
        pipe._transcribe_and_flush(
            AudioSegment(
                participant_id="p1",
                seq_start=1,
                seq_end=1,
                sample_rate=16_000,
                pcm16_le=pcm,
            )
        )
    pipe.note_queue_lag(3.5)
    pipe.finish()
    meta = json.loads(store.meta_path.read_text(encoding="utf-8"))
    assert "median_rtf" in meta
    assert meta["max_queue_lag_seconds"] >= 3.5
    assert meta["lost_audio_seconds"] == 0.0
    assert meta["cpu_threads"] >= 1
    assert meta["asr_chunks"] == 3
    # Issue #52: peak RAM + utterance latency aggregates in live run_meta.
    assert "peak_rss_mb" in meta
    peak = meta.get("peak_rss_mb")
    # Linux/mac always populate; Windows uses WorkingSet — allow None only if
    # the host truly cannot sample RSS (exotic runners), else require > 0.
    assert peak is None or (isinstance(peak, (int, float)) and peak > 0)
    assert isinstance(meta.get("p50_latency_ms"), (int, float))
    assert isinstance(meta.get("max_latency_ms"), (int, float))
    assert meta["latency_sample_count"] >= 1
    events = store.meta_path.parent.joinpath("events.jsonl").read_text(encoding="utf-8")
    assert "latency_ms" in events
