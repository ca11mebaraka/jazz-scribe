"""Russian text normalization before WER/CER."""

from __future__ import annotations

import re
import unicodedata

from jazz_scribe.asr.polish import normalize_ru_numbers

_PUNCT_RE = re.compile(r"[^\w\s\-]+", re.UNICODE)
_SPACE_RE = re.compile(r"\s+")

# Product synonyms collapsed for scoring (after casefold).
_WER_SYNONYMS: tuple[tuple[str, str], ...] = (
    ("салют джаз", "салютджаз"),
    ("jazz scribe", "jazz-scribe"),
    ("faster whisper", "faster-whisper"),
    ("web rtc", "webrtc"),
)


def _collapse_wer_synonyms(s: str) -> str:
    out = s
    for src, dst in _WER_SYNONYMS:
        out = out.replace(src, dst)
    return out


def normalize_text(text: str, *, yo_to_ye: bool = True) -> str:
    """NFC, lower-case, optional ё→е, numbers canonicalize, strip punct, collapse spaces."""
    s = unicodedata.normalize("NFC", text or "")
    # Digit-canonicalize before casefold so phrase maps still hit cyrillic forms.
    s = normalize_ru_numbers(s)
    s = s.casefold()
    if yo_to_ye:
        s = s.replace("ё", "е")
    s = _collapse_wer_synonyms(s)
    s = _PUNCT_RE.sub(" ", s)
    s = _SPACE_RE.sub(" ", s).strip()
    return s


def tokenize(text: str, *, yo_to_ye: bool = True) -> list[str]:
    norm = normalize_text(text, yo_to_ye=yo_to_ye)
    return norm.split() if norm else []
