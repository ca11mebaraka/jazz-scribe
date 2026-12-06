"""Unit coverage for wall-clock watchdogs (always-on; not buried in wave suites)."""

from __future__ import annotations

import time

import pytest

from jazz_scribe.watchdog import WatchdogTimeout, run_with_timeout, timeout_from_env


def test_timeout_from_env_empty_invalid_and_nonpositive(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JAZZ_ASR_TIMEOUT_SECONDS", raising=False)
    assert timeout_from_env("JAZZ_ASR_TIMEOUT_SECONDS", 120.0) == 120.0
    monkeypatch.setenv("JAZZ_ASR_TIMEOUT_SECONDS", "  ")
    assert timeout_from_env("JAZZ_ASR_TIMEOUT_SECONDS", 9.0) == 9.0
    monkeypatch.setenv("JAZZ_ASR_TIMEOUT_SECONDS", "nope")
    assert timeout_from_env("JAZZ_ASR_TIMEOUT_SECONDS", 11.0) == 11.0
    monkeypatch.setenv("JAZZ_ASR_TIMEOUT_SECONDS", "0")
    assert timeout_from_env("JAZZ_ASR_TIMEOUT_SECONDS", 7.0) == 7.0
    monkeypatch.setenv("JAZZ_ASR_TIMEOUT_SECONDS", "-1")
    assert timeout_from_env("JAZZ_ASR_TIMEOUT_SECONDS", 5.0) == 5.0
    monkeypatch.setenv("JAZZ_ASR_TIMEOUT_SECONDS", "2.5")
    assert timeout_from_env("JAZZ_ASR_TIMEOUT_SECONDS", 120.0) == 2.5


def test_run_with_timeout_disabled_runs_inline() -> None:
    assert run_with_timeout(lambda: 42, timeout_seconds=0, label="noop") == 42


def test_run_with_timeout_raises_watchdog() -> None:
    with pytest.raises(WatchdogTimeout) as ei:
        run_with_timeout(lambda: time.sleep(1.0), timeout_seconds=0.05, label="sleep-unit")
    assert ei.value.label == "sleep-unit"
    assert ei.value.timeout_seconds == 0.05
    assert "sleep-unit" in str(ei.value)


def test_run_with_timeout_returns_promptly_on_hang() -> None:
    """Regression: ThreadPoolExecutor shutdown(wait=True) after timeout used to
    block the caller for the remaining hang (~full sleep). Daemon worker must
    return control near the deadline without waiting for the abandoned call."""
    t0 = time.perf_counter()
    with pytest.raises(WatchdogTimeout):
        run_with_timeout(lambda: time.sleep(2.0), timeout_seconds=0.1, label="hang-unit")
    elapsed = time.perf_counter() - t0
    # Must not wait for the abandoned 2s sleep; allow small scheduling slack.
    assert elapsed < 0.8, f"watchdog blocked caller for {elapsed:.2f}s"


def test_run_with_timeout_propagates_worker_exception() -> None:
    def boom() -> None:
        raise RuntimeError("worker-boom")

    with pytest.raises(RuntimeError, match="worker-boom"):
        run_with_timeout(boom, timeout_seconds=1.0, label="boom-unit")
