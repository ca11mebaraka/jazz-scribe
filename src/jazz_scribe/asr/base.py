"""ASR engine protocol."""

from __future__ import annotations

from typing import Protocol

from jazz_scribe.segmenter import AudioSegment


class AsrEngine(Protocol):
    name: str
    model: str

    def transcribe(self, segment: AudioSegment) -> str:
        """Return transcript text for one audio segment."""
