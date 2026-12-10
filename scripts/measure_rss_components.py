#!/usr/bin/env python3
"""Замер RSS по компонентам live/selftest (этап 1, задача #29 / issue #52).

Компоненты (атрибуция по процессам и дельтам в одном Python-процессе):

* ``python_self`` — текущий процесс (оркестратор / ASR worker в том же PID)
* ``queue_buffer`` — синтетическая PCM-очередь (int16, 48 кГц) в этом процессе
* ``asr_model`` — опциональная загрузка ASR (mock / gigaam / faster_whisper)
* ``node_bridge`` — сумма RSS процессов Node (имя cmdline)
* ``chromium`` — сумма RSS Chromium/Chrome (Playwright browser)

На Linux агенте без portable Chromium/GigaAM цифры children/ASR будут
``null``/пропуск — это ожидаемо. Полный прогон на Windows владельца:

    python scripts/measure_rss_components.py --load-asr gigaam --json-out rss.json

Windows PowerShell 5.1 не требуется для самого скрипта (чистый Python).
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import sys
import time
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

# Repo root on sys.path when run as scripts/…
_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

PCM_RATE_HZ = 48_000
PCM_CHANNELS_DEFAULT = 1
PCM_BYTES_PER_SAMPLE = 2  # int16

NODE_NAME_RE = re.compile(r"(^|[\\/])node(\.exe)?$", re.I)
# Jazz-scribe live bridge markers (avoid counting Cursor/IDE ambient Node).
BRIDGE_NODE_RE = re.compile(
    # Не матчить ambient Cursor/IDE Node (cmdline может содержать путь репо
    # jazz-scribe). Только маркеры live-bridge / Playwright.
    r"(join_host|(^|[\\/\s])bridge[\\/]|playwright-core|selftest[\\/].*\.js)",
    re.I,
)
CHROMIUM_NAME_RE = re.compile(
    r"(chrome|chromium|msedge)(\.exe)?$",
    re.I,
)


@dataclass
class ProcessRss:
    pid: int
    name: str
    rss_mb: float | None
    cmdline: str = ""


@dataclass
class ComponentSample:
    name: str
    rss_mb: float | None
    note: str = ""
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class MeasureReport:
    host: str
    os: str
    platform: str
    python: str
    measured_at_utc: str
    host_ram: dict[str, float | None]
    components: list[ComponentSample]
    stages: dict[str, float | None]
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "host": self.host,
            "os": self.os,
            "platform": self.platform,
            "python": self.python,
            "measured_at_utc": self.measured_at_utc,
            "host_ram": self.host_ram,
            "components": [asdict(c) for c in self.components],
            "stages": self.stages,
            "notes": list(self.notes),
        }


def self_rss_mb() -> float | None:
    """RSS текущего процесса (обёртка над runtime_memory.rss_mb)."""
    try:
        from jazz_scribe.asr.runtime_memory import rss_mb

        return rss_mb()
    except Exception:  # noqa: BLE001
        return _rss_mb_for_pid(os.getpid())


def queue_pcm_nbytes(*, seconds: float, channels: int = PCM_CHANNELS_DEFAULT) -> int:
    """Сколько байт занимает PCM-очередь seconds @ 48 кГц int16."""
    sec = max(0.0, float(seconds))
    ch = max(1, int(channels))
    return int(sec * PCM_RATE_HZ * ch * PCM_BYTES_PER_SAMPLE)


def allocate_queue_buffer(*, seconds: float, channels: int = PCM_CHANNELS_DEFAULT) -> memoryview:
    """Выделитьbytearray под очередь; вернуть memoryview (удерживать ссылку!)."""
    n = queue_pcm_nbytes(seconds=seconds, channels=channels)
    buf = bytearray(n)
    # Touch pages so RSS reflects allocation (lazy commit otherwise).
    step = 4096
    for i in range(0, n, step):
        buf[i] = 1
    if n:
        buf[-1] = 1
    return memoryview(buf)


def _rss_mb_linux(pid: int) -> float | None:
    try:
        with open(f"/proc/{pid}/status", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024.0
    except (OSError, ValueError, IndexError):
        return None
    return None


def _cmdline_linux(pid: int) -> str:
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return ""
    return raw.replace(b"\x00", b" ").decode("utf-8", errors="replace").strip()


def _exe_name_linux(pid: int) -> str:
    try:
        return Path(f"/proc/{pid}/exe").resolve().name
    except OSError:
        cmd = _cmdline_linux(pid).split()
        return Path(cmd[0]).name if cmd else f"pid-{pid}"


def _rss_mb_windows_pid(pid: int) -> float | None:
    """WorkingSetSize другого процесса (Windows)."""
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
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    OpenProcess = kernel32.OpenProcess
    OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    OpenProcess.restype = wintypes.HANDLE
    CloseHandle = kernel32.CloseHandle
    CloseHandle.argtypes = [wintypes.HANDLE]
    CloseHandle.restype = wintypes.BOOL

    handle = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        handle = OpenProcess(PROCESS_QUERY_INFORMATION, False, int(pid))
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


def _list_processes_windows() -> list[ProcessRss]:
    out: list[ProcessRss] = []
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

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    CreateToolhelp32Snapshot = kernel32.CreateToolhelp32Snapshot
    CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    Process32FirstW = kernel32.Process32FirstW
    Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    Process32FirstW.restype = wintypes.BOOL
    Process32NextW = kernel32.Process32NextW
    Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    Process32NextW.restype = wintypes.BOOL
    CloseHandle = kernel32.CloseHandle
    CloseHandle.argtypes = [wintypes.HANDLE]
    CloseHandle.restype = wintypes.BOOL

    snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == wintypes.HANDLE(-1).value:
        return out
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        if not Process32FirstW(snap, ctypes.byref(entry)):
            return out
        while True:
            pid = int(entry.th32ProcessID)
            name = str(entry.szExeFile)
            out.append(
                ProcessRss(
                    pid=pid,
                    name=name,
                    rss_mb=_rss_mb_windows_pid(pid),
                    cmdline=name,
                )
            )
            if not Process32NextW(snap, ctypes.byref(entry)):
                break
    finally:
        CloseHandle(snap)
    return out


def _list_processes_linux() -> list[ProcessRss]:
    out: list[ProcessRss] = []
    proc = Path("/proc")
    if not proc.is_dir():
        return out
    for child in proc.iterdir():
        if not child.name.isdigit():
            continue
        pid = int(child.name)
        out.append(
            ProcessRss(
                pid=pid,
                name=_exe_name_linux(pid),
                rss_mb=_rss_mb_linux(pid),
                cmdline=_cmdline_linux(pid),
            )
        )
    return out


def list_processes() -> list[ProcessRss]:
    if sys.platform.startswith("linux"):
        return _list_processes_linux()
    if sys.platform.startswith("win"):
        return _list_processes_windows()
    return []


def _rss_mb_for_pid(pid: int) -> float | None:
    if sys.platform.startswith("linux"):
        return _rss_mb_linux(pid)
    if sys.platform.startswith("win"):
        if pid == os.getpid():
            return self_rss_mb()
        return _rss_mb_windows_pid(pid)
    return None


def classify_process(proc: ProcessRss) -> str | None:
    """Вернуть 'node_bridge' | 'chromium' | None.

    Node считается bridge только при маркерах live/selftest в cmdline
    (иначе ambient IDE/CI Node даёт ложный RSS).
    """
    blob = f"{proc.name} {proc.cmdline}"
    # Prefer chromium before node (chrome may embed "node" nowhere usually).
    if CHROMIUM_NAME_RE.search(proc.name) or re.search(r"(chrome|chromium|msedge)", blob, re.I):
        # Exclude our measure script false positives
        if "measure_rss_components" in blob:
            return None
        return "chromium"
    is_node = NODE_NAME_RE.search(proc.name) or re.search(
        r"(^|[\\/\s])node(\.exe)?(\s|$)", blob, re.I
    )
    if is_node and BRIDGE_NODE_RE.search(blob):
        return "node_bridge"
    return None


def sum_rss_by_role(
    processes: Iterable[ProcessRss],
    *,
    exclude_pids: set[int] | None = None,
) -> dict[str, ComponentSample]:
    exclude = exclude_pids or set()
    buckets: dict[str, list[ProcessRss]] = {"node_bridge": [], "chromium": []}
    for proc in processes:
        if proc.pid in exclude:
            continue
        role = classify_process(proc)
        if role is None:
            continue
        buckets[role].append(proc)

    out: dict[str, ComponentSample] = {}
    for role, items in buckets.items():
        total = 0.0
        known = 0
        details = []
        for p in items:
            if p.rss_mb is None:
                details.append({"pid": p.pid, "name": p.name, "rss_mb": None})
                continue
            total += float(p.rss_mb)
            known += 1
            details.append({"pid": p.pid, "name": p.name, "rss_mb": round(p.rss_mb, 2)})
        note = f"{len(items)} process(es)"
        if not items:
            note = "не найдено на хосте (нужен live/selftest с bridge+Chromium)"
        out[role] = ComponentSample(
            name=role,
            rss_mb=round(total, 2) if known else (None if not items else round(total, 2)),
            note=note,
            detail={"processes": details},
        )
    return out


def host_ram_mb() -> dict[str, float | None]:
    total = None
    avail = None
    if sys.platform.startswith("linux"):
        try:
            with open("/proc/meminfo", encoding="utf-8") as fh:
                for line in fh:
                    if line.startswith("MemTotal:"):
                        total = int(line.split()[1]) / 1024.0
                    elif line.startswith("MemAvailable:"):
                        avail = int(line.split()[1]) / 1024.0
        except OSError:
            pass
    elif sys.platform.startswith("win"):
        try:
            from jazz_scribe.asr.memory import available_ram_mb

            avail_i = available_ram_mb()
            avail = float(avail_i) if avail_i is not None else None
        except Exception:  # noqa: BLE001
            pass
    return {
        "total_mb": round(total, 1) if total is not None else None,
        "available_mb": round(avail, 1) if avail is not None else None,
    }


def try_load_asr(kind: str) -> tuple[float | None, str]:
    """Загрузить ASR; вернуть (rss_after, note)."""
    kind = (kind or "none").strip().lower()
    if kind in ("", "none"):
        return self_rss_mb(), "asr не загружался (--load-asr none)"

    if kind == "mock":
        from jazz_scribe.asr.mock import MockAsrEngine

        _engine = MockAsrEngine()
        _ = _engine  # keep ref
        return self_rss_mb(), "MockAsrEngine загружен в текущем процессе"

    if kind in ("gigaam", "faster_whisper", "whisper"):
        try:
            from jazz_scribe.asr.config import AsrConfig
            from jazz_scribe.asr.factory import build_asr_engine
        except Exception as exc:  # noqa: BLE001
            return self_rss_mb(), f"не удалось импортировать ASR factory: {exc}"

        backend = "gigaam" if kind == "gigaam" else "faster_whisper"
        try:
            cfg = AsrConfig(engine=backend)
        except TypeError:
            try:
                cfg = AsrConfig(backend=backend)  # type: ignore[call-arg]
            except TypeError:
                cfg = AsrConfig()
                for attr in ("engine", "backend", "asr"):
                    if hasattr(cfg, attr):
                        setattr(cfg, attr, backend)
                        break
        try:
            engine = build_asr_engine(cfg)
            _ = engine
            return self_rss_mb(), f"ASR backend={backend} загружен в текущем процессе"
        except Exception as exc:  # noqa: BLE001
            return (
                self_rss_mb(),
                f"ASR {backend} не загрузился: {type(exc).__name__}: {exc}",
            )

    return self_rss_mb(), f"неизвестный --load-asr={kind!r}"


def format_markdown_table(report: MeasureReport) -> str:
    lines = [
        "| Компонент | RSS (MiB) | Примечание |",
        "|-----------|----------:|------------|",
    ]
    for c in report.components:
        val = "—" if c.rss_mb is None else f"{c.rss_mb:.1f}"
        note = c.note.replace("|", "\\|")
        lines.append(f"| {c.name} | {val} | {note} |")
    return "\n".join(lines)


def run_measure(
    *,
    queue_seconds: float = 120.0,
    queue_channels: int = 1,
    load_asr: str = "none",
    settle_ms: int = 50,
) -> MeasureReport:
    notes: list[str] = []
    if not sys.platform.startswith("win"):
        notes.append(
            "Хост не Windows: цифры Chromium/Node/GigaAM portable "
            "требует прогона на машине владельца (Windows + live/selftest)."
        )
    notes.append(
        "Windows PowerShell 5.1 для этого скрипта не нужен "
        "(чистый Python); E2E live на PS 5.1 отдельно не проверялся в агенте."
    )

    stages: dict[str, float | None] = {}
    baseline = self_rss_mb()
    stages["baseline_python_mb"] = round(baseline, 2) if baseline is not None else None
    time.sleep(max(0, settle_ms) / 1000.0)

    # Queue delta
    qbytes = queue_pcm_nbytes(seconds=queue_seconds, channels=queue_channels)
    buf = allocate_queue_buffer(seconds=queue_seconds, channels=queue_channels)
    time.sleep(max(0, settle_ms) / 1000.0)
    after_q = self_rss_mb()
    stages["after_queue_mb"] = round(after_q, 2) if after_q is not None else None
    q_delta = None
    if baseline is not None and after_q is not None:
        q_delta = round(after_q - baseline, 2)
    stages["queue_delta_mb"] = q_delta
    expected_mb = round(qbytes / (1024.0 * 1024.0), 2)

    # ASR delta (optional) — measure from post-queue baseline
    asr_before = after_q if after_q is not None else self_rss_mb()
    asr_after, asr_note = try_load_asr(load_asr)
    stages["after_asr_mb"] = round(asr_after, 2) if asr_after is not None else None
    asr_delta = None
    if asr_before is not None and asr_after is not None and load_asr not in ("", "none"):
        asr_delta = round(asr_after - asr_before, 2)
    stages["asr_delta_mb"] = asr_delta

    # Children on host
    procs = list_processes()
    roles = sum_rss_by_role(procs, exclude_pids={os.getpid()})

    components = [
        ComponentSample(
            name="python_self",
            rss_mb=stages["baseline_python_mb"],
            note="оркестратор / тот же PID, что ASR worker (если in-process)",
        ),
        ComponentSample(
            name="queue_buffer",
            rss_mb=q_delta,
            note=(
                f"синтетика {queue_seconds:g}s × {queue_channels}ch @48k int16 "
                f"(ожид. ≈{expected_mb} MiB); Δ RSS после touch pages"
            ),
            detail={"nbytes": qbytes, "expected_mb": expected_mb},
        ),
        ComponentSample(
            name="asr_model",
            rss_mb=asr_delta,
            note=asr_note,
        ),
        roles.get(
            "node_bridge",
            ComponentSample(name="node_bridge", rss_mb=None, note="нет данных"),
        ),
        roles.get(
            "chromium",
            ComponentSample(name="chromium", rss_mb=None, note="нет данных"),
        ),
    ]

    # Keep buffer alive until end so queue attribution is meaningful if re-read.
    _keep = buf  # noqa: F841

    return MeasureReport(
        host=platform.node(),
        os=f"{platform.system()} {platform.release()}",
        platform=platform.platform(),
        python=platform.python_version(),
        measured_at_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        host_ram=host_ram_mb(),
        components=components,
        stages=stages,
        notes=notes,
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--queue-seconds", type=float, default=120.0)
    p.add_argument("--queue-channels", type=int, default=1)
    p.add_argument(
        "--load-asr",
        default="none",
        choices=("none", "mock", "gigaam", "faster_whisper", "whisper"),
        help="Опционально загрузить ASR в текущий процесс и замерить Δ RSS",
    )
    p.add_argument("--json-out", type=Path, default=None)
    p.add_argument("--md-out", type=Path, default=None)
    p.add_argument("--settle-ms", type=int, default=50)
    args = p.parse_args(argv)

    report = run_measure(
        queue_seconds=args.queue_seconds,
        queue_channels=args.queue_channels,
        load_asr=args.load_asr,
        settle_ms=args.settle_ms,
    )
    table = format_markdown_table(report)
    print(f"host={report.host} os={report.os} python={report.python}")
    print(f"host_ram={report.host_ram}")
    print(table)
    for n in report.notes:
        print(f"NOTE: {n}")

    payload = report.to_dict()
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"JSON → {args.json_out}")
    if args.md_out:
        args.md_out.parent.mkdir(parents=True, exist_ok=True)
        body = (
            f"# RSS components\n\n"
            f"- host: `{report.host}`\n"
            f"- os: `{report.os}`\n"
            f"- platform: `{report.platform}`\n"
            f"- measured_at_utc: `{report.measured_at_utc}`\n\n"
            f"{table}\n\n" + "\n".join(f"- {n}" for n in report.notes) + "\n"
        )
        args.md_out.write_text(body, encoding="utf-8")
        print(f"MD → {args.md_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
