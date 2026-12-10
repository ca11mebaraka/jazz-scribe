"""Bound ASR runtime RAM: torch caches, Python GC, Linux heap trim.

Also: process-tree WorkingSet/VmRSS probes for run_meta schema 2 (issue #52 / #29)
without ``psutil`` — ctypes Toolhelp on Windows, ``/proc`` on Linux.
"""

from __future__ import annotations

import gc
import math
import os
import sys
from collections import deque
from dataclasses import dataclass
from typing import TypeVar

T = TypeVar("T")

# Cap unbounded metric / dedupe growth during multi-hour meetings.
RTF_SAMPLE_CAP = 512
CHAT_ID_CAP = 8_192

# run_meta metrics_schema_version for peak tree RSS + p95 (task #29).
METRICS_SCHEMA_VERSION = 2

_RSS_POLL_DEFAULT_MS = 2000
_RSS_POLL_MIN_MS = 500
_RSS_POLL_MAX_MS = 30_000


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


def env_rss_tree_enabled() -> bool:
    """``JAZZ_RSS_TREE=0`` disables bridge/tree accounting (wave-11 self-only)."""
    raw = os.environ.get("JAZZ_RSS_TREE", "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def env_rss_poll_interval_ms() -> int:
    """Poll interval for tree RSS; clamp 500…30000, default 2000."""
    raw = os.environ.get("JAZZ_RSS_POLL_INTERVAL_MS", str(_RSS_POLL_DEFAULT_MS))
    try:
        value = int(raw)
    except ValueError:
        return _RSS_POLL_DEFAULT_MS
    return max(_RSS_POLL_MIN_MS, min(_RSS_POLL_MAX_MS, value))


def env_unload_idle_s() -> float:
    """Seconds of ASR worker idle before opt-in unload; ``0`` = off (default)."""
    raw = os.environ.get("JAZZ_ASR_UNLOAD_IDLE_S", "0")
    try:
        return max(0.0, float(raw))
    except ValueError:
        return 0.0


def env_chromium_low_memory() -> bool:
    """Opt-in Chromium RSS knobs for the bridge; default off."""
    raw = os.environ.get("JAZZ_CHROMIUM_LOW_MEMORY", "").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def percentile_nearest_rank(samples: list[float], p: float) -> float | None:
    """Nearest-rank percentile; ``p`` in (0, 1], e.g. 0.95 → p95."""
    if not samples:
        return None
    ordered = sorted(float(x) for x in samples)
    if p <= 0:
        return ordered[0]
    idx = min(len(ordered) - 1, max(0, math.ceil(p * len(ordered)) - 1))
    return ordered[idx]


@dataclass(frozen=True)
class RssTreeSample:
    """One tree/self RSS sample (MiB)."""

    self_mb: float | None
    bridge_mb: float | None
    tree_mb: float | None
    skipped: int
    probe: str


def _rss_mb_windows_pid(pid: int) -> float | None:
    """WorkingSetSize for an arbitrary PID (Windows)."""
    if not sys.platform.startswith("win"):
        return None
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

    PROCESS_QUERY_INFORMATION = 0x0400
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    PROCESS_VM_READ = 0x0010

    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    except Exception:  # noqa: BLE001
        return None

    OpenProcess = kernel32.OpenProcess
    OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    OpenProcess.restype = wintypes.HANDLE
    CloseHandle = kernel32.CloseHandle

    access = PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_READ
    handle = OpenProcess(access, False, int(pid))
    if not handle:
        handle = OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, int(pid))
    if not handle:
        return None

    counters = PROCESS_MEMORY_COUNTERS()
    counters.cb = ctypes.sizeof(counters)
    get_info = None
    try:
        get_info = ctypes.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
    except Exception:  # noqa: BLE001
        get_info = getattr(kernel32, "K32GetProcessMemoryInfo", None)
    try:
        if get_info is None:
            return None
        get_info.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
            wintypes.DWORD,
        ]
        get_info.restype = wintypes.BOOL
        ok = bool(get_info(handle, ctypes.byref(counters), counters.cb))
        if ok and counters.WorkingSetSize:
            return float(counters.WorkingSetSize) / (1024.0 * 1024.0)
        return None
    finally:
        CloseHandle(handle)


def _rss_mb_linux_pid(pid: int) -> float | None:
    try:
        with open(f"/proc/{pid}/status", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024.0
    except (OSError, ValueError, IndexError):
        return None
    return None


def rss_mb_for_pid(pid: int) -> float | None:
    """Best-effort RSS/WorkingSet for ``pid`` (MiB)."""
    if pid == os.getpid():
        return rss_mb()
    if sys.platform.startswith("linux"):
        return _rss_mb_linux_pid(pid)
    if sys.platform.startswith("win"):
        return _rss_mb_windows_pid(pid)
    return None


def _parent_map_windows() -> dict[int, int]:
    out: dict[int, int] = {}
    try:
        import ctypes
        from ctypes import wintypes
    except Exception:  # noqa: BLE001
        return out

    TH32CS_SNAPPROCESS = 0x00000002

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    except Exception:  # noqa: BLE001
        return out

    CreateToolhelp32Snapshot = kernel32.CreateToolhelp32Snapshot
    CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    Process32FirstW = kernel32.Process32FirstW
    Process32NextW = kernel32.Process32NextW
    CloseHandle = kernel32.CloseHandle

    snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == wintypes.HANDLE(-1).value:
        return out
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        if not Process32FirstW(snap, ctypes.byref(entry)):
            return out
        while True:
            out[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
            if not Process32NextW(snap, ctypes.byref(entry)):
                break
    finally:
        CloseHandle(snap)
    return out


def _parent_map_linux() -> dict[int, int]:
    out: dict[int, int] = {}
    proc = "/proc"
    try:
        names = os.listdir(proc)
    except OSError:
        return out
    for name in names:
        if not name.isdigit():
            continue
        pid = int(name)
        try:
            with open(f"{proc}/{pid}/status", encoding="utf-8") as fh:
                for line in fh:
                    if line.startswith("PPid:"):
                        out[pid] = int(line.split()[1])
                        break
        except (OSError, ValueError, IndexError):
            continue
    return out


def process_parent_map() -> dict[int, int]:
    """pid → ppid snapshot (Windows Toolhelp / Linux /proc)."""
    if sys.platform.startswith("win"):
        return _parent_map_windows()
    if sys.platform.startswith("linux"):
        return _parent_map_linux()
    return {}


def descendant_pids(root_pid: int, parent_map: dict[int, int]) -> set[int]:
    """``root_pid`` plus all descendants (BFS)."""
    children: dict[int, list[int]] = {}
    for pid, ppid in parent_map.items():
        children.setdefault(ppid, []).append(pid)
    seen: set[int] = set()
    stack = [int(root_pid)]
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        stack.extend(children.get(cur, ()))
    return seen


def sample_rss_tree(
    *,
    bridge_root_pids: set[int] | None = None,
    tree_enabled: bool | None = None,
) -> RssTreeSample:
    """Sample self + optional bridge process-tree RSS (no double-count)."""
    self_mb = rss_mb()
    enabled = env_rss_tree_enabled() if tree_enabled is None else bool(tree_enabled)
    roots = {int(p) for p in (bridge_root_pids or set()) if int(p) > 0}

    if sys.platform.startswith("win"):
        probe_base = "win_working_set_tree_v1"
    elif sys.platform.startswith("linux"):
        probe_base = "linux_vmrss_tree_v1"
    else:
        # macOS / other: self only (tree not in scope for #29).
        return RssTreeSample(
            self_mb=self_mb,
            bridge_mb=None,
            tree_mb=self_mb,
            skipped=0,
            probe="unavailable" if self_mb is None else "self_only",
        )

    if not enabled:
        return RssTreeSample(
            self_mb=self_mb,
            bridge_mb=None,
            tree_mb=self_mb,
            skipped=0,
            probe=f"{probe_base}_disabled",
        )

    if not roots:
        return RssTreeSample(
            self_mb=self_mb,
            bridge_mb=None,
            tree_mb=self_mb,
            skipped=0,
            probe=probe_base if self_mb is not None else "unavailable",
        )

    parent_map = process_parent_map()
    bridge_pids: set[int] = set()
    for root in roots:
        bridge_pids |= descendant_pids(root, parent_map)

    self_pid = os.getpid()
    # Avoid double-counting if python somehow appears under bridge.
    bridge_pids.discard(self_pid)

    skipped = 0
    bridge_total = 0.0
    known = 0
    for pid in bridge_pids:
        mb = rss_mb_for_pid(pid)
        if mb is None:
            skipped += 1
            continue
        bridge_total += float(mb)
        known += 1

    bridge_mb = round(bridge_total, 2) if known else (None if bridge_pids else 0.0)
    tree_mb = None
    if self_mb is not None and bridge_mb is not None:
        tree_mb = round(float(self_mb) + float(bridge_mb), 2)
    elif self_mb is not None and not bridge_pids:
        tree_mb = round(float(self_mb), 2)

    return RssTreeSample(
        self_mb=self_mb,
        bridge_mb=bridge_mb,
        tree_mb=tree_mb,
        skipped=skipped,
        probe=probe_base if self_mb is not None else "unavailable",
    )


def try_unload_asr_engine(engine: object) -> bool:
    """Best-effort opt-in unload; returns True if something was released."""
    unloaded = False
    unload = getattr(engine, "unload", None)
    if callable(unload):
        try:
            unload()
            unloaded = True
        except Exception:  # noqa: BLE001
            pass
    for attr in ("_model", "model_obj", "_whisper"):
        if hasattr(engine, attr) and getattr(engine, attr) is not None:
            try:
                setattr(engine, attr, None)
                unloaded = True
            except Exception:  # noqa: BLE001
                pass
    release_asr_caches()
    return unloaded
