#!/usr/bin/env python3
"""Measure RU number/date/time ITN + deadline resolve; SOVA WER gate; probe-v4.

Reads evals/itn/deadline-phrases.jsonl (n≥60). Writes
docs/verification/itn-deadlines-YYYY-MM-DD/.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from jazz_scribe.asr.polish import (
    PolishOptions,
    normalize_ru_numbers,
    polish_asr_text,
)
from jazz_scribe.llm.deadlines import (
    enrich_deadline_label,
    find_deadline_span,
    resolve_deadline,
)
from jazz_scribe.llm.golden_score import run_extractive_suite
from jazz_scribe.selftest.scorer import wer as wer_fn

ROOT = Path(__file__).resolve().parents[1]
PHRASES = ROOT / "evals" / "itn" / "deadline-phrases.jsonl"
OUT = ROOT / "docs" / "verification" / f"itn-deadlines-{date.today().isoformat()}"
ANCHOR = date(2026, 12, 6)
SOVA_PIN = 0.052
SOVA_MAX_DELTA = 0.015


def _load_phrases() -> list[dict]:
    rows = []
    for line in PHRASES.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def _score_phrases(rows: list[dict]) -> dict:
    itn_hit = itn_tot = 0
    dl_hit = dl_tot = 0
    detail = []
    for r in rows:
        raw = r["raw"]
        itn = normalize_ru_numbers(raw)
        itn_ok = None
        if r.get("itn_expect"):
            itn_tot += 1
            itn_ok = r["itn_expect"].casefold() in itn.casefold()
            if itn_ok:
                itn_hit += 1
        span = find_deadline_span(raw)
        enriched = enrich_deadline_label(span, anchor=ANCHOR, context=raw) if span else None
        resolved = resolve_deadline(raw, anchor=ANCHOR)
        dl_ok = None
        if r.get("deadline_expect"):
            dl_tot += 1
            blob = " ".join(x for x in (enriched, resolved, itn) if x)
            dl_ok = r["deadline_expect"] in blob
            if dl_ok:
                dl_hit += 1
        detail.append(
            {
                "id": r["id"],
                "raw": raw,
                "itn": itn,
                "itn_expect": r.get("itn_expect"),
                "itn_ok": itn_ok,
                "span": span,
                "enriched": enriched,
                "resolved": resolved,
                "deadline_expect": r.get("deadline_expect"),
                "deadline_ok": dl_ok,
            }
        )
    return {
        "n": len(rows),
        "itn_accuracy": round(itn_hit / itn_tot, 4) if itn_tot else None,
        "itn_hit": itn_hit,
        "itn_total": itn_tot,
        "deadline_accuracy": round(dl_hit / dl_tot, 4) if dl_tot else None,
        "deadline_hit": dl_hit,
        "deadline_total": dl_tot,
        "detail": detail,
    }


def _sova_gate() -> dict:
    candidates = [
        ROOT
        / "docs/verification/sova-asr-hillclimb-2026-12-05"
        / "sova-gigaam-particle-kto-pochemu"
        / "selftest-report.json",
        ROOT
        / "docs/verification/sova-gigaam-candidates-2026-12-05"
        / "sova-gigaam-v2-rnnt"
        / "selftest-report.json",
    ]
    path = next((p for p in candidates if p.is_file()), None)
    if path is None:
        return {"ok": False, "note": "no SOVA report"}
    data = json.loads(path.read_text(encoding="utf-8"))
    utts = data.get("utterances") or []
    rows = []
    for u in utts:
        ref = u.get("ref_text") or u.get("ref") or ""
        raw = u.get("raw_text") or u.get("hyp_text") or u.get("hyp") or ""
        if ref:
            rows.append({"ref": ref, "raw": raw})
    modes = {
        "raw": PolishOptions(enabled=False),
        "polish_numbers": PolishOptions(enabled=True, glossary=True, numbers=True),
        "polish_no_numbers": PolishOptions(enabled=True, glossary=True, numbers=False),
    }
    wer_by = {}
    for name, opts in modes.items():
        wers = []
        for r in rows:
            hyp = r["raw"] if name == "raw" else polish_asr_text(r["raw"], options=opts)
            wers.append(wer_fn(r["ref"], hyp))
        wer_by[name] = round(sum(wers) / len(wers), 6) if wers else None
    base = wer_by["polish_numbers"]
    ok = base is not None and base <= SOVA_PIN + SOVA_MAX_DELTA
    return {
        "ok": ok,
        "source": str(path.relative_to(ROOT)),
        "n": len(rows),
        "wer_by_mode": wer_by,
        "pin": SOVA_PIN,
        "pin_ok": ok,
        "delta_numbers_vs_no_numbers": round(
            (wer_by["polish_numbers"] or 0) - (wer_by["polish_no_numbers"] or 0), 6
        ),
    }


def _probe_v4() -> dict:
    suite = run_extractive_suite()
    probe = suite.by_split.get("probe") or {}
    cases = []
    for c in suite.cases:
        if c.split != "probe":
            continue
        cases.append(
            {
                "case_id": c.case_id,
                "action_f1": c.action_f1,
                "deadline_accuracy": c.deadline_accuracy,
                "owner_accuracy": c.owner_accuracy,
                "decision_recall": c.decision_recall,
            }
        )
    return {
        "aggregate": {
            "case_count": probe.get("case_count"),
            "action_f1": probe.get("action_f1"),
            "deadline_accuracy": probe.get("deadline_accuracy"),
            "owner_accuracy": probe.get("owner_accuracy"),
            "decision_recall": probe.get("decision_recall"),
        },
        "cases": cases,
    }


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = _load_phrases()
    assert len(rows) >= 60, len(rows)
    scored = _score_phrases(rows)
    (OUT / "phrase-score.json").write_text(
        json.dumps(scored, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    sova = _sova_gate()
    probe = _probe_v4()
    summary = {
        "n_phrases": len(rows),
        "anchor": ANCHOR.isoformat(),
        "itn_accuracy": scored["itn_accuracy"],
        "deadline_accuracy": scored["deadline_accuracy"],
        "sova_gate": sova,
        "probe_v4_rules": probe,
        "baseline_probe_v4_deadline_acc": 0.1667,
    }
    (OUT / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
