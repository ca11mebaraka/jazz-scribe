"""Deterministic mock ASR for fixtures and CI (no model download)."""

from __future__ import annotations

from jazz_scribe.segmenter import AudioSegment


class MockAsrEngine:
    """Maps participant id + segment length to stable fake Russian text."""

    name = "mock"
    model = "fixture-v1"

    def __init__(self, phrases: dict[str, list[str]] | None = None) -> None:
        self._phrases = phrases or {
            "alice": ["Привет коллеги", "Давайте обсудим сроки"],
            "bob": ["Согласен", "Возьму задачу на себя"],
        }
        self._counters: dict[str, int] = {}
        self._profile = "balanced"
        self.cpu_threads = 1

    def set_profile(self, profile: str) -> None:
        self._profile = profile
        # Mirror real profile→model mapping for honest asr_chunk fields in tests.
        self.model = {
            "fast": "small",
            "balanced": "large-v3-turbo",
            "quality": "large-v3-turbo",
        }.get(profile, "fixture-v1")

    def transcribe(self, segment: AudioSegment) -> str:
        pid = segment.participant_id
        idx = self._counters.get(pid, 0)
        self._counters[pid] = idx + 1
        phrases = self._phrases.get(pid) or self._phrases.get("*") or ["…"]
        base = phrases[idx % len(phrases)]
        # Include duration hint so empty vs non-empty audio differs in tests.
        duration_ms = int(len(segment.pcm16_le) / max(segment.sample_rate, 1) / 2 * 1000)
        if duration_ms <= 0:
            return ""
        return base
