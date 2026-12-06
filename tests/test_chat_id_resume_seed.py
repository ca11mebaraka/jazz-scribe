"""Pipeline chat-id dedupe must seed from disk on process resume."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.scribe_commands import ChatCommandsConfig
from jazz_scribe.transport import encode_chat_message_event


def test_resume_replays_same_message_id_does_not_re_pause(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "chat-resume")
    pipe1 = MeetingPipeline(
        store,
        MockAsrEngine(),
        chat_commands=ChatCommandsConfig(allow="any"),
        chat_source="mock",
    )
    pipe1.handle_line(
        encode_chat_message_event(
            message_id="pause-1",
            text="/scribe pause",
            created_at="2026-12-07T00:00:00Z",
            participant_id="op",
            participant_name="Оператор",
            source="mock",
        )
    )
    assert pipe1.recording_state == "paused"
    pipe1.finish()

    # New process on the same meeting folder.
    pipe2 = MeetingPipeline(
        store,
        MockAsrEngine(),
        chat_commands=ChatCommandsConfig(allow="any"),
        chat_source="mock",
    )
    assert pipe2.recording_state == "recording"
    pipe2.handle_line(
        encode_chat_message_event(
            message_id="pause-1",
            text="/scribe pause",
            created_at="2026-12-07T00:00:00Z",
            participant_id="op",
            participant_name="Оператор",
            source="mock",
        )
    )
    # Replay must not re-fire the command or re-append chat/events.
    assert pipe2.recording_state == "recording"
    chat_rows = [
        json.loads(line)
        for line in store.chat_jsonl_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert sum(1 for r in chat_rows if r.get("message_id") == "pause-1") == 1
