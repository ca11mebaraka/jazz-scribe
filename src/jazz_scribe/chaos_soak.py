"""``jazz-scribe chaos-soak`` — seeded failure injection on one accelerated meeting.

Mock-only (no network / no ASR models). Fixed RNG seeds; checks invariants after exit.
"""

from __future__ import annotations

import json
import random
import shutil
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from jazz_scribe import __version__
from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.asr.runtime_memory import release_asr_caches, rss_mb
from jazz_scribe.audio_path import tone_pcm
from jazz_scribe.disk_util import rotate_log_file
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline, _utc_now
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.transport import encode_message, encode_pcm_frame
from jazz_scribe.types import EventType, MeetingEvent

# Canonical seeds for the full 10-seed report (wave 12).
DEFAULT_SEEDS: tuple[int, ...] = (1, 2, 3, 5, 8, 13, 21, 34, 55, 89)
# Extra reliability-night seeds (round 3).
EXTRA_SEEDS: tuple[int, ...] = (144, 233)
# Short seeds for nightly CI (tiny hours budget).
NIGHTLY_SEEDS: tuple[int, ...] = (1, 8, 21)

CHAOS_KINDS: tuple[str, ...] = (
    "network_drop",
    "asr_hang",
    "load_spike",
    "overflow",
    "force_defer",
    "sigterm_resume",
    "bad_frame",
    "participant_churn",
    "auth_refresh",
    "host_close",
    "disk_full",
    "read_only_dir",
    "clock_skew",
    "low_ram",
)

_RSS_PEAK_HARD_MB = 2048.0
# Accelerated 3h mock soak stays well under this (WAV + jsonl + protocol).
_ARTIFACT_CAP_BYTES = 64 * 1024 * 1024
_RSS_GROWTH_SOFT_MB = 512.0


@dataclass(slots=True)
class InvariantResult:
    ok: bool
    failures: list[str] = field(default_factory=list)
    checks: dict[str, bool] = field(default_factory=dict)


class ChaosMockAsr(MockAsrEngine):
    """Mock ASR with injectable hang / slowdown (no models)."""

    name = "mock"
    model = "chaos-fixture"

    def __init__(self, *, rtf: float = 0.0) -> None:
        super().__init__(
            phrases={
                "*": [
                    "обсудим протокол",
                    "возьму задачу",
                    "согласен с планом",
                    "нужен статус",
                ]
            }
        )
        self._lock = threading.Lock()
        self.hang_seconds = 0.0
        self.calls = 0
        # Wall-clock sleep ≈ audio_seconds * rtf (capped) — timed mock ASR.
        self.rtf = max(0.0, float(rtf))

    def request_hang(self, seconds: float) -> None:
        with self._lock:
            self.hang_seconds = max(0.0, float(seconds))

    def set_rtf(self, rtf: float) -> None:
        with self._lock:
            self.rtf = max(0.0, float(rtf))

    def transcribe(self, segment: AudioSegment) -> str:
        with self._lock:
            self.calls += 1
            delay = self.hang_seconds
            self.hang_seconds = 0.0
            rtf = self.rtf
        if delay > 0:
            time.sleep(delay)
        elif rtf > 0:
            audio_s = len(segment.pcm16_le) / (2 * max(1, segment.sample_rate))
            # Cap keeps CI/accelerated soaks bounded while still stressing the queue.
            time.sleep(min(0.15, audio_s * rtf))
        return super().transcribe(segment)


def _join(pipe: MeetingPipeline, pid: str, name: str, *, ts: str) -> None:
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": ts,
                "type": "participant_joined",
                "participant_id": pid,
                "participant_name": name,
            },
        )
    )


def _leave(pipe: MeetingPipeline, pid: str, name: str, *, ts: str) -> None:
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": ts,
                "type": "participant_left",
                "participant_id": pid,
                "participant_name": name,
            },
        )
    )


def _pcm(
    pipe: MeetingPipeline,
    *,
    pid: str,
    seq: int,
    seconds: float = 0.25,
    amp: float = 0.2,
    rate: int = 16_000,
) -> None:
    pipe.handle_line(
        encode_pcm_frame(
            participant_id=pid,
            seq=seq,
            sample_rate=rate,
            pcm16_le=tone_pcm(rate, seconds, amp=amp),
        )
    )


def _alive_asr_workers() -> list[str]:
    return [
        t.name
        for t in threading.enumerate()
        if t.is_alive() and t.name.startswith("asr-worker")
    ]


def _dir_bytes(path: Path) -> int:
    total = 0
    try:
        for p in path.rglob("*"):
            if p.is_file():
                try:
                    total += p.stat().st_size
                except OSError:
                    continue
    except OSError:
        return total
    return total


def _count_transcript_lines(store: MeetingStore) -> int:
    segs = store.read_transcript_segments()
    return sum(1 for s in segs if str(s.get("text") or "").strip())


def check_invariants(
    store: MeetingStore,
    *,
    metrics: dict[str, Any],
    chaos_log: list[dict[str, Any]],
) -> InvariantResult:
    """Evaluate post-run chaos-soak invariants."""
    failures: list[str] = []
    checks: dict[str, bool] = {}

    events = store.read_events()
    overflow_events = [
        e for e in events if e.get("type") == EventType.ASR_QUEUE_OVERFLOW.value
    ]
    drops = int(metrics.get("overflow_drop_count") or 0)
    # One overflow *enqueue* may drop several queued items (one event, N drops).
    lost_logged = drops == 0 or len(overflow_events) >= 1
    checks["lost_audio_logged"] = lost_logged
    if not lost_logged:
        failures.append(
            f"lost_audio_unlogged: overflow_drop_count={drops} "
            f"overflow_events={len(overflow_events)}"
        )

    segs = store.read_transcript_segments()
    times: list[str] = []
    for s in segs:
        ts = s.get("ts_start") or s.get("ts") or s.get("t0") or ""
        if isinstance(ts, (int, float)):
            ts = str(ts)
        times.append(str(ts))
    mono = times == sorted(times)
    checks["transcript_monotonic"] = mono
    if not mono:
        failures.append("transcript_not_monotonic")

    # Second-resolution timestamps + cycling mock phrases collide often;
    # invariant is no *consecutive* identical (participant, text) — reconnect
    # double-fire / resume catch-up dupes (pipeline `_last_transcript_key`).
    consec = 0
    prev: tuple[str, str] | None = None
    for s in segs:
        text = str(s.get("text") or "").strip()
        if not text:
            continue
        key = (str(s.get("participant_id") or ""), text)
        if prev == key:
            consec += 1
        prev = key
    checks["no_duplicate_utterances"] = consec == 0
    if consec:
        failures.append(f"consecutive_duplicate_utterances:{consec}")

    protocol_ok = store.protocol_md_path.is_file() and store.protocol_json_path.is_file()
    if protocol_ok:
        try:
            protocol_ok = bool(json.loads(store.protocol_json_path.read_text(encoding="utf-8")))
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
            protocol_ok = False
    checks["protocol_assembled"] = protocol_ok
    if not protocol_ok:
        failures.append("protocol_missing_or_invalid")

    peak = metrics.get("peak_rss_mb")
    rss_ok = True
    if isinstance(peak, (int, float)) and peak > _RSS_PEAK_HARD_MB:
        rss_ok = False
        failures.append(f"rss_peak_exceeded:{peak}")
    checks["rss_bounded"] = rss_ok

    # Daemon ASR workers may still be unwinding after finish() on slow CI hosts
    # (esp. Windows). Give them a short grace window before failing the soak.
    hung_deadline = time.monotonic() + 2.0
    hung = _alive_asr_workers()
    while hung and time.monotonic() < hung_deadline:
        time.sleep(0.05)
        hung = _alive_asr_workers()
    checks["no_hung_asr_workers"] = not hung
    if hung:
        failures.append(f"hung_asr_workers:{hung}")

    checks["chaos_injected"] = bool(chaos_log)
    if not chaos_log:
        failures.append("no_chaos_events_injected")

    artifact_bytes = metrics.get("artifact_bytes")
    if artifact_bytes is None:
        artifact_bytes = _dir_bytes(store.path)
    cap = int(metrics.get("artifact_cap_bytes") or _ARTIFACT_CAP_BYTES)
    artifacts_ok = int(artifact_bytes) <= cap
    checks["artifacts_bounded"] = artifacts_ok
    if not artifacts_ok:
        failures.append(f"artifacts_too_large:{artifact_bytes}>{cap}")

    if "log_rotated" in metrics:
        log_ok = bool(metrics.get("log_rotated"))
        checks["log_rotated"] = log_ok
        if not log_ok and metrics.get("require_log_rotation"):
            failures.append("log_not_rotated")

    if metrics.get("require_transcript_preserved"):
        before = int(metrics.get("transcript_before") or 0)
        after = int(metrics.get("transcript_after") or 0)
        preserved = before >= 1 and after >= before
        checks["transcript_preserved"] = preserved
        if not preserved:
            failures.append(
                f"transcript_not_preserved:before={before}:after={after}"
            )

    growth = metrics.get("rss_growth_mb")
    if metrics.get("require_rss_growth_soft") and isinstance(growth, (int, float)):
        soft_ok = float(growth) < _RSS_GROWTH_SOFT_MB
        checks["rss_growth_soft"] = soft_ok
        if not soft_ok:
            failures.append(f"rss_growth_too_high:{growth}")

    return InvariantResult(ok=not failures, failures=failures, checks=checks)


def _write_protocol(store: MeetingStore) -> None:
    from jazz_scribe.llm import ProtocolBuilder, default_config, render_protocol_md
    from jazz_scribe.manual_notes import attach_manual_notes_to_protocol_meta

    builder = ProtocolBuilder(default_config(provider="none"))
    protocol = builder.build(
        transcript_lines=store.read_transcript_lines(),
        participants=store.read_participants_raw(),
    )
    protocol.meta = attach_manual_notes_to_protocol_meta(
        protocol.meta, store.read_manual_notes()
    )
    store.write_protocol(protocol.to_dict(), render_protocol_md(protocol))


def _make_pipeline(
    store: MeetingStore,
    asr: ChaosMockAsr,
    *,
    window_seconds: float,
    max_queued_audio_seconds: float,
    auto_defer: bool,
    async_asr: bool = True,
) -> MeetingPipeline:
    return MeetingPipeline(
        store,
        asr,
        window_seconds=window_seconds,
        asr_profile="fast",
        async_asr=async_asr,
        auto_defer_asr=auto_defer,
        max_queued_audio_seconds=max_queued_audio_seconds,
        segment_mode="fixed",
        names={f"p{i}": f"Участник-{i + 1}" for i in range(8)},
    )


def run_chaos_soak(
    *,
    meetings_root: Path,
    meeting_id: str | None = None,
    seed: int = 1,
    hours: float = 3.0,
    speakers: int = 4,
    audio_budget_minutes: float | None = None,
    window_seconds: float = 0.5,
    max_queued_audio_seconds: float = 2.0,
    ci_short: bool = False,
    asr_rtf: float = 0.0,
) -> dict[str, Any]:
    """Run one seeded chaos-soak meeting; return metrics + invariant report."""
    rng = random.Random(int(seed))
    hours = max(0.01, float(hours))
    if ci_short:
        hours = min(hours, 0.05)
        if audio_budget_minutes is None:
            audio_budget_minutes = 0.15
        max_queued_audio_seconds = min(max_queued_audio_seconds, 1.0)
    if audio_budget_minutes is None:
        audio_budget_minutes = max(0.25, 0.5 * hours)

    mid = meeting_id or f"chaos-soak-s{seed}"
    store_path = meetings_root / mid
    if store_path.exists():
        shutil.rmtree(store_path)
    store = MeetingStore(meetings_root, mid)
    asr = ChaosMockAsr(rtf=float(asr_rtf))
    pipe = _make_pipeline(
        store,
        asr,
        window_seconds=window_seconds,
        max_queued_audio_seconds=max_queued_audio_seconds,
        auto_defer=True,
    )

    chaos_log: list[dict[str, Any]] = []
    seq = 0
    rss_before = rss_mb()
    peak_rss = rss_before
    started = time.perf_counter()

    store.write_meta(
        {
            "source": "chaos-soak",
            "app_version": __version__,
            "seed": seed,
            "hours": hours,
            "audio_budget_minutes": audio_budget_minutes,
            "ci_short": ci_short,
        }
    )

    base_ts = "2026-12-06T12:00:00Z"
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": base_ts,
                "type": "meeting_started",
                "detail": {"seed": seed, "hours": hours, "mode": "chaos-soak"},
            },
        )
    )
    for i in range(speakers):
        _join(pipe, f"p{i}", f"Участник-{i + 1}", ts=base_ts)

    chunk_s = 0.25
    n_chunks = max(8, int((audio_budget_minutes * 60.0) / chunk_s))
    inject_at: dict[int, str] = {}
    kinds = list(CHAOS_KINDS)
    rng.shuffle(kinds)
    n_slots = max(len(kinds), n_chunks // 6)
    slots = sorted(
        {rng.randrange(2, max(3, n_chunks - 2)) for _ in range(n_slots)}
    )
    while len(slots) < len(kinds):
        slots.append(rng.randrange(2, max(3, n_chunks - 1)))
        slots = sorted(set(slots))
    for idx, kind in enumerate(kinds):
        inject_at[slots[idx]] = kind
    for slot in slots[len(kinds) :]:
        inject_at[slot] = rng.choice(CHAOS_KINDS)

    active = {f"p{i}" for i in range(speakers)}
    tick = 0
    resumed_once = False
    host_closed = False
    log_rotated = False
    bridge_log = store.path / "bridge.log"
    # Tiny rotation threshold so short CI soaks still exercise rotate_log_file.
    log_max_bytes = 512 if ci_short else 2048

    def note(kind: str, **detail: Any) -> None:
        chaos_log.append({"tick": tick, "kind": kind, **detail})
        store.append_event(
            MeetingEvent(
                ts=_utc_now(),
                type="chaos_inject",
                detail={"kind": kind, "tick": tick, **detail},
            )
        )

    def _grow_and_rotate_log() -> None:
        nonlocal log_rotated
        try:
            with bridge_log.open("ab") as fh:
                fh.write(b"chaos-soak-log-line\n" * 64)
            if rotate_log_file(bridge_log, max_bytes=log_max_bytes, backups=2):
                log_rotated = True
                with bridge_log.open("ab") as fh:
                    fh.write(b"post-rotate\n")
        except OSError:
            return

    while tick < n_chunks and not host_closed:
        kind = inject_at.get(tick)
        if kind == "network_drop":
            note("network_drop")
            pipe.handle_line(
                encode_message(
                    "event",
                    {
                        "ts": f"2026-12-06T12:{min(59, tick % 60):02d}:00Z",
                        "type": "bridge_status",
                        "detail": {"phase": "network_drop", "tick": tick},
                    },
                )
            )
            tick += 3
            pipe.handle_line(
                encode_message(
                    "event",
                    {
                        "ts": f"2026-12-06T12:{min(59, tick % 60):02d}:00Z",
                        "type": "bridge_reconnected",
                        "detail": {
                            "attempt": 1,
                            "reason": "chaos_network_drop",
                            "resumed": True,
                        },
                    },
                )
            )
            continue

        if kind == "auth_refresh":
            note("auth_refresh", reason="token_expired")
            ts = f"2026-12-06T12:{min(59, tick % 60):02d}:00Z"
            pipe.handle_line(
                encode_message(
                    "event",
                    {
                        "ts": ts,
                        "type": "bridge_status",
                        "detail": {
                            "phase": "auth_failed",
                            "reason": "token_expired",
                            "tick": tick,
                        },
                    },
                )
            )
            pipe.handle_line(
                encode_message(
                    "event",
                    {
                        "ts": ts,
                        "type": "bridge_status",
                        "detail": {
                            "phase": "reauth",
                            "password_updated": True,
                            "token_refreshed": True,
                        },
                    },
                )
            )
            tick += 2
            pipe.handle_line(
                encode_message(
                    "event",
                    {
                        "ts": f"2026-12-06T12:{min(59, tick % 60):02d}:00Z",
                        "type": "bridge_reconnected",
                        "detail": {
                            "attempt": 1,
                            "reason": "auth_refresh",
                            "resumed": True,
                        },
                    },
                )
            )
            continue

        if kind == "host_close":
            note("host_close")
            pipe.handle_line(
                encode_message(
                    "event",
                    {
                        "ts": f"2026-12-06T12:{min(59, tick % 60):02d}:00Z",
                        "type": EventType.MEETING_ENDED.value,
                        "detail": {"reason": "host_closed_room", "tick": tick},
                    },
                )
            )
            host_closed = True
            break

        if kind == "asr_hang":
            hang_s = 0.05 if ci_short else 0.12
            note("asr_hang", hang_s=hang_s)
            asr.request_hang(hang_s)

        if kind == "load_spike":
            note("load_spike", bursts=12)
            for _ in range(12):
                pid = f"p{rng.randrange(speakers)}"
                if pid not in active:
                    continue
                _pcm(pipe, pid=pid, seq=seq, seconds=chunk_s, amp=0.35)
                seq += 1

        if kind == "overflow":
            note("overflow")
            prev = pipe.max_queued_audio_seconds
            pipe.max_queued_audio_seconds = 0.3
            for _ in range(16):
                pid = f"p{rng.randrange(speakers)}"
                if pid not in active:
                    pid = next(iter(active)) if active else "p0"
                _pcm(pipe, pid=pid, seq=seq, seconds=0.4, amp=0.25)
                seq += 1
                pipe.note_queue_lag(30.0)
            pipe.max_queued_audio_seconds = prev

        if kind == "force_defer":
            note("force_defer")
            pipe.enter_deferred_asr(reason="chaos_force_defer")
            for _ in range(4):
                pid = next(iter(active)) if active else "p0"
                _pcm(pipe, pid=pid, seq=seq, seconds=chunk_s)
                seq += 1

        if kind == "sigterm_resume" and not resumed_once:
            note("sigterm_resume")
            resumed_once = True
            pipe.finish()
            pipe = _make_pipeline(
                store,
                asr,
                window_seconds=window_seconds,
                max_queued_audio_seconds=max_queued_audio_seconds,
                auto_defer=True,
            )
            for pid in list(active):
                _join(
                    pipe,
                    pid,
                    f"Участник-{int(pid[1:]) + 1}",
                    ts=f"2026-12-06T13:{min(59, tick % 60):02d}:00Z",
                )

        if kind == "bad_frame":
            note("bad_frame")
            for bad in (
                b"{not-json\n",
                b'{"v":1,"type":"pcm_frame","payload":{}}\n',
                b"\xff\xfe\x00\n",
                encode_message("event", {"ts": "bad", "type": "???"}),
            ):
                try:
                    pipe.handle_line(bad)
                except Exception as exc:  # noqa: BLE001 — chaos must not kill soak
                    note("bad_frame_raised", error=type(exc).__name__)

        if kind == "disk_full":
            # One ENOSPC on deferred WAV write must not kill the soak.
            import errno

            from jazz_scribe import audio_io

            note("disk_full")
            real_wav = audio_io.write_pcm16_wav

            def _boom_wav(*_a: Any, **_k: Any) -> None:
                raise OSError(errno.ENOSPC, "No space left on device")

            audio_io.write_pcm16_wav = _boom_wav  # type: ignore[assignment]
            try:
                if pipe.asr_mode == "live":
                    pipe.enter_deferred_asr(reason="chaos_disk_full")
                pid = next(iter(active)) if active else "p0"
                try:
                    _pcm(pipe, pid=pid, seq=seq, seconds=chunk_s)
                except OSError as exc:
                    note("disk_full_raised", error=type(exc).__name__, errno=exc.errno)
                seq += 1
            finally:
                audio_io.write_pcm16_wav = real_wav  # type: ignore[assignment]

        if kind == "read_only_dir":
            note("read_only_dir")
            ro = store.path / "readonly_probe"
            try:
                ro.mkdir(exist_ok=True)
                ro.chmod(0o555)
                blocked = False
                try:
                    (ro / "probe.txt").write_text("nope", encoding="utf-8")
                except OSError as exc:
                    blocked = True
                    note(
                        "read_only_blocked",
                        errno=getattr(exc, "errno", None),
                        error=type(exc).__name__,
                    )
                if not blocked:
                    note("read_only_unexpected_write")
            except OSError as exc:
                note("read_only_setup_failed", error=type(exc).__name__)
            finally:
                try:
                    ro.chmod(0o755)
                except OSError:
                    pass

        if kind == "clock_skew":
            # Wall-clock jumps must not crash ingest; events still land.
            note("clock_skew", past="2020-01-01T00:00:00Z", future="2030-06-01T12:00:00Z")
            for ts in ("2020-01-01T00:00:00Z", "2030-06-01T12:00:00Z"):
                pipe.handle_line(
                    encode_message(
                        "event",
                        {
                            "ts": ts,
                            "type": "bridge_status",
                            "detail": {"phase": "clock_skew_probe", "ts": ts},
                        },
                    )
                )

        if kind == "low_ram":
            # Simulate RSS overload alert → deferred (keep recording, catch-up later).
            from jazz_scribe.live_alerts import Alert

            note("low_ram", reason="rss_high")
            pipe._maybe_auto_defer_asr(
                [Alert(code="rss_high", level="warn", message="chaos low_ram")]
            )
            if pipe.asr_mode != "deferred":
                pipe.enter_deferred_asr(reason="chaos_low_ram")
            pid = next(iter(active)) if active else "p0"
            _pcm(pipe, pid=pid, seq=seq, seconds=chunk_s)
            seq += 1

        if kind == "participant_churn":
            note("participant_churn")
            victim = f"p{rng.randrange(speakers)}"
            ts = f"2026-12-06T12:{min(59, tick % 60):02d}:30Z"
            if victim in active and len(active) > 1:
                _leave(pipe, victim, f"Участник-{int(victim[1:]) + 1}", ts=ts)
                active.discard(victim)
            else:
                _join(pipe, victim, f"Участник-{int(victim[1:]) + 1}", ts=ts)
                active.add(victim)

        if active:
            pid = f"p{tick % speakers}"
            if pid not in active:
                pid = next(iter(active))
            try:
                _pcm(pipe, pid=pid, seq=seq, seconds=chunk_s)
            except Exception as exc:  # noqa: BLE001
                note("pcm_error", error=type(exc).__name__)
            seq += 1

        tick += 1
        if tick % 8 == 0:
            _grow_and_rotate_log()
        if tick % 32 == 0:
            release_asr_caches()
            now = rss_mb()
            if now is not None:
                peak_rss = now if peak_rss is None else max(peak_rss, now)

    if not host_closed:
        pipe.finish()
    else:
        # meeting_ended already called finish(); keep idempotent drain.
        pipe.finish()
    # Ensure rotation happened at least once for artifact checks on short runs.
    if not log_rotated:
        _grow_and_rotate_log()
        if not log_rotated:
            try:
                bridge_log.write_bytes(b"x" * (log_max_bytes + 64))
                log_rotated = rotate_log_file(
                    bridge_log, max_bytes=log_max_bytes, backups=2
                )
            except OSError:
                log_rotated = False
    _write_protocol(store)
    elapsed = time.perf_counter() - started
    now = rss_mb()
    if now is not None:
        peak_rss = now if peak_rss is None else max(peak_rss, now)
    snap = pipe.metrics_snapshot()
    artifact_bytes = _dir_bytes(store.path)
    metrics: dict[str, Any] = {
        "mode": "chaos-soak",
        "seed": seed,
        "hours": hours,
        "audio_budget_minutes": audio_budget_minutes,
        "ci_short": ci_short,
        "meeting_id": mid,
        "ticks": tick,
        "chaos_events": len(chaos_log),
        "chaos_kinds": sorted({c["kind"] for c in chaos_log}),
        "elapsed_seconds": round(elapsed, 4),
        "asr_calls": asr.calls,
        "peak_rss_mb": round(peak_rss, 2) if peak_rss is not None else None,
        "rss_before_mb": round(rss_before, 2) if rss_before is not None else None,
        "rss_growth_mb": (
            round(max(0.0, (peak_rss or 0) - (rss_before or 0)), 2)
            if peak_rss is not None and rss_before is not None
            else None
        ),
        "artifact_bytes": artifact_bytes,
        "artifact_cap_bytes": _ARTIFACT_CAP_BYTES,
        "log_rotated": log_rotated,
        "host_closed": host_closed,
        "asr_rtf": float(asr_rtf),
        "recording_state": pipe.recording_state,
        "median_rtf": snap.get("median_rtf"),
        "p50_latency_ms": snap.get("p50_latency_ms"),
        "max_latency_ms": snap.get("max_latency_ms"),
        "max_queue_lag_seconds": snap.get("max_queue_lag_seconds"),
        "lost_audio_seconds": snap.get("lost_audio_seconds"),
        "asr_chunks": snap.get("asr_chunks"),
        "asr_errors": snap.get("asr_errors"),
        "asr_timeouts": snap.get("asr_timeouts"),
        "overflow_drop_count": snap.get("overflow_drop_count"),
        "asr_mode": snap.get("asr_mode"),
        "deferred_segments_pending": snap.get("deferred_segments_pending"),
    }
    inv = check_invariants(store, metrics=metrics, chaos_log=chaos_log)
    report = {
        "ok": inv.ok,
        "failures": inv.failures,
        "checks": inv.checks,
        "chaos_log": chaos_log,
        **metrics,
    }
    store.write_meta(
        {
            "source": "chaos-soak",
            "app_version": __version__,
            **{k: v for k, v in report.items() if k != "chaos_log"},
            "chaos_log_len": len(chaos_log),
        }
    )
    (store.path / "chaos_log.json").write_text(
        json.dumps(chaos_log, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (store.path / "chaos_report.json").write_text(
        json.dumps(
            {k: v for k, v in report.items() if k != "chaos_log"},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return report


def run_seed_matrix(
    *,
    meetings_root: Path,
    seeds: tuple[int, ...] | list[int] = DEFAULT_SEEDS,
    hours: float = 3.0,
    ci_short: bool = False,
    **kwargs: Any,
) -> dict[str, Any]:
    """Run multiple seeds; return aggregate summary."""
    results: list[dict[str, Any]] = []
    for seed in seeds:
        results.append(
            run_chaos_soak(
                meetings_root=meetings_root,
                meeting_id=f"chaos-soak-s{seed}",
                seed=int(seed),
                hours=hours,
                ci_short=ci_short,
                **kwargs,
            )
        )
    failed = [r for r in results if not r.get("ok")]
    return {
        "ok": not failed,
        "seeds": list(seeds),
        "passed": len(results) - len(failed),
        "failed": len(failed),
        "failed_seeds": [r.get("seed") for r in failed],
        "results": [
            {k: v for k, v in r.items() if k != "chaos_log"} for r in results
        ],
    }


def run_auth_refresh_scenario(*, meetings_root: Path) -> dict[str, Any]:
    """Mid-meeting token/password expiry → reconnect without wiping transcript."""
    mid = "auth-refresh"
    store_path = meetings_root / mid
    if store_path.exists():
        shutil.rmtree(store_path)
    store = MeetingStore(meetings_root, mid)
    asr = ChaosMockAsr()
    pipe = _make_pipeline(
        store,
        asr,
        window_seconds=0.4,
        max_queued_audio_seconds=4.0,
        auto_defer=False,
    )
    chaos_log: list[dict[str, Any]] = []
    store.write_meta({"source": "auth-refresh-scenario", "app_version": __version__})
    ts0 = "2026-12-06T14:00:00Z"
    pipe.handle_line(
        encode_message(
            "event",
            {"ts": ts0, "type": "meeting_started", "detail": {"mode": "auth-refresh"}},
        )
    )
    _join(pipe, "p0", "Участник-1", ts=ts0)
    seq = 0
    for i in range(6):
        _pcm(pipe, pid="p0", seq=seq, seconds=0.5, amp=0.22 + 0.01 * (i % 3))
        seq += 1
        time.sleep(0.02)
    # Flush live ASR so transcript exists before reconnect.
    pipe.finish()
    before = _count_transcript_lines(store)
    # Resume same folder after credential rotation (no wipe).
    pipe = _make_pipeline(
        store,
        asr,
        window_seconds=0.4,
        max_queued_audio_seconds=4.0,
        auto_defer=False,
    )
    _join(pipe, "p0", "Участник-1", ts="2026-12-06T14:00:30Z")
    chaos_log.append({"kind": "auth_refresh", "phase": "auth_failed"})
    store.append_event(
        MeetingEvent(
            ts=_utc_now(),
            type="chaos_inject",
            detail={"kind": "auth_refresh", "phase": "auth_failed"},
        )
    )
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": "2026-12-06T14:00:31Z",
                "type": "bridge_status",
                "detail": {
                    "phase": "auth_failed",
                    "reason": "token_expired",
                    "password_stale": True,
                },
            },
        )
    )
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": "2026-12-06T14:00:32Z",
                "type": "bridge_status",
                "detail": {
                    "phase": "reauth",
                    "password_updated": True,
                    "token_refreshed": True,
                },
            },
        )
    )
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": "2026-12-06T14:00:33Z",
                "type": "bridge_reconnected",
                "detail": {"attempt": 1, "reason": "auth_refresh", "resumed": True},
            },
        )
    )
    for i in range(6):
        _pcm(pipe, pid="p0", seq=seq, seconds=0.5, amp=0.25 + 0.01 * (i % 3))
        seq += 1
        time.sleep(0.02)
    pipe.finish()
    _write_protocol(store)
    after = _count_transcript_lines(store)
    snap = pipe.metrics_snapshot()
    metrics: dict[str, Any] = {
        "mode": "auth-refresh",
        "meeting_id": mid,
        "transcript_before": before,
        "transcript_after": after,
        "require_transcript_preserved": True,
        "overflow_drop_count": snap.get("overflow_drop_count") or 0,
        "peak_rss_mb": snap.get("peak_rss_mb"),
        "artifact_bytes": _dir_bytes(store.path),
        "artifact_cap_bytes": _ARTIFACT_CAP_BYTES,
        "log_rotated": False,
    }
    inv = check_invariants(store, metrics=metrics, chaos_log=chaos_log)
    report = {
        "ok": inv.ok,
        "failures": inv.failures,
        "checks": inv.checks,
        **metrics,
        "recording_state": pipe.recording_state,
    }
    (store.path / "scenario_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


def run_network_drop_scenario(*, meetings_root: Path) -> dict[str, Any]:
    """Mid-meeting TCP/WebRTC drop → reconnect. Transcript and protocol stay.

    Sync ASR so the lines written before the drop are on disk without ``finish()``
    (finish would mark the meeting left). No room secrets.
    """
    mid = "network-drop"
    store_path = meetings_root / mid
    if store_path.exists():
        shutil.rmtree(store_path)
    store = MeetingStore(meetings_root, mid)
    asr = ChaosMockAsr()
    pipe = _make_pipeline(
        store,
        asr,
        window_seconds=0.4,
        max_queued_audio_seconds=4.0,
        auto_defer=False,
        async_asr=False,
    )
    chaos_log: list[dict[str, Any]] = []
    store.write_meta({"source": "network-drop-scenario", "app_version": __version__})
    ts0 = "2026-12-07T07:00:00Z"
    pipe.handle_line(
        encode_message(
            "event",
            {"ts": ts0, "type": "meeting_started", "detail": {"mode": "network-drop"}},
        )
    )
    _join(pipe, "p0", "Анна", ts=ts0)
    seq = 0
    for i in range(4):
        _pcm(pipe, pid="p0", seq=seq, seconds=0.5, amp=0.22 + 0.01 * (i % 3))
        seq += 1
    before = _count_transcript_lines(store)
    chaos_log.append({"kind": "network_drop", "phase": "down"})
    store.append_event(
        MeetingEvent(
            ts=_utc_now(),
            type="chaos_inject",
            detail={"kind": "network_drop", "phase": "down"},
        )
    )
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": "2026-12-07T07:01:00Z",
                "type": "bridge_status",
                "detail": {"phase": "network_drop", "tick": 1},
            },
        )
    )
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": "2026-12-07T07:01:05Z",
                "type": "bridge_reconnected",
                "detail": {"attempt": 1, "reason": "chaos_network_drop", "resumed": True},
            },
        )
    )
    for i in range(4):
        _pcm(pipe, pid="p0", seq=seq, seconds=0.5, amp=0.25 + 0.01 * (i % 3))
        seq += 1
    pipe.finish()
    _write_protocol(store)
    after = _count_transcript_lines(store)
    snap = pipe.metrics_snapshot()
    metrics: dict[str, Any] = {
        "mode": "network-drop",
        "meeting_id": mid,
        "transcript_before": before,
        "transcript_after": after,
        "require_transcript_preserved": True,
        "overflow_drop_count": snap.get("overflow_drop_count") or 0,
        "peak_rss_mb": snap.get("peak_rss_mb"),
        "artifact_bytes": _dir_bytes(store.path),
        "artifact_cap_bytes": _ARTIFACT_CAP_BYTES,
    }
    inv = check_invariants(store, metrics=metrics, chaos_log=chaos_log)
    report = {
        "ok": inv.ok,
        "failures": inv.failures,
        "checks": inv.checks,
        **metrics,
        "recording_state": pipe.recording_state,
    }
    (store.path / "scenario_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


def run_long_meeting_scenario(
    *,
    meetings_root: Path,
    hours: float = 3.0,
    ci_short: bool = False,
    meeting_id: str | None = None,
    seed: int = 20261206,
) -> dict[str, Any]:
    """Accelerated multi-hour soak with RSS / artifact / log-rotation checks."""
    mid = meeting_id or ("long-meeting-8h" if hours >= 8 else "long-meeting-3h")
    hours_requested = float(hours)
    report = run_chaos_soak(
        meetings_root=meetings_root,
        meeting_id=mid,
        seed=seed,
        hours=hours,
        speakers=4,
        ci_short=ci_short,
        # Force enough audio to rotate + measure without wall-clock hours.
        audio_budget_minutes=None if not ci_short else 0.2,
    )
    report["hours_requested"] = hours_requested
    report["require_log_rotation"] = True
    report["require_rss_growth_soft"] = True
    # Re-check with scenario-specific requirements.
    store = MeetingStore(meetings_root, mid)
    chaos_log = json.loads((store.path / "chaos_log.json").read_text(encoding="utf-8"))
    metrics = {
        **{k: v for k, v in report.items() if k not in {"ok", "failures", "checks", "chaos_log"}},
        "require_log_rotation": True,
        "require_rss_growth_soft": True,
        "log_rotated": report.get("log_rotated"),
        "artifact_bytes": report.get("artifact_bytes") or _dir_bytes(store.path),
        "artifact_cap_bytes": _ARTIFACT_CAP_BYTES,
    }
    inv = check_invariants(store, metrics=metrics, chaos_log=chaos_log)
    report["ok"] = inv.ok
    report["failures"] = inv.failures
    report["checks"] = inv.checks
    report["artifact_cap_bytes"] = _ARTIFACT_CAP_BYTES
    (store.path / "scenario_report.json").write_text(
        json.dumps(
            {k: v for k, v in report.items() if k != "chaos_log"},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return report


def run_eight_hour_scenario(
    *,
    meetings_root: Path,
    ci_short: bool = False,
) -> dict[str, Any]:
    """Accelerated 8h meeting soak (same invariants as 3–4h long-meeting)."""
    return run_long_meeting_scenario(
        meetings_root=meetings_root,
        hours=8.0,
        ci_short=ci_short,
        meeting_id="long-meeting-8h",
        seed=20261208,
    )


def run_eight_hour_timed_mock(
    *,
    meetings_root: Path,
    ci_short: bool = False,
    asr_rtf: float = 0.5,
) -> dict[str, Any]:
    """Accelerated 8h soak with timed mock ASR (sleep ≈ audio * rtf, capped)."""
    hours_requested = 8.0
    mid = "long-meeting-8h-timed"
    report = run_chaos_soak(
        meetings_root=meetings_root,
        meeting_id=mid,
        seed=20261208,
        hours=hours_requested,
        speakers=4,
        ci_short=ci_short,
        asr_rtf=asr_rtf if not ci_short else min(asr_rtf, 0.2),
        audio_budget_minutes=None if not ci_short else 0.2,
    )
    report["hours_requested"] = hours_requested
    report["require_log_rotation"] = True
    report["require_rss_growth_soft"] = True
    store = MeetingStore(meetings_root, mid)
    chaos_log = json.loads((store.path / "chaos_log.json").read_text(encoding="utf-8"))
    metrics = {
        **{k: v for k, v in report.items() if k not in {"ok", "failures", "checks", "chaos_log"}},
        "require_log_rotation": True,
        "require_rss_growth_soft": True,
        "log_rotated": report.get("log_rotated"),
        "artifact_bytes": report.get("artifact_bytes") or _dir_bytes(store.path),
        "artifact_cap_bytes": _ARTIFACT_CAP_BYTES,
    }
    inv = check_invariants(store, metrics=metrics, chaos_log=chaos_log)
    report["ok"] = inv.ok
    report["failures"] = inv.failures
    report["checks"] = inv.checks
    (store.path / "scenario_report.json").write_text(
        json.dumps(
            {k: v for k, v in report.items() if k != "chaos_log"},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return report


def run_dual_session_race(*, meetings_root: Path) -> dict[str, Any]:
    """Two mock sessions: no cross-folder leak; shared folder uses IO lock + dedupe."""
    failures: list[str] = []
    checks: dict[str, bool] = {}

    class _MarkerAsr(MockAsrEngine):
        def __init__(self, marker: str) -> None:
            super().__init__(phrases={"*": [marker, f"{marker}-b", f"{marker}-c"]})
            self.marker = marker

        def transcribe(self, segment: AudioSegment) -> str:  # noqa: ARG002
            return self.marker

    def _run_one(mid: str, marker: str, errors: list[str]) -> None:
        try:
            path = meetings_root / mid
            if path.exists():
                shutil.rmtree(path)
            store = MeetingStore(meetings_root, mid)
            asr = _MarkerAsr(marker)
            pipe = MeetingPipeline(
                store,
                asr,
                window_seconds=0.35,
                asr_profile="fast",
                async_asr=True,
                auto_defer_asr=False,
                max_queued_audio_seconds=4.0,
                segment_mode="fixed",
                names={"p0": mid},
            )
            store.write_meta({"source": "dual-session", "meeting_id": mid})
            ts = "2026-12-06T15:00:00Z"
            pipe.handle_line(
                encode_message(
                    "event",
                    {"ts": ts, "type": "meeting_started", "detail": {"mid": mid}},
                )
            )
            _join(pipe, "p0", mid, ts=ts)
            for seq in range(8):
                _pcm(pipe, pid="p0", seq=seq, seconds=0.4, amp=0.2)
                time.sleep(0.01)
            pipe.finish()
            _write_protocol(store)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{mid}:{type(exc).__name__}:{exc}")

    err_a: list[str] = []
    err_b: list[str] = []
    t_a = threading.Thread(target=_run_one, args=("dual-a", "dual-a-marker", err_a))
    t_b = threading.Thread(target=_run_one, args=("dual-b", "dual-b-marker", err_b))
    t_a.start()
    t_b.start()
    t_a.join(timeout=60)
    t_b.join(timeout=60)
    if err_a or err_b:
        failures.extend(err_a + err_b)

    text_a = (meetings_root / "dual-a" / "transcript.jsonl").read_text(encoding="utf-8")
    text_b = (meetings_root / "dual-b" / "transcript.jsonl").read_text(encoding="utf-8")
    leak = ("dual-b-marker" in text_a) or ("dual-a-marker" in text_b)
    checks["no_cross_meeting_leak"] = not leak
    if leak:
        failures.append("cross_meeting_transcript_leak")

    # Shared folder: sequential second pipeline (resume) must not wipe / double-fire.
    shared_id = "dual-shared"
    shared_path = meetings_root / shared_id
    if shared_path.exists():
        shutil.rmtree(shared_path)
    store = MeetingStore(meetings_root, shared_id)
    asr = ChaosMockAsr()
    pipe1 = _make_pipeline(
        store, asr, window_seconds=0.35, max_queued_audio_seconds=4.0, auto_defer=False
    )
    store.write_meta({"source": "dual-shared", "phase": 1})
    _join(pipe1, "p0", "Shared", ts="2026-12-06T15:10:00Z")
    for seq in range(4):
        _pcm(pipe1, pid="p0", seq=seq, seconds=0.4)
        time.sleep(0.01)
    pipe1.finish()
    before = _count_transcript_lines(store)
    # Second "bot" resumes same meeting folder (operator restart), not parallel WAV writers.
    pipe2 = _make_pipeline(
        store, asr, window_seconds=0.35, max_queued_audio_seconds=4.0, auto_defer=False
    )
    _join(pipe2, "p0", "Shared", ts="2026-12-06T15:10:30Z")
    for seq in range(4, 8):
        _pcm(pipe2, pid="p0", seq=seq, seconds=0.4)
        time.sleep(0.01)
    # Duplicate PCM replay (same seq/text risk) — pipeline consecutive dedupe.
    for seq in range(4, 6):
        _pcm(pipe2, pid="p0", seq=seq, seconds=0.4)
    pipe2.finish()
    after = _count_transcript_lines(store)
    checks["no_double_wav_writer_race"] = after >= before and pipe2.recording_state == "left"
    if after < before:
        failures.append("shared_folder_transcript_shrunk")

    inv = check_invariants(
        store,
        metrics={
            "overflow_drop_count": 0,
            "artifact_bytes": _dir_bytes(store.path),
            "artifact_cap_bytes": _ARTIFACT_CAP_BYTES,
        },
        chaos_log=[{"kind": "dual_session"}],
    )
    checks["shared_folder_dedupe"] = inv.checks.get("no_duplicate_utterances", False)
    if not checks["shared_folder_dedupe"]:
        failures.append("shared_folder_consecutive_dupes")
    if not inv.checks.get("protocol_assembled"):
        _write_protocol(store)

    ok = not failures and checks.get("no_cross_meeting_leak") and checks.get(
        "no_double_wav_writer_race"
    )
    report = {
        "ok": bool(ok),
        "failures": failures,
        "checks": checks,
        "mode": "dual-session-race",
        "transcript_shared_before": before,
        "transcript_shared_after": after,
    }
    (meetings_root / "dual-shared" / "scenario_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


def run_host_close_scenario(*, meetings_root: Path) -> dict[str, Any]:
    """Host closes room → meeting_ended finishes cleanly with protocol."""
    mid = "host-close"
    store_path = meetings_root / mid
    if store_path.exists():
        shutil.rmtree(store_path)
    store = MeetingStore(meetings_root, mid)
    asr = ChaosMockAsr()
    pipe = _make_pipeline(
        store,
        asr,
        window_seconds=0.4,
        max_queued_audio_seconds=4.0,
        auto_defer=False,
    )
    chaos_log: list[dict[str, Any]] = [{"kind": "host_close"}]
    store.write_meta({"source": "host-close-scenario", "app_version": __version__})
    ts0 = "2026-12-06T16:00:00Z"
    pipe.handle_line(
        encode_message(
            "event",
            {"ts": ts0, "type": "meeting_started", "detail": {"mode": "host-close"}},
        )
    )
    _join(pipe, "p0", "Участник-1", ts=ts0)
    for seq in range(5):
        _pcm(pipe, pid="p0", seq=seq, seconds=0.45)
        time.sleep(0.015)
    store.append_event(
        MeetingEvent(
            ts=_utc_now(),
            type="chaos_inject",
            detail={"kind": "host_close"},
        )
    )
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": "2026-12-06T16:00:20Z",
                "type": EventType.MEETING_ENDED.value,
                "detail": {"reason": "host_closed_room"},
            },
        )
    )
    # Late PCM after host close must not resurrect the session.
    try:
        _pcm(pipe, pid="p0", seq=99, seconds=0.25)
    except Exception:  # noqa: BLE001
        pass
    pipe.finish()
    _write_protocol(store)
    snap = pipe.metrics_snapshot()
    metrics: dict[str, Any] = {
        "mode": "host-close",
        "meeting_id": mid,
        "overflow_drop_count": snap.get("overflow_drop_count") or 0,
        "peak_rss_mb": snap.get("peak_rss_mb"),
        "artifact_bytes": _dir_bytes(store.path),
        "artifact_cap_bytes": _ARTIFACT_CAP_BYTES,
        "asr_chunks": snap.get("asr_chunks"),
    }
    inv = check_invariants(store, metrics=metrics, chaos_log=chaos_log)
    finished = pipe.recording_state == "left" and pipe._ended  # noqa: SLF001
    checks = dict(inv.checks)
    checks["host_close_finish"] = finished
    failures = list(inv.failures)
    if not finished:
        failures.append("host_close_did_not_finish")
    report = {
        "ok": not failures,
        "failures": failures,
        "checks": checks,
        "recording_state": pipe.recording_state,
        **metrics,
    }
    (store.path / "scenario_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report
