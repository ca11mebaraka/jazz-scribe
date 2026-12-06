"""Two OS processes on one meeting session (Windows dual-live risk), via flock."""

from __future__ import annotations

import json
import multiprocessing as mp
import os
import time
from pathlib import Path

import pytest

from jazz_scribe.file_lock import exclusive_file_lock
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.types import MeetingEvent


def _lock_holder(lock: str, held: object, release: object) -> None:
    with exclusive_file_lock(Path(lock), timeout_s=5.0, poll_s=0.01):
        held.set()  # type: ignore[attr-defined]
        assert release.wait(timeout=5.0)  # type: ignore[attr-defined]
        time.sleep(0.05)


def _lock_waiter(lock: str, held: object, second_got: object) -> None:
    assert held.wait(timeout=5.0)  # type: ignore[attr-defined]
    with exclusive_file_lock(Path(lock), timeout_s=5.0, poll_s=0.01):
        second_got.set()  # type: ignore[attr-defined]


def test_exclusive_file_lock_blocks_second_holder(tmp_path: Path) -> None:
    lock = tmp_path / "x.lock"
    ctx = mp.get_context("spawn")
    held = ctx.Event()
    release = ctx.Event()
    second_got = ctx.Event()
    p1 = ctx.Process(target=_lock_holder, args=(str(lock), held, release))
    p2 = ctx.Process(target=_lock_waiter, args=(str(lock), held, second_got))
    p1.start()
    p2.start()
    assert held.wait(timeout=5.0)
    # While holder is alive, waiter must not have the lock yet.
    time.sleep(0.15)
    assert not second_got.is_set()
    release.set()
    p1.join(timeout=5.0)
    p2.join(timeout=5.0)
    assert p1.exitcode == 0 and p2.exitcode == 0
    assert second_got.is_set()


def test_exclusive_file_lock_timeout(tmp_path: Path) -> None:
    lock = tmp_path / "t.lock"
    with exclusive_file_lock(lock, timeout_s=1.0):
        with pytest.raises(TimeoutError):
            with exclusive_file_lock(lock, timeout_s=0.15, poll_s=0.02):
                pass  # pragma: no cover


def _append_events_worker(root: str, meeting_id: str, n: int, tag: str) -> None:
    store = MeetingStore(Path(root), meeting_id)
    for i in range(n):
        store.append_event(
            MeetingEvent(
                ts=f"{tag}-{i:04d}",
                type="ping",
                detail={"i": i, "tag": tag, "pid": os.getpid()},
            )
        )


def test_two_processes_same_session_jsonl_intact(tmp_path: Path) -> None:
    """Two processes append to the same meeting; every line must parse as JSON."""
    mid = "shared-session"
    # Seed folder so both children open an existing meeting.
    MeetingStore(tmp_path, mid).write_meta({"source": "cross-process"})
    n = 40
    ctx = mp.get_context("spawn")
    p_a = ctx.Process(target=_append_events_worker, args=(str(tmp_path), mid, n, "a"))
    p_b = ctx.Process(target=_append_events_worker, args=(str(tmp_path), mid, n, "b"))
    p_a.start()
    p_b.start()
    p_a.join(timeout=30.0)
    p_b.join(timeout=30.0)
    assert p_a.exitcode == 0 and p_b.exitcode == 0

    store = MeetingStore(tmp_path, mid)
    raw = store.events_path.read_text(encoding="utf-8")
    lines = [ln for ln in raw.splitlines() if ln.strip()]
    parsed = [json.loads(ln) for ln in lines]
    tags = [r["detail"]["tag"] for r in parsed if r.get("type") == "ping"]
    assert tags.count("a") == n
    assert tags.count("b") == n
    assert len(tags) == 2 * n
