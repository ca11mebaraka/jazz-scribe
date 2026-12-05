"""Eval loop analysis: baseline/history diff, worst corpora, promote/rollback."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from jazz_scribe.selftest.compare import compare_reports
from jazz_scribe.selftest.evals_loop import CorpusRunResult, EvalsLoopResult, EvalsState
from jazz_scribe.selftest.report import scrub_secrets

# Tag → human hypothesis when that tag dominates failures.
_TAG_HYPOTHESES: dict[str, str] = {
    "numbers": "numbers → initial_prompt / словарь числительных и дат",
    "dates": "dates → словарь месяцев и форматов дат в initial_prompt",
    "names": "names → усилить нормализацию имён / hotwords",
    "abbr": "abbr → glossary / initial_prompt для SDK, WER, PCM, TTS",
    "it": "it → словарь IT-терминов (whisper, CI, zip, WebRTC)",
    "jazz": "jazz → словарь СалютДжаз / jazz-scribe терминов",
    "code_switch": "code_switch → mixed RU/EN prompt; не резать латиницу нормализатором",
    "two_spk": "two_spk → проверить атрибуцию и паузы между спикерами",
    "fast": "fast → уменьшить chunk / поднять beam на плотной речи",
    "long": "long → chunking / VAD пороги на длинных репликах",
    "clean": "clean → неожиданный fail на clean: проверить нормализацию/скорер",
}


@dataclass
class AnalysisResult:
    ok: bool
    regressions: list[str] = field(default_factory=list)
    worst_corpora: list[dict[str, Any]] = field(default_factory=list)
    error_classes: dict[str, int] = field(default_factory=dict)
    hypotheses: list[str] = field(default_factory=list)
    baseline_compare: dict[str, Any] | None = None
    history_compare: dict[str, Any] | None = None
    promote_event: str | None = None
    state_before: dict[str, Any] | None = None
    state_after: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return scrub_secrets(asdict(self))


def load_history_records(path: Path, *, limit: int = 20) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    out: list[dict[str, Any]] = []
    for ln in lines[-limit:]:
        try:
            out.append(json.loads(ln))
        except json.JSONDecodeError:
            continue
    return out


def _corpus_wer(c: CorpusRunResult | dict[str, Any]) -> float:
    if isinstance(c, CorpusRunResult):
        return float(c.wer if c.wer is not None else 1.0)
    return float(c.get("wer") if c.get("wer") is not None else 1.0)


def rank_worst_corpora(
    corpora: list[CorpusRunResult],
    *,
    top_n: int = 5,
) -> list[dict[str, Any]]:
    ranked = sorted(corpora, key=lambda c: (_corpus_wer(c), not c.pass_), reverse=True)
    out: list[dict[str, Any]] = []
    for c in ranked[:top_n]:
        out.append(
            {
                "corpus_id": c.corpus_id,
                "tier": c.tier,
                "wer": c.wer,
                "cer": c.cer,
                "pass": c.pass_,
                "tags": list(c.tags),
                "failed_checks": list(c.failed_checks),
            }
        )
    return out


def classify_error_tags(corpora: list[CorpusRunResult]) -> dict[str, int]:
    """Count tags on failing / high-WER corpora (heuristic error classes)."""
    counts: dict[str, int] = {}
    for c in corpora:
        if c.pass_ and (c.wer or 0) < 0.15:
            continue
        for tag in c.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def hypotheses_from_classes(error_classes: dict[str, int]) -> list[str]:
    hyps: list[str] = []
    for tag, _n in error_classes.items():
        msg = _TAG_HYPOTHESES.get(tag)
        if msg and msg not in hyps:
            hyps.append(msg)
        if len(hyps) >= 5:
            break
    if not hyps:
        hyps.append("нет доминирующих классов — смотреть align по worst corpora")
    return hyps


def compare_with_previous_history(
    current: EvalsLoopResult,
    history: list[dict[str, Any]],
    *,
    wer_regress_tol: float = 0.05,
) -> dict[str, Any]:
    """Diff vs last history record with same mode (excluding current run_id)."""
    prev = None
    for rec in reversed(history):
        if rec.get("run_id") == current.run_id:
            continue
        if rec.get("mode") and rec.get("mode") != current.mode:
            continue
        prev = rec
        break
    if prev is None:
        return {"ok": True, "note": "no prior history", "regressions": []}

    def _mean_wer(rec: dict[str, Any]) -> float:
        corp = list(rec.get("corpora") or [])
        if not corp:
            return 0.0
        vals = [_corpus_wer(c) for c in corp]
        return sum(vals) / len(vals)

    cur_w = sum(_corpus_wer(c) for c in current.corpora) / max(1, len(current.corpora))
    prev_w = _mean_wer(prev)
    delta = cur_w - prev_w
    regressions: list[str] = []
    if delta > wer_regress_tol:
        regressions.append(f"mean_wer +{delta:.4f} vs previous run {prev.get('run_id')}")
    return {
        "ok": not regressions,
        "previous_run_id": prev.get("run_id"),
        "mean_wer_delta": round(delta, 6),
        "regressions": regressions,
    }


def golden_failed(result: EvalsLoopResult) -> bool:
    return any(c.golden and not c.pass_ for c in result.corpora)


def target_tier_passed(result: EvalsLoopResult, target_tier: int) -> bool:
    at_tier = [c for c in result.corpora if c.tier == target_tier]
    if not at_tier:
        # No corpus at exact tier — treat as pass only if overall pass and tier==0 smoke.
        return bool(result.pass_)
    return all(c.pass_ for c in at_tier)


def apply_promote_rollback(
    state: EvalsState,
    result: EvalsLoopResult,
    *,
    analysis_ok: bool,
    max_tier: int = 4,
) -> tuple[EvalsState, str | None]:
    """
    Update streak / target_tier.

    Promote: target tier corpora pass N times in a row and no golden fail.
    Rollback: golden fail or analysis regressions.
    """
    before = state.target_tier
    event: str | None = None

    if golden_failed(result) or not analysis_ok:
        if state.target_tier > 0:
            state.target_tier = max(0, state.target_tier - 1)
            event = f"rollback tier {before}→{state.target_tier}"
        else:
            event = "rollback streak reset (tier already 0)"
        state.streak_pass = 0
        return state, event

    if target_tier_passed(result, state.target_tier) and result.pass_:
        state.streak_pass += 1
        if state.streak_pass >= max(1, state.promote_after_n):
            if state.target_tier < max_tier:
                state.target_tier += 1
                event = f"promote tier {before}→{state.target_tier}"
                state.streak_pass = 0
            else:
                event = f"promote capped at tier {max_tier}; streak reset"
                state.streak_pass = 0
        else:
            event = f"streak_pass={state.streak_pass}/{state.promote_after_n}"
    else:
        state.streak_pass = 0
        event = "streak reset (target tier not fully green)"
    return state, event


def analyze_loop_result(
    result: EvalsLoopResult,
    *,
    state: EvalsState,
    evals_dir: Path,
    baseline_path: Path | None = None,
    wer_regress_tol: float = 0.05,
    apply_state: bool = True,
) -> AnalysisResult:
    state_before = state.to_dict()
    worst = rank_worst_corpora(result.corpora)
    classes = classify_error_tags(result.corpora)
    hyps = hypotheses_from_classes(classes)

    baseline_compare = None
    regressions: list[str] = []
    if baseline_path and baseline_path.is_file():
        # Baseline is a selftest-report.json for a single corpus; compare first matching.
        base = json.loads(baseline_path.read_text(encoding="utf-8"))
        match = next(
            (c for c in result.corpora if c.corpus_id == base.get("corpus")),
            result.corpora[0] if result.corpora else None,
        )
        if match is not None:
            current = {
                "metrics": {
                    "wer": match.wer or 0,
                    "cer": match.cer or 0,
                    "attribution_accuracy": (match.metrics or {}).get("attribution_accuracy", 1.0),
                },
                "corpus": match.corpus_id,
                "asr_profile": result.asr_profile,
            }
            baseline_compare = compare_reports(current, base, wer_regress_tol=wer_regress_tol)
            regressions.extend(list(baseline_compare.get("regressions") or []))

    history = load_history_records(evals_dir / "history" / "runs.jsonl")
    history_compare = compare_with_previous_history(
        result, history, wer_regress_tol=wer_regress_tol
    )
    regressions.extend(list(history_compare.get("regressions") or []))

    analysis_ok = not regressions and not golden_failed(result)
    promote_event = None
    state_after = state_before
    if apply_state:
        new_state, promote_event = apply_promote_rollback(state, result, analysis_ok=analysis_ok)
        state_path = evals_dir / "state.json"
        new_state.last_run_id = result.run_id
        new_state.save(state_path)
        state_after = new_state.to_dict()

    return AnalysisResult(
        ok=analysis_ok and result.pass_,
        regressions=regressions,
        worst_corpora=worst,
        error_classes=classes,
        hypotheses=hyps,
        baseline_compare=baseline_compare,
        history_compare=history_compare,
        promote_event=promote_event,
        state_before=state_before,
        state_after=state_after,
    )


def write_analysis_md(analysis: AnalysisResult, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Eval analysis",
        "",
        f"- Ok: **{analysis.ok}**",
        f"- Promote/rollback: {analysis.promote_event or '—'}",
        "",
        "## Regressions",
        "",
    ]
    if analysis.regressions:
        lines.extend(f"- {r}" for r in analysis.regressions)
    else:
        lines.append("- none")
    lines.extend(["", "## Worst corpora", ""])
    for w in analysis.worst_corpora:
        lines.append(
            f"- `{w['corpus_id']}` tier={w['tier']} wer={w['wer']} pass={w['pass']} "
            f"tags={','.join(w.get('tags') or [])}"
        )
    lines.extend(["", "## Error classes (tags)", ""])
    if analysis.error_classes:
        for tag, n in analysis.error_classes.items():
            lines.append(f"- `{tag}`: {n}")
    else:
        lines.append("- none")
    lines.extend(["", "## Hypotheses", ""])
    lines.extend(f"- {h}" for h in analysis.hypotheses)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
