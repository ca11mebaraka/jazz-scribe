"""VAD utterance segmenter: flush on silence, force-split at max length."""

from __future__ import annotations

import array

from jazz_scribe.segmenter import VadUtteranceSegmenter


def _tone(sample_rate: int, seconds: float, amp: int = 4000) -> bytes:
    n = int(sample_rate * seconds)
    samples = array.array("h")
    for i in range(n):
        # Square-ish wave for stable RMS.
        samples.append(amp if (i // 40) % 2 == 0 else -amp)
    return samples.tobytes()


def _silence(sample_rate: int, seconds: float) -> bytes:
    return b"\x00\x00" * int(sample_rate * seconds)


def test_vad_emits_on_silence_after_speech() -> None:
    seg = VadUtteranceSegmenter(
        min_utterance_s=0.5,
        max_utterance_s=20.0,
        silence_ms=300,
        frame_ms=30,
        rms_threshold=0.01,
    )
    sr = 16_000
    out = []
    out.extend(seg.push("p1", 1, sr, _tone(sr, 1.2)))
    out.extend(seg.push("p1", 2, sr, _silence(sr, 0.5)))
    assert len(out) == 1
    dur = len(out[0].pcm16_le) / (2 * sr)
    assert dur >= 1.0


def test_vad_force_splits_long_speech() -> None:
    seg = VadUtteranceSegmenter(
        min_utterance_s=0.5,
        max_utterance_s=2.0,
        silence_ms=700,
        frame_ms=30,
        rms_threshold=0.01,
    )
    sr = 16_000
    out = seg.push("p1", 1, sr, _tone(sr, 4.5, amp=5000))
    assert len(out) >= 2
    for chunk in out:
        assert len(chunk.pcm16_le) / (2 * sr) <= 2.01


def test_vad_flush_emits_remainder() -> None:
    seg = VadUtteranceSegmenter(min_utterance_s=0.4, max_utterance_s=20.0, silence_ms=800)
    sr = 16_000
    assert seg.push("p1", 1, sr, _tone(sr, 0.9)) == []
    flushed = seg.flush()
    assert len(flushed) == 1


def test_vad_flush_keeps_short_backchannel_below_min() -> None:
    """Meeting end must not drop «Ок»/«Угу» that never got silence padding."""
    seg = VadUtteranceSegmenter(
        min_utterance_s=0.8,
        max_utterance_s=20.0,
        silence_ms=700,
        frame_ms=30,
        rms_threshold=0.01,
    )
    sr = 16_000
    assert seg.push("p1", 1, sr, _tone(sr, 0.35)) == []
    flushed = seg.flush()
    assert len(flushed) == 1
    dur = len(flushed[0].pcm16_le) / (2 * sr)
    assert 0.3 <= dur < 0.8


def test_short_pause_does_not_split_utterance() -> None:
    """Pauses shorter than silence_ms stay in one segment (meeting backchannels)."""
    seg = VadUtteranceSegmenter(
        min_utterance_s=0.4,
        max_utterance_s=20.0,
        silence_ms=700,
        frame_ms=30,
        rms_threshold=0.01,
    )
    sr = 16_000
    out: list = []
    out.extend(seg.push("p1", 1, sr, _tone(sr, 0.8)))
    out.extend(seg.push("p1", 2, sr, _silence(sr, 0.25)))  # short pause
    out.extend(seg.push("p1", 3, sr, _tone(sr, 0.6)))
    out.extend(seg.push("p1", 4, sr, _silence(sr, 0.9)))  # end
    assert len(out) == 1
    dur = len(out[0].pcm16_le) / (2 * sr)
    assert dur >= 1.4


def test_device_rate_change_flushes_old_buffer() -> None:
    """Capture device switch (16k→48k) must not mix rates in one segment."""
    seg = VadUtteranceSegmenter(
        min_utterance_s=0.4,
        max_utterance_s=20.0,
        silence_ms=700,
        frame_ms=30,
        rms_threshold=0.01,
    )
    out = []
    out.extend(seg.push("p1", 1, 16_000, _tone(16_000, 1.0)))
    # Device change mid-utterance.
    out.extend(seg.push("p1", 2, 48_000, _tone(48_000, 0.8)))
    out.extend(seg.push("p1", 3, 48_000, _silence(48_000, 0.9)))
    assert len(out) >= 2
    assert out[0].sample_rate == 16_000
    assert out[1].sample_rate == 48_000
    # No segment claims the wrong rate for its PCM density.
    for chunk in out:
        dur = len(chunk.pcm16_le) / (2 * chunk.sample_rate)
        assert dur >= 0.4
