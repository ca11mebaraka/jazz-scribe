"""Meeting folder layout and durable writers."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from jazz_scribe.fs_security import restrict_dir, restrict_file
from jazz_scribe.types import MeetingEvent, ParticipantRecord, TranscriptSegment


class MeetingStore:
    """Owns ``meetings/<id>/`` artifacts. Appends are flushed immediately."""

    def __init__(self, root: Path, meeting_id: str) -> None:
        self.meeting_id = meeting_id
        self.path = root / meeting_id
        self.path.mkdir(parents=True, exist_ok=True)
        restrict_dir(self.path)
        self.participants_path = self.path / "participants.json"
        self.events_path = self.path / "events.jsonl"
        self.transcript_jsonl_path = self.path / "transcript.jsonl"
        self.transcript_md_path = self.path / "transcript.md"
        self.protocol_json_path = self.path / "protocol.json"
        self.protocol_md_path = self.path / "protocol.md"
        self.meta_path = self.path / "run_meta.json"
        # Serialize writers: async ASR worker + ingest thread share JSONL files.
        self._io_lock = threading.Lock()
        if not self.participants_path.exists():
            self._write_json(self.participants_path, [])
        if not self.transcript_md_path.exists():
            self.transcript_md_path.write_text("", encoding="utf-8")
            restrict_file(self.transcript_md_path)

    def write_meta(self, meta: dict[str, Any]) -> None:
        with self._io_lock:
            self._write_json(self.meta_path, meta)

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
            with self.transcript_md_path.open("a", encoding="utf-8") as fh:
                fh.write(segment.markdown_line() + "\n")
                fh.flush()

    def write_protocol(self, protocol_dict: dict[str, Any], markdown: str) -> None:
        with self._io_lock:
            self._write_json(self.protocol_json_path, protocol_dict)
            self.protocol_md_path.write_text(markdown, encoding="utf-8")
            restrict_file(self.protocol_md_path)

    def read_transcript_lines(self) -> list[str]:
        if not self.transcript_md_path.exists():
            return []
        return [
            ln.rstrip("\n")
            for ln in self.transcript_md_path.read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]

    def read_participants_raw(self) -> list[dict[str, Any]]:
        if not self.participants_path.exists():
            return []
        data = json.loads(self.participants_path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []

    @staticmethod
    def _write_json(path: Path, payload: Any) -> None:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        restrict_file(path)

    @staticmethod
    def _append_jsonl(path: Path, payload: dict[str, Any]) -> None:
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
            fh.flush()
        restrict_file(path)
