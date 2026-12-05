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
