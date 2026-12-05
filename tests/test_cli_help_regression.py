"""Regression: every CLI command --help exits 0 and documents expected flags."""

from __future__ import annotations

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
]


@pytest.mark.parametrize("argv", _HELP_TARGETS, ids=lambda a: " ".join(a))
def test_cli_help_exits_zero(argv: tuple[str, ...]) -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "jazz_scribe", *argv],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "usage:" in (proc.stdout + proc.stderr).lower()


def test_version_flag() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "jazz_scribe", "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "0.1.21" in proc.stdout


def test_asr_common_flags_on_simulate() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "jazz_scribe", "simulate", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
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
    proc = subprocess.run(
        [sys.executable, "-m", "jazz_scribe", "live", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert "--asr-glossary-fuzzy" in proc.stdout
    assert "{mock,gigaam,faster_whisper,auto}" in proc.stdout


def test_fetch_models_includes_smoke_profile() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "jazz_scribe", "fetch-models", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert "{smoke,fast,balanced,quality}" in proc.stdout


def test_meetings_purge_documents_dry_run() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "jazz_scribe", "meetings", "purge", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert "--dry-run" in proc.stdout
    assert "--yes" in proc.stdout


def test_load_sim_documents_speakers_rounds() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "jazz_scribe", "load-sim", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    for flag in ("--speakers", "--rounds", "--chunk-seconds"):
        assert flag in proc.stdout
