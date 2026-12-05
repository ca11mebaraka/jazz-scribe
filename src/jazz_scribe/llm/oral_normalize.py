"""Normalize oral-speech chrome before extractive matching.

General patterns: fillers, self-corrections, trailing unfinished hedges.
"""

from __future__ import annotations

import re

_FILLER_RE = re.compile(
    r"(?i)\b("
    r"ээ+|эм+|мм+|типа|короче|ну+|слушай|ладно|вот|как бы|"
    r"в общем|в смысле|это самое|скажем|примерно|"
    r"uh+|um+|like|you know|kinda|sort of|basically"
    r")\b[,.\s]*"
)
# «в понедельник… нет, во вторник» / «на мне… точнее на нас с Ирой»
_SELF_CORRECT_RE = re.compile(
    r"(?is)"
    r"(?P<head>.+?)"
    r"(?:\.{2,}|…|,)?\s*"
    r"(?:нет[, ]+|точнее[, ]+|скорее[, ]+|или лучше[, ]+|wait[, ]+|no[, ]+)"
    r"(?P<tail>.+)"
)
_TRAILING_HEDGE_RE = re.compile(
    r"(?i)[, ]+(?:если успеем|если получится|наверное|возможно|"
    r"короче|ладно|ok|okay|i guess|hopefully)\s*[.!?]*$"
)
_UNFINISHED_RE = re.compile(r"(?i)\bя\s*(?:\.{2,}|…)\s*(?:ну\s*)?(?:\.{2,}|…)?\s*")


def normalize_oral(text: str) -> str:
    """Return a cleaner line for matching; keep meaning of the final intent."""
    if not text:
        return text
    out = text
    m = _SELF_CORRECT_RE.search(out)
    if m and len(m.group("tail").strip()) >= 3:
        # Prefer the corrected tail; keep a short subject prefix when present.
        head = m.group("head").strip()
        tail = m.group("tail").strip()
        # If head looks like a commitment prefix, drop it and keep tail alone
        # when tail is a full clause; else join lightly.
        if re.search(r"(?i)\b(понедельник|вторник|сред|четверг|пятниц|суббот|воскресен"
                     r"|monday|tuesday|wednesday|thursday|friday)\b", head):
            # weekday self-fix — keep only corrected weekday clause context
            prefix = re.split(
                r"(?i)\b(?:к|до|в|во|by|на)\b", head, maxsplit=1
            )[0].strip()
            out = f"{prefix} {tail}".strip() if prefix else tail
        else:
            out = tail if len(tail) >= len(head) * 0.5 else f"{head} {tail}"
    out = _FILLER_RE.sub(" ", out)
    out = _UNFINISHED_RE.sub("я ", out)
    out = _TRAILING_HEDGE_RE.sub("", out)
    out = re.sub(r"\s{2,}", " ", out).strip(" ,")
    return out
