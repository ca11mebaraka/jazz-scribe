"""Round 17: packets shorter than the VAD frame must still close on silence."""

from __future__ import annotations

from jazz_scribe.segmenter import VadUtteranceSegmenter


def _chunk(ms: int, *, speech: bool, rate: int = 16_000) -> bytes:
    n = int(rate * ms / 1000)
    return (b"\x00\x40" if speech else b"\x00\x00") * n


def test_short_packets_close_after_a_long_silence() -> None:
    """20 ms frames are below the 30 ms analysis window and used to be dropped."""
    seg = VadUtteranceSegmenter(
        min_utterance_s=0.5,
        max_utterance_s=20.0,
        silence_ms=700,
        frame_ms=30,
        rms_threshold=0.01,
    )
    out: list = []
    seq = 1
    for _ in range(50):  # 1.0 s of speech
        out.extend(seg.push("a", seq, 16_000, _chunk(20, speech=True)))
        seq += 1
    for _ in range(50):  # 1.0 s of silence
        out.extend(seg.push("a", seq, 16_000, _chunk(20, speech=False)))
        seq += 1
    assert out
    assert seg._states["a"].buf == bytearray()
    dur = len(out[0].pcm16_le) / (2 * 16_000)
    assert 0.8 <= dur <= 2.0
