"""Render MeetingProtocol to protocol.md."""

from __future__ import annotations

from datetime import datetime

from jazz_scribe.llm.types import ActionItem, Decision, MeetingProtocol


def _ts_suffix(ts: str | None) -> str:
    if not ts:
        return ""
    # Prefer compact clock when full ISO is present.
    if "T" in ts and len(ts) >= 16:
        return f" — [{ts[11:16]}]"
    return f" — [{ts}]"


def _deadline_display(deadline: str | None) -> str:
    if not deadline:
        return "—"
    # Prefer resolved ISO / after:… when phrase → resolved form is present.
    if "→" in deadline:
        return deadline.split("→", 1)[1].strip() or deadline
    return deadline


def sort_action_items(items: list[ActionItem]) -> list[ActionItem]:
    return sorted(
        items,
        key=lambda a: (
            (a.owner or "").casefold(),
            (a.deadline or ""),
            (a.what or "").casefold(),
        ),
    )


def _stamp(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None


def _clock_went_backwards(stamps: list[str | None]) -> bool:
    """True when a later line jumps more than two minutes behind an earlier one.

    A small inversion is still sorted by the stamp (nearby lines swapped).
    A multi-minute step back is the system clock, and speech order wins.
    """
    seen: datetime | None = None
    for raw in stamps:
        cur = _stamp(raw)
        if cur is None:
            continue
        if seen is not None and (seen - cur).total_seconds() > 120:
            return True
        if seen is None or cur > seen:
            seen = cur
    return False


def sort_decisions(items: list[Decision]) -> list[Decision]:
    # Prefer chronological by source_ts when present; else stable input order.
    # A backwards system clock makes ISO order the reverse of speech order.
    if _clock_went_backwards([item.source_ts for item in items]):
        return list(items)
    indexed = list(enumerate(items))
    indexed.sort(key=lambda pair: (pair[1].source_ts or "", pair[0]))
    return [d for _, d in indexed]


def render_protocol_md(protocol: MeetingProtocol) -> str:
    lines: list[str] = []
    lines.append(f"# Протокол встречи: {protocol.topic}")
    lines.append("")
    lines.append("## Участники")
    if protocol.participants:
        for p in protocol.participants:
            extra = []
            if p.joined_at:
                extra.append(f"вход {p.joined_at}")
            if p.left_at:
                extra.append(f"выход {p.left_at}")
            suffix = f" ({', '.join(extra)})" if extra else ""
            role = f" — {p.role}" if p.role else ""
            lines.append(f"- {p.name}{role}{suffix}")
    else:
        lines.append("- (не указаны)")
    lines.append("")
    lines.append("## Краткое резюме")
    lines.append(protocol.summary or "_(нет резюме)_")
    lines.append("")
    lines.append("## Ключевые обсуждения")
    if protocol.key_discussions:
        wrote_discussion = False
        for d in protocol.key_discussions:
            points = [p for p in d.points if (p or "").strip()]
            if not points:
                continue
            lines.append(f"### {d.title}")
            for point in points:
                lines.append(f"- {point}")
            lines.append("")
            wrote_discussion = True
        if not wrote_discussion:
            lines.append("_(нет)_")
            lines.append("")
    else:
        lines.append("_(нет)_")
        lines.append("")
    lines.append("## Решения")
    decisions = sort_decisions(list(protocol.decisions))
    decisions = [d for d in decisions if (d.text or "").strip()]
    if decisions:
        for d in decisions:
            who = f" ({d.decided_by})" if d.decided_by else ""
            lines.append(f"- {d.text}{who}{_ts_suffix(d.source_ts)}")
    else:
        lines.append("_(нет)_")
    lines.append("")
    lines.append("## Договорённости")
    actions = sort_action_items(list(protocol.action_items))
    actions = [a for a in actions if (a.what or "").strip()]
    if actions:
        for a in actions:
            owner = a.owner or "—"
            deadline = _deadline_display(a.deadline)
            status_bit = f"; статус: {a.status}" if (a.status and a.status != "open") else ""
            lines.append(
                f"- **{owner}**: {a.what} (срок: {deadline}{status_bit})"
                f"{_ts_suffix(a.source_ts)}"
            )
    else:
        lines.append("_(нет)_")
    lines.append("")
    lines.append("## Открытые вопросы")
    questions = [q for q in protocol.open_questions if (q or "").strip()]
    if questions:
        for q in questions:
            lines.append(f"- {q}")
    else:
        lines.append("_(нет)_")
    lines.append("")
    notes = protocol.meta.get("manual_notes")
    if isinstance(notes, list) and notes:
        from jazz_scribe.manual_notes import format_manual_notes_md_section

        lines.extend(format_manual_notes_md_section(notes))
    mode = protocol.meta.get("mode")
    if mode:
        lines.append(f"_Режим формирования: `{mode}`_")
        lines.append("")
    return "\n".join(lines)


def _html_escape(text: str) -> str:
    return (
        (text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def render_protocol_html(protocol: MeetingProtocol) -> str:
    """Simple self-contained HTML export (same schema sections as md/json)."""
    parts: list[str] = [
        "<!DOCTYPE html>",
        '<html lang="ru">',
        "<head>",
        '<meta charset="utf-8"/>',
        f"<title>{_html_escape(protocol.topic)}</title>",
        "<style>",
        "body{font-family:Georgia,'Times New Roman',serif;max-width:52rem;"
        "margin:2rem auto;padding:0 1rem;line-height:1.45;color:#1a1a1a}",
        "h1,h2,h3{font-family:system-ui,sans-serif}",
        "code{font-size:0.9em}",
        ".ts{color:#666;font-size:0.85em}",
        "</style>",
        "</head>",
        "<body>",
        f"<h1>Протокол встречи: {_html_escape(protocol.topic)}</h1>",
        "<h2>Участники</h2>",
        "<ul>",
    ]
    if protocol.participants:
        for p in protocol.participants:
            role = f" — {_html_escape(p.role)}" if p.role else ""
            parts.append(f"<li>{_html_escape(p.name)}{role}</li>")
    else:
        parts.append("<li>(не указаны)</li>")
    parts.extend(
        [
            "</ul>",
            "<h2>Краткое резюме</h2>",
            f"<p>{_html_escape(protocol.summary or '_(нет резюме)_')}</p>",
            "<h2>Ключевые обсуждения</h2>",
        ]
    )
    if protocol.key_discussions:
        for d in protocol.key_discussions:
            parts.append(f"<h3>{_html_escape(d.title)}</h3><ul>")
            for point in d.points:
                parts.append(f"<li>{_html_escape(point)}</li>")
            parts.append("</ul>")
    else:
        parts.append("<p>_(нет)_</p>")
    parts.append("<h2>Решения</h2><ul>")
    decisions = sort_decisions(list(protocol.decisions))
    if decisions:
        for d in decisions:
            who = f" ({_html_escape(d.decided_by)})" if d.decided_by else ""
            ts = (
                f' <span class="ts">[{_html_escape(d.source_ts)}]</span>'
                if d.source_ts
                else ""
            )
            parts.append(f"<li>{_html_escape(d.text)}{who}{ts}</li>")
    else:
        parts.append("<li>_(нет)_</li>")
    parts.append("</ul><h2>Договорённости</h2><ul>")
    actions = sort_action_items(list(protocol.action_items))
    if actions:
        for a in actions:
            owner = _html_escape(a.owner or "—")
            deadline = _html_escape(_deadline_display(a.deadline))
            status_bit = (
                f"; статус: {_html_escape(a.status)}"
                if (a.status and a.status != "open")
                else ""
            )
            ts = ""
            if a.source_ts:
                if "T" in a.source_ts and len(a.source_ts) >= 16:
                    short = a.source_ts[11:16]
                else:
                    short = a.source_ts
                ts = f' <span class="ts">[{_html_escape(short)}]</span>'
            parts.append(
                f"<li><strong>{owner}</strong>: {_html_escape(a.what)} "
                f"(срок: {deadline}{status_bit}){ts}</li>"
            )
    else:
        parts.append("<li>_(нет)_</li>")
    parts.append("</ul><h2>Открытые вопросы</h2><ul>")
    if protocol.open_questions:
        for q in protocol.open_questions:
            parts.append(f"<li>{_html_escape(q)}</li>")
    else:
        parts.append("<li>_(нет)_</li>")
    parts.append("</ul>")
    mode = protocol.meta.get("mode")
    if mode:
        parts.append(f"<p><em>Режим формирования: <code>{_html_escape(str(mode))}</code></em></p>")
    parts.extend(["</body>", "</html>", ""])
    return "\n".join(parts)


def render_protocol_json(protocol: MeetingProtocol) -> str:
    import json

    return json.dumps(protocol.to_dict(), ensure_ascii=False, indent=2) + "\n"
