"""Application logging: levels, format, rotation, no secret/PII values.

Long meetings write bridge/app logs under ``logs/`` with size-based rotation
(see ``disk_util.rotate_log_file``). This module configures the root/jazz-scribe
logger; never attach secret env values to log records.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from pathlib import Path

from jazz_scribe.disk_util import rotate_log_file
from jazz_scribe.settings import log_level

# Patterns that look like secrets / tokens in free-form messages (defense in depth).
_REDACT = re.compile(
    r"(?i)(api[_-]?key|token|password|secret|authorization)\s*[=:]\s*\S+"
)

_CONFIGURED = False


class RedactingFormatter(logging.Formatter):
    """Strip obvious key=value secret fragments from the rendered message."""

    def format(self, record: logging.LogRecord) -> str:
        text = super().format(record)
        return _REDACT.sub(r"\1=***", text)


def configure_logging(
    *,
    level: str | None = None,
    log_dir: Path | None = None,
    log_name: str = "jazz-scribe.log",
    environ: Mapping[str, str] | None = None,
    force: bool = False,
) -> logging.Logger:
    """Idempotent setup for ``jazz_scribe`` logger (+ optional file with rotation)."""
    global _CONFIGURED
    logger = logging.getLogger("jazz_scribe")
    if _CONFIGURED and not force:
        return logger

    resolved = log_level(cli=level, environ=environ)
    lvl = getattr(logging, str(resolved.value).upper(), logging.INFO)

    logger.handlers.clear()
    logger.setLevel(lvl)
    logger.propagate = False

    fmt = RedactingFormatter(
        fmt="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    stream = logging.StreamHandler()
    stream.setFormatter(fmt)
    stream.setLevel(lvl)
    logger.addHandler(stream)

    if log_dir is not None:
        log_dir.mkdir(parents=True, exist_ok=True)
        path = log_dir / log_name
        # Rotate before attach if oversized from a previous long meeting.
        rotate_log_file(path)
        fh = logging.FileHandler(path, encoding="utf-8")
        fh.setFormatter(fmt)
        fh.setLevel(lvl)
        logger.addHandler(fh)

    _CONFIGURED = True
    logger.debug(
        "logging configured level=%s source=%s file=%s",
        resolved.value,
        resolved.source,
        str(log_dir / log_name) if log_dir else "(stderr only)",
    )
    return logger


def get_logger(name: str | None = None) -> logging.Logger:
    """Child logger under ``jazz_scribe`` (configure_logging first for handlers)."""
    base = "jazz_scribe" if not name else f"jazz_scribe.{name}"
    return logging.getLogger(base)
