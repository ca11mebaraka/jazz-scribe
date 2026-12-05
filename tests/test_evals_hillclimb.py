"""Hillclimb one-lever offline path (#108 PR E)."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.selftest.corpus import load_corpus
from jazz_scribe.selftest.evals_hillclimb import (
    apply_glossary,
    make_noisy_hypotheses,
    run_hillclimb,
)
from jazz_scribe.selftest.offline import perfect_hypotheses_from_corpus

FIX = Path(__file__).resolve().parent / "fixtures" / "selftest"


def test_apply_glossary_fixes_spaced_terms() -> None:
    assert "салютджаз" in apply_glossary("интеграция с Салют Джаз").casefold()
    assert "webrtc" in apply_glossary("check web rtc path").casefold()


def test_noisy_hyp_differs_from_perfect() -> None:
    corpus = load_corpus("meeting_ru", fixtures_dir=FIX)
    perfect = perfect_hypotheses_from_corpus(corpus)
    noisy = make_noisy_hypotheses(perfect)
    assert any(a.text != b.text for a, b in zip(perfect, noisy, strict=True))


def test_hillclimb_glossary_finds_improvement(tmp_path: Path) -> None:
    out = tmp_path / "hc"
    result = run_hillclimb(
        lever_name="glossary_hotwords",
        max_tier=1,
        fixtures_dir=FIX,
        min_improvement=0.001,
        out_dir=out,
    )
    assert result.golden_ok is True
    assert result.lever == "glossary_hotwords"
    assert (out / "hillclimb.json").is_file()
    assert (out / "hillclimb-pr.md").is_file()
    body = (out / "hillclimb-pr.md").read_text(encoding="utf-8")
    assert "Hillclimb" in body
    # Glossary True should not be worse than False on noisy set.
    by_val = {t.value: t for t in result.trials}
    assert by_val[True].noisy_wer <= by_val[False].noisy_wer
