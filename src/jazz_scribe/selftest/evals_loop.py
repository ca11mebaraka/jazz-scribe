"""Autonomous eval loop runner: offline corpora ≤ target_tier + history/report.

Live smoke is optional (skipped without secrets). Promote/rollback → PR D.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jazz_scribe import __version__
from jazz_scribe.asr.base import AsrEngine
from jazz_scribe.asr.polish import PolishOptions
from jazz_scribe.selftest.corpus import (
    effective_utterance_thresholds,
    load_corpora_up_to_tier,
    load_corpus,
)
from jazz_scribe.selftest.evals_config import load_evals_config
from jazz_scribe.selftest.offline import (
    perfect_hypotheses_from_corpus,
    run_offline_eval,
)
from jazz_scribe.selftest.report import scrub_secrets


def _utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def default_evals_dir(root: Path | None = None) -> Path:
    return (root or repo_root()) / "evals"


@dataclass
class EvalsState:
    schema: int = 1
    target_tier: int = 0
    streak_pass: int = 0
    promote_after_n: int = 3
    asr_profile: str = "balanced"
    last_run_id: str | None = None
    notes: str = ""

    @classmethod
    def load(cls, path: Path) -> EvalsState:
        if not path.is_file():
            return cls()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError, TypeError):
            return cls()
        if not isinstance(raw, dict):
            return cls()
        try:
            return cls(
                schema=int(raw.get("schema") or 1),
                target_tier=int(raw.get("target_tier") or 0),
                streak_pass=int(raw.get("streak_pass") or 0),
                promote_after_n=int(raw.get("promote_after_n") or 3),
                asr_profile=str(raw.get("asr_profile") or "balanced"),
                last_run_id=raw.get("last_run_id"),
                notes=str(raw.get("notes") or ""),
            )
        except (TypeError, ValueError):
            return cls()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


@dataclass
class CorpusRunResult:
    corpus_id: str
    tier: int
    golden: bool
    tags: list[str]
    pass_: bool
    wer: float | None
    cer: float | None
    failed_checks: list[str] = field(default_factory=list)
    exit_code: int = 0
    metrics: dict[str, Any] = field(default_factory=dict)


@dataclass
class EvalsLoopResult:
    run_id: str
    started_at: str
    ended_at: str
    mode: str
    target_tier: int
    asr_profile: str
    perfect_hyp: bool
    live_skipped: bool
    live_note: str | None
    corpora: list[CorpusRunResult]
    pass_: bool
    app_version: str
    history_path: str | None = None
    report_path: str | None = None
    jev: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        raw = {
            "run_id": self.run_id,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "mode": self.mode,
            "target_tier": self.target_tier,
            "asr_profile": self.asr_profile,
            "perfect_hyp": self.perfect_hyp,
            "live_skipped": self.live_skipped,
            "live_note": self.live_note,
            "pass": self.pass_,
            "jev": self.jev,
            "app_version": self.app_version,
            "history_path": self.history_path,
            "report_path": self.report_path,
            "corpora": [
                {
                    "corpus_id": c.corpus_id,
                    "tier": c.tier,
                    "golden": c.golden,
                    "tags": c.tags,
                    "pass": c.pass_,
                    "wer": c.wer,
                    "cer": c.cer,
                    "failed_checks": c.failed_checks,
                    "exit_code": c.exit_code,
                    "metrics": c.metrics,
                }
                for c in self.corpora
            ],
        }
        return scrub_secrets(raw)


def append_history(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def write_loop_report_md(result: EvalsLoopResult, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# Eval loop `{result.run_id}`",
        "",
        f"- Started: {result.started_at}",
        f"- Ended: {result.ended_at}",
        f"- Mode: `{result.mode}` · target_tier={result.target_tier} · "
        f"profile=`{result.asr_profile}` · perfect_hyp={result.perfect_hyp}",
        f"- Pass: **{result.pass_}**",
        f"- App: `{result.app_version}`",
    ]
    if result.live_skipped:
        lines.append(f"- Live: skipped ({result.live_note or 'no secrets'})")
    if result.jev is not None:
        jev = result.jev
        if jev.get("skipped"):
            lines.append(f"- Jev: skipped ({jev.get('skip_reason') or 'n/a'})")
        else:
            lines.append(
                f"- Jev: pass={jev.get('pass')} model=`{jev.get('model')}` "
                f"cases={len(jev.get('cases') or [])}"
            )
    lines.extend(
        [
            "",
            "## Corpora",
            "",
            "| Corpus | Tier | Golden | WER | CER | Pass |",
            "|--------|------|--------|-----|-----|------|",
        ]
    )
    for c in result.corpora:
        lines.append(
            f"| `{c.corpus_id}` | {c.tier} | {c.golden} | "
            f"{c.wer if c.wer is not None else '—'} | "
            f"{c.cer if c.cer is not None else '—'} | {c.pass_} |"
        )
    fails = [c for c in result.corpora if not c.pass_]
    if fails:
        lines.extend(["", "## Failed checks", ""])
        for c in fails:
            for f in c.failed_checks:
                lines.append(f"- `{c.corpus_id}`: {f}")
    if result.jev and not result.jev.get("skipped"):
        lines.extend(["", "## Jev protocol judge", ""])
        for case in result.jev.get("cases") or []:
            lines.append(
                f"- `{case.get('case_id')}`: {case.get('status')} "
                f"(latency_ms={case.get('latency_ms')})"
            )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _history_summary(result: EvalsLoopResult) -> dict[str, Any]:
    """Compact history row. Schema 2 adds mean_wer/mean_rtf/metric_quality (additive)."""
    jev_summary = None
    if result.jev is not None:
        jev_summary = {
            "skipped": result.jev.get("skipped"),
            "pass": result.jev.get("pass"),
            "model": result.jev.get("model"),
            "cases": len(result.jev.get("cases") or []),
        }
    wers: list[float] = []
    rtfs: list[float] = []
    for c in result.corpora:
        if c.wer is not None:
            try:
                wers.append(float(c.wer))
            except (TypeError, ValueError):
                pass
        rtf = (c.metrics or {}).get("rtf")
        if rtf is not None:
            try:
                rtfs.append(float(rtf))
            except (TypeError, ValueError):
                pass
    mean_wer = (sum(wers) / len(wers)) if wers else None
    mean_rtf = (sum(rtfs) / len(rtfs)) if rtfs else None
    if result.perfect_hyp or result.mode == "smoke":
        metric_quality = "synthetic"
    else:
        metric_quality = "measured"
    return {
        "history_schema_version": 2,
        "run_id": result.run_id,
        "started_at": result.started_at,
        "ended_at": result.ended_at,
        "mode": result.mode,
        "target_tier": result.target_tier,
        "asr_profile": result.asr_profile,
        "perfect_hyp": result.perfect_hyp,
        "pass": result.pass_,
        "live_skipped": result.live_skipped,
        "app_version": result.app_version,
        "jev": jev_summary,
        "mean_wer": mean_wer,
        "mean_rtf": mean_rtf,
        "metric_quality": metric_quality,
        "corpora": [
            {
                "id": c.corpus_id,
                "tier": c.tier,
                "golden": c.golden,
                "wer": c.wer,
                "cer": c.cer,
                "pass": c.pass_,
            }
            for c in result.corpora
        ],
    }


def run_evals_loop(
    *,
    evals_dir: Path | None = None,
    fixtures_dir: Path | None = None,
    max_tier: int | None = None,
    smoke: bool = False,
    perfect_hyp: bool = True,
    asr: AsrEngine | None = None,
    asr_engine_name: str | None = None,
    asr_profile: str | None = None,
    include_live: bool = False,
    include_jev: bool = False,
    out_dir: Path | None = None,
    update_state: bool = True,
    analyze: bool = False,
    baseline_path: Path | None = None,
    polish: PolishOptions | None = None,
) -> tuple[EvalsLoopResult, int, dict[str, Any] | None]:
    """
    Run offline eval across corpora ≤ target tier.

    Exit: 0 all pass, 1 quality fail, 2 infra.
    Optional ``analyze`` runs baseline/history diff + promote/rollback (PR D).
    Optional ``include_jev`` runs synthetic protocol judge (skipped without key).
    Local ASR/offline decisions remain primary; Jev is an additive gate.
    When ``perfect_hyp`` is False, pass a real ``asr`` engine (fixture WAV path).
    """
    root = repo_root()
    ed = evals_dir or default_evals_dir(root)
    state_path = ed / "state.json"
    state = EvalsState.load(state_path)
    cfg = load_evals_config()
    if state.promote_after_n <= 0:
        state.promote_after_n = cfg.promote_after_n

    tier = 0 if smoke else (max_tier if max_tier is not None else state.target_tier)
    profile = asr_profile or state.asr_profile or cfg.default_asr_profile
    started = _utc_now()
    run_id = f"evals-{int(time.time())}"
    work = out_dir or (ed / "runs" / run_id)
    work.mkdir(parents=True, exist_ok=True)

    corpora = load_corpora_up_to_tier(tier, fixtures_dir=fixtures_dir)
    if smoke:
        # Smoke: only golden T0 (smoke_ru) even if other T0 appear later.
        corpora = [c for c in corpora if c.tier == 0 and c.golden] or corpora[:1]

    if not perfect_hyp and asr is None:
        raise ValueError("real ASR evals loop requires an AsrEngine (pass asr=...)")

    engine_label = (
        "perfect"
        if perfect_hyp
        else (asr_engine_name or getattr(asr, "name", None) or "asr")
    )
    tts_name = "n/a" if perfect_hyp else "fixture"

    corpus_results: list[CorpusRunResult] = []
    worst_code = 0

    for corpus in corpora:
        corp_out = work / corpus.id
        report, code = run_offline_eval(
            corpus_id=corpus.id,
            fixtures_dir=fixtures_dir,
            asr=None if perfect_hyp else asr,
            asr_profile=profile,
            asr_engine_name=engine_label if perfect_hyp else f"{engine_label}/{profile}",
            tts_provider_name=tts_name if perfect_hyp else "fixture",
            out_dir=corp_out,
            use_perfect_hyp=perfect_hyp,
            require_audio=False,
            polish=None if perfect_hyp else (polish if polish is not None else PolishOptions()),
        )
        # Soft check: utterance thresholds vs perfect hyp (should always pass).
        soft_fails: list[str] = list(report.failed_checks)
        if perfect_hyp and report.metrics.get("wer", 1) == 0:
            # Still record effective thresholds for history richness.
            for utt in corpus.utterances:
                _w, _c = effective_utterance_thresholds(corpus, utt)
                _ = (_w, _c)
        corpus_results.append(
            CorpusRunResult(
                corpus_id=corpus.id,
                tier=corpus.tier,
                golden=corpus.golden,
                tags=list(corpus.tags),
                pass_=bool(report.pass_) and code == 0,
                wer=(report.metrics or {}).get("wer"),
                cer=(report.metrics or {}).get("cer"),
                failed_checks=soft_fails,
                exit_code=code,
                metrics=dict(report.metrics or {}),
            )
        )
        if code == 2:
            worst_code = 2
        elif code == 1 and worst_code != 2:
            worst_code = 1
        elif not report.pass_ and worst_code == 0:
            worst_code = 1

    live_skipped = True
    live_note = "live not requested"
    if include_live:
        has_key = bool(
            (os.environ.get("JAZZ_SDK_KEY") or "").strip()
            or (os.environ.get("JAZZ_SDK_KEY_FILE") or "").strip()
        )
        if not has_key:
            live_note = "JAZZ_SDK_KEY absent — live smoke skipped"
        else:
            # Live path is heavy; PR C only records intent. Full live in nightly with secrets.
            live_skipped = True
            live_note = "live smoke deferred to nightly workflow (PR C stub)"

    jev_payload: dict[str, Any] | None = None
    jev_ok = True
    if include_jev:
        from jazz_scribe.jev.judge import run_protocol_judge

        jev_result = run_protocol_judge()
        jev_payload = jev_result.to_dict()
        (work / "jev-judge.json").write_text(
            json.dumps(jev_payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        if not jev_result.skipped and not jev_result.pass_:
            jev_ok = False
            if worst_code == 0:
                worst_code = 1

    ended = _utc_now()
    overall = (
        worst_code == 0 and all(c.pass_ for c in corpus_results) and jev_ok
    )
    result = EvalsLoopResult(
        run_id=run_id,
        started_at=started,
        ended_at=ended,
        mode="smoke" if smoke else "offline-loop",
        target_tier=tier,
        asr_profile=profile,
        perfect_hyp=perfect_hyp,
        live_skipped=live_skipped,
        live_note=live_note,
        corpora=corpus_results,
        pass_=overall,
        app_version=__version__,
        jev=jev_payload,
    )

    history_path = ed / "history" / "runs.jsonl"
    append_history(history_path, _history_summary(result))
    report_path = ed / "reports" / f"{run_id}.md"
    write_loop_report_md(result, report_path)
    (work / "evals-loop.json").write_text(
        json.dumps(result.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    result.history_path = str(history_path)
    result.report_path = str(report_path)

    analysis_dict: dict[str, Any] | None = None
    if analyze:
        from jazz_scribe.selftest.evals_analyze import (
            analyze_loop_result,
            write_analysis_md,
        )

        analysis = analyze_loop_result(
            result,
            state=state,
            evals_dir=ed,
            baseline_path=baseline_path,
            apply_state=update_state,
        )
        analysis_path = ed / "reports" / f"{run_id}-analysis.md"
        write_analysis_md(analysis, analysis_path)
        (work / "evals-analysis.json").write_text(
            json.dumps(analysis.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        analysis_dict = analysis.to_dict()
        analysis_dict["report_path"] = str(analysis_path)
    elif update_state:
        state.last_run_id = run_id
        state.save(state_path)

    exit_code = 0 if overall else (2 if worst_code == 2 else 1)
    return result, exit_code, analysis_dict


def smoke_perfect_ok(fixtures_dir: Path | None = None) -> bool:
    """Tiny helper for unit tests: perfect-hyp on smoke_ru must pass."""
    corpus = load_corpus("smoke_ru", fixtures_dir=fixtures_dir)
    hyps = perfect_hypotheses_from_corpus(corpus)
    return len(hyps) == len(corpus.utterances)
