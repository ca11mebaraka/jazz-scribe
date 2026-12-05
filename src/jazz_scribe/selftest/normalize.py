"""Russian text normalization before WER/CER."""

from __future__ import annotations

import re
import unicodedata

_PUNCT_RE = re.compile(r"[^\w\s\-]+", re.UNICODE)
_SPACE_RE = re.compile(r"\s+")


def normalize_text(text: str, *, yo_to_ye: bool = True) -> str:
    """NFC, lower-case, optional ё→е, strip punctuation, collapse spaces."""
    s = unicodedata.normalize("NFC", text or "")
    s = s.casefold()
    if yo_to_ye:
        s = s.replace("ё", "е")
    s = _PUNCT_RE.sub(" ", s)
    s = _SPACE_RE.sub(" ", s).strip()
    return s


def tokenize(text: str, *, yo_to_ye: bool = True) -> list[str]:
    norm = normalize_text(text, yo_to_ye=yo_to_ye)
    return norm.split() if norm else []
