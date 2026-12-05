"""Chat artifacts: ``chat.jsonl`` / ``chat.md`` under a meeting folder."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

ChatKind = Literal["message", "edit", "delete", "scribe_reply"]


@dataclass(slots=True)
class ChatRecord:
    ts: str
    message_id: str
    participant_id: str | None
    participant_name: str | None
    text: str
    reply_to_id: str | None = None
    kind: ChatKind = "message"
    edited: bool = False
    deleted: bool = False
    is_private: bool = False
    source: str = "sdk"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def markdown_line(self) -> str:
        name = self.participant_name or self.participant_id or "?"
        if self.deleted:
            return f"[{self.ts}] {name}: (удалено)"
        suffix = ""
        if self.kind == "edit" or self.edited:
            suffix = " (правка)"
        elif self.kind == "scribe_reply":
            suffix = ""
        return f"[{self.ts}] {name}{suffix}: {self.text}"


def chat_record_from_event_detail(
    *,
    ts: str,
    participant_id: str | None,
    participant_name: str | None,
    detail: dict[str, Any],
    event_type: str,
) -> ChatRecord | None:
    """Build a ChatRecord from an IPC event payload, or None if incomplete/skipped."""
    if detail.get("is_private") and not detail.get("store_private"):
        # Default policy: do not persist private messages.
        return None
    message_id = detail.get("message_id")
    if not isinstance(message_id, str) or not message_id:
        return None
    from jazz_scribe.chat_sanitize import sanitize_chat_text, sanitize_display_name

    text = detail.get("text")
    if text is None:
        text = ""
    else:
        text = sanitize_chat_text(str(text))
    participant_name = sanitize_display_name(participant_name) if participant_name else None

    if event_type == "chat_message_deleted":
        return ChatRecord(
            ts=str(detail.get("deleted_at") or ts),
            message_id=message_id,
            participant_id=participant_id,
            participant_name=participant_name,
            text="",
            kind="delete",
            deleted=True,
            source=str(detail.get("source") or "sdk"),
        )
    if event_type == "chat_message_edited":
        return ChatRecord(
            ts=str(detail.get("edited_at") or ts),
            message_id=message_id,
            participant_id=participant_id,
            participant_name=participant_name,
            text=text,
            kind="edit",
            edited=True,
            reply_to_id=detail.get("reply_to_id"),
            source=str(detail.get("source") or "sdk"),
        )
    if event_type == "scribe_reply":
        return ChatRecord(
            ts=ts,
            message_id=message_id,
            participant_id=participant_id,
            participant_name=participant_name,
            text=text,
            kind="scribe_reply",
            reply_to_id=detail.get("in_reply_to_command") or detail.get("reply_to_id"),
            source=str(detail.get("source") or "scribe"),
        )
    # chat_message (create)
    return ChatRecord(
        ts=str(detail.get("created_at") or ts),
        message_id=message_id,
        participant_id=participant_id,
        participant_name=participant_name,
        text=text,
        reply_to_id=detail.get("reply_to_id"),
        kind="message",
        is_private=bool(detail.get("is_private")),
        source=str(detail.get("source") or "sdk"),
    )


def ensure_chat_md_header(path: Path, meeting_id: str) -> None:
    if path.exists() and path.stat().st_size > 0:
        return
    path.write_text(f"# Чат встречи {meeting_id}\n\n", encoding="utf-8")


def render_chat_md(records: list[ChatRecord], meeting_id: str) -> str:
    lines = [f"# Чат встречи {meeting_id}", ""]
    for rec in records:
        lines.append(rec.markdown_line())
    return "\n".join(lines) + "\n"


def load_chat_jsonl(path: Path) -> list[ChatRecord]:
    if not path.exists():
        return []
    out: list[ChatRecord] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        data = json.loads(line)
        out.append(
            ChatRecord(
                ts=str(data["ts"]),
                message_id=str(data["message_id"]),
                participant_id=data.get("participant_id"),
                participant_name=data.get("participant_name"),
                text=str(data.get("text") or ""),
                reply_to_id=data.get("reply_to_id"),
                kind=data.get("kind") or "message",
                edited=bool(data.get("edited")),
                deleted=bool(data.get("deleted")),
                is_private=bool(data.get("is_private")),
                source=str(data.get("source") or "sdk"),
            )
        )
    return out
