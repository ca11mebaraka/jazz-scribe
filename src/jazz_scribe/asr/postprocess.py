"""Post-processing filters for ASR output."""


_HALLUCINATION_BLOCKLIST = {
    "продолжение следует",
    "субтитры создавал",
    "thanks for watching",
}


def clean_asr_text(text: str, *, profile: str, segment_duration_s: float) -> str:
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    lowered = cleaned.lower()
    if lowered in _HALLUCINATION_BLOCKLIST:
        return ""
    # Extremely long text on very short audio often indicates hallucination.
    if segment_duration_s > 0 and len(cleaned) / segment_duration_s > 60:
        return ""
    return cleaned
