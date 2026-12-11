"""Did-you-mean helpers for CLI subcommands."""

from __future__ import annotations

import difflib

# Top-level subcommands (keep in sync with cli._main_impl parsers).
TOP_LEVEL_COMMANDS: tuple[str, ...] = (
    "self-check",
    "doctor",
    "preflight",
    "completion",
    "fetch-models",
    "simulate",
    "replay",
    "protocol",
    "serve-ingest",
    "load-sim",
    "stress-sim",
    "long-meeting-sim",
    "contention-sim",
    "resilience-load",
    "chaos-soak",
    "meetings",
    "selftest",
    "evals",
    "selftest-dual-join",
    "glossary",
    "llm",
    "live",
)


# Operator synonyms → real subcommand (suggestion only; no alias execution).
OPERATOR_ALIASES: dict[str, str] = {
    "join": "live",
    "update": "fetch-models",  # portable zip update: scripts/update-jazz-scribe.cmd
}


def suggest_commands(
    typed: str,
    *,
    choices: tuple[str, ...] | list[str] = TOP_LEVEL_COMMANDS,
    n: int = 3,
    cutoff: float = 0.45,
) -> list[str]:
    """Return close matches for a mistyped command (empty if none)."""
    raw = (typed or "").strip()
    if not raw:
        return []
    alias = OPERATOR_ALIASES.get(raw.lower())
    matches = difflib.get_close_matches(raw, list(choices), n=n, cutoff=cutoff)
    if alias and alias not in matches:
        matches = [alias, *[m for m in matches if m != alias]][:n]
    return matches
