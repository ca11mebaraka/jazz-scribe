"""Lag-based ASR profile downgrade events (M5)."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline


def test_profile_downgrade_emits_event(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "lag-1")
    asr = build_asr_engine(AsrConfig(engine="mock", profile="quality"))
    pipe = MeetingPipeline(
        store,
        asr,
        window_seconds=1.0,
        asr_profile="quality",
        lag_downgrade_seconds=0.0,  # force downgrade on any lag
    )
    # Simulate backlog by reporting artificial lag
    pipe.note_queue_lag(12.0)
    assert pipe.asr_profile == "balanced"
    events = store.events_path.read_text(encoding="utf-8")
    assert "asr_profile_changed" in events
    # Second larger lag → fast
    pipe.note_queue_lag(25.0)
    assert pipe.asr_profile == "fast"
