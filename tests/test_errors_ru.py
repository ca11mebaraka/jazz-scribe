"""Russian operator errors carry actionable hints."""

from __future__ import annotations

from jazz_scribe.errors_ru import (
    asr_worker_crash,
    bridge_reconnect_failed,
    chromium_blocked,
    disk_full,
    queue_lag_high,
    queue_overflow,
    wav_corrupt,
)


def test_error_format_has_arrow_hint() -> None:
    err = asr_worker_crash(RuntimeError("boom"))
    text = err.format()
    assert "→" in text
    assert err.code == "asr_worker_crash"
    assert "очеред" in err.message.lower() or "ASR" in err.message


def test_queue_and_disk_hints_ru() -> None:
    q = queue_overflow(queued_s=12.5, limit_s=10.0, dropped_s=3.0)
    assert "переполн" in q.message.lower()
    assert "fast" in q.hint.lower() or "ASR" in q.hint
    lag = queue_lag_high(lag_s=9.2, rtf=1.8)
    assert "9.2" in lag.message
    assert "run_meta" in lag.hint
    disk = disk_full(OSError("ENOSPC"), path="meetings/x")
    assert "meetings" in disk.hint.lower() or "места" in disk.hint.lower()


def test_bridge_windows_hints() -> None:
    c = chromium_blocked(OSError("Access denied"))
    assert "антивирус" in c.hint.lower()
    r = bridge_reconnect_failed(ConnectionRefusedError("refused"))
    assert "8765" in r.hint or "ingest" in r.hint.lower()
    w = wav_corrupt("a.wav", "bad header")
    assert "16" in w.hint or "mono" in w.hint.lower()
