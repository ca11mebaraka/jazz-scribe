"""Regression: every CLI command --help exits 0 and documents expected flags."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

_HELP_TARGETS: list[tuple[str, ...]] = [
    ("--help",),
    ("self-check", "--help"),
    ("fetch-models", "--help"),
    ("simulate", "--help"),
    ("replay", "--help"),
    ("protocol", "--help"),
    ("serve-ingest", "--help"),
    ("load-sim", "--help"),
    ("meetings", "--help"),
    ("meetings", "list", "--help"),
    ("meetings", "purge", "--help"),
    ("selftest", "--help"),
    ("evals", "--help"),
    ("evals", "loop", "--help"),
    ("evals", "status", "--help"),
    ("evals", "fetch-corpus", "--help"),
    ("evals", "hillclimb", "--help"),
    ("selftest-dual-join", "--help"),
    ("live", "--help"),
    ("llm", "--help"),
    ("llm", "ollama-install", "--help"),
    ("llm", "ollama-serve", "--help"),
    ("llm", "ollama-stop", "--help"),
    ("llm", "ollama-status", "--help"),
    ("llm", "pull", "--help"),
]


def _run_cli(*argv: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return subprocess.run(
        [sys.executable, "-m", "jazz_scribe", *argv],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        check=False,
    )


@pytest.mark.parametrize("argv", _HELP_TARGETS, ids=lambda a: " ".join(a))
def test_cli_help_exits_zero(argv: tuple[str, ...]) -> None:
    proc = _run_cli(*argv)
    assert proc.returncode == 0, proc.stderr
    assert "usage:" in (proc.stdout + proc.stderr).lower()


def test_version_flag() -> None:
    from jazz_scribe import __version__ as pkg_version

    proc = _run_cli("--version")
    assert proc.returncode == 0
    assert pkg_version in proc.stdout


def test_asr_common_flags_on_simulate() -> None:
    proc = _run_cli("simulate", "--help")
    text = proc.stdout
    for flag in (
        "--asr",
        "--asr-profile",
        "--asr-model",
        "--asr-low-memory",
        "--vad",
        "--asr-language",
        "--asr-glossary",
        "--asr-initial-prompt",
        "--no-asr-polish",
        "--asr-glossary-file",
        "--asr-glossary-fuzzy",
        "--protocol",
    ):
        assert flag in text, f"missing {flag}"


def test_live_documents_auto_default_and_fuzzy() -> None:
    proc = _run_cli("live", "--help")
    assert "--asr-glossary-fuzzy" in proc.stdout
    # argparse may wrap the choices set across lines on narrow terminals / CI.
    help_flat = " ".join(proc.stdout.split())
    assert "{mock,gigaam,faster_whisper,auto,language_router,mixed,none}" in help_flat


def test_fetch_models_includes_smoke_profile() -> None:
    proc = _run_cli("fetch-models", "--help")
    assert "{smoke,fast,balanced,quality}" in proc.stdout


def test_meetings_purge_documents_dry_run() -> None:
    proc = _run_cli("meetings", "purge", "--help")
    assert "--dry-run" in proc.stdout
    assert "--yes" in proc.stdout


def test_load_sim_documents_speakers_rounds() -> None:
    proc = _run_cli("load-sim", "--help")
    for flag in ("--speakers", "--rounds", "--chunk-seconds"):
        assert flag in proc.stdout
