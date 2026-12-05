"""One-lever hillclimb for eval loop (PR E). Offline-safe; no cloud deps.

Default path uses synthetic noisy hypotheses + postprocess levers so CI can
measure improvement without a Whisper model. Real ASR profile lever is
recorded for local deep runs when ``use_real_asr`` is wired later.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jazz_scribe.selftest.corpus import load_corpora_up_to_tier
from jazz_scribe.selftest.offline import (
    perfect_hypotheses_from_corpus,
    refs_from_corpus,
    speaker_map_from_corpus,
)
from jazz_scribe.selftest.report import scrub_secrets
from jazz_scribe.selftest.scorer import HypothesisUtterance, score_transcript

# Local glossary: hyp noise → preferred form (no PII).
DEFAULT_GLOSSARY: dict[str, str] = {
    "салют джаз": "салютджаз",
    "salute jazz": "салютджаз",
    "faster whisper": "faster-whisper",
    "web rtc": "webrtc",
}


@dataclass(frozen=True)
class Lever:
    name: str
    values: tuple[Any, ...]
    touches_customer_default: bool = False
    description: str = ""


# One lever at a time (design §5).
HILLCLIMB_LEVERS: tuple[Lever, ...] = (
    Lever(
        name="glossary_hotwords",
        values=(False, True),
        touches_customer_default=True,
        description="Apply local IT/Jazz glossary replacements on hypothesis text",
    ),
    Lever(
        name="yo_to_ye",
        values=(True, False),
        touches_customer_default=True,
        description="Scorer normalize ё→е (True=current default)",
    ),
)


@dataclass
class LeverTrial:
    lever: str
    value: Any
    golden_wer: float
    noisy_wer: float
    golden_ok: bool
    notes: str = ""


@dataclass
class HillclimbResult:
    started_at: str
    ended_at: str
    max_tier: int
    lever: str
    baseline_value: Any
    winner_value: Any
    baseline_noisy_wer: float
    winner_noisy_wer: float
    improvement: float
    significant: bool
    golden_ok: bool
    touches_customer_default: bool
    trials: list[LeverTrial] = field(default_factory=list)
    pr_body_md: str = ""
    reject_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return scrub_secrets(asdict(self))


def _utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def apply_glossary(text: str, glossary: dict[str, str] | None = None) -> str:
    """Replace glossary keys in text (case-insensitive, longest keys first)."""
    g = glossary or DEFAULT_GLOSSARY
    out = text
    for src, dst in sorted(g.items(), key=lambda kv: -len(kv[0])):
        # Simple case-sensitive + casefold pass.
        if src in out:
            out = out.replace(src, dst)
        # Casefold scan for mixed case (e.g. "Web RTC" / "web rtc").
        lower = out.casefold()
        needle = src.casefold()
        start = 0
        pieces: list[str] = []
        while True:
            idx = lower.find(needle, start)
            if idx < 0:
                pieces.append(out[start:])
                break
            pieces.append(out[start:idx])
            pieces.append(dst)
            start = idx + len(src)
        out = "".join(pieces)
    return out


def make_noisy_hypotheses(
    perfect: list[HypothesisUtterance],
) -> list[HypothesisUtterance]:
    """Inject known-fixable noise (offline hillclimb without ASR)."""
    noisy: list[HypothesisUtterance] = []
    for h in perfect:
        t = h.text
        t = t.replace("СалютДжаз", "Салют Джаз")
        t = t.replace("Салют Джаз", "Салют Джаз")  # keep spaced form as noise
        t = t.replace("faster-whisper", "faster whisper")
        t = t.replace("WebRTC", "web rtc")
        noisy.append(
            HypothesisUtterance(
                text=t,
                participant_id=h.participant_id,
                participant_name=h.participant_name,
            )
        )
    return noisy


def postprocess_hyps(
    hyps: list[HypothesisUtterance],
    *,
    glossary_hotwords: bool,
) -> list[HypothesisUtterance]:
    out: list[HypothesisUtterance] = []
    for h in hyps:
        text = h.text
        if glossary_hotwords:
            text = apply_glossary(text)
        out.append(
            HypothesisUtterance(
                text=text,
                participant_id=h.participant_id,
                participant_name=h.participant_name,
            )
        )
    return out


def score_corpora(
    *,
    max_tier: int,
    fixtures_dir: Path | None,
    hyps_for_corpus: Callable[[Any], list[HypothesisUtterance]],
    yo_to_ye: bool = True,
    glossary_hotwords: bool = False,
    golden_only: bool = False,
) -> float:
    corpora = load_corpora_up_to_tier(max_tier, fixtures_dir=fixtures_dir)
    if golden_only:
        corpora = [c for c in corpora if c.golden]
    if not corpora:
        return 0.0
    wers: list[float] = []
    for corpus in corpora:
        refs = refs_from_corpus(corpus)
        hyps = hyps_for_corpus(corpus)
        hyps = postprocess_hyps(hyps, glossary_hotwords=glossary_hotwords)
        scored = score_transcript(
            refs,
            hyps,
            speaker_map=speaker_map_from_corpus(corpus),
            yo_to_ye=yo_to_ye,
        )
        wers.append(scored.wer)
    return sum(wers) / len(wers)


def run_hillclimb(
    *,
    lever_name: str | None = None,
    max_tier: int = 1,
    fixtures_dir: Path | None = None,
    min_improvement: float = 0.01,
    out_dir: Path | None = None,
) -> HillclimbResult:
    """
    Try one lever's values; pick lowest noisy WER without golden regression.

    Does **not** auto-merge or change customer defaults — writes PR body draft.
    """
    started = _utc_now()
    lever = next((L for L in HILLCLIMB_LEVERS if L.name == lever_name), None)
    if lever is None:
        lever = HILLCLIMB_LEVERS[0]

    baseline_value = lever.values[0]
    trials: list[LeverTrial] = []

    def perfect_for(corpus: Any) -> list[HypothesisUtterance]:
        return perfect_hypotheses_from_corpus(corpus)

    def noisy_for(corpus: Any) -> list[HypothesisUtterance]:
        return make_noisy_hypotheses(perfect_hypotheses_from_corpus(corpus))

    for value in lever.values:
        kw: dict[str, Any] = {"glossary_hotwords": False, "yo_to_ye": True}
        if lever.name == "glossary_hotwords":
            kw["glossary_hotwords"] = bool(value)
        elif lever.name == "yo_to_ye":
            kw["yo_to_ye"] = bool(value)

        golden_wer = score_corpora(
            max_tier=max_tier,
            fixtures_dir=fixtures_dir,
            hyps_for_corpus=perfect_for,
            golden_only=True,
            **kw,
        )
        noisy_wer = score_corpora(
            max_tier=max_tier,
            fixtures_dir=fixtures_dir,
            hyps_for_corpus=noisy_for,
            golden_only=False,
            **kw,
        )
        trials.append(
            LeverTrial(
                lever=lever.name,
                value=value,
                golden_wer=round(golden_wer, 6),
                noisy_wer=round(noisy_wer, 6),
                golden_ok=golden_wer <= 1e-9,
            )
        )

    base_trial = next(t for t in trials if t.value == baseline_value)
    # Winner among golden_ok with lowest noisy_wer
    eligible = [t for t in trials if t.golden_ok]
    if not eligible:
        ended = _utc_now()
        result = HillclimbResult(
            started_at=started,
            ended_at=ended,
            max_tier=max_tier,
            lever=lever.name,
            baseline_value=baseline_value,
            winner_value=baseline_value,
            baseline_noisy_wer=base_trial.noisy_wer,
            winner_noisy_wer=base_trial.noisy_wer,
            improvement=0.0,
            significant=False,
            golden_ok=False,
            touches_customer_default=lever.touches_customer_default,
            trials=trials,
            reject_reason="all lever values regress golden",
        )
        result.pr_body_md = _pr_body(result, lever)
        _write_out(result, out_dir)
        return result

    winner = min(eligible, key=lambda t: (t.noisy_wer, str(t.value)))
    improvement = base_trial.noisy_wer - winner.noisy_wer
    significant = improvement >= min_improvement and winner.value != baseline_value
    ended = _utc_now()
    result = HillclimbResult(
        started_at=started,
        ended_at=ended,
        max_tier=max_tier,
        lever=lever.name,
        baseline_value=baseline_value,
        winner_value=winner.value,
        baseline_noisy_wer=base_trial.noisy_wer,
        winner_noisy_wer=winner.noisy_wer,
        improvement=round(improvement, 6),
        significant=significant,
        golden_ok=True,
        touches_customer_default=lever.touches_customer_default,
        trials=trials,
        reject_reason=None if significant else "improvement below threshold or same as baseline",
    )
    result.pr_body_md = _pr_body(result, lever)
    _write_out(result, out_dir)
    return result


def _pr_body(result: HillclimbResult, lever: Lever) -> str:
    rows = [
        "| Lever value | Golden WER | Noisy WER | Golden OK |",
        "|-------------|------------|-----------|-----------|",
    ]
    for t in result.trials:
        rows.append(
            f"| `{t.value}` | {t.golden_wer} | {t.noisy_wer} | {t.golden_ok} |"
        )
    flag = (
        "**Меняет дефолт заказчика** — нужен явный апрув."
        if lever.touches_customer_default
        else "Не меняет продуктовый дефолт."
    )
    decision = (
        f"Предлагаемый победитель: `{result.winner_value}` "
        f"(noisy WER {result.baseline_noisy_wer} → {result.winner_noisy_wer}, "
        f"Δ={result.improvement})."
        if result.significant
        else f"Победитель не принят: {result.reject_reason}."
    )
    return "\n".join(
        [
            f"## Hillclimb: `{lever.name}`",
            "",
            lever.description,
            "",
            flag,
            "",
            decision,
            "",
            *rows,
            "",
            "Мерж только при: значимом улучшении, без регрессии golden, зелёном CI.",
            "Облачные зависимости не добавлялись.",
            "",
        ]
    )


def _write_out(result: HillclimbResult, out_dir: Path | None) -> None:
    if out_dir is None:
        return
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "hillclimb.json").write_text(
        json.dumps(result.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (out_dir / "hillclimb-pr.md").write_text(result.pr_body_md, encoding="utf-8")
