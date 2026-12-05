"""Record-only ASR stub: capture continues; no live decode."""

from __future__ import annotations

from jazz_scribe.segmenter import AudioSegment


class RecordOnlyAsrEngine:
    """No-op engine for ``--asr none`` / record-then-transcribe workflows."""

    name = "none"
    model = "record-only"
    cpu_threads = 0

    def set_profile(self, profile: str) -> None:
        return None

    def transcribe(self, segment: AudioSegment) -> str:
        # Intentionally empty — pipeline should buffer PCM (deferred/record mode)
        # and decode later with a real engine.
        _ = segment
        return ""
