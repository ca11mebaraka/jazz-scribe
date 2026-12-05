"""Score Jev ``noul`` answers against fixture ``expect`` thresholds."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class QuestionScore:
    name: str
    status: str  # pass | fail | uncertain | missing
    noul: float | None = None
    detail: str = ""


@dataclass
class CaseScore:
    case_id: str
    status: str  # pass | fail | uncertain | error
    questions: list[QuestionScore] = field(default_factory=list)
    detail: str = ""

    @property
    def pass_(self) -> bool:
        return self.status == "pass"


def _noul_of(answer: Any) -> float | None:
    if not isinstance(answer, dict):
        return None
    if "noul" in answer:
        try:
            return float(answer["noul"])
        except (TypeError, ValueError):
            return None
    # OpenAI Decisions predicate shape (not used on Selectel today).
    if answer.get("type") == "predicate" and "probability" in answer:
        try:
            return float(answer["probability"])
        except (TypeError, ValueError):
            return None
    return None


def score_case(
    *,
    case_id: str,
    answers: dict[str, Any],
    expect: dict[str, Any],
    uncertain_band: float = 0.05,
) -> CaseScore:
    """Evaluate ``expect`` keys like ``covers_demo.noul_min`` / ``.noul_max``."""
    q_scores: list[QuestionScore] = []
    statuses: list[str] = []

    # Group expect keys by question name.
    by_q: dict[str, dict[str, float]] = {}
    for key, raw in expect.items():
        if not isinstance(key, str) or "." not in key:
            continue
        qname, metric = key.rsplit(".", 1)
        try:
            by_q.setdefault(qname, {})[metric] = float(raw)
        except (TypeError, ValueError):
            q_scores.append(
                QuestionScore(
                    name=qname,
                    status="fail",
                    detail=f"bad expect value for {key}",
                )
            )
            statuses.append("fail")

    for qname, metrics in by_q.items():
        ans = answers.get(qname)
        noul = _noul_of(ans)
        if noul is None:
            q_scores.append(
                QuestionScore(name=qname, status="missing", detail="no noul in answer")
            )
            statuses.append("fail")
            continue

        noul_min = metrics.get("noul_min")
        noul_max = metrics.get("noul_max")
        status = "pass"
        details: list[str] = []

        if noul_min is not None:
            if noul + uncertain_band < noul_min:
                status = "fail"
                details.append(f"noul={noul:.4f} < min={noul_min}")
            elif noul < noul_min:
                status = "uncertain"
                details.append(f"noul={noul:.4f} near min={noul_min}")

        if noul_max is not None:
            if noul - uncertain_band > noul_max:
                status = "fail"
                details.append(f"noul={noul:.4f} > max={noul_max}")
            elif noul > noul_max and status != "fail":
                status = "uncertain"
                details.append(f"noul={noul:.4f} near max={noul_max}")

        if not details:
            details.append(f"noul={noul:.4f}")

        q_scores.append(
            QuestionScore(
                name=qname,
                status=status,
                noul=noul,
                detail="; ".join(details),
            )
        )
        statuses.append(status)

    if not q_scores:
        return CaseScore(case_id=case_id, status="error", detail="empty expect")
    if any(s == "fail" or s == "missing" for s in statuses):
        overall = "fail"
    elif any(s == "uncertain" for s in statuses):
        overall = "uncertain"
    else:
        overall = "pass"
    return CaseScore(case_id=case_id, status=overall, questions=q_scores)
