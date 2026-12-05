"""Ctrl+C / window-close style shutdown drains ASR queue and writes metrics."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.transport import encode_message


def test_finish_after_partial_meeting_writes_left_state(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "shutdown-1")
    store.write_meta({"source": "test"})
    pipe = MeetingPipeline(
        store,
        MockAsrEngine(),
        window_seconds=0.5,
        async_asr=True,
    )
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": "2026-12-06T10:00:00Z",
                "type": "meeting_started",
                "detail": {},
            },
        )
    )
    pcm = b"\x00\x00" * 8_000
    pipe._enqueue_segment(
        AudioSegment(
            participant_id="alice",
            seq_start=0,
            seq_end=0,
            sample_rate=16_000,
            pcm16_le=pcm,
        )
    )
    # Simulate Ctrl+C / window close: finish without meeting_ended.
    pipe.finish()
    assert pipe.recording_state == "left"
    meta = json.loads(store.meta_path.read_text(encoding="utf-8"))
    assert meta["asr_chunks"] >= 1
    rows = [
        json.loads(line)
        for line in store.events_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    states = [r for r in rows if r["type"] == "scribe_state"]
    assert any(r["detail"].get("recording_state") == "left" for r in states)


def test_double_finish_is_idempotent(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "shutdown-2")
    store.write_meta({"source": "test"})
    pipe = MeetingPipeline(store, MockAsrEngine(), async_asr=True)
    pipe.finish()
    pipe.finish()
    assert pipe.recording_state == "left"


def test_bridge_reconnected_event_accepted(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "reconnect-1")
    store.write_meta({"source": "test"})
    pipe = MeetingPipeline(store, MockAsrEngine())
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": "2026-12-06T10:00:01Z",
                "type": "bridge_reconnected",
                "detail": {"attempt": 2},
            },
        )
    )
    pipe.finish()
    text = store.events_path.read_text(encoding="utf-8")
    assert "bridge_reconnected" in text
