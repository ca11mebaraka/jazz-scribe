"""Normalize oral-speech chrome before extractive matching.

General patterns: fillers, self-corrections, trailing unfinished hedges.
Preserves speaker meta-prefix and first-person commitment stems.
"""

from __future__ import annotations

import re

_SPEAKER_PREFIX_RE = re.compile(r"^(\[[^\]]+\]\s*[^:\n]+:\s*)(.*)$", re.DOTALL)

_FILLER_RE = re.compile(
    r"(?i)\b("
    r"ээ+|эм+|мм+|типа|короче|ну+|слушай|ладно|вот|как бы|"
    r"в общем|в смысле|это самое|скажем|примерно|"
    r"uh+|um+|like|you know|kinda|sort of|basically"
    r")\b[,.\s]*"
)
# Marker only. A leading `.+?` plus this tail backtracks for seconds on a long
# line that never self-corrects («слово слово …»).
# English "no" needs comma/period — avoid eating "no later than".
_CORRECT_MARK_RE = re.compile(
    r"(?i)(?:нет[, ]+|точнее[, ]+|скорее[, ]+|или лучше[, ]+|wait,\s+|no,\s+|no\.\s+)"
)
_HEAD_TRAIL_RE = re.compile(r"(?i)(?:\.{2,}|…|,|\s|ой[, ]+)+$")
_COMMIT_PREFIX_RE = re.compile(
    r"(?is)^(?P<commit>(?:я|мы|i|we)\s+\w+)\b(?P<rest>.*)$"
)
_WEEKDAY_RE = re.compile(
    r"(?i)\b(понедельник|вторник|сред|четверг|пятниц|суббот|воскресен|"
    r"monday|tuesday|wednesday|thursday|friday)\b"
)
_TRAILING_HEDGE_RE = re.compile(
    r"(?i)[, ]+(?:если успеем|если получится|наверное|возможно|"
    r"короче|ладно|ok|okay|i guess|hopefully)\s*[.!?]*$"
)
_UNFINISHED_RE = re.compile(r"(?i)\bя\s*(?:\.{2,}|…)\s*(?:ну\s*)?(?:\.{2,}|…)?\s*")


def _apply_self_correct(body: str) -> str:
    m = _CORRECT_MARK_RE.search(body)
    if not m:
        return body
    head = _HEAD_TRAIL_RE.sub("", body[: m.start()]).strip()
    tail = body[m.end() :].strip()
    if len(tail) < 3:
        return body
    commit = _COMMIT_PREFIX_RE.match(head)
    if commit:
        # «Я подготовлю договор, точнее приложение…» → keep verb stem.
        return f"{commit.group('commit')} {tail}".strip()
    if _WEEKDAY_RE.search(head):
        prefix = re.split(r"(?i)\b(?:к|до|в|во|by|на)\b", head, maxsplit=1)[0].strip()
        return f"{prefix} {tail}".strip() if prefix else tail
    # Short corrected token at end of head (numbers, slips): keep stem, drop token.
    tokens = head.split()
    if len(tokens) >= 2 and len(tokens[-1]) <= 12:
        return f"{' '.join(tokens[:-1])} {tail}".strip()
    if len(tail) >= max(8, int(len(head) * 0.5)):
        return tail
    return f"{head} {tail}".strip()


def normalize_oral(text: str) -> str:
    """Return a cleaner line for matching; keep meaning of the final intent."""
    if not text:
        return text
    sm = _SPEAKER_PREFIX_RE.match(text)
    prefix, body = (sm.group(1), sm.group(2)) if sm else ("", text)
    body = _apply_self_correct(body)
    body = _FILLER_RE.sub(" ", body)
    body = _UNFINISHED_RE.sub("я ", body)
    body = _TRAILING_HEDGE_RE.sub("", body)
    body = re.sub(r"\s{2,}", " ", body).strip(" ,")
    if prefix:
        return f"{prefix}{body}".strip()
    return body
