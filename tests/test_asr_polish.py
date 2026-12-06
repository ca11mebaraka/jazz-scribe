"""ASR transcript polish: number/date canonicalize + term glossary."""

from __future__ import annotations

from jazz_scribe.asr.polish import (
    DEFAULT_TERM_GLOSSARY,
    PolishOptions,
    apply_term_glossary,
    normalize_ru_numbers,
    normalize_ru_particles,
    polish_asr_text,
)
from jazz_scribe.selftest.normalize import normalize_text
from jazz_scribe.selftest.scorer import wer


def test_normalize_ru_numbers_dates_and_counts() -> None:
    assert "15" in normalize_ru_numbers("срок пятнадцатое декабря")
    assert "22" in normalize_ru_numbers("до двадцать второго декабря")
    assert "31" in normalize_ru_numbers("тридцать первого декабря")
    out = normalize_ru_numbers(
        "сорок два участника, девятьсот восемьдесят семь минут, "
        "две тысячи двадцать шестого года, версия ноль один девять"
    )
    assert "42" in out
    assert "987" in out
    assert "2026" in out
    assert "0.1.9" in out or "019" in out
    assert normalize_ru_numbers("около одиннадцать тысяч рублей") == "около 11000 рублей"
    assert "17" in normalize_ru_numbers("мантикора семнадцать стою")


def test_normalize_ru_particles_from_sova_errors() -> None:
    """Regression: GigaAM often drops hyphens on common RU particles (SOVA T5)."""
    assert normalize_ru_particles("теперь ты знаешь чуть чуть больше") == (
        "теперь ты знаешь чуть-чуть больше"
    )
    assert normalize_ru_particles("потому что не хочется единицу все таки") == (
        "потому что не хочется единицу всё-таки"
    )
    assert normalize_ru_particles("ну буду что то делать") == "ну буду что-то делать"
    # Already hyphenated forms stay stable.
    assert normalize_ru_particles("чуть-чуть и что-то") == "чуть-чуть и что-то"
    # Must not rewrite longer words (SOVA: «как только»).
    assert normalize_ru_particles("как только там происходят изменения") == (
        "как только там происходят изменения"
    )
    assert normalize_ru_particles("заряжается как то медленнее") == ("заряжается как-то медленнее")


def test_normalize_ru_particles_declined_forms_from_sova() -> None:
    """Declined какой-/какие-то and -нибудь (SOVA spaced hyphens)."""
    assert normalize_ru_particles("или там каким то ну локальным") == (
        "или там каким-то ну локальным"
    )
    assert normalize_ru_particles("а что есть какие то предложения") == (
        "а что есть какие-то предложения"
    )
    assert normalize_ru_particles("какой то ребёнок") == "какой-то ребёнок"
    assert normalize_ru_particles("я с какими то ребятулями") == ("я с какими-то ребятулями")
    assert normalize_ru_particles("какой нибудь болезни") == "какой-нибудь болезни"
    # Stable when already hyphenated.
    assert normalize_ru_particles("какие-то сомнения") == "какие-то сомнения"
    assert normalize_ru_particles("да если кому нибудь интересен") == (
        "да если кому-нибудь интересен"
    )
    assert normalize_ru_particles("почему то никто не советовал") == (
        "почему-то никто не советовал"
    )
    assert normalize_ru_particles("что нибудь ещё") == "что-нибудь ещё"
    # Do not glue discourse «то» («на то чтобы», «то есть»).
    assert normalize_ru_particles("время на то чтобы подумать") == ("время на то чтобы подумать")


def test_polish_particles_improve_sova_like_wer() -> None:
    ref = "теперь ты знаешь чуть-чуть больше"
    raw = "теперь ты знаешь чуть чуть больше"
    assert wer(ref, raw) > 0
    assert wer(ref, polish_asr_text(raw)) == 0.0
    ref2 = "а что есть какие-то предложения у тебя"
    raw2 = "а что есть какие то предложения у тебя"
    assert wer(ref2, raw2) > 0
    assert wer(ref2, polish_asr_text(raw2)) == 0.0


def test_normalize_ru_numbers_keeps_non_numeric_text() -> None:
    s = "Открываем повестку: статус поставки модуля протоколов."
    assert normalize_ru_numbers(s) == s


def test_glossary_maps_common_asr_variants() -> None:
    text = "интеграции с Salute Jazz и Jazz Scribe, Jigga A.M., faster whisper, web rtc"
    out = apply_term_glossary(text, DEFAULT_TERM_GLOSSARY)
    low = out.casefold()
    assert "salute jazz" not in low
    assert "салют" in low
    assert "jazz-scribe" in low or "jazz scribe" not in low
    assert "gigaam" in low
    assert "faster-whisper" in low
    assert "webrtc" in low


def test_glossary_maps_gigaam_phonetic_meeting_dumps() -> None:
    """Golden meeting_ru GigaAM hyps: phonetic product terms → canons.

    Measured 2026-12-07: meeting WER 0.204→0.019; SOVA sealed ΔWER=0.
    Everyday RU like «профиль баланса» / bare «баланса» must stay intact.
    """
    raw = (
        "решение принять профиль баланса для фасты уиспер на сипию; "
        "отчет даблюарт; термины салютжас джаз скрип джигаэм уиспер"
    )
    out = polish_asr_text(raw)
    low = out.casefold()
    assert "faster-whisper" in low
    assert "cpu" in low
    assert "wer" in low
    assert "салютджаз" in low.replace(" ", "")
    assert "jazz-scribe" in low
    assert "gigaam" in low
    assert "whisper" in low
    # Finance/common RU must not become English ASR profile jargon.
    assert "профиль баланса" in out
    assert "balanced" not in low
    assert apply_term_glossary("рост баланса счёта", DEFAULT_TERM_GLOSSARY) == (
        "рост баланса счёта"
    )


def test_glossary_maps_high_precision_it_phonetic_dumps() -> None:
    """IT letter-spell / phonetic dumps → canons without flipping opt-in packs.

    Measured 2026-12-07 night: jargon asr-like term-acc ~9%→~29%; SOVA sealed Δ=0.
    Everyday loans like «спринт» / «бэклог» stay unmapped (packs opt-in).
    Bare brand tokens like «джира» / «онколл» stay opt-in (FP guard).
    """
    raw = (
        "поднять кубернетес; эс эл эй и эй пи ай; пайплайн си ай си ди; "
        "эм ви пи; кликхаус и прометеус с графана; фаст апи; вебсокет; "
        "пулл реквест; арго сиди; фиче флаг"
    )
    out = polish_asr_text(raw)
    low = out.casefold()
    assert "kubernetes" in low
    assert "sla" in low
    assert "api" in low
    assert "ci/cd" in low
    assert "mvp" in low
    assert "clickhouse" in low
    assert "prometheus" in low
    assert "grafana" in low
    assert "fastapi" in low
    assert "websocket" in low
    assert "pull request" in low
    assert "argo cd" in low
    assert "feature flag" in low
    # Everyday meeting loans + bare brand tokens remain for opt-in packs.
    assert apply_term_glossary("закрываем спринт и бэклог", DEFAULT_TERM_GLOSSARY) == (
        "закрываем спринт и бэклог"
    )
    assert apply_term_glossary("открой джиру и онколл", DEFAULT_TERM_GLOSSARY) == (
        "открой джиру и онколл"
    )


def test_default_glossary_no_fp_on_ordinary_russian() -> None:
    """DEFAULT after #157 must not rewrite everyday RU (packs stay opt-in).

    Glossary-only polish on neutral-ru + synthetic traps. Allow intentional
    product canons already in DEFAULT (СалютДжаз).
    """
    from pathlib import Path

    traps = [
        "джира была большая и серая",
        "онколл друзей на даче",
        "он колл менял вечером у костра",
        "спринт закрываем в пятницу",
        "бэклог на следующий квартал",
        "рост баланса счёта клиента",
        "профиль баланса в приложении банка",
        "графа на листе была пустая",
        "она сказала угу и ок",
    ]
    for raw in traps:
        assert apply_term_glossary(raw, DEFAULT_TERM_GLOSSARY) == raw, raw

    neutral = Path("config/glossaries/eval/neutral-ru.txt")
    allowed_product = ("салют джаз", "салютджаз", "салютжас")
    for line in neutral.read_text(encoding="utf-8").splitlines():
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        # Glossary only — numbers/particles may still rewrite neutrals.
        got = polish_asr_text(
            text, options=PolishOptions(numbers=False, glossary=True)
        )
        if got == text:
            continue
        low = text.casefold()
        if any(p in low for p in allowed_product):
            continue
        raise AssertionError(f"DEFAULT FP on neutral: {text!r} -> {got!r}")


def test_glossary_preserves_term_case_and_edge_punctuation() -> None:
    """Canon casing comes from glossary; surrounding punct/spacing stay put."""
    assert polish_asr_text("поднять Кубернетес в проде.") == (
        "поднять Kubernetes в проде."
    )
    assert polish_asr_text("эй пи ай, контракт!") == "API, контракт!"
    assert polish_asr_text("Эс эл эй на квартал.") == "SLA на квартал."
    assert polish_asr_text("фаст апи сервис…") == "FastAPI сервис…"


def test_glossary_is_configurable_override() -> None:
    custom = {"foo bar": "FooBar"}
    assert apply_term_glossary("say foo bar please", custom) == "say FooBar please"


def test_polish_combines_numbers_and_glossary() -> None:
    raw = "Salute Jazz, срок пятнадцатое декабря, faster whisper"
    polished = polish_asr_text(raw, options=PolishOptions(numbers=True, glossary=True))
    low = polished.casefold()
    assert "15" in polished
    assert "salute jazz" not in low
    assert "faster-whisper" in low


def test_polish_can_disable_levers() -> None:
    raw = "Salute Jazz, пятнадцатое декабря"
    only_gloss = polish_asr_text(raw, options=PolishOptions(numbers=False, glossary=True))
    assert "пятнадцатое" in only_gloss.casefold()
    only_num = polish_asr_text(raw, options=PolishOptions(numbers=True, glossary=False))
    assert "salute jazz" in only_num.casefold()
    assert "15" in only_num


def test_wer_improves_when_scorer_canonicalizes_numbers() -> None:
    ref = "срок — пятнадцатое декабря"
    hyp_digits = "срок 15 декабря"
    # After shared number canonicalize in normalize_text, WER should be ~0.
    assert wer(ref, hyp_digits) == 0.0


def test_wer_improves_for_salute_jazz_variant() -> None:
    ref = "интеграции с Салют Джаз"
    hyp = polish_asr_text("интеграции с Salute Jazz")
    assert wer(ref, hyp) == 0.0


def test_normalize_text_collapses_salute_jazz_spacing() -> None:
    a = normalize_text("Салют Джаз")
    b = normalize_text("СалютДжаз")
    assert a == b


def test_glossary_does_not_rewrite_inside_compounds() -> None:
    """Single-token keys must not mutate hyphenated compounds."""
    custom = {
        "whisper": "Whisper",
        "faster whisper": "faster-whisper",
        "фаспорта": "faster-whisper",
        "call": "созвон",
    }
    assert apply_term_glossary("фаспорта", custom) == "faster-whisper"
    assert "faster-whisper" == apply_term_glossary("faster-whisper", custom)
    assert apply_term_glossary("On-call duty", custom) == "On-call duty"
