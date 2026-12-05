"""Glossary file loading / polish options edge cases."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.asr.polish import (
    DEFAULT_TERM_GLOSSARY,
    PolishOptions,
    default_polish_options,
    load_glossary_pack,
    load_term_glossary,
    polish_asr_text,
)


def test_load_term_glossary_missing_path_returns_defaults(tmp_path: Path) -> None:
    missing = tmp_path / "nope.toml"
    assert load_term_glossary(missing) == dict(DEFAULT_TERM_GLOSSARY)
    assert load_term_glossary(None) == dict(DEFAULT_TERM_GLOSSARY)


def test_load_term_glossary_flat_json(tmp_path: Path) -> None:
    path = tmp_path / "g.json"
    path.write_text(
        json.dumps({"foo bar": "FooBar", "салют джаз": "OVERRIDE"}, ensure_ascii=False),
        encoding="utf-8",
    )
    data = load_term_glossary(path)
    assert data["foo bar"] == "FooBar"
    assert data["салют джаз"] == "OVERRIDE"
    # defaults preserved unless overridden
    assert "faster whisper" in data


def test_load_term_glossary_toml_section(tmp_path: Path) -> None:
    path = tmp_path / "g.toml"
    path.write_text(
        '[glossary]\n"alpha beta" = "AlphaBeta"\n',
        encoding="utf-8",
    )
    data = load_term_glossary(path)
    assert data["alpha beta"] == "AlphaBeta"


def test_load_term_glossary_toml_flat_keys(tmp_path: Path) -> None:
    path = tmp_path / "flat.toml"
    path.write_text('"zeta gamma" = "ZetaGamma"\n', encoding="utf-8")
    data = load_term_glossary(path)
    assert data["zeta gamma"] == "ZetaGamma"


def test_load_glossary_pack_none_when_missing(tmp_path: Path) -> None:
    assert load_glossary_pack(None) is None
    assert load_glossary_pack(tmp_path / "absent.toml") is None


def test_polish_disabled_returns_raw() -> None:
    raw = "Salute Jazz пятнадцатое декабря"
    assert polish_asr_text(raw, options=PolishOptions(enabled=False)) == raw


def test_default_polish_options_with_file(tmp_path: Path) -> None:
    path = tmp_path / "g.json"
    path.write_text(json.dumps({"x y": "XY"}), encoding="utf-8")
    opts = default_polish_options(glossary_path=path, fuzzy=True)
    assert opts.enabled is True
    assert opts.fuzzy is True
    assert opts.term_map is not None
    assert opts.term_map["x y"] == "XY"


def test_empty_key_in_glossary_skipped() -> None:
    # Empty source key must not wipe the string
    out = polish_asr_text(
        "hello",
        options=PolishOptions(term_map={"": "X", "hello": "hi"}),
    )
    assert out == "hi"


def test_load_term_glossary_legacy_empty_pack_json(tmp_path: Path) -> None:
    """When pack.entries is empty, polish falls back to legacy flat JSON parse."""
    path = tmp_path / "legacy.json"
    # Empty object → no entries from load_pack_file; legacy branch still runs.
    path.write_text("{}", encoding="utf-8")
    data = load_term_glossary(path)
    assert "faster whisper" in data  # defaults preserved


def test_load_term_glossary_legacy_toml_flat(tmp_path: Path) -> None:
    path = tmp_path / "legacy.toml"
    # Non-string values prevent flat entry extraction in load_pack_file.
    path.write_text("n = 1\n", encoding="utf-8")
    data = load_term_glossary(path)
    assert isinstance(data, dict)
