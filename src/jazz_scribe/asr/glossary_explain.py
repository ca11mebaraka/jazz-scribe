"""Explain which glossary/number polish rules fire on a sample string."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

from jazz_scribe.asr.glossary_packs import (
    GlossaryPack,
    apply_glossary_fuzzy,
    apply_whole_word_entries,
    load_glossary_path,
)
from jazz_scribe.asr.polish import (
    DEFAULT_TERM_GLOSSARY,
    apply_term_glossary,
    load_term_glossary,
    normalize_ru_numbers,
)


@dataclass(frozen=True, slots=True)
class ExplainHit:
    stage: str
    source: str
    target: str
    rule: str
    detail: str = ""


def _diff_replacements(before: str, after: str) -> list[tuple[str, str]]:
    """Best-effort list of changed spans when after is a glossary rewrite of before."""
    if before == after:
        return []
    # Token-level comparison.
    b_toks = before.split()
    a_toks = after.split()
    if len(b_toks) == len(a_toks):
        return [(b, a) for b, a in zip(b_toks, a_toks, strict=True) if b != a]
    return [(before, after)]


def explain_polish(
    text: str,
    *,
    glossary_path: Path | None = None,
    term_map: Mapping[str, str] | None = None,
    pack: GlossaryPack | None = None,
    fuzzy: bool = False,
    numbers: bool = True,
) -> tuple[str, list[ExplainHit]]:
    """Run polish stages and record hits. Returns (final_text, hits)."""
    hits: list[ExplainHit] = []
    out = text or ""
    g = dict(term_map) if term_map is not None else (
        load_term_glossary(glossary_path) if glossary_path else dict(DEFAULT_TERM_GLOSSARY)
    )
    rich = pack
    if rich is None and glossary_path is not None and glossary_path.exists():
        rich = load_glossary_path(glossary_path)

    # Exact map: apply one key at a time to attribute.
    for src, dst in sorted(g.items(), key=lambda kv: -len(kv[0])):
        if not src or src.casefold() not in out.casefold():
            continue
        trial = apply_term_glossary(out, {src: dst})
        if trial != out:
            for a, b in _diff_replacements(out, trial):
                hits.append(
                    ExplainHit(
                        stage="exact",
                        source=a,
                        target=b,
                        rule="term_glossary",
                        detail=f"variant {src!r} → canon {dst!r}",
                    )
                )
            out = trial

    if rich is not None and rich.entries:
        before = out
        out = apply_whole_word_entries(out, rich)
        if out != before:
            for a, b in _diff_replacements(before, out):
                hits.append(
                    ExplainHit(
                        stage="whole_word",
                        source=a,
                        target=b,
                        rule="pack.whole_word",
                        detail=f"pack={rich.name}",
                    )
                )
        if fuzzy:
            before = out
            out = apply_glossary_fuzzy(out, rich)
            if out != before:
                for a, b in _diff_replacements(before, out):
                    hits.append(
                        ExplainHit(
                            stage="fuzzy",
                            source=a,
                            target=b,
                            rule="pack.fuzzy",
                            detail=f"pack={rich.name}",
                        )
                    )

    if numbers:
        before = out
        out = normalize_ru_numbers(out)
        if out != before:
            for a, b in _diff_replacements(before, out):
                hits.append(
                    ExplainHit(
                        stage="numbers",
                        source=a,
                        target=b,
                        rule="normalize_ru_numbers",
                        detail="spoken RU number/date → digits",
                    )
                )

    return out, hits


def format_explain_text(original: str, final: str, hits: list[ExplainHit]) -> str:
    lines = [
        f"input:  {original}",
        f"output: {final}",
        f"hits:   {len(hits)}",
    ]
    if not hits:
        lines.append("(no glossary/number rules fired)")
        return "\n".join(lines) + "\n"
    for i, h in enumerate(hits, 1):
        lines.append(
            f"{i}. [{h.stage}] {h.source!r} → {h.target!r} "
            f"({h.rule}; {h.detail})"
        )
    return "\n".join(lines) + "\n"


def format_explain_json(original: str, final: str, hits: list[ExplainHit]) -> str:
    payload = {
        "input": original,
        "output": final,
        "hits": [asdict(h) for h in hits],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
