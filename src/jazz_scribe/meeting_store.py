"""Meeting folder layout and durable writers."""

from __future__ import annotations

import errno
import json
import os
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from jazz_scribe.chat_store import ChatRecord, ensure_chat_md_header
from jazz_scribe.file_lock import exclusive_file_lock
from jazz_scribe.fs_security import restrict_dir, restrict_file
from jazz_scribe.manual_notes import (
    MANUAL_NOTES_BASENAME,
    append_manual_note,
    read_manual_notes,
)
from jazz_scribe.session_id import sanitize_meeting_folder_name
from jazz_scribe.types import MeetingEvent, ParticipantRecord, TranscriptSegment
from jazz_scribe.win_path import ensure_artifact_path, ensure_dir

# Windows sharing violation (AV / Explorer / second process holding the target).
_WINERROR_SHARING_VIOLATION = 32
_RETRYABLE_ERRNOS = frozenset(
    {
        errno.EACCES,
        errno.EPERM,
        getattr(errno, "EBUSY", 16),
        getattr(errno, "EAGAIN", 11),
    }
)
_ATOMIC_BASENAMES = (
    "participants.json",
    "run_meta.json",
    "protocol.json",
    "protocol.md",
)


def _is_transient_share_lock(exc: BaseException) -> bool:
    """True for antivirus / Explorer / WinError 32 style locks (also Linux mocks)."""
    if not isinstance(exc, OSError):
        return False
    if getattr(exc, "winerror", None) == _WINERROR_SHARING_VIOLATION:
        return True
    return getattr(exc, "errno", None) in _RETRYABLE_ERRNOS


def _replace_with_share_retry(
    tmp: Path,
    path: Path,
    *,
    attempts: int = 8,
    base_delay_s: float = 0.05,
) -> None:
    """``os.replace`` with backoff when the destination is briefly locked."""
    last: OSError | None = None
    for i in range(max(1, attempts)):
        try:
            os.replace(tmp, path)
            return
        except OSError as exc:
            last = exc
            if not _is_transient_share_lock(exc) or i + 1 >= attempts:
                raise
            time.sleep(base_delay_s * (1.5**i))
    if last is not None:  # pragma: no cover - loop always raises or returns
        raise last


class MeetingStore:
    """Owns ``meetings/<id>/`` artifacts. Appends are flushed immediately."""

    def __init__(self, root: Path, meeting_id: str) -> None:
        self.meeting_id = sanitize_meeting_folder_name(meeting_id)
        root = ensure_artifact_path(Path(root))
        ensure_dir(root)
        restrict_dir(root)
        self.path = ensure_artifact_path(root / self.meeting_id)
        ensure_dir(self.path)
        restrict_dir(self.path)
        self.participants_path = self.path / "participants.json"
        self.events_path = self.path / "events.jsonl"
        self.transcript_jsonl_path = self.path / "transcript.jsonl"
        self.transcript_md_path = self.path / "transcript.md"
        self.chat_jsonl_path = self.path / "chat.jsonl"
        self.chat_md_path = self.path / "chat.md"
        self.protocol_json_path = self.path / "protocol.json"
        self.protocol_md_path = self.path / "protocol.md"
        self.manual_notes_path = self.path / MANUAL_NOTES_BASENAME
        self.meta_path = self.path / "run_meta.json"
        self._writer_lock_path = self.path / ".writer.lock"
        # Serialize writers: async ASR worker + ingest thread share JSONL files.
        # Cross-process: exclusive_file_lock so a second jazz-scribe on the same
        # meeting folder cannot interleave appends (Windows AV / dual live).
        self._io_lock = threading.Lock()
        self._seen_chat_ids: set[str] = set()
        # Crash / kill mid-replace can leave ``*.tmp``; drop known orphans on open.
        self._cleanup_orphan_atomic_tmps()
        # Seed empty artifacts under the cross-process lock (two lives, one folder).
        with self._writer_guard():
            if not self.participants_path.exists():
                self._write_json(self.participants_path, [])
            if not self.transcript_md_path.exists():
                self.transcript_md_path.write_text("", encoding="utf-8")
                restrict_file(self.transcript_md_path)
            if not self.chat_md_path.exists():
                ensure_chat_md_header(self.chat_md_path, self.meeting_id)
                restrict_file(self.chat_md_path)
        # Resume same meeting folder: seed chat dedupe from existing jsonl.
        self._seed_seen_chat_ids()

    @contextmanager
    def _writer_guard(self) -> Iterator[None]:
        with self._io_lock:
            with exclusive_file_lock(self._writer_lock_path, timeout_s=60.0, poll_s=0.02):
                yield

    def _seed_seen_chat_ids(self) -> None:
        if not self.chat_jsonl_path.is_file():
            return
        try:
            for line in self.chat_jsonl_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    mid = str(row.get("message_id") or "")
                    if mid:
                        self._seen_chat_ids.add(mid)
        except OSError:
            return

    def known_chat_message_ids(self) -> set[str]:
        """Message ids already on disk (for pipeline resume dedupe)."""
        return set(self._seen_chat_ids)

    def write_meta(self, meta: dict[str, Any]) -> None:
        with self._writer_guard():
            self._write_json_atomic(self.meta_path, meta)

    @staticmethod
    def _write_json_atomic(path: Path, payload: Any) -> None:
        """Write JSON via temp+fsync+replace so a crash mid-write leaves prior meta intact."""
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        data = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        try:
            with tmp.open("w", encoding="utf-8", newline="\n") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            _replace_with_share_retry(tmp, path)
        except OSError:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        restrict_file(path)

    def save_participants(self, participants: list[ParticipantRecord]) -> None:
        payload = []
        for p in participants:
            row: dict[str, object] = {
                "id": p.id,
                "name": p.name,
                "joined_at": p.joined_at,
                "left_at": p.left_at,
                "rejoin_count": p.rejoin_count,
            }
            identity = getattr(p, "identity", None)
            if identity:
                row["identity"] = identity
            aliases = list(getattr(p, "aliases", None) or [])
            if aliases:
                row["aliases"] = aliases
            payload.append(row)
        with self._writer_guard():
            self._write_json(self.participants_path, payload)

    def append_event(self, event: MeetingEvent) -> None:
        with self._writer_guard():
            self._append_jsonl(self.events_path, event.to_dict())

    def append_transcript_segment(self, segment: TranscriptSegment) -> None:
        with self._writer_guard():
            self._append_jsonl(self.transcript_jsonl_path, segment.to_dict())
            MeetingStore._heal_trailing_partial(self.transcript_md_path)
            # OneDrive / Explorer can lock the markdown the same way as JSONL.
            MeetingStore._append_text(
                self.transcript_md_path, segment.markdown_line() + "\n"
            )

    def append_chat(self, record: ChatRecord, *, dedupe: bool = True) -> bool:
        """Append chat.jsonl + chat.md. Returns False if skipped (dedupe)."""
        with self._writer_guard():
            if dedupe and record.kind == "message" and record.message_id in self._seen_chat_ids:
                return False
            if record.kind == "message":
                self._seen_chat_ids.add(record.message_id)
            ensure_chat_md_header(self.chat_md_path, self.meeting_id)
            self._append_jsonl(self.chat_jsonl_path, record.to_dict())
            MeetingStore._heal_trailing_partial(self.chat_md_path)
            # Same OneDrive / Explorer retry as transcript.md.
            MeetingStore._append_text(self.chat_md_path, record.markdown_line() + "\n")
            restrict_file(self.chat_jsonl_path)
            restrict_file(self.chat_md_path)
            return True

    def write_protocol(self, protocol_dict: dict[str, Any], markdown: str) -> None:
        with self._writer_guard():
            self._write_json(self.protocol_json_path, protocol_dict)
            self._write_text_atomic(self.protocol_md_path, markdown)
            restrict_file(self.protocol_md_path)

    def append_manual_note(self, record: dict[str, Any]) -> None:
        """Append operator note to fixed ``manual_notes.jsonl`` under meeting dir."""
        with self._writer_guard():
            append_manual_note(self.manual_notes_path, record)
            restrict_file(self.manual_notes_path)

    def read_manual_notes(self) -> list[dict[str, Any]]:
        return read_manual_notes(self.manual_notes_path)

    def read_meta(self) -> dict[str, Any]:
        """Load run_meta.json; empty dict on missing/corrupt/truncated files."""
        return self._read_json_object(self.meta_path)

    def read_transcript_lines(self) -> list[str]:
        if not self.transcript_md_path.exists():
            return []
        try:
            text = self.transcript_md_path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            return []
        return [ln.rstrip("\r\n") for ln in text.splitlines() if ln.strip()]

    def read_participants_raw(self) -> list[dict[str, Any]]:
        if not self.participants_path.exists():
            return []
        try:
            data = json.loads(self.participants_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
            return []
        return data if isinstance(data, list) else []

    def read_jsonl_objects(self, path: Path) -> list[dict[str, Any]]:
        """Read JSONL skipping blank/corrupt/truncated lines (no raise)."""
        if not path.is_file():
            return []
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            return []
        out: list[dict[str, Any]] = []
        for line in text.splitlines():
            raw = line.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                out.append(obj)
        return out

    def read_transcript_segments(self) -> list[dict[str, Any]]:
        """Soft-load transcript.jsonl including legacy 0.1.x rows (no raw_text)."""
        return self.read_jsonl_objects(self.transcript_jsonl_path)

    def read_events(self) -> list[dict[str, Any]]:
        return self.read_jsonl_objects(self.events_path)

    @staticmethod
    def _read_json_object(path: Path) -> dict[str, Any]:
        if not path.is_file():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _cleanup_orphan_atomic_tmps(self) -> None:
        """Remove leftover ``artifact.tmp`` from a prior crash (Windows AV may hold briefly)."""
        for name in _ATOMIC_BASENAMES:
            orphan = self.path / f"{name}.tmp"
            try:
                if orphan.is_file():
                    orphan.unlink()
            except OSError:
                pass

    @staticmethod
    def _write_text_atomic(path: Path, text: str) -> None:
        """Write via ``*.tmp`` + fsync + ``os.replace`` so a mid-write kill keeps the old file.

        Retries replace when the destination is briefly locked (WinError 32 / AV).
        Always best-effort removes ``*.tmp`` after success or permanent failure.
        """
        tmp = path.with_name(path.name + ".tmp")
        try:
            with tmp.open("w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
                fh.flush()
                os.fsync(fh.fileno())
            _replace_with_share_retry(tmp, path)
        except OSError:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        else:
            try:
                if tmp.exists():  # pragma: no cover - replace usually removes tmp
                    tmp.unlink(missing_ok=True)
            except OSError:
                pass

    @staticmethod
    def _write_json(path: Path, payload: Any) -> None:
        text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        MeetingStore._write_text_atomic(path, text)
        restrict_file(path)

    @staticmethod
    def _heal_trailing_partial(path: Path) -> None:
        """Seal a crash-truncated last line so the next append starts cleanly.

        Soft readers already skip corrupt JSONL rows. Without this heal, a
        mid-write kill that left no trailing newline causes the next JSONL or
        markdown append to fuse into that partial line (lost record / glued
        utterances).
        """
        try:
            if not path.is_file() or path.stat().st_size == 0:
                return
        except OSError:
            return
        try:
            with path.open("rb+") as fh:
                fh.seek(0, os.SEEK_END)
                if fh.tell() == 0:
                    return
                fh.seek(-1, os.SEEK_END)
                if fh.read(1) in (b"\n", b"\r"):
                    return
                fh.write(b"\n")
                fh.flush()
                try:
                    os.fsync(fh.fileno())
                except OSError:
                    pass
        except OSError:
            return

    @staticmethod
    def _append_text(path: Path, text: str, *, restrict: bool = False) -> None:
        """Append text, retrying a brief OneDrive / antivirus share lock."""
        last: OSError | None = None
        for i in range(8):
            try:
                with path.open("a", encoding="utf-8", newline="\n") as fh:
                    fh.write(text)
                    fh.flush()
                    try:
                        os.fsync(fh.fileno())
                    except OSError:
                        pass
                if restrict:
                    restrict_file(path)
                return
            except OSError as exc:
                last = exc
                if not _is_transient_share_lock(exc) or i + 1 >= 8:
                    raise
                time.sleep(0.05 * (1.5**i))
        if last is not None:  # pragma: no cover
            raise last

    @staticmethod
    def _append_jsonl(path: Path, payload: dict[str, Any]) -> None:
        """Append one JSONL row; retry open/write on transient share locks (AV)."""
        MeetingStore._heal_trailing_partial(path)
        line = json.dumps(payload, ensure_ascii=False) + "\n"
        MeetingStore._append_text(path, line, restrict=True)
