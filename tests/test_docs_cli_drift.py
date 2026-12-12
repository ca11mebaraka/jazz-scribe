"""Docs ↔ argparse drift: commands/flags in README/runbook/architecture exist in CLI help.

Also re-checks relative markdown links under docs/ (and root README).
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from jazz_scribe.cli_suggest import TOP_LEVEL_COMMANDS

REPO = Path(__file__).resolve().parents[1]

# Docs surfaces the operator is expected to trust for CLI truth.
DOC_PATHS: tuple[Path, ...] = (
    REPO / "README.md",
    REPO / "docs" / "README.md",
    REPO / "docs" / "cli-reference-ru.md",
    REPO / "docs" / "live-operator-runbook-ru.md",
    *(REPO / "docs" / "architecture").glob("*.md"),
    *(REPO / "docs" / "runbook").glob("*.md"),
)

NESTED_HELP: tuple[tuple[str, ...], ...] = (
    ("meetings", "list"),
    ("meetings", "purge"),
    ("evals", "loop"),
    ("evals", "status"),
    ("evals", "fetch-corpus"),
    ("evals", "hillclimb"),
    ("glossary", "suggest"),
    ("glossary", "explain"),
    ("llm", "ollama-install"),
    ("llm", "ollama-serve"),
    ("llm", "ollama-stop"),
    ("llm", "ollama-status"),
    ("llm", "pull"),
)

# Launcher / cmd.exe aliases remapped by jazz_scribe.cli._normalize_argv.
LAUNCHER_ALIASES = frozenset(
    {"--self-check", "--doctor", "--preflight", "--fetch-models"}
)

# Flags that appear in docs but belong to scripts, bridge, pip, or Playwright —
# not to `python -m jazz_scribe` argparse.
NON_CLI_FLAGS = frozenset(
    {
        "--index-url",
        "--no-warn-script-location",
        "--candidate",
        "--skip-network",
        "--zip",
        "--expect-version",
        "--split",
        "--mute-audio",
        "--connect-attempts",
        "--status-only",
        # scripts/measure_gigaam_cpu_rtf.py (weak-machine runbook), not jazz-scribe CLI
        "--threads",
        # scripts/measure_asr_latency_windows.py (+ PS/cmd wrappers), not jazz-scribe CLI
        "--field",
        "--max-segments",
        "--run-kind",
        "--out-dir",
        "--profiles",
        "--gigaam-chunks",
        "--wav-dir",
        "--windows",
        "--corpus",
        "--mock",
        "--default-matrix",
    }
)

# Argparse-style flags use hyphens (``--chat-format``). Underscore flags like
# llama.cpp ``--chat_format`` must not be truncated to a false ``--chat``.
_FLAG_RE = re.compile(r"(?<![`\w/])(--[a-zA-Z][a-zA-Z0-9]*(?:-[a-zA-Z0-9]+)*)(?![a-zA-Z0-9_-])")
_CMD_RE = re.compile(r"jazz-scribe(?:\.cmd)?\s+([a-z][a-z0-9-]*)")
_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


def _run_help(argv: list[str]) -> str:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO / "src") + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run(
        [sys.executable, "-m", "jazz_scribe", *argv],
        cwd=str(REPO),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        check=False,
    )
    assert proc.returncode == 0, f"help failed for {argv}: {proc.stderr}"
    return (proc.stdout or "") + (proc.stderr or "")


@pytest.fixture(scope="module")
def cli_surface() -> tuple[set[str], set[str]]:
    """Return (commands, flags) discovered from real argparse --help output."""
    commands: set[str] = set(TOP_LEVEL_COMMANDS)
    flags: set[str] = set(LAUNCHER_ALIASES)
    argv_list: list[list[str]] = [["--help"]]
    for cmd in TOP_LEVEL_COMMANDS:
        argv_list.append([cmd, "--help"])
    for nest in NESTED_HELP:
        argv_list.append([*nest, "--help"])
    for argv in argv_list:
        text = _run_help(argv)
        flags.update(_FLAG_RE.findall(text))
        # Nested verbs appear in parent help ({list,purge}, …).
        for m in re.finditer(r"\{([a-z0-9_,-]+)\}", text):
            commands.update(p.strip() for p in m.group(1).split(",") if p.strip())
    return commands, flags


def _doc_texts() -> list[tuple[Path, str]]:
    out: list[tuple[Path, str]] = []
    for path in DOC_PATHS:
        if path.is_file():
            out.append((path, path.read_text(encoding="utf-8")))
    assert out, "expected operator docs to exist"
    return out


def test_documented_top_level_commands_exist_in_cli(cli_surface: tuple[set[str], set[str]]) -> None:
    commands, _flags = cli_surface
    mentioned: set[str] = set()
    for _path, text in _doc_texts():
        mentioned.update(_CMD_RE.findall(text))
    # `jazz-scribe scripts/...` is not a CLI verb.
    mentioned.discard("scripts")
    unknown = sorted(c for c in mentioned if c not in commands and c not in TOP_LEVEL_COMMANDS)
    assert unknown == [], f"docs mention unknown jazz-scribe commands: {unknown}"


def test_documented_cli_flags_exist_in_argparse_help(
    cli_surface: tuple[set[str], set[str]],
) -> None:
    _commands, flags = cli_surface
    doc_flags: set[str] = set()
    for _path, text in _doc_texts():
        doc_flags.update(_FLAG_RE.findall(text))
    missing = sorted(
        f
        for f in doc_flags
        if f not in flags and f not in NON_CLI_FLAGS and len(f) > 3
    )
    assert missing == [], (
        "docs mention flags absent from jazz-scribe --help "
        f"(add to CLI or NON_CLI_FLAGS if script/bridge): {missing}"
    )


def test_architecture_lists_operator_commands() -> None:
    """architecture/README is the RU architecture snapshot — keep command list current."""
    text = (REPO / "docs" / "architecture" / "README.md").read_text(encoding="utf-8")
    required = (
        "doctor",
        "preflight",
        "completion",
        "glossary",
        "stress-sim",
        "chaos-soak",
        "live",
    )
    missing = [c for c in required if c not in text]
    assert missing == [], f"architecture README missing commands: {missing}"


def test_markdown_internal_links_resolve() -> None:
    """Relative markdown links under docs/ + root README point at existing files."""
    missing: list[str] = []
    roots = [REPO / "docs", REPO / "README.md"]
    files: list[Path] = []
    for root in roots:
        if root.is_file():
            files.append(root)
        elif root.is_dir():
            files.extend(root.rglob("*.md"))
    for path in files:
        text = path.read_text(encoding="utf-8")
        for _label, target in _LINK_RE.findall(text):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            rel = target.split("#", 1)[0].strip()
            if not rel:
                continue
            dest = (path.parent / rel).resolve()
            if not dest.exists():
                missing.append(f"{path.relative_to(REPO)} -> {target}")
    assert missing == [], "broken relative links:\n" + "\n".join(missing[:30])
