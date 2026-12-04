"""Simple fixed-window segmenter for M2 skeleton (VAD later)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class AudioSegment:
    participant_id: str
    seq_start: int
    seq_end: int
    sample_rate: int
    pcm16_le: bytes


class FixedWindowSegmenter:
    """Accumulate PCM and emit segments every ``window_seconds`` of audio."""

    def __init__(self, window_seconds: float = 2.0) -> None:
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        self.window_seconds = window_seconds
        self._buffers: dict[str, bytearray] = {}
        self._seq_start: dict[str, int] = {}
        self._last_seq: dict[str, int] = {}
        self._rates: dict[str, int] = {}

    def push(
        self, participant_id: str, seq: int, sample_rate: int, pcm16_le: bytes
    ) -> list[AudioSegment]:
        if participant_id not in self._buffers:
            self._buffers[participant_id] = bytearray()
            self._seq_start[participant_id] = seq
            self._rates[participant_id] = sample_rate
        buf = self._buffers[participant_id]
        buf.extend(pcm16_le)
        self._last_seq[participant_id] = seq
        self._rates[participant_id] = sample_rate

        bytes_per_sec = sample_rate * 2  # int16 mono
        threshold = int(self.window_seconds * bytes_per_sec)
        emitted: list[AudioSegment] = []
        while len(buf) >= threshold:
            chunk = bytes(buf[:threshold])
            del buf[:threshold]
            emitted.append(
                AudioSegment(
                    participant_id=participant_id,
                    seq_start=self._seq_start[participant_id],
                    seq_end=seq,
                    sample_rate=sample_rate,
                    pcm16_le=chunk,
                )
            )
            self._seq_start[participant_id] = seq
        return emitted

    def flush(self) -> list[AudioSegment]:
        emitted: list[AudioSegment] = []
        for participant_id, buf in list(self._buffers.items()):
            if not buf:
                continue
            emitted.append(
                AudioSegment(
                    participant_id=participant_id,
                    seq_start=self._seq_start[participant_id],
                    seq_end=self._last_seq[participant_id],
                    sample_rate=self._rates[participant_id],
                    pcm16_le=bytes(buf),
                )
            )
            buf.clear()
        return emitted
