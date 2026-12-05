"""Action/decision confidence scoring and precision-oriented threshold.

Default threshold keeps validation floors (precision-first). Lowering the
threshold raises recall on oral probe speech but risks FP — document tradeoff.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from jazz_scribe.llm.types import ActionItem, Decision

# Precision-first default (does not weaken published CI floors).
DEFAULT_ACTION_THRESHOLD = 0.42
# Documented alternate for recall-oriented experiments (not CI).
RECALL_ORIENTED_THRESHOLD = 0.28

_STRONG_VERB = re.compile(
    r"(?i)\b("
    r"возьм\w*|сдела\w*|подготов\w*|провер\w*|отправ\w*|напиш\w*|"
    r"подхватит|поруча\w*|делегир\w*|закро\w*|завед\w*|"
    r"i'?ll|i\s+will|will\s+take|own|prepare|draft|ask\s+\w+\s+to"
    r")\b"
)
_WEAK_CUE = re.compile(
    r"(?i)\b(нужно|надо|можно|если|наверное|возможно|should|could|maybe)\b"
)
_OWNER_CUE = re.compile(
    r"(?i)\b([А-ЯЁA-Z][\w\-]+|я|мы|i|we|someone|somebody|кто-нибудь)\b"
)


@dataclass(frozen=True)
class ConfidenceTradeoff:
    threshold: float
    orientation: str
    note: str


PUBLISHED_TRADEOFF = ConfidenceTradeoff(
    threshold=DEFAULT_ACTION_THRESHOLD,
    orientation="precision",
    note="CI floors use this threshold; do not lower without re-validating validation split.",
)
HONEST_RECALL_TRADEOFF = ConfidenceTradeoff(
    threshold=RECALL_ORIENTED_THRESHOLD,
    orientation="recall",
    note="For probe oral-speech experiments only — not a published CI floor.",
)


def score_action(item: ActionItem, *, raw_line: str = "") -> float:
    """Heuristic 0..1 confidence for an extracted action."""
    score = 0.35
    blob = f"{item.what} {raw_line}"
    if _STRONG_VERB.search(blob):
        score += 0.28
    if item.owner:
        score += 0.18
    elif _OWNER_CUE.search(blob):
        score += 0.08
    if item.deadline:
        score += 0.14
    if _WEAK_CUE.search(blob) and not _STRONG_VERB.search(blob):
        score -= 0.2
    if len((item.what or "").split()) < 2:
        score -= 0.1
    return max(0.0, min(1.0, score))


def score_decision(item: Decision) -> float:
    text = item.text or ""
    score = 0.55
    if item.decided_by:
        score += 0.15
    if len(text.split()) < 2:
        score -= 0.2
    return max(0.0, min(1.0, score))


def filter_actions_by_confidence(
    items: list[ActionItem],
    *,
    threshold: float = DEFAULT_ACTION_THRESHOLD,
) -> list[ActionItem]:
    out: list[ActionItem] = []
    for item in items:
        conf = item.confidence
        if conf is None:
            conf = score_action(item)
        if conf + 1e-9 >= threshold:
            if item.confidence is None:
                item = ActionItem(
                    what=item.what,
                    owner=item.owner,
                    deadline=item.deadline,
                    status=item.status,
                    source_ts=item.source_ts,
                    confidence=conf,
                )
            out.append(item)
    return out
