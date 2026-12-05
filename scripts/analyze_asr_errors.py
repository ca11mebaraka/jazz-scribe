#!/usr/bin/env python3
"""Classify worst SOVA/ASR utterance errors from a selftest-report.json."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from jazz_scribe.selftest.external_corpora import text_has_numbers
from jazz_scribe.selftest.normalize import normalize_text, tokenize

_LATIN_RE = re.compile(r"[A-Za-z]")
_DUP_RE = re.compile(r"\b(\w+)(?:\s+\1){1,}\b", re.IGNORECASE)


def classify_utt(ref: str, hyp: str, *, wer: float) -> list[str]:
    """Return error class tags for one utterance (may be empty if WER≈0)."""
    if wer <= 1e-9:
        return []
    tags: list[str] = []
    if not (hyp or "").strip():
        tags.append("empty_hyp")
    if text_has_numbers(ref) or text_has_numbers(hyp):
        tags.append("numbers")
    if _LATIN_RE.search(ref) or _LATIN_RE.search(hyp or ""):
        tags.append("anglicisms")
    # Crude "name-ish": title-case Cyrillic tokens in ref missing from hyp.
    ref_toks = tokenize(ref)
    hyp_toks = set(tokenize(hyp or ""))
    name_miss = [
        t
        for t in ref.split()
        if len(t) >= 3 and t[:1].isupper() and t.casefold() not in {h.casefold() for h in hyp_toks}
    ]
    if name_miss:
        tags.append("names")
    if _DUP_RE.search(hyp or ""):
        tags.append("joins")
    # Token-level leftovers after normalize.
    if not tags:
        tags.append("other")
    # Keep ref token count hint for joins vs subst.
    if ref_toks and hyp and abs(len(tokenize(hyp)) - len(ref_toks)) >= 2:
        if "joins" not in tags:
            tags.append("length_drift")
    return tags


def analyze_report(report: dict[str, Any], *, top_n: int = 25) -> dict[str, Any]:
    utts = list(report.get("utterances") or [])
    ranked = sorted(utts, key=lambda u: float(u.get("wer") or 0.0), reverse=True)
    class_counts: Counter[str] = Counter()
    worst: list[dict[str, Any]] = []
    for u in ranked:
        wer = float(u.get("wer") or 0.0)
        classes = classify_utt(str(u.get("ref_text") or ""), str(u.get("hyp_text") or ""), wer=wer)
        for c in classes:
            class_counts[c] += 1
        if wer > 0 and len(worst) < top_n:
            worst.append(
                {
                    "ref_id": u.get("ref_id"),
                    "wer": round(wer, 4),
                    "cer": round(float(u.get("cer") or 0.0), 4),
                    "classes": classes,
                    "ref": u.get("ref_text"),
                    "hyp": u.get("hyp_text"),
                    "norm_ref": normalize_text(str(u.get("ref_text") or "")),
                    "norm_hyp": normalize_text(str(u.get("hyp_text") or "")),
                }
            )
    metrics = report.get("metrics") or {}
    return {
        "corpus": report.get("corpus"),
        "asr_engine": report.get("asr_engine"),
        "asr_profile": report.get("asr_profile"),
        "wer": metrics.get("wer"),
        "cer": metrics.get("cer"),
        "rtf": metrics.get("rtf"),
        "peak_rss_mb": metrics.get("peak_rss_mb"),
        "n_utterances": len(utts),
        "n_nonzero_wer": sum(1 for u in utts if float(u.get("wer") or 0) > 0),
        "empty_hyp": sum(1 for u in utts if not str(u.get("hyp_text") or "").strip()),
        "class_counts": dict(class_counts),
        "worst": worst,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("report", type=Path, help="selftest-report.json")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--top", type=int, default=25)
    args = ap.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    analysis = analyze_report(report, top_n=args.top)
    text = json.dumps(analysis, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"Wrote {args.out}", flush=True)
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
