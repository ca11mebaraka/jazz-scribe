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


def _silence(rate: int, seconds: float) -> bytes:
    return tone_pcm(rate, seconds, amp=0.0)


def test_vad_rate_switch_keeps_short_speech_at_the_old_rate() -> None:
    seg = VadUtteranceSegmenter(min_utterance_s=0.8, max_utterance_s=8.0, silence_ms=200)
    pcm16 = tone_pcm(16_000, 0.4, amp=0.25)
    pcm48 = tone_pcm(48_000, 0.9, amp=0.25)
    boris_a = tone_pcm(16_000, 0.4, amp=0.25)
    boris_b = tone_pcm(16_000, 0.6, amp=0.25)
    assert seg.push("анна", 0, 16_000, pcm16) == []
    assert seg.push("борис", 1, 16_000, boris_a) == []
    switched = seg.push("анна", 2, 48_000, pcm48)
    assert ("анна", 16_000, len(pcm16)) == (
        switched[0].participant_id,
        switched[0].sample_rate,
        len(switched[0].pcm16_le),
    )
    assert switched[0].pcm16_le == pcm16
    assert all(item.participant_id != "борис" for item in switched)
    closed = seg.push("анна", 3, 48_000, _silence(48_000, 0.4))
    anna48 = [item for item in closed if item.participant_id == "анна"]
    assert anna48
    assert all(item.sample_rate == 48_000 for item in anna48)
    assert all(pcm16 not in item.pcm16_le for item in anna48)
    boris = seg.push("борис", 4, 16_000, boris_b)
    boris += seg.push("борис", 5, 16_000, _silence(16_000, 0.4))
    boris_pcm = b"".join(item.pcm16_le for item in boris if item.participant_id == "борис")
    assert len(boris_pcm) > int(0.95 * 16_000 * 2)


def test_vad_exact_split_silence_is_not_a_rate_change_utterance() -> None:
    seg = VadUtteranceSegmenter(min_utterance_s=0.8, max_utterance_s=1.0, silence_ms=700)
    tone = tone_pcm(16_000, 1.0, amp=0.25)
    gap = _silence(16_000, 0.4)
    speech = seg.push("анна", 0, 16_000, tone)
    assert speech
    assert all(item.sample_rate == 16_000 for item in speech)
    assert seg.push("анна", 1, 16_000, gap) == []
    switched = seg.push("анна", 2, 48_000, tone_pcm(48_000, 0.3, amp=0.25))
    assert all(item.pcm16_le != gap for item in switched)
    assert all(item.sample_rate != 16_000 or max(item.pcm16_le) != 0 for item in switched)
