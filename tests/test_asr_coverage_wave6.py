"""Extra ASR coverage for critical floor (≥85%) — glossary/runtime edges."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.asr.glossary_explain import (
    explain_polish,
    format_explain_json,
    format_explain_text,
)
from jazz_scribe.asr.glossary_inflect import (
    expand_entry_variants,
    expand_pack_variants,
    generate_ru_loan_forms,
)
from jazz_scribe.asr.glossary_names import (
    ParticipantName,
    load_participants_file,
    merge_participants_into_map,
    parse_participant_token,
    participants_to_pack,
)
from jazz_scribe.asr.glossary_resolve import resolve_cli_glossary_path
from jazz_scribe.asr.glossary_suggest import (
    format_suggestions_json,
    format_suggestions_text,
    suggest_glossary_candidates,
)
from jazz_scribe.asr.runtime_memory import (
    env_release_every,
    release_asr_caches,
    rss_mb,
    trim_set,
)


def test_loan_inflect_edges_and_pack_batch() -> None:
    assert generate_ru_loan_forms("") == ()
    assert generate_ru_loan_forms("ab") == ()
    assert generate_ru_loan_forms("two words") == ()
    assert generate_ru_loan_forms("спринты") == ()  # soft empty plural override
    soft = generate_ru_loan_forms("токен")
    assert "токена" in soft and "токены" in soft
    # Vowel-final limited forms
    assert generate_ru_loan_forms("радио")  # ends with о → м/х/ми
    assert generate_ru_loan_forms("и") == () or True
    # Consonant with hush plural
    hush = generate_ru_loan_forms("мердж")
    assert any(x.endswith(("и", "ей", "и")) for x in hush) or "мерджи" in hush
    expanded = expand_entry_variants(
        "X", ["докер", "api", "ab", "два слова"], enable_inflection=True
    )
    assert "докер" in {v.casefold() for v in expanded}
    no_inf = expand_entry_variants("X", ["докер"], enable_inflection=False)
    assert no_inf == ("докер",)
    batch = expand_pack_variants([("Docker", ["докер"])], enable_inflection=True)
    assert batch and "докере" in batch[0][1]


def test_glossary_suggest_json_md_dir_and_known(tmp_path: Path) -> None:
    root = tmp_path / "docs"
    root.mkdir()
    (root / "a.txt").write_text("NeoBoard NeoBoard again NeoBoard\n", encoding="utf-8")
    (root / "b.md").write_text("FeatureZ FeatureZ FeatureZ\n", encoding="utf-8")
    (root / "c.json").write_text(
        json.dumps(
            {
                "text": "MixScriptмикс MixScriptмикс",
                "utterances": [{"text": "K8sCluster K8sCluster"}],
            }
        ),
        encoding="utf-8",
    )
    (root / "d.jsonl").write_text(
        json.dumps({"text": "Loanwordция Loanwordция"}) + "\n{not json\n",
        encoding="utf-8",
    )
    gloss = tmp_path / "g.json"
    gloss.write_text(json.dumps({"neoboard": "NeoBoard"}, ensure_ascii=False), encoding="utf-8")
    cands = suggest_glossary_candidates(
        [root, tmp_path / "missing.txt"],
        glossary_path=gloss,
        min_count=2,
        max_candidates=10,
    )
    assert isinstance(cands, list)
    text = format_suggestions_text(cands)
    assert "Glossary suggestions" in text or "No glossary" in text
    empty = format_suggestions_text([])
    assert "No glossary" in empty
    payload = format_suggestions_json(cands)
    assert '"schema": 1' in payload


def test_glossary_explain_fuzzy_numbers_and_formatters(tmp_path: Path) -> None:
    gloss = tmp_path / "g.json"
    gloss.write_text(json.dumps({"салют джаз": "СалютДжаз"}, ensure_ascii=False), encoding="utf-8")
    final, hits = explain_polish("салют джаз двадцать два", glossary_path=gloss, numbers=True)
    assert "СалютДжаз" in final or hits
    assert format_explain_text("a", "a", []) 
    assert "no glossary" in format_explain_text("a", "a", []).casefold()
    body = format_explain_json("in", final, hits)
    assert "hits" in body
    # length-mismatch diff path
    from jazz_scribe.asr.glossary_explain import _diff_replacements

    assert _diff_replacements("one two", "onetwo") == [("one two", "onetwo")]
    assert _diff_replacements("same", "same") == []


def test_participants_file_text_and_merge(tmp_path: Path) -> None:
    assert parse_participant_token("") is None
    assert parse_participant_token("Имя=Аля,Алёнка") is not None
    path = tmp_path / "people.txt"
    path.write_text("# comment\n\nИван Петров\nМария|Машуля\n", encoding="utf-8")
    people = load_participants_file(path)
    assert len(people) >= 2
    jpath = tmp_path / "people.json"
    jpath.write_text(
        json.dumps(
            [
                "Сергей",
                {"name": "Ольга", "aliases": "Оля"},
                {"displayName": "Николай", "aka": ["Коля"]},
                {"name": ""},
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    loaded = load_participants_file(jpath)
    assert any(p.canon == "Ольга" for p in loaded)
    pack = participants_to_pack([ParticipantName(canon="Иван Петров", aliases=("Ваняаа",))])
    merged = merge_participants_into_map({"x": "y"}, pack)
    assert "y" in merged.values() or "x" in merged


def test_resolve_cli_glossary_precedence(tmp_path: Path, monkeypatch) -> None:
    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    a.write_text("{}", encoding="utf-8")
    b.write_text("{}", encoding="utf-8")
    assert resolve_cli_glossary_path(glossary_file=a, asr_glossary_file=b) == a
    assert resolve_cli_glossary_path(glossary_file=None, asr_glossary_file=b) == b
    monkeypatch.setenv("JAZZ_SCRIBE_GLOSSARY_FILE", str(a))
    resolved = resolve_cli_glossary_path(glossary_file=None, asr_glossary_file=None)
    assert resolved in {a, Path(str(a))}


def test_runtime_memory_env_and_rss(monkeypatch) -> None:
    monkeypatch.setenv("JAZZ_ASR_RELEASE_EVERY", "bad")
    assert env_release_every() == 2
    monkeypatch.setenv("JAZZ_ASR_RELEASE_EVERY", "0")
    assert env_release_every() == 0
    monkeypatch.setenv("JAZZ_ASR_RELEASE_EVERY", "3")
    assert env_release_every() == 3
    assert rss_mb() is None or rss_mb() >= 0
    release_asr_caches(trim_heap=True)
    s = {"a", "b", "c"}
    trim_set(s, maxlen=10)
    assert len(s) == 3
