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
    "live",
)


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
    return difflib.get_close_matches(raw, list(choices), n=n, cutoff=cutoff)
