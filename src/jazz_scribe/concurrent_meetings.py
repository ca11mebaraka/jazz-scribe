"""Helpers for running two+ meetings on one process / machine."""

from __future__ import annotations

import socket
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jazz_scribe.asr.config import AsrConfig
from jazz_scribe.asr.pool import acquire_shared_asr, release_shared_asr
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.secret_scrub import sanitize_meeting_title


@dataclass
class MeetingSession:
    meeting_id: str
    store: MeetingStore
    pipeline: MeetingPipeline
    port: int | None
    asr_config: AsrConfig

    def finish(self) -> None:
        try:
            self.pipeline.finish()
        finally:
            release_shared_asr(self.pipeline.asr, self.asr_config)

    def crash_cleanup(self) -> None:
        self.pipeline.crash_cleanup()
        release_shared_asr(self.pipeline.asr, self.asr_config)


def pick_free_port(host: str = "127.0.0.1") -> int:
    """Bind ephemeral port so concurrent ingest servers do not collide."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def start_meeting_session(
    meetings_root: Path,
    meeting_id: str,
    *,
    asr_config: AsrConfig | None = None,
    allocate_port: bool = True,
    async_asr: bool = False,
    window_seconds: float = 1.0,
    meta: dict[str, Any] | None = None,
) -> MeetingSession:
    """Create an isolated meeting folder + pipeline; optionally reserve a TCP port."""
    cfg = asr_config or AsrConfig(engine="mock")
    mid = sanitize_meeting_title(meeting_id)
    store = MeetingStore(Path(meetings_root), mid)
    if meta:
        store.write_meta(meta)
    asr = acquire_shared_asr(cfg)
    pipeline = MeetingPipeline(
        store,
        asr,
        window_seconds=window_seconds,
        async_asr=async_asr,
    )
    port = pick_free_port() if allocate_port else None
    return MeetingSession(
        meeting_id=mid,
        store=store,
        pipeline=pipeline,
        port=port,
        asr_config=cfg,
    )


def run_concurrent_sessions(
    sessions: list[MeetingSession],
    worker: Any,
) -> list[BaseException | None]:
    """Run ``worker(session)`` on each session in parallel; collect errors."""
    errors: list[BaseException | None] = [None] * len(sessions)

    def _run(idx: int, session: MeetingSession) -> None:
        try:
            worker(session)
        except BaseException as exc:  # noqa: BLE001 — surface to caller
            errors[idx] = exc

    threads = [
        threading.Thread(target=_run, args=(i, s), name=f"meeting-{s.meeting_id}")
        for i, s in enumerate(sessions)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=120)
    return errors
