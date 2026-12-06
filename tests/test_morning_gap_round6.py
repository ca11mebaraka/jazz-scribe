"""Device switch: a sample-rate change must not mix two PCM clocks."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.asr.polish import PolishOptions
from jazz_scribe.audio_path import tone_pcm
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.segmenter import AudioSegment, VadUtteranceSegmenter
from jazz_scribe.transport import encode_message, encode_pcm_frame


class _RecordingAsr(MockAsrEngine):
    def __init__(self, phrases: dict[str, list[str]]) -> None:
        super().__init__(phrases=phrases)
        self.seen: list[tuple[str, int, int]] = []

    def transcribe(self, segment: AudioSegment) -> str:
        self.seen.append(
            (segment.participant_id, int(segment.sample_rate), len(segment.pcm16_le))
        )
        return super().transcribe(segment)


def _pcm(pid: str, seq: int, rate: int, seconds: float) -> tuple[bytes, bytes]:
    pcm = tone_pcm(rate, seconds, amp=0.25)
    frame = encode_pcm_frame(
        participant_id=pid,
        seq=seq,
        sample_rate=rate,
        pcm16_le=pcm,
    )
    return frame, pcm


def test_rate_switch_does_not_mix_clocks(tmp_path: Path) -> None:
    root = tmp_path / "Документы Jazz"
    store = MeetingStore(root, "встреча утро")
    asr = _RecordingAsr(
        {
            "анна": ["первая на шестнадцати", "вторая на сорока восьми"],
            "борис": ["реплика бориса"],
        }
    )
    pipe = MeetingPipeline(
        store,
        asr,
        window_seconds=0.5,
        async_asr=False,
        polish=PolishOptions(enabled=False),
    )
    ts = "2026-12-07T07:20:00Z"
    for pid, name in (("анна", "Анна"), ("борис", "Борис")):
        pipe.handle_line(
            encode_message(
                "event",
                {
                    "ts": ts,
                    "type": "participant_joined",
                    "participant_id": pid,
                    "participant_name": name,
                },
            )
        )

    anna_16, pcm16 = _pcm("анна", 0, 16_000, 0.4)
    boris_16, pcm_boris = _pcm("борис", 0, 16_000, 0.2)
    anna_48, pcm48 = _pcm("анна", 1, 48_000, 0.5)
    pipe.handle_line(anna_16)
    pipe.handle_line(boris_16)
    pipe.handle_line(anna_48)
    pipe.finish()

    anna = [row for row in asr.seen if row[0] == "анна"]
    boris = [row for row in asr.seen if row[0] == "борис"]
    assert anna == [
        ("анна", 16_000, len(pcm16)),
        ("анна", 48_000, len(pcm48)),
    ]
    assert boris == [("борис", 16_000, len(pcm_boris))]
    texts = [row.get("text") for row in store.read_transcript_segments()]
    assert texts == [
        "первая на шестнадцати",
        "вторая на сорока восьми",
        "реплика бориса",
    ]


def test_vad_rate_switch_keeps_short_speech_at_the_old_rate() -> None:
    seg = VadUtteranceSegmenter(min_utterance_s=0.8, max_utterance_s=8.0, silence_ms=700)
    pcm16 = tone_pcm(16_000, 0.4, amp=0.25)
    pcm48 = tone_pcm(48_000, 0.5, amp=0.25)
    first = seg.push("анна", 0, 16_000, pcm16)
    assert first == []
    second = seg.push("анна", 1, 48_000, pcm48)
    rates = [(item.sample_rate, len(item.pcm16_le)) for item in second]
    assert (16_000, len(pcm16)) in rates
    assert all(
        item.sample_rate != 16_000 or item.pcm16_le == pcm16 for item in second
    )
    assert not any(
        item.sample_rate == 48_000 and pcm16 in item.pcm16_le for item in second
    )
