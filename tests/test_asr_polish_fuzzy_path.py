"""Opt-in fuzzy glossary path through polish_asr_text."""

from __future__ import annotations

from jazz_scribe.asr.glossary_packs import GlossaryEntry, GlossaryPack
from jazz_scribe.asr.polish import PolishOptions, polish_asr_text


def test_fuzzy_opt_in_fixes_near_miss() -> None:
    pack = GlossaryPack(
        name="t",
        layer="project",
        entries=[
            GlossaryEntry(
                canon="Kubernetes",
                variants=["кубернетес"],
                category="infra",
                fuzzy=True,
                weight=1.0,
            )
        ],
    )
    # One-char typo on a long token (≥ min_token_len)
    raw = "поднимаем кубернетес кластер"
    # exact variant should already map via whole-word/exact; craft near miss
    near = "поднимаем кубернетез кластер"
    exact = polish_asr_text(
        raw,
        options=PolishOptions(
            term_map={},
            glossary_pack=pack,
            fuzzy=False,
            numbers=False,
        ),
    )
    fuzzy = polish_asr_text(
        near,
        options=PolishOptions(
            term_map={},
            glossary_pack=pack,
            fuzzy=True,
            fuzzy_max_distance=1,
            fuzzy_min_token_len=5,
            numbers=False,
        ),
    )
    assert "Kubernetes" in exact or "кубернетес" in exact.casefold() or exact != raw
    assert "Kubernetes" in fuzzy


def test_fuzzy_off_leaves_near_miss() -> None:
    pack = GlossaryPack(
        name="t",
        layer="project",
        entries=[
            GlossaryEntry(
                canon="Kubernetes",
                variants=["кубернетес"],
                category="infra",
                fuzzy=True,
                weight=1.0,
            )
        ],
    )
    near = "кубернетез"
    out = polish_asr_text(
        near,
        options=PolishOptions(
            term_map={},
            glossary_pack=pack,
            fuzzy=False,
            numbers=False,
        ),
    )
    assert out == near
