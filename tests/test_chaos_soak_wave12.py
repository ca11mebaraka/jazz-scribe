"""Wave 12: chaos-soak CLI + invariants + overflow log regression."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.audio_path import tone_pcm
from jazz_scribe.chaos_soak import (
    NIGHTLY_SEEDS,
    check_invariants,
    run_chaos_soak,
    run_seed_matrix,
)
from jazz_scribe.cli import main
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.transport import encode_message, encode_pcm_frame
from jazz_scribe.types import EventType


def test_overflow_always_logs_event(tmp_path: Path) -> None:
    """Regression: every overflow drop batch writes events.jsonl (not console-only)."""
    store = MeetingStore(tmp_path, "ovf-log")

    class _Slow:
        name = "mock"
        model = "x"
        cpu_threads = 1

        def set_profile(self, profile: str) -> None:
            return None

        def transcribe(self, segment):  # noqa: ANN001
            import time

            time.sleep(0.05)
            return "медленно"

    pipe = MeetingPipeline(
        store,
        _Slow(),  # type: ignore[arg-type]
        window_seconds=0.2,
        async_asr=True,
        auto_defer_asr=False,
        max_queued_audio_seconds=0.4,
        segment_mode="fixed",
        names={"p0": "A"},
    )
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": "2026-12-06T12:00:00Z",
                "type": "participant_joined",
                "participant_id": "p0",
                "participant_name": "A",
            },
        )
    )
    for seq in range(20):
        pipe.handle_line(
            encode_pcm_frame(
                participant_id="p0",
                seq=seq,
                sample_rate=16_000,
                pcm16_le=tone_pcm(16_000, 0.3, amp=0.2),
            )
        )
    pipe.finish()
    meta = json.loads(store.meta_path.read_text(encoding="utf-8"))
    drops = int(meta.get("overflow_drop_count") or 0)
    events = [
        e for e in store.read_events() if e.get("type") == EventType.ASR_QUEUE_OVERFLOW.value
    ]
    assert drops >= 1
    assert len(events) >= 1


def test_chaos_soak_ci_short_seed(tmp_path: Path) -> None:
    report = run_chaos_soak(
        meetings_root=tmp_path,
        seed=1,
        hours=0.05,
        ci_short=True,
    )
    assert report["ok"], report.get("failures")
    assert report["checks"]["protocol_assembled"]
    assert report["checks"]["lost_audio_logged"]
    assert report["checks"]["no_hung_asr_workers"]
    assert Path(tmp_path, "chaos-soak-s1", "chaos_report.json").is_file()


def test_chaos_soak_nightly_matrix(tmp_path: Path) -> None:
    summary = run_seed_matrix(
        meetings_root=tmp_path,
        seeds=NIGHTLY_SEEDS,
        hours=0.05,
        ci_short=True,
    )
    if not summary["ok"]:
        details = [
            {
                "seed": r.get("seed"),
                "failures": r.get("failures"),
                "checks": r.get("checks"),
            }
            for r in summary.get("results") or []
            if not r.get("ok")
        ]
        raise AssertionError(f"failed_seeds={summary.get('failed_seeds')} details={details}")
    assert summary["passed"] == len(NIGHTLY_SEEDS)


def test_chaos_soak_cli_short(tmp_path: Path) -> None:
    code = main(
        [
            "chaos-soak",
            "--seed",
            "8",
            "--hours",
            "0.05",
            "--ci-short",
            "--meetings-root",
            str(tmp_path),
        ]
    )
    assert code == 0
    assert (tmp_path / "chaos-soak-s8" / "protocol.md").is_file()


def test_check_invariants_requires_chaos_log(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "empty-inv")
    store.write_meta({"source": "x"})
    inv = check_invariants(store, metrics={"overflow_drop_count": 0}, chaos_log=[])
    assert not inv.ok
    assert "no_chaos_events_injected" in inv.failures
