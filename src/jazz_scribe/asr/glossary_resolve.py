"""Resolve layered glossaries: builtin < user < project < meeting.

Discovery:
- env ``JAZZ_SCRIBE_GLOSSARY_FILE`` / ``JAZZ_GLOSSARY_FILE`` (explicit file)
- ``glossary.toml`` in meeting dir → meeting layer
- ``glossary.toml`` in project dir → project layer
- user file: ``JAZZ_SCRIBE_USER_GLOSSARY`` or ``~/.config/jazz-scribe/glossary.toml``
- optional builtin manifest under ``config/glossaries/manifest.toml``

Priority (higher wins on the same variant): meeting > project > user > builtin.
CLI ``--glossary-file`` / ``--asr-glossary-file`` is the strongest *explicit* overlay
(treated as project layer unless the file's ``[pack].layer`` says otherwise).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from jazz_scribe.asr.glossary_packs import (
    LAYER_ORDER,
    GlossaryEntry,
    GlossaryPack,
    GlossaryValidationError,
    load_glossary_path,
    load_pack_file,
    merge_packs,
    validate_pack,
)

GLOSSARY_ENV_KEYS = ("JAZZ_SCRIBE_GLOSSARY_FILE", "JAZZ_GLOSSARY_FILE")
USER_GLOSSARY_ENV = "JAZZ_SCRIBE_USER_GLOSSARY"
GLOSSARY_FILENAME = "glossary.toml"


@dataclass(slots=True)
class GlossaryResolveResult:
    pack: GlossaryPack
    sources: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)


def user_glossary_default_path() -> Path:
    override = os.environ.get(USER_GLOSSARY_ENV, "").strip()
    if override:
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else Path.home() / ".config"
    return base / "jazz-scribe" / GLOSSARY_FILENAME


def env_glossary_path() -> Path | None:
    for key in GLOSSARY_ENV_KEYS:
        raw = os.environ.get(key, "").strip()
        if raw:
            return Path(raw).expanduser()
    return None


def discover_glossary_toml(directory: Path | None) -> Path | None:
    if directory is None:
        return None
    path = Path(directory) / GLOSSARY_FILENAME
    return path if path.is_file() else None


def _load_strict(path: Path, *, default_layer: str) -> GlossaryPack:
    """Load with validation; raise GlossaryValidationError on bad structure."""
    pack = load_pack_file(path, default_layer=default_layer, soft=False)
    issues = validate_pack(pack, strict_within_layer=True)
    hard = [i for i in issues if i.severity == "error"]
    if hard:
        msg = "; ".join(f"{i.path}: {i.message}" for i in hard)
        raise GlossaryValidationError(msg)
    return pack


def _load_soft(path: Path, *, default_layer: str) -> GlossaryPack:
    return load_pack_file(path, default_layer=default_layer, soft=True)


def resolve_layered_glossary(
    *,
    explicit_path: Path | None = None,
    project_dir: Path | None = None,
    meeting_dir: Path | None = None,
    include_builtin_manifest: Path | None = None,
    include_user: bool = True,
    use_env_file: bool = True,
    strict: bool = True,
) -> GlossaryResolveResult:
    """Merge discovered glossary layers. Does not change product default polish."""
    packs: list[GlossaryPack] = []
    sources: list[str] = []
    warnings: list[str] = []
    conflicts: list[str] = []

    loader = _load_strict if strict else _load_soft

    if include_builtin_manifest is not None and include_builtin_manifest.exists():
        builtin = load_glossary_path(include_builtin_manifest)
        # Force builtin layer for merge ranking even if pack meta differs.
        packs.append(
            GlossaryPack(
                name=builtin.name,
                layer="builtin",
                entries=[
                    GlossaryEntry(
                        canon=e.canon,
                        variants=e.variants,
                        category=e.category,
                        weight=e.weight,
                        layer="builtin",
                        whole_word=e.whole_word,
                        fuzzy=e.fuzzy,
                        context=e.context,
                        id=e.id,
                        notes=e.notes,
                    )
                    for e in builtin.entries
                ],
                source=builtin.source,
            )
        )
        sources.append(f"builtin:{include_builtin_manifest}")

    if include_user:
        user_path = user_glossary_default_path()
        if user_path.is_file():
            try:
                packs.append(loader(user_path, default_layer="user"))
                sources.append(f"user:{user_path}")
            except GlossaryValidationError as exc:
                if strict:
                    raise
                warnings.append(f"user glossary skipped: {exc}")

    project_toml = discover_glossary_toml(project_dir)
    if project_toml is not None:
        packs.append(loader(project_toml, default_layer="project"))
        sources.append(f"project:{project_toml}")

    meeting_toml = discover_glossary_toml(meeting_dir)
    if meeting_toml is not None:
        packs.append(loader(meeting_toml, default_layer="meeting"))
        sources.append(f"meeting:{meeting_toml}")

    explicit = explicit_path
    if explicit is None and use_env_file:
        explicit = env_glossary_path()
    if explicit is not None:
        path = Path(explicit).expanduser()
        if not path.exists():
            raise GlossaryValidationError(
                f"глоссарий не найден: {path} "
                f"(флаг --glossary-file / --asr-glossary-file или "
                f"{'/'.join(GLOSSARY_ENV_KEYS)})"
            )
        if path.is_dir() or path.name == "manifest.toml":
            packs.append(load_glossary_path(path))
        else:
            packs.append(loader(path, default_layer="project"))
        sources.append(f"explicit:{path}")

    merged = (
        merge_packs(packs)
        if packs
        else GlossaryPack(name="empty", layer="builtin", entries=[])
    )
    # Cross-layer duplicate canons with different winning variants → info only.
    for pack in packs:
        for issue in validate_pack(pack, strict_within_layer=False):
            if issue.severity == "warning":
                warnings.append(f"{pack.name}: {issue.message}")
            elif issue.severity == "error":
                conflicts.append(f"{pack.name}: {issue.message}")

    # Detect same variant across layers mapping to different canons (informational).
    by_variant: dict[str, list[tuple[str, str]]] = {}
    for pack in packs:
        for e in pack.entries:
            for v in e.all_sources():
                by_variant.setdefault(v.casefold(), []).append((pack.layer, e.canon))
    for key, owners in by_variant.items():
        canons = {c for _layer, c in owners}
        if len(canons) > 1:
            layers = ", ".join(f"{layer}->{canon}" for layer, canon in owners)
            conflicts.append(
                f"вариант {key!r} конфликтует между слоями ({layers}); "
                f"побеждает более высокий слой ({' > '.join(reversed(LAYER_ORDER))})"
            )

    return GlossaryResolveResult(
        pack=merged,
        sources=sources,
        warnings=warnings,
        conflicts=conflicts,
    )


def resolve_cli_glossary_path(
    *,
    glossary_file: Path | None = None,
    asr_glossary_file: Path | None = None,
) -> Path | None:
    """CLI precedence: --glossary-file > --asr-glossary-file > env."""
    if glossary_file is not None:
        return Path(glossary_file)
    if asr_glossary_file is not None:
        return Path(asr_glossary_file)
    return env_glossary_path()
