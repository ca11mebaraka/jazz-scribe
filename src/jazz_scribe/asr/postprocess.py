"""Post-processing filters for ASR output."""

from __future__ import annotations

from collections import Counter

_HALLUCINATION_BLOCKLIST = {
    "продолжение следует",
    "субтитры создавал",
    "субтитры сделал",
    "thanks for watching",
    "подписывайтесь на канал",
    "подпишитесь на канал",
    "редактор субтитров",
    "аплодисменты",
    "[музыка]",
    "музыка",
    "♪",
    "комментарии к видео",
}


def _normalize(text: str) -> str:
    return " ".join((text or "").strip().lower().split())


def _is_blocklisted(text: str) -> bool:
    lowered = _normalize(text)
    if not lowered:
        return True
    if lowered in _HALLUCINATION_BLOCKLIST:
        return True
    for phrase in _HALLUCINATION_BLOCKLIST:
        if phrase and phrase in lowered and len(lowered) <= len(phrase) + 24:
            return True
    return False


def _has_repetitive_hallucination(text: str) -> bool:
    words = _normalize(text).split()
    if len(words) < 6:
        return False
    counts = Counter(words)
    top_word, top_n = counts.most_common(1)[0]
    if top_n / len(words) >= 0.5 and top_n >= 5:
        return True
    for n in (2, 3, 4):
        if len(words) < n * 3:
            continue
        grams = [" ".join(words[i : i + n]) for i in range(len(words) - n + 1)]
        gcount = Counter(grams)
        if gcount and gcount.most_common(1)[0][1] >= 3:
            return True
    return False


def clean_asr_text(
    text: str,
    *,
    profile: str,
    segment_duration_s: float,
    model: str | None = None,
) -> str:
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    if _is_blocklisted(cleaned):
        return ""

    is_turbo = bool(model and ("turbo" in model or model == "large-v3-turbo"))
    # Extremely long text on very short audio often indicates hallucination.
    # Turbo short chunks are stricter (chars/sec).
    max_cps = 40 if is_turbo and segment_duration_s < 1.5 else 60
    if segment_duration_s > 0 and len(cleaned) / segment_duration_s > max_cps:
        return ""

    if is_turbo and _has_repetitive_hallucination(cleaned):
        return ""
    if is_turbo and segment_duration_s > 0 and segment_duration_s < 1.2:
        words = cleaned.split()
        if len(words) >= 8 and len(cleaned) / max(segment_duration_s, 0.01) > 35:
            return ""

    # profile reserved for future profile-specific filters
    _ = profile
    return cleaned
