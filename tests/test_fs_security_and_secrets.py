"""fs_security chmod best-effort + secrets helper edge branches."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from jazz_scribe.fs_security import restrict_dir, restrict_file
from jazz_scribe.secrets import SecretMissingError, load_jazz_sdk_key, typesafe_api_key_status


def test_restrict_tolerates_chmod_oserror(tmp_path: Path) -> None:
    d = tmp_path / "d"
    d.mkdir()
    f = d / "f.txt"
    f.write_text("x", encoding="utf-8")
    with patch.object(Path, "chmod", side_effect=OSError("denied")):
        restrict_dir(d)
        restrict_file(f)


def test_restrict_noop_on_windows_name(tmp_path: Path) -> None:
    f = tmp_path / "f.txt"
    f.write_text("x", encoding="utf-8")
    with patch("jazz_scribe.fs_security.os.name", "nt"):
        restrict_file(f)


def test_typesafe_key_status(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    assert typesafe_api_key_status() == (False, 0)
    monkeypatch.setenv("TYPESAFE_API_KEY", "abc")
    assert typesafe_api_key_status() == (True, 3)


def test_load_sdk_key_file_missing_or_empty(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("JAZZ_SDK_KEY", raising=False)
    monkeypatch.setenv("JAZZ_SDK_KEY_FILE", str(tmp_path / "nope"))
    with pytest.raises(SecretMissingError, match="missing"):
        load_jazz_sdk_key()
    empty = tmp_path / "empty"
    empty.write_text("\n", encoding="utf-8")
    monkeypatch.setenv("JAZZ_SDK_KEY_FILE", str(empty))
    with pytest.raises(SecretMissingError, match="empty"):
        load_jazz_sdk_key()
