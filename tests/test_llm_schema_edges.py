"""Protocol schema validation edge / fuzz-ish cases."""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from jazz_scribe.llm.render import render_protocol_md
from jazz_scribe.llm.schema import ProtocolValidationError, parse_protocol
from jazz_scribe.llm.types import MeetingProtocol


def _valid(**overrides):
    base = {
        "topic": "Стендап",
        "summary": "Обсудили статус",
        "participants": [{"name": "Анна"}],
        "key_discussions": [{"title": "Статус", "points": ["OK"]}],
        "decisions": [{"text": "Деплоим"}],
        "action_items": [{"what": "Написать отчёт", "owner": "Анна"}],
        "open_questions": ["Когда релиз?"],
    }
    base.update(overrides)
    return base


def test_parse_rejects_non_object() -> None:
    with pytest.raises(ProtocolValidationError, match="объектом"):
        parse_protocol([])  # type: ignore[arg-type]


def test_parse_rejects_missing_and_empty() -> None:
    with pytest.raises(ProtocolValidationError, match="отсутствует поле"):
        parse_protocol({"topic": "x"})
    with pytest.raises(ProtocolValidationError, match="пустое поле: topic"):
        parse_protocol(_valid(topic="  "))
    with pytest.raises(ProtocolValidationError, match="пустое поле: summary"):
        parse_protocol(_valid(summary=""))


def test_parse_accepts_string_decisions_and_question_objects() -> None:
    data = _valid(
        decisions=["Простое решение", {"text": "Сложное", "decided_by": "Боб"}],
        open_questions=["Q1", {"question": "Q2?"}, {"question": "  "}, 12],
        action_items=[
            {"text": "via text key"},
            {"what": "", "owner": "x"},
            "skip-me",
            {"what": "ok", "assignee": "Ира", "due": "завтра"},
        ],
        key_discussions=[
            "skip",
            {"title": "", "points": ["x"]},
            {"title": "T", "points": []},
            {"title": "OK", "points": ["p1"]},
        ],
        participants=[{"name": ""}, "x", {"name": "Вася", "role": "host"}],
    )
    proto = parse_protocol(data)
    assert any(d.text == "Простое решение" for d in proto.decisions)
    assert "Q1" in proto.open_questions and "Q2?" in proto.open_questions
    assert any(a.what == "via text key" for a in proto.action_items)
    assert any(a.owner == "Ира" and a.deadline == "завтра" for a in proto.action_items)
    assert len(proto.key_discussions) == 1
    assert [p.name for p in proto.participants] == ["Вася"]


def test_render_empty_sections() -> None:
    proto = MeetingProtocol(
        schema_version="1.0",
        language="ru",
        topic="Пусто",
        participants=[],
        summary="",
        key_discussions=[],
        decisions=[],
        action_items=[],
        open_questions=[],
        meta={},
    )
    md = render_protocol_md(proto)
    assert "не указаны" in md
    assert "нет резюме" in md
    assert md.count("_(нет)_") >= 3


@given(st.text(min_size=1, max_size=40), st.text(min_size=1, max_size=80))
@settings(max_examples=30, deadline=None)
def test_parse_roundtrip_minimal(topic: str, summary: str) -> None:
    topic_s, summary_s = topic.strip(), summary.strip()
    if not topic_s or not summary_s:
        return
    proto = parse_protocol(_valid(topic=topic_s, summary=summary_s))
    assert proto.topic == topic_s
    assert proto.summary == summary_s
    md = render_protocol_md(proto)
    assert topic_s in md
