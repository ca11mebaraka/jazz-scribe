"""Wall-clock watchdogs for hung ASR / LLM / network calls."""

from __future__ import annotations

import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from typing import TypeVar

T = TypeVar("T")


class WatchdogTimeout(TimeoutError):
    """Raised when a guarded call exceeds its deadline."""

    def __init__(self, label: str, timeout_seconds: float) -> None:
        self.label = label
        self.timeout_seconds = timeout_seconds
        super().__init__(f"{label} timed out after {timeout_seconds:.1f}s")


def timeout_from_env(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or str(raw).strip() == "":
        return float(default)
    try:
        val = float(raw)
    except ValueError:
        return float(default)
    return val if val > 0 else float(default)


def run_with_timeout(
    fn: Callable[[], T],
    *,
    timeout_seconds: float,
    label: str = "operation",
) -> T:
    """Run ``fn`` in a worker thread; raise WatchdogTimeout on deadline.

    The worker thread may continue after timeout (Python cannot kill threads);
    callers must treat the result as abandoned and keep the main path alive.

    Important: do **not** ``shutdown(wait=True)`` after a timeout — that would
    block the caller for the remaining hang and defeat the watchdog (seen when
    ASR hangs during long meetings / Ctrl+C finish).
    """
    if timeout_seconds <= 0:
        return fn()
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="jazz-wd")
    fut = pool.submit(fn)
    timed_out = False
    try:
        return fut.result(timeout=timeout_seconds)
    except FuturesTimeout as exc:
        timed_out = True
        raise WatchdogTimeout(label, timeout_seconds) from exc
    finally:
        # Success: wait (future already done → instant). Timeout: abandon hang.
        pool.shutdown(wait=not timed_out, cancel_futures=timed_out)
