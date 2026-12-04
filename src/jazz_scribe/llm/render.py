"""Render MeetingProtocol to protocol.md."""

from __future__ import annotations

from jazz_scribe.llm.types import MeetingProtocol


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
        for d in protocol.key_discussions:
            lines.append(f"### {d.title}")
            for point in d.points:
                lines.append(f"- {point}")
            lines.append("")
    else:
        lines.append("_(нет)_")
        lines.append("")
    lines.append("## Решения")
    if protocol.decisions:
        for d in protocol.decisions:
            who = f" ({d.decided_by})" if d.decided_by else ""
            lines.append(f"- {d.text}{who}")
    else:
        lines.append("_(нет)_")
    lines.append("")
    lines.append("## Договорённости")
    if protocol.action_items:
        for a in protocol.action_items:
            owner = a.owner or "—"
            deadline = a.deadline or "—"
            lines.append(f"- **{owner}**: {a.what} (срок: {deadline}; статус: {a.status})")
    else:
        lines.append("_(нет)_")
    lines.append("")
    lines.append("## Открытые вопросы")
    if protocol.open_questions:
        for q in protocol.open_questions:
            lines.append(f"- {q}")
    else:
        lines.append("_(нет)_")
    lines.append("")
    mode = protocol.meta.get("mode")
    if mode:
        lines.append(f"_Режим формирования: `{mode}`_")
        lines.append("")
    return "\n".join(lines)
