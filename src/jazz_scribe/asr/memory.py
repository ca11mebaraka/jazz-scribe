"""Estimate available RAM and recommend Whisper model fallbacks."""

from __future__ import annotations

import os
import sys

# Peak RSS observed in docs/verification/ru-asr-cpu-benchmark-report-2026-12-05.md
# plus a small OS/runtime headroom when deciding auto-fallback.
MODEL_RAM_MB: dict[str, int] = {
    "small": 1600,
    "medium": 4600,
    "large-v3-turbo": 5200,
}

_FALLBACK_CHAIN = ("large-v3-turbo", "medium", "small")


def available_ram_mb() -> int | None:
    """Best-effort available physical memory in MiB; None if unknown."""
    override = os.environ.get("JAZZ_AVAILABLE_RAM_MB")
    if override:
        try:
            return max(0, int(override))
        except ValueError:
            pass

    if sys.platform.startswith("linux"):
        try:
            with open("/proc/meminfo", encoding="utf-8") as fh:
                data = fh.read()
            avail = None
            total = None
            for line in data.splitlines():
                if line.startswith("MemAvailable:"):
                    avail = int(line.split()[1]) // 1024
                elif line.startswith("MemTotal:"):
                    total = int(line.split()[1]) // 1024
            if avail is not None:
                return avail
            if total is not None:
                return total
        except OSError:
            return None

    if sys.platform == "win32":
        try:
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return int(stat.ullAvailPhys // (1024 * 1024))
        except Exception:  # noqa: BLE001 — best-effort probe
            return None

    return None


def recommend_fallback_model(requested: str, *, available_ram_mb: int | None) -> str:
    """Pick the largest model in the fallback chain that fits available RAM."""
    if available_ram_mb is None:
        return requested
    # Keep a modest free margin for OS + Python + bridge after model load.
    headroom_mb = 400
    budget = max(0, available_ram_mb - headroom_mb)
    start = _FALLBACK_CHAIN.index(requested) if requested in _FALLBACK_CHAIN else 0
    for candidate in _FALLBACK_CHAIN[start:]:
        need = MODEL_RAM_MB.get(candidate, 2000)
        if budget >= need:
            return candidate
    return "small"
