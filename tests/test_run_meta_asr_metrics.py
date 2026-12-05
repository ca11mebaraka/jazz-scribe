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
    # Sub-ms mock ASR may yield 0.0 latency; aggregates must still be numeric.
    assert isinstance(meta.get("p50_latency_ms"), (int, float))
    assert isinstance(meta.get("max_latency_ms"), (int, float))
    assert meta["p50_latency_ms"] >= 0
    assert meta["max_latency_ms"] >= meta["p50_latency_ms"]
    assert meta["latency_sample_count"] >= 1
    events = store.meta_path.parent.joinpath("events.jsonl").read_text(encoding="utf-8")
    assert "latency_ms" in events


def test_zero_latency_still_records_p50(tmp_path: Path, monkeypatch) -> None:
    """Windows CI mock can finish in 0.0 ms — p50 must not stay None."""
    import jazz_scribe.pipeline as pipeline_mod

    store = MeetingStore(tmp_path, "meta-zero-lat")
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
    # Force identical monotonic stamps around ASR so latency_ms == 0.
    clock = {"t": 1000.0}

    def fake_mono() -> float:
        return clock["t"]

    monkeypatch.setattr(pipeline_mod.time, "monotonic", fake_mono)
    pcm = b"\x00\x00" * 16_000
    pipe._transcribe_and_flush(
        AudioSegment(
            participant_id="p1",
            seq_start=1,
            seq_end=1,
            sample_rate=16_000,
            pcm16_le=pcm,
        )
    )
    pipe.finish()
    meta = json.loads(store.meta_path.read_text(encoding="utf-8"))
    assert meta.get("p50_latency_ms") == 0.0
    assert meta.get("max_latency_ms") == 0.0
    assert meta["latency_sample_count"] >= 1
