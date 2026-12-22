"""Meeting pipeline: events + PCM → VAD segments → backlog ASR queue → transcript."""

from __future__ import annotations

import json
import logging
import os
import queue
import re
import statistics
import sys
import threading
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from jazz_scribe.asr.base import AsrEngine
from jazz_scribe.asr.polish import PolishOptions, polish_asr_text
from jazz_scribe.asr.runtime_memory import (
    CHAT_ID_CAP,
    METRICS_SCHEMA_VERSION,
    RTF_SAMPLE_CAP,
    capped_deque,
    env_release_every,
    env_rss_poll_interval_ms,
    env_rss_tree_enabled,
    percentile_nearest_rank,
    release_asr_caches,
    rss_mb,
    sample_rss_tree,
    trim_set,
)
from jazz_scribe.chat_store import chat_record_from_event_detail
from jazz_scribe.cpuinfo import physical_cpu_count
from jazz_scribe.display_name import (
    canonical_bot_base_name,
    format_mode_display_name,
    mode_in_name_enabled,
    prefix_chat_text,
    strip_mode_prefix,
)
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.roster import Roster
from jazz_scribe.scribe_commands import ChatCommandsConfig, ScribeCommandHandler
from jazz_scribe.segmenter import AudioSegment, FixedWindowSegmenter, VadUtteranceSegmenter
from jazz_scribe.transport import (
    CONTROL_CHAT_SEND,
    CONTROL_LEAVE_ROOM,
    CONTROL_SET_DISPLAY_NAME,
    CONTROL_SET_PCM_CAPTURE,
    FramingError,
    decode_message,
    decode_pcm_payload,
    encode_control,
)
from jazz_scribe.types import EventType, MeetingEvent, TranscriptSegment

_LOG = logging.getLogger(__name__)

RecordingState = str  # recording | paused | leaving | left


def _console(msg: str) -> None:
    """Print without crashing on Windows cp1252/cp866 consoles (emoji / RU names)."""
    stream = sys.stdout
    encoding = getattr(stream, "encoding", None) or "utf-8"
    enc = encoding.casefold().replace("-", "")
    if enc.startswith("utf"):
        print(msg, flush=True)
        return
    try:
        safe = msg.encode(encoding, errors="replace").decode(encoding, errors="replace")
    except (LookupError, ValueError):
        safe = msg.encode("ascii", errors="replace").decode("ascii")
    print(safe, flush=True)


_CHAT_EVENT_TYPES = frozenset(
    {
        EventType.CHAT_MESSAGE.value,
        EventType.CHAT_MESSAGE_EDITED.value,
        EventType.CHAT_MESSAGE_DELETED.value,
        EventType.SCRIBE_REPLY.value,
    }
)


def _utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_iso_utc(ts: str) -> datetime | None:
    raw = (ts or "").strip()
    if not raw:
        return None
    try:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        return datetime.fromisoformat(raw)
    except ValueError:
        return None


def _iso_add_seconds(ts: str, seconds: float) -> str:
    """Return ISO-Z timestamp ``ts + seconds`` (second resolution)."""
    base = _parse_iso_utc(ts)
    if base is None:
        return ts
    end = base + timedelta(seconds=max(0.0, float(seconds)))
    if end.tzinfo is None:
        end = end.replace(tzinfo=UTC)
    return end.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _normalize_echo_body(body: str) -> str:
    return " ".join((body or "").casefold().split())


_ECHO_TOKEN_RE = re.compile(r"\w+", re.UNICODE)
# Fuzzy copy only for substantive replicas. Exact #258 match stays (≥15 chars).
# Field long copies: 14–65 tokens, length ratio 0.93–1.0, Jaccard 0.75–1.0.
# Short 4–9 token echoes (#268): stricter Jaccard ≥ 0.90 so a live reply
# with an extra word (Jaccard ~0.78–0.83) stays. Fragments under 4 tokens
# stay ungated by the fuzzy path.
_ECHO_JACCARD_MIN = 0.80
_ECHO_LEN_RATIO_MIN = 0.85
_ECHO_FUZZY_MIN_TOKENS = 10
_ECHO_SHORT_MIN_TOKENS = 4
_ECHO_SHORT_MAX_TOKENS = 9
_ECHO_SHORT_JACCARD_MIN = 0.90


def _echo_tokens(norm: str) -> frozenset[str]:
    return frozenset(_ECHO_TOKEN_RE.findall(norm))


def _echo_token_jaccard(left_tokens: frozenset[str], right_tokens: frozenset[str]) -> float:
    if not left_tokens or not right_tokens:
        return 0.0
    inter = len(left_tokens & right_tokens)
    if inter == 0:
        return 0.0
    union = len(left_tokens | right_tokens)
    return inter / union


def _echo_len_ratio_ok(left_tokens: frozenset[str], right_tokens: frozenset[str]) -> bool:
    shorter = min(len(left_tokens), len(right_tokens))
    longer = max(len(left_tokens), len(right_tokens))
    if longer == 0:
        return False
    return (shorter / longer) >= _ECHO_LEN_RATIO_MIN


def _echo_in_short_band(norm: str) -> bool:
    n_tokens = len(_echo_tokens(norm))
    return _ECHO_SHORT_MIN_TOKENS <= n_tokens <= _ECHO_SHORT_MAX_TOKENS


def _echo_bodies_match(left: str, right: str) -> bool:
    """True when two normalized bodies are the same utterance or a fuzzy copy.

    Exact equality covers the original #258 gate. Long fuzzy match applies
    when both sides have at least 10 word tokens, length ratio ≥ 0.85, and
    token Jaccard ≥ 0.80. Short fuzzy match (#268) applies when both sides
    have 4–9 tokens, length ratio ≥ 0.85, and Jaccard ≥ 0.90. Copies with
    an extra word (Jaccard ~0.78–0.83) stay. Short affirmations never reach
    this helper (``_ECHO_MIN_CHARS``).
    """
    if not left or not right:
        return False
    if left == right:
        return True
    left_tokens = _echo_tokens(left)
    right_tokens = _echo_tokens(right)
    if not _echo_len_ratio_ok(left_tokens, right_tokens):
        return False
    jaccard = _echo_token_jaccard(left_tokens, right_tokens)
    left_n = len(left_tokens)
    right_n = len(right_tokens)
    if left_n >= _ECHO_FUZZY_MIN_TOKENS and right_n >= _ECHO_FUZZY_MIN_TOKENS:
        return jaccard >= _ECHO_JACCARD_MIN
    if (
        _ECHO_SHORT_MIN_TOKENS <= left_n <= _ECHO_SHORT_MAX_TOKENS
        and _ECHO_SHORT_MIN_TOKENS <= right_n <= _ECHO_SHORT_MAX_TOKENS
    ):
        return jaccard >= _ECHO_SHORT_JACCARD_MIN
    return False


def _echo_anchor_epoch(captured_at: str | None) -> float:
    """Wall-clock capture epoch for echo window; monotonic only if missing/unparseable.

    Deferred catch-up can flush hours-apart segments in one burst: keying the
    window on ASR flush monotonic time would false-suppress legitimate repeats.
    """
    parsed = _parse_iso_utc(captured_at) if captured_at else None
    if parsed is not None:
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.timestamp()
    return time.monotonic()


# Cross-speaker echo: only gate substantive phrases (short affirmations are common).
_ECHO_MIN_CHARS = 15
_ECHO_WINDOW_SECONDS = 2.0
# Short-band copies may close several seconds apart while audio still overlaps.
_ECHO_SHORT_OVERLAP_MIN = 0.5
_ECHO_REMEMBER_SECONDS = 20.0
_PCM_SILENCE_DEFAULT_SECONDS = 30.0


def _echo_interval_overlap(
    start_a: float, duration_a: float, start_b: float, duration_b: float
) -> float:
    end_a = start_a + max(0.0, duration_a)
    end_b = start_b + max(0.0, duration_b)
    return max(0.0, min(end_a, end_b) - max(start_a, start_b))


class MeetingPipeline:
    def __init__(
        self,
        store: MeetingStore,
        asr: AsrEngine,
        *,
        window_seconds: float = 20.0,
        names: dict[str, str] | None = None,
        asr_profile: str = "balanced",
        lag_downgrade_seconds: float = 8.0,
        segment_mode: str = "fixed",
        async_asr: bool = False,
        chat_commands: ChatCommandsConfig | None = None,
        control_sender: Callable[[bytes], int] | None = None,
        chat_source: str = "unavailable",
        polish: PolishOptions | None = None,
        max_queued_audio_seconds: float = 300.0,
        asr_timeout_seconds: float | None = None,
        auto_defer_asr: bool | None = None,
    ) -> None:
        self.store = store
        self.asr = asr
        self.polish = polish if polish is not None else PolishOptions(enabled=True)
        self.roster = Roster(store)
        self.segment_mode = segment_mode
        if segment_mode == "fixed":
            self.segmenter: FixedWindowSegmenter | VadUtteranceSegmenter = FixedWindowSegmenter(
                window_seconds=window_seconds
            )
        else:
            # window_seconds acts as max utterance length for live VAD mode.
            self.segmenter = VadUtteranceSegmenter(
                min_utterance_s=0.8,
                max_utterance_s=max(8.0, window_seconds),
                silence_ms=700,
            )
        self._names = names or {}
        self._ended = False
        self.recording_state: RecordingState = "recording"
        # live = transcribe as segments arrive; deferred = keep PCM, decode on finish;
        # record = PCM only (no ASR / no catch-up) for offline decode later.
        asr_name = str(getattr(asr, "name", "") or "").lower()
        self.asr_mode: str = "record" if asr_name in {"none", "record", "record-only"} else "live"
        self._record_wavs: dict[str, Any] = {}
        self._catchup_on_finish = self.asr_mode != "record"
        from jazz_scribe.watchdog import timeout_from_env

        self.asr_timeout_seconds = (
            float(asr_timeout_seconds)
            if asr_timeout_seconds is not None
            else timeout_from_env("JAZZ_ASR_TIMEOUT_SECONDS", 120.0)
        )
        if auto_defer_asr is None:
            from jazz_scribe.live_alerts import auto_defer_enabled

            self.auto_defer_asr = auto_defer_enabled()
        else:
            self.auto_defer_asr = bool(auto_defer_asr)
        self._deferred_segments: list[AudioSegment] = []
        # Parallel to _deferred_segments: on-disk WAV after RAM PCM is released,
        # plus audio duration for queue accounting when PCM bytes are empty.
        self._deferred_wav_paths: list[Path | None] = []
        self._deferred_audio_seconds: list[float] = []
        self._deferred_catchup_done = False
        self._asr_timeout_count = 0
        self._started_mono = time.monotonic()
        self.chat_source = chat_source
        self.commands = ScribeCommandHandler(chat_commands or ChatCommandsConfig())
        self._control_sender = control_sender
        self._disclosure_sent = False
        from jazz_scribe.scribe_commands import DEFAULT_DISCLOSURE, disclosure_with_any_warning

        cfg = chat_commands or ChatCommandsConfig()
        self.disclosure_message = getattr(
            cfg, "disclosure_message", None
        ) or disclosure_with_any_warning(allow=cfg.allow, base=DEFAULT_DISCLOSURE)
        # Base name without 🔴/⏸ — used for ACL / bot-self; roster may show prefixed form.
        self.bot_base_name = strip_mode_prefix(cfg.bot_display_name) or cfg.bot_display_name
        self.mode_in_name = mode_in_name_enabled()
        self.asr_profile = asr_profile
        self.lag_downgrade_seconds = lag_downgrade_seconds
        # Soft cap on backlog audio seconds; <=0 = unbounded. Overflow drops oldest.
        self.max_queued_audio_seconds = float(max_queued_audio_seconds)
        self._segment_count = 0
        self._asr_error_count = 0
        self._last_flush_mono: float | None = None
        # Bounded: unbounded RTF history was a steady RSS leak on long meetings.
        self._rtf_samples = capped_deque(RTF_SAMPLE_CAP)
        self._latency_ms_samples = capped_deque(RTF_SAMPLE_CAP)
        self._max_queue_lag = 0.0
        self._lost_audio_seconds = 0.0  # post-finish PCM + overflow drops
        self._overflow_drop_count = 0
        self._last_overflow_console_mono = 0.0
        self._cpu_threads = getattr(asr, "cpu_threads", None) or physical_cpu_count()
        self._queued_audio_seconds = 0.0
        self._queue_depth = 0
        self._max_queue_depth = 0
        self._pending_profile: str | None = None
        # Dedupe SDK echo: messageSent + messageReceived share the same message_id.
        # Seed from store so process resume does not re-fire /scribe on replay.
        self._seen_chat_message_ids: set[str] = store.known_chat_message_ids()
        trim_set(self._seen_chat_message_ids, maxlen=CHAT_ID_CAP)
        self._release_every = env_release_every()
        self._window_seconds = float(window_seconds)
        self._peak_rss_mb: float | None = rss_mb()
        self._rss_before_mb: float | None = self._peak_rss_mb
        self._child_root_pids: set[int] = set()
        self._peak_rss_bridge_mb: float | None = None
        self._peak_rss_tree_mb: float | None = None
        self._rss_tree_mb: float | None = None
        self._rss_sample_count = 0
        self._rss_probe_skipped = 0
        self._rss_probe = "unavailable"
        self._rss_poll_interval_ms = env_rss_poll_interval_ms()
        self._rss_tree_enabled = env_rss_tree_enabled()
        self._last_lag_alert_mono = 0.0
        self._last_alert_codes: set[str] = set()
        # Skip identical consecutive transcript lines (reconnect PCM double-fire).
        self._last_transcript_key: tuple[str, str] | None = None
        # Cross-speaker echo gate: (ts, participant_id, norm_body, rms, duration_s).
        self._recent_echo_keys: list[tuple[float, str, str, float, float]] = []
        self._echo_suppressed_count = 0
        # PCM / pcm_stats liveness (watchdog after profile switch / host sleep).
        self._last_pcm_activity_mono: float | None = None
        self._pcm_ever_seen = False
        self._pcm_silence_alert_mono = 0.0
        self._pcm_silence_recoveries = 0
        try:
            self._pcm_silence_seconds = float(
                os.environ.get(
                    "JAZZ_PCM_SILENCE_SECONDS", str(_PCM_SILENCE_DEFAULT_SECONDS)
                )
            )
        except ValueError:
            self._pcm_silence_seconds = _PCM_SILENCE_DEFAULT_SECONDS
        self._lock = threading.Lock()
        # Serialize engine.transcribe so a watchdog-abandoned hang cannot race
        # the next segment on non-thread-safe ASR backends.
        self._asr_engine_lock = threading.Lock()
        self._asr_worker_abandoned = False
        self._async = async_asr
        self._rss_stop = threading.Event()
        self._rss_poller: threading.Thread | None = None
        # Queue items: (segment, enqueued_mono, audio_seconds) or None sentinel.
        self._q: queue.Queue[tuple[AudioSegment, float, float] | None] = queue.Queue()
        self._worker: threading.Thread | None = None
        self._note_rss_sample()
        if self._async:
            self._worker = threading.Thread(
                target=self._worker_loop, name="asr-worker", daemon=True
            )
            self._worker.start()
            self._rss_poller = threading.Thread(
                target=self._rss_poll_loop, name="rss-poller", daemon=True
            )
            self._rss_poller.start()

    def set_control_sender(self, sender: Callable[[bytes], int] | None) -> None:
        self._control_sender = sender

    def _merge_participant_into_polish(self, display_name: str) -> None:
        """Keep post-ASR glossary in sync when roster grows mid-meeting."""
        name = (display_name or "").strip()
        if not name or not self.polish.enabled or not self.polish.glossary:
            return
        from dataclasses import replace

        from jazz_scribe.asr.glossary_names import ParticipantName, participants_to_pack
        from jazz_scribe.asr.glossary_packs import merge_packs, pack_to_exact_map

        pack = participants_to_pack([ParticipantName(canon=name)])
        if not pack.entries:
            return
        term_map = dict(self.polish.term_map or {})
        term_map.update(pack_to_exact_map(pack))
        gloss_pack = (
            merge_packs([self.polish.glossary_pack, pack])
            if self.polish.glossary_pack is not None
            else pack
        )
        self.polish = replace(
            self.polish,
            term_map=term_map,
            glossary_pack=gloss_pack,
            glossary=True,
        )

    def send_control(self, data: bytes) -> int:
        if self._control_sender is None:
            return 0
        try:
            return int(self._control_sender(data))
        except Exception as exc:  # noqa: BLE001
            _LOG.debug("control send failed: %s", exc)
            return 0

    def handle_line(self, line: bytes | str) -> None:
        try:
            msg_type, payload = decode_message(line)
        except FramingError as exc:
            # Empty / broken / oversized-junk frames must not kill recording.
            _LOG.info("ignoring bad IPC frame: %s", exc)
            return
        except (UnicodeError, ValueError, TypeError) as exc:
            _LOG.info("ignoring undecodable IPC frame: %s", exc)
            return
        # A full disk or a dropped share must not tear down the bridge socket.
        try:
            if msg_type == "event":
                self.handle_event_payload(payload)
            elif msg_type == "pcm_frame":
                self.handle_pcm_payload(payload)
            elif msg_type == "shutdown":
                self.finish()
            elif msg_type == "control":
                # control is python→bridge; ignore if echoed/misdirected.
                _LOG.debug("ignoring inbound control on pipeline (python→bridge only)")
                return
            else:
                # Forward-compat: unknown envelope types must not crash ingest.
                _LOG.info("ignoring unknown IPC message type: %s", msg_type)
                return
        except OSError as exc:
            self._note_disk_write_failure(exc, path=str(self.store.path))

    def _dedupe_chat_message(self, event: MeetingEvent) -> MeetingEvent | None:
        """Normalize chat event; return None when duplicate message_id."""
        event = self._normalize_chat_message_event(event)
        mid = str(event.detail.get("message_id") or "")
        if mid and mid in self._seen_chat_message_ids:
            # SDK often emits messageSent (name=null) then messageReceived (named)
            # for the bot's own reply — keep the first enriched event only.
            return None
        if mid:
            self._seen_chat_message_ids.add(mid)
            trim_set(self._seen_chat_message_ids, maxlen=CHAT_ID_CAP)
        return event

    def _surface_bridge_status(self, event: MeetingEvent) -> None:
        if event.type != "bridge_status":
            return
        phase = str((event.detail or {}).get("phase") or "")
        if phase == "pcm_stats":
            self._note_pcm_activity(source="pcm_stats")
            return
        if phase not in {"display_name_set", "display_name_failed"}:
            return
        ok = (event.detail or {}).get("ok")
        reason = (event.detail or {}).get("reason") or (event.detail or {}).get("message")
        _console(f"[scribe] display_name {phase}: ok={ok} reason={reason}")

    def _note_pcm_activity(self, *, source: str) -> None:
        with self._lock:
            self._last_pcm_activity_mono = time.monotonic()
            self._pcm_ever_seen = True
        # source kept for future metrics; silence clears on any activity.
        _ = source

    def _remember_echo_key(
        self,
        participant_id: str,
        body: str,
        *,
        rms: float,
        captured_at: str | None = None,
        duration_s: float = 0.0,
    ) -> None:
        norm = _normalize_echo_body(body)
        if len(norm) < _ECHO_MIN_CHARS:
            return
        now = _echo_anchor_epoch(captured_at)
        cutoff = now - _ECHO_REMEMBER_SECONDS
        self._recent_echo_keys = [
            row for row in self._recent_echo_keys if row[0] >= cutoff
        ]
        self._recent_echo_keys.append(
            (now, participant_id, norm, float(rms), float(duration_s))
        )

    def _is_cross_speaker_echo(
        self,
        participant_id: str,
        body: str,
        *,
        rms: float,
        captured_at: str | None = None,
        duration_s: float = 0.0,
    ) -> bool:
        """Drop acoustic echo: same or fuzzy-copied text, other speaker, short window.

        Window is wall-clock ``captured_at`` (not ASR flush monotonic), so
        deferred catch-up of hours-apart identical phrases is not suppressed.
        Match is exact normalized text, a long comparable-length token Jaccard
        (≥10 tokens, ≥0.80), or a short 4–9 token copy with Jaccard ≥ 0.90.
        Long and exact copies still use the ~2 s ``captured_at`` window.
        Short-band copies also match when segment intervals overlap ≥ 0.5 s,
        because field copies can close several seconds apart.
        ``participant_id`` must already be the roster canonical id so aliases of
        one person after overlap-merge are not compared as different speakers.
        Pure first-wins: once a copy is written, later cross-speaker duplicates
        in the window are suppressed (including a louder late arrival). Choosing
        max-RMS would require delaying the write; ASR order is non-deterministic
        in the field, so first-wins avoids dual attribution (#254 / Dot review).
        RMS stays unused as a takeover/gate signal: similar-level same-room
        copies exist, and the short-band Jaccard already protects live replies.
        Same-speaker consecutive dedupe remains via ``_last_transcript_key``.
        """
        _ = rms  # kept for call-site / future metrics; not used for takeover
        norm = _normalize_echo_body(body)
        if len(norm) < _ECHO_MIN_CHARS:
            return False
        now = _echo_anchor_epoch(captured_at)
        cutoff = now - _ECHO_REMEMBER_SECONDS
        self._recent_echo_keys = [
            row for row in self._recent_echo_keys if row[0] >= cutoff
        ]
        short_band = _echo_in_short_band(norm)
        for other_ts, other_pid, other_norm, _other_rms, other_dur in self._recent_echo_keys:
            if other_pid == participant_id:
                continue
            if not _echo_bodies_match(other_norm, norm):
                continue
            dt = abs(other_ts - now)
            if dt <= _ECHO_WINDOW_SECONDS:
                return True
            if short_band and _echo_in_short_band(other_norm):
                overlap = _echo_interval_overlap(other_ts, other_dur, now, duration_s)
                if overlap >= _ECHO_SHORT_OVERLAP_MIN:
                    return True
        return False

    def _canonical_speaker(self, session_id: str) -> tuple[str, str]:
        """Map reconnect aliases to the roster canonical id / display name."""
        canon = self.roster.resolve_canonical_id(session_id) or session_id
        name = (
            self.roster.canonical_name(session_id)
            or self._names.get(session_id)
            or self._names.get(canon)
            or canon
        )
        return canon, name

    def _active_remote_participant_count(self) -> int:
        bot = self.commands.bot_id
        n = 0
        for p in self.roster.participants:
            if p.left_at:
                continue
            if bot and p.id == bot:
                continue
            n += 1
        return n

    def _maybe_pcm_silence_watchdog(self) -> None:
        """Alert (+ nudge bridge resume) when PCM/pcm_stats go quiet mid-meeting."""
        if self._ended or self.recording_state in {"paused", "leaving", "left"}:
            return
        threshold = float(self._pcm_silence_seconds)
        if threshold <= 0:
            return
        with self._lock:
            last = self._last_pcm_activity_mono
            ever = self._pcm_ever_seen
            last_alert = self._pcm_silence_alert_mono
        if not ever or last is None:
            return
        if self._active_remote_participant_count() <= 0:
            return
        now = time.monotonic()
        silence = now - last
        if silence < threshold:
            return
        # Throttle alerts (same silence episode → once per threshold window).
        if now - last_alert < threshold:
            return
        with self._lock:
            self._pcm_silence_alert_mono = now
            self._pcm_silence_recoveries += 1
            recoveries = self._pcm_silence_recoveries
        _console(
            f"[scribe] [warn] pcm_silence: нет PCM/pcm_stats {silence:.0f} с "
            f"(порог {threshold:.0f} с); попытка resume AudioContext / re-attach"
        )
        self.store.append_event(
            MeetingEvent(
                ts=_utc_now(),
                type="bridge_status",
                detail={
                    "phase": "pcm_silence",
                    "silence_seconds": round(silence, 1),
                    "threshold_seconds": threshold,
                    "recovery_attempt": recoveries,
                    "asr_mode": self.asr_mode,
                    "asr_profile": self.asr_profile,
                },
            )
        )
        # Nudge bridge: set_pcm_capture(true) resumes AudioContext / requeues tracks.
        try:
            self.send_control(encode_control(CONTROL_SET_PCM_CAPTURE, enabled=True))
        except Exception:  # noqa: BLE001 — watchdog must not kill the session
            _LOG.debug("pcm silence resume control failed", exc_info=True)

    def _route_event_storage(self, event: MeetingEvent) -> None:
        if event.type in {
            EventType.PARTICIPANT_JOINED.value,
            EventType.PARTICIPANT_LEFT.value,
            EventType.PARTICIPANT_KICKED.value,
            EventType.PARTICIPANT_UPDATED.value,
        }:
            self.roster.handle_event(event)
        else:
            self.store.append_event(event)

    def handle_event_payload(self, payload: dict[str, Any]) -> None:
        event = MeetingEvent(
            ts=str(payload.get("ts") or _utc_now()),
            type=str(payload["type"]),
            participant_id=payload.get("participant_id"),
            participant_name=payload.get("participant_name"),
            detail=dict(payload.get("detail") or {}),
        )
        if event.participant_id and event.participant_name:
            prev = self._names.get(event.participant_id)
            self._names[event.participant_id] = event.participant_name
            if event.participant_name and event.participant_name != prev:
                self._merge_participant_into_polish(event.participant_name)
        self._apply_participant_language(event)
        self._maybe_learn_bot_id(event)
        if event.type == EventType.CHAT_MESSAGE.value:
            deduped = self._dedupe_chat_message(event)
            if deduped is None:
                return
            event = deduped
        self._surface_bridge_status(event)
        self._route_event_storage(event)
        # Sync path has no RSS poller — still run PCM silence checks on events.
        if not self._async:
            self._maybe_pcm_silence_watchdog()
        if event.type in _CHAT_EVENT_TYPES:
            self._handle_chat_event(event)
        if event.type == EventType.CHAT_MESSAGE.value:
            self._maybe_handle_scribe_command(event)
        if event.type == EventType.MEETING_ENDED.value:
            self.finish()

    def _apply_participant_language(self, event: MeetingEvent) -> None:
        """Honor ``detail.language`` so a mid-meeting switch reaches the router."""
        raw = (event.detail or {}).get("language")
        if not isinstance(raw, str) or not raw.strip() or not event.participant_id:
            return
        setter = getattr(self.asr, "set_participant_language", None)
        if callable(setter):
            setter(event.participant_id, raw.strip())

    def _maybe_learn_bot_id(self, event: MeetingEvent) -> None:
        if self.commands.bot_id or not event.participant_id:
            return
        detail = event.detail or {}
        # Bridge may mark locality as scribeLocal / local / isLocal (SDK has no
        # participant.isLocal; media sources do — we mirror the name in events).
        if detail.get("scribeLocal") or detail.get("local") or detail.get("isLocal"):
            self.commands.bot_id = event.participant_id
            return
        from jazz_scribe.scribe_commands import normalize_display_name

        left = normalize_display_name(canonical_bot_base_name(event.participant_name))
        right = normalize_display_name(canonical_bot_base_name(self.bot_base_name))
        if left and left == right:
            self.commands.bot_id = event.participant_id

    def _normalize_chat_message_event(self, event: MeetingEvent) -> MeetingEvent:
        """Fill missing participant_name from roster / bot display name."""
        name = event.participant_name
        if not name and event.participant_id:
            name = self._names.get(event.participant_id)
        if not name and event.participant_id and event.participant_id == self.commands.bot_id:
            name = format_mode_display_name(
                self.bot_base_name,
                self.recording_state,
                enabled=self.mode_in_name,
            )
        if name and name != event.participant_name:
            return MeetingEvent(
                ts=event.ts,
                type=event.type,
                participant_id=event.participant_id,
                participant_name=name,
                detail=dict(event.detail),
            )
        return event

    def sync_display_name(self, state: str | None = None) -> None:
        """Push mode-prefixed display name via bridge (Next updateParticipantName)."""
        if not self.mode_in_name:
            return
        target = state or self.recording_state
        name = format_mode_display_name(self.bot_base_name, target, enabled=True)
        self._emit_event(
            "display_name",
            detail={
                "phase": "request",
                "name": name,
                "recording_state": target,
            },
        )
        _console(f"[scribe] display_name request: {name}")
        self.send_control(encode_control(CONTROL_SET_DISPLAY_NAME, name=name))

    def _handle_chat_event(self, event: MeetingEvent) -> None:
        record = chat_record_from_event_detail(
            ts=event.ts,
            participant_id=event.participant_id,
            participant_name=event.participant_name,
            detail=event.detail,
            event_type=event.type,
        )
        if record is None:
            return
        self.store.append_chat(record)

    def _emit_event(
        self,
        event_type: str,
        *,
        detail: dict[str, Any],
        participant_id: str | None = None,
        participant_name: str | None = None,
    ) -> None:
        self.store.append_event(
            MeetingEvent(
                ts=_utc_now(),
                type=event_type,
                participant_id=participant_id,
                participant_name=participant_name,
                detail=detail,
            )
        )

    def _set_recording_state(self, state: RecordingState) -> None:
        self.recording_state = state
        self._emit_event(
            EventType.SCRIBE_STATE.value,
            detail={"recording_state": state},
        )
        self.sync_display_name(state)

    def _deliver_bot_text(self, text: str, *, in_reply_to: str | None = None) -> None:
        msg_id = f"scribe-reply-{int(time.time() * 1000)}"
        # Chat sender name may stay frozen at join (SDK); prefix body as reliable signal.
        outbound = prefix_chat_text(text, self.recording_state, enabled=self.mode_in_name)
        visible_name = format_mode_display_name(
            self.bot_base_name,
            self.recording_state,
            enabled=self.mode_in_name,
        )
        self._emit_event(
            EventType.SCRIBE_REPLY.value,
            detail={
                "text": outbound,
                "in_reply_to_command": in_reply_to,
                "message_id": msg_id,
                "source": "scribe",
            },
            participant_name=visible_name,
        )
        self._handle_chat_event(
            MeetingEvent(
                ts=_utc_now(),
                type=EventType.SCRIBE_REPLY.value,
                participant_name=visible_name,
                detail={
                    "text": outbound,
                    "message_id": msg_id,
                    "in_reply_to_command": in_reply_to,
                    "source": "scribe",
                },
            )
        )
        self.send_control(encode_control(CONTROL_CHAT_SEND, text=outbound))

    def maybe_send_disclosure(self) -> None:
        if self._disclosure_sent:
            return
        self._disclosure_sent = True
        self._deliver_bot_text(self.disclosure_message, in_reply_to="disclosure")

    def _reply_to_chat(self, text: str, *, in_reply_to: str | None = None) -> None:
        # Disclosure once per meeting session (before the command reply when possible).
        self.maybe_send_disclosure()
        self._deliver_bot_text(text, in_reply_to=in_reply_to)

    def _maybe_handle_scribe_command(self, event: MeetingEvent) -> None:
        text = str(event.detail.get("text") or "")
        decision = self.commands.handle(
            text,
            participant_id=event.participant_id,
            participant_name=event.participant_name,
            recording_state=self.recording_state,
            uptime_seconds=time.monotonic() - self._started_mono,
            participant_count=len(self.roster.participants),
            chat_source=self.chat_source,
        )
        if decision is None:
            return
        self._emit_event(
            EventType.SCRIBE_COMMAND.value,
            detail={
                "raw": decision.parsed.raw,
                "command": decision.parsed.command,
                "args": list(decision.parsed.args),
                "accepted": decision.accepted,
                "reason": decision.reason,
                "effect": decision.effect,
            },
            participant_id=event.participant_id,
            participant_name=event.participant_name,
        )
        if decision.effect == "pause" and decision.accepted:
            self.pause_recording()
        elif decision.effect == "resume" and decision.accepted:
            self.resume_recording()
        elif decision.effect == "note" and decision.accepted:
            self._persist_manual_note(
                text=decision.parsed.args[0] if decision.parsed.args else "",
                participant_id=event.participant_id,
                participant_name=event.participant_name,
            )
        elif decision.effect == "leave" and decision.accepted:
            self.begin_leave()
        if decision.reply_text:
            self._reply_to_chat(decision.reply_text, in_reply_to=decision.parsed.command)

    def _persist_manual_note(
        self,
        *,
        text: str,
        participant_id: str | None,
        participant_name: str | None,
    ) -> None:
        from jazz_scribe.manual_notes import note_record

        record = note_record(
            ts=_utc_now(),
            author=participant_name,
            author_id=participant_id,
            text=text,
        )
        self.store.append_manual_note(record)
        self._emit_event(
            EventType.SCRIBE_NOTE.value,
            detail={
                "text": record["text"],
                "author": record["author"],
                "author_id": record["author_id"],
            },
            participant_id=participant_id,
            participant_name=participant_name,
        )

    def pause_recording(self) -> None:
        if self.recording_state in {"leaving", "left"}:
            return
        if self.recording_state == "paused":
            return
        # PCM is dropped while paused, so the VAD never sees the silence that
        # would close the utterance. Flush now or resume glues the next
        # speech onto the words from before the pause.
        pause_ts = _utc_now()
        for segment in self.segmenter.flush():
            if segment.captured_at is None:
                segment.captured_at = pause_ts
            self._enqueue_segment(segment)
        self._set_recording_state("paused")
        self.send_control(encode_control(CONTROL_SET_PCM_CAPTURE, enabled=False))

    def resume_recording(self) -> None:
        if self.recording_state != "paused":
            return
        self._set_recording_state("recording")
        self.send_control(encode_control(CONTROL_SET_PCM_CAPTURE, enabled=True))

    def begin_leave(self) -> None:
        if self.recording_state in {"leaving", "left"}:
            return
        # Show ⏹ before leave_room so the roster updates while still connected.
        self.recording_state = "leaving"
        self._emit_event(
            EventType.SCRIBE_STATE.value,
            detail={"recording_state": "leaving"},
        )
        self.sync_display_name("left")
        self.send_control(encode_control(CONTROL_SET_PCM_CAPTURE, enabled=False))
        self.send_control(encode_control(CONTROL_LEAVE_ROOM, end_conference=False))

    def handle_pcm_payload(self, payload: dict[str, Any]) -> None:
        if self._ended or self.recording_state in {"paused", "leaving", "left"}:
            # Pause/leave: drop PCM from ASR path (chat continues separately).
            if self._ended:
                _, _, sample_rate, pcm = decode_pcm_payload(payload)
                audio_seconds = len(pcm) / (2 * max(1, sample_rate))
                with self._lock:
                    self._lost_audio_seconds += audio_seconds
                self._write_run_metrics()
            return
        participant_id, seq, sample_rate, pcm = decode_pcm_payload(payload)
        if not pcm:
            # Empty remote track / zero-length frame — ignore without ASR work.
            return
        self._note_pcm_activity(source="pcm_frame")
        from jazz_scribe.audio_io import PREFERRED_SAMPLE_RATE
        from jazz_scribe.audio_path import PREFERRED_ASR_RATE

        expected = PREFERRED_ASR_RATE or PREFERRED_SAMPLE_RATE
        if sample_rate > 0 and int(sample_rate) != int(expected):
            # One-shot live warning — even accepted rates (48 kHz WebRTC) mismatch ASR.
            if not getattr(self, "_warned_rate_mismatch", False):
                from jazz_scribe.errors_ru import sample_rate_mismatch, sample_rate_unusual

                self._warned_rate_mismatch = True
                accepted = {8000, 16000, 22050, 24000, 32000, 44100, 48000}
                err = (
                    sample_rate_mismatch(rate=sample_rate, expected=expected)
                    if sample_rate in accepted
                    else sample_rate_unusual(rate=sample_rate)
                )
                _console(f"[scribe] {err.format()}")
        capture_ts = _utc_now()
        for segment in self.segmenter.push(participant_id, seq, sample_rate, pcm):
            if segment.captured_at is None:
                segment.captured_at = capture_ts
            self._enqueue_segment(segment)

    def finish(self) -> None:
        if self._ended:
            return
        # Stop accepting new PCM before flushing/sentinel so late frames are counted.
        self._ended = True
        if self.recording_state != "left":
            self.recording_state = "left"
            self._emit_event(
                EventType.SCRIBE_STATE.value,
                detail={"recording_state": "left", "asr_mode": self.asr_mode},
            )
            self.sync_display_name("left")
        flush_ts = _utc_now()
        for segment in self.segmenter.flush():
            if segment.captured_at is None:
                segment.captured_at = flush_ts
            self._enqueue_segment(segment)
        if self._async:
            self._q.put(None)
            if self._worker is not None:
                self._worker.join(timeout=600)
                if self._worker.is_alive():
                    self._asr_worker_abandoned = True
                    _console(
                        "[scribe] [warn] asr_worker_abandoned: очередь ASR не "
                        "успела дренироваться за 600 с — deferred catch-up "
                        "пропущен, протокол может быть неполным"
                    )
        self._close_record_wavs()
        # Offline catch-up: decode buffered PCM after live session (deferred mode).
        # Record-only skips catch-up — operator runs a later decode pass.
        # Skip when the ASR worker is still draining: catch-up would race writes.
        if self._catchup_on_finish and not self._asr_worker_abandoned:
            self._catch_up_deferred_asr()
        release_asr_caches()
        self._rss_stop.set()
        if self._rss_poller is not None:
            self._rss_poller.join(timeout=2.0)
        self._note_rss_sample()
        self._write_run_metrics()
        self._emit_finish_alerts()

    def _buffer_deferred_segment(self, segment: AudioSegment) -> None:
        """Persist PCM for post-session decode; recording continues without live ASR.

        WAV is always written under ``deferred_pcm/`` (and streaming recordings).
        After a successful disk write the in-memory PCM is released so a long
        deferred/record session does not grow RSS with a second full copy of audio.
        Catch-up reloads from disk; if the WAV write fails, PCM stays in RAM.
        """
        from jazz_scribe.audio_io import StreamingWavWriter, write_pcm16_wav
        from jazz_scribe.audio_path import prepare_pcm_for_asr

        pcm, rate = prepare_pcm_for_asr(segment.pcm16_le, segment.sample_rate)
        captured_at = segment.captured_at or _utc_now()
        prepared = AudioSegment(
            participant_id=segment.participant_id,
            seq_start=segment.seq_start,
            seq_end=segment.seq_end,
            sample_rate=rate,
            pcm16_le=pcm,
            captured_at=captured_at,
        )
        audio_seconds = len(prepared.pcm16_le) / (2 * max(1, prepared.sample_rate))
        deferred_dir = self.store.path / "deferred_pcm"
        idx = len(self._deferred_segments) + 1
        wav_path = deferred_dir / (
            f"{idx:04d}_{prepared.participant_id}_{prepared.seq_start}-{prepared.seq_end}.wav"
        )
        disk_ok = False
        try:
            write_pcm16_wav(wav_path, prepared.pcm16_le, prepared.sample_rate)
            disk_ok = True
        except OSError as exc:
            _LOG.warning("deferred wav write failed: %s", exc)
        if disk_ok:
            # Sidecar keeps capture wall-clock when PCM is released from RAM.
            try:
                meta_path = wav_path.with_suffix(".json")
                meta_path.write_text(
                    json.dumps(
                        {
                            "captured_at": captured_at,
                            "audio_seconds": round(audio_seconds, 3),
                        },
                        ensure_ascii=False,
                    ),
                    encoding="utf-8",
                )
            except OSError as exc:
                _LOG.warning("deferred wav meta write failed: %s", exc)
        # Continuous per-participant stream (SIGKILL-recoverable header).
        try:
            writer = self._record_wavs.get(prepared.participant_id)
            if writer is None:
                stream_path = self.store.path / "recordings" / f"{prepared.participant_id}.wav"
                writer = StreamingWavWriter(stream_path, prepared.sample_rate)
                self._record_wavs[prepared.participant_id] = writer
            writer.write_pcm(prepared.pcm16_le)
        except OSError as exc:
            _LOG.warning("streaming wav write failed: %s", exc)
        if disk_ok:
            # Release RAM copy; catch-up reads wav_path (+ sidecar captured_at).
            prepared = AudioSegment(
                participant_id=prepared.participant_id,
                seq_start=prepared.seq_start,
                seq_end=prepared.seq_end,
                sample_rate=prepared.sample_rate,
                pcm16_le=b"",
                captured_at=captured_at,
            )
            self._deferred_wav_paths.append(wav_path)
        else:
            self._deferred_wav_paths.append(None)
        self._deferred_segments.append(prepared)
        self._deferred_audio_seconds.append(audio_seconds)
        with self._lock:
            # Count as queued catch-up work, not lost audio.
            self._queued_audio_seconds += audio_seconds

    def _close_record_wavs(self) -> None:
        for pid, writer in list(self._record_wavs.items()):
            try:
                writer.close()
            except OSError as exc:
                _LOG.warning("streaming wav close failed (%s): %s", pid, exc)
        self._record_wavs.clear()

    def _append_streaming_wav(self, segment: AudioSegment) -> None:
        """Append one utterance to the per-participant WAV. No ASR."""
        from jazz_scribe.audio_io import StreamingWavWriter
        from jazz_scribe.audio_path import prepare_pcm_for_asr

        if not segment.pcm16_le:
            return
        pcm, rate = prepare_pcm_for_asr(segment.pcm16_le, segment.sample_rate)
        writer = self._record_wavs.get(segment.participant_id)
        if writer is None:
            stream_path = self.store.path / "recordings" / f"{segment.participant_id}.wav"
            writer = StreamingWavWriter(stream_path, rate)
            self._record_wavs[segment.participant_id] = writer
        writer.write_pcm(pcm)

    def emergency_stop(self) -> None:
        """Flush the open utterance and close WAV headers. Do not wait for ASR.

        The Windows console-close handler has about five seconds before the
        process is killed, and it must not join the ASR worker.
        """
        self._ended = True
        try:
            segments = self.segmenter.flush()
        except Exception:
            _LOG.exception("emergency segmenter flush failed")
            segments = []
        for segment in segments:
            try:
                self._append_streaming_wav(segment)
            except OSError as exc:
                _LOG.warning("emergency wav write failed: %s", exc)
        self._close_record_wavs()
        # Same sentinel as finish(), without the 600s join. The worker leaves
        # after the in-flight transcribe instead of blocking forever on get().
        if self._async and self._worker is not None:
            self._q.put(None)

    def crash_cleanup(self) -> None:
        """Best-effort cleanup after process abort (tests / SIGKILL survivors)."""
        self._close_record_wavs()
        from jazz_scribe.audio_io import recover_wav_header

        rec_dir = self.store.path / "recordings"
        if rec_dir.is_dir():
            for path in rec_dir.glob("*.wav"):
                recover_wav_header(path)
        deferred = self.store.path / "deferred_pcm"
        if deferred.is_dir():
            for path in deferred.glob("*.wav"):
                recover_wav_header(path)

    def _load_deferred_segment(
        self, segment: AudioSegment, wav_path: Path | None
    ) -> AudioSegment | None:
        """Return segment with PCM in RAM (from memory or deferred_pcm WAV)."""
        if segment.pcm16_le:
            return segment
        if wav_path is None:
            _LOG.warning(
                "deferred catch-up missing PCM for %s seq=%s-%s",
                segment.participant_id,
                segment.seq_start,
                segment.seq_end,
            )
            return None
        from jazz_scribe.audio_io import read_pcm16_wav

        try:
            pcm, rate = read_pcm16_wav(wav_path)
        except (OSError, ValueError) as exc:
            _LOG.warning("deferred catch-up wav read failed (%s): %s", wav_path, exc)
            return None
        captured_at = segment.captured_at
        meta_path = wav_path.with_suffix(".json")
        if captured_at is None and meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                if isinstance(meta, dict) and meta.get("captured_at"):
                    captured_at = str(meta["captured_at"])
            except (OSError, ValueError, UnicodeError):
                pass
        return AudioSegment(
            participant_id=segment.participant_id,
            seq_start=segment.seq_start,
            seq_end=segment.seq_end,
            sample_rate=rate,
            pcm16_le=pcm,
            captured_at=captured_at,
        )

    def _catch_up_deferred_asr(self) -> None:
        if self._deferred_catchup_done:
            return
        self._deferred_catchup_done = True
        if not self._deferred_segments:
            return
        _console(f"[scribe] deferred ASR catch-up: {len(self._deferred_segments)} сегмент(ов)")
        # Temporarily treat as live so _transcribe_and_flush writes transcript.
        prev = self.asr_mode
        self.asr_mode = "live"
        try:
            triples = list(
                zip(
                    self._deferred_segments,
                    self._deferred_wav_paths,
                    self._deferred_audio_seconds,
                    strict=False,
                )
            )
            for segment, wav_path, audio_seconds in triples:
                loaded = self._load_deferred_segment(segment, wav_path)
                try:
                    if loaded is not None:
                        self._transcribe_and_flush(loaded, enqueued_at=None)
                finally:
                    with self._lock:
                        self._queued_audio_seconds = max(
                            0.0, self._queued_audio_seconds - audio_seconds
                        )
        finally:
            self.asr_mode = prev
            self._deferred_segments.clear()
            self._deferred_wav_paths.clear()
            self._deferred_audio_seconds.clear()

    def _emit_finish_alerts(self) -> None:
        from jazz_scribe.live_alerts import evaluate_alerts, thresholds_from_env

        snap = self.metrics_snapshot()
        alerts = evaluate_alerts(
            snap,
            thresholds=thresholds_from_env(),
            rss_before_mb=self._rss_before_mb,
        )
        for alert in alerts:
            if alert.code in self._last_alert_codes:
                continue
            self._last_alert_codes.add(alert.code)
            _console(f"[scribe] {alert.format()}")

    def note_queue_lag(self, lag_seconds: float) -> None:
        """Record lag and schedule a profile downgrade (applied on the ASR worker)."""
        from jazz_scribe.asr.profiles import suggest_profile_downgrade
        from jazz_scribe.errors_ru import queue_lag_high
        from jazz_scribe.live_alerts import evaluate_alerts, thresholds_from_env

        with self._lock:
            self._max_queue_lag = max(self._max_queue_lag, float(lag_seconds))
            current = self.asr_profile
            ended = self._ended or self.recording_state in {"leaving", "left"}
            median = None
            if self._rtf_samples:
                import statistics as _stats

                median = _stats.median(list(self._rtf_samples))
        # Live-log warn (throttled) when lag crosses alert threshold.
        th = thresholds_from_env()
        if lag_seconds >= th.lag_seconds:
            now_mono = time.monotonic()
            if now_mono - self._last_lag_alert_mono >= 5.0:
                self._last_lag_alert_mono = now_mono
                _console(
                    f"[scribe] {queue_lag_high(lag_s=float(lag_seconds), rtf=median).format()}"
                )
                lag_alerts = evaluate_alerts(
                    {"max_queue_lag_seconds": lag_seconds},
                    thresholds=th,
                )
                for alert in lag_alerts:
                    _console(f"[scribe] {alert.format()}")
                self._maybe_auto_defer_asr(lag_alerts)
        # Always keep max lag for run_meta; do not reload models after Ctrl+C/leave
        # while the ASR queue is draining — that caused balanced→fast after left.
        if ended or lag_seconds < self.lag_downgrade_seconds:
            return
        suggested = suggest_profile_downgrade(current, queue_lag_seconds=lag_seconds)
        if suggested == current:
            return
        with self._lock:
            if self.asr_profile != suggested:
                self._pending_profile = suggested
        if not self._async:
            # Sync path: safe to reload immediately (same thread as transcribe).
            self._apply_pending_profile()

    def _maybe_auto_defer_asr(self, alerts: list[Any]) -> None:
        from jazz_scribe.live_alerts import should_defer_live_asr

        if not self.auto_defer_asr:
            return
        if self.asr_mode == "deferred":
            return
        if self.recording_state in {"leaving", "left"} or self._ended:
            return
        if should_defer_live_asr(alerts):
            reason = ",".join(sorted({a.code for a in alerts})) or "overload"
            self.enter_deferred_asr(reason=reason)

    def enter_deferred_asr(self, *, reason: str = "overload") -> None:
        """Keep PCM capture; stop live ASR. Catch-up decode runs on finish()."""
        with self._lock:
            if self.asr_mode == "deferred":
                return
            self.asr_mode = "deferred"
        _console(
            f"[scribe] [warn] asr_mode_changed: live→deferred ({reason}); "
            "запись продолжается, расшифровка догонит после сессии"
        )
        self.store.append_event(
            MeetingEvent(
                ts=_utc_now(),
                type=EventType.ASR_MODE_CHANGED.value,
                detail={"from": "live", "to": "deferred", "reason": reason},
            )
        )
        self._emit_event(
            EventType.SCRIBE_STATE.value,
            detail={"recording_state": self.recording_state, "asr_mode": "deferred"},
        )

    def _apply_pending_profile(self) -> None:
        """Reload ASR weights on the worker thread only (avoid races with transcribe)."""
        with self._lock:
            if self._ended or self.recording_state in {"leaving", "left"}:
                self._pending_profile = None
                return
            pending = self._pending_profile
            self._pending_profile = None
            if pending is None or pending == self.asr_profile:
                return
            previous = self.asr_profile
            self.asr_profile = pending
        setter = getattr(self.asr, "set_profile", None)
        if callable(setter):
            setter(pending)
            threads = getattr(self.asr, "cpu_threads", None)
            if threads:
                self._cpu_threads = int(threads)
        self.store.append_event(
            MeetingEvent(
                ts=_utc_now(),
                type=EventType.ASR_PROFILE_CHANGED.value,
                detail={
                    "from": previous,
                    "to": pending,
                    "queue_lag_seconds": self._max_queue_lag,
                    "model": getattr(self.asr, "model", None),
                },
            )
        )

    def _emit_queue_overflow(self, *, queued_s: float, limit_s: float, dropped_s: float) -> None:
        from jazz_scribe.errors_ru import queue_overflow
        from jazz_scribe.live_alerts import evaluate_alerts, thresholds_from_env

        with self._lock:
            drops_total = self._overflow_drop_count
        err = queue_overflow(
            queued_s=queued_s,
            limit_s=limit_s,
            dropped_s=dropped_s,
        )
        # Always record each drop in events.jsonl (chaos-soak invariant:
        # no lost audio without a log line). Throttle console only.
        self.store.append_event(
            MeetingEvent(
                ts=_utc_now(),
                type=EventType.ASR_QUEUE_OVERFLOW.value,
                detail={
                    "code": err.code,
                    "message": err.message,
                    "hint": err.hint,
                    "dropped_audio_seconds": round(dropped_s, 3),
                    "limit_seconds": limit_s,
                    "overflow_drop_count": drops_total,
                },
            )
        )
        now_mono = time.monotonic()
        if now_mono - self._last_overflow_console_mono >= 5.0 or drops_total <= 1:
            self._last_overflow_console_mono = now_mono
            _console(f"[scribe] {err.format()}")
        self._maybe_auto_defer_asr(
            evaluate_alerts(
                {"overflow_drop_count": drops_total},
                thresholds=thresholds_from_env(),
            )
        )

    def _drop_oldest_queued(self, *, need_seconds: float) -> float:
        """Drop oldest backlog items until there is room (or queue empty). Returns dropped s."""
        dropped = 0.0
        while dropped < need_seconds:
            try:
                item = self._q.get_nowait()
            except queue.Empty:
                break
            if item is None:
                # Preserve finish sentinel for the worker.
                self._q.put(None)
                break
            _seg, _enq, audio_s = item
            dropped += audio_s
            with self._lock:
                self._queued_audio_seconds = max(0.0, self._queued_audio_seconds - audio_s)
                self._queue_depth = max(0, self._queue_depth - 1)
                self._lost_audio_seconds += audio_s
                self._overflow_drop_count += 1
            self._q.task_done()
        return dropped

    def _enqueue_segment(self, segment: AudioSegment) -> None:
        # Skip empty PCM (empty track / zero-length frame) — no ASR work, no crash.
        if not segment.pcm16_le:
            return
        if self.asr_mode in {"deferred", "record"}:
            self._buffer_deferred_segment(segment)
            return
        audio_seconds = len(segment.pcm16_le) / (2 * max(1, segment.sample_rate))
        enqueued_at = time.monotonic()
        if self._async:
            limit = self.max_queued_audio_seconds
            dropped = 0.0
            with self._lock:
                projected = self._queued_audio_seconds + audio_seconds
            if limit > 0 and projected > limit:
                need = projected - limit
                dropped = self._drop_oldest_queued(need_seconds=need)
                with self._lock:
                    projected = self._queued_audio_seconds + audio_seconds
                if projected > limit:
                    # In-flight audio still holds the budget; queue empty so
                    # drop-oldest cannot help — reject the incoming segment.
                    dropped += audio_seconds
                    with self._lock:
                        self._lost_audio_seconds += audio_seconds
                        self._overflow_drop_count += 1
                    self._emit_queue_overflow(
                        queued_s=projected,
                        limit_s=limit,
                        dropped_s=dropped,
                    )
                    return
                if dropped > 0:
                    with self._lock:
                        queued_now = self._queued_audio_seconds
                    self._emit_queue_overflow(
                        queued_s=queued_now + audio_seconds,
                        limit_s=limit,
                        dropped_s=dropped,
                    )
            with self._lock:
                self._queued_audio_seconds += audio_seconds
                self._queue_depth += 1
                self._max_queue_depth = max(self._max_queue_depth, self._queue_depth)
            self._q.put((segment, enqueued_at, audio_seconds))
        else:
            with self._lock:
                self._queued_audio_seconds += audio_seconds
            # Wall-clock lag vs previous flush (legacy sync behaviour).
            if self._last_flush_mono is not None:
                self.note_queue_lag(enqueued_at - self._last_flush_mono)
            self._apply_pending_profile()
            self._transcribe_and_flush(segment, enqueued_at=enqueued_at)
            with self._lock:
                self._queued_audio_seconds = max(0.0, self._queued_audio_seconds - audio_seconds)

    def register_child_root(self, pid: int | None) -> None:
        """Register Node-bridge (or dual-join) PID for tree RSS accounting."""
        if pid is None:
            return
        try:
            ipid = int(pid)
        except (TypeError, ValueError):
            return
        if ipid <= 0:
            return
        with self._lock:
            self._child_root_pids.add(ipid)

    def _note_rss_sample(self) -> None:
        """Update self + tree peaks from one probe tick."""
        with self._lock:
            roots = set(self._child_root_pids)
            tree_on = self._rss_tree_enabled
        sample = sample_rss_tree(bridge_root_pids=roots, tree_enabled=tree_on)
        with self._lock:
            self._rss_probe = sample.probe
            self._rss_probe_skipped += int(sample.skipped)
            if sample.self_mb is not None:
                peak = self._peak_rss_mb
                self._peak_rss_mb = sample.self_mb if peak is None else max(peak, sample.self_mb)
            if sample.bridge_mb is not None:
                peak_b = self._peak_rss_bridge_mb
                self._peak_rss_bridge_mb = (
                    sample.bridge_mb if peak_b is None else max(peak_b, sample.bridge_mb)
                )
            if sample.tree_mb is not None:
                self._rss_tree_mb = sample.tree_mb
                peak_t = self._peak_rss_tree_mb
                self._peak_rss_tree_mb = (
                    sample.tree_mb if peak_t is None else max(peak_t, sample.tree_mb)
                )
            self._rss_sample_count += 1

    def _rss_poll_loop(self) -> None:
        interval = max(0.5, self._rss_poll_interval_ms / 1000.0)
        while not self._rss_stop.wait(interval):
            try:
                self._note_rss_sample()
            except Exception:  # noqa: BLE001 — never kill poller
                _LOG.debug("rss poll failed", exc_info=True)
            try:
                self._maybe_pcm_silence_watchdog()
            except Exception:  # noqa: BLE001 — never kill poller
                _LOG.debug("pcm silence watchdog failed", exc_info=True)

    def _worker_loop(self) -> None:
        while True:
            item = self._q.get()
            if item is None:
                self._q.task_done()
                break
            segment, enqueued_at, audio_seconds = item
            try:
                wait_s = max(0.0, time.monotonic() - enqueued_at)
                self.note_queue_lag(wait_s)
                self._apply_pending_profile()
                self._transcribe_and_flush(segment, enqueued_at=enqueued_at)
            except OSError as exc:
                # ENOSPC / EACCES on the worker used to kill the thread, so
                # every later utterance stayed in the queue until finish().
                self._note_disk_write_failure(exc, path=str(self.store.path))
            finally:
                with self._lock:
                    self._queued_audio_seconds = max(
                        0.0, self._queued_audio_seconds - audio_seconds
                    )
                    self._queue_depth = max(0, self._queue_depth - 1)
                self._q.task_done()

    def _note_disk_write_failure(self, exc: OSError, *, path: str) -> None:
        """Tell the operator the disk rejected a write and keep recording."""
        from jazz_scribe.errors_ru import disk_full, emit_cli_error, path_not_writable

        win = getattr(exc, "winerror", None)
        # 112/39 are Windows disk-full. 28 is ENOSPC. 122 is EDQUOT on POSIX;
        # on Windows that winerror is a different code, so trust winerror first.
        if win in {112, 39} or (win is None and exc.errno in {28, 122}):
            err = disk_full(exc, path=path)
        else:
            err = path_not_writable(path, exc)
        emit_cli_error(err)
        _LOG.warning("disk write failed (%s): %s", err.code, exc)

    def _record_asr_error(self, segment: Any, exc: BaseException) -> None:
        from jazz_scribe.errors_ru import asr_worker_crash

        err = asr_worker_crash(exc)
        with self._lock:
            self._asr_error_count += 1
        _, name = self._canonical_speaker(segment.participant_id)
        _console(f"[scribe] {err.format()}")
        _LOG.exception("ASR worker error on segment pid=%s", segment.participant_id)
        self.store.append_event(
            MeetingEvent(
                ts=_utc_now(),
                type=EventType.ASR_ERROR.value,
                participant_id=segment.participant_id,
                participant_name=name,
                detail={
                    "code": err.code,
                    "message": err.message,
                    "hint": err.hint,
                    "error_type": type(exc).__name__,
                    "error": str(exc)[:500],
                    "seq_start": getattr(segment, "seq_start", None),
                    "seq_end": getattr(segment, "seq_end", None),
                },
            )
        )

    def _transcribe_and_flush(
        self, segment: Any, *, enqueued_at: float | None = None
    ) -> None:
        started = time.monotonic()
        cpu0 = time.process_time()
        # Sync/fixed path: inter-flush gap approximates backlog. Async VAD already
        # records true queue wait via note_queue_lag; idle gaps between utterances
        # must not inflate max_queue_lag.
        if not self._async and self._last_flush_mono is not None:
            inter = started - self._last_flush_mono
            with self._lock:
                self._max_queue_lag = max(self._max_queue_lag, inter)
        queue_wait_ms = 0.0
        if enqueued_at is not None:
            queue_wait_ms = max(0.0, (started - float(enqueued_at)) * 1000.0)
        try:
            from jazz_scribe.watchdog import WatchdogTimeout, run_with_timeout

            def _call() -> str:
                with self._asr_engine_lock:
                    return self.asr.transcribe(segment).strip()

            try:
                raw_text = run_with_timeout(
                    _call,
                    timeout_seconds=self.asr_timeout_seconds,
                    label="asr.transcribe",
                )
            except WatchdogTimeout as exc:
                with self._lock:
                    self._asr_timeout_count += 1
                _, name = self._canonical_speaker(segment.participant_id)
                _console(
                    f"[scribe] [warn] asr_timeout: сегмент pid={segment.participant_id} "
                    f"{exc.timeout_seconds:.0f}с — запись продолжается, сегмент пропущен"
                )
                self.store.append_event(
                    MeetingEvent(
                        ts=_utc_now(),
                        type=EventType.ASR_TIMEOUT.value,
                        participant_id=segment.participant_id,
                        participant_name=name,
                        detail={
                            "timeout_seconds": exc.timeout_seconds,
                            "seq_start": getattr(segment, "seq_start", None),
                            "seq_end": getattr(segment, "seq_end", None),
                        },
                    )
                )
                self._record_asr_error(segment, exc)
                self._last_flush_mono = time.monotonic()
                return
        except Exception as exc:  # noqa: BLE001 — keep worker alive mid-meeting
            self._record_asr_error(segment, exc)
            self._last_flush_mono = time.monotonic()
            return
        t_asr_done = time.monotonic()
        asr_only_ms = (t_asr_done - started) * 1000.0
        text = polish_asr_text(raw_text, options=self.polish).strip()
        ended = time.monotonic()
        polish_ms = (ended - t_asr_done) * 1000.0
        cpu1 = time.process_time()
        self._last_flush_mono = ended
        self._segment_count += 1
        audio_seconds = len(segment.pcm16_le) / (2 * max(1, segment.sample_rate))
        # latency_ms remains ASR+polish (schema 2 / back-compat).
        latency_ms = (ended - started) * 1000.0
        if enqueued_at is not None:
            utterance_e2e_ms = max(0.0, (ended - float(enqueued_at)) * 1000.0)
        else:
            utterance_e2e_ms = latency_ms
        rtf = (ended - started) / audio_seconds if audio_seconds > 0 else 0.0
        rtf_asr = (
            (asr_only_ms / 1000.0) / audio_seconds if audio_seconds > 0 else 0.0
        )
        if audio_seconds >= 0.5 and rtf > 0:
            with self._lock:
                self._rtf_samples.append(rtf)
                self._latency_ms_samples.append(latency_ms)
        else:
            # Fast mock ASR on Windows CI can finish in 0.0 ms; still record the sample
            # so p50/max_latency_ms are present in run_meta (issue #52).
            with self._lock:
                self._latency_ms_samples.append(latency_ms)
        cpu_seconds = max(0.0, cpu1 - cpu0)
        canon_id, name = self._canonical_speaker(segment.participant_id)
        model = getattr(self.asr, "model", None)
        engine_name = getattr(self.asr, "name", None)
        # Prefer per-call engine tag when the ASR router switches RU/EN mid-meeting.
        routed = getattr(self.asr, "last_engine_name", None)
        if isinstance(routed, str) and routed:
            engine_name = routed
        try:
            self.store.append_event(
                MeetingEvent(
                    ts=_utc_now(),
                    type=EventType.ASR_CHUNK.value,
                    participant_id=canon_id,
                    participant_name=name,
                    detail={
                        "engine": engine_name,
                        "model": model,
                        "profile": self.asr_profile,
                        "audio_seconds": round(audio_seconds, 3),
                        "latency_ms": round(latency_ms, 1),
                        "asr_only_ms": round(asr_only_ms, 1),
                        "polish_ms": round(polish_ms, 1),
                        "queue_wait_ms": round(queue_wait_ms, 1),
                        "utterance_e2e_ms": round(utterance_e2e_ms, 1),
                        "rtf": round(rtf, 3),
                        "rtf_asr": round(rtf_asr, 3),
                        "cpu_seconds": round(cpu_seconds, 3),
                        "cpu_threads": self._cpu_threads,
                        "queue_lag_seconds": round(self._max_queue_lag, 3),
                        "text_chars": len(text),
                        "raw_text_chars": len(raw_text),
                        "empty": not bool(text),
                        "polish": bool(self.polish.enabled),
                    },
                )
            )
        except OSError as exc:
            self._note_disk_write_failure(exc, path=str(self.store.events_path))
        if self._release_every > 0 and self._segment_count % self._release_every == 0:
            release_asr_caches()
            self._note_rss_sample()
        if not text and not raw_text:
            return
        body = text or raw_text
        # Reconnect / double PCM: skip exact consecutive duplicate for same speaker.
        dedupe_key = (canon_id, body)
        if dedupe_key == self._last_transcript_key:
            return
        from jazz_scribe.asr.postprocess import pcm_rms

        rms = pcm_rms(segment.pcm16_le) if segment.pcm16_le else 0.0
        captured_at = getattr(segment, "captured_at", None)
        if self._is_cross_speaker_echo(
            canon_id,
            body,
            rms=rms,
            captured_at=captured_at,
            duration_s=audio_seconds,
        ):
            self._echo_suppressed_count += 1
            return
        # Prefer capture wall-clock so deferred catch-up does not cluster at finish().
        ts_start = captured_at or _utc_now()
        ts_end = _iso_add_seconds(ts_start, audio_seconds) if audio_seconds > 0 else ts_start
        try:
            self.store.append_transcript_segment(
                TranscriptSegment(
                    ts_start=ts_start,
                    ts_end=ts_end,
                    participant_id=canon_id,
                    participant_name=name,
                    text=body,
                    engine=engine_name,
                    model=model,
                    raw_text=raw_text if raw_text != body else None,
                )
            )
        except OSError as exc:
            # Do not remember this line: the next identical utterance must
            # still land once the disk accepts a write.
            self._note_disk_write_failure(exc, path=str(self.store.transcript_md_path))
            return
        self._last_transcript_key = dedupe_key
        self._remember_echo_key(
            canon_id,
            body,
            rms=rms,
            captured_at=captured_at,
            duration_s=audio_seconds,
        )

    def metrics_snapshot(self) -> dict[str, Any]:
        with self._lock:
            samples = list(self._rtf_samples)
            latency_samples = list(self._latency_ms_samples)
            max_lag = self._max_queue_lag
            lost = self._lost_audio_seconds
            depth = self._queue_depth
            max_depth = self._max_queue_depth
            overflow_drops = self._overflow_drop_count
            asr_errors = self._asr_error_count
            queued_s = self._queued_audio_seconds
            peak_rss = self._peak_rss_mb
            rss_before = self._rss_before_mb
            peak_bridge = self._peak_rss_bridge_mb
            peak_tree = self._peak_rss_tree_mb
            rss_tree = self._rss_tree_mb
            rss_samples = self._rss_sample_count
            rss_skipped = self._rss_probe_skipped
            rss_probe = self._rss_probe
            asr_timeouts = self._asr_timeout_count
            deferred_n = len(self._deferred_segments)
            poll_ms = self._rss_poll_interval_ms
            release_every = self._release_every
            window_s = self._window_seconds
        median_rtf = statistics.median(samples) if samples else None
        p50_latency = statistics.median(latency_samples) if latency_samples else None
        p95_latency = percentile_nearest_rank(latency_samples, 0.95)
        max_latency = max(latency_samples) if latency_samples else None
        now_rss = rss_mb()
        growth = None
        if peak_rss is not None and rss_before is not None:
            growth = max(0.0, float(peak_rss) - float(rss_before))
        return {
            "metrics_schema_version": METRICS_SCHEMA_VERSION,
            "median_rtf": round(median_rtf, 3) if median_rtf is not None else None,
            "p50_latency_ms": round(p50_latency, 1) if p50_latency is not None else None,
            "p95_latency_ms": round(p95_latency, 1) if p95_latency is not None else None,
            "max_latency_ms": round(max_latency, 1) if max_latency is not None else None,
            "max_queue_lag_seconds": round(max_lag, 3),
            "lost_audio_seconds": round(lost, 3),
            "cpu_threads": self._cpu_threads,
            "asr_chunks": self._segment_count,
            "asr_errors": asr_errors,
            "asr_timeouts": asr_timeouts,
            "asr_worker_abandoned": self._asr_worker_abandoned,
            "asr_mode": self.asr_mode,
            "deferred_segments_pending": deferred_n,
            "queue_depth": depth,
            "max_queue_depth": max_depth,
            "queued_audio_seconds": round(queued_s, 3),
            "overflow_drop_count": overflow_drops,
            "max_queued_audio_seconds": self.max_queued_audio_seconds,
            "window_seconds": window_s,
            "segment_mode": self.segment_mode,
            "rss_mb": round(now_rss, 2) if now_rss is not None else None,
            "peak_rss_mb": round(peak_rss, 2) if peak_rss is not None else None,
            "rss_before_mb": round(rss_before, 2) if rss_before is not None else None,
            "rss_growth_mb": round(growth, 2) if growth is not None else None,
            "peak_rss_bridge_mb": (round(peak_bridge, 2) if peak_bridge is not None else None),
            "peak_rss_tree_mb": round(peak_tree, 2) if peak_tree is not None else None,
            "rss_tree_mb": round(rss_tree, 2) if rss_tree is not None else None,
            "rss_sample_count": rss_samples,
            "rss_probe_skipped": rss_skipped,
            "rss_probe": rss_probe,
            "rss_poll_interval_ms": poll_ms,
            "asr_release_every": release_every,
            "rtf_sample_count": len(samples),
            "latency_sample_count": len(latency_samples),
            "asr_timeout_seconds": self.asr_timeout_seconds,
            "echo_suppressed_count": self._echo_suppressed_count,
            "pcm_silence_recoveries": self._pcm_silence_recoveries,
        }

    def _write_run_metrics(self) -> None:
        meta: dict[str, Any] = {}
        if self.store.meta_path.is_file():
            try:
                raw = self.store.meta_path.read_text(encoding="utf-8")
                # Truncated / half-written meta must not block finish().
                if raw.strip():
                    meta = json.loads(raw)
                if not isinstance(meta, dict):
                    meta = {"_meta_recovered": True, "_meta_prev_type": type(meta).__name__}
            except (OSError, ValueError, UnicodeError) as exc:
                meta = {
                    "_meta_recovered": True,
                    "_meta_error": type(exc).__name__,
                }
        meta.update(self.metrics_snapshot())
        meta["asr_profile"] = self.asr_profile
        meta["asr_model"] = getattr(self.asr, "model", None)
        try:
            self.store.write_meta(meta)
        except OSError as exc:
            from jazz_scribe.errors_ru import disk_full

            _console(disk_full(exc, path=str(self.store.meta_path)).format())


def run_fixture_lines(
    lines: Sequence[str | bytes],
    *,
    meetings_root: Path,
    meeting_id: str,
    asr: AsrEngine,
    window_seconds: float = 1.0,
    meta: dict[str, Any] | None = None,
    segment_mode: str = "fixed",
    async_asr: bool = False,
) -> MeetingStore:
    store = MeetingStore(meetings_root, meeting_id)
    store.write_meta(meta or {"source": "fixture", "app_version": "0.0.0"})
    pipeline = MeetingPipeline(
        store,
        asr,
        window_seconds=window_seconds,
        segment_mode=segment_mode,
        async_asr=async_asr,
    )
    for line in lines:
        pipeline.handle_line(line)
    pipeline.finish()
    return store
