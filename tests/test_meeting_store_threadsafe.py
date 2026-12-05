"""Concurrent MeetingStore appends must not tear JSONL lines."""

from __future__ import annotations

import json
import threading
from pathlib import Path

from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.types import MeetingEvent, TranscriptSegment


def test_concurrent_event_and_transcript_appends(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "io-race")
    store.write_meta({"source": "test"})
    errors: list[BaseException] = []

    def write_events() -> None:
        try:
            for i in range(40):
                store.append_event(
                    MeetingEvent(
                        ts="2026-01-01T00:00:00Z",
                        type="bridge_status",
                        detail={"i": i},
                    )
                )
        except BaseException as exc:  # noqa: BLE001 — collect for assertion
            errors.append(exc)

    def write_transcript() -> None:
        try:
            for i in range(40):
                store.append_transcript_segment(
                    TranscriptSegment(
                        ts_start="2026-01-01T00:00:00Z",
                        ts_end="2026-01-01T00:00:01Z",
                        participant_id="p",
                        participant_name="p",
                        text=f"line-{i}",
                        engine="mock",
                        model="mock",
                    )
                )
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [
        threading.Thread(target=write_events),
        threading.Thread(target=write_transcript),
        threading.Thread(target=write_events),
        threading.Thread(target=write_transcript),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    for path in (store.events_path, store.transcript_jsonl_path):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                json.loads(line)
