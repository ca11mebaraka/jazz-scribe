"""Profile downgrade must reload model (fast → small), not only rename profile."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline


def test_fast_profile_maps_to_small_model() -> None:
    asr = build_asr_engine(AsrConfig(engine="mock", profile="balanced"))
    assert asr.model == "fixture-v1"
    asr.set_profile("fast")
    assert asr.model == "small"


def test_pipeline_downgrade_reloads_model_and_records_it(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "reload-1")
    store.write_meta({"source": "test"})
    asr = build_asr_engine(AsrConfig(engine="mock", profile="balanced"))
    asr.set_profile("balanced")
    pipe = MeetingPipeline(
        store,
        asr,
        window_seconds=1.0,
        asr_profile="balanced",
        lag_downgrade_seconds=0.0,
        segment_mode="fixed",
        async_asr=False,
    )
    pipe.note_queue_lag(25.0)
    assert pipe.asr_profile == "fast"
    assert asr.model == "small"
    events = [
        json.loads(line)
        for line in store.events_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    changed = [e for e in events if e["type"] == "asr_profile_changed"]
    assert changed
    assert changed[-1]["detail"]["to"] == "fast"
    assert changed[-1]["detail"]["model"] == "small"
