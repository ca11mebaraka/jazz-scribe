from __future__ import annotations

from jazz_scribe.llm.extractive import build_extractive_protocol


def test_extractive_covers_long_transcript_not_just_head() -> None:
    lines = []
    for i in range(1, 21):
        lines.append(f"[t{i:02d}] Спикер: реплика номер {i} по теме повестки")
    # Plant a decision and action late in the meeting.
    lines[14] = "[t15] Антон: Решили утвердить план на квартал"
    lines[17] = "[t18] Николай: Возьму задачу подготовить отчёт до пятницы"

    protocol = build_extractive_protocol(
        transcript_lines=lines,
        participants=[{"name": "Антон"}, {"name": "Николай"}],
    )
    kept = [p for d in protocol.key_discussions for p in d.points]
    assert len(kept) >= 16  # was hard-capped at 8 before
    # Tail content must appear somewhere (discussion sample or structured fields).
    blob = " ".join(kept) + " " + protocol.summary
    assert "реплика номер 20" in blob or "реплика номер 19" in blob
    assert protocol.decisions
    assert "квартал" in protocol.decisions[0].text
    assert protocol.action_items
    # Topic should not be the first greeting-like line only.
    assert "реплика номер 1" not in protocol.topic
    assert protocol.meta.get("transcript_lines") == 20
