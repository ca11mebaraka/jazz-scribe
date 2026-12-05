#!/usr/bin/env python3
"""Replay polish metrics for jargon packs (no ASR model download).

Compares:
  - default polish (product DEFAULT_TERM_GLOSSARY)
  - expanded packs via config/glossaries/manifest.toml (exact)
  - expanded + fuzzy (opt-in)

Sources:
  - docs/verification/asr-polish-0.1.19-replay.json (golden hyps)
  - SOVA hyp texts from saved selftest reports (false-positive check)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from jazz_scribe.asr.glossary_packs import count_entries, load_glossary_path  # noqa: E402
from jazz_scribe.asr.polish import (  # noqa: E402
    PolishOptions,
    default_polish_options,
    load_term_glossary,
    polish_asr_text,
)
from jazz_scribe.selftest.scorer import wer  # noqa: E402


def corpus_wer(utterances: list[dict], polish: PolishOptions) -> float:
    total = 0.0
    n = 0
    for u in utterances:
        ref = u.get("ref") or u.get("ref_text") or ""
        hyp = u.get("hyp") or u.get("hyp_text") or u.get("raw") or ""
        polished = polish_asr_text(hyp, options=polish)
        total += wer(ref, polished)
        n += 1
    return total / n if n else 0.0


def load_replay_before(path: Path) -> dict[str, list[dict]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    before = data["before"]
    return {cid: rows["utterances"] for cid, rows in before.items()}


def sova_hyps(report: Path) -> list[dict]:
    data = json.loads(report.read_text(encoding="utf-8"))
    return data.get("utterances") or []


def main() -> int:
    out_dir = ROOT / "docs" / "verification" / "jargon-sets-ru-2026-12-05"
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = ROOT / "config" / "glossaries" / "manifest.toml"
    pack = load_glossary_path(manifest)
    stats = count_entries(pack)

    default_opts = PolishOptions(enabled=True, numbers=True, glossary=True)
    expanded_opts = default_polish_options(enabled=True, glossary_path=manifest, fuzzy=False)
    fuzzy_opts = default_polish_options(enabled=True, glossary_path=manifest, fuzzy=True)

    replay_path = ROOT / "docs" / "verification" / "asr-polish-0.1.19-replay.json"
    corpora = load_replay_before(replay_path)

    replay_rows = []
    for cid, utts in corpora.items():
        row = {
            "corpus_id": cid,
            "n": len(utts),
            "wer_default_polish": round(corpus_wer(utts, default_opts), 6),
            "wer_expanded_exact": round(corpus_wer(utts, expanded_opts), 6),
            "wer_expanded_fuzzy": round(corpus_wer(utts, fuzzy_opts), 6),
        }
        replay_rows.append(row)

    sova_giga = ROOT / (
        "docs/verification/sova-gigaam-candidates-2026-12-05/"
        "sova-gigaam-v2-rnnt/selftest-report.json"
    )
    sova_fw = ROOT / (
        "docs/verification/sova-gigaam-candidates-2026-12-05/"
        "sova-fw-medium-polish-on/selftest-report.json"
    )
    sova_rows = []
    for label, path in [("sova-gigaam-v2-rnnt", sova_giga), ("sova-fw-medium", sova_fw)]:
        if not path.is_file():
            continue
        utts = sova_hyps(path)
        # Baseline: hyp as stored (already may be polished in report). Re-polish
        # from hyp_text to detect false positives of expanded map.
        sova_rows.append(
            {
                "source": label,
                "n": len(utts),
                "wer_as_stored": round(corpus_wer(utts, PolishOptions(enabled=False)), 6),
                "wer_default_polish": round(corpus_wer(utts, default_opts), 6),
                "wer_expanded_exact": round(corpus_wer(utts, expanded_opts), 6),
                "wer_expanded_fuzzy": round(corpus_wer(utts, fuzzy_opts), 6),
            }
        )

    # Eval pairs quick score
    pairs_path = ROOT / "config" / "glossaries" / "eval" / "replace-pairs.jsonl"
    pos_ok = neg_ok = pos_n = neg_n = 0
    term_map = load_term_glossary(manifest)
    from jazz_scribe.asr.polish import apply_term_glossary

    for line in pairs_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        got = apply_term_glossary(row["input"], term_map)
        if row["expect"] == "unchanged":
            neg_n += 1
            if got == row["input"] or got.casefold() == row["input"].casefold():
                neg_ok += 1
        else:
            pos_n += 1
            if row["output"].casefold() in got.casefold() or any(
                tok.casefold() in got.casefold() for tok in row["output"].split()[:2]
            ):
                pos_ok += 1

    summary = {
        "schema": 1,
        "pack_entries": stats["__entries__"],
        "pack_variants": stats["__variants__"],
        "default_behavior_changed": False,
        "notes": (
            "Expanded packs are opt-in via --asr-glossary-file; "
            "fuzzy via --asr-glossary-fuzzy. Product default unchanged."
        ),
        "replay_golden": replay_rows,
        "sova_text_replay": sova_rows,
        "eval_pairs": {
            "positive_hit_rate": pos_ok / pos_n if pos_n else None,
            "negative_unchanged_rate": neg_ok / neg_n if neg_n else None,
            "pos_ok": pos_ok,
            "pos_n": pos_n,
            "neg_ok": neg_ok,
            "neg_n": neg_n,
        },
    }
    out_path = out_dir / "replay-summary.json"
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md = [
        "# Jargon sets replay (text-only)",
        "",
        f"Entries: **{stats['__entries__']}**, variants: **{stats['__variants__']}**.",
        "Default product polish **unchanged** (packs opt-in).",
        "",
        "## Golden replay (asr-polish-0.1.19 before hyps)",
        "",
        "| Corpus | default | expanded | expanded+fuzzy |",
        "|--------|--------:|---------:|---------------:|",
    ]
    for r in replay_rows:
        md.append(
            f"| `{r['corpus_id']}` | {r['wer_default_polish']:.4f} | "
            f"{r['wer_expanded_exact']:.4f} | {r['wer_expanded_fuzzy']:.4f} |"
        )
    md += [
        "",
        "## SOVA hyp re-polish (false-positive check)",
        "",
        "| Source | as stored | default | expanded | expanded+fuzzy |",
        "|--------|----------:|--------:|---------:|---------------:|",
    ]
    for r in sova_rows:
        md.append(
            f"| `{r['source']}` | {r['wer_as_stored']:.4f} | {r['wer_default_polish']:.4f} | "
            f"{r['wer_expanded_exact']:.4f} | {r['wer_expanded_fuzzy']:.4f} |"
        )
    md += [
        "",
        "## Eval replace-pairs",
        "",
        f"- positive hit rate: {summary['eval_pairs']['positive_hit_rate']}",
        f"- negative unchanged: {summary['eval_pairs']['negative_unchanged_rate']}",
        "",
        "Promote expanded packs to default only if SOVA WER does not rise "
        "and golden hard_terms improves.",
        "",
    ]
    (out_dir / "README.md").write_text("\n".join(md), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
