"""Detect / install optional ASR deps for portable Windows."""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import warnings
from pathlib import Path

_ASR_VENDOR_FILTERS_INSTALLED = False


def install_asr_vendor_warning_filters() -> None:
    """Silence known third-party noise that is expected on portable CPU builds.

    Does **not** hide ImportError / OSError / real ASR failures — only:

    - ``FutureWarning`` from GigaAM/torch about ``torch.load(..., weights_only=False)``
      (upstream default until vendors bump; we do not control that call site);
    - logging ``WARNING:root:fp16 is not supported on CPU`` from faster-whisper /
      ctranslate2 when compute_type falls back on CPU.

    Safe to call repeatedly.
    """
    global _ASR_VENDOR_FILTERS_INSTALLED
    if _ASR_VENDOR_FILTERS_INSTALLED:
        return
    # GigaAM / torch still call torch.load without weights_only on CPU weights.
    warnings.filterwarnings(
        "ignore",
        message=r".*weights_only.*",
        category=FutureWarning,
    )

    class _Fp16CpuNoiseFilter(logging.Filter):
        def filter(self, record: logging.LogRecord) -> bool:  # noqa: A003
            try:
                msg = record.getMessage()
            except Exception:
                return True
            if "fp16 is not supported on CPU" in msg:
                return False
            return True

    root = logging.getLogger()
    if not any(isinstance(f, _Fp16CpuNoiseFilter) for f in root.filters):
        root.addFilter(_Fp16CpuNoiseFilter())
    _ASR_VENDOR_FILTERS_INSTALLED = True


# Install early so self-check / import probes stay quiet on clean CPU zips.
install_asr_vendor_warning_filters()

# A native extension that is present but cannot resolve one of its own imports
# raises OSError (WinError 126), not ImportError. Catching only ImportError lets
# that escape every guard written to give the user an actionable message, and it
# surfaces as "cli_unexpected" with a traceback hint instead. Both are "the
# dependency is not usable".
NATIVE_IMPORT_ERRORS = (ImportError, OSError)

# Windows-only: the Visual C++ runtime libraries that CPU torch/torchaudio need.
# torchaudio/lib/libtorchaudio.pyd imports VCOMP140.DLL (OpenMP); torch_cpu.dll
# and c10.dll do not. Build images and developer boxes have these in System32 via
# the Visual Studio toolchain, clean Windows does not — so a portable zip that
# only works where they happen to exist is not portable.
CRT_DLLS = ("VCOMP140.DLL", "MSVCP140.dll", "VCRUNTIME140.dll", "VCRUNTIME140_1.dll")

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
PORTABLE_VCRUNTIME_HINT = (
    "Visual C++ runtime is incomplete: {missing} not found next to the portable "
    "python.exe or in System32. libtorchaudio.pyd needs VCOMP140.DLL (OpenMP) and "
    "the MSVC runtime, which a clean Windows install may not have. Install the "
    "x64 redistributable (https://aka.ms/vs/17/release/vc_redist.x64.exe, needs "
    "admin) or copy the DLLs into:\n  "
    r"runtime\python\ "
    "— the application directory is searched before System32, so no admin is "
    "needed. Release zips from v0.1.24 onward ship these DLLs already."
)


def missing_crt_dlls(root: Path | None = None) -> tuple[str, ...]:
    """Return CRT DLLs absent from both the portable python dir and System32.

    Only meaningful on Windows; returns () elsewhere so callers can stay
    platform-agnostic. Never touches the network.
    """
    if sys.platform != "win32":
        return ()

    candidates: list[Path] = []
    if root is not None:
        candidates.append(Path(root) / "runtime" / "python")
    candidates.append(Path(sys.executable).parent)
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    candidates.append(Path(system_root) / "System32")

    missing = [
        dll
        for dll in CRT_DLLS
        if not any((base / dll).is_file() for base in candidates)
    ]
    return tuple(missing)


def describe_import_failure(exc: BaseException, root: Path | None = None) -> str:
    """Turn a native load failure into a message that names the actual cause.

    `OSError` from a .pyd almost always means a missing DLL dependency. Report the
    missing CRT libraries when that is what it is, instead of echoing the opaque
    "could not find module X.pyd (or one of its dependencies)".
    """
    text = f"{type(exc).__name__}: {exc}"
    if isinstance(exc, OSError):
        missing = missing_crt_dlls(root)
        if missing:
            hint = PORTABLE_VCRUNTIME_HINT.format(missing=", ".join(missing))
            return f"{hint} Original error: {text}"
    return text



def faster_whisper_status(root: Path | None = None) -> tuple[bool, str]:
    """Return (ok, version_or_error). Never logs secrets."""
    install_asr_vendor_warning_filters()
    try:
        import faster_whisper  # type: ignore

        version = getattr(faster_whisper, "__version__", "unknown")
        return True, str(version)
    except NATIVE_IMPORT_ERRORS as exc:
        return False, describe_import_failure(exc, root)


def gigaam_status(root: Path | None = None) -> tuple[bool, str]:
    """Return (ok, version_or_error). Never logs secrets.

    `import gigaam` pulls torchaudio at module level, whose native library needs
    the VC++ runtime. A missing DLL arrives as OSError here, not ImportError, so
    both are caught and reported as a dependency problem with a remedy.
    """
    install_asr_vendor_warning_filters()
    try:
        import gigaam  # type: ignore

        version = getattr(gigaam, "__version__", "installed")
        return True, str(version)
    except NATIVE_IMPORT_ERRORS as exc:
        return False, describe_import_failure(exc, root)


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
