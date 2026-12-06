"""Corrupt or empty glossary files must not abort polish."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.asr.polish import (
    default_polish_options,
    load_term_glossary,
    polish_asr_text,
)


def test_broken_and_empty_glossary_keep_builtin_terms(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("JAZZ_SCRIBE_GLOSSARY_FILE", raising=False)
    monkeypatch.delenv("JAZZ_GLOSSARY_FILE", raising=False)
    monkeypatch.delenv("JAZZ_SCRIBE_USER_GLOSSARY", raising=False)
    root = tmp_path / "Документы Jazz"
    root.mkdir()
    samples = {
        "битый-глоссарий.json": "{",
        "битый-глоссарий.toml": "[[[",
        "пустой.json": "",
        "пустой.toml": "",
        "пустой-объект.json": "{}",
    }
    raw = "салют джаз на связи"
    for name, body in samples.items():
        path = root / name
        path.write_text(body, encoding="utf-8")
        terms = load_term_glossary(path)
        assert terms["салют джаз"] == "СалютДжаз"
        opts = default_polish_options(
            glossary_path=path,
            include_user_glossary=False,
            project_dir=root,
        )
        assert "СалютДжаз" in polish_asr_text(raw, options=opts)

    binary = root / "битые-байты.json"
    binary.write_bytes(b"\xff\xfe{")
    terms = load_term_glossary(binary)
    assert terms["салют джаз"] == "СалютДжаз"
    opts = default_polish_options(
        glossary_path=binary,
        include_user_glossary=False,
    )
    assert "СалютДжаз" in polish_asr_text(raw, options=opts)
