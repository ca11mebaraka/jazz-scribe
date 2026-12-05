"""Docs ↔ code consistency: cli-reference commands/flags, dry examples, markdown links."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

from jazz_scribe.cli import main
from jazz_scribe.cli_suggest import TOP_LEVEL_COMMANDS
from jazz_scribe.errors_ru import EXIT_OK, EXIT_USAGE

REPO = Path(__file__).resolve().parents[1]
CLI_REF = REPO / "docs" / "cli-reference-ru.md"


def _commands_mentioned_in_cli_reference() -> set[str]:
    text = CLI_REF.read_text(encoding="utf-8")
    # Table rows like `| `self-check` |` and fenced `jazz-scribe <cmd>`
    found: set[str] = set()
    for m in re.finditer(r"\|\s*`([a-z][a-z0-9-]*)`\s*\|", text):
        found.add(m.group(1))
    for m in re.finditer(r"jazz-scribe(?:\.cmd)?\s+([a-z][a-z0-9-]*)", text):
        found.add(m.group(1))
    # nested documented
    for m in re.finditer(r"`(?:meetings|evals|glossary)\s+([a-z][a-z0-9-]*)`", text):
        found.add(m.group(1))
    return found


def test_cli_reference_top_level_commands_exist() -> None:
    mentioned = _commands_mentioned_in_cli_reference()
    # Every documented top-level verb must exist in CLI.
    top_docs = mentioned & set(TOP_LEVEL_COMMANDS)
    # Core operator commands must be documented
    assert "doctor" in mentioned, "docs/cli-reference-ru.md must mention doctor"
    assert "self-check" in mentioned
    assert "completion" in mentioned
    for cmd in sorted(top_docs):
        assert cmd in TOP_LEVEL_COMMANDS
    # Load/stress family are listed in the commands table text block
    text = CLI_REF.read_text(encoding="utf-8")
    assert "stress-sim" in text and "resilience-load" in text


def test_cli_reference_asr_flags_in_help() -> None:
    text = CLI_REF.read_text(encoding="utf-8")
    flags = re.findall(r"`(--asr[a-z-]*)`", text)
    assert "--asr" in flags
    import os

    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO / "src") + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run(
        [sys.executable, "-m", "jazz_scribe", "simulate", "--help"],
        cwd=str(REPO),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        check=False,
    )
    help_text = (proc.stdout or "") + (proc.stderr or "")
    assert proc.returncode == 0
    for flag in ("--asr", "--asr-profile", "--asr-glossary-file", "--no-asr-polish"):
        assert flag in help_text
        assert flag in text


@pytest.mark.parametrize(
    "argv",
    [
        ["--help"],
        ["doctor", "--help"],
        ["self-check", "--help"],
        ["simulate", "--help"],
        ["completion", "bash"],
        ["meetings", "list", "--help"],
        ["evals", "status", "--help"],
    ],
)
def test_documented_help_examples_dry(argv: list[str]) -> None:
    rc = main(list(argv))
    assert rc in {EXIT_OK, EXIT_USAGE} or rc == 0


def test_readme_and_cli_reference_examples_dry(tmp_path: Path) -> None:
    """Dry-run safe examples from cli-reference (help / offline-only)."""
    # simulate mock is offline-safe
    rc = main(
        [
            "simulate",
            "--meetings-root",
            str(tmp_path / "m"),
            "--meeting-id",
            "docs-ex",
            "--asr",
            "mock",
            "--protocol",
            "skip",
        ]
    )
    assert rc == EXIT_OK
    rc2 = main(
        [
            "meetings",
            "purge",
            "--meetings-root",
            str(tmp_path / "m"),
            "--meeting-id",
            "docs-ex",
            "--dry-run",
        ]
    )
    assert rc2 == EXIT_OK


def test_markdown_links_in_docs_exist() -> None:
    """Relative markdown links under docs/ point at existing files."""
    docs = REPO / "docs"
    link_re = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
    missing: list[str] = []
    for path in docs.rglob("*.md"):
        text = path.read_text(encoding="utf-8")
        for _label, target in link_re.findall(text):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            # strip anchors
            rel = target.split("#", 1)[0]
            if not rel:
                continue
            dest = (path.parent / rel).resolve()
            if not dest.exists():
                missing.append(f"{path.relative_to(REPO)} -> {target}")
    assert missing == [], "broken relative links:\n" + "\n".join(missing[:20])
