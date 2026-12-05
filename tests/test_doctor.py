"""jazz-scribe doctor: checks, --json, exit codes."""

from __future__ import annotations

import json
from pathlib import Path

from helpers_portable_home import make_minimal_app_home

from jazz_scribe.cli import main
from jazz_scribe.doctor import format_doctor_json, format_doctor_text, run_doctor
from jazz_scribe.errors_ru import EXIT_ERROR, EXIT_OK


def _minimal_home(tmp_path: Path) -> Path:
    return make_minimal_app_home(tmp_path / "app")


def test_run_doctor_reports_version_disk_ffmpeg_secrets(tmp_path: Path, monkeypatch) -> None:
    home = _minimal_home(tmp_path)
    monkeypatch.delenv("JAZZ_SDK_KEY", raising=False)
    monkeypatch.delenv("JAZZ_ROOM_URL", raising=False)
    report = run_doctor(app_home=home, network=False, min_free_mb=0.001)
    assert report.ok
    ids = {c.id for c in report.checks}
    assert "version" in ids
    assert "disk" in ids
    assert "ffmpeg" in ids
    assert "secrets" in ids
    assert "extra_whisper" in ids
    assert "extra_gigaam" in ids
    assert "microphone" in ids
    assert "models_disk" in ids
    assert "network" in ids
    # Secrets never include values
    blob = format_doctor_text(report) + format_doctor_json(report)
    assert "sk-" not in blob
    text = format_doctor_text(report)
    assert "PASS" in text
    assert "jazz-scribe doctor" in text


def test_doctor_json_cli(tmp_path: Path, capsys) -> None:
    home = _minimal_home(tmp_path)
    rc = main(
        [
            "doctor",
            "--app-home",
            str(home),
            "--json",
            "--no-network",
            "--min-free-mb",
            "0.001",
        ]
    )
    assert rc == EXIT_OK
    raw = capsys.readouterr().out
    data = json.loads(raw)
    assert data["ok"] is True
    assert data["version"]
    assert isinstance(data["checks"], list)
    assert all("status" in c and "id" in c for c in data["checks"])


def test_doctor_flag_alias(tmp_path: Path) -> None:
    home = _minimal_home(tmp_path)
    assert (
        main(["--doctor", "--app-home", str(home), "--no-network", "--min-free-mb", "0.001"])
        == EXIT_OK
    )


def test_doctor_fails_when_self_check_fails(tmp_path: Path) -> None:
    # Empty home missing bridge → self-check failure → doctor FAIL
    home = tmp_path / "empty"
    home.mkdir()
    report = run_doctor(app_home=home, network=False, min_free_mb=0.001)
    assert report.ok is False
    assert any(c.status == "fail" for c in report.checks)
    assert main(["doctor", "--app-home", str(home), "--no-network", "--json"]) == EXIT_ERROR


def test_doctor_secrets_set_without_values(tmp_path: Path, monkeypatch) -> None:
    home = _minimal_home(tmp_path)
    monkeypatch.setenv("JAZZ_SDK_KEY", "super-secret-value-do-not-leak")
    monkeypatch.setenv("JAZZ_ROOM_URL", "https://example.invalid/room?psw=sekrit")
    report = run_doctor(app_home=home, network=False, min_free_mb=0.001)
    blob = format_doctor_json(report) + format_doctor_text(report)
    assert "super-secret-value-do-not-leak" not in blob
    assert "sekrit" not in blob
    assert "JAZZ_SDK_KEY" in blob
