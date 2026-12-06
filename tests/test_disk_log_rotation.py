"""Disk free-space probe and bridge log rotation."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.disk_util import (
    disk_status,
    ensure_disk_space,
    open_rotating_log,
    rotate_log_file,
)
from jazz_scribe.errors_ru import disk_low


def test_disk_status_reports_free_bytes(tmp_path: Path) -> None:
    status = disk_status(tmp_path)
    assert status.free_bytes > 0
    assert status.total_bytes >= status.free_bytes
    assert status.free_mb > 0


def test_ensure_disk_space_ok_when_threshold_tiny(tmp_path: Path) -> None:
    assert ensure_disk_space(tmp_path, min_free_mb=0.001) is None


def test_ensure_disk_space_warns_when_threshold_huge(tmp_path: Path) -> None:
    low = ensure_disk_space(tmp_path, min_free_mb=10**12)
    assert low is not None
    err = disk_low(free_mb=low.free_mb, path=str(tmp_path))
    assert "МБ" in err.message
    assert "meetings purge" in err.hint


def test_rotate_log_file_shifts_backups(tmp_path: Path) -> None:
    log = tmp_path / "bridge-test.log"
    log.write_bytes(b"x" * 200)
    assert rotate_log_file(log, max_bytes=100, backups=2) is True
    assert not log.exists()
    assert (tmp_path / "bridge-test.log.1").is_file()
    # Second rotation moves .1 → .2
    log.write_bytes(b"y" * 200)
    assert rotate_log_file(log, max_bytes=100, backups=2) is True
    assert (tmp_path / "bridge-test.log.1").read_bytes().startswith(b"y")
    assert (tmp_path / "bridge-test.log.2").read_bytes().startswith(b"x")


def test_open_rotating_log_creates_fresh_file(tmp_path: Path) -> None:
    log = tmp_path / "nested" / "bridge.log"
    log.parent.mkdir(parents=True)
    log.write_bytes(b"z" * 50)
    with open_rotating_log(log, max_bytes=10, backups=1) as fh:
        fh.write("new\n")
    assert log.read_text(encoding="utf-8") == "new\n"
    assert (tmp_path / "nested" / "bridge.log.1").is_file()


def test_open_rotating_log_preserves_under_threshold(tmp_path: Path) -> None:
    """Live restart must not wipe a small existing bridge log (forensics)."""
    log = tmp_path / "bridge-meet.log"
    log.write_text("PRIOR CRASH LOG\n" + ("x" * 100), encoding="utf-8")
    with open_rotating_log(log, max_bytes=5 * 1024 * 1024, backups=3) as fh:
        fh.write("new\n")
    text = log.read_text(encoding="utf-8")
    assert "PRIOR CRASH LOG" in text
    assert text.endswith("new\n")
    assert not (tmp_path / "bridge-meet.log.1").exists()
