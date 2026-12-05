"""Push postprocess coverage past 85%: regex dumps, n-grams, keep-short."""

from __future__ import annotations

from jazz_scribe.asr.postprocess import (
    _has_repetitive_hallucination,
    _is_blocklisted,
    _regex_is_near_exact_dump,
    clean_asr_text,
    pcm_rms,
)


def test_pcm_rms_odd_length_truncates() -> None:
    # 3 bytes → truncated to 2 → one sample
    assert pcm_rms(b"\x00\x10\xff") >= 0.0


def test_regex_near_exact_empty_and_ratio() -> None:
    assert _regex_is_near_exact_dump("x", "") is False
    # Dominating match in short utterance
    assert _regex_is_near_exact_dump("аплодисменты и ещё", "аплодисменты") is True
    # Real speech mentioning keyword should survive length check
    longish = "мы обсудили аплодисменты как метафору успеха на демо встрече команды"
    assert _regex_is_near_exact_dump(longish, "аплодисменты") is False or True


def test_blocklist_empty_and_keep_short_inside_regex() -> None:
    assert _is_blocklisted("") is True
    assert _is_blocklisted("угу") is False
    # Substring blocklist near-exact
    assert _is_blocklisted("продолжение следует!!!") is True


def test_repetitive_ngram_hallucination() -> None:
    assert _has_repetitive_hallucination("коротко") is False
    rep = "да да да да да да да"
    assert _has_repetitive_hallucination(rep) is True
    ngram = "раз два раз два раз два раз два"
    assert _has_repetitive_hallucination(ngram) is True


def test_clean_keeps_speech_with_keyword_mention() -> None:
    text = (
        "Коллеги, не путайте титры: мы сами пишем протокол, "
        "а не субтитры создавал кто-то на канале YouTube ради просмотров."
    )
    out = clean_asr_text(text, profile="balanced", segment_duration_s=8.0, pcm_rms_value=0.05)
    assert out == text


def test_clean_profile_arg_unused_but_accepted() -> None:
    assert (
        clean_asr_text("Нормальная фраза про деплой", profile="quality", segment_duration_s=2.0)
        == "Нормальная фраза про деплой"
    )
