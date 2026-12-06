"""Wall-clock watchdogs for hung ASR / LLM / network calls."""

from __future__ import annotations

import os
import threading
from collections.abc import Callable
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

    Uses a **daemon** thread (not ``ThreadPoolExecutor``): CPython 3.12 TPE
    workers are non-daemon and ``shutdown(wait=True)`` after timeout used to
    block the caller for the remaining hang; ``wait=False`` still registered
    workers for interpreter-exit join and could stall process exit on a true
    ASR deadlock. A daemon worker returns control immediately and does not
    block interpreter shutdown.
    """
    if timeout_seconds <= 0:
        return fn()

    box: dict[str, object] = {}
    done = threading.Event()

    def _runner() -> None:
        try:
            box["value"] = fn()
        except BaseException as exc:  # noqa: BLE001 — propagate to caller thread
            box["error"] = exc
        finally:
            done.set()

    worker = threading.Thread(
        target=_runner,
        name=f"jazz-wd-{label}",
        daemon=True,
    )
    worker.start()
    if not done.wait(timeout=timeout_seconds):
        raise WatchdogTimeout(label, timeout_seconds)
    if "error" in box:
        raise box["error"]  # type: ignore[misc]
    return box["value"]  # type: ignore[return-value]
