"""Profile downgrade must reload model (fast → small / v2_ctc), not only rename profile."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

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


def test_gigaam_set_profile_fast_reloads_v2_ctc(monkeypatch: pytest.MonkeyPatch) -> None:
    """gigaam 0.1.0 has no decode knobs — set_profile must swap v2_rnnt → v2_ctc."""
    from jazz_scribe.asr.gigaam_engine import GigaAMEngine

    loaded: list[str] = []

    def _load(name: str, *args, **kwargs):
        loaded.append(str(name))
        return MagicMock(name=f"weights-{name}")

    fake = SimpleNamespace(load_model=_load)
    monkeypatch.setitem(sys.modules, "gigaam", fake)
    eng = GigaAMEngine(AsrConfig(engine="gigaam", profile="balanced"))
    assert eng.model == "v2_rnnt"
    assert loaded == ["v2_rnnt"]
    eng.set_profile("fast")
    assert eng.model == "v2_ctc"
    assert eng._profile == "fast"
    assert loaded == ["v2_rnnt", "v2_ctc"]
    # Same profile → no second reload.
    eng.set_profile("fast")
    assert loaded == ["v2_rnnt", "v2_ctc"]
    # quality shares v2_rnnt with balanced — retag only.
    eng.set_profile("balanced")
    assert eng.model == "v2_rnnt"
    assert loaded == ["v2_rnnt", "v2_ctc", "v2_rnnt"]
    eng.set_profile("quality")
    assert eng.model == "v2_rnnt"
    assert loaded == ["v2_rnnt", "v2_ctc", "v2_rnnt"]


def test_pipeline_gigaam_downgrade_records_v2_ctc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from jazz_scribe.asr.gigaam_engine import GigaAMEngine

    loaded: list[str] = []

    def _load(name: str, *args, **kwargs):
        loaded.append(str(name))
        return MagicMock(name=f"weights-{name}")

    monkeypatch.setitem(sys.modules, "gigaam", SimpleNamespace(load_model=_load))
    asr = GigaAMEngine(AsrConfig(engine="gigaam", profile="balanced"))
    store = MeetingStore(tmp_path, "giga-reload-1")
    store.write_meta({"source": "test"})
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
    assert asr.model == "v2_ctc"
    assert "v2_ctc" in loaded
    events = [
        json.loads(line)
        for line in store.events_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    changed = [e for e in events if e["type"] == "asr_profile_changed"]
    assert changed
    assert changed[-1]["detail"]["to"] == "fast"
    assert changed[-1]["detail"]["model"] == "v2_ctc"
