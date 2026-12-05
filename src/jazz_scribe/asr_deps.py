"""Detect / install optional ASR deps for portable Windows."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PORTABLE_PIP_HINT = (
    r'runtime\python\python.exe -m pip install "faster-whisper>=1.0" '
    r"--no-warn-script-location"
)
PORTABLE_GIGAAM_HINT = (
    r"runtime\python\python.exe -m pip install "
    r'"torch==2.5.1" "torchaudio==2.5.1" '
    r"--index-url https://download.pytorch.org/whl/cpu "
    r"--no-warn-script-location"
    "\n  "
    r'runtime\python\python.exe -m pip install "gigaam>=0.1.0" '
    r"--no-warn-script-location"
)


def faster_whisper_status() -> tuple[bool, str]:
    """Return (ok, version_or_error). Never logs secrets."""
    try:
        import faster_whisper  # type: ignore

        version = getattr(faster_whisper, "__version__", "unknown")
        return True, str(version)
    except ImportError as exc:
        return False, str(exc)


def gigaam_status() -> tuple[bool, str]:
    """Return (ok, version_or_error). Never logs secrets."""
    try:
        import gigaam  # type: ignore

        version = getattr(gigaam, "__version__", "installed")
        return True, str(version)
    except ImportError as exc:
        return False, str(exc)


def portable_install_hint() -> str:
    return (
        "faster-whisper is not installed in this Python. "
        f"From the jazz-scribe folder run:\n  {PORTABLE_PIP_HINT}\n"
        "Or use a release zip that ships ASR deps (v0.1.4+)."
    )


def portable_gigaam_hint() -> str:
    return (
        "gigaam is not installed in this Python (RU auto default). "
        f"From the jazz-scribe folder run:\n  {PORTABLE_GIGAAM_HINT}\n"
        "Or use a release zip that ships [asr-gigaam] (v0.1.21+). "
        "First GigaAM model download is ~449 MiB."
    )


def ensure_faster_whisper(*, auto_install: bool = False) -> str:
    """Ensure import works; optionally pip-install into the current interpreter.

    Returns the installed version string.
    """
    ok, info = faster_whisper_status()
    if ok:
        return info
    if not auto_install:
        raise ImportError(portable_install_hint()) from None

    print(
        "Installing faster-whisper into the current Python (one-time, needs network)...",
        flush=True,
    )
    cmd = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "faster-whisper>=1.0",
        "--no-warn-script-location",
    ]
    proc = subprocess.run(cmd, check=False)
    if proc.returncode != 0:
        raise RuntimeError(
            "pip install faster-whisper failed. "
            f"Try manually:\n  {PORTABLE_PIP_HINT}"
        )
    ok, info = faster_whisper_status()
    if not ok:
        raise ImportError(portable_install_hint())
    print(f"faster-whisper {info} ready", flush=True)
    return info


def looks_like_portable_home(home: Path) -> bool:
    return (home / "runtime" / "python" / "python.exe").is_file()
