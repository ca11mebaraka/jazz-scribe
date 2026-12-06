"""Windows Ctrl+Break (SIGBREAK) and console-close stop path, mocked on Linux."""

from __future__ import annotations

import signal
import threading
from types import SimpleNamespace
from unittest.mock import patch

from jazz_scribe.live import _install_stop_signals, _restore_stop_signals


def test_install_stop_registers_sigbreak_when_available() -> None:
    """On Windows SIGBREAK exists; on Linux we inject it to prove wiring."""
    stop = threading.Event()
    fake_break = getattr(signal, "SIGUSR1", 10)
    installed: dict[int, object] = {}

    def fake_signal(sig: int, handler):  # noqa: ANN001
        installed[sig] = handler
        return signal.SIG_DFL

    def fake_getsignal(_sig: int):  # noqa: ANN001
        return signal.SIG_DFL

    ns = SimpleNamespace(
        SIGINT=signal.SIGINT,
        SIGTERM=signal.SIGTERM,
        SIGBREAK=fake_break,
        Signals=signal.Signals,
        getsignal=fake_getsignal,
        signal=fake_signal,
    )
    with patch("jazz_scribe.live.signal", ns):
        prev = _install_stop_signals(stop)

    assert signal.SIGINT in installed
    assert signal.SIGTERM in installed
    assert fake_break in installed
    assert len(prev) == 3

    # Handler must set the stop flag (Ctrl+Break / window-close path).
    handler = installed[fake_break]
    assert callable(handler)
    handler(fake_break, None)
    assert stop.is_set()


def test_restore_stop_restores_sigbreak() -> None:
    stop = threading.Event()
    fake_break = getattr(signal, "SIGUSR1", 10)
    restored: dict[int, object] = {}

    def fake_signal(sig: int, handler):  # noqa: ANN001
        restored[sig] = handler
        return signal.SIG_DFL

    ns = SimpleNamespace(
        SIGINT=signal.SIGINT,
        SIGTERM=signal.SIGTERM,
        SIGBREAK=fake_break,
        Signals=signal.Signals,
        getsignal=lambda _s: signal.SIG_IGN,
        signal=fake_signal,
    )
    with patch("jazz_scribe.live.signal", ns):
        _restore_stop_signals(signal.SIG_DFL, signal.SIG_IGN, signal.SIG_IGN)

    assert restored[signal.SIGINT] is signal.SIG_DFL
    assert restored[signal.SIGTERM] is signal.SIG_IGN
    assert restored[fake_break] is signal.SIG_IGN
    assert not stop.is_set()


def test_install_without_sigbreak_still_returns_three_tuple() -> None:
    stop = threading.Event()
    prev = _install_stop_signals(stop)
    try:
        assert len(prev) == 3
        assert prev[0] is not None  # previous SIGINT handler
        # Linux: SIGBREAK absent → prev_break is None
        if not hasattr(signal, "SIGBREAK"):
            assert prev[2] is None
    finally:
        _restore_stop_signals(*prev)
