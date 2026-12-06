"""A new live folder is not announced as a resumed meeting."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.live import meeting_folder_has_history, resume_notice
from jazz_scribe.meeting_store import MeetingStore


def test_fresh_store_on_cyrillic_path_is_not_a_resume(tmp_path: Path) -> None:
    root = tmp_path / "Документы Jazz"
    store = MeetingStore(root, "новая встреча")
    # MeetingStore creates an empty transcript.md. Existence alone is not history.
    assert store.transcript_md_path.is_file()
    assert store.transcript_md_path.read_text(encoding="utf-8").strip() == ""
    assert meeting_folder_has_history(store.path) is False
    assert resume_notice("новая встреча", root) is None


def test_prior_transcript_or_roster_is_a_resume(tmp_path: Path) -> None:
    root = tmp_path / "Документы Jazz"
    store = MeetingStore(root, "встреча утро")
    store.transcript_md_path.write_text("Анна: уже было\n", encoding="utf-8")
    notice = resume_notice(store.meeting_id, root)
    assert notice is not None
    assert "Продолжение той же папки" in notice
    assert store.meeting_id in notice
    assert "ОШИБКА" not in notice

    spoken = tmp_path / "только roster"
    spoken.mkdir()
    (spoken / "transcript.md").write_text(" \n", encoding="utf-8")
    (spoken / "participants.json").write_text(
        json.dumps([{"id": "анна", "name": "Анна"}], ensure_ascii=False),
        encoding="utf-8",
    )
    assert meeting_folder_has_history(spoken) is True

    broken = tmp_path / "битый meta"
    broken.mkdir()
    (broken / "participants.json").write_text("{", encoding="utf-8")
    assert meeting_folder_has_history(broken) is True

    shell = tmp_path / "пустая"
    shell.mkdir()
    (shell / "transcript.md").write_text("", encoding="utf-8")
    (shell / "participants.json").write_text("[]\n", encoding="utf-8")
    (shell / "events.jsonl").write_bytes(b"")
    assert meeting_folder_has_history(shell) is False
    assert meeting_folder_has_history(tmp_path / "нет папки") is False
