"""Participant name dynamic glossary — safe cases, no short diminutive FP."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.asr.glossary_names import (
    ParticipantName,
    load_participants_file,
    parse_participants_arg,
    participants_to_pack,
    variants_for_participant,
)
from jazz_scribe.asr.polish import PolishOptions, apply_term_glossary, polish_asr_text


def test_full_name_case_forms_normalize() -> None:
    p = ParticipantName(canon="Иван Петров")
    variants = variants_for_participant(p)
    assert "Ивана Петрова" in variants or any(
        "ивана петров" in v.casefold() for v in variants
    )
    # No bare surname — avoids cascade Иван Иван Петров.
    assert "Петров" not in variants
    assert "Петрова" not in variants
    pack = participants_to_pack([p])
    text = "Поручение для Ивана Петрова на спринт"
    out = apply_term_glossary(text, pack.exact_map())
    assert out.count("Иван") == 1
    assert "Иван Петров" in out


def test_short_diminutive_not_auto_mapped() -> None:
    p = ParticipantName(canon="Иван Петров", aliases=("Ваня", "Ване"))
    variants = {v.casefold() for v in variants_for_participant(p)}
    assert "ваня" not in variants
    assert "ване" not in variants


def test_explicit_long_alias_ok() -> None:
    p = ParticipantName(canon="Александр Смирнов", aliases=("Санек",))  # 5 chars
    variants = {v.casefold() for v in variants_for_participant(p)}
    assert "санек" in variants


def test_participants_arg_and_file(tmp_path: Path) -> None:
    people = parse_participants_arg(["Иван Петров", "Мария|Машкаа"])
    assert people[0].canon == "Иван Петров"
    path = tmp_path / "participants.json"
    path.write_text(
        json.dumps(
            [
                {"name": "Борис Козлов"},
                {"name": "Ольга", "aliases": ["Олечка"]},
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    loaded = load_participants_file(path)
    assert loaded[0].canon == "Борис Козлов"
    pack = participants_to_pack(people + loaded)
    assert pack.entries


def test_golden_participants_no_fp_on_neutral() -> None:
    """Roster first names alone must not rewrite unrelated words."""
    pack = participants_to_pack(
        [
            ParticipantName(canon="Николай"),
            ParticipantName(canon="Алиса"),
            ParticipantName(canon="Борис"),
        ]
    )
    neutral = "обычный текст про кластер и релиз без имён из ростера встречи"
    out = polish_asr_text(
        neutral,
        options=PolishOptions(
            glossary=True,
            numbers=False,
            term_map=pack.exact_map(),
            glossary_pack=pack,
        ),
    )
    assert out == neutral
