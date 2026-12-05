"""Local glossary candidate suggestions from transcripts / protocols.

No network calls — reads local text only. Output is for human review before
adding to a project pack (``config/glossaries`` layer=project).
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from jazz_scribe.asr.glossary_packs import load_glossary_path, pack_to_exact_map
from jazz_scribe.asr.polish import DEFAULT_TERM_GLOSSARY

_TOKEN_RE = re.compile(r"[A-Za-zА-Яа-яЁё][A-Za-zА-Яа-яЁё0-9_+./-]{2,}", re.UNICODE)
_LATIN = re.compile(r"[A-Za-z]")
_CYR = re.compile(r"[А-Яа-яЁё]")

# Ultra-common RU function/content words — never suggest.
_STOP = {
    "это",
    "как",
    "что",
    "для",
    "или",
    "если",
    "когда",
    "также",
    "после",
    "перед",
    "только",
    "можно",
    "нужно",
    "будет",
    "были",
    "есть",
    "быть",
    "этот",
    "эта",
    "эти",
    "того",
    "чтобы",
    "через",
    "очень",
    "ещё",
    "еще",
    "уже",
    "здесь",
    "сейчас",
    "сегодня",
    "завтра",
    "вчера",
    "коллеги",
    "пожалуйста",
    "спасибо",
    "вопрос",
    "вопросы",
    "решение",
    "решения",
    "срок",
    "сроки",
    "встреча",
    "встречи",
    "протокола",
    "протокол",
    "повестка",
    "итог",
    "итоги",
    "команда",
    "команды",
    "проект",
    "проекта",
    "статус",
    "просто",
    "типа",
    "короче",
    "вообще",
    "нормально",
    "хорошо",
    "понятно",
    "давайте",
    "тогда",
    "потом",
}


@dataclass(frozen=True, slots=True)
class GlossaryCandidate:
    token: str
    count: int
    reason: str
    examples: tuple[str, ...]
    score: float

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _iter_texts(paths: Sequence[Path]) -> Iterable[tuple[Path, str]]:
    for path in paths:
        if path.is_dir():
            for child in sorted(path.rglob("*")):
                if child.suffix.lower() in {".txt", ".md", ".jsonl", ".json"} and child.is_file():
                    yield child, _read_text_file(child)
        elif path.is_file():
            yield path, _read_text_file(path)


def _read_text_file(path: Path) -> str:
    raw = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() == ".json":
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return raw
        chunks: list[str] = []
        if isinstance(data, dict):
            for key in ("text", "transcript", "ref_text", "hyp_text"):
                if isinstance(data.get(key), str):
                    chunks.append(data[key])
            for utt in data.get("utterances") or []:
                if isinstance(utt, dict) and isinstance(utt.get("text"), str):
                    chunks.append(utt["text"])
        return "\n".join(chunks) if chunks else raw
    if path.suffix.lower() == ".jsonl":
        lines: list[str] = []
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                lines.append(line)
                continue
            if isinstance(row, dict):
                for key in ("text", "transcript", "input", "ref", "hyp"):
                    if isinstance(row.get(key), str):
                        lines.append(row[key])
                        break
            else:
                lines.append(line)
        return "\n".join(lines)
    return raw


def _known_tokens(glossary_path: Path | None) -> set[str]:
    known = {k.casefold() for k in DEFAULT_TERM_GLOSSARY}
    known.update(v.casefold() for v in DEFAULT_TERM_GLOSSARY.values())
    if glossary_path and glossary_path.exists():
        flat = pack_to_exact_map(load_glossary_path(glossary_path))
        known.update(k.casefold() for k in flat)
        known.update(v.casefold() for v in flat.values())
    return known


def _reason_for(token: str) -> str | None:
    has_lat = bool(_LATIN.search(token))
    has_cyr = bool(_CYR.search(token))
    if has_lat and has_cyr:
        return "mixed_script"
    if has_lat and not has_cyr:
        return "latin_token"
    # Cyrillic looking like transliterated brand (ends with typical loan suffixes)
    low = token.casefold()
    if any(low.endswith(suf) for suf in ("инг", "мент", "ция", "ер", "ор", "ус", "ум", "йс")):
        return "loanword_shape"
    if re.search(r"[а-яё]*[bcdfghjklmnpqrstvwxyz]+[а-яё]*", low):
        return "odd_shape"
    return None


def suggest_glossary_candidates(
    paths: Sequence[Path],
    *,
    glossary_path: Path | None = None,
    min_count: int = 2,
    max_candidates: int = 50,
    min_token_len: int = 4,
) -> list[GlossaryCandidate]:
    """Rank local unknown tokens for human glossary review."""
    known = _known_tokens(glossary_path)
    counts: Counter[str] = Counter()
    examples: dict[str, list[str]] = {}

    for _path, text in _iter_texts(list(paths)):
        for m in _TOKEN_RE.finditer(text or ""):
            tok = m.group(0)
            low = tok.casefold()
            if len(low) < min_token_len or low in _STOP or low in known:
                continue
            # Skip pure digits-ish / very common short RU by stop already.
            reason = _reason_for(tok)
            # Always keep repeating unknowns; prefer those with a reason.
            counts[low] += 1
            bucket = examples.setdefault(low, [])
            if len(bucket) < 3:
                ctx = text[max(0, m.start() - 40) : m.end() + 40].replace("\n", " ").strip()
                bucket.append(ctx)

    ranked: list[GlossaryCandidate] = []
    for low, n in counts.items():
        if n < min_count:
            continue
        # Recover a surface form from examples / key
        surface = low
        for ex in examples.get(low, []):
            m = _TOKEN_RE.search(ex)
            # Prefer first matching casefold in example
            for mm in _TOKEN_RE.finditer(ex):
                if mm.group(0).casefold() == low:
                    surface = mm.group(0)
                    break
        reason = _reason_for(surface) or "rare_repeat"
        # Score: frequency + bonus for script anomalies
        bonus_map = {
            "mixed_script": 3.0,
            "latin_token": 2.0,
            "loanword_shape": 1.5,
            "odd_shape": 1.0,
        }
        bonus = bonus_map.get(reason, 0.5)
        score = float(n) * bonus
        ranked.append(
            GlossaryCandidate(
                token=surface,
                count=n,
                reason=reason,
                examples=tuple(examples.get(low, ())[:3]),
                score=score,
            )
        )
    ranked.sort(key=lambda c: (-c.score, -c.count, c.token.casefold()))
    return ranked[:max_candidates]


def format_suggestions_text(cands: Sequence[GlossaryCandidate]) -> str:
    if not cands:
        return "No glossary candidates (local scan).\n"
    lines = [
        "# Glossary suggestions (local only — review before adding)",
        "# token\tcount\treason\tscore",
    ]
    for c in cands:
        lines.append(f"{c.token}\t{c.count}\t{c.reason}\t{c.score:.1f}")
    return "\n".join(lines) + "\n"


def format_suggestions_json(cands: Sequence[GlossaryCandidate]) -> str:
    payload = {
        "schema": 1,
        "source": "local",
        "candidates": [c.to_dict() for c in cands],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
