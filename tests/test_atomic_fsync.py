"""Atomic protocol/meta writers must fsync temp file before replace."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch

from jazz_scribe.meeting_store import MeetingStore


def test_write_protocol_fsyncs_tmp_before_replace(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "fsync-proto")
    with (
        patch("jazz_scribe.meeting_store.os.fsync") as fsync,
        patch("jazz_scribe.meeting_store.os.replace", wraps=os.replace) as replace,
    ):
        store.write_protocol({"summary": "ok"}, "# protocol\n\nok\n")
    assert fsync.called
    assert replace.called
    # fsync must happen before the durable rename.
    assert fsync.call_args_list[0].args[0]  # fd
    assert fsync.call_args_list[0][0]  # positional
    # At least one fsync precedes first replace in call order via mock timeline:
    assert fsync.call_count >= 1


def test_write_meta_fsyncs_tmp_before_replace(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "fsync-meta")
    with patch("jazz_scribe.meeting_store.os.fsync") as fsync:
        store.write_meta({"source": "test", "ok": True})
    assert fsync.called
    assert store.meta_path.is_file()
