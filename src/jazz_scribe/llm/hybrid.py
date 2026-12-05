"""Hybrid protocol path: rule-based candidates → LLM verify/normalize."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from jazz_scribe.llm.config import LlmConfig
from jazz_scribe.llm.extractive import build_extractive_protocol
from jazz_scribe.llm.prompts import load_template, render_template, resolve_prompts_dir
from jazz_scribe.llm.providers.base import LLMProvider
from jazz_scribe.llm.schema import ProtocolValidationError, parse_protocol
from jazz_scribe.llm.types import ChatMessage, CompletionRequest, MeetingProtocol

VERIFY_SYSTEM = """Ты — верификатор протокола встречи. Пиши только JSON.
Тебе дают транскрипт (или чанк) и кандидатов из rule-based экстрактора.
Задача: подтвердить/отклонить/нормализовать формулировки decisions и action_items.
Правила:
1) Не добавляй факты, которых нет в транскрипте.
2) Можно отбросить ложные кандидаты и поправить owner/deadline/what по тексту.
3) Если уверенности нет — оставляй поле null или удаляй item.
4) Верни полный MeetingProtocol JSON той же схемы (topic, summary, participants,
   key_discussions, decisions, action_items, open_questions).
5) Без Markdown, только JSON.
"""


def build_hybrid_protocol(
    *,
    transcript_lines: list[str],
    participants: list[dict[str, Any]] | None,
    config: LlmConfig,
    provider: LLMProvider,
    prompts_dir: Any = None,
) -> MeetingProtocol:
    """Rules pre-filter → LLM verifier. On LLM failure caller should fallback."""
    base = build_extractive_protocol(
        transcript_lines=transcript_lines, participants=participants
    )
    candidates = {
        "topic": base.topic,
        "summary": base.summary,
        "participants": [asdict(p) for p in base.participants],
        "key_discussions": [asdict(d) for d in base.key_discussions],
        "decisions": [asdict(d) for d in base.decisions],
        "action_items": [asdict(a) for a in base.action_items],
        "open_questions": list(base.open_questions),
    }
    pdir = prompts_dir or resolve_prompts_dir(config.prompts_dir)
    # Prefer dedicated verify template when present; else inline system + chunk.
    try:
        system = load_template(pdir, "verify_system.txt")
    except FileNotFoundError:
        system = VERIFY_SYSTEM
    try:
        user_tmpl = load_template(pdir, "verify_user.txt")
        user = render_template(
            user_tmpl,
            participants_json=json.dumps(participants or [], ensure_ascii=False),
            transcript_chunk="\n".join(transcript_lines),
            candidates_json=json.dumps(candidates, ensure_ascii=False, indent=2),
        )
    except FileNotFoundError:
        user = (
            "Участники:\n"
            f"{json.dumps(participants or [], ensure_ascii=False)}\n\n"
            "Кандидаты (rule-based):\n"
            f"{json.dumps(candidates, ensure_ascii=False, indent=2)}\n\n"
            "Транскрипт:\n"
            f"{chr(10).join(transcript_lines)}\n\n"
            "Верни исправленный полный JSON протокола."
        )

    result = provider.complete(
        CompletionRequest(
            messages=[
                ChatMessage(role="system", content=system),
                ChatMessage(role="user", content=user),
            ],
            temperature=min(0.2, config.temperature),
            max_tokens=config.max_tokens,
            response_json=True,
        )
    )
    try:
        data = json.loads(result.content)
    except json.JSONDecodeError as exc:
        raise ProtocolValidationError("hybrid LLM returned non-JSON") from exc
    if not isinstance(data, dict):
        raise ProtocolValidationError("hybrid LLM returned non-object JSON")
    protocol = parse_protocol(data)
    protocol.meta = {
        **protocol.meta,
        "mode": "hybrid",
        "provider": provider.name,
        "rule_candidates": {
            "decisions": len(base.decisions),
            "action_items": len(base.action_items),
        },
    }
    return protocol
