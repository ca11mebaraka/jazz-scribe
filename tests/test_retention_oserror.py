"""Retention helpers tolerate unreadable files and empty roots."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch

from jazz_scribe.retention import _age_days, _dir_size, list_meetings, purge_meetings


def test_dir_size_skips_oserror(tmp_path: Path) -> None:
    root = tmp_path / "m"
    root.mkdir()
    (root / "a.txt").write_text("hi", encoding="utf-8")

    real_stat = Path.stat

    def flaky_stat(self, *args, **kwargs):  # noqa: ANN001
        if self.name == "a.txt":
            raise OSError("simulated")
        return real_stat(self, *args, **kwargs)

    with patch.object(Path, "stat", flaky_stat):
        assert _dir_size(root) == 0


def test_age_days_oserror_returns_zero(tmp_path: Path) -> None:
    p = tmp_path / "x"
    p.mkdir()
    with patch.object(Path, "stat", side_effect=OSError("nope")):
        assert _age_days(p) == 0.0


def test_list_skips_files_and_latest(tmp_path: Path) -> None:
    (tmp_path / "LATEST").write_text("x\n", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")
    (tmp_path / "keep").mkdir()
    listed = list_meetings(tmp_path)
    assert [m.meeting_id for m in listed] == ["keep"]


def test_purge_id_and_age_intersection(tmp_path: Path) -> None:
    old = tmp_path / "old"
    old.mkdir()
    past = 40 * 86400
    os.utime(old, (os.path.getmtime(tmp_path) - past, os.path.getmtime(tmp_path) - past))
    (tmp_path / "young").mkdir()
    removed = purge_meetings(
        tmp_path,
        older_than_days=30,
        meeting_ids=["old", "young"],
        dry_run=True,
    )
    assert removed == ["old"]
