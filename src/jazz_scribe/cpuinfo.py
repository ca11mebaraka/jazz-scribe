"""CPU topology helpers for ASR thread sizing."""

from __future__ import annotations

import os
import sys
from functools import lru_cache


def _windows_physical_cores() -> int | None:
    """Query Win32_Processor.NumberOfCores (sum across sockets)."""
    import subprocess

    # Prefer PowerShell CIM — works on modern Windows without wmic.
    ps = (
        "(Get-CimInstance -ClassName Win32_Processor "
        "| Measure-Object -Property NumberOfCores -Sum).Sum"
    )
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
        ).strip()
        n = int(float(out))
        if n > 0:
            return n
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    try:
        out = subprocess.check_output(
            ["wmic", "cpu", "get", "NumberOfCores"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        total = 0
        for line in out.splitlines():
            line = line.strip()
            if line.isdigit():
                total += int(line)
        if total > 0:
            return total
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


@lru_cache(maxsize=1)
def physical_cpu_count() -> int:
    """Best-effort count of physical cores (not SMT threads).

    Whisper/CTranslate2 is more efficient with ``cpu_threads`` ≈ physical cores
    on SMT CPUs (e.g. Ryzen 3700X 8c/16t → 8).
    """
    # Linux: unique (physical id, core id) pairs.
    try:
        text = open("/proc/cpuinfo", encoding="utf-8", errors="replace").read()
        blocks = text.split("\n\n")
        cores: set[tuple[str, str]] = set()
        for block in blocks:
            phys = core = None
            for line in block.splitlines():
                if line.startswith("physical id"):
                    phys = line.split(":", 1)[1].strip()
                elif line.startswith("core id"):
                    core = line.split(":", 1)[1].strip()
            if phys is not None and core is not None:
                cores.add((phys, core))
        if cores:
            return max(1, len(cores))
    except OSError:
        pass

    # macOS
    try:
        import subprocess

        out = subprocess.check_output(
            ["sysctl", "-n", "hw.physicalcpu"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=2,
        ).strip()
        n = int(out)
        if n > 0:
            return n
    except (OSError, ValueError, subprocess.SubprocessError):
        pass

    # Windows portable target: do not assume SMT (4c/4t would become 2).
    if sys.platform == "win32":
        win = _windows_physical_cores()
        if win is not None:
            return max(1, win)
        return max(1, os.cpu_count() or 2)

    logical = os.cpu_count() or 2
    # Heuristic: assume SMT when even and > 2 (Linux/mac fallback only).
    if logical > 2 and logical % 2 == 0:
        return max(1, logical // 2)
    return max(1, logical)
