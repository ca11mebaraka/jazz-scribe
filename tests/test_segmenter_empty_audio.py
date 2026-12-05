"""Segmenter edge cases: empty PCM, silence flush, invalid window."""

from __future__ import annotations

import struct

import pytest

from jazz_scribe.segmenter import FixedWindowSegmenter


def _pcm(n_samples: int, amp: int = 0) -> bytes:
    return b"".join(struct.pack("<h", amp) for _ in range(n_samples))


def test_fixed_window_rejects_non_positive() -> None:
    with pytest.raises(ValueError, match="positive"):
        FixedWindowSegmenter(window_seconds=0)
    with pytest.raises(ValueError, match="positive"):
        FixedWindowSegmenter(window_seconds=-1)


def test_empty_pcm_does_not_emit() -> None:
    seg = FixedWindowSegmenter(window_seconds=1.0)
    assert seg.push("a", 1, 16000, b"") == []
    assert seg.flush() == []


def test_short_silence_held_until_window() -> None:
    seg = FixedWindowSegmenter(window_seconds=1.0)
    # 0.25s silence
    out = seg.push("a", 1, 16000, _pcm(4000, 0))
    assert out == []
    # another 0.75s → full 1s window
    out = seg.push("a", 2, 16000, _pcm(12000, 0))
    assert len(out) == 1
    assert len(out[0].pcm16_le) == 16000 * 2


def test_flush_emits_remainder() -> None:
    seg = FixedWindowSegmenter(window_seconds=2.0)
    seg.push("bob", 1, 16000, _pcm(8000, 100))  # 0.5s
    flushed = seg.flush()
    assert len(flushed) == 1
    assert flushed[0].participant_id == "bob"
    assert len(flushed[0].pcm16_le) == 16000  # 8000 samples * 2 bytes


def test_very_long_recording_emits_many_windows() -> None:
    """~1 hour of PCM at 16 kHz in 5s windows should emit 720 segments."""
    seg = FixedWindowSegmenter(window_seconds=5.0)
    # Feed in 10-second chunks to avoid one giant allocation in the test loop.
    emitted = 0
    seq = 0
    for _ in range(360):  # 360 * 10s = 3600s
        seq += 1
        # Use silence bytes (cheap) — length matters, not content
        chunk = b"\x00\x00" * (16000 * 10)
        emitted += len(seg.push("long", seq, 16000, chunk))
    emitted += len(seg.flush())
    assert emitted == 720
