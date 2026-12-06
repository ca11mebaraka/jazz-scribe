"""ProtocolBuilder: hierarchical LLM, hybrid, or extractive path."""

from __future__ import annotations

import json
import re
import time
from typing import Any

from jazz_scribe.llm.config import LlmConfig
from jazz_scribe.llm.extractive import build_extractive_protocol
from jazz_scribe.llm.hybrid import build_hybrid_protocol
from jazz_scribe.llm.hybrid_v2 import build_hybrid_v2_protocol
from jazz_scribe.llm.prompts import load_template, render_template, resolve_prompts_dir
from jazz_scribe.llm.providers import build_provider
from jazz_scribe.llm.providers.base import LLMProvider
from jazz_scribe.llm.schema import ProtocolValidationError, parse_protocol
from jazz_scribe.llm.types import ChatMessage, CompletionRequest, MeetingProtocol

_THEME_MARKER_RE = re.compile(
    r"(?i)^\[[^\]]+\]\s*[^:]+:\s*(?:тема|topic|блок|раздел|agenda)\b"
)


class ProtocolBuilder:
    def __init__(self, config: LlmConfig, provider: LLMProvider | None = None) -> None:
        self.config = config
        self.provider = provider or build_provider(config)
        self.prompts_dir = resolve_prompts_dir(config.prompts_dir)

    def build(
        self,
        *,
        transcript_lines: list[str],
        participants: list[dict[str, Any]] | None = None,
    ) -> MeetingProtocol:
        started = time.perf_counter()
        mode = self.config.resolved_mode()
        if self.config.provider == "none" or mode == "extractive":
            protocol = build_extractive_protocol(
                transcript_lines=transcript_lines, participants=participants
            )
            protocol.meta = {
                **protocol.meta,
                "elapsed_ms": int((time.perf_counter() - started) * 1000),
            }
            return protocol
        try:
            if mode == "hybrid_v2" or self.config.provider == "hybrid_v2":
                protocol = build_hybrid_v2_protocol(
                    transcript_lines=transcript_lines,
                    participants=participants,
                    config=self.config,
                    provider=self.provider,
                    prompts_dir=self.prompts_dir,
                    chunk_lines_fn=_chunk_lines,
                )
            elif mode == "hybrid" or self.config.provider == "hybrid":
                protocol = build_hybrid_protocol(
                    transcript_lines=transcript_lines,
                    participants=participants,
                    config=self.config,
                    provider=self.provider,
                    prompts_dir=self.prompts_dir,
                )
            else:
                protocol = self._build_with_llm(transcript_lines, participants or [])
            protocol.meta = {
                **protocol.meta,
                "elapsed_ms": int((time.perf_counter() - started) * 1000),
            }
            return protocol
        except Exception as exc:  # noqa: BLE001 — fallback is intentional product behavior
            warning = f"llm_failed:{type(exc).__name__}"
            protocol = build_extractive_protocol(
                transcript_lines=transcript_lines,
                participants=participants,
                warnings=[warning],
            )
            protocol.meta = {
                **protocol.meta,
                "elapsed_ms": int((time.perf_counter() - started) * 1000),
            }
            return protocol

    def _build_with_llm(
        self, transcript_lines: list[str], participants: list[dict[str, Any]]
    ) -> MeetingProtocol:
        system = load_template(self.prompts_dir, "system.txt")
        chunk_tmpl = load_template(self.prompts_dir, "chunk_user.txt")
        merge_tmpl = load_template(self.prompts_dir, "merge_user.txt")
        chunks = _chunk_lines(
            transcript_lines,
            limit=self.config.context_limit_chars,
            overlap=self.config.chunk_overlap_chars,
        )
        if not chunks:
            return build_extractive_protocol(transcript_lines=[], participants=participants)

        partials: list[dict[str, Any]] = []
        participants_json = json.dumps(participants, ensure_ascii=False)
        for chunk in chunks:
            user = render_template(
                chunk_tmpl,
                participants_json=participants_json,
                transcript_chunk=chunk,
            )
            protocol = self._complete_json(system, user)
            protocol.meta = {**protocol.meta, "mode": "hierarchical_partial"}
            partials.append(protocol.to_dict())

        if len(partials) == 1:
            final = parse_protocol(partials[0])
            final.meta = {**final.meta, "mode": "full", "provider": self.provider.name}
            return final

        merge_user = render_template(
            merge_tmpl,
            partial_protocols_json=json.dumps(partials, ensure_ascii=False, indent=2),
        )
        merged = self._complete_json(system, merge_user)
        merged.meta = {
            **merged.meta,
            "mode": "hierarchical_merge",
            "provider": self.provider.name,
            "partials": len(partials),
        }
        return merged

    def _complete_json(self, system: str, user: str) -> MeetingProtocol:
        # Cap tokens for CPU latency (full protocol still fits in ≤1024).
        max_tokens = min(int(self.config.max_tokens or 1024), 1024)
        result = self.provider.complete(
            CompletionRequest(
                messages=[
                    ChatMessage(role="system", content=system),
                    ChatMessage(role="user", content=user),
                ],
                temperature=self.config.temperature,
                max_tokens=max_tokens,
                response_json=True,
            )
        )
        try:
            data = json.loads(result.content)
        except json.JSONDecodeError:
            repair = self.provider.complete(
                CompletionRequest(
                    messages=[
                        ChatMessage(
                            role="system",
                            content=(
                                "Исправь ответ так, чтобы получился только "
                                "валидный JSON протокола."
                            ),
                        ),
                        ChatMessage(role="user", content=result.content),
                    ],
                    temperature=0,
                    max_tokens=max_tokens,
                    response_json=True,
                )
            )
            data = json.loads(repair.content)
        if not isinstance(data, dict):
            raise ProtocolValidationError("LLM returned non-object JSON")
        return parse_protocol(data)


def _chunk_lines(lines: list[str], *, limit: int, overlap: int) -> list[str]:
    """Chunk by theme markers when possible, else by character budget."""
    if not lines:
        return []
    # Prefer splitting on theme/topic markers for long meetings.
    theme_idxs = [i for i, line in enumerate(lines) if _THEME_MARKER_RE.search(line)]
    if len(theme_idxs) >= 2:
        theme_idxs = [0] + [i for i in theme_idxs if i > 0]
        sections: list[list[str]] = []
        for i, start in enumerate(theme_idxs):
            end = theme_idxs[i + 1] if i + 1 < len(theme_idxs) else len(lines)
            section = lines[start:end]
            if section:
                sections.append(section)
        chunks: list[str] = []
        for section in sections:
            chunks.extend(_chunk_by_size(section, limit=limit, overlap=overlap))
        return chunks or _chunk_by_size(lines, limit=limit, overlap=overlap)
    return _chunk_by_size(lines, limit=limit, overlap=overlap)


def _chunk_by_size(lines: list[str], *, limit: int, overlap: int) -> list[str]:
    chunks: list[str] = []
    buf: list[str] = []
    size = 0
    for line in lines:
        line_len = len(line) + 1
        if buf and size + line_len > limit:
            chunks.append("\n".join(buf))
            keep: list[str] = []
            keep_size = 0
            for prev in reversed(buf):
                if keep_size + len(prev) + 1 > overlap:
                    break
                keep.append(prev)
                keep_size += len(prev) + 1
            buf = list(reversed(keep))
            size = keep_size
        buf.append(line)
        size += line_len
    if buf:
        chunks.append("\n".join(buf))
    return chunks
