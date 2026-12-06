"""LanguageRoutingAsrEngine edges (RU tags, defaults, profile fan-out)."""

from __future__ import annotations

from jazz_scribe.asr.language_router import LanguageRoutingAsrEngine
from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.segmenter import AudioSegment


class _ProfileMock(MockAsrEngine):
    def __init__(self, *args, **kwargs) -> None:  # noqa: ANN002, ANN003
        super().__init__(*args, **kwargs)
        self.profiles: list[str] = []

    def set_profile(self, profile: str) -> None:
        self.profiles.append(profile)


def test_router_treats_ru_locale_tags_as_russian() -> None:
    ru = MockAsrEngine(phrases={"*": ["привет"]})
    en = MockAsrEngine(phrases={"*": ["hello"]})
    ru.name = "mock-ru"
    en.name = "mock-en"
    router = LanguageRoutingAsrEngine(
        ru_engine=ru,
        en_engine=en,
        language_by_participant={"a": "ru-RU", "b": "en-US"},
        default_language="en",
    )
    pcm = b"\x00\x01" * 800
    router.transcribe(AudioSegment("a", 0, 0, 16_000, pcm))
    assert router.last_language == "ru"
    assert router.last_engine_name == "mock-ru"
    router.transcribe(AudioSegment("unknown", 0, 0, 16_000, pcm))
    assert router.last_language == "en"
    assert router.last_engine_name == "mock-en"


def test_router_set_profile_and_set_participant_language() -> None:
    ru = _ProfileMock(phrases={"*": ["раз"]})
    en = _ProfileMock(phrases={"*": ["one"]})
    router = LanguageRoutingAsrEngine(ru_engine=ru, en_engine=en)
    router.set_profile("fast")
    assert ru.profiles == ["fast"]
    assert en.profiles == ["fast"]
    router.set_participant_language("p9", "en")
    pcm = b"\x00\x01" * 800
    router.transcribe(AudioSegment("p9", 0, 0, 16_000, pcm))
    assert router.last_language == "en"
