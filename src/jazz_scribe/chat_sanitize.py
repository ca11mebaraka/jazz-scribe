"""Sanitize chat / participant strings against control-char and injection abuse."""

from __future__ import annotations

import re
import unicodedata

# Strip C0/C1 controls except TAB/LF/CR (then collapse whitespace for names).
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
# Common prompt/HTML/script injection markers — neutralize, do not execute.
_INJECTION = re.compile(
    r"(?is)(<\s*script|</\s*script|javascript:|data:text/html|"
    r"\{\{|`{3}|\$\(|\$\{|<!--)"
)

DEFAULT_NAME_MAX = 120
DEFAULT_TEXT_MAX = 4_000


def scrub_controls(value: str) -> str:
    return _CONTROL.sub("", value or "")


def sanitize_display_name(
    name: str | None,
    *,
    max_len: int = DEFAULT_NAME_MAX,
    fallback: str = "Участник",
) -> str:
    """Safe participant display name for ACL, chat.md, and transcript lines."""
    raw = scrub_controls(str(name or ""))
    raw = unicodedata.normalize("NFKC", raw)
    raw = _INJECTION.sub(" ", raw)
    raw = re.sub(r"\s+", " ", raw).strip(" \t\r\n.-_")
    if not raw:
        return fallback
    return raw[: max(1, int(max_len))]


def sanitize_chat_text(
    text: str | None,
    *,
    max_len: int = DEFAULT_TEXT_MAX,
) -> str:
    """Persistable chat body: drop controls, neutralize injection markers, cap length."""
    raw = scrub_controls(str(text or ""))
    raw = unicodedata.normalize("NFKC", raw)
    # Keep readable text; replace injection starters with a visible marker.
    raw = _INJECTION.sub("‹filtered›", raw)
    if len(raw) > max_len:
        raw = raw[:max_len] + "…"
    return raw
