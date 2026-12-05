"""Post-ASR transcript polish: RU number/date canonicalize + term glossary.

Applied after hallucination filters. Product transcript ``text`` is polished;
``raw_text`` keeps the pre-polish ASR string.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

# Longest-first replacement keys (ASR variants → preferred product spelling).
DEFAULT_TERM_GLOSSARY: dict[str, str] = {
    "salute jazz": "СалютДжаз",
    "салют джаз": "СалютДжаз",
    "салютджаз": "СалютДжаз",
    "jazz scribe": "jazz-scribe",
    "джаз скрайб": "jazz-scribe",
    "jigga a.m.": "GigaAM",
    "jigga a.m": "GigaAM",
    "jigga am": "GigaAM",
    "джига ам": "GigaAM",
    "джигаам": "GigaAM",
    "гигаам": "GigaAM",
    "giga am": "GigaAM",
    "faster whisper": "faster-whisper",
    "фаста виспер": "faster-whisper",
    "фастовиспер": "faster-whisper",
    "фаспорта": "faster-whisper",
    "fasta whisper": "faster-whisper",
    "web rtc": "WebRTC",
    "webrtc": "WebRTC",
    "media stream destination": "MediaStreamDestination",
    "set-user-audio-input": "setUserAudioInput",
    "сет-user-audio-input": "setUserAudioInput",
    "github actions": "GitHub Actions",
    "portable zip": "portable zip",
    "large v3 turbo": "large-v3-turbo",
    "large-v3-turbo": "large-v3-turbo",
    "по речению": "Поручение",
    "по ручении": "Поручение",
    "глассария": "глоссария",
    "гасарьи": "Глоссарий",
}


# Phrase → digit (longest first). Used for product polish and WER canonicalize.
_NUMBER_PHRASES: tuple[tuple[str, str], ...] = (
    ("девятьсот восемьдесят семь", "987"),
    ("две тысячи двадцать шестого", "2026"),
    ("две тысячи двадцать шесть", "2026"),
    ("ноль один девять", "0.1.9"),
    ("двадцать второго", "22"),
    ("двадцать второе", "22"),
    ("тридцать первого", "31"),
    ("тридцать первое", "31"),
    ("пятнадцатое", "15"),
    ("пятнадцатого", "15"),
    ("сорок два", "42"),
    ("сорок две", "42"),
)


@dataclass(frozen=True, slots=True)
class PolishOptions:
    numbers: bool = True
    glossary: bool = True
    term_map: Mapping[str, str] | None = None
    enabled: bool = True


def load_term_glossary(path: Path | None = None) -> dict[str, str]:
    """Load glossary from TOML/JSON if present; else defaults."""
    if path is None or not path.is_file():
        return dict(DEFAULT_TERM_GLOSSARY)
    text = path.read_text(encoding="utf-8")
    data: dict[str, str] = {}
    if path.suffix.lower() == ".json":
        import json

        raw = json.loads(text)
        if isinstance(raw, dict):
            data = {str(k): str(v) for k, v in raw.items()}
    else:
        # Minimal TOML: [glossary] key = "value" lines (no full tomllib dependency in 3.10-
        # — Python 3.11+ has tomllib).
        import tomllib

        raw = tomllib.loads(text)
        section = raw.get("glossary") if isinstance(raw, dict) else None
        if isinstance(section, dict):
            data = {str(k): str(v) for k, v in section.items()}
        elif isinstance(raw, dict):
            data = {
                str(k): str(v)
                for k, v in raw.items()
                if isinstance(v, str) and k != "glossary"
            }
    # Defaults first, file overrides / extends.
    out = dict(DEFAULT_TERM_GLOSSARY)
    out.update(data)
    return out


def apply_term_glossary(
    text: str,
    glossary: Mapping[str, str] | None = None,
) -> str:
    """Case-insensitive longest-key replacements; replacement keeps configured casing."""
    g = dict(glossary) if glossary is not None else dict(DEFAULT_TERM_GLOSSARY)
    out = text or ""
    for src, dst in sorted(g.items(), key=lambda kv: -len(kv[0])):
        if not src:
            continue
        lower = out.casefold()
        needle = src.casefold()
        start = 0
        pieces: list[str] = []
        while True:
            idx = lower.find(needle, start)
            if idx < 0:
                pieces.append(out[start:])
                break
            pieces.append(out[start:idx])
            pieces.append(dst)
            start = idx + len(src)
        out = "".join(pieces)
    return out


def normalize_ru_numbers(text: str) -> str:
    """Replace common RU number/date phrases with Arabic digits (longest first)."""
    out = text or ""
    for src, dst in _NUMBER_PHRASES:
        lower = out.casefold()
        needle = src.casefold()
        start = 0
        pieces: list[str] = []
        while True:
            idx = lower.find(needle, start)
            if idx < 0:
                pieces.append(out[start:])
                break
            pieces.append(out[start:idx])
            pieces.append(dst)
            start = idx + len(src)
        out = "".join(pieces)
    return out


def polish_asr_text(
    text: str,
    *,
    options: PolishOptions | None = None,
) -> str:
    """Apply enabled polish levers. Empty input stays empty."""
    opts = options or PolishOptions()
    if not opts.enabled:
        return text or ""
    out = text or ""
    if not out.strip():
        return out
    if opts.glossary:
        out = apply_term_glossary(out, opts.term_map or DEFAULT_TERM_GLOSSARY)
    if opts.numbers:
        out = normalize_ru_numbers(out)
    return out


def default_polish_options(
    *,
    enabled: bool = True,
    glossary_path: Path | None = None,
) -> PolishOptions:
    term_map = load_term_glossary(glossary_path) if glossary_path else dict(DEFAULT_TERM_GLOSSARY)
    return PolishOptions(enabled=enabled, numbers=True, glossary=True, term_map=term_map)
