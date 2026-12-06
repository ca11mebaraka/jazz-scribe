"""Post-processing filters for ASR output."""

from __future__ import annotations

import re
from collections import Counter

# Exact / substring phrases (normalized lowercase).
_HALLUCINATION_BLOCKLIST = {
    "продолжение следует",
    "субтитры создавал",
    "субтитры сделал",
    "субтитры сделал dima",
    "thanks for watching",
    "thank you for watching",
    "like and subscribe",
    "please like and subscribe",
    "подписывайтесь на канал",
    "подпишитесь на канал",
    "подписывайтесь",
    "редактор субтитров",
    "корректор а.",
    "аплодисменты",
    "[музыка]",
    "музыка",
    "♪",
    # Bare EN "music" is regex-exact only (see _HALLUCINATION_REGEXES) —
    # do not substring-match short everyday phrases like «no music here».
    "комментарии к видео",
    "dimatorzok",
    "dima torzok",
    "субтитры добавил",
    "субтитры добавил dima",
    "спасибо за просмотр",
    "конец фильма",
}

# Regex patterns for typical RU/EN Whisper silence hallucinations.
_HALLUCINATION_REGEXES = [
    re.compile(r"редактор\s+субтитров", re.IGNORECASE),
    re.compile(r"корректор\s+[аa]\.?\s*\S*", re.IGNORECASE),
    re.compile(r"субтитры\s+(создавал|сделал|добавил|делал)\b", re.IGNORECASE),
    re.compile(r"\bdima\s*torzok\b", re.IGNORECASE),
    re.compile(r"\bdimatorzok\b", re.IGNORECASE),
    re.compile(r"продолжение\s+следует", re.IGNORECASE),
    re.compile(r"спасибо\s+за\s+просмотр", re.IGNORECASE),
    re.compile(r"подписывайтесь\s+на\s+канал", re.IGNORECASE),
    re.compile(r"подпишитесь\s+на\s+канал", re.IGNORECASE),
    re.compile(r"thanks?\s+for\s+watching", re.IGNORECASE),
    re.compile(r"please\s+subscribe", re.IGNORECASE),
    re.compile(r"like\s+and\s+subscribe", re.IGNORECASE),
    re.compile(r"please\s+like\s+and\s+subscribe", re.IGNORECASE),
    re.compile(r"\[?\s*музыка\s*\]?", re.IGNORECASE),
    # Caption dumps: bare / bracketed / lightly punctuated Music only.
    re.compile(r"^\s*[\[\(\{]?\s*music\s*[\]\)\}]?\s*[.!?…]*\s*$", re.IGNORECASE),
    re.compile(r"аплодисменты", re.IGNORECASE),
    re.compile(r"комментарии\s+к\s+видео", re.IGNORECASE),
]

# Short meaningful backchannels that must survive filters.
_KEEP_SHORT = {
    "угу",
    "ага",
    "да",
    "нет",
    "ок",
    "окей",
    "хорошо",
    "ладно",
    "понял",
    "поняла",
    "ясно",
    "мм",
    "мгм",
    "хм",
    "эм",
    "ээ",
}


def _normalize(text: str) -> str:
    return " ".join((text or "").strip().lower().split())


def pcm_rms(pcm16_le: bytes) -> float:
    """RMS of int16 LE PCM in ~[-1, 1]. Pure Python (no numpy required)."""
    if len(pcm16_le) < 2:
        return 0.0
    import array
    import math

    samples = array.array("h")
    samples.frombytes(pcm16_le[: len(pcm16_le) - (len(pcm16_le) % 2)])
    if not samples:
        return 0.0
    acc = 0.0
    for s in samples:
        acc += (s / 32768.0) ** 2
    return math.sqrt(acc / len(samples))


# Quiet / distant-mic clips (RMS≲0.02) often yield empty GigaAM hyps; soft preamp recovers them.
# Raised 0.01→0.02 (2026-12-07): distant gain=0.15 n=20 −0.36 pp mean WER; clean sealed Δ=0.
_QUIET_RMS_THRESHOLD = 0.02
_QUIET_RMS_TARGET = 0.04
_QUIET_MAX_GAIN = 4.0


def boost_quiet_pcm16(
    pcm16_le: bytes,
    *,
    rms_threshold: float = _QUIET_RMS_THRESHOLD,
    target_rms: float = _QUIET_RMS_TARGET,
    max_gain: float = _QUIET_MAX_GAIN,
) -> bytes:
    """Scale quiet int16 PCM up toward ``target_rms`` (capped). Loud audio unchanged."""
    if len(pcm16_le) < 2:
        return pcm16_le
    import array

    rms = pcm_rms(pcm16_le)
    if rms <= 0.0 or rms >= rms_threshold:
        return pcm16_le
    gain = min(float(max_gain), float(target_rms) / rms)
    if gain <= 1.01:
        return pcm16_le
    samples = array.array("h")
    samples.frombytes(pcm16_le[: len(pcm16_le) - (len(pcm16_le) % 2)])
    out = array.array("h")
    for s in samples:
        v = int(s * gain)
        if v > 32767:
            v = 32767
        elif v < -32768:
            v = -32768
        out.append(v)
    return out.tobytes()


def _is_keep_short(text: str) -> bool:
    return _normalize(text).strip(".,!?…") in _KEEP_SHORT


def _regex_is_near_exact_dump(lowered: str, matched: str) -> bool:
    """Drop only near-exact dumps — not real speech that mentions a keyword."""
    if not matched:
        return False
    # Same slack as the historical substring blocklist (+24).
    if len(lowered) <= len(matched) + 24:
        return True
    # Short caption-credit dumps where the hit dominates the utterance.
    if len(lowered) <= 72 and len(matched) / max(len(lowered), 1) >= 0.4:
        return True
    return False


def _is_blocklisted(text: str) -> bool:
    lowered = _normalize(text)
    if not lowered:
        return True
    if _is_keep_short(lowered):
        return False
    if lowered in _HALLUCINATION_BLOCKLIST:
        return True
    for phrase in _HALLUCINATION_BLOCKLIST:
        if phrase and phrase in lowered and len(lowered) <= len(phrase) + 24:
            return True
    for pattern in _HALLUCINATION_REGEXES:
        match = pattern.search(text)
        if not match:
            continue
        if _is_keep_short(lowered):
            return False
        matched = _normalize(match.group(0))
        if _regex_is_near_exact_dump(lowered, matched):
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
    pcm_rms_value: float | None = None,
    avg_logprob: float | None = None,
    no_speech_prob: float | None = None,
) -> str:
    cleaned = (text or "").strip()
    if not cleaned:
        return ""

    # Whisper segment confidence: drop low-confidence / likely-silence dumps.
    # avg_logprob uses a word-count floor (same idea as the engine segment gate)
    # so short real phrases outside _KEEP_SHORT are not wiped.
    if no_speech_prob is not None and no_speech_prob >= 0.65 and not _is_keep_short(cleaned):
        return ""
    if (
        avg_logprob is not None
        and avg_logprob <= -1.05
        and len(cleaned.split()) >= 4
        and not _is_keep_short(cleaned)
    ):
        return ""

    if _is_blocklisted(cleaned):
        return ""

    is_turbo = bool(model and ("turbo" in model or model == "large-v3-turbo"))

    # Low-energy audio + long/complex text → typical silence hallucination.
    if (
        pcm_rms_value is not None
        and pcm_rms_value < 0.012
        and not _is_keep_short(cleaned)
        and (len(cleaned.split()) >= 4 or len(cleaned) >= 24)
    ):
        return ""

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
