"""PCM segmenters: fixed windows (tests) and VAD utterance chunks (live)."""

from __future__ import annotations

import array
import math
from dataclasses import dataclass, field


@dataclass(slots=True)
class AudioSegment:
    participant_id: str
    seq_start: int
    seq_end: int
    sample_rate: int
    pcm16_le: bytes
    # Wall-clock when the utterance was captured/closed (not ASR flush time).
    # Used so deferred catch-up keeps timeline instead of clustering at finish().
    captured_at: str | None = None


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
        emitted: list[AudioSegment] = []
        if participant_id not in self._buffers:
            self._buffers[participant_id] = bytearray()
            self._seq_start[participant_id] = seq
            self._rates[participant_id] = sample_rate
        elif (
            self._buffers[participant_id]
            and self._rates.get(participant_id) != sample_rate
        ):
            # A headset/clock change must not glue 16 kHz bytes onto 48 kHz.
            buf = self._buffers[participant_id]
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
            self._seq_start[participant_id] = seq
            self._rates[participant_id] = sample_rate
        buf = self._buffers[participant_id]
        buf.extend(pcm16_le)
        self._last_seq[participant_id] = seq
        self._rates[participant_id] = sample_rate

        bytes_per_sec = sample_rate * 2  # int16 mono
        threshold = int(self.window_seconds * bytes_per_sec)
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


@dataclass
class _VadState:
    buf: bytearray
    seq_start: int
    last_seq: int
    sample_rate: int
    silence_samples: int = 0
    speech_seen: bool = False
    # Bytes shorter than one analysis frame. Dropping them made a 20 ms
    # device callback invisible: speech never started and silence never closed.
    carry: bytearray = field(default_factory=bytearray)


class VadUtteranceSegmenter:
    """Emit per-utterance PCM using energy VAD (target ~8–20 s speech chunks).

    Continuous speech is force-split at ``max_utterance_s``. A silence gap ends
    the utterance (including short backchannels above ``min_utterance_s``).
    """

    def __init__(
        self,
        *,
        min_utterance_s: float = 0.8,
        max_utterance_s: float = 20.0,
        silence_ms: int = 700,
        frame_ms: int = 30,
        rms_threshold: float = 0.01,
    ) -> None:
        if max_utterance_s <= 0 or min_utterance_s <= 0:
            raise ValueError("utterance bounds must be positive")
        if min_utterance_s > max_utterance_s:
            raise ValueError("min_utterance_s must be <= max_utterance_s")
        self.min_utterance_s = min_utterance_s
        self.max_utterance_s = max_utterance_s
        self.silence_ms = silence_ms
        self.frame_ms = frame_ms
        self.rms_threshold = rms_threshold
        self._states: dict[str, _VadState] = {}

    def _rms(self, pcm: bytes) -> float:
        if len(pcm) < 2:
            return 0.0
        samples = array.array("h")
        samples.frombytes(pcm[: len(pcm) - (len(pcm) % 2)])
        if not samples:
            return 0.0
        acc = 0.0
        for s in samples:
            acc += (s / 32768.0) ** 2
        return math.sqrt(acc / len(samples))

    def _emit(self, pid: str, st: _VadState, *, force: bool = False) -> AudioSegment | None:
        if not st.buf or not st.speech_seen:
            st.buf.clear()
            st.silence_samples = 0
            st.speech_seen = False
            return None
        duration_s = len(st.buf) / (2 * max(1, st.sample_rate))
        if not force and duration_s < self.min_utterance_s:
            st.buf.clear()
            st.silence_samples = 0
            st.speech_seen = False
            return None
        seg = AudioSegment(
            participant_id=pid,
            seq_start=st.seq_start,
            seq_end=st.last_seq,
            sample_rate=st.sample_rate,
            pcm16_le=bytes(st.buf),
        )
        st.buf.clear()
        st.silence_samples = 0
        st.speech_seen = False
        st.seq_start = st.last_seq
        return seg

    def push(
        self, participant_id: str, seq: int, sample_rate: int, pcm16_le: bytes
    ) -> list[AudioSegment]:
        emitted: list[AudioSegment] = []
        st = self._states.get(participant_id)
        if st is None:
            st = _VadState(
                buf=bytearray(),
                seq_start=seq,
                last_seq=seq,
                sample_rate=sample_rate,
            )
            self._states[participant_id] = st
        elif st.sample_rate != sample_rate and (st.buf or st.carry):
            # The partial frame is still the old rate. Keep it with that
            # utterance; do not parse those bytes at the new rate.
            if st.speech_seen and st.carry:
                st.buf.extend(st.carry)
            st.carry.clear()
            # A silence-only tail (speech_seen left set after an exact max
            # split) must not become its own segment.
            if st.buf and self._rms(bytes(st.buf)) < self.rms_threshold:
                st.buf.clear()
                st.silence_samples = 0
                st.speech_seen = False
            elif st.buf:
                seg = self._emit(participant_id, st, force=True)
                if seg is not None:
                    emitted.append(seg)
            st.sample_rate = sample_rate
            st.seq_start = seq
            st.speech_seen = False
            st.silence_samples = 0
        st.last_seq = seq
        st.sample_rate = sample_rate

        frame_bytes = max(2, int(sample_rate * self.frame_ms / 1000) * 2)
        silence_need = int(sample_rate * self.silence_ms / 1000)
        max_bytes = int(self.max_utterance_s * sample_rate * 2)

        # Stitch sub-frame packets (20 ms callback vs 30 ms analysis) before VAD.
        pending = bytes(st.carry) + bytes(pcm16_le or b"")
        st.carry.clear()
        offset = 0
        while offset + frame_bytes <= len(pending):
            frame = pending[offset : offset + frame_bytes]
            offset += frame_bytes
            is_speech = self._rms(frame) >= self.rms_threshold
            if is_speech:
                if not st.speech_seen and not st.buf:
                    st.seq_start = seq
                st.speech_seen = True
                st.silence_samples = 0
                st.buf.extend(frame)
            else:
                if st.speech_seen:
                    st.buf.extend(frame)
                    st.silence_samples += frame_bytes // 2
                    if st.silence_samples >= silence_need:
                        seg = self._emit(participant_id, st)
                        if seg is not None:
                            emitted.append(seg)
                # else: leading silence — ignore
            while len(st.buf) >= max_bytes:
                # Force-split long continuous speech at max_utterance_s.
                chunk = bytes(st.buf[:max_bytes])
                del st.buf[:max_bytes]
                emitted.append(
                    AudioSegment(
                        participant_id=participant_id,
                        seq_start=st.seq_start,
                        seq_end=seq,
                        sample_rate=sample_rate,
                        pcm16_le=chunk,
                    )
                )
                st.seq_start = seq
                st.silence_samples = 0
                # Keep speech_seen True if remainder still has audio.
                st.speech_seen = bool(st.buf)

        rem = pending[offset:]
        if rem:
            st.carry.extend(rem)
        # An exact max window can end mid-frame. Count that tail so the
        # split still happens in this push, at the current sample rate.
        if st.speech_seen and st.carry and len(st.buf) + len(st.carry) >= max_bytes:
            st.buf.extend(st.carry)
            st.carry.clear()
            while len(st.buf) >= max_bytes:
                chunk = bytes(st.buf[:max_bytes])
                del st.buf[:max_bytes]
                emitted.append(
                    AudioSegment(
                        participant_id=participant_id,
                        seq_start=st.seq_start,
                        seq_end=seq,
                        sample_rate=sample_rate,
                        pcm16_le=chunk,
                    )
                )
                st.seq_start = seq
                st.silence_samples = 0
                st.speech_seen = bool(st.buf)
        return emitted

    def flush(self) -> list[AudioSegment]:
        emitted: list[AudioSegment] = []
        for pid, st in list(self._states.items()):
            # Force: meeting end / leave must keep short backchannels ("Ок", "Угу")
            # that never reached silence_ms padding above min_utterance_s.
            if st.carry and (
                st.speech_seen or self._rms(bytes(st.carry)) >= self.rms_threshold
            ):
                st.buf.extend(st.carry)
                st.speech_seen = True
            st.carry.clear()
            seg = self._emit(pid, st, force=True)
            if seg is not None:
                emitted.append(seg)
        return emitted
