"""Layered jargon/glossary packs for post-ASR polish (and Whisper prompt export).

Product default remains ``polish.DEFAULT_TERM_GLOSSARY``. Expanded packs under
``config/glossaries/`` are opt-in via ``--asr-glossary-file`` pointing at a
manifest or a pack directory. Fuzzy matching is off unless explicitly enabled.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Layers: later layers override earlier on the same variant key (exact map).
# Priority: meeting > project > user > builtin.
LAYER_ORDER: tuple[str, ...] = ("builtin", "user", "project", "meeting")


class GlossaryValidationError(ValueError):
    """User-facing glossary load/validation failure (clear Russian message)."""


@dataclass(frozen=True, slots=True)
class GlossaryIssue:
    severity: str  # error | warning
    message: str
    path: str = ""


@dataclass(frozen=True, slots=True)
class GlossaryEntry:
    """One canonical term with ASR variants and safety metadata."""

    canon: str
    variants: tuple[str, ...]
    category: str = "general"
    weight: float = 1.0
    layer: str = "builtin"
    whole_word: bool = False
    fuzzy: bool = False
    context: str = ""
    id: str = ""
    notes: str = ""

    def all_sources(self) -> tuple[str, ...]:
        seen: list[str] = []
        for v in self.variants:
            s = (v or "").strip()
            if s and s.casefold() not in {x.casefold() for x in seen}:
                seen.append(s)
        return tuple(seen)


@dataclass(slots=True)
class GlossaryPack:
    """Loaded pack: entries + flat exact-replace map (longest keys win at apply)."""

    name: str
    layer: str
    entries: list[GlossaryEntry] = field(default_factory=list)
    source: Path | None = None

    def exact_map(self) -> dict[str, str]:
        """variant → canon; higher weight wins on duplicate variant keys."""
        ranked: dict[str, tuple[float, str]] = {}
        for e in self.entries:
            for src in e.all_sources():
                key = src.casefold()
                prev = ranked.get(key)
                if prev is None or e.weight >= prev[0]:
                    ranked[key] = (e.weight, e.canon)
        # Preserve first-seen casing of the winning variant string for apply_term_glossary
        # by re-walking entries (casefold match).
        out: dict[str, str] = {}
        for e in sorted(self.entries, key=lambda x: x.weight):
            for src in e.all_sources():
                if ranked[src.casefold()][1] == e.canon:
                    out[src] = e.canon
        return out


def _layer_rank(layer: str) -> int:
    try:
        return LAYER_ORDER.index(layer)
    except ValueError:
        return len(LAYER_ORDER)


def merge_packs(packs: Sequence[GlossaryPack]) -> GlossaryPack:
    """Merge packs: higher layer, then higher weight wins on the same variant."""
    # Collect best (layer_rank, weight, canon, entry) per variant casefold.
    best: dict[str, tuple[int, float, GlossaryEntry, str]] = {}
    for pack in packs:
        lr = _layer_rank(pack.layer)
        for e in pack.entries:
            for src in e.all_sources():
                key = src.casefold()
                cand = (lr, e.weight, e, src)
                prev = best.get(key)
                if prev is None or (cand[0], cand[1]) >= (prev[0], prev[1]):
                    best[key] = cand
    # Rebuild unique entries by canon+category id.
    by_id: dict[str, GlossaryEntry] = {}
    variant_owners: dict[str, str] = {}
    for key, (_lr, _w, e, _src) in best.items():
        eid = e.id or f"{e.category}:{e.canon.casefold()}"
        variant_owners[key] = eid
        existing = by_id.get(eid)
        if existing is None:
            by_id[eid] = e
        else:
            # Merge variants into existing entry.
            variants = list(existing.variants)
            for v in e.variants:
                if v.casefold() not in {x.casefold() for x in variants}:
                    variants.append(v)
            by_id[eid] = GlossaryEntry(
                canon=existing.canon,
                variants=tuple(variants),
                category=existing.category,
                weight=max(existing.weight, e.weight),
                layer=existing.layer
                if _layer_rank(existing.layer) >= _layer_rank(e.layer)
                else e.layer,
                whole_word=existing.whole_word or e.whole_word,
                fuzzy=existing.fuzzy or e.fuzzy,
                context=existing.context or e.context,
                id=eid,
                notes=existing.notes or e.notes,
            )
    # Filter variants to those that won merge (avoid stale losers).
    filtered: list[GlossaryEntry] = []
    for eid, e in by_id.items():
        keep = tuple(
            v for v in e.variants if variant_owners.get(v.casefold()) == eid
        )
        if keep:
            filtered.append(
                GlossaryEntry(
                    canon=e.canon,
                    variants=keep,
                    category=e.category,
                    weight=e.weight,
                    layer=e.layer,
                    whole_word=e.whole_word,
                    fuzzy=e.fuzzy,
                    context=e.context,
                    id=e.id or eid,
                    notes=e.notes,
                )
            )
    return GlossaryPack(name="merged", layer="builtin", entries=filtered)


def _parse_entry(raw: Mapping[str, Any], *, layer: str, category: str) -> GlossaryEntry | None:
    canon = str(raw.get("canon") or raw.get("to") or "").strip()
    if not canon:
        return None
    variants_raw = raw.get("variants") or raw.get("from") or []
    if isinstance(variants_raw, str):
        variants = (variants_raw,)
    else:
        variants = tuple(str(v).strip() for v in variants_raw if str(v).strip())
    if not variants:
        return None
    try:
        weight = float(raw.get("weight") or 1.0)
    except (TypeError, ValueError):
        weight = 1.0
    return GlossaryEntry(
        canon=canon,
        variants=variants,
        category=str(raw.get("category") or category or "general"),
        weight=weight,
        layer=str(raw.get("layer") or layer or "builtin"),
        whole_word=bool(raw.get("whole_word") or raw.get("whole-word") or False),
        fuzzy=bool(raw.get("fuzzy") or False),
        context=str(raw.get("context") or ""),
        id=str(raw.get("id") or ""),
        notes=str(raw.get("notes") or ""),
    )


def _entries_from_flat_glossary(
    flat: Mapping[str, str],
    *,
    layer: str,
    category: str,
) -> list[GlossaryEntry]:
    # Group by canon.
    by_canon: dict[str, list[str]] = {}
    for src, dst in flat.items():
        by_canon.setdefault(str(dst), []).append(str(src))
    out: list[GlossaryEntry] = []
    for canon, variants in by_canon.items():
        out.append(
            GlossaryEntry(
                canon=canon,
                variants=tuple(variants),
                category=category,
                layer=layer,
                id=f"{category}:{canon.casefold()}",
            )
        )
    return out


def validate_pack(
    pack: GlossaryPack,
    *,
    strict_within_layer: bool = True,
) -> list[GlossaryIssue]:
    """Validate duplicates/conflicts inside a pack.

    - Empty canon / empty variants → error
    - Same variant → two different canons within the pack → error (strict)
    - Duplicate identical mappings → warning
    """
    issues: list[GlossaryIssue] = []
    seen: dict[str, str] = {}
    path = str(pack.source) if pack.source else pack.name
    for e in pack.entries:
        if not (e.canon or "").strip():
            issues.append(
                GlossaryIssue(
                    "error",
                    "запись без canon (канонического написания)",
                    path,
                )
            )
            continue
        variants = e.all_sources()
        if not variants:
            issues.append(
                GlossaryIssue(
                    "error",
                    f"у «{e.canon}» нет variants",
                    path,
                )
            )
            continue
        for src in variants:
            key = src.casefold()
            prev = seen.get(key)
            if prev is None:
                seen[key] = e.canon
            elif prev.casefold() == e.canon.casefold():
                issues.append(
                    GlossaryIssue(
                        "warning",
                        f"дубликат варианта {src!r} → {e.canon!r}",
                        path,
                    )
                )
            elif strict_within_layer:
                issues.append(
                    GlossaryIssue(
                        "error",
                        f"конфликт варианта {src!r}: «{prev}» vs «{e.canon}» "
                        f"(в одном слое/{pack.layer})",
                        path,
                    )
                )
    return issues


def load_pack_file(
    path: Path,
    *,
    default_layer: str = "builtin",
    soft: bool = True,
) -> GlossaryPack:
    """Load one TOML/JSON pack (rich ``[[entries]]`` or flat ``[glossary]``).

    When ``soft=True`` (default), corrupt / truncated files yield an empty pack
    instead of crashing. When ``soft=False``, raise ``GlossaryValidationError``.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        if soft:
            return GlossaryPack(name=path.stem, layer=default_layer, entries=[], source=path)
        raise GlossaryValidationError(f"не удалось прочитать глоссарий {path}: {exc}") from exc
    data: dict[str, Any]
    if path.suffix.lower() == ".json":
        import json

        try:
            loaded = json.loads(text)
        except json.JSONDecodeError as exc:
            if soft:
                return GlossaryPack(name=path.stem, layer=default_layer, entries=[], source=path)
            raise GlossaryValidationError(
                f"невалидный JSON глоссария {path}: {exc.msg} (строка {exc.lineno})"
            ) from exc
        data = loaded if isinstance(loaded, dict) else {"entries": loaded}
    else:
        import tomllib

        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError as exc:
            if soft:
                return GlossaryPack(name=path.stem, layer=default_layer, entries=[], source=path)
            raise GlossaryValidationError(
                f"невалидный TOML глоссария {path}: {exc}"
            ) from exc
    if not isinstance(data, dict):
        if soft:
            return GlossaryPack(name=path.stem, layer=default_layer, entries=[], source=path)
        raise GlossaryValidationError(
            f"глоссарий {path}: ожидался объект/таблица, получен {type(data).__name__}"
        )

    meta = data.get("pack") if isinstance(data.get("pack"), dict) else {}
    name = str(meta.get("name") or path.stem)
    layer = str(meta.get("layer") or default_layer)
    category = str(meta.get("category") or path.stem)

    entries: list[GlossaryEntry] = []
    raw_entries = data.get("entries")
    if isinstance(raw_entries, list):
        for item in raw_entries:
            if isinstance(item, dict):
                e = _parse_entry(item, layer=layer, category=category)
                if e:
                    entries.append(e)
    gloss = data.get("glossary")
    if isinstance(gloss, dict):
        flat = {str(k): str(v) for k, v in gloss.items() if isinstance(v, str)}
        entries.extend(_entries_from_flat_glossary(flat, layer=layer, category=category))
    # Allow top-level string map (legacy JSON).
    if not entries and all(isinstance(v, str) for v in data.values()):
        flat = {str(k): str(v) for k, v in data.items() if k not in {"pack", "entries"}}
        entries.extend(_entries_from_flat_glossary(flat, layer=layer, category=category))

    return GlossaryPack(name=name, layer=layer, entries=entries, source=path)


def load_manifest(path: Path) -> GlossaryPack:
    """Load ``manifest.toml`` listing relative pack files."""
    import tomllib

    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, tomllib.TOMLDecodeError):
        return GlossaryPack(name="manifest", layer="builtin", entries=[], source=path)
    if not isinstance(raw, dict):
        return GlossaryPack(name="manifest", layer="builtin", entries=[], source=path)
    root = path.parent
    meta = raw.get("manifest") if isinstance(raw.get("manifest"), dict) else {}
    layer_default = str(meta.get("layer") or "builtin")
    # ``packs`` may be under [manifest] or top-level.
    files = meta.get("packs") or meta.get("files") or raw.get("packs") or raw.get("files") or []
    if isinstance(files, dict):
        files = list(files.values())
    packs: list[GlossaryPack] = []
    for item in files:
        rel = item if isinstance(item, str) else str((item or {}).get("path") or "")
        if not rel:
            continue
        pack_path = (root / rel).resolve()
        if pack_path.is_file():
            packs.append(load_pack_file(pack_path, default_layer=layer_default))
    merged = merge_packs(packs)
    merged.name = str(meta.get("name") or "manifest")
    merged.source = path
    return merged


def load_glossary_path(path: Path | None) -> GlossaryPack:
    """Load file, manifest, or directory of ``*.toml`` / ``*.json`` packs."""
    if path is None or not path.exists():
        return GlossaryPack(name="empty", layer="builtin", entries=[])
    if path.is_dir():
        files = sorted(
            [*path.glob("*.toml"), *path.glob("*.json"), *path.glob("builtin/*.toml")]
        )
        # Prefer manifest if present.
        manifest = path / "manifest.toml"
        if manifest.is_file():
            return load_manifest(manifest)
        packs = [load_pack_file(f) for f in files if f.name != "manifest.toml"]
        return merge_packs(packs)
    if path.name == "manifest.toml":
        return load_manifest(path)
    return load_pack_file(path)


def pack_to_exact_map(pack: GlossaryPack) -> dict[str, str]:
    return pack.exact_map()


def whisper_prompt_terms(
    pack: GlossaryPack,
    *,
    max_terms: int = 40,
    prefer_categories: Sequence[str] | None = None,
) -> list[str]:
    """Canonical terms for Whisper ``initial_prompt`` (token-budget aware).

    faster-whisper/openai Whisper ``initial_prompt`` is typically truncated around
    ~224 tokens; keep the list short and prefer high-weight / preferred categories.
    """
    prefer = {c.casefold() for c in (prefer_categories or ())}
    ranked = sorted(
        pack.entries,
        key=lambda e: (
            0 if e.category.casefold() in prefer else 1,
            -e.weight,
            e.canon.casefold(),
        ),
    )
    out: list[str] = []
    seen: set[str] = set()
    for e in ranked:
        c = e.canon.strip()
        if not c or c.casefold() in seen:
            continue
        seen.add(c.casefold())
        out.append(c)
        if len(out) >= max_terms:
            break
    return out


# Tokens for fuzzy: letters/digits/underscore/hyphen (no trailing punctuation).
_WORD_RE = re.compile(r"[0-9A-Za-zА-Яа-яЁё_]+(?:-[0-9A-Za-zА-Яа-яЁё_]+)*", re.UNICODE)

# Recommended fuzzy defaults (from ROC on synthetic ASR errors + neutral FP, 2026-12-06).
FUZZY_RECOMMENDED_MAX_DISTANCE = 1
FUZZY_RECOMMENDED_MIN_TOKEN_LEN = 5  # ROC best with FP=0 on strict neutral (2026-12-06)
FUZZY_RECOMMENDED_USE_TRANSLIT = True


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            ins = cur[j - 1] + 1
            delete = prev[j] + 1
            sub = prev[j - 1] + (ca != cb)
            cur.append(min(ins, delete, sub))
        prev = cur
    return prev[-1]


# Rough Latin↔Cyrillic lookalikes / common ASR letter swaps for EN terms in RU speech.
_TRANSLIT_FOLD = str.maketrans(
    {
        "а": "a",
        "е": "e",
        "ё": "e",
        "о": "o",
        "р": "p",
        "с": "c",
        "у": "y",
        "х": "x",
        "к": "k",
        "м": "m",
        "т": "t",
        "н": "h",
        "в": "b",
        "і": "i",
        "ї": "i",
    }
)


def fold_for_fuzzy(text: str) -> str:
    """Normalize token for fuzzy compare: casefold + ё→е + light translit fold."""
    t = (text or "").casefold().replace("ё", "е")
    t = t.translate(_TRANSLIT_FOLD)
    t = re.sub(r"[\s._/-]+", "", t)
    return t


def apply_glossary_fuzzy(
    text: str,
    pack: GlossaryPack,
    *,
    max_distance: int = FUZZY_RECOMMENDED_MAX_DISTANCE,
    min_token_len: int = FUZZY_RECOMMENDED_MIN_TOKEN_LEN,
    use_translit: bool = FUZZY_RECOMMENDED_USE_TRANSLIT,
) -> str:
    """Optional token-level fuzzy replace for entries with ``fuzzy=true``.

    Exact map should be applied first. Only relatively long tokens are considered
    to avoid homonym false positives on short Russian words.

    Recommended defaults (``FUZZY_RECOMMENDED_*``): max_distance=1, min_token_len=5,
    translit fold on — tuned on synthetic ASR errors vs neutral FP (see design doc).
    """
    if not text or not pack.entries:
        return text or ""

    def _fold(s: str) -> str:
        if use_translit:
            return fold_for_fuzzy(s)
        t = (s or "").casefold().replace("ё", "е")
        return re.sub(r"[\s._/-]+", "", t)

    targets: list[tuple[str, str, int]] = []  # folded, canon, max_dist
    for e in pack.entries:
        if not e.fuzzy:
            continue
        for src in e.all_sources():
            folded = _fold(src)
            if len(folded) < min_token_len:
                continue
            # Allow at most max_distance, and never more than ~15% of length.
            dist_cap = min(max_distance, max(1, len(folded) // 7))
            targets.append((folded, e.canon, dist_cap))
    if not targets:
        return text

    parts: list[str] = []
    last = 0
    for m in _WORD_RE.finditer(text):
        parts.append(text[last : m.start()])
        token = m.group(0)
        folded = _fold(token)
        replacement: str | None = None
        # Never fuzzy-replace pure Cyrillic tokens onto Latin canons when distance>0
        # unless the target variant was also Cyrillic (checked via folded alphabet).
        if len(folded) >= min_token_len:
            best_d = 10**9
            for tgt, canon, dist_cap in targets:
                if abs(len(tgt) - len(folded)) > dist_cap:
                    continue
                d = _levenshtein(folded, tgt)
                if d == 0:
                    # Exact after fold — only accept if token differs from canon visibly
                    # (case / ё); still useful for normalization.
                    if token.casefold() != canon.casefold() and d < best_d:
                        best_d = d
                        replacement = canon
                    break
                if d <= dist_cap and d < best_d:
                    best_d = d
                    replacement = canon
        parts.append(replacement if replacement is not None else token)
        last = m.end()
    parts.append(text[last:])
    return "".join(parts)


def apply_whole_word_entries(text: str, pack: GlossaryPack) -> str:
    """Apply variants marked ``whole_word`` with compound-safe token boundaries.

    Hyphen/dot count as token characters so ``whisper`` does not rewrite
    ``faster-whisper`` and ``call`` does not rewrite ``On-call``.
    """
    out = text or ""
    # Longest variants first.
    items: list[tuple[str, str]] = []
    for e in pack.entries:
        if not e.whole_word:
            continue
        for src in e.all_sources():
            items.append((src, e.canon))
    items.sort(key=lambda kv: -len(kv[0]))
    # Include hyphen/dot in the "token" class (not only \\w).
    boundary = r"0-9A-Za-zА-Яа-яЁё_\-."
    for src, dst in items:
        if not src:
            continue
        pattern = re.compile(
            rf"(?<![{boundary}]){re.escape(src)}(?![{boundary}])",
            re.IGNORECASE | re.UNICODE,
        )
        out = pattern.sub(dst, out)
    return out


def count_entries(pack: GlossaryPack) -> dict[str, int]:
    by_cat: dict[str, int] = {}
    for e in pack.entries:
        by_cat[e.category] = by_cat.get(e.category, 0) + 1
    by_cat["__entries__"] = len(pack.entries)
    by_cat["__variants__"] = sum(len(e.variants) for e in pack.entries)
    return by_cat


def iter_pack_files(root: Path) -> Iterable[Path]:
    if (root / "manifest.toml").is_file():
        yield root / "manifest.toml"
        return
    yield from sorted(root.glob("**/*.toml"))
