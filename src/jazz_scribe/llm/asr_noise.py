"""Synthetic ASR defect injection for protocol resilience curves (no ASR engine)."""

from __future__ import annotations

import random
import re
from dataclasses import asdict, dataclass
from typing import Any

_WORD_RE = re.compile(r"\S+")
_TS_SPEAKER_RE = re.compile(
    r"^(\[[^\]]+\])\s+([^:]+):\s*(.*)$"
)

# Realistic RU/EN confusions + glue/delete candidates.
_SUBSTITUTIONS = {
    "подготовлю": "падгатовлю",
    "сделаю": "зделаю",
    "возьму": "вазьму",
    "changelog": "ченджлог",
    "smoke": "смоук",
    "hotfix": "хотфикс",
    "пятницы": "чятницы",
    "решили": "ришили",
    "вопрос": "вапрос",
    "feature": "фиче",
    "flag": "флаг",
}


@dataclass
class NoiseStats:
    wer_target: float
    wer_realized: float
    substitutions: int
    deletions: int
    glues: int
    speaker_swaps: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _split_line(line: str) -> tuple[str, str, str]:
    m = _TS_SPEAKER_RE.match(line.strip())
    if not m:
        return "", "", line.strip()
    return m.group(1), m.group(2).strip(), m.group(3)


def _words(text: str) -> list[str]:
    return _WORD_RE.findall(text)


def inject_asr_noise(
    lines: list[str],
    *,
    wer: float,
    seed: int = 0,
    allow_speaker_swap: bool = True,
) -> tuple[list[str], NoiseStats]:
    """Inject substitutions / deletions / glues / diarization swaps.

    ``wer`` is a target word-error rate over transcript body words (approx).
    """
    rng = random.Random(seed)
    speakers = []
    for ln in lines:
        _, sp, _ = _split_line(ln)
        if sp:
            speakers.append(sp)
    speakers = sorted(set(speakers)) or ["Speaker"]

    total_words = 0
    errors = 0
    subs = dels = glues = swaps = 0
    out: list[str] = []

    for ln in lines:
        ts, sp, body = _split_line(ln)
        words = _words(body)
        total_words += len(words)
        i = 0
        new_words: list[str] = []
        while i < len(words):
            w = words[i]
            # Decide whether to corrupt this word.
            if wer > 0 and rng.random() < wer:
                kind = rng.choice(["sub", "del", "glue", "sub"])
                if kind == "del" and len(words) > 1:
                    dels += 1
                    errors += 1
                    i += 1
                    continue
                if kind == "glue" and i + 1 < len(words):
                    glued = w + words[i + 1]
                    new_words.append(glued)
                    glues += 1
                    errors += 1
                    i += 2
                    continue
                # substitution
                low = w.lower()
                if low in _SUBSTITUTIONS:
                    repl = _SUBSTITUTIONS[low]
                    if w[:1].isupper():
                        repl = repl[:1].upper() + repl[1:]
                    new_words.append(repl)
                else:
                    # drop a vowel / swap chars
                    if len(w) > 3:
                        cut = rng.randint(1, len(w) - 2)
                        new_words.append(w[:cut] + w[cut + 1 :])
                    else:
                        new_words.append(w[::-1] if len(w) > 1 else w)
                subs += 1
                errors += 1
                i += 1
                continue
            new_words.append(w)
            i += 1

        if allow_speaker_swap and speakers and wer >= 0.2 and rng.random() < wer / 2:
            sp = rng.choice(speakers)
            swaps += 1

        body_out = " ".join(new_words)
        if ts and sp:
            out.append(f"{ts} {sp}: {body_out}")
        elif sp:
            out.append(f"{sp}: {body_out}")
        else:
            out.append(body_out)

    realized = 0.0 if total_words == 0 else errors / total_words
    return out, NoiseStats(
        wer_target=wer,
        wer_realized=realized,
        substitutions=subs,
        deletions=dels,
        glues=glues,
        speaker_swaps=swaps,
    )


def degradation_curve(
    *,
    case_dirs: list[Any],
    wers: list[float] | None = None,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Score extractive F1 under increasing ASR noise for given golden cases."""
    from jazz_scribe.llm import ProtocolBuilder, default_config
    from jazz_scribe.llm.golden_score import (
        load_expected,
        load_participants,
        load_transcript,
        score_protocol,
    )

    wers = wers or [0.0, 0.05, 0.10, 0.20, 0.30]
    builder = ProtocolBuilder(default_config(provider="none"))
    points: list[dict[str, Any]] = []
    for wer in wers:
        f1s: list[float] = []
        decs: list[float] = []
        realized: list[float] = []
        for case_dir in case_dirs:
            lines = load_transcript(case_dir)
            noisy, stats = inject_asr_noise(
                lines, wer=wer, seed=seed + hash(case_dir.name) % 10_000
            )
            realized.append(stats.wer_realized)
            protocol = builder.build(
                transcript_lines=noisy,
                participants=load_participants(case_dir),
            )
            m = score_protocol(
                protocol,
                load_expected(case_dir),
                transcript_lines=noisy,
                case_id=case_dir.name,
            )
            f1s.append(m.action_f1)
            decs.append(m.decision_recall)
        n = max(1, len(f1s))
        points.append(
            {
                "wer_target": wer,
                "wer_realized_mean": sum(realized) / n,
                "action_f1": sum(f1s) / n,
                "decision_recall": sum(decs) / n,
                "case_count": len(f1s),
            }
        )
    return points
