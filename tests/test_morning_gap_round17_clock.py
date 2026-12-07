"""Round 17: a backwards system clock must not mix meetings or reorder decisions."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from jazz_scribe.llm.render import sort_decisions
from jazz_scribe.llm.types import Decision
from jazz_scribe.session_id import allocate_session_id


def test_same_timestamp_does_not_reuse_an_existing_folder(tmp_path: Path) -> None:
    when = datetime(2026, 12, 7, 10, 5, 1)
    first = allocate_session_id(room="live", when=when, meetings_root=tmp_path)
    (tmp_path / first).mkdir()
    (tmp_path / first / "transcript.md").write_text("уже было\n", encoding="utf-8")
    second = allocate_session_id(room="live", when=when, meetings_root=tmp_path)
    assert second != first
    assert second.startswith(first)
    assert not (tmp_path / second).exists()


def test_backwards_clock_keeps_decision_speech_order() -> None:
    items = [
        Decision(text="первое", source_ts="2026-12-07T10:05:00Z"),
        Decision(text="второе", source_ts="2026-12-07T09:58:00Z"),
    ]
    assert [d.text for d in sort_decisions(items)] == ["первое", "второе"]


def test_monotonic_timestamps_still_sort_chronologically() -> None:
    items = [
        Decision(text="позже", source_ts="2026-12-07T10:06:00Z"),
        Decision(text="раньше", source_ts="2026-12-07T10:05:00Z"),
    ]
    assert [d.text for d in sort_decisions(items)] == ["раньше", "позже"]
