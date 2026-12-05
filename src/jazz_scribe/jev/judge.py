"""Protocol judge: synthetic golden cases → Jev decisions → pass/fail/uncertain."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from jazz_scribe.jev.client import JevClient, JevClientError
from jazz_scribe.jev.config import JevConfig, load_jev_config
from jazz_scribe.jev.score import CaseScore, score_case
from jazz_scribe.selftest.report import scrub_secrets


@dataclass
class JevCaseResult:
    case_id: str
    status: str
    model: str | None = None
    latency_ms: int | None = None
    usage: dict[str, Any] = field(default_factory=dict)
    score: CaseScore | None = None
    detail: str = ""
    answers: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        raw = asdict(self)
        if self.score is not None:
            raw["score"] = asdict(self.score)
        return scrub_secrets(raw)


@dataclass
class JevLatencyStats:
    """Measured channel latency — not a flake gate; compare against tolerance."""

    n: int = 0
    p50_ms: float | None = None
    p95_ms: float | None = None
    max_ms: float | None = None
    mean_ms: float | None = None
    within_tolerance: bool | None = None
    tolerance_p95_ms: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def compute_latency_stats(
    latencies_ms: list[int],
    *,
    tolerance_p95_ms: float = 180_000.0,
) -> JevLatencyStats:
    if not latencies_ms:
        return JevLatencyStats(tolerance_p95_ms=tolerance_p95_ms)
    vals = sorted(int(x) for x in latencies_ms)
    n = len(vals)

    def _pct(p: float) -> float:
        if n == 1:
            return float(vals[0])
        idx = min(n - 1, max(0, int(round((p / 100.0) * (n - 1)))))
        return float(vals[idx])

    p95 = _pct(95)
    return JevLatencyStats(
        n=n,
        p50_ms=_pct(50),
        p95_ms=p95,
        max_ms=float(vals[-1]),
        mean_ms=sum(vals) / n,
        within_tolerance=p95 <= tolerance_p95_ms,
        tolerance_p95_ms=tolerance_p95_ms,
    )


@dataclass
class JevJudgeResult:
    enabled: bool
    skipped: bool
    skip_reason: str | None
    pass_: bool
    cases: list[JevCaseResult] = field(default_factory=list)
    model: str | None = None
    latency: JevLatencyStats | None = None

    def to_dict(self) -> dict[str, Any]:
        raw = {
            "enabled": self.enabled,
            "skipped": self.skipped,
            "skip_reason": self.skip_reason,
            "pass": self.pass_,
            "model": self.model,
            "latency": self.latency.to_dict() if self.latency else None,
            "cases": [c.to_dict() for c in self.cases],
        }
        return scrub_secrets(raw)


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def default_cases_dir(root: Path | None = None, cfg: JevConfig | None = None) -> Path:
    config = cfg or load_jev_config()
    base = root or repo_root()
    return (base / config.cases_dir).resolve()


def load_case_files(cases_dir: Path) -> list[dict[str, Any]]:
    if not cases_dir.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for path in sorted(cases_dir.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            continue
        raw.setdefault("id", path.stem)
        out.append(raw)
    return out


def run_protocol_judge(
    *,
    client: JevClient | None = None,
    config: JevConfig | None = None,
    cases_dir: Path | None = None,
    require_key: bool = True,
) -> JevJudgeResult:
    """Run synthetic protocol cases. Skips (pass) when key missing and require_key."""
    cfg = config or load_jev_config()
    jev = client or JevClient(cfg)
    directory = cases_dir or default_cases_dir(cfg=cfg)

    if require_key and not jev.api_key_present():
        return JevJudgeResult(
            enabled=True,
            skipped=True,
            skip_reason=f"{cfg.api_key_env} absent — Jev protocol judge skipped",
            pass_=True,
            model=cfg.model,
        )

    cases = load_case_files(directory)
    if not cases:
        return JevJudgeResult(
            enabled=True,
            skipped=True,
            skip_reason=f"no cases under {directory}",
            pass_=True,
            model=cfg.model,
        )

    results: list[JevCaseResult] = []
    resolved_model: str | None = cfg.model
    for case in cases:
        case_id = str(case.get("id") or "unknown")
        state = case.get("state")
        questions = case.get("questions")
        expect = case.get("expect") or {}
        if not isinstance(questions, dict) or state is None:
            results.append(
                JevCaseResult(
                    case_id=case_id,
                    status="error",
                    detail="case must include state and questions object",
                )
            )
            continue
        try:
            decision = jev.decide(state=state, questions=questions)
        except JevClientError as exc:
            results.append(
                JevCaseResult(case_id=case_id, status="error", detail=str(exc))
            )
            continue
        resolved_model = decision.model
        scored = score_case(
            case_id=case_id,
            answers=decision.answers,
            expect=dict(expect) if isinstance(expect, dict) else {},
            uncertain_band=cfg.uncertain_band,
        )
        # Uncertain counts as non-pass for gate (conservative).
        status = scored.status
        results.append(
            JevCaseResult(
                case_id=case_id,
                status=status,
                model=decision.model,
                latency_ms=decision.latency_ms,
                usage=dict(decision.usage),
                score=scored,
                answers=dict(decision.answers),
                detail=scored.detail,
            )
        )

    hard_fail = any(c.status in {"fail", "error"} for c in results)
    uncertain_only = (not hard_fail) and any(c.status == "uncertain" for c in results)
    overall_pass = (not hard_fail) and (not uncertain_only)
    latencies = [int(c.latency_ms) for c in results if c.latency_ms is not None]
    return JevJudgeResult(
        enabled=True,
        skipped=False,
        skip_reason=None,
        pass_=overall_pass,
        cases=results,
        model=resolved_model,
        latency=compute_latency_stats(
            latencies, tolerance_p95_ms=cfg.latency_tolerance_p95_ms
        ),
    )
