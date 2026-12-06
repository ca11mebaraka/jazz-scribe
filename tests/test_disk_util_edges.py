"""Edge paths for disk free-space + log rotation (OSError / invalid args)."""

from __future__ import annotations

from pathlib import Path

import pytest

from jazz_scribe.disk_util import DiskStatus, rotate_log_file


def test_disk_status_free_gb() -> None:
    status = DiskStatus(
        path=Path("."),
        free_bytes=2 * 1024**3,
        total_bytes=10 * 1024**3,
    )
    assert status.free_gb == 2.0


def test_rotate_rejects_invalid_params(tmp_path: Path) -> None:
    log = tmp_path / "bridge.log"
    log.write_bytes(b"x" * 200)
    assert rotate_log_file(log, max_bytes=0, backups=3) is False
    assert rotate_log_file(log, max_bytes=100, backups=0) is False
    assert log.is_file()


def test_rotate_survives_stat_oserror(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    log = tmp_path / "bridge.log"
    log.write_bytes(b"x" * 200)

    def boom_stat(self: Path, *args, **kwargs) -> object:  # noqa: ARG001, ANN002, ANN003
        # Accept follow_symlinks=… (py3.13 pathlib) so pytest teardown is not poisoned.
        raise OSError("stat failed")

    monkeypatch.setattr(Path, "stat", boom_stat)
    assert rotate_log_file(log, max_bytes=10, backups=2) is False


def test_rotate_survives_replace_oserror(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    log = tmp_path / "bridge.log"
    log.write_bytes(b"x" * 200)

    def boom_replace(self: Path, target: Path) -> Path:  # noqa: ARG001
        raise OSError("replace failed")

    monkeypatch.setattr(Path, "replace", boom_replace)
    assert rotate_log_file(log, max_bytes=10, backups=2) is False
