"""Long meeting ids, mid-meeting language, twin names, empty audio, repeat selftest."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.asr.language_router import LanguageRoutingAsrEngine
from jazz_scribe.asr.polish import PolishOptions
from jazz_scribe.audio_io import wav_duration_seconds
from jazz_scribe.audio_path import tone_pcm
from jazz_scribe.llm import ProtocolBuilder, default_config
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.scribe_commands import ChatCommandsConfig
from jazz_scribe.selftest.offline import run_offline_eval
from jazz_scribe.session_id import sanitize_meeting_folder_name
from jazz_scribe.transport import encode_message, encode_pcm_frame


class _TagAsr:
    def __init__(self, name: str, text: str) -> None:
        self.name = name
        self.model = name
        self.cpu_threads = 1
        self.text = text

    def set_profile(self, profile: str) -> None:
        return None

    def transcribe(self, segment: object) -> str:
        return self.text


def _pipe(store: MeetingStore, asr: object) -> MeetingPipeline:
    return MeetingPipeline(
        store,
        asr,  # type: ignore[arg-type]
        window_seconds=0.5,
        async_asr=False,
        polish=PolishOptions(enabled=False),
        chat_commands=ChatCommandsConfig(allow="any"),
        chat_source="mock",
    )


def _pcm() -> bytes:
    return tone_pcm(16_000, 0.5)


def test_long_meeting_name_stays_idempotent_without_trailing_dot() -> None:
    raw = ("А" * 119) + ".хвост"
    once = sanitize_meeting_folder_name(raw)
    assert len(once) <= 120
    assert not once.endswith((".", " ", "-"))
    assert sanitize_meeting_folder_name(once) == once
    spaced = sanitize_meeting_folder_name("Ёлка " * 40)
    assert not spaced.endswith((".", " "))
    assert sanitize_meeting_folder_name(spaced) == spaced
    hyphen = sanitize_meeting_folder_name(("В" * 119) + "-ещё")
    assert not hyphen.endswith("-")
    assert sanitize_meeting_folder_name(hyphen) == hyphen


def test_language_switches_mid_meeting(tmp_path: Path) -> None:
    root = tmp_path / "Документы Jazz"
    store = MeetingStore(root, "смена языка")
    asr = LanguageRoutingAsrEngine(
        ru_engine=_TagAsr("gigaam", "реплика по-русски"),
        en_engine=_TagAsr("whisper", "line in english"),
        default_language="ru",
    )
    pipe = _pipe(store, asr)
    ts = "2026-12-07T09:00:00Z"
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": ts,
                "type": "participant_joined",
                "participant_id": "анна",
                "participant_name": "Анна",
                "detail": {"language": "ru"},
            },
        )
    )
    pcm = _pcm()
    pipe.handle_line(
        encode_pcm_frame(participant_id="анна", seq=1, sample_rate=16_000, pcm16_le=pcm)
    )
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": ts,
                "type": "participant_updated",
                "participant_id": "анна",
                "participant_name": "Анна",
                "detail": {"language": "en"},
            },
        )
    )
    pipe.handle_line(
        encode_pcm_frame(participant_id="анна", seq=2, sample_rate=16_000, pcm16_le=pcm)
    )
    pipe.finish()
    texts = [row["text"] for row in store.read_transcript_segments()]
    assert texts == ["реплика по-русски", "line in english"]


def test_two_participants_with_the_same_name_stay_distinct(tmp_path: Path) -> None:
    root = tmp_path / "Документы Jazz"
    store = MeetingStore(root, "две анны")

    class _ById(_TagAsr):
        def transcribe(self, segment: object) -> str:
            pid = getattr(segment, "participant_id", "")
            return "решили начать с первой" if pid == "a1" else "решили закончить со второй"

    pipe = _pipe(store, _ById("mock", ""))
    ts = "2026-12-07T09:10:00Z"
    for pid in ("a1", "a2"):
        pipe.handle_line(
            encode_message(
                "event",
                {
                    "ts": ts,
                    "type": "participant_joined",
                    "participant_id": pid,
                    "participant_name": "Анна",
                },
            )
        )
    pcm = _pcm()
    pipe.handle_line(encode_pcm_frame(participant_id="a1", seq=1, sample_rate=16_000, pcm16_le=pcm))
    pipe.handle_line(encode_pcm_frame(participant_id="a2", seq=2, sample_rate=16_000, pcm16_le=pcm))
    pipe.finish()
    people = store.read_participants_raw()
    assert [p["id"] for p in people] == ["a1", "a2"]
    assert [p["name"] for p in people] == ["Анна", "Анна"]
    texts = [row["text"] for row in store.read_transcript_segments()]
    assert texts == ["решили начать с первой", "решили закончить со второй"]
    protocol = ProtocolBuilder(default_config(provider="none")).build(
        transcript_lines=store.read_transcript_lines(),
        participants=people,
    )
    assert [p.name for p in protocol.participants] == ["Анна", "Анна"]
    blob = " ".join(d.text for d in protocol.decisions)
    assert "начать с первой" in blob
    assert "закончить со второй" in blob


def test_zero_length_audio_does_not_abort_the_meeting(tmp_path: Path) -> None:
    root = tmp_path / "Документы Jazz"
    store = MeetingStore(root, "тишина")
    pipe = _pipe(store, _TagAsr("mock", "после пустого кадра"))
    ts = "2026-12-07T09:20:00Z"
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": ts,
                "type": "participant_joined",
                "participant_id": "анна",
                "participant_name": "Анна",
            },
        )
    )
    pipe.handle_line(
        encode_pcm_frame(participant_id="анна", seq=1, sample_rate=16_000, pcm16_le=b"")
    )
    empty = root / "ноль.wav"
    empty.write_bytes(b"")
    assert wav_duration_seconds(empty) == 0.0
    pipe.handle_line(
        encode_pcm_frame(participant_id="анна", seq=2, sample_rate=16_000, pcm16_le=_pcm())
    )
    pipe.finish()
    texts = [row["text"] for row in store.read_transcript_segments()]
    assert texts == ["после пустого кадра"]


def test_selftest_offline_twice_on_the_same_folder(tmp_path: Path) -> None:
    out = tmp_path / "Документы Jazz" / "selftest подряд"
    codes = []
    for _ in range(2):
        report, code = run_offline_eval(
            corpus_id="smoke_ru",
            out_dir=out,
            use_perfect_hyp=True,
            asr_engine_name="mock",
        )
        codes.append(code)
        assert report.pass_
    assert codes == [0, 0]
    body = (out / "selftest-report.json").read_text(encoding="utf-8")
    assert '"pass": true' in body
    assert "sdk-key" not in body.lower()
