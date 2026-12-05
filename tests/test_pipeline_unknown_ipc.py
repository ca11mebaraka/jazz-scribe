from __future__ import annotations

import logging
from pathlib import Path

import pytest

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.transport import encode_control, encode_message


def _pipeline(tmp_path: Path) -> MeetingPipeline:
    store = MeetingStore(tmp_path, "unk1")
    return MeetingPipeline(
        store,
        build_asr_engine(AsrConfig(engine="mock", vad="energy")),
        window_seconds=0.5,
    )


def test_pipeline_ignores_unknown_message_type(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    pipe = _pipeline(tmp_path)
    with caplog.at_level(logging.INFO, logger="jazz_scribe.pipeline"):
        pipe.handle_line(encode_message("future_envelope", {"x": 1}))
    assert any("unknown IPC message type" in r.message for r in caplog.records)
    # Still accepts normal frames afterwards.
    pipe.handle_line(
        encode_message("event", {"ts": "t0", "type": "meeting_started", "detail": {}})
    )


def test_pipeline_ignores_misdirected_control(tmp_path: Path) -> None:
    pipe = _pipeline(tmp_path)
    pipe.handle_line(encode_control("chat_send", text="should-not-crash"))
    pipe.handle_line(
        encode_message("event", {"ts": "t1", "type": "meeting_started", "detail": {}})
    )
