"""Bound ASR runtime RAM: torch caches, Python GC, Linux heap trim."""

from __future__ import annotations

import gc
import os
import sys
from collections import deque
from typing import TypeVar

T = TypeVar("T")

# Cap unbounded metric / dedupe growth during multi-hour meetings.
RTF_SAMPLE_CAP = 512
CHAT_ID_CAP = 8_192


def _rss_mb_windows() -> float | None:
    """WorkingSetSize via GetProcessMemoryInfo (psapi or K32).

    ctypes needs explicit ``argtypes``/``restype`` on Win64 — otherwise the call
    returns 0 and ``peak_rss_mb`` stays None (CI Test red after wave 11).
    """
    try:
        import ctypes
        from ctypes import wintypes
    except Exception:  # noqa: BLE001
        return None

    class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    counters = PROCESS_MEMORY_COUNTERS()
    counters.cb = ctypes.sizeof(counters)
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.GetCurrentProcess()
    except Exception:  # noqa: BLE001
        return None

    candidates: list[object] = []
    try:
        candidates.append(ctypes.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo)
    except Exception:  # noqa: BLE001
        pass
    # Win7+: same entry point exported from kernel32.
    k32 = getattr(kernel32, "K32GetProcessMemoryInfo", None)
    if k32 is not None:
        candidates.append(k32)

    for get_info in candidates:
        try:
            get_info.argtypes = [
                wintypes.HANDLE,
                ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
                wintypes.DWORD,
            ]
            get_info.restype = wintypes.BOOL
            ok = bool(get_info(handle, ctypes.byref(counters), counters.cb))
            if ok and counters.WorkingSetSize:
                return float(counters.WorkingSetSize) / (1024.0 * 1024.0)
        except Exception:  # noqa: BLE001 — try next export
            continue
    return None


def rss_mb() -> float | None:
    """Best-effort *current* process RSS in MiB (not high-water mark).

    On Linux prefer ``/proc/self/status`` VmRSS so plateau checks can see reclaim;
    ``ru_maxrss`` only climbs and hides malloc_trim / GC wins.
    On Windows use ``GetProcessMemoryInfo`` WorkingSetSize (issue #52 peak_rss).
    """
    if sys.platform.startswith("linux"):
        try:
            with open("/proc/self/status", encoding="utf-8") as fh:
                for line in fh:
                    if line.startswith("VmRSS:"):
                        return int(line.split()[1]) / 1024.0
        except OSError:
            pass
    if sys.platform.startswith("win"):
        win = _rss_mb_windows()
        if win is not None:
            return win
    try:
        import resource

        usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        # Linux fallback / macOS: ru_maxrss is KiB on Linux, bytes on Darwin.
        if sys.platform == "darwin":
            return usage / (1024 * 1024)
        return usage / 1024.0
    except Exception:  # noqa: BLE001 — best-effort
        return None


def release_asr_caches(*, trim_heap: bool = True) -> None:
    """Drop free Python/torch caches so long meetings plateau instead of climbing.

    Does not unload the ASR model. Safe to call from the ASR worker between chunks.
    """
    gc.collect()
    try:
        import torch

        if hasattr(torch, "cuda") and torch.cuda.is_available():
            torch.cuda.empty_cache()
        # CPU allocator: no public empty_cache; GC + malloc_trim below reclaim most.
    except Exception:  # noqa: BLE001 — torch optional / broken install
        pass
    if trim_heap and sys.platform.startswith("linux"):
        try:
            import ctypes

            libc = ctypes.CDLL("libc.so.6")
            libc.malloc_trim(0)
        except Exception:  # noqa: BLE001 — musl / missing symbol
            pass


def capped_deque(maxlen: int = RTF_SAMPLE_CAP) -> deque:
    return deque(maxlen=max(1, int(maxlen)))


def trim_set(values: set[T], *, maxlen: int = CHAT_ID_CAP) -> None:
    """Drop arbitrary excess ids when the set grows past ``maxlen``."""
    overflow = len(values) - maxlen
    if overflow <= 0:
        return
    # set pop is arbitrary — acceptable for chat-id dedupe under resume/load.
    for _ in range(overflow):
        values.pop()


def env_release_every() -> int:
    """How often (ASR chunks) to call release_asr_caches; 0 disables."""
    raw = os.environ.get("JAZZ_ASR_RELEASE_EVERY", "2")
    try:
        return max(0, int(raw))
    except ValueError:
        return 2
