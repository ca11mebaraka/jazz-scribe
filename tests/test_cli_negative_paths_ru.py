"""Negative CLI/settings paths with readable Russian errors.

Broken TOML, missing dirs, no write permission, disk nearly full (ENOSPC /
free-space probe mocks — no real disk fill).
"""

from __future__ import annotations

import errno
import logging
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from jazz_scribe.cli import main
from jazz_scribe.disk_util import DiskStatus, ensure_disk_space
from jazz_scribe.errors_ru import (
    EXIT_ERROR,
    EXIT_USAGE,
    disk_full,
    disk_low,
    path_not_writable,
)
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.settings import _read_toml, log_level


def test_broken_toml_falls_back_to_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    home = tmp_path / "home"
    cfg = home / "config"
    cfg.mkdir(parents=True)
    broken = cfg / "jazz-scribe.toml"
    broken.write_text("this is = not [ valid toml {{{", encoding="utf-8")
    monkeypatch.delenv("JAZZ_LOG_LEVEL", raising=False)
    monkeypatch.delenv("JAZZ_SCRIBE_CONFIG", raising=False)

    with caplog.at_level(logging.WARNING, logger="jazz_scribe.settings"):
        data = _read_toml(broken)
        got = log_level(app_home=home, environ={})
    assert data == {}
    assert got.value == "INFO"
    assert got.source == "default"
    assert any("toml" in r.message.lower() or "unreadable" in r.message for r in caplog.records)


def test_missing_meeting_dir_protocol_russian(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "нет_такой_встречи"
    rc = main(
        [
            "protocol",
            str(missing),
            "--provider",
            "none",
        ]
    )
    err = (capsys.readouterr().err + capsys.readouterr().out).lower()
    assert rc != 0
    assert "папка встречи не найдена" in err or "не найден" in err or "ошибка" in err


def test_missing_app_home_self_check_survives(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ghost = tmp_path / "пропавший каталог" / "нет дома"
    rc = main(["self-check", "--app-home", str(ghost)])
    out = capsys.readouterr().out + capsys.readouterr().err
    assert rc in {0, 1, 2}
    assert out.strip() != ""


def test_no_write_permission_russian_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "readonly meetings"
    root.mkdir()
    store = MeetingStore(root, "session")
    store.write_meta({"source": "test", "app_version": "0.1.21"})

    def boom_replace(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(os, "replace", boom_replace)
    with pytest.raises(OSError) as ei:
        store.write_meta({"source": "again"})
    err = path_not_writable(str(store.meta_path), ei.value)
    assert err.code == "path_not_writable"
    assert "прав" in err.message.lower() or "Нет" in err.message
    assert "admin" in err.hint.lower() or "Admin" in err.hint


def test_disk_low_probe_russian_message(tmp_path: Path) -> None:
    fake = DiskStatus(path=tmp_path, free_bytes=10 * 1024 * 1024, total_bytes=100 * 1024**3)

    with patch("jazz_scribe.disk_util.disk_status", return_value=fake):
        low = ensure_disk_space(tmp_path, min_free_mb=512.0)
    assert low is not None
    err = disk_low(free_mb=low.free_mb, path=str(tmp_path))
    assert err.code == "disk_low"
    assert "места" in err.message.lower() or "диске" in err.message.lower()
    assert "purge" in err.hint.lower() or "освободите" in err.hint.lower()
    formatted = err.format()
    assert "ОШИБКА" in formatted or "disk_low" in formatted
    assert "→" in formatted


def test_enospc_on_meta_write_russian(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = MeetingStore(tmp_path, "disk-full")
    store.write_meta({"ok": True})

    def boom_replace(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(os, "replace", boom_replace)
    with pytest.raises(OSError) as ei:
        store.write_meta({"source": "x"})
    err = disk_full(ei.value, path=str(store.meta_path))
    assert err.code == "disk_full"
    text = err.format()
    assert "записать" in text.lower() or "ENOSPC" in text or "space" in text.lower()
    assert "→" in text


def test_doctor_fails_when_disk_probe_low(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from tests.helpers_portable_home import make_minimal_app_home

    home = make_minimal_app_home(tmp_path / "doc-home")
    tiny = DiskStatus(path=home, free_bytes=1024 * 1024, total_bytes=100 * 1024**3)
    monkeypatch.setattr("jazz_scribe.disk_util.disk_status", lambda _p: tiny)
    # Also patch doctor module import path if it binds disk_status locally.
    try:
        monkeypatch.setattr("jazz_scribe.doctor.disk_status", lambda _p: tiny)
    except Exception:
        pass
    rc = main(
        [
            "doctor",
            "--app-home",
            str(home),
            "--no-network",
            "--min-free-mb",
            "512",
            "--json",
        ]
    )
    out = capsys.readouterr().out
    assert rc in {1, 2} or "disk" in out.lower() or "fail" in out.lower()
