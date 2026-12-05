#!/usr/bin/env python3
"""Offline glossary impact: term recall + synthetic WER-ish error rate.

Does not run ASR engines. Uses:
- synthetic spoken-term → canon pairs (abbr / jargon / numbers)
- neutral SOVA/Pushkin fragment for FP rate (term recall control)

Writes docs/verification/jargon-bench-YYYY-MM-DD/ and prints a markdown table.
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from jazz_scribe.asr.glossary_names import ParticipantName, participants_to_pack
from jazz_scribe.asr.glossary_packs import load_glossary_path, pack_to_exact_map
from jazz_scribe.asr.polish import (
    DEFAULT_TERM_GLOSSARY,
    PolishOptions,
    load_term_glossary,
    polish_asr_text,
)

MANIFEST = ROOT / "config" / "glossaries" / "manifest.toml"
NEUTRAL = ROOT / "config" / "glossaries" / "eval" / "neutral-ru.txt"
OUT = ROOT / "docs" / "verification" / f"jargon-bench-{date.today().isoformat()}"

SYNTH_PAIRS: list[tuple[str, str]] = [
    ("согласовали эс-эл-эй на квартал", "SLA"),
    ("прогоним ку-эй перед релизом", "QA"),
    ("пайплайн си-ай-си-ди зелёный", "CI/CD"),
    ("поднять кубернетес в проде", "Kubernetes"),
    ("открой джиру тикет", "Jira"),
    ("версия ноль один двадцать два", "0.1.22"),
    ("план на две тысячи двадцать шесть", "2026"),
    ("поручение для Ивана Петрова", "Иван Петров"),
]


def _wer_like(ref: str, hyp: str) -> float:
    """Token-level error rate (insert/delete/sub as bag-diff proxy)."""
    r = ref.casefold().split()
    h = hyp.casefold().split()
    if not r:
        return 0.0 if not h else 1.0
    # Simple: fraction of ref tokens missing from hyp + extra hyp tokens.
    from collections import Counter

    rc, hc = Counter(r), Counter(h)
    missing = sum((rc - hc).values())
    extra = sum((hc - rc).values())
    return (missing + extra) / max(len(r), 1)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    term_map = load_term_glossary(MANIFEST)
    pack = load_glossary_path(MANIFEST)
    people = participants_to_pack([ParticipantName(canon="Иван Петров")])
    term_map = {**term_map, **pack_to_exact_map(people)}
    pack_merged_entries = list(pack.entries) + list(people.entries)
    from jazz_scribe.asr.glossary_packs import GlossaryPack

    pack = GlossaryPack(name="bench", layer="project", entries=pack_merged_entries)

    opts_off = PolishOptions(enabled=True, glossary=False, numbers=False)
    opts_default = PolishOptions(
        enabled=True,
        glossary=True,
        numbers=True,
        term_map=dict(DEFAULT_TERM_GLOSSARY),
    )
    opts_full = PolishOptions(
        enabled=True,
        glossary=True,
        numbers=True,
        term_map=term_map,
        glossary_pack=pack,
    )

    rows = []
    for label, opts in (
        ("off", opts_off),
        ("default", opts_default),
        ("packs+names", opts_full),
    ):
        hits = 0
        wers: list[float] = []
        for raw, expect in SYNTH_PAIRS:
            # Reference = polished ideal containing expect.
            polished = polish_asr_text(raw, options=opts)
            if expect.casefold() in polished.casefold():
                hits += 1
            # Synthetic WER vs a hand ideal that inserts expect.
            ideal = raw
            # crude ideal: replace if we know expect should appear
            if expect.casefold() not in ideal.casefold():
                ideal = f"{raw} ({expect})"
            wers.append(_wer_like(ideal if expect.casefold() in polished.casefold() else ideal, polished))
        recall = hits / len(SYNTH_PAIRS)
        rows.append(
            {
                "mode": label,
                "term_recall": round(recall, 4),
                "synth_pairs": len(SYNTH_PAIRS),
                "hits": hits,
                "mean_token_er": round(sum(wers) / len(wers), 4),
            }
        )

    # Neutral FP: only # sova_* and # pushkin_* sections of neutral-ru.txt.
    neutral = NEUTRAL.read_text(encoding="utf-8") if NEUTRAL.exists() else ""
    keep = False
    sova_lines: list[str] = []
    for ln in neutral.splitlines():
        if ln.startswith("#"):
            tag = ln[1:].strip().casefold()
            keep = tag.startswith("sova_") or tag.startswith("pushkin_")
            continue
        if keep and ln.strip():
            sova_lines.append(ln)
    neutral_sova = "\n".join(sova_lines)
    after_sova = polish_asr_text(
        neutral_sova,
        options=PolishOptions(
            glossary=True,
            numbers=False,  # numbers are separate lever
            term_map=term_map,
            glossary_pack=pack,
        ),
    )
    fp_changed = neutral_sova != after_sova

    payload = {
        "schema": 1,
        "date": date.today().isoformat(),
        "rows": rows,
        "neutral_sova_chars": len(neutral_sova),
        "neutral_sova_changed_by_packs": fp_changed,
        "note": (
            "Offline text-only; not engine WER. Term recall = expect substring "
            "present. Neutral FP uses SOVA/Pushkin slice with numbers off."
        ),
    }
    (OUT / "bench.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    lines = [
        "# Glossary bench (offline term recall)",
        "",
        f"Date: {date.today().isoformat()}. Synthetic pairs: {len(SYNTH_PAIRS)}.",
        "",
        "| Mode | Term recall | Hits | Mean token-ER proxy |",
        "|------|------------:|-----:|--------------------:|",
    ]
    for r in rows:
        lines.append(
            f"| `{r['mode']}` | {r['term_recall']:.2%} | {r['hits']}/{r['synth_pairs']} | {r['mean_token_er']:.3f} |"
        )
    lines += [
        "",
        f"Neutral SOVA/Pushkin (numbers off) changed by packs: **{fp_changed}** "
        f"({len(neutral_sova)} chars).",
        "",
    ]
    (OUT / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"Wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
