"""Static checks for macOS zip+shell packaging (runs on Linux CI; no Darwin)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PACKAGER = REPO / "scripts" / "package-macos.sh"
LAUNCHER = REPO / "jazz-scribe.sh"
CONSTRAINTS = REPO / "requirements" / "macos-constraints.txt"
README_MACOS = REPO / "README-macos.md"
PACKAGING_README = REPO / "packaging" / "README-macos.txt"
ACCEPTANCE = REPO / "docs" / "runbook" / "macos-acceptance-ru.md"
DESIGN = REPO / "docs" / "design" / "macos-mvp-packaging-ru.md"


def _read(path: Path) -> str:
    assert path.is_file(), f"expected {path}"
    return path.read_text(encoding="utf-8")


def test_macos_packaging_files_exist() -> None:
    for path in (
        PACKAGER,
        LAUNCHER,
        CONSTRAINTS,
        README_MACOS,
        PACKAGING_README,
        ACCEPTANCE,
        DESIGN,
    ):
        assert path.is_file(), path


def test_launcher_sets_strict_mode_and_home_contract() -> None:
    text = _read(LAUNCHER)
    assert "set -euo pipefail" in text
    assert "JAZZ_SCRIBE_HOME" in text
    assert "runtime/python" in text
    assert "runtime/node" in text
    assert "runtime/browser" in text
    assert "PLAYWRIGHT_BROWSERS_PATH" in text
    assert 'exec "$PY" -m jazz_scribe' in text or "exec \"$PY\" -m jazz_scribe" in text


def test_launcher_cli_parity_aliases() -> None:
    text = _read(LAUNCHER)
    for needle in (
        "--self-check",
        "--fetch-models",
        "selftest",
        "live",
        "preflight",
        "doctor",
        "glossary",
    ):
        assert needle in text, f"launcher missing {needle!r}"


def test_packager_is_bash_strict_and_documents_darwin() -> None:
    text = _read(PACKAGER)
    assert text.startswith("#!/usr/bin/env bash") or "#!/usr/bin/env bash" in text[:40]
    assert "set -euo pipefail" in text
    assert "python-build-standalone" in text or "aarch64-apple-darwin" in text
    assert "darwin-arm64" in text
    assert "macos-constraints.txt" in text
    assert "jazz-scribe.sh" in text
    assert "PLAYWRIGHT_BROWSERS_PATH" in text
    # No Windows fingerprint / logic channel wiring in macOS MVP packager.
    assert "runtime_fingerprint" not in text
    assert "--sync-from-zip" not in text
    assert "logic.zip" not in text
    assert "package-windows.ps1" not in text


def test_macos_constraints_pins() -> None:
    text = _read(CONSTRAINTS)
    for pin in (
        "torch==2.5.1",
        "torchaudio==2.5.1",
        "onnxruntime==1.17.3",
        "av==19.0.2",
    ):
        assert pin in text, pin
    # Must not point operators at the Windows CPU index as an install source.
    assert "download.pytorch.org" not in text
    assert "--index-url" not in text
    assert "torch==2.5.1+cpu" not in text
    assert "torchaudio==2.5.1+cpu" not in text


def test_readme_and_acceptance_cover_quarantine_and_update() -> None:
    readme = _read(README_MACOS)
    runbook = _read(ACCEPTANCE)
    for text in (readme, runbook):
        assert "xattr" in text
        assert "quarantine" in text.lower() or "com.apple.quarantine" in text
        assert "JAZZ_SCRIBE_HOME" in text
    assert "Открыть" in readme or "ПКМ" in readme
    assert "--mp3-dir" in runbook
    assert "rtf" in runbook.lower()
    assert "RSS" in runbook or "peak_rss" in runbook
    assert "JAZZ_SDK_KEY" in runbook
    assert "не" in runbook.lower()  # RU doc


@pytest.mark.parametrize("script", [PACKAGER, LAUNCHER], ids=["packager", "launcher"])
def test_bash_n_syntax(script: Path) -> None:
    bash = shutil.which("bash")
    assert bash, "bash required on CI"
    proc = subprocess.run(
        [bash, "-n", str(script)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr


def test_shellcheck_if_available() -> None:
    shellcheck = shutil.which("shellcheck")
    if not shellcheck:
        pytest.skip("shellcheck not installed")
    proc = subprocess.run(
        [shellcheck, "-x", str(PACKAGER), str(LAUNCHER)],
        check=False,
        capture_output=True,
        text=True,
        env={**os.environ, "SHELLCHECK_OPTS": ""},
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_windows_portable_files_untouched_by_macos_constraints_name() -> None:
    """Guard: macOS pins live in a separate file; Windows etalon still present."""
    assert (REPO / "requirements" / "portable-constraints.txt").is_file()
    assert (REPO / "requirements" / "portable-asr.txt").is_file()
    assert (REPO / "scripts" / "package-windows.ps1").is_file()
    # macOS constraints must not be the Windows filename.
    assert CONSTRAINTS.name == "macos-constraints.txt"
