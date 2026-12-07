"""Flush a live meeting when the Windows console window is closed.

Closing the console sends CTRL_CLOSE_EVENT. Python's ``signal`` handler
does not run for that event: the C runtime only sets a flag and returns,
and Windows then terminates the process (about five seconds on a default
setup). A native control handler has to save the open utterance and the
protocol on the control thread, inside that budget, without joining ASR.
Ctrl+C and Ctrl+Break stay on the normal ``signal`` path.
"""

from __future__ import annotations

import logging
import sys
import threading
import time
from collections.abc import Callable
from typing import Any

_LOG = logging.getLogger(__name__)

# Leave headroom inside Windows' default ~5s CTRL_CLOSE kill.
CONSOLE_CLOSE_BUDGET_S = 3.0

# CTRL_CLOSE_EVENT, CTRL_LOGOFF_EVENT, CTRL_SHUTDOWN_EVENT.
_CLOSE_EVENTS = frozenset({2, 5, 6})

# ctypes callbacks must stay referenced or Windows calls a freed pointer.
_LIVE_CALLBACKS: list[Any] = []


def emergency_flush(
    pipeline: Any,
    store: Any,
    write_protocol_fn: Callable[..., None] | None,
    *,
    provider: str = "none",
    budget_s: float = CONSOLE_CLOSE_BUDGET_S,
) -> None:
    """Save audio, then the protocol. Returns within ``budget_s``."""
    started = time.monotonic()
    try:
        pipeline.emergency_stop()
    except Exception:
        _LOG.exception("console close: audio flush failed")
    if write_protocol_fn is None:
        return
    remaining = budget_s - (time.monotonic() - started)
    if remaining <= 0:
        return
    done = threading.Event()

    def _write() -> None:
        try:
            write_protocol_fn(store, provider=provider)
        except Exception:
            _LOG.exception("console close: protocol skipped")
        finally:
            done.set()

    worker = threading.Thread(
        target=_write, name="console-close-protocol", daemon=True
    )
    worker.start()
    done.wait(timeout=max(0.0, remaining))


def console_ctrl_handled(ctrl_type: int, on_close: Callable[[], None]) -> bool:
    """True when this process handled a console-close style event.

    Ctrl+C (0) and Ctrl+Break (1) return False so Python's SIGINT/SIGBREAK
    handlers keep the normal drain.
    """
    if int(ctrl_type) not in _CLOSE_EVENTS:
        return False
    try:
        on_close()
    except Exception:
        _LOG.exception("console close handler failed")
    return True


def install_windows_console_close(on_close: Callable[[], None]) -> Callable[[], None]:
    """Register a native handler on Windows. No-op on other platforms."""
    if sys.platform != "win32":
        return lambda: None

    import ctypes
    from ctypes import wintypes

    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)

    def _py_handler(ctrl_type: int) -> bool:
        return console_ctrl_handled(int(ctrl_type), on_close)

    handler = callback_type(_py_handler)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.SetConsoleCtrlHandler.argtypes = (callback_type, wintypes.BOOL)
    kernel32.SetConsoleCtrlHandler.restype = wintypes.BOOL
    if not kernel32.SetConsoleCtrlHandler(handler, True):
        return lambda: None
    _LIVE_CALLBACKS.append(handler)

    def _uninstall() -> None:
        kernel32.SetConsoleCtrlHandler(handler, False)
        try:
            _LIVE_CALLBACKS.remove(handler)
        except ValueError:
            pass

    return _uninstall
