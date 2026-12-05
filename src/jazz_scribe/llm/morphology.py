"""Optional morphology helpers (pymorphy3) with stem fallback.

Install: ``pip install jazz-scribe[protocol-morph]`` (or pymorphy3 + dicts).
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

_MORPH: Any | None = None
_MORPH_TRIED = False


def morphology_available() -> bool:
    return _get_morph() is not None


def _get_morph() -> Any | None:
    global _MORPH, _MORPH_TRIED
    if _MORPH_TRIED:
        return _MORPH
    _MORPH_TRIED = True
    try:
        import pymorphy3  # type: ignore

        _MORPH = pymorphy3.MorphAnalyzer()
    except Exception:  # noqa: BLE001 — optional dependency
        try:
            import pymorphy2  # type: ignore

            _MORPH = pymorphy2.MorphAnalyzer()
        except Exception:  # noqa: BLE001
            _MORPH = None
    return _MORPH


@lru_cache(maxsize=4096)
def lemma(token: str) -> str:
    """Lowercased lemma; falls back to soft stem (≥4 chars)."""
    t = (token or "").strip().lower().replace("ё", "е")
    if not t:
        return t
    morph = _get_morph()
    if morph is not None and re.fullmatch(r"[а-яa-z\-]+", t):
        try:
            parsed = morph.parse(t)
            if parsed:
                return str(parsed[0].normal_form).replace("ё", "е")
        except Exception:  # noqa: BLE001
            pass
    if len(t) <= 4:
        return t
    return t[: max(4, len(t) - 2)]


def lemmatize_text(text: str) -> str:
    toks = re.findall(r"[А-Яа-яЁёA-Za-z0-9\-]+", text or "")
    return " ".join(lemma(t) for t in toks)
