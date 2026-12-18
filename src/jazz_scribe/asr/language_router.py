"""Route ASR to RU (GigaAM) or EN (Whisper) by participant language / script."""

from __future__ import annotations

from jazz_scribe.asr.base import AsrEngine
from jazz_scribe.segmenter import AudioSegment


def _is_ru_tag(language: str | None) -> bool:
    lang = (language or "ru").strip().lower()
    return lang == "ru" or lang.startswith("ru-") or lang.startswith("ru_")


class LanguageRoutingAsrEngine:
    """Switch engines per utterance for mixed RU+EN meetings.

    Language is resolved from (in order):
    1. ``language_by_participant[participant_id]``
    2. ``default_language``
    """

    name = "language_router"

    def __init__(
        self,
        *,
        ru_engine: AsrEngine,
        en_engine: AsrEngine,
        language_by_participant: dict[str, str] | None = None,
        default_language: str = "ru",
    ) -> None:
        self._ru = ru_engine
        self._en = en_engine
        self._by_participant = dict(language_by_participant or {})
        self._default = default_language
        self.last_engine_name: str | None = None
        self.last_language: str | None = None
        # Surface a representative model for run_meta / CLI.
        self.model = getattr(ru_engine, "model", None) or getattr(en_engine, "model", None)
        self.cpu_threads = getattr(en_engine, "cpu_threads", None) or getattr(
            ru_engine, "cpu_threads", None
        )

    def set_participant_language(self, participant_id: str, language: str) -> None:
        self._by_participant[participant_id] = language

    def set_profile(self, profile: str) -> None:
        for eng in (self._ru, self._en):
            setter = getattr(eng, "set_profile", None)
            if callable(setter):
                setter(profile)
        # Prefer RU model for run_meta when both engines expose one (product default).
        self.model = getattr(self._ru, "model", None) or getattr(self._en, "model", self.model)
        self.cpu_threads = getattr(self._en, "cpu_threads", None) or getattr(
            self._ru, "cpu_threads", self.cpu_threads
        )

    def _pick(self, participant_id: str) -> tuple[AsrEngine, str]:
        lang = self._by_participant.get(participant_id) or self._default
        if _is_ru_tag(lang):
            return self._ru, "ru"
        return self._en, "en"

    def transcribe(self, segment: AudioSegment) -> str:
        engine, lang = self._pick(segment.participant_id)
        self.last_language = lang
        self.last_engine_name = getattr(engine, "name", None)
        self.model = getattr(engine, "model", self.model)
        return engine.transcribe(segment)
