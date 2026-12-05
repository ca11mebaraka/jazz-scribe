"""TranscriptSegment keeps raw ASR text alongside polished text."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.types import TranscriptSegment


def test_transcript_segment_includes_raw_text_when_different(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "raw1")
    store.append_transcript_segment(
        TranscriptSegment(
            ts_start="t0",
            ts_end="t1",
            participant_id="a",
            participant_name="A",
            text="СалютДжаз, срок 15 декабря",
            engine="mock",
            model="n/a",
            raw_text="Salute Jazz, срок пятнадцатое декабря",
        )
    )
    row = json.loads(store.transcript_jsonl_path.read_text(encoding="utf-8").strip())
    assert row["text"] == "СалютДжаз, срок 15 декабря"
    assert row["raw_text"] == "Salute Jazz, срок пятнадцатое декабря"
    md = store.transcript_md_path.read_text(encoding="utf-8")
    assert "СалютДжаз" in md
    assert "Salute Jazz" not in md


def test_transcript_omits_raw_when_identical() -> None:
    seg = TranscriptSegment(
        ts_start="t0",
        ts_end="t1",
        participant_id="a",
        participant_name="A",
        text="hello",
        engine="mock",
        model="n/a",
        raw_text="hello",
    )
    assert "raw_text" not in seg.to_dict()
