"""Generate RU case / plural surface forms for loanword glossary variants.

Designed for ASR post-replace: speakers say «в докере», «докеры», «кубернетеса».
Heuristic only — no external morphology service; safe to run offline.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence

# Loanwords that take productive RU endings in meetings (masc. inanimate pattern).
_LOAN_STEM_OK = re.compile(r"^[a-zа-яё0-9][a-zа-яё0-9+./_-]*$", re.IGNORECASE | re.UNICODE)

# Soft-stem endings often take -е/-и differently; keep a small override table.
_SOFT = {
    "докер": ("докера", "докеру", "докером", "докере", "докеры", "докеров"),
    "кубер": ("кубера", "куберу", "кубером", "кубере", "куберы", "куберов"),
    "скрам": ("скрама", "скраму", "скрамом", "скраме", "скрамы", "скрамов"),
    "бэклог": ("бэклога", "бэклогу", "бэклогом", "бэклоге", "бэклоги", "бэклогов"),
    "релиз": ("релиза", "релизу", "релизом", "релизе", "релизы", "релизов"),
    "деплой": ("деплоя", "деплою", "деплоем", "деплое", "деплои", "деплоев"),
    "хотфикс": ("хотфикса", "хотфиксу", "хотфиксом", "хотфиксе", "хотфиксы", "хотфиксов"),
    "мердж": ("мерджа", "мерджу", "мерджем", "мердже", "мерджи", "мерджей"),
    "коммит": ("коммита", "коммиту", "коммитом", "коммите", "коммиты", "коммитов"),
    "пайплайн": ("пайплайна", "пайплайну", "пайплайном", "пайплайне", "пайплайны", "пайплайнов"),
    "кластер": ("кластера", "кластеру", "кластером", "кластере", "кластеры", "кластеров"),
    "сервис": ("сервиса", "сервису", "сервисом", "сервисе", "сервисы", "сервисов"),
    "токен": ("токена", "токену", "токеном", "токене", "токены", "токенов"),
    "плагин": ("плагина", "плагину", "плагином", "плагине", "плагины", "плагинов"),
    "тикет": ("тикета", "тикету", "тикетом", "тикете", "тикеты", "тикетов"),
    "спринты": (),  # already plural
}


def _ends_with_vowel(s: str) -> bool:
    return bool(s) and s[-1].casefold() in set("аеёиоуыэюяaeiouy")


def generate_ru_loan_forms(stem: str) -> tuple[str, ...]:
    """Return productive RU forms for a lowercase Cyrillic/Latin loan stem.

    Pattern (masc. inanimate): -а -у -ом -е; plural -ы/-и -ов/-ев.
    Empty if stem looks unsafe (too short, spaces, soft override empty).
    """
    s = (stem or "").strip().casefold().replace("ё", "е")
    if len(s) < 4 or " " in s or not _LOAN_STEM_OK.match(s):
        return ()
    if s in _SOFT:
        return tuple(x for x in _SOFT[s] if x)
    if _ends_with_vowel(s):
        # Vowel-final loans: limited forms (avoid garbage).
        return (f"{s}м", f"{s}х", f"{s}ми") if s.endswith(("о", "е")) else ()
    # Consonant-final: standard
    plural = f"{s}и" if s.endswith(("г", "к", "х", "ж", "ш", "ч", "щ")) else f"{s}ы"
    gen_pl = f"{s}ей" if s.endswith(("ж", "ш", "ч", "щ")) else f"{s}ов"
    return (
        f"{s}а",  # gen/acc
        f"{s}у",  # dat
        f"{s}ом",  # ins
        f"{s}е",  # prep
        plural,
        gen_pl,
    )


def expand_entry_variants(
    canon: str,
    variants: Sequence[str],
    *,
    enable_inflection: bool = True,
) -> tuple[str, ...]:
    """Extend variants with RU case/plural forms of Cyrillic-looking stems."""
    out: list[str] = []
    seen: set[str] = set()

    def add(v: str) -> None:
        key = v.casefold()
        if not v or key in seen:
            return
        # Never add forms identical to canon only as noise unless sole variant.
        seen.add(key)
        out.append(v)

    for v in variants:
        add(v)
        if not enable_inflection:
            continue
        # Inflect Cyrillic-dominant single tokens (loan spellings).
        token = v.strip()
        if " " in token or len(token) < 4:
            continue
        cyr = sum(1 for ch in token if "а" <= ch.casefold() <= "я" or ch.casefold() == "ё")
        if cyr < len(token) / 2:
            continue
        for form in generate_ru_loan_forms(token):
            add(form)
    return tuple(out)


def expand_pack_variants(
    entries: Iterable[tuple[str, Sequence[str]]],
    *,
    enable_inflection: bool = True,
) -> list[tuple[str, tuple[str, ...]]]:
    """Batch helper: [(canon, variants), ...] → expanded variants."""
    return [
        (canon, expand_entry_variants(canon, variants, enable_inflection=enable_inflection))
        for canon, variants in entries
    ]
