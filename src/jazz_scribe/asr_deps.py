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


def portable_asr_abi_status(*, require_gigaam: bool) -> tuple[bool, list[str], list[str]]:
    """Check torch / ctranslate2 / onnxruntime / numpy ABI used by portable ASR.

    Returns ``(ok, checks, failures)``. When ``require_gigaam`` is true, also
    require ``onnxruntime`` and ``numpy`` major version < 2 (gigaam pins
    onnxruntime 1.17.3, which breaks on NumPy 2.x wheels).
    """
    checks: list[str] = []
    failures: list[str] = []

    def _ver(mod: object) -> str:
        return str(getattr(mod, "__version__", "ok"))

    try:
        import ctranslate2  # type: ignore

        checks.append(f"ctranslate2={_ver(ctranslate2)}")
    except ImportError as exc:
        failures.append(f"ctranslate2 missing (faster-whisper runtime): {exc}")

    try:
        import torch  # type: ignore

        checks.append(f"torch={_ver(torch)}")
    except ImportError as exc:
        if require_gigaam:
            failures.append(f"torch missing (gigaam CPU stack): {exc}")
        else:
            checks.append(f"torch skipped ({exc})")

    if not require_gigaam:
        return not failures, checks, failures

    try:
        import onnxruntime  # type: ignore

        checks.append(f"onnxruntime={_ver(onnxruntime)}")
    except ImportError as exc:
        failures.append(f"onnxruntime missing (gigaam): {exc}")

    try:
        import numpy  # type: ignore

        ver = _ver(numpy)
        maj = int(str(ver).split(".", 1)[0])
        if maj >= 2:
            failures.append(
                f"numpy {ver} incompatible with onnxruntime 1.17.3 (gigaam); "
                'need numpy>=1.26,<2 — re-run: runtime\\python\\python.exe -m pip '
                'install "numpy>=1.26,<2" --no-warn-script-location'
            )
        else:
            checks.append(f"numpy={ver} (major<{2} ok for onnxruntime 1.17.3)")
    except ImportError as exc:
        failures.append(f"numpy missing (gigaam/onnxruntime): {exc}")
    except (TypeError, ValueError) as exc:
        failures.append(f"numpy version unreadable: {exc}")

    return not failures, checks, failures
