"""Meeting retention / purge (M5)."""

from __future__ import annotations

import json
import time
from pathlib import Path

from jazz_scribe.cli import main
from jazz_scribe.retention import list_meetings, purge_meetings


def _touch_meeting(root: Path, meeting_id: str, *, age_days: float) -> Path:
    path = root / meeting_id
    path.mkdir(parents=True)
    (path / "run_meta.json").write_text(
        json.dumps({"meeting_id": meeting_id}), encoding="utf-8"
    )
    (path / "transcript.md").write_text("x\n", encoding="utf-8")
    (path / "chat.jsonl").write_text(
        json.dumps({"message_id": "m1", "text": "hi"}) + "\n", encoding="utf-8"
    )
    (path / "chat.md").write_text("# Чат\n", encoding="utf-8")
    # Set mtime into the past
    past = time.time() - age_days * 86400
    for p in path.rglob("*"):
        if p.is_file():
            import os

            os.utime(p, (past, past))
    import os

    os.utime(path, (past, past))
    return path


def test_list_and_purge_by_age(tmp_path: Path) -> None:
    root = tmp_path / "meetings"
    keep = _touch_meeting(root, "keep-me", age_days=1)
    old = _touch_meeting(root, "old-me", age_days=40)
    (root / "LATEST").write_text("old-me\n", encoding="utf-8")
    listed = list_meetings(root)
    assert {m.meeting_id for m in listed} == {"keep-me", "old-me"}
    assert all(m.meeting_id != "LATEST" for m in listed)

    removed = purge_meetings(root, older_than_days=30, dry_run=False)
    assert removed == ["old-me"]
    assert keep.exists()
    assert not old.exists()
    assert (root / "LATEST").is_file()  # pointer file itself is not a meeting dir


def test_purge_specific_id(tmp_path: Path) -> None:
    root = tmp_path / "meetings"
    _touch_meeting(root, "a", age_days=0)
    _touch_meeting(root, "b", age_days=0)
    removed = purge_meetings(root, meeting_ids=["a"], dry_run=False)
    assert removed == ["a"]
    assert not (root / "a").exists()
    assert (root / "b").exists()


def test_purge_cli(tmp_path: Path) -> None:
    root = tmp_path / "meetings"
    _touch_meeting(root, "stale", age_days=90)
    assert (
        main(
            [
                "meetings",
                "purge",
                "--meetings-root",
                str(root),
                "--older-than-days",
                "30",
                "--yes",
            ]
        )
        == 0
    )
    assert not (root / "stale").exists()
