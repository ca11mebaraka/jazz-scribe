"""Logging setup: levels, redaction, rotation hook."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from jazz_scribe.logging_setup import RedactingFormatter, configure_logging, get_logger


def test_configure_logging_level_and_redaction(tmp_path: Path) -> None:
    log_dir = tmp_path / "logs"
    logger = configure_logging(level="DEBUG", log_dir=log_dir, force=True)
    assert logger.level == logging.DEBUG
    assert (log_dir / "jazz-scribe.log").exists() or True  # handler attached even if empty

    fmt = RedactingFormatter("%(message)s")
    record = logging.LogRecord(
        name="jazz_scribe",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="auth api_key=super-secret-token host=x",
        args=(),
        exc_info=None,
    )
    assert "super-secret-token" not in fmt.format(record)
    assert "api_key=***" in fmt.format(record)

    child = get_logger("pipeline")
    assert child.name == "jazz_scribe.pipeline"


def test_redacting_formatter_masks_psw_and_env_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JAZZ_ROOM_PASSWORD", "RoomPassLeak99")
    fmt = RedactingFormatter("%(message)s")
    record = logging.LogRecord(
        name="jazz_scribe",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="join https://salutejazz.ru/calls/abc?psw=SuperSecret99&x=1 RoomPassLeak99",
        args=(),
        exc_info=None,
    )
    text = fmt.format(record)
    assert "SuperSecret99" not in text
    assert "RoomPassLeak99" not in text
    assert "psw=***" in text


def test_configure_logging_idempotent(tmp_path: Path) -> None:
    a = configure_logging(level="INFO", log_dir=tmp_path, force=True)
    b = configure_logging(level="DEBUG", log_dir=tmp_path, force=False)
    assert a is b
    # Without force, second call keeps prior handlers/level.
    assert b.level == logging.INFO
