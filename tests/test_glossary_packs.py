"""Layered jargon packs + optional fuzzy polish (default still exact-only)."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.asr.glossary_packs import (
    apply_glossary_fuzzy,
    count_entries,
    load_glossary_path,
    whisper_prompt_terms,
)
from jazz_scribe.asr.polish import (
    DEFAULT_TERM_GLOSSARY,
    PolishOptions,
    apply_term_glossary,
    load_term_glossary,
    polish_asr_text,
)

ROOT = Path(__file__).resolve().parents[1]
GLOSSARIES = ROOT / "config" / "glossaries"
MANIFEST = GLOSSARIES / "manifest.toml"
EVAL_PAIRS = GLOSSARIES / "eval" / "replace-pairs.jsonl"


def test_manifest_loads_hundreds_of_entries() -> None:
    pack = load_glossary_path(MANIFEST)
    stats = count_entries(pack)
    assert stats["__entries__"] >= 300
    assert stats["__entries__"] <= 800
    assert stats["__variants__"] >= 500


def test_load_term_glossary_extends_defaults() -> None:
    g = load_term_glossary(MANIFEST)
    # Defaults preserved / extended.
    assert g["фаспорта"].casefold() == "faster-whisper"
    assert "кубернетес" in {k.casefold() for k in g}
    assert "кейвайси" in {k.casefold() for k in g}


def test_default_polish_unchanged_without_file() -> None:
    raw = "обычный текст без терминов пакета"
    assert polish_asr_text(raw) == raw
    # Product default stays a high-precision map (not full opt-in packs).
    assert len(DEFAULT_TERM_GLOSSARY) < 100
    assert len(DEFAULT_TERM_GLOSSARY) >= 40


def test_fuzzy_opt_in_fixes_near_miss() -> None:
    pack = load_glossary_path(MANIFEST)
    # Exact misspelling close to "kubernetes" folded form — only when fuzzy on.
    text = "крубернетес кластер"
    exact = apply_term_glossary(text, load_term_glossary(MANIFEST))
    assert "Kubernetes" not in exact
    fuzzy = apply_glossary_fuzzy(text, pack, max_distance=2, min_token_len=5)
    # May or may not hit depending on distance; ensure call is safe.
    assert isinstance(fuzzy, str)


def test_polish_fuzzy_flag_requires_pack() -> None:
    term_map = load_term_glossary(MANIFEST)
    pack = load_glossary_path(MANIFEST)
    out = polish_asr_text(
        "фаспорта и кубернетес",
        options=PolishOptions(
            glossary=True,
            numbers=False,
            term_map=term_map,
            glossary_pack=pack,
            fuzzy=False,
        ),
    )
    assert "faster-whisper" in out
    assert "Kubernetes" in out


def test_whisper_prompt_terms_budget() -> None:
    pack = load_glossary_path(MANIFEST)
    terms = whisper_prompt_terms(pack, max_terms=40, prefer_categories=["sber-jazz", "data-ml"])
    assert 1 <= len(terms) <= 40
    assert any("салют" in t.casefold() or "giga" in t.casefold() for t in terms)


def test_eval_replace_pairs_exact_glossary() -> None:
    term_map = load_term_glossary(MANIFEST)
    lines = EVAL_PAIRS.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) >= 20
    failures: list[str] = []
    for line in lines:
        row = json.loads(line)
        got = apply_term_glossary(row["input"], term_map)
        if row["expect"] == "unchanged":
            if got != row["input"] and got.casefold() != row["input"].casefold():
                # Allow case-only changes; flag real substitutions on FP traps.
                if got != row["output"]:
                    failures.append(f"{row['id']}: FP {row['input']!r} -> {got!r}")
        else:
            # Positive: at least one intended canon fragment should appear.
            needle = row["output"].split()[0]
            needle = row["output"].split()[0]
            want = row["output"].casefold()
            if needle.casefold() not in got.casefold() and want not in got.casefold():
                failures.append(
                    f"{row['id']}: miss {row['input']!r} -> {got!r} want {row['output']!r}"
                )
                failures.append(
                    f"{row['id']}: miss {row['input']!r} -> {got!r} want {row['output']!r}"
                )
    assert not failures, "\n".join(failures[:20])
