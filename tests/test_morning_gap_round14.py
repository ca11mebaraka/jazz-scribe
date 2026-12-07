"""Round 14: blank participants, a copied session, a huge transcript line."""

from __future__ import annotations

import shutil
import threading
import time
from pathlib import Path

from jazz_scribe.llm.extractive import build_extractive_protocol
from jazz_scribe.llm.render import render_protocol_md
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.roster import Roster
from jazz_scribe.types import EventType, MeetingEvent, TranscriptSegment


def _join(roster: Roster, pid: str, name: str | None) -> None:
    roster.handle_event(
        MeetingEvent(
            ts="2026-12-07T02:00:00+03:00",
            type=EventType.PARTICIPANT_JOINED.value,
            participant_id=pid,
            participant_name=name,
        )
    )


def _participant_labels(md: str) -> list[str]:
    labels: list[str] = []
    for line in md.splitlines():
        if not line.startswith("- ") or " (вход " not in line:
            continue
        labels.append(line.split(" (вход ", 1)[0][2:].strip())
    return labels


def test_blank_and_bidi_names_stay_readable(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "пусто")
    roster = Roster(store)
    _join(roster, "p-blank", "   ")
    _join(roster, "p-nl", "\n")
    _join(roster, "p-bidi", "\u202e")
    _join(roster, "p-anna", "Анна\u202e")
    by_id = {p.id: p.name for p in roster.participants}
    assert by_id["p-blank"] == "p-blank"
    assert by_id["p-nl"] == "p-nl"
    assert by_id["p-bidi"] == "p-bidi"
    assert by_id["p-anna"] == "Анна"
    assert "\u202e" not in "".join(by_id.values())

    roster.handle_event(
        MeetingEvent(
            ts="2026-12-07T02:01:00+03:00",
            type=EventType.PARTICIPANT_UPDATED.value,
            participant_id="p-anna",
            participant_name="   ",
        )
    )
    assert {p.id: p.name for p in roster.participants}["p-anna"] == "Анна"


def test_old_blank_roster_and_copied_folder_render_names(tmp_path: Path) -> None:
    """A session copied as a folder still rebuilds a protocol with visible names."""
    store = MeetingStore(tmp_path / "export", "планёрка")
    roster = Roster(store)
    _join(roster, "p-blank", "   ")
    _join(roster, "p-anna", "Анна")
    store.append_transcript_segment(
        TranscriptSegment(
            ts_start="2026-12-07T02:05:00+03:00",
            ts_end="2026-12-07T02:05:02+03:00",
            participant_id="p-anna",
            participant_name="Анна",
            text="решили оставить хвост",
            engine="mock",
            model="mock",
        )
    )
    copied = tmp_path / "import" / "планёрка"
    shutil.copytree(store.path, copied)
    imported = MeetingStore(tmp_path / "import", "планёрка")
    assert imported.path == copied
    lines = imported.read_transcript_lines()
    assert any("хвост" in ln for ln in lines)
    # Old on-disk roster: whitespace name, as sessions written before this fix.
    stale = [
        {"id": "p-old", "name": "   ", "joined_at": "2026-12-07T02:00:00+03:00"},
        {"id": "p-bidi", "name": "\u202e", "joined_at": "2026-12-07T02:00:00+03:00"},
        *imported.read_participants_raw(),
    ]
    proto = build_extractive_protocol(transcript_lines=lines, participants=stale)
    md = render_protocol_md(proto)
    labels = _participant_labels(md)
    assert labels
    assert all(labels)
    assert "\u202e" not in md
    assert any("хвост" in d.text for d in proto.decisions)


def test_one_huge_transcript_line_does_not_stall_protocol() -> None:
    line = "[02:01] Анна: " + ("слово " * 2000) + "конец"
    box: dict[str, float] = {}

    def _run() -> None:
        started = time.perf_counter()
        build_extractive_protocol(
            transcript_lines=[line],
            participants=[{"id": "a", "name": "Анна"}],
        )
        box["seconds"] = time.perf_counter() - started

    worker = threading.Thread(target=_run, daemon=True)
    worker.start()
    worker.join(2.0)
    assert not worker.is_alive()
    assert box["seconds"] < 2.0


def test_thousands_of_short_lines_keep_the_tail_decision() -> None:
    lines = [f"[02:00] Анна: реплика {i} без фиксации" for i in range(3000)]
    lines.append("[03:00] Анна: решили оставить хвост")
    started = time.perf_counter()
    proto = build_extractive_protocol(
        transcript_lines=lines,
        participants=[{"id": "a", "name": "Анна"}],
    )
    assert time.perf_counter() - started < 2.0
    assert any("хвост" in d.text for d in proto.decisions)
