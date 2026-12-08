"""Resolve SaluteJazz room invite URL for one process (live / selftest live).

Never writes ``.env``. Masks ``psw=`` in all operator-facing strings.
"""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Callable
from typing import TextIO

_PSW_QUERY = re.compile(r"(?i)([?&]psw=)([^&\s]*)")

# Operator-facing copy (RU): keep stable for tests / docs.
MSG_USING_CONFIG = "Используется адрес конференции из конфига."
MSG_APPLIED_PREFIX = "URL конференции для этого запуска:"
PROMPT_LABEL = "URL конференции"


def mask_room_url(url: str) -> str:
    """Replace invite ``psw=`` token with ``***`` (never print raw password)."""
    if not url:
        return ""
    return _PSW_QUERY.sub(r"\1***", str(url))


def should_ask_room_url(
    *,
    mock: bool = False,
    no_ask_url: bool = False,
    room_url_cli: str | None = None,
    stdin_isatty: bool | None = None,
) -> bool:
    """True only when an interactive prompt is allowed."""
    if mock or no_ask_url:
        return False
    if room_url_cli is not None and str(room_url_cli).strip():
        return False
    if stdin_isatty is None:
        try:
            stdin_isatty = sys.stdin.isatty()
        except Exception:  # noqa: BLE001 — defensive for closed/custom stdin
            stdin_isatty = False
    return bool(stdin_isatty)


def apply_room_url(url: str | None) -> str | None:
    """Set ``JAZZ_ROOM_URL`` for this process when ``url`` is non-empty."""
    cleaned = (url or "").strip()
    if not cleaned:
        return None
    os.environ["JAZZ_ROOM_URL"] = cleaned
    return cleaned


def _prompt_line(current: str) -> str:
    masked = mask_room_url(current)
    if masked:
        return f"{PROMPT_LABEL} [{masked}]: "
    return f"{PROMPT_LABEL}: "


def resolve_and_apply_room_url(
    *,
    cli_url: str | None = None,
    mock: bool = False,
    no_ask_url: bool = False,
    input_fn: Callable[[str], str] | None = None,
    print_fn: Callable[..., None] | None = None,
    stdin: TextIO | None = None,
) -> str | None:
    """Resolve room URL for this run and publish via ``os.environ``.

    Priority: non-empty ``cli_url`` → interactive override (if allowed) →
    existing ``JAZZ_ROOM_URL``. Never touches disk/``.env``.
    """
    out = print_fn or print
    current = (os.environ.get("JAZZ_ROOM_URL") or "").strip()

    cli = (cli_url or "").strip() if cli_url is not None else ""
    if cli:
        applied = apply_room_url(cli)
        out(f"{MSG_APPLIED_PREFIX} {mask_room_url(applied or cli)}", flush=True)
        return applied

    stream = stdin if stdin is not None else sys.stdin
    try:
        is_tty = stream.isatty()
    except Exception:  # noqa: BLE001
        is_tty = False

    if not should_ask_room_url(
        mock=mock,
        no_ask_url=no_ask_url,
        room_url_cli=None,
        stdin_isatty=is_tty,
    ):
        return apply_room_url(current) if current else None

    prompt = _prompt_line(current)
    reader = input_fn
    if reader is None:

        def reader(message: str) -> str:
            return input(message)

    try:
        typed = reader(prompt)
    except EOFError:
        out(MSG_USING_CONFIG, flush=True)
        return apply_room_url(current) if current else None
    except KeyboardInterrupt:
        out(MSG_USING_CONFIG, flush=True)
        return apply_room_url(current) if current else None

    typed_clean = (typed or "").strip()
    if not typed_clean:
        out(MSG_USING_CONFIG, flush=True)
        return apply_room_url(current) if current else None

    applied = apply_room_url(typed_clean)
    out(f"{MSG_APPLIED_PREFIX} {mask_room_url(applied or typed_clean)}", flush=True)
    return applied
