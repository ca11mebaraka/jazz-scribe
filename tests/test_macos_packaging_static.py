"""Static checks for macOS zip+shell packaging (runs on Linux CI; no Darwin)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PACKAGER = REPO / "scripts" / "package-macos.sh"
BOOTSTRAP = REPO / "scripts" / "bootstrap-macos-pbs.sh"
LAUNCHER = REPO / "jazz-scribe.sh"
CONSTRAINTS = REPO / "requirements" / "macos-constraints.txt"
FREEZE = REPO / "requirements" / "macos-freeze.txt"
PBS_PIN = REPO / "packaging" / "macos-python-build-standalone.pin"
PW_PIN = REPO / "packaging" / "macos-playwright.pin"
README_MACOS = REPO / "README-macos.md"
PACKAGING_README = REPO / "packaging" / "README-macos.txt"
ACCEPTANCE = REPO / "docs" / "runbook" / "macos-acceptance-ru.md"
DESIGN = REPO / "docs" / "design" / "macos-mvp-packaging-ru.md"
CI_YML = REPO / ".github" / "workflows" / "ci.yml"

def _read(path: Path) -> str:
    assert path.is_file(), f"expected {path}"
    return path.read_text(encoding="utf-8")


def _parse_pin(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in _read(path).splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def _parse_req_pins(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^([A-Za-z0-9_.\-]+)\s*==\s*([^\s#]+)", line)
        if m:
            out[re.sub(r"[-_.]+", "-", m.group(1)).lower()] = m.group(2)
    return out


def test_macos_packaging_files_exist() -> None:
    for path in (
        PACKAGER,
        BOOTSTRAP,
        LAUNCHER,
        CONSTRAINTS,
        FREEZE,
        PBS_PIN,
        PW_PIN,
        README_MACOS,
        PACKAGING_README,
        ACCEPTANCE,
        DESIGN,
        REPO / "scripts" / "macos_import_smoke.py",
        REPO / "scripts" / "verify_macos_freeze.py",
        REPO / "scripts" / "verify_macos_playwright_chromium.py",
    ):
        assert path.is_file(), path


def test_launcher_vendored_python_only_no_path_fallback() -> None:
    text = _read(LAUNCHER)
    assert "set -euo pipefail" in text
    assert "JAZZ_SCRIBE_HOME" in text
    assert "runtime/python/bin/python3" in text
    assert "runtime/node" in text
    assert "runtime/browser" in text
    assert "PLAYWRIGHT_BROWSERS_PATH" in text
    assert "command -v python" not in text
    assert "command -v python3" not in text
    assert "Homebrew" in text  # RU error bans brew/system Python
    assert 'exec "$PY" -m jazz_scribe' in text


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
        "новым zip",
    ):
        assert needle in text, f"launcher missing {needle!r}"


def test_packager_uses_pbs_pin_and_freeze() -> None:
    text = _read(PACKAGER)
    assert "set -euo pipefail" in text
    assert "bootstrap-macos-pbs.sh" in text
    assert "macos-python-build-standalone.pin" in text
    assert "macos-constraints.txt" in text
    assert "macos-freeze.txt" in text
    assert "macos_import_smoke.py" in text
    assert "verify_macos_freeze.py" in text
    assert "verify_macos_playwright_chromium.py" in text
    assert "darwin-arm64" in text
    # No PATH/system python fallback for product runtime.
    assert "command -v python" not in text
    # Rejected legacy flags must only appear in the explicit "removed" case arm.
    assert text.count("--allow-non-darwin") == 1
    assert "опция $1 удалена" in text
    assert "runtime_fingerprint" not in text
    assert "package-windows.ps1" not in text


def test_bootstrap_requires_sha256() -> None:
    text = _read(BOOTSTRAP)
    assert "sha256" in text
    assert "python-build-standalone" in text or "PBS" in text
    assert "Системный" in text or "запрещен" in text.lower() or "запрещены" in text


def test_pbs_pin_is_exact_311_install_only() -> None:
    pin = _parse_pin(PBS_PIN)
    assert pin["python_version"].startswith("3.11.")
    assert pin["archive_name"] == (
        f"cpython-{pin['python_version']}+{pin['pbs_tag']}-"
        "aarch64-apple-darwin-install_only.tar.gz"
    )
    assert re.fullmatch(r"[0-9a-f]{64}", pin["sha256"]), pin["sha256"]
    assert pin["url"].endswith(pin["archive_name"])
    assert pin["pbs_tag"] in pin["url"]


def test_macos_constraints_and_freeze_consistent() -> None:
    cons = _parse_req_pins(_read(CONSTRAINTS))
    freeze = _parse_req_pins(_read(FREEZE))
    for key, ver in {
        "torch": "2.5.1",
        "torchaudio": "2.5.1",
        "onnxruntime": "1.17.3",
        "numpy": "1.26.4",
    }.items():
        assert cons.get(key) == ver, (key, cons.get(key))
        assert freeze.get(key) == ver, (key, freeze.get(key))
    # macOS divergences forced by PBS 3.11 (documented in freeze header / design)
    assert cons.get("av") == freeze.get("av") == "18.1.1"
    assert freeze.get("networkx") == "3.6.1"
    text = _read(CONSTRAINTS)
    assert "download.pytorch.org" not in text
    assert "torch==2.5.1+cpu" not in text
    assert "torchaudio==2.5.1+cpu" not in text
    freeze_pins = _read(FREEZE)
    assert "torch==2.5.1+cpu" not in freeze_pins
    assert "torchaudio==2.5.1+cpu" not in freeze_pins
    assert re.search(r"(?m)^torch==2\.5\.1$", freeze_pins)
    assert re.search(r"(?m)^torchaudio==2\.5\.1$", freeze_pins)


def test_playwright_pin_matches_package_lock() -> None:
    pin = _parse_pin(PW_PIN)
    assert pin["playwright_core_version"]
    assert pin["chromium_revision"]
    lock = _read(REPO / "bridge" / "package-lock.json")
    assert f'"playwright-core": "{pin["playwright_core_version"]}"' in lock or (
        f"playwright-core/-/playwright-core-{pin['playwright_core_version']}.tgz" in lock
    )


def test_docs_forbid_brew_and_live_pip() -> None:
    for path in (README_MACOS, ACCEPTANCE, DESIGN):
        text = _read(path)
        assert "python-build-standalone" in text or "PBS" in text
        assert "brew" in text.lower()
        assert "pip install" in text.lower()
        assert "zip" in text.lower()


def test_ci_has_macos_asr_runtime_job_at_end() -> None:
    text = _read(CI_YML)
    assert "macos-asr-runtime:" in text
    assert "macOS ASR runtime (PBS 3.11)" in text
    assert "runs-on: macos-15" in text
    assert "bootstrap-macos-pbs.sh" in text
    assert "macos_import_smoke.py" in text
    assert "verify_macos_playwright_chromium.py" in text
    # Must appear after package-windows job block (appended).
    assert text.rfind("macos-asr-runtime:") > text.rfind("package-windows:")


def test_no_pip_install_outside_build_scripts() -> None:
    """Executable pip install only in the packager (build). Launcher/bootstrap: none."""
    # Ignore comments and heredoc/help lines that document the ban.
    def _code_pip_installs(text: str) -> list[str]:
        hits: list[str] = []
        for i, line in enumerate(text.splitlines(), 1):
            stripped = line.lstrip()
            if stripped.startswith("#"):
                continue
            if re.search(r"\bpip\s+install\b", line) and "Не выполняйте" not in line:
                # help text / echo about the ban is OK; real invocations use -m pip
                if " -m pip install" in line or line.strip().startswith("pip install"):
                    hits.append(f"{i}:{line.strip()}")
                elif re.search(r'\$[A-Z_]+\s+-m\s+pip\s+install', line):
                    hits.append(f"{i}:{line.strip()}")
        return hits

    assert _code_pip_installs(_read(LAUNCHER)) == []
    assert _code_pip_installs(_read(BOOTSTRAP)) == []
    assert _code_pip_installs(_read(PACKAGER)), "packager must pip install during build"


@pytest.mark.parametrize(
    "script",
    [PACKAGER, BOOTSTRAP, LAUNCHER],
    ids=["packager", "bootstrap", "launcher"],
)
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
        [shellcheck, "-x", str(PACKAGER), str(BOOTSTRAP), str(LAUNCHER)],
        check=False,
        capture_output=True,
        text=True,
        env={**os.environ, "SHELLCHECK_OPTS": ""},
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_windows_portable_files_still_present() -> None:
    assert (REPO / "requirements" / "portable-constraints.txt").is_file()
    assert (REPO / "requirements" / "portable-asr.txt").is_file()
    assert (REPO / "scripts" / "package-windows.ps1").is_file()
    assert CONSTRAINTS.name == "macos-constraints.txt"
    assert FREEZE.name == "macos-freeze.txt"
