"""Guard: the console_scripts entry point must not be repointed casually.

Why this exists
---------------
``pip`` bakes the entry-point string into ``runtime/python/Scripts/jazz-scribe.exe``.
Changing ``[project.scripts]`` therefore changes that file's *size* by a few bytes,
and ``runtime_fingerprint`` (path-size-v1) counts sizes. The result is a different
runtime fingerprint for an otherwise identical runtime.

That is not a cosmetic concern: the logic-update gate compares the fingerprint of
the *installed* tree — computed with the updater's ``runtime_fingerprint.ps1`` that
ships inside the **old** release — against the fingerprint in the **new** package
manifest. A change to the fingerprint rule set or to the entry-point launcher makes
those two disagree, and ``update-jazz-scribe.ps1`` then refuses every logic package
with exit 5 and demands a full ~374 MB download.

This actually happened while building 0.1.30: repointing the entry to a light
``cli_entry`` module produced

    size_changed: runtime/python/scripts/jazz-scribe.exe 108369 -> 108375

and the release gate O4 failed with "runtime lineage changed".

So: a light entry point is only acceptable together with a fingerprint-rule change
that excludes ``runtime/python/scripts`` — and such a rule change cannot be
delivered through the logic channel itself (bootstrap problem). Keep the entry
point pinned until a full-only release explicitly carries both changes.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PYPROJECT = REPO / "pyproject.toml"

# The entry point shipped in 0.1.29 and earlier. Fingerprints in published
# releases were computed with this launcher, so the byte size must stay stable
# for the logic channel to keep working across the upgrade.
PINNED_ENTRY_POINT = "jazz_scribe.cli:main"


def _entry_point() -> str:
    text = PYPROJECT.read_text(encoding="utf-8")
    section = text.split("[project.scripts]", 1)
    assert len(section) == 2, "pyproject.toml lost its [project.scripts] section"
    match = re.search(r'^\s*jazz-scribe\s*=\s*"([^"]+)"', section[1], re.MULTILINE)
    assert match, "pyproject.toml lost the jazz-scribe console script"
    return match.group(1)


def test_console_script_entry_point_is_pinned() -> None:
    assert _entry_point() == PINNED_ENTRY_POINT, (
        "Changing [project.scripts] rewrites runtime/python/Scripts/jazz-scribe.exe "
        "and shifts the path-size-v1 runtime fingerprint, which makes the updater "
        "reject every logic package (exit 5) and force a full download.\n"
        f"Expected {PINNED_ENTRY_POINT!r}, found {_entry_point()!r}.\n"
        "If a lighter entry is genuinely needed, ship it together with a "
        "fingerprint rule that excludes runtime/python/scripts — and release that "
        "change through the FULL channel only (the logic channel cannot bootstrap "
        "a new fingerprint rule)."
    )


def test_main_module_matches_entry_point() -> None:
    """`python -m jazz_scribe` must take the same path as the console script."""
    main_mod = (REPO / "src" / "jazz_scribe" / "__main__.py").read_text(encoding="utf-8")
    assert "from jazz_scribe.cli import main" in main_mod, (
        "__main__.py must import main from jazz_scribe.cli so `-m jazz_scribe` and "
        "the console script behave identically"
    )


def test_explain_is_handled_without_a_separate_entry_module() -> None:
    """--explain must live in cli.main, not in a second entry-point module."""
    cli = (REPO / "src" / "jazz_scribe" / "cli.py").read_text(encoding="utf-8")
    assert "extract_explain_flag" in cli, "cli.py must handle --explain itself"
    assert "render_explain" in cli, "cli.py must render explanations"
    assert not (REPO / "src" / "jazz_scribe" / "cli_entry.py").exists(), (
        "a separate cli_entry module implies a second entry point; --explain is "
        "already handled inside cli.main, so the module must not exist"
    )
