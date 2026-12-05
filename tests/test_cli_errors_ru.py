"""CLI error UX: Russian messages, hints, exit codes, --debug traceback."""

from __future__ import annotations

import pytest

from jazz_scribe.cli import main
from jazz_scribe.errors_ru import (
    EXIT_ERROR,
    EXIT_USAGE,
    RuError,
    emit_cli_error,
    purge_needs_yes,
)


def test_ru_error_format_has_hint() -> None:
    err = RuError(code="x", message="Сломалось", hint="Сделайте Y")
    text = err.format()
    assert "Сломалось" in text
    assert "→" in text
    assert "Сделайте Y" in text


def test_purge_error_russian_on_stderr(capsys: pytest.CaptureFixture[str]) -> None:
    rc = main(["meetings", "purge", "--meeting-id", "x"])
    assert rc == EXIT_USAGE
    err = capsys.readouterr().err
    assert "ОШИБКА" in err
    assert "purge_needs_yes" in err
    assert "→" in err


def test_debug_flag_shows_traceback_on_unexpected(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def boom(*_a, **_k):
        raise RuntimeError("boom-for-debug")

    monkeypatch.setattr("jazz_scribe.cli._main_impl", boom)
    rc = main(["--debug", "self-check"])
    assert rc == EXIT_ERROR
    err = capsys.readouterr().err
    assert "cli_unexpected" in err
    assert "Traceback" in err
    assert "boom-for-debug" in err


def test_without_debug_hides_traceback(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def boom(*_a, **_k):
        raise RuntimeError("secret-trace")

    monkeypatch.setattr("jazz_scribe.cli._main_impl", boom)
    rc = main(["self-check"])
    assert rc == EXIT_ERROR
    err = capsys.readouterr().err
    assert "cli_unexpected" in err
    assert "Traceback" not in err
    assert "--debug" in err


def test_emit_cli_error_writes_code(capsys: pytest.CaptureFixture[str]) -> None:
    emit_cli_error(purge_needs_yes())
    err = capsys.readouterr().err
    assert err.startswith("ОШИБКА [purge_needs_yes]:")
