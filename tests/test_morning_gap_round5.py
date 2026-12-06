"""Chat length cap must not change which /scribe command is accepted."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.asr.polish import PolishOptions
from jazz_scribe.chat_sanitize import DEFAULT_TEXT_MAX
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.scribe_commands import ChatCommandsConfig
from jazz_scribe.transport import encode_chat_message_event


def _chat(message_id: str, text: str) -> bytes:
    return encode_chat_message_event(
        message_id=message_id,
        text=text,
        created_at="2026-12-07T07:10:00Z",
        participant_id="анна",
        participant_name="Анна",
        source="mock",
    )


def test_chat_cap_keeps_hidden_tail_out_of_the_command(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path / "Документы Jazz", "встреча утро")
    pipe = MeetingPipeline(
        store,
        MockAsrEngine(),
        polish=PolishOptions(enabled=False),
        chat_commands=ChatCommandsConfig(allow="any"),
        chat_source="mock",
    )
    cap = DEFAULT_TEXT_MAX
    prefix = "/scribe pause"
    padded = prefix + (" " * (cap - len(prefix)))
    assert len(padded) == cap
    hidden = padded + "now"
    pipe.handle_line(_chat("c-hidden", hidden))
    assert pipe.recording_state == "recording"

    exact = "я" * cap
    pipe.handle_line(_chat("c-exact", exact))
    pipe.handle_line(_chat("c-script", "<script>/scribe pause"))
    assert pipe.recording_state == "recording"

    chat = store.chat_md_path.read_text(encoding="utf-8")
    assert "now" not in chat
    assert "<script" not in chat
    assert "‹filtered›" in chat
    assert exact in chat
    assert exact + "…" not in chat
    # Ellipsis stays inside the cap, so a second sanitize does not eat another character.
    assert padded[:-1] + "…" in chat
    assert padded + "…" not in chat
