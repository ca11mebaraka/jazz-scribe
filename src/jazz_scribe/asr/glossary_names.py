"""Dynamic participant-name glossary for post-ASR polish (not bridge/protocol).

Sources: ``--participants`` CLI / ``participants.json`` roster dump.
Generates safe case forms for full names and surnames; diminutives only when
explicit aliases are provided (avoid Ваня↔ваня FP on short tokens).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from jazz_scribe.asr.glossary_packs import GlossaryEntry, GlossaryPack

_WS = re.compile(r"\s+")

# Conservative RU surname case endings (masc/fem common patterns).
_SURNAME_MASC = (
    ("ов", ("ова", "ову", "овым", "ове")),
    ("ев", ("ева", "еву", "евым", "еве")),
    ("ин", ("ина", "ину", "иным", "ине")),
    ("ский", ("ского", "скому", "ским", "ском")),
    ("цкий", ("цкого", "цкому", "цким", "цком")),
)
_SURNAME_FEM = (
    ("ова", ("овой", "ову", "овой")),
    ("ева", ("евой", "еву", "евой")),
    ("ина", ("иной", "ину", "иной")),
    ("ская", ("ской", "скую", "ской")),
    ("цкая", ("цкой", "цкую", "цкой")),
)

# First-name case forms for a small high-frequency set (opt-in via full roster).
_FIRST_CASES: dict[str, tuple[str, ...]] = {
    "иван": ("ивана", "ивану", "иваном", "иване"),
    "александр": ("александра", "александру", "александром", "александре"),
    "мария": ("марии", "марию", "марией"),
    "анна": ("анны", "анне", "анну", "анной"),
    "дмитрий": ("дмитрия", "дмитрию", "дмитрием", "дмитрии"),
    "сергей": ("сергея", "сергею", "сергеем", "сергее"),
    "елена": ("елены", "елене", "елену", "еленой"),
    "ольга": ("ольги", "ольге", "ольгу", "ольгой"),
    "николай": ("николая", "николаю", "николаем", "николае"),
    "алексей": ("алексея", "алексею", "алексеем", "алексее"),
}


@dataclass(frozen=True, slots=True)
class ParticipantName:
    canon: str
    aliases: tuple[str, ...] = ()


def parse_participant_token(raw: str) -> ParticipantName | None:
    """Parse ``Name`` or ``Name|alias1|alias2`` / ``Name=alias``."""
    text = (raw or "").strip()
    if not text:
        return None
    if "|" in text:
        parts = [p.strip() for p in text.split("|") if p.strip()]
        return ParticipantName(canon=parts[0], aliases=tuple(parts[1:]))
    if "=" in text:
        left, right = text.split("=", 1)
        aliases = tuple(a.strip() for a in right.split(",") if a.strip())
        return ParticipantName(canon=left.strip(), aliases=aliases)
    return ParticipantName(canon=text)


def load_participants_file(path: Path) -> list[ParticipantName]:
    """Load participants.json (list of {name, aliases?}) or plain text lines."""
    text = path.read_text(encoding="utf-8")
    out: list[ParticipantName] = []
    if path.suffix.lower() == ".json":
        data = json.loads(text)
        if isinstance(data, list):
            for item in data:
                if isinstance(item, str):
                    p = parse_participant_token(item)
                    if p:
                        out.append(p)
                elif isinstance(item, dict):
                    name = str(item.get("name") or item.get("displayName") or "").strip()
                    if not name:
                        continue
                    aliases_raw = item.get("aliases") or item.get("aka") or []
                    if isinstance(aliases_raw, str):
                        aliases = (aliases_raw,)
                    else:
                        aliases = tuple(str(a).strip() for a in aliases_raw if str(a).strip())
                    out.append(ParticipantName(canon=name, aliases=aliases))
        return out
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        p = parse_participant_token(line)
        if p:
            out.append(p)
    return out


def parse_participants_arg(values: Sequence[str] | None) -> list[ParticipantName]:
    out: list[ParticipantName] = []
    for v in values or ():
        # Allow comma-separated batch.
        chunks = [v] if "|" in v or "=" in v else [c.strip() for c in v.split(",") if c.strip()]
        for chunk in chunks:
            p = parse_participant_token(chunk)
            if p:
                out.append(p)
    return out


def _surname_forms(surname: str) -> list[str]:
    s = surname.strip()
    low = s.casefold()
    forms = [s]
    for suffix, endings in _SURNAME_MASC + _SURNAME_FEM:
        if low.endswith(suffix):
            stem = s[: -len(suffix)]
            for end in endings:
                forms.append(stem + end)
            break
    return forms


def _first_forms(first: str) -> list[str]:
    low = first.casefold().replace("ё", "е")
    forms = [first]
    extra = _FIRST_CASES.get(low)
    if extra:
        # Preserve original capitalization style (title-ish).
        for f in extra:
            forms.append(f[0].upper() + f[1:] if first[:1].isupper() else f)
    return forms


def variants_for_participant(p: ParticipantName) -> list[str]:
    """Safe variants: full-name case combos only (no bare surname/first).

    Bare surname→full-name rewrites cascade (``Петров`` inside ``Иван Петров``)
    and create FP on common surnames; diminutives only via long explicit aliases.
    """
    parts = _WS.split(p.canon.strip())
    variants: list[str] = [p.canon]
    if len(parts) >= 2:
        first, surname = parts[0], parts[-1]
        # Nominative first + declined surname.
        for sf in _surname_forms(surname):
            variants.append(f"{first} {sf}")
        # Declined first + nominative surname.
        for ff in _first_forms(first):
            variants.append(f"{ff} {surname}")
        # One genitive-ish pair (first_case + surname_case).
        for ff in _first_forms(first)[1:2]:
            for sf in _surname_forms(surname)[1:2]:
                variants.append(f"{ff} {sf}")
    elif len(parts) == 1 and len(parts[0]) >= 6:
        # Single long token only: declined forms of that token (no expansion to FIO).
        variants.extend(_surname_forms(parts[0])[1:])
        variants.extend(_first_forms(parts[0])[1:])

    for alias in p.aliases:
        a = alias.strip()
        # Cautious: skip ultra-short diminutives (Ваня/Ване/Саша) unless ≥5 chars.
        if len(a) >= 5:
            variants.append(a)
    # Unique preserve order.
    seen: set[str] = set()
    out: list[str] = []
    for v in variants:
        key = v.casefold()
        if key and key not in seen:
            seen.add(key)
            out.append(v)
    return out


def participants_to_pack(
    participants: Iterable[ParticipantName],
    *,
    layer: str = "meeting",
) -> GlossaryPack:
    entries: list[GlossaryEntry] = []
    for p in participants:
        variants = variants_for_participant(p)
        # Exclude identity-only (canon alone) noise: keep if ≥2 variants or multiword.
        if len(variants) < 2 and " " not in p.canon:
            continue
        entries.append(
            GlossaryEntry(
                canon=p.canon,
                variants=tuple(v for v in variants if v.casefold() != p.canon.casefold())
                or (p.canon,),
                category="person",
                weight=1.2,
                layer=layer,
                whole_word=True,
                fuzzy=False,
                id=f"person:{p.canon.casefold()}",
                notes="dynamic participant name",
            )
        )
    return GlossaryPack(name="participants", layer=layer, entries=entries)


def merge_participants_into_map(
    term_map: dict[str, str],
    pack: GlossaryPack,
) -> dict[str, str]:
    out = dict(term_map)
    out.update(pack.exact_map())
    return out
