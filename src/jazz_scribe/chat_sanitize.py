"""Sanitize chat / participant strings against control-char and injection abuse."""

from __future__ import annotations

import re
import unicodedata

# Strip C0/C1 controls except TAB/LF/CR (then collapse whitespace for names).
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
# Bidi overrides spoof a name that looks like the operator's (RLO/LRO/isolates).
_BIDI = re.compile("[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]")
# Common prompt/HTML/script injection markers — neutralize, do not execute.
_INJECTION = re.compile(
    r"(?is)(<\s*script|</\s*script|javascript:|data:text/html|"
    r"\{\{|`{3}|\$\(|\$\{|<!--)"
)

DEFAULT_NAME_MAX = 120
DEFAULT_TEXT_MAX = 4_000


def scrub_controls(value: str) -> str:
    return _BIDI.sub("", _CONTROL.sub("", value or ""))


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
    # A cut can leave a trailing space/dot that the next pass would strip.
    raw = raw[: max(1, int(max_len))].strip(" \t\r\n.-_")
    return raw or fallback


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
    cap = max(0, int(max_len))
    if cap and len(raw) > cap:
        # Keep the ellipsis inside the cap so a second sanitize does not shorten again.
        raw = raw[: cap - 1] + "…"
    elif not cap:
        raw = ""
    return raw
