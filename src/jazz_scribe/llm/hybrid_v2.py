"""Hybrid-v2: rules keep decisions; LLM proposes action_items; rules normalize fields.

Round 9 showed full LLM wins action_f1 (~0.81) but collapses decision_recall (~0.42),
while rules keep decisions (~0.92) but lag on actions (~0.56). Hybrid-v2 splits roles.
"""

from __future__ import annotations

import json
from typing import Any

from jazz_scribe.llm.config import LlmConfig
from jazz_scribe.llm.extractive import build_extractive_protocol, refine_llm_action_item
from jazz_scribe.llm.prompts import load_template, render_template, resolve_prompts_dir
from jazz_scribe.llm.providers.base import LLMProvider
from jazz_scribe.llm.schema import ProtocolValidationError, parse_protocol
from jazz_scribe.llm.types import ActionItem, ChatMessage, CompletionRequest, MeetingProtocol

# Short prompt — speed target <10s/call on 3B CPU.
ACTIONS_SYSTEM = """Ты извлекаешь только action_items из транскрипта. Только JSON.
Правила: факты из текста; owner/deadline=null если неясны; без decisions/summary.
Формат: {"action_items":[{"what":"...","owner":null,"deadline":null,"status":"open"}]}
"""

# Cap generation for latency (override via config if lower).
_DEFAULT_V2_MAX_TOKENS = 384
_DEFAULT_V2_CHUNK_CHARS = 5_000


def build_hybrid_v2_protocol(
    *,
    transcript_lines: list[str],
    participants: list[dict[str, Any]] | None,
    config: LlmConfig,
    provider: LLMProvider,
    prompts_dir: Any = None,
    chunk_lines_fn: Any = None,
) -> MeetingProtocol:
    """Rules decisions + LLM actions + rules field normalize."""
    base = build_extractive_protocol(
        transcript_lines=transcript_lines, participants=participants
    )
    pdir = prompts_dir or resolve_prompts_dir(config.prompts_dir)
    try:
        system = load_template(pdir, "actions_system.txt")
    except FileNotFoundError:
        system = ACTIONS_SYSTEM
    try:
        user_tmpl = load_template(pdir, "actions_user.txt")
    except FileNotFoundError:
        user_tmpl = None

    max_tokens = min(int(config.max_tokens or _DEFAULT_V2_MAX_TOKENS), _DEFAULT_V2_MAX_TOKENS)
    chunk_chars = int(config.context_limit_chars or _DEFAULT_V2_CHUNK_CHARS)
    chunk_limit = min(chunk_chars, _DEFAULT_V2_CHUNK_CHARS)

    if chunk_lines_fn is None:
        from jazz_scribe.llm.builder import _chunk_lines as chunk_lines_fn  # noqa: PLC0415

    chunks = chunk_lines_fn(
        transcript_lines,
        limit=chunk_limit,
        overlap=min(200, config.chunk_overlap_chars),
    ) or ["\n".join(transcript_lines)]

    participants_json = json.dumps(participants or [], ensure_ascii=False)
    collected: list[ActionItem] = []
    for chunk in chunks:
        if user_tmpl:
            user = render_template(
                user_tmpl,
                participants_json=participants_json,
                transcript_chunk=chunk,
            )
        else:
            user = (
                f"Участники:\n{participants_json}\n\n"
                f"Транскрипт:\n{chunk}\n\n"
                'Верни {"action_items":[...]}.'
            )
        result = provider.complete(
            CompletionRequest(
                messages=[
                    ChatMessage(role="system", content=system),
                    ChatMessage(role="user", content=user),
                ],
                temperature=min(0.2, config.temperature),
                max_tokens=max_tokens,
                response_json=True,
            )
        )
        collected.extend(_parse_action_items(result.content))

    if not collected:
        # LLM empty → keep rules actions rather than wiping the board.
        actions = list(base.action_items)
    else:
        actions = [
            refine_llm_action_item(
                a,
                transcript_lines=transcript_lines,
                participants=participants,
            )
            for a in collected
        ]
        actions = _dedupe_actions(actions)

    protocol = MeetingProtocol(
        topic=base.topic,
        participants=list(base.participants),
        summary=base.summary,
        key_discussions=list(base.key_discussions),
        decisions=list(base.decisions),  # always rules
        action_items=actions,
        open_questions=list(base.open_questions),
        schema_version=base.schema_version,
        language=base.language,
        meta={
            **base.meta,
            "mode": "hybrid_v2",
            "provider": provider.name,
            "rule_decisions": len(base.decisions),
            "llm_action_raw": len(collected),
            "chunks": len(chunks),
            "max_tokens": max_tokens,
        },
    )
    # Touch parse path for schema consistency (no-op if already valid).
    parse_protocol(protocol.to_dict())
    return protocol


def _parse_action_items(content: str) -> list[ActionItem]:
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ProtocolValidationError("hybrid_v2 LLM returned non-JSON") from exc
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        items = data.get("action_items")
        if items is None and "what" in data:
            items = [data]
    else:
        raise ProtocolValidationError("hybrid_v2 unexpected JSON shape")
    if not isinstance(items, list):
        raise ProtocolValidationError("hybrid_v2 action_items must be a list")
    out: list[ActionItem] = []
    for raw in items:
        if not isinstance(raw, dict):
            continue
        what = str(raw.get("what") or "").strip()
        if not what:
            continue
        status = str(raw.get("status") or "open").strip() or "open"
        out.append(
            ActionItem(
                what=what,
                owner=(str(raw["owner"]).strip() if raw.get("owner") else None) or None,
                deadline=(str(raw["deadline"]).strip() if raw.get("deadline") else None)
                or None,
                status=status,
                source_ts=(str(raw["source_ts"]) if raw.get("source_ts") else None),
            )
        )
    return out


def _dedupe_actions(items: list[ActionItem]) -> list[ActionItem]:
    seen: set[tuple[str, str, str]] = set()
    out: list[ActionItem] = []
    for a in items:
        key = (
            (a.what or "").casefold().strip(),
            (a.owner or "").casefold().strip(),
            (a.deadline or "").strip(),
        )
        if key in seen:
            continue
        seen.add(key)
        out.append(a)
    return out
