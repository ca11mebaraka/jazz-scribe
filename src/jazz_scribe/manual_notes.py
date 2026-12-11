"""Operator manual notes from ``/scribe note`` (local protocol only; not LLM context)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from jazz_scribe.chat_sanitize import sanitize_chat_text, sanitize_display_name

MANUAL_NOTES_BASENAME = "manual_notes.jsonl"
NOTE_TEXT_MAX = 2000
PROTOCOL_SECTION_TITLE = "Заметки оператора"

# Newlines / vertical whitespace → spaces so notes cannot inject protocol.md blocks.
_NOTE_LINE_BREAKS = re.compile(r"[\t\r\n\v\f\x85\u2028\u2029]+")
_MULTI_SPACE = re.compile(r" {2,}")
# Leading markers that would start a heading / list / hr / quote if on their own line.
_LEADING_BLOCK = re.compile(r"^(?:#{1,6}(?:\s|$)|-{3,}(?:\s|$)|[*+-](?:\s|$))")


def sanitize_note_text(text: str | None) -> str:
    """Sanitize note body: single line, no HTML/prompt inject, length cap.

    LF/CR/TAB and other line breaks are flattened to spaces so a note cannot
    inject ``##`` headings, top-level lists, or ``---`` into ``protocol.md``.
    """
    raw = _NOTE_LINE_BREAKS.sub(" ", str(text or ""))
    raw = sanitize_chat_text(raw, max_len=NOTE_TEXT_MAX)
    raw = _MULTI_SPACE.sub(" ", raw).strip()
    return raw


def escape_note_for_protocol_md(text: str) -> str:
    """Defense-in-depth: neutralize leading markdown block markers in a flat note."""
    t = sanitize_note_text(text)
    if not t:
        return t
    if _LEADING_BLOCK.match(t) or t.startswith(">"):
        return "\\" + t
    return t


def note_record(
    *,
    ts: str,
    author: str | None,
    author_id: str | None,
    text: str,
) -> dict[str, Any]:
    return {
        "ts": ts,
        "author": sanitize_display_name(author),
        "author_id": (author_id or "").strip() or None,
        "text": sanitize_note_text(text),
    }


def append_manual_note(path: Path, record: dict[str, Any]) -> None:
    """Append one JSONL row under the meeting folder (fixed basename only)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.name != MANUAL_NOTES_BASENAME:
        raise ValueError(f"manual notes must use {MANUAL_NOTES_BASENAME}")
    line = json.dumps(record, ensure_ascii=False) + "\n"
    with path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(line)
        fh.flush()


def read_manual_notes(path: Path) -> list[dict[str, Any]]:
    """Load notes from jsonl; skip corrupt lines."""
    if not path.is_file():
        return []
    out: list[dict[str, Any]] = []
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return []
    for line in raw.splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not isinstance(row, dict):
            continue
        text = sanitize_note_text(str(row.get("text") or ""))
        if not text:
            continue
        out.append(
            {
                "ts": str(row.get("ts") or ""),
                "author": sanitize_display_name(row.get("author")),
                "author_id": (
                    str(row["author_id"])
                    if row.get("author_id") not in (None, "")
                    else None
                ),
                "text": text,
            }
        )
    return out


def attach_manual_notes_to_protocol_meta(
    meta: dict[str, Any],
    notes: list[dict[str, Any]],
) -> dict[str, Any]:
    """Copy notes into ``protocol.meta`` without feeding them to an LLM builder."""
    merged = dict(meta or {})
    if notes:
        merged["manual_notes"] = list(notes)
    return merged


def format_manual_notes_md_section(notes: list[dict[str, Any]]) -> list[str]:
    """Markdown lines for the operator-notes section (no leading H1)."""
    lines = [f"## {PROTOCOL_SECTION_TITLE}", ""]
    if not notes:
        lines.append("_(нет)_")
        lines.append("")
        return lines
    for n in notes:
        author = n.get("author") or "Оператор"
        ts = n.get("ts") or ""
        text = escape_note_for_protocol_md(str(n.get("text") or ""))
        prefix = f"**{author}**"
        if ts:
            prefix = f"{prefix} ({ts})"
        lines.append(f"- {prefix}: {text}")
    lines.append("")
    return lines
