"""M4 self-check and portable layout helpers."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.cli import main
from jazz_scribe.self_check import run_self_check


def test_self_check_passes_in_dev_tree(tmp_path: Path) -> None:
    home = tmp_path / "app"
    home.mkdir()
    (home / "bridge").mkdir()
    (home / "bridge" / "package.json").write_text("{}", encoding="utf-8")
    models = home / "models"
    models.mkdir()
    (models / "manifest.json").write_text(
        json.dumps({"version": 1, "profiles": {"smoke": []}}),
        encoding="utf-8",
    )
    result = run_self_check(app_home=home)
    assert result.ok, result.failures
    assert any("python" in c.lower() for c in result.checks)


def test_self_check_cli_exit_zero(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "bridge").mkdir()
    (tmp_path / "bridge" / "package.json").write_text("{}", encoding="utf-8")
    assert main(["self-check", "--app-home", str(tmp_path)]) == 0


def test_self_check_flag_alias(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "bridge").mkdir()
    (tmp_path / "bridge" / "package.json").write_text("{}", encoding="utf-8")
    assert main(["--self-check", "--app-home", str(tmp_path)]) == 0
