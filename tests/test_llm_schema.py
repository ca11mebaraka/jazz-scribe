from __future__ import annotations

import pytest

from jazz_scribe.llm.schema import ProtocolValidationError, parse_protocol


def test_parse_protocol_rejects_empty_topic_and_summary() -> None:
    data = {
        "schema_version": "1.0",
        "language": "ru",
        "topic": "",
        "participants": [{"name": "Алиса"}],
        "summary": "",
        "key_discussions": [],
        "decisions": [],
        "action_items": [],
        "open_questions": [],
        "meta": {},
    }
    with pytest.raises(ProtocolValidationError, match="empty field: topic"):
        parse_protocol(data)


def test_parse_protocol_normalizes_open_questions_objects() -> None:
    data = {
        "schema_version": "1.0",
        "language": "ru",
        "topic": "План",
        "participants": [{"name": "Алиса"}],
        "summary": "Короткое резюме.",
        "key_discussions": [],
        "decisions": [],
        "action_items": [],
        "open_questions": [{"question": "Когда деплой?"}, "Кто on-call?"],
        "meta": {},
    }
    protocol = parse_protocol(data)
    assert protocol.open_questions == ["Когда деплой?", "Кто on-call?"]
