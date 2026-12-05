"""Local protocol judge/scorer for synthetic golden fixtures (no cloud)."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from jazz_scribe.llm.types import ActionItem, Decision, MeetingProtocol

_TOKEN_RE = re.compile(r"[a-zA-Zа-яА-ЯёЁ0-9./:%-]+", re.UNICODE)


@dataclass
class ItemMatch:
    expected_index: int
    predicted_index: int | None
    hit: bool
    detail: str = ""


@dataclass
class CaseMetrics:
    case_id: str
    format_ok: bool
    decision_recall: float
    action_recall: float
    action_precision: float
    action_f1: float
    owner_accuracy: float | None
    deadline_accuracy: float | None
    hallucination_hits: int
    forbidden_hits: list[str] = field(default_factory=list)
    missing_decisions: list[int] = field(default_factory=list)
    missing_actions: list[int] = field(default_factory=list)
    topic_ok: bool = True
    notes: list[str] = field(default_factory=list)
    split: str = "dev"
    difficulty: str = "easy"
    burned_probe: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SuiteMetrics:
    cases: list[CaseMetrics]
    decision_recall: float
    action_f1: float
    owner_accuracy: float | None
    deadline_accuracy: float | None
    format_ok_rate: float
    hallucination_cases: int
    by_split: dict[str, dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_count": len(self.cases),
            "decision_recall": self.decision_recall,
            "action_f1": self.action_f1,
            "owner_accuracy": self.owner_accuracy,
            "deadline_accuracy": self.deadline_accuracy,
            "format_ok_rate": self.format_ok_rate,
            "hallucination_cases": self.hallucination_cases,
            "by_split": self.by_split,
            "cases": [c.to_dict() for c in self.cases],
        }


def default_golden_dir(root: Path | None = None) -> Path:
    base = root or Path(__file__).resolve().parents[3]
    return base / "testdata" / "protocol" / "golden"


def list_golden_cases(golden_dir: Path | None = None) -> list[Path]:
    root = golden_dir or default_golden_dir()
    if not root.is_dir():
        return []
    return sorted(
        p for p in root.iterdir() if p.is_dir() and (p / "expected.protocol.json").exists()
    )


def load_expected(case_dir: Path) -> dict[str, Any]:
    return json.loads((case_dir / "expected.protocol.json").read_text(encoding="utf-8"))


def load_transcript(case_dir: Path) -> list[str]:
    return [
        ln
        for ln in (case_dir / "transcript.txt").read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]


def load_participants(case_dir: Path) -> list[dict[str, Any]]:
    path = case_dir / "participants.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower().replace("ё", "е"))


def tokens(text: str) -> set[str]:
    return {t.lower().replace("ё", "е") for t in _TOKEN_RE.findall(text or "")}


def jaccard(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    if not ta and not tb:
        return 1.0
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _contains_all(text: str, needles: list[str] | None) -> bool:
    if not needles:
        return True
    hay = normalize(text)
    return all(normalize(n) in hay for n in needles)


def _contains_any_forbidden(text: str, forbidden: list[str] | None) -> list[str]:
    if not forbidden:
        return []
    hay = normalize(text)
    return [f for f in forbidden if normalize(f) in hay]


def _match_items(
    expected_items: list[dict[str, Any]],
    predicted_texts: list[str],
    *,
    optional_ok: bool = True,
) -> tuple[list[ItemMatch], float]:
    used: set[int] = set()
    matches: list[ItemMatch] = []
    required = 0
    hits = 0
    for idx, exp in enumerate(expected_items):
        optional = bool(exp.get("optional")) and optional_ok
        if not optional:
            required += 1
        must = list(exp.get("must_include") or [])
        must_not = list(exp.get("must_not_include") or [])
        aliases = list(exp.get("aliases") or [])
        best_i: int | None = None
        best_score = -1.0
        for pi, pred in enumerate(predicted_texts):
            if pi in used:
                continue
            ok = _contains_all(pred, must)
            if must_not and _contains_any_forbidden(pred, must_not):
                ok = False
            score = jaccard(" ".join(must + aliases), pred) if must or aliases else jaccard(
                str(exp), pred
            )
            if ok and score > best_score:
                best_score = score
                best_i = pi
            elif not must and score >= 0.5 and score > best_score:
                best_score = score
                best_i = pi
        hit = best_i is not None
        if hit:
            used.add(best_i)  # type: ignore[arg-type]
            if not optional:
                hits += 1
        matches.append(
            ItemMatch(
                expected_index=idx,
                predicted_index=best_i,
                hit=hit or optional,
                detail="optional-miss" if (optional and not hit) else "",
            )
        )
    recall = 1.0 if required == 0 else hits / required
    return matches, recall


def score_protocol(
    protocol: MeetingProtocol,
    expected: dict[str, Any],
    *,
    transcript_lines: list[str] | None = None,
    case_id: str | None = None,
) -> CaseMetrics:
    cid = case_id or str(expected.get("id") or "case")
    format_ok = bool(protocol.topic and protocol.summary is not None)
    format_ok = format_ok and isinstance(protocol.decisions, list)
    format_ok = format_ok and isinstance(protocol.action_items, list)

    decision_texts = [d.text if isinstance(d, Decision) else str(d) for d in protocol.decisions]
    action_texts = [
        a.what if isinstance(a, ActionItem) else str(a) for a in protocol.action_items
    ]
    discussion_blob = " ".join(
        p for d in protocol.key_discussions for p in (d.points if hasattr(d, "points") else [])
    )
    topic_needles = list(expected.get("topic_must_include") or [])
    topic_blob = " ".join([protocol.topic or "", protocol.summary or "", discussion_blob])
    topic_ok = _contains_all(topic_blob, topic_needles) if topic_needles else True

    dec_matches, decision_recall = _match_items(
        list(expected.get("decisions") or []), decision_texts
    )
    act_expected = list(expected.get("action_items") or [])
    act_matches, action_recall = _match_items(act_expected, action_texts)

    # Precision: predicted actions that match some expected (incl. optional).
    matched_pred = {m.predicted_index for m in act_matches if m.predicted_index is not None}
    if expected.get("allow_empty_structured") and not act_expected:
        action_precision = 1.0 if not action_texts else 0.0
        action_recall = 1.0 if not action_texts else 0.0
    else:
        action_precision = (
            1.0 if not action_texts else len(matched_pred) / max(1, len(action_texts))
        )
    action_f1 = (
        0.0
        if action_precision + action_recall == 0
        else 2 * action_precision * action_recall / (action_precision + action_recall)
    )

    owner_hits = 0
    owner_total = 0
    deadline_hits = 0
    deadline_total = 0
    for m, exp in zip(act_matches, act_expected, strict=False):
        if not m.hit or m.predicted_index is None:
            continue
        pred = protocol.action_items[m.predicted_index]
        if "owner" in exp or "owners_any" in exp:
            owner_total += 1
            got = pred.owner
            if "owners_any" in exp:
                allowed = [str(x) for x in (exp.get("owners_any") or [])]
                ok = False
                if got:
                    got_n = normalize(str(got))
                    for name in allowed:
                        nn = normalize(name)
                        if nn in got_n or got_n in nn:
                            ok = True
                            break
                if ok:
                    owner_hits += 1
            else:
                want = exp.get("owner")
                if want is None:
                    if got is None or str(got).strip() == "":
                        owner_hits += 1
                elif got and normalize(str(want)) in normalize(str(got)):
                    owner_hits += 1
                elif got and normalize(str(got)) in normalize(str(want)):
                    owner_hits += 1
        needles = list(exp.get("deadline_must_include") or [])
        if needles:
            deadline_total += 1
            blob = pred.deadline or pred.what or ""
            if _contains_all(blob, needles):
                deadline_hits += 1

    owner_accuracy = None if owner_total == 0 else owner_hits / owner_total
    deadline_accuracy = None if deadline_total == 0 else deadline_hits / deadline_total

    # Forbidden / retracted checks use structured fields only (not summary),
    # otherwise transcript echoes in extractive summary create false positives.
    structured_blob = " ".join(
        decision_texts
        + action_texts
        + [a.owner or "" for a in protocol.action_items if isinstance(a, ActionItem)]
        + [a.deadline or "" for a in protocol.action_items if isinstance(a, ActionItem)]
    )
    forbidden = list(expected.get("forbidden_facts") or [])
    forbidden_hits = _contains_any_forbidden(structured_blob, forbidden)
    # Retracted decisions must not remain as active decisions.
    for retracted in expected.get("retracted_decisions") or []:
        if any(normalize(retracted) in normalize(t) for t in decision_texts):
            forbidden_hits.append(f"retracted:{retracted}")
    # Also check rejected owners
    for bad in expected.get("forbidden_owners") or []:
        if any(
            normalize(bad) == normalize(a.owner or "")
            for a in protocol.action_items
            if isinstance(a, ActionItem)
        ):
            forbidden_hits.append(str(bad))

    # Preserve-term soft check → notes only
    notes: list[str] = []
    preserve_blob = " ".join(
        [protocol.topic or "", protocol.summary or "", structured_blob]
    )
    for term in expected.get("preserve_terms") or []:
        if normalize(term) not in normalize(preserve_blob) and normalize(
            term
        ) not in normalize(" ".join(transcript_lines or [])):
            notes.append(f"missing_preserved_term:{term}")

    if expected.get("allow_empty_structured"):
        if protocol.decisions or protocol.action_items:
            notes.append("expected_empty_structured_but_got_items")
            decision_recall = 0.0
            action_f1 = 0.0

    missing_decisions = [m.expected_index for m in dec_matches if not m.hit]
    missing_actions = [
        m.expected_index
        for m, exp in zip(act_matches, act_expected, strict=False)
        if not m.hit and not exp.get("optional")
    ]

    return CaseMetrics(
        case_id=cid,
        format_ok=format_ok,
        decision_recall=decision_recall,
        action_recall=action_recall,
        action_precision=action_precision,
        action_f1=action_f1,
        owner_accuracy=owner_accuracy,
        deadline_accuracy=deadline_accuracy,
        hallucination_hits=len(forbidden_hits),
        forbidden_hits=forbidden_hits,
        missing_decisions=missing_decisions,
        missing_actions=missing_actions,
        topic_ok=topic_ok,
        notes=notes,
        split=str(expected.get("split") or "dev"),
        difficulty=str(expected.get("difficulty") or "easy"),
        burned_probe=(
            str(expected["burned_probe"]) if expected.get("burned_probe") else None
        ),
    )


def _aggregate_plain(cases: list[CaseMetrics]) -> dict[str, Any]:
    n = max(1, len(cases))
    owners = [c.owner_accuracy for c in cases if c.owner_accuracy is not None]
    deadlines = [c.deadline_accuracy for c in cases if c.deadline_accuracy is not None]
    return {
        "case_count": len(cases),
        "decision_recall": sum(c.decision_recall for c in cases) / n,
        "action_f1": sum(c.action_f1 for c in cases) / n,
        "owner_accuracy": (sum(owners) / len(owners)) if owners else None,
        "deadline_accuracy": (sum(deadlines) / len(deadlines)) if deadlines else None,
        "format_ok_rate": sum(1 for c in cases if c.format_ok) / n,
        "hallucination_cases": sum(1 for c in cases if c.hallucination_hits > 0),
    }


def aggregate(cases: list[CaseMetrics]) -> SuiteMetrics:
    plain = _aggregate_plain(cases)
    by_split: dict[str, dict[str, Any]] = {}
    for split in sorted({c.split for c in cases}):
        subset = [c for c in cases if c.split == split]
        by_split[split] = _aggregate_plain(subset)
        hard = [c for c in subset if c.difficulty == "hard"]
        easy = [c for c in subset if c.difficulty != "hard"]
        if hard:
            by_split[f"{split}_hard"] = _aggregate_plain(hard)
            # CI floors ignore burned probes (honest failures kept for report only).
            hard_ci = [c for c in hard if not c.burned_probe]
            if hard_ci and split == "dev":
                by_split[f"{split}_hard_ci"] = _aggregate_plain(hard_ci)
            burned = [c for c in hard if c.burned_probe]
            if burned and split == "dev":
                by_split[f"{split}_hard_burned"] = _aggregate_plain(burned)
        if easy and split == "dev":
            by_split[f"{split}_easy"] = _aggregate_plain(easy)
    return SuiteMetrics(
        cases=cases,
        decision_recall=plain["decision_recall"],
        action_f1=plain["action_f1"],
        owner_accuracy=plain["owner_accuracy"],
        deadline_accuracy=plain["deadline_accuracy"],
        format_ok_rate=plain["format_ok_rate"],
        hallucination_cases=plain["hallucination_cases"],
        by_split=by_split,
    )


def run_extractive_suite(*, golden_dir: Path | None = None) -> SuiteMetrics:
    """Build extractive protocols for every golden case and score them locally."""
    from jazz_scribe.llm import ProtocolBuilder, default_config

    root = golden_dir or default_golden_dir()
    builder = ProtocolBuilder(default_config(provider="none"))
    protocols: dict[str, MeetingProtocol] = {}
    for case_dir in list_golden_cases(root):
        protocols[case_dir.name] = builder.build(
            transcript_lines=load_transcript(case_dir),
            participants=load_participants(case_dir),
        )
    return score_golden_suite(protocols, golden_dir=root)


def score_golden_suite(
    protocols: dict[str, MeetingProtocol],
    *,
    golden_dir: Path | None = None,
) -> SuiteMetrics:
    root = golden_dir or default_golden_dir()
    metrics: list[CaseMetrics] = []
    for case_dir in list_golden_cases(root):
        expected = load_expected(case_dir)
        cid = case_dir.name
        protocol = protocols.get(cid)
        if protocol is None:
            metrics.append(
                CaseMetrics(
                    case_id=cid,
                    format_ok=False,
                    decision_recall=0.0,
                    action_recall=0.0,
                    action_precision=0.0,
                    action_f1=0.0,
                    owner_accuracy=None,
                    deadline_accuracy=None,
                    hallucination_hits=0,
                    notes=["protocol_missing"],
                )
            )
            continue
        metrics.append(
            score_protocol(
                protocol,
                expected,
                transcript_lines=load_transcript(case_dir),
                case_id=cid,
            )
        )
    return aggregate(metrics)


def main() -> None:
    suite = run_extractive_suite()
    payload = suite.to_dict()
    summary = {k: v for k, v in payload.items() if k != "cases"}
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
