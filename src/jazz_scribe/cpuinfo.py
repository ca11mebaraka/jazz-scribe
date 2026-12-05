"""CPU topology helpers for ASR thread sizing."""

from __future__ import annotations

import os
from functools import lru_cache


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

    logical = os.cpu_count() or 2
    # Heuristic: assume SMT when even and > 2.
    if logical > 2 and logical % 2 == 0:
        return max(1, logical // 2)
    return max(1, logical)
