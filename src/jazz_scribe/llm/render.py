"""Render MeetingProtocol to protocol.md."""

from __future__ import annotations

from jazz_scribe.llm.types import ActionItem, Decision, MeetingProtocol


def _ts_suffix(ts: str | None) -> str:
    if not ts:
        return ""
    return f" — [{ts}]"


def sort_action_items(items: list[ActionItem]) -> list[ActionItem]:
    return sorted(
        items,
        key=lambda a: (
            (a.owner or "").casefold(),
            (a.deadline or ""),
            (a.what or "").casefold(),
        ),
    )


def sort_decisions(items: list[Decision]) -> list[Decision]:
    # Prefer chronological by source_ts when present; else stable input order.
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
        for d in protocol.key_discussions:
            lines.append(f"### {d.title}")
            for point in d.points:
                lines.append(f"- {point}")
            lines.append("")
    else:
        lines.append("_(нет)_")
        lines.append("")
    lines.append("## Решения")
    decisions = sort_decisions(list(protocol.decisions))
    if decisions:
        for d in decisions:
            who = f" ({d.decided_by})" if d.decided_by else ""
            lines.append(f"- {d.text}{who}{_ts_suffix(d.source_ts)}")
    else:
        lines.append("_(нет)_")
    lines.append("")
    lines.append("## Договорённости")
    actions = sort_action_items(list(protocol.action_items))
    if actions:
        for a in actions:
            owner = a.owner or "—"
            deadline = a.deadline or "—"
            lines.append(
                f"- **{owner}**: {a.what} (срок: {deadline}; статус: {a.status})"
                f"{_ts_suffix(a.source_ts)}"
            )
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
