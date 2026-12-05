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
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline, _utc_now
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.transport import encode_message, encode_pcm_frame
from jazz_scribe.types import EventType, MeetingEvent

# Canonical seeds for the full 10-seed report (wave 12).
DEFAULT_SEEDS: tuple[int, ...] = (1, 2, 3, 5, 8, 13, 21, 34, 55, 89)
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
)

_RSS_PEAK_HARD_MB = 2048.0


@dataclass(slots=True)
class InvariantResult:
    ok: bool
    failures: list[str] = field(default_factory=list)
    checks: dict[str, bool] = field(default_factory=dict)


class ChaosMockAsr(MockAsrEngine):
    """Mock ASR with injectable hang / slowdown (no models)."""

    name = "mock"
    model = "chaos-fixture"

    def __init__(self) -> None:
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

    def request_hang(self, seconds: float) -> None:
        with self._lock:
            self.hang_seconds = max(0.0, float(seconds))

    def transcribe(self, segment: AudioSegment) -> str:
        with self._lock:
            self.calls += 1
            delay = self.hang_seconds
            self.hang_seconds = 0.0
        if delay > 0:
            time.sleep(delay)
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

    hung = _alive_asr_workers()
    checks["no_hung_asr_workers"] = not hung
    if hung:
        failures.append(f"hung_asr_workers:{hung}")

    checks["chaos_injected"] = bool(chaos_log)
    if not chaos_log:
        failures.append("no_chaos_events_injected")

    return InvariantResult(ok=not failures, failures=failures, checks=checks)


def _write_protocol(store: MeetingStore) -> None:
    from jazz_scribe.llm import ProtocolBuilder, default_config, render_protocol_md

    builder = ProtocolBuilder(default_config(provider="none"))
    protocol = builder.build(
        transcript_lines=store.read_transcript_lines(),
        participants=store.read_participants_raw(),
    )
    store.write_protocol(protocol.to_dict(), render_protocol_md(protocol))


def _make_pipeline(
    store: MeetingStore,
    asr: ChaosMockAsr,
    *,
    window_seconds: float,
    max_queued_audio_seconds: float,
    auto_defer: bool,
) -> MeetingPipeline:
    return MeetingPipeline(
        store,
        asr,
        window_seconds=window_seconds,
        asr_profile="fast",
        async_asr=True,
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
    asr = ChaosMockAsr()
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

    def note(kind: str, **detail: Any) -> None:
        chaos_log.append({"tick": tick, "kind": kind, **detail})
        store.append_event(
            MeetingEvent(
                ts=_utc_now(),
                type="chaos_inject",
                detail={"kind": kind, "tick": tick, **detail},
            )
        )

    while tick < n_chunks:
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
        if tick % 32 == 0:
            release_asr_caches()
            now = rss_mb()
            if now is not None:
                peak_rss = now if peak_rss is None else max(peak_rss, now)

    pipe.finish()
    _write_protocol(store)
    elapsed = time.perf_counter() - started
    now = rss_mb()
    if now is not None:
        peak_rss = now if peak_rss is None else max(peak_rss, now)
    snap = pipe.metrics_snapshot()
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
