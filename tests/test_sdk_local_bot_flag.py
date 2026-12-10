"""Learn bot_id from bridge locality flags when SDK sdkBot is null (#54)."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.transport import encode_message


def _pipe(tmp_path: Path) -> MeetingPipeline:
    store = MeetingStore(tmp_path, "sdk-bot-flag")
    return MeetingPipeline(
        store,
        build_asr_engine(AsrConfig(engine="mock", vad="energy")),
        window_seconds=0.5,
    )


def _join(pid: str, name: str, detail: dict) -> bytes:
    return encode_message(
        "event",
        {
            "ts": "2026-12-10T10:00:00Z",
            "type": "participant_joined",
            "participant_id": pid,
            "participant_name": name,
            "detail": detail,
        },
    )


def test_learn_bot_id_from_is_local_when_sdk_bot_null(tmp_path: Path) -> None:
    pipe = _pipe(tmp_path)
    assert pipe.commands.bot_id is None
    pipe.handle_line(
        _join(
            "local-1",
            "Протоколист (запись)",
            {
                "bot": True,
                "sdkBot": None,
                "scribeLocal": True,
                "isLocal": True,
                "local": True,
            },
        )
    )
    assert pipe.commands.bot_id == "local-1"


def test_learn_bot_id_from_is_local_alone(tmp_path: Path) -> None:
    pipe = _pipe(tmp_path)
    pipe.handle_line(
        _join(
            "local-2",
            "Someone",
            {"bot": True, "sdkBot": None, "isLocal": True},
        )
    )
    assert pipe.commands.bot_id == "local-2"


def test_remote_speaker_does_not_become_bot(tmp_path: Path) -> None:
    pipe = _pipe(tmp_path)
    pipe.handle_line(
        _join(
            "spk",
            "Спикер (самотест)",
            {
                "bot": None,
                "sdkBot": None,
                "scribeLocal": False,
                "isLocal": False,
                "local": False,
            },
        )
    )
    assert pipe.commands.bot_id is None


def test_disclosure_name_fallback_still_works(tmp_path: Path) -> None:
    pipe = _pipe(tmp_path)
    pipe.handle_line(
        _join(
            "by-name",
            "Протоколист (запись)",
            {"bot": None, "sdkBot": None, "isLocal": False},
        )
    )
    assert pipe.commands.bot_id == "by-name"
