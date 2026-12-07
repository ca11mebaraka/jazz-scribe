"""Round 13: runbook phrases and the update script match what the operator sees."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from jazz_scribe.asr.config import AsrConfig
from jazz_scribe.cli import main
from jazz_scribe.ingest_server import serve_ingest
from jazz_scribe.live import run_live
from jazz_scribe.session_id import read_latest_pointer, write_latest_pointer

REPO = Path(__file__).resolve().parents[1]
_SECRET_KEYS = (
    "JAZZ_SDK_KEY",
    "JAZZ_SDK_KEY_FILE",
    "TYPESAFE_API_KEY",
    "HF_TOKEN",
    "HF_API_KEY",
    "JAZZ_LLM_API_KEY",
    "JAZZ_ROOM_PASSWORD",
    "JAZZ_ROOM_PSW",
    "JAZZ_ROOM_URL",
    "JAZZ_ROOM_ID",
)


def _asr_worker_ids() -> set[int]:
    return {
        id(t)
        for t in threading.enumerate()
        if t.is_alive() and t.name.startswith("asr-worker")
    }


def _assert_no_new_asr_workers(before: set[int]) -> None:
    """A failed bind must join the worker it started.

    Windows can still report the joined daemon for a short unwind window.
    Workers left by an earlier test are not this call's leak.
    """
    deadline = time.monotonic() + 2.0
    extra = _asr_worker_ids() - before
    while extra and time.monotonic() < deadline:
        time.sleep(0.05)
        extra = _asr_worker_ids() - before
    assert extra == set()


def _quiet_env(monkeypatch: pytest.MonkeyPatch, tmp: Path) -> None:
    for key in _SECRET_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("JAZZ_SKIP_PREFLIGHT", "1")
    monkeypatch.chdir(tmp)


def test_live_busy_port_is_a_russian_operator_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second live on the same port must not dump a traceback."""
    _quiet_env(monkeypatch, tmp_path)
    before_workers = _asr_worker_ids()
    held, _thread = serve_ingest(lambda _line: None, host="127.0.0.1", port=0)
    port = int(held.server_address[1])
    try:
        code = run_live(
            asr_config=AsrConfig(engine="mock", polish=False),
            app_home=tmp_path,
            mock=True,
            port=port,
        )
    finally:
        held.shutdown()
        held.server_close()
    err = capsys.readouterr().err
    assert code == 2
    assert "ОШИБКА [port_in_use]" in err
    assert "address already in use" in err
    assert "--port 8766" in err
    assert "Traceback" not in err
    _assert_no_new_asr_workers(before_workers)


def test_busy_port_restores_the_previous_latest_pointer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed bind must not point LATEST at an empty attempt."""
    _quiet_env(monkeypatch, tmp_path)
    root = tmp_path / "meetings"
    root.mkdir()
    write_latest_pointer(root, "прошлая")
    (root / "прошлая").mkdir()
    before_workers = _asr_worker_ids()
    held, _thread = serve_ingest(lambda _line: None, host="127.0.0.1", port=0)
    port = int(held.server_address[1])
    try:
        code = run_live(
            asr_config=AsrConfig(engine="mock", polish=False),
            app_home=tmp_path,
            mock=True,
            port=port,
            meeting_id="новая-попытка",
        )
    finally:
        held.shutdown()
        held.server_close()
    assert code == 2
    assert read_latest_pointer(root) == "прошлая"
    assert "ОШИБКА [port_in_use]" in capsys.readouterr().err
    _assert_no_new_asr_workers(before_workers)


def test_serve_ingest_busy_port_is_a_russian_operator_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _quiet_env(monkeypatch, tmp_path)
    before_workers = _asr_worker_ids()
    held, _thread = serve_ingest(lambda _line: None, host="127.0.0.1", port=0)
    port = int(held.server_address[1])
    try:
        code = main(
            [
                "serve-ingest",
                "--asr",
                "mock",
                "--meetings-root",
                str(tmp_path / "meetings"),
                "--port",
                str(port),
            ]
        )
    finally:
        held.shutdown()
        held.server_close()
    err = capsys.readouterr().err
    assert code == 2
    assert "ОШИБКА [port_in_use]" in err
    assert "cli_unexpected" not in err
    _assert_no_new_asr_workers(before_workers)


def test_runbook_quotes_the_phrases_the_operator_actually_sees() -> None:
    runbook = (REPO / "docs" / "live-operator-runbook-ru.md").read_text(encoding="utf-8")
    live = (REPO / "src" / "jazz_scribe" / "live.py").read_text(encoding="utf-8")
    assert "значения скрыты" in live
    assert "значения скрыты" in runbook
    assert "values hidden" not in runbook
    assert "ОШИБКА [port_in_use]" in runbook
    assert "--port 8766" in runbook
    # Missing tag is not a dropped network connection.
    assert "Это не обрыв сети" in runbook
    updater = (REPO / "scripts" / "update-jazz-scribe.ps1").read_text(encoding="utf-8")
    assert "function Convert-GitHubReleaseError" in updater
    assert "Это не обрыв сети" in updater
    assert "function Format-ReleaseLookupError" in updater


def test_launcher_help_names_doctor_and_preflight() -> None:
    text = (REPO / "jazz-scribe.cmd").read_text(encoding="utf-8")
    assert "doctor" in text
    assert "preflight" in text


def test_missing_release_is_not_labeled_as_a_network_outage() -> None:
    """0.1.23 is not published. The operator must not be told the network died."""
    text = (REPO / "scripts" / "update-jazz-scribe.ps1").read_text(encoding="utf-8")
    lookup = text.split("function Format-ReleaseLookupError", 1)
    assert len(lookup) == 2
    body = lookup[1].split("function ", 1)[0]
    assert "Сеть/GitHub" not in body
    assert "не обрыв сети" in body
