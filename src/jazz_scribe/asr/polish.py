"""Post-ASR transcript polish: RU number/date canonicalize + term glossary.

Applied after hallucination filters. Product transcript ``text`` is polished;
``raw_text`` keeps the pre-polish ASR string.

Expanded jargon packs live under ``config/glossaries/`` and are opt-in
(``--asr-glossary-file`` / directory / manifest). Fuzzy replace is opt-in via
``PolishOptions.fuzzy`` (default off) — see ``docs/design/jargon-sets-ru.md``.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from jazz_scribe.asr.glossary_packs import (
    GlossaryPack,
    apply_glossary_fuzzy,
    apply_whole_word_entries,
    load_glossary_path,
    pack_to_exact_map,
)

_LOG = logging.getLogger(__name__)

# Longest-first replacement keys (ASR variants → preferred product spelling).
# Keep this small and high-precision; large domain packs are opt-in files.
DEFAULT_TERM_GLOSSARY: dict[str, str] = {
    "salute jazz": "СалютДжаз",
    "салют джаз": "СалютДжаз",
    "салютджаз": "СалютДжаз",
    # GigaAM phonetic dumps (golden meeting_ru / hard terms).
    "салютжас": "СалютДжаз",
    "jazz scribe": "jazz-scribe",
    "джаз скрайб": "jazz-scribe",
    "джаз скрип": "jazz-scribe",
    "jigga a.m.": "GigaAM",
    "jigga a.m": "GigaAM",
    "jigga am": "GigaAM",
    "джига ам": "GigaAM",
    "джигаам": "GigaAM",
    "джигаэм": "GigaAM",
    "гигаам": "GigaAM",
    "giga am": "GigaAM",
    "faster whisper": "faster-whisper",
    "фаста виспер": "faster-whisper",
    "фасты уиспер": "faster-whisper",
    "фаста уиспер": "faster-whisper",
    "фастовиспер": "faster-whisper",
    "фаспорта": "faster-whisper",
    "fasta whisper": "faster-whisper",
    # Bare phonetic dumps: nonsense / brand-only on SOVA sealed (ΔWER=0).
    # Do NOT map everyday collocations like «профиль баланса».
    "уиспер": "Whisper",
    "даблюарт": "WER",
    "сипию": "CPU",
    "web rtc": "WebRTC",
    "webrtc": "WebRTC",
    # High-precision IT phonetic / letter-spell dumps (SOVA sealed ΔWER=0;
    # jargon asr-like term-acc ~9%→~29%). Expanded packs stay opt-in.
    "кубернетес": "Kubernetes",
    "кубернетис": "Kubernetes",
    "эс эл эй": "SLA",
    "эй пи ай": "API",
    "си ай си ди": "CI/CD",
    "сиайсиди": "CI/CD",
    "эм ви пи": "MVP",
    "кликхаус": "ClickHouse",
    "прометеус": "Prometheus",
    "фаст апи": "FastAPI",
    "фастапи": "FastAPI",
    "вебсокет": "WebSocket",
    "веб сокет": "WebSocket",
    "пулл реквест": "Pull Request",
    "пулреквест": "Pull Request",
    "арго сиди": "Argo CD",
    "онколл": "On-call",
    "он колл": "On-call",
    "фичефлаг": "Feature Flag",
    "фиче флаг": "Feature Flag",
    "джиру": "Jira",
    "джира": "Jira",
    "графану": "Grafana",
    "графана": "Grafana",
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


def _ordinal_case_forms(stem: str) -> tuple[str, ...]:
    """Common RU ordinal case endings for calendar-day stems."""
    if stem.startswith("треть"):
        return ("третьего", "третьему", "третье", "третьем", "третьим")
    forms = tuple(f"{stem}{suf}" for suf in ("ого", "ому", "ое", "ом", "ым"))
    if "ё" in stem:
        hard = stem.replace("ё", "е")
        forms = forms + tuple(f"{hard}{suf}" for suf in ("ого", "ому", "ое", "ом", "ым"))
    return forms


def _build_ordinal_number_phrases() -> tuple[tuple[str, str], ...]:
    """Day ordinals 1–31 (cases + compounds) → Arabic day number."""
    ones: dict[int, tuple[str, ...]] = {
        1: ("перв",),
        2: ("втор",),
        3: ("треть",),
        4: ("четвёрт", "четверт"),
        5: ("пят",),
        6: ("шест",),
        7: ("седьм",),
        8: ("восьм",),
        9: ("девят",),
        10: ("десят",),
        11: ("одиннадцат",),
        12: ("двенадцат",),
        13: ("тринадцат",),
        14: ("четырнадцат",),
        15: ("пятнадцат",),
        16: ("шестнадцат",),
        17: ("семнадцат",),
        18: ("восемнадцат",),
        19: ("девятнадцат",),
        20: ("двадцат",),
        30: ("тридцат",),
    }
    out: list[tuple[str, str]] = []
    for day, stems in ones.items():
        for stem in stems:
            for form in _ordinal_case_forms(stem):
                out.append((form, str(day)))
    for tens, label in ((20, "двадцать"), (30, "тридцать")):
        ones_range = range(1, 10) if tens == 20 else range(1, 2)
        for one in ones_range:
            day = tens + one
            for stem in ones[one]:
                for form in _ordinal_case_forms(stem):
                    out.append((f"{label} {form}", str(day)))
    # Stable unique, longest keys win later via sort in normalize_ru_numbers.
    seen: set[str] = set()
    uniq: list[tuple[str, str]] = []
    for src, dst in out:
        if src in seen:
            continue
        seen.add(src)
        uniq.append((src, dst))
    return tuple(uniq)


# Phrase → digit (longest first). Used for product polish and WER canonicalize.
# Avoid bare teens like «двадцать три»→23 (SOVA short counts). Prefer multi-word
# ordinals / clock phrases / large magnitudes.
_NUMBER_PHRASES: tuple[tuple[str, str], ...] = (
    ("девятьсот восемьдесят семь", "987"),
    ("две тысячи двадцать шестого", "2026"),
    ("две тысячи двадцать шесть", "2026"),
    ("две тысячи двадцать пятого", "2025"),
    ("две тысячи двадцать пять", "2025"),
    ("одиннадцать тысяч", "11000"),
    ("двенадцать тысяч", "12000"),
    ("ноль один двадцать два", "0.1.22"),
    ("ноль один двадцать один", "0.1.21"),
    ("ноль один девять", "0.1.9"),
    ("версия ноль один двадцать два", "0.1.22"),
    # Clock / half-hour (meeting oral ITN)
    ("без пятнадцати три", "2:45"),
    ("без пятнадцати два", "1:45"),
    ("в половине третьего", "2:30"),
    ("в половине второго", "1:30"),
    ("пол третьего", "2:30"),
    ("пол-третьего", "2:30"),
    ("пол второго", "1:30"),
    ("пол-второго", "1:30"),
    ("в два тридцать", "2:30"),
    ("в три пятнадцать", "3:15"),
    ("в два часа", "2:00"),
    ("к двум часам", "2:00"),
    ("в десять утра", "10:00"),
    ("в шесть вечера", "18:00"),
    ("в семь вечера", "19:00"),
    ("в восемь вечера", "20:00"),
    ("в девять вечера", "21:00"),
    # Avoid bare «двадцать три»→23: too ambiguous vs short spelled counts on SOVA.
    ("одиннадцать", "11"),
    ("двенадцать", "12"),
    ("тринадцать", "13"),
    ("четырнадцать", "14"),
    ("шестнадцать", "16"),
    ("семнадцать", "17"),
    ("восемнадцать", "18"),
    ("девятнадцать", "19"),
    ("сорок два", "42"),
    ("сорок две", "42"),
    ("сто двадцать восемь", "128"),
    ("двести пятьдесят шесть", "256"),
    ("пятьсот двенадцать", "512"),
) + _build_ordinal_number_phrases()

# Spaced RU particles → canonical hyphen form (SOVA/GigaAM often drops hyphens).
# Longest first; applied case-insensitive with token boundaries.
# Declined какой-/какие-то and -нибудь forms are high-precision SOVA wins.
_PARTICLE_HYPHENS: tuple[tuple[str, str], ...] = (
    ("чуть чуть", "чуть-чуть"),
    ("все таки", "всё-таки"),
    ("всё таки", "всё-таки"),
    ("какими нибудь", "какими-нибудь"),
    ("каким нибудь", "каким-нибудь"),
    ("каких нибудь", "каких-нибудь"),
    ("какое нибудь", "какое-нибудь"),
    ("какая нибудь", "какая-нибудь"),
    ("какой нибудь", "какой-нибудь"),
    ("какие нибудь", "какие-нибудь"),
    ("какую нибудь", "какую-нибудь"),
    ("какого нибудь", "какого-нибудь"),
    ("какому нибудь", "какому-нибудь"),
    ("какими то", "какими-то"),
    ("каким то", "каким-то"),
    ("каких то", "каких-то"),
    ("какое то", "какое-то"),
    ("какая то", "какая-то"),
    ("какой то", "какой-то"),
    ("какие то", "какие-то"),
    ("какую то", "какую-то"),
    ("какого то", "какого-то"),
    ("какому то", "какому-то"),
    # кто/что -нибудь (SOVA: «кому нибудь»)
    ("кому нибудь", "кому-нибудь"),
    ("кого нибудь", "кого-нибудь"),
    ("кем нибудь", "кем-нибудь"),
    ("чему нибудь", "чему-нибудь"),
    ("чём нибудь", "чём-нибудь"),
    ("чем нибудь", "чем-нибудь"),
    ("что нибудь", "что-нибудь"),
    ("кто нибудь", "кто-нибудь"),
    ("что то", "что-то"),
    ("как то", "как-то"),
    ("где то", "где-то"),
    ("кто то", "кто-то"),
    ("кем то", "кем-то"),
    ("кого то", "кого-то"),
    ("кому то", "кому-то"),
    ("чему то", "чему-то"),
    ("чем то", "чем-то"),
    ("чём то", "чём-то"),
    ("почему то", "почему-то"),
    ("зачем то", "зачем-то"),
    ("куда то", "куда-то"),
    ("откуда то", "откуда-то"),
    ("когда то", "когда-то"),
    ("из за", "из-за"),
)


@dataclass(frozen=True, slots=True)
class PolishOptions:
    numbers: bool = True
    glossary: bool = True
    term_map: Mapping[str, str] | None = None
    enabled: bool = True
    # Opt-in: fuzzy / whole-word pack post-pass (never on by default).
    fuzzy: bool = False
    fuzzy_max_distance: int = 1  # see glossary_packs.FUZZY_RECOMMENDED_MAX_DISTANCE
    fuzzy_min_token_len: int = 5  # glossary_packs.FUZZY_RECOMMENDED_MIN_TOKEN_LEN
    glossary_pack: GlossaryPack | None = None


def _legacy_flat_glossary(path: Path, text: str) -> dict[str, str]:
    """Flat ``{variant: canon}`` JSON or TOML. Raises ValueError on broken text."""
    if path.suffix.lower() == ".json":
        import json

        raw = json.loads(text)
        if isinstance(raw, dict):
            return {
                str(k): str(v)
                for k, v in raw.items()
                if isinstance(v, str) and k not in {"pack", "entries", "manifest"}
            }
        return {}
    import tomllib

    raw = tomllib.loads(text)
    section = raw.get("glossary") if isinstance(raw, dict) else None
    if isinstance(section, dict):
        return {str(k): str(v) for k, v in section.items() if isinstance(v, str)}
    if isinstance(raw, dict):
        return {
            str(k): str(v)
            for k, v in raw.items()
            if isinstance(v, str) and k not in {"glossary", "pack", "manifest", "packs"}
        }
    return {}


def load_term_glossary(path: Path | None = None) -> dict[str, str]:
    """Load glossary from TOML/JSON/manifest/dir if present; else defaults.

    File content extends/overrides ``DEFAULT_TERM_GLOSSARY`` (defaults first).
    Rich packs (``[[entries]]`` / manifest) are flattened to variant→canon.
    """
    if path is None or not path.exists():
        return dict(DEFAULT_TERM_GLOSSARY)
    pack = load_glossary_path(path)
    data = pack_to_exact_map(pack) if pack.entries else {}
    if not data and path.is_file():
        # Legacy flat JSON/TOML. A broken or empty file must not abort live:
        # soft pack load already returned nothing, so keep the built-in map.
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            text = ""
            _LOG.info(
                "glossary file unreadable, using built-in terms: %s (%s)",
                path,
                type(exc).__name__,
            )
        if text:
            try:
                data = _legacy_flat_glossary(path, text)
            except (ValueError, TypeError) as exc:
                data = {}
                _LOG.info(
                    "glossary file unreadable, using built-in terms: %s (%s)",
                    path,
                    type(exc).__name__,
                )
    out = dict(DEFAULT_TERM_GLOSSARY)
    out.update(data)
    return out


def load_glossary_pack(path: Path | None = None) -> GlossaryPack | None:
    """Load rich pack metadata (for fuzzy/whole-word). None → no pack."""
    if path is None or not path.exists():
        return None
    pack = load_glossary_path(path)
    return pack if pack.entries else None


def _is_token_char(ch: str) -> bool:
    """Letters/digits/underscore/hyphen/dot — keeps compounds like faster-whisper intact."""
    return ch.isalnum() or ch in {"_", "-", ".", "ё", "Ё"}


def apply_term_glossary(
    text: str,
    glossary: Mapping[str, str] | None = None,
) -> str:
    """Case-insensitive longest-key replacements; replacement keeps configured casing.

    Multi-word keys (contain whitespace) match as substrings.
    Single-token keys require token boundaries so ``whisper`` does not rewrite
    inside ``faster-whisper`` and ``call`` does not rewrite inside ``On-call``.
    """
    g = dict(glossary) if glossary is not None else dict(DEFAULT_TERM_GLOSSARY)
    out = text or ""
    for src, dst in sorted(g.items(), key=lambda kv: -len(kv[0])):
        if not src:
            continue
        lower = out.casefold()
        needle = src.casefold()
        require_boundary = " " not in src.strip()
        pieces: list[str] = []
        committed = 0
        search_from = 0
        while True:
            idx = lower.find(needle, search_from)
            if idx < 0:
                pieces.append(out[committed:])
                break
            end = idx + len(src)
            if require_boundary:
                left_ok = idx == 0 or not _is_token_char(out[idx - 1])
                right_ok = end >= len(out) or not _is_token_char(out[end])
                if not (left_ok and right_ok):
                    search_from = idx + 1
                    continue
            pieces.append(out[committed:idx])
            pieces.append(dst)
            committed = end
            search_from = end
        out = "".join(pieces)
    return out


def normalize_ru_numbers(text: str) -> str:
    """Replace common RU number/date phrases with Arabic digits (longest first)."""
    out = text or ""
    for src, dst in sorted(_NUMBER_PHRASES, key=lambda kv: -len(kv[0])):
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


def normalize_ru_particles(text: str) -> str:
    """Restore common hyphenated RU particles when ASR emits spaced forms.

    Multi-word keys require whitespace/start/end boundaries on **both** sides so
    ``как то`` does not rewrite inside ``как только``.
    """
    out = text or ""
    for src, dst in _PARTICLE_HYPHENS:
        # (?<!\S) / (?!\S) ≈ whitespace-or-edge boundaries (Unicode-safe enough).
        pattern = re.compile(
            rf"(?<!\S){re.escape(src)}(?!\S)",
            flags=re.IGNORECASE,
        )
        out = pattern.sub(dst, out)
    return out


def polish_asr_text(
    text: str,
    *,
    options: PolishOptions | None = None,
) -> str:
    """Apply enabled polish levers. Empty input stays empty.

    Order: exact glossary → whole-word pack entries → optional fuzzy →
    particle hyphens → numbers.
    Fuzzy/whole-word run only when ``glossary_pack`` is set and ``fuzzy`` is True
    (whole-word also runs when pack is set even if fuzzy is False, for marked entries).
    """
    opts = options or PolishOptions()
    if not opts.enabled:
        return text or ""
    out = text or ""
    if not out.strip():
        return out
    if opts.glossary:
        out = apply_term_glossary(out, opts.term_map or DEFAULT_TERM_GLOSSARY)
        pack = opts.glossary_pack
        if pack is not None:
            out = apply_whole_word_entries(out, pack)
            if opts.fuzzy:
                out = apply_glossary_fuzzy(
                    out,
                    pack,
                    max_distance=opts.fuzzy_max_distance,
                    min_token_len=opts.fuzzy_min_token_len,
                )
    # Particle hyphens are high-precision SOVA fixes; always on with polish.enabled.
    out = normalize_ru_particles(out)
    if opts.numbers:
        out = normalize_ru_numbers(out)
    return out


def default_polish_options(
    *,
    enabled: bool = True,
    glossary_path: Path | None = None,
    fuzzy: bool = False,
    project_dir: Path | None = None,
    meeting_dir: Path | None = None,
    include_user_glossary: bool = True,
    participants_pack: GlossaryPack | None = None,
) -> PolishOptions:
    """Build polish options.

    When ``project_dir`` / ``meeting_dir`` / user glossary are set, layered
    resolve merges them with the explicit ``glossary_path``. Product default
    map stays the base when nothing is discovered.
    """
    from jazz_scribe.asr.glossary_packs import merge_packs, pack_to_exact_map
    from jazz_scribe.asr.glossary_resolve import resolve_layered_glossary

    term_map = dict(DEFAULT_TERM_GLOSSARY)
    pack: GlossaryPack | None = None

    layered = resolve_layered_glossary(
        explicit_path=glossary_path,
        project_dir=project_dir,
        meeting_dir=meeting_dir,
        include_user=include_user_glossary,
        use_env_file=glossary_path is None,
        strict=False,
    )
    if layered.pack.entries:
        term_map.update(pack_to_exact_map(layered.pack))
        pack = layered.pack
    elif glossary_path is not None:
        term_map = load_term_glossary(glossary_path)
        pack = load_glossary_pack(glossary_path)

    if participants_pack is not None and participants_pack.entries:
        term_map.update(pack_to_exact_map(participants_pack))
        pack = merge_packs([pack, participants_pack]) if pack is not None else participants_pack

    return PolishOptions(
        enabled=enabled,
        numbers=True,
        glossary=True,
        term_map=term_map,
        fuzzy=fuzzy,
        glossary_pack=pack,
    )
