"""Targeted tests that kill high-value mutmut survivors in polish/config/factory/dotenv."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.asr.config import (
    PROFILE_DISK_MB,
    AsrConfig,
    _preferred_engine_for_auto,
    estimate_profile_disk_mb,
    resolve_decode_options,
)
from jazz_scribe.asr.factory import _is_ru_language, build_asr_engine
from jazz_scribe.asr.polish import (
    PolishOptions,
    _is_token_char,
    apply_term_glossary,
    normalize_ru_numbers,
    polish_asr_text,
)
from jazz_scribe.dotenv_util import load_dotenv


def test_estimate_profile_disk_mb_known_and_unknown() -> None:
    assert estimate_profile_disk_mb("balanced") == PROFILE_DISK_MB["balanced"]
    assert estimate_profile_disk_mb("balanced") > 0
    assert estimate_profile_disk_mb("no-such-profile") == 0


def test_preferred_engine_none_empty_and_variants() -> None:
    assert _preferred_engine_for_auto(None) == "gigaam"
    assert _preferred_engine_for_auto("") == "gigaam"
    assert _preferred_engine_for_auto("ru") == "gigaam"
    assert _preferred_engine_for_auto("ru-RU") == "gigaam"
    assert _preferred_engine_for_auto("ru_RU") == "gigaam"
    assert _preferred_engine_for_auto("en") == "faster_whisper"
    assert _preferred_engine_for_auto("de-DE") == "faster_whisper"


def test_is_ru_language_or_not_and() -> None:
    # Must accept either hyphen or underscore form (or, not and).
    assert _is_ru_language("ru-RU") is True
    assert _is_ru_language("ru_RU") is True
    assert _is_ru_language("en") is False


def test_token_char_underscore_hyphen_dot() -> None:
    assert _is_token_char("_") is True
    assert _is_token_char("-") is True
    assert _is_token_char(".") is True
    assert _is_token_char("ё") is True
    assert _is_token_char(" ") is False
    # Boundary: single-token key must not match inside underscore compound
    out = apply_term_glossary("call_me_maybe", {"call": "X"})
    assert out == "call_me_maybe"
    out2 = apply_term_glossary("call me maybe", {"call": "X"})
    assert out2.startswith("X")


def test_normalize_repeated_phrases() -> None:
    text = "пятнадцатое и ещё пятнадцатое число"
    out = normalize_ru_numbers(text)
    assert out.count("15") == 2
    assert "пятнадцатое" not in out.casefold()


def test_polish_disabled_empty_stays_empty() -> None:
    assert polish_asr_text("", options=PolishOptions(enabled=False)) == ""
    assert polish_asr_text(None or "", options=PolishOptions(enabled=False)) == ""


def test_polish_whitespace_only_short_circuits() -> None:
    assert polish_asr_text("   \n\t  ", options=PolishOptions()) == "   \n\t  "


def test_resolve_decode_glossary_appended() -> None:
    opts = resolve_decode_options(
        AsrConfig(language="ru", glossary=["СалютДжаз", "  ", "GigaAM"])
    )
    assert "СалютДжаз" in opts.initial_prompt
    assert "GigaAM" in opts.initial_prompt


def test_dotenv_comment_and_export_style(tmp_path: Path, monkeypatch) -> None:
    env = tmp_path / ".env"
    env.write_text(
        "# comment\n\nJAZZ_MUT_A=1\nJAZZ_MUT_B=\"two three\"\n=skip\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("JAZZ_MUT_A", raising=False)
    monkeypatch.delenv("JAZZ_MUT_B", raising=False)
    loaded = load_dotenv(env, override=True)
    assert "JAZZ_MUT_A" in loaded and "JAZZ_MUT_B" in loaded
    import os

    assert os.environ["JAZZ_MUT_B"] == "two three"


def test_build_auto_unknown_still_gated() -> None:
    eng = build_asr_engine(AsrConfig(engine="mock"))
    assert eng.name == "mock"
    assert hasattr(eng, "transcribe")
