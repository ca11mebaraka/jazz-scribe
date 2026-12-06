"""Meeting folder layout and durable writers."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

from jazz_scribe.chat_store import ChatRecord, ensure_chat_md_header
from jazz_scribe.fs_security import restrict_dir, restrict_file
from jazz_scribe.session_id import sanitize_meeting_folder_name
from jazz_scribe.types import MeetingEvent, ParticipantRecord, TranscriptSegment


class MeetingStore:
    """Owns ``meetings/<id>/`` artifacts. Appends are flushed immediately."""

    def __init__(self, root: Path, meeting_id: str) -> None:
        self.meeting_id = sanitize_meeting_folder_name(meeting_id)
        root = Path(root)
        root.mkdir(parents=True, exist_ok=True)
        restrict_dir(root)
        self.path = root / self.meeting_id
        self.path.mkdir(parents=True, exist_ok=True)
        restrict_dir(self.path)
        self.participants_path = self.path / "participants.json"
        self.events_path = self.path / "events.jsonl"
        self.transcript_jsonl_path = self.path / "transcript.jsonl"
        self.transcript_md_path = self.path / "transcript.md"
        self.chat_jsonl_path = self.path / "chat.jsonl"
        self.chat_md_path = self.path / "chat.md"
        self.protocol_json_path = self.path / "protocol.json"
        self.protocol_md_path = self.path / "protocol.md"
        self.meta_path = self.path / "run_meta.json"
        # Serialize writers: async ASR worker + ingest thread share JSONL files.
        self._io_lock = threading.Lock()
        self._seen_chat_ids: set[str] = set()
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
        with self._io_lock:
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
            os.replace(tmp, path)
        except OSError:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        restrict_file(path)

    def save_participants(self, participants: list[ParticipantRecord]) -> None:
        payload = [
            {
                "id": p.id,
                "name": p.name,
                "joined_at": p.joined_at,
                "left_at": p.left_at,
                "rejoin_count": p.rejoin_count,
            }
            for p in participants
        ]
        with self._io_lock:
            self._write_json(self.participants_path, payload)

    def append_event(self, event: MeetingEvent) -> None:
        with self._io_lock:
            self._append_jsonl(self.events_path, event.to_dict())

    def append_transcript_segment(self, segment: TranscriptSegment) -> None:
        with self._io_lock:
            self._append_jsonl(self.transcript_jsonl_path, segment.to_dict())
            MeetingStore._heal_trailing_partial(self.transcript_md_path)
            with self.transcript_md_path.open("a", encoding="utf-8", newline="\n") as fh:
                fh.write(segment.markdown_line() + "\n")
                fh.flush()

    def append_chat(self, record: ChatRecord, *, dedupe: bool = True) -> bool:
        """Append chat.jsonl + chat.md. Returns False if skipped (dedupe)."""
        with self._io_lock:
            if dedupe and record.kind == "message" and record.message_id in self._seen_chat_ids:
                return False
            if record.kind == "message":
                self._seen_chat_ids.add(record.message_id)
            ensure_chat_md_header(self.chat_md_path, self.meeting_id)
            self._append_jsonl(self.chat_jsonl_path, record.to_dict())
            MeetingStore._heal_trailing_partial(self.chat_md_path)
            with self.chat_md_path.open("a", encoding="utf-8", newline="\n") as fh:
                fh.write(record.markdown_line() + "\n")
                fh.flush()
            restrict_file(self.chat_jsonl_path)
            restrict_file(self.chat_md_path)
            return True

    def write_protocol(self, protocol_dict: dict[str, Any], markdown: str) -> None:
        with self._io_lock:
            self._write_json(self.protocol_json_path, protocol_dict)
            self._write_text_atomic(self.protocol_md_path, markdown)
            restrict_file(self.protocol_md_path)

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

    @staticmethod
    def _write_text_atomic(path: Path, text: str) -> None:
        """Write via ``*.tmp`` + fsync + ``os.replace`` so a mid-write kill keeps the old file."""
        tmp = path.with_name(path.name + ".tmp")
        with tmp.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)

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
    def _append_jsonl(path: Path, payload: dict[str, Any]) -> None:
        MeetingStore._heal_trailing_partial(path)
        with path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
        restrict_file(path)
