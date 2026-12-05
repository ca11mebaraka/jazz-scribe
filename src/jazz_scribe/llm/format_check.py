"""Validate MeetingProtocol md/json formatting quality (schema, RU, sort, timestamps)."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from jazz_scribe.llm.render import render_protocol_md
from jazz_scribe.llm.schema import ProtocolValidationError, parse_protocol
from jazz_scribe.llm.types import MeetingProtocol

_MOJIBAKE_RE = re.compile(r"(Ã.|Ð.|â€™|â€|Â.)")
_TS_RE = re.compile(r"\d{2}:\d{2}(?::\d{2})?(?:Z)?")
# Latin-only words that are fine in RU protocols (loanwords / tech).
_OK_LATIN = {
    "faq",
    "api",
    "ui",
    "ux",
    "sla",
    "okr",
    "pr",
    "qa",
    "ci",
    "cd",
    "http",
    "https",
    "url",
    "json",
    "md",
    "sev",
    "rollback",
    "hotfix",
    "changelog",
    "smoke",
    "runbook",
    "canary",
    "feature",
    "flag",
    "onboarding",
    "take-home",
    "go",
    "no-go",
    "freeze",
    "timeline",
    "standup",
}


@dataclass
class FormatIssue:
    code: str
    detail: str


@dataclass
class FormatReport:
    ok: bool
    issues: list[FormatIssue] = field(default_factory=list)
    md_has_timestamps: bool = False
    actions_sorted: bool = False
    schema_ok: bool = False
    language: str = "ru"

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "schema_ok": self.schema_ok,
            "md_has_timestamps": self.md_has_timestamps,
            "actions_sorted": self.actions_sorted,
            "language": self.language,
            "issues": [asdict(i) for i in self.issues],
        }


def _actions_are_sorted(protocol: MeetingProtocol) -> bool:
    keys = [
        ((a.owner or "").casefold(), (a.deadline or ""), (a.what or "").casefold())
        for a in protocol.action_items
    ]
    return keys == sorted(keys)


def validate_protocol_format(
    protocol: MeetingProtocol,
    *,
    require_timestamps: bool = False,
) -> FormatReport:
    issues: list[FormatIssue] = []
    schema_ok = True
    try:
        parse_protocol(protocol.to_dict())
    except ProtocolValidationError as exc:
        schema_ok = False
        issues.append(FormatIssue("schema", str(exc)))

    if protocol.language and protocol.language.lower() not in {"ru", "ru-ru"}:
        issues.append(FormatIssue("language", f"expected ru, got {protocol.language}"))

    blob = " ".join(
        [
            protocol.topic,
            protocol.summary,
            " ".join(d.text for d in protocol.decisions),
            " ".join(a.what for a in protocol.action_items),
            " ".join(protocol.open_questions),
        ]
    )
    if _MOJIBAKE_RE.search(blob):
        issues.append(FormatIssue("mojibake", "encoding artifacts in protocol text"))

    # Flag long pure-latin runs that are not known tech terms (artifact heuristic).
    for token in re.findall(r"[A-Za-z][A-Za-z\-']{3,}", blob):
        if token.casefold() not in _OK_LATIN and token.isupper() and len(token) > 6:
            issues.append(FormatIssue("latin_artifact", f"suspicious token: {token}"))

    md = render_protocol_md(protocol)
    md_has_ts = bool(_TS_RE.search(md))
    if require_timestamps and not md_has_ts:
        issues.append(FormatIssue("timestamps", "protocol.md missing timecode refs"))

    sorted_ok = _actions_are_sorted(protocol)
    if protocol.action_items and not sorted_ok:
        issues.append(FormatIssue("sort", "action_items not sorted by owner/deadline/what"))

    return FormatReport(
        ok=not issues,
        issues=issues,
        md_has_timestamps=md_has_ts,
        actions_sorted=sorted_ok or not protocol.action_items,
        schema_ok=schema_ok,
        language=protocol.language,
    )
