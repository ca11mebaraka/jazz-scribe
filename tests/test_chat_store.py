from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.chat_store import (
    ChatRecord,
    chat_record_from_event_detail,
    load_chat_jsonl,
    render_chat_md,
)
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.simulator import build_demo_meeting_lines
from jazz_scribe.transport import encode_chat_message_event, encode_message


def test_chat_record_markdown_and_edit_delete() -> None:
    msg = ChatRecord(
        ts="2026-12-05T10:15:01Z",
        message_id="m1",
        participant_id="p1",
        participant_name="Алиса",
        text="текст",
    )
    assert "Алиса: текст" in msg.markdown_line()
    edit = ChatRecord(
        ts="t2",
        message_id="m1",
        participant_id="p1",
        participant_name="Алиса",
        text="новый",
        kind="edit",
        edited=True,
    )
    assert "(правка)" in edit.markdown_line()
    deleted = ChatRecord(
        ts="t3",
        message_id="m1",
        participant_id="p1",
        participant_name="Алиса",
        text="",
        kind="delete",
        deleted=True,
    )
    assert "(удалено)" in deleted.markdown_line()


def test_private_messages_skipped_by_default() -> None:
    rec = chat_record_from_event_detail(
        ts="t0",
        participant_id="p1",
        participant_name="Алиса",
        detail={"message_id": "m1", "text": "secret", "is_private": True},
        event_type="chat_message",
    )
    assert rec is None


def test_meeting_store_writes_chat_jsonl_and_md(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "chat-meet")
    ok = store.append_chat(
        ChatRecord(
            ts="2026-12-05T10:15:01Z",
            message_id="m1",
            participant_id="alice",
            participant_name="Алиса",
            text="привет",
            source="mock",
        )
    )
    assert ok is True
    assert store.chat_jsonl_path.exists()
    assert store.chat_md_path.exists()
    rows = load_chat_jsonl(store.chat_jsonl_path)
    assert len(rows) == 1
    assert rows[0].text == "привет"
    md = store.chat_md_path.read_text(encoding="utf-8")
    assert "# Чат встречи chat-meet" in md
    assert "Алиса: привет" in md
    # dedupe
    assert (
        store.append_chat(
            ChatRecord(
                ts="t2",
                message_id="m1",
                participant_id="alice",
                participant_name="Алиса",
                text="dup",
            )
        )
        is False
    )


def test_pipeline_mirrors_chat_into_events_and_files(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "pipe-chat")
    pipe = MeetingPipeline(
        store,
        build_asr_engine(AsrConfig(engine="mock", vad="energy")),
        window_seconds=0.5,
    )
    pipe.handle_line(
        encode_chat_message_event(
            message_id="m9",
            text="из пайплайна",
            created_at="2026-12-05T11:00:00Z",
            participant_id="bob",
            participant_name="Боб",
            source="mock",
        )
    )
    events = store.events_path.read_text(encoding="utf-8")
    assert "chat_message" in events
    assert "m9" in events
    chat_lines = [
        json.loads(x)
        for x in store.chat_jsonl_path.read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    assert chat_lines[0]["message_id"] == "m9"
    assert "Боб: из пайплайна" in store.chat_md_path.read_text(encoding="utf-8")


def test_pipeline_dedupes_chat_message_by_message_id(tmp_path: Path) -> None:
    """SDK echo: messageSent (name=null) + messageReceived (named) share message_id."""
    store = MeetingStore(tmp_path, "pipe-dedupe")
    pipe = MeetingPipeline(
        store,
        build_asr_engine(AsrConfig(engine="mock", vad="energy")),
        window_seconds=0.5,
        names={"bot": "Протоколист (запись)"},
    )
    pipe.commands.bot_id = "bot"
    pipe.handle_line(
        encode_chat_message_event(
            message_id="same-id",
            text="Команда отклонена: нет прав.",
            created_at="2026-12-05T12:10:05.331Z",
            participant_id="bot",
            participant_name=None,
            source="sdk-chat-plugin",
        )
    )
    pipe.handle_line(
        encode_chat_message_event(
            message_id="same-id",
            text="Команда отклонена: нет прав.",
            created_at="2026-12-05T12:10:05.000Z",
            participant_id="bot",
            participant_name="Протоколист (запись)",
            source="sdk-chat-plugin",
        )
    )
    event_rows = [
        json.loads(x)
        for x in store.events_path.read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    chat_msgs = [e for e in event_rows if e.get("type") == "chat_message"]
    assert len(chat_msgs) == 1
    assert chat_msgs[0]["participant_name"] == "Протоколист (запись)"
    chat_lines = [
        json.loads(x)
        for x in store.chat_jsonl_path.read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    assert len(chat_lines) == 1


def test_simulator_demo_writes_chat(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "sim-chat")
    pipe = MeetingPipeline(
        store,
        build_asr_engine(AsrConfig(engine="mock", vad="energy")),
        window_seconds=0.5,
        names={"alice": "Алиса", "bob": "Боб"},
    )
    for line in build_demo_meeting_lines():
        pipe.handle_line(line)
    pipe.finish()
    assert store.chat_jsonl_path.exists()
    body = store.chat_jsonl_path.read_text(encoding="utf-8")
    assert "sim-chat-1" in body
    assert "привет из симулятора" in body
    assert "Алиса" in store.chat_md_path.read_text(encoding="utf-8")


def test_edit_event_appended(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "edit1")
    pipe = MeetingPipeline(
        store,
        build_asr_engine(AsrConfig(engine="mock", vad="energy")),
        window_seconds=0.5,
    )
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": "t1",
                "type": "chat_message_edited",
                "participant_id": "alice",
                "participant_name": "Алиса",
                "detail": {
                    "message_id": "m1",
                    "text": "исправлено",
                    "edited_at": "t1",
                    "source": "mock",
                },
            },
        )
    )
    md = store.chat_md_path.read_text(encoding="utf-8")
    assert "(правка)" in md
    assert "исправлено" in md


def test_render_chat_md_helper() -> None:
    text = render_chat_md(
        [
            ChatRecord(
                ts="t",
                message_id="1",
                participant_id="a",
                participant_name="Алиса",
                text="x",
            )
        ],
        "mid",
    )
    assert text.startswith("# Чат встречи mid")
