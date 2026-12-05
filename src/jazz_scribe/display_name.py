"""Bot display-name helpers: recording-mode prefix without breaking identity matching."""

from __future__ import annotations

import os
import re
from typing import Literal

RecordingVisualState = Literal["recording", "paused", "leaving", "left"]

DEFAULT_BASE_NAME = "Протоколист (запись)"
ENV_MODE_IN_NAME = "JAZZ_SCRIBE_MODE_IN_NAME"

# Visible mode markers (Jazz roster / tile). Pause uses emoji; ‖ is fallback note in docs.
PREFIX_RECORDING = "🔴"
PREFIX_PAUSED = "⏸"
PREFIX_LEFT = "⏹"

_PREFIX_CHARS = frozenset({PREFIX_RECORDING, PREFIX_PAUSED, PREFIX_LEFT, "‖", "⏸️", "⏺️"})

# Leading mode marker + optional spaces (also strip common variation selectors).
_LEADING_MODE_RE = re.compile(
    r"^(?:[\U0001F534\u23F8\u23F9\u2016\u23FA]\uFE0F?\s*)+",
)


def mode_in_name_enabled(environ: dict[str, str] | None = None) -> bool:
    """Default ON; disable with ``0`` / ``false`` / ``off`` / ``no``."""
    env = environ if environ is not None else os.environ
    raw = str(env.get(ENV_MODE_IN_NAME, "1")).strip().casefold()
    if raw in {"0", "false", "off", "no", "disable", "disabled"}:
        return False
    return True


def strip_mode_prefix(name: str | None) -> str:
    """Remove leading mode markers so ACL / bot-self matching use the base name."""
    if not name:
        return ""
    text = name.strip()
    text = _LEADING_MODE_RE.sub("", text).strip()
    # Also drop if first token is a known prefix glyph.
    parts = text.split(None, 1)
    if parts and parts[0] in _PREFIX_CHARS:
        text = parts[1] if len(parts) > 1 else ""
    return re.sub(r"\s+", " ", text).strip()


def canonical_bot_base_name(name: str | None) -> str:
    """Strip mode prefix and map (пауза)/(выход) back to (запись) for identity."""
    base = strip_mode_prefix(name)
    if not base:
        return ""
    return re.sub(
        r"\((?:пауза|выход)\)\s*$",
        "(запись)",
        base,
        flags=re.IGNORECASE,
    )


def prefix_for_state(state: str) -> str:
    key = (state or "recording").strip().casefold()
    if key in {"paused", "leaving"}:
        return PREFIX_PAUSED
    if key == "left":
        return PREFIX_LEFT
    return PREFIX_RECORDING


def _label_for_state(base: str, state: str) -> str:
    """Prefer customer examples: …(запись) / …(пауза); keep custom bases otherwise."""
    key = (state or "recording").strip().casefold()
    if key in {"paused", "leaving"}:
        replaced = re.sub(r"\(запись\)\s*$", "(пауза)", base, flags=re.IGNORECASE)
        return replaced if replaced != base else base
    if key == "left":
        replaced = re.sub(r"\(запись\)\s*$", "(выход)", base, flags=re.IGNORECASE)
        return replaced if replaced != base else base
    # recording: ensure default ends with (запись) when it was swapped earlier
    replaced = re.sub(r"\((?:пауза|выход)\)\s*$", "(запись)", base, flags=re.IGNORECASE)
    return replaced


def format_mode_display_name(
    base_name: str,
    state: str = "recording",
    *,
    enabled: bool = True,
) -> str:
    """Return roster display name; when disabled, returns stripped base."""
    base = strip_mode_prefix(base_name) or DEFAULT_BASE_NAME
    if not enabled:
        return base
    label = _label_for_state(base, state)
    return f"{prefix_for_state(state)} {label}"


def prefix_chat_text(
    text: str,
    state: str = "recording",
    *,
    enabled: bool = True,
) -> str:
    """Prefix bot chat body with mode marker (fallback when Jazz freezes sender name)."""
    body = (text or "").strip()
    if not body or not enabled:
        return body
    marker = prefix_for_state(state)
    if body.startswith(marker):
        return body
    # Already prefixed with another mode glyph — replace leading markers.
    rest = strip_mode_prefix(body)
    return f"{marker} {rest}" if rest else marker
