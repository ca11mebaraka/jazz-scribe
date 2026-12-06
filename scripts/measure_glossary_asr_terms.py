#!/usr/bin/env python3
"""Glossary term effect: ASR-like hyps + optional espeak→GigaAM + SOVA gate.

Corpus: evals/glossary/asr-term-phrases.jsonl (n≥60 IT/business anglicisms).
Tracks:
  1) asr_like — speak text as post-ASR hyp (phonetic/loan variants packs cover)
  2) tts_asr  — espeak-ng → GigaAM (honesty check; robotic TTS is weak on jargon)
  3) sova     — re-polish saved SOVA hyps; packs must not worsen WER vs default

Modes per text track: raw | default_glossary | packs_exact | packs_fuzzy
Also writes explain/suggest samples.

Promote packs into product default only if asr_like term-acc rises ≥0.5pp,
asr_like packs WER ≤ default, and SOVA gate ok. Design default remains opt-in
unless that gate passes *and* operators choose to flip product wiring.

Writes docs/verification/glossary-asr-terms-YYYY-MM-DD/.
"""

from __future__ import annotations

import argparse
import json
import time
import wave
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.asr.glossary_explain import explain_polish
from jazz_scribe.asr.glossary_suggest import suggest_glossary_candidates
from jazz_scribe.asr.polish import (
    PolishOptions,
    default_polish_options,
    polish_asr_text,
)
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.selftest.scorer import wer as wer_fn
from jazz_scribe.selftest.tts import EspeakNgProvider

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "verification" / f"glossary-asr-terms-{date.today().isoformat()}"
PHRASES_PATH = ROOT / "evals" / "glossary" / "asr-term-phrases.jsonl"
MANIFEST = ROOT / "config" / "glossaries" / "manifest.toml"
SOVA_PIN = 0.052
SOVA_MAX_DELTA = 0.015


@dataclass(frozen=True)
class Phrase:
    id: str
    speak: str
    ref: str
    terms: tuple[str, ...]
    asr_like_hyp: str


def _phrases(path: Path = PHRASES_PATH) -> list[Phrase]:
    rows: list[Phrase] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        speak = str(obj["speak"])
        rows.append(
            Phrase(
                id=str(obj["id"]),
                speak=speak,
                ref=str(obj["ref"]),
                terms=tuple(str(t) for t in obj["terms"]),
                asr_like_hyp=str(obj.get("asr_like_hyp") or speak),
            )
        )
    return rows


def _engine():
    return build_asr_engine(
        AsrConfig(
            engine="gigaam",
            profile="balanced",
            model="v2_rnnt",
            language="ru",
            vad="energy",
        )
    )


def _transcribe(engine, wav: Path) -> str:
    with wave.open(str(wav), "rb") as wf:
        pcm = wf.readframes(wf.getnframes())
        rate = wf.getframerate()
    seg = AudioSegment(
        participant_id="speaker_a",
        seq_start=0,
        seq_end=max(0, len(pcm) // 2 - 1),
        sample_rate=rate,
        pcm16_le=pcm,
    )
    return engine.transcribe(seg) or ""


def _term_hits(text: str, terms: tuple[str, ...]) -> tuple[int, int]:
    low = text.casefold()
    hit = sum(1 for t in terms if t.casefold() in low)
    return hit, len(terms)


def _modes() -> list[tuple[str, PolishOptions]]:
    return [
        ("raw", PolishOptions(enabled=False)),
        ("default_glossary", PolishOptions(enabled=True, glossary=True, numbers=True)),
        (
            "packs_exact",
            default_polish_options(enabled=True, glossary_path=MANIFEST, fuzzy=False),
        ),
        (
            "packs_fuzzy",
            default_polish_options(enabled=True, glossary_path=MANIFEST, fuzzy=True),
        ),
    ]


def _score_mode(
    rows: list[dict[str, Any]],
    mode: str,
    opts: PolishOptions,
    *,
    hyp_key: str = "hyp",
) -> dict[str, Any]:
    term_hit = 0
    term_total = 0
    wers: list[float] = []
    detail: list[dict[str, Any]] = []
    for r in rows:
        hyp = r[hyp_key]
        polished = hyp if mode == "raw" else polish_asr_text(hyp, options=opts)
        th, tt = _term_hits(polished, tuple(r["terms"]))
        term_hit += th
        term_total += tt
        w = wer_fn(r["ref"], polished)
        wers.append(w)
        detail.append(
            {
                "id": r["id"],
                "ref": r["ref"],
                "hyp": hyp,
                "polished": polished,
                "term_hit": th,
                "term_total": tt,
                "wer": round(w, 4),
            }
        )
    return {
        "mode": mode,
        "n": len(rows),
        "term_accuracy": round(term_hit / term_total, 4) if term_total else 0.0,
        "term_hit": term_hit,
        "term_total": term_total,
        "wer": round(sum(wers) / len(wers), 4) if wers else None,
        "detail": detail,
    }


def _score_all_modes(
    rows: list[dict[str, Any]], *, hyp_key: str, out_prefix: str
) -> list[dict[str, Any]]:
    mode_scores: list[dict[str, Any]] = []
    for name, opts in _modes():
        scored = _score_mode(rows, name, opts, hyp_key=hyp_key)
        slim = {k: v for k, v in scored.items() if k != "detail"}
        mode_scores.append(slim)
        (OUT / f"{out_prefix}-mode-{name}.json").write_text(
            json.dumps(scored, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(
            f"== {out_prefix}/{name}: term_acc={slim['term_accuracy']:.3f} "
            f"WER={slim['wer']} ({slim['term_hit']}/{slim['term_total']})",
            flush=True,
        )
    return mode_scores


def _sova_report_candidates() -> list[Path]:
    base = ROOT / "docs" / "verification"
    return [
        base
        / "sova-asr-hillclimb-2026-12-05"
        / "sova-gigaam-particle-kto-pochemu"
        / "selftest-report.json",
        base / "sova-gigaam-candidates-2026-12-05" / "sova-gigaam-v2-rnnt" / "selftest-report.json",
        base
        / "sova-asr-hillclimb-2026-12-05"
        / "sova-gigaam-quiet-clip-gain"
        / "selftest-report.json",
    ]


def _sova_gate() -> dict[str, Any]:
    """Re-polish stored SOVA GigaAM hyps; compare WER across modes."""
    path = next((p for p in _sova_report_candidates() if p.is_file()), None)
    if path is None:
        return {"ok": False, "note": "no SOVA selftest-report.json found"}
    data = json.loads(path.read_text(encoding="utf-8"))
    utts = data.get("utterances") or []
    rows = []
    for u in utts:
        raw = u.get("raw_text") or u.get("hyp_text") or u.get("hyp") or ""
        ref = u.get("ref_text") or u.get("ref") or ""
        if not ref:
            continue
        rows.append({"ref": ref, "raw": raw})
    if not rows:
        return {"ok": False, "note": f"empty utterances in {path}"}

    out_modes = {}
    for name, opts in _modes():
        wers = []
        for r in rows:
            hyp = r["raw"] if name == "raw" else polish_asr_text(r["raw"], options=opts)
            wers.append(wer_fn(r["ref"], hyp))
        out_modes[name] = round(sum(wers) / len(wers), 6)

    base = out_modes.get("default_glossary", out_modes.get("raw", 1.0))
    packs = out_modes.get("packs_exact", base)
    delta = packs - base
    ok = delta <= 1e-9 + 1e-6
    pin_ok = packs <= SOVA_PIN + SOVA_MAX_DELTA
    return {
        "ok": ok and pin_ok,
        "source": str(path.relative_to(ROOT)),
        "n": len(rows),
        "wer_by_mode": out_modes,
        "delta_packs_minus_default": round(delta, 6),
        "pin": SOVA_PIN,
        "pin_ok": pin_ok,
        "no_worsen_vs_default": ok,
        "promote_glossary_default": False,
    }


def _run_tts_asr(phrases: list[Phrase]) -> tuple[list[dict[str, Any]], float]:
    wav_dir = OUT / "wav"
    wav_dir.mkdir(exist_ok=True)
    tts = EspeakNgProvider(out_dir=wav_dir)
    engine = _engine()
    rows: list[dict[str, Any]] = []
    t0 = time.perf_counter()
    for p in phrases:
        wav = tts.synthesize(p.speak, utterance_id=p.id)
        raw_hyp = _transcribe(engine, wav)
        rows.append(
            {
                "id": p.id,
                "speak": p.speak,
                "ref": p.ref,
                "terms": list(p.terms),
                "hyp": raw_hyp,
                "wav": str(wav.relative_to(OUT)),
            }
        )
        print(f"tts {p.id}: {raw_hyp!r}", flush=True)
    return rows, round(time.perf_counter() - t0, 2)


def _delta(modes: list[dict[str, Any]], metric: str) -> float:
    default = next(m[metric] for m in modes if m["mode"] == "default_glossary")
    packs = next(m[metric] for m in modes if m["mode"] == "packs_exact")
    return float(packs) - float(default)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--skip-tts",
        action="store_true",
        help="Skip espeak→GigaAM track (asr_like + SOVA only)",
    )
    ap.add_argument(
        "--reuse-tts",
        action="store_true",
        help="Reuse OUT/tts-utterances.json if present instead of re-running ASR",
    )
    args = ap.parse_args(argv)

    OUT.mkdir(parents=True, exist_ok=True)
    phrases = _phrases()
    assert len(phrases) >= 60, len(phrases)

    # Track 1: ASR-like hyps (primary glossary effect)
    asr_like_rows = [
        {
            "id": p.id,
            "speak": p.speak,
            "ref": p.ref,
            "terms": list(p.terms),
            "hyp": p.asr_like_hyp,
        }
        for p in phrases
    ]
    (OUT / "asr-like-utterances.json").write_text(
        json.dumps(asr_like_rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    asr_like_modes = _score_all_modes(asr_like_rows, hyp_key="hyp", out_prefix="asr-like")

    # Track 2: TTS→ASR (optional honesty check)
    tts_modes: list[dict[str, Any]] | None = None
    tts_wall: float | None = None
    tts_note = "skipped"
    reuse_path = OUT / "tts-utterances.json"
    if args.reuse_tts and reuse_path.is_file():
        tts_rows = json.loads(reuse_path.read_text(encoding="utf-8"))
        for r in tts_rows:
            if "hyp" not in r and "raw_hyp" in r:
                r["hyp"] = r["raw_hyp"]
        tts_modes = _score_all_modes(tts_rows, hyp_key="hyp", out_prefix="tts-asr")
        tts_note = "reused prior tts-utterances.json"
    elif not args.skip_tts:
        tts_rows, tts_wall = _run_tts_asr(phrases)
        (OUT / "tts-utterances.json").write_text(
            json.dumps(tts_rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        tts_modes = _score_all_modes(tts_rows, hyp_key="hyp", out_prefix="tts-asr")
        tts_note = "espeak-ng → gigaam v2_rnnt"
    else:
        tts_note = "skipped via --skip-tts"

    # Explain + suggest on asr-like hyps
    explain_rows = []
    for r in asr_like_rows[:12]:
        final, hits = explain_polish(r["hyp"], glossary_path=MANIFEST, fuzzy=False)
        explain_rows.append(
            {
                "id": r["id"],
                "raw": r["hyp"],
                "final": final,
                "hits": [asdict(h) for h in hits],
            }
        )
    sug_dir = OUT / "suggest-in"
    sug_dir.mkdir(exist_ok=True)
    for r in asr_like_rows:
        (sug_dir / f"{r['id']}.txt").write_text(r["hyp"] + "\n", encoding="utf-8")
    suggestions = suggest_glossary_candidates(
        [sug_dir],
        glossary_path=MANIFEST,
        min_count=2,
        max_candidates=40,
    )

    sova = _sova_gate()
    term_gain = _delta(asr_like_modes, "term_accuracy")
    wer_delta = _delta(asr_like_modes, "wer")
    default_wer = next(m["wer"] for m in asr_like_modes if m["mode"] == "default_glossary")
    packs_wer = next(m["wer"] for m in asr_like_modes if m["mode"] == "packs_exact")
    promote = term_gain >= 0.005 and packs_wer <= default_wer + 1e-9 and bool(sova.get("ok"))
    sova["promote_glossary_default"] = promote

    summary = {
        "n_phrases": len(phrases),
        "phrases_path": str(PHRASES_PATH.relative_to(ROOT)),
        "tracks": {
            "asr_like": {
                "note": "phonetic/loan speak text as post-ASR hyp; primary glossary signal",
                "modes": asr_like_modes,
                "term_accuracy_delta_packs_vs_default": round(term_gain, 4),
                "wer_delta_packs_vs_default": round(wer_delta, 4),
            },
            "tts_asr": {
                "note": tts_note,
                "asr_wall_s": tts_wall,
                "modes": tts_modes,
            },
        },
        "sova_gate": sova,
        "promote_packs_to_default": promote,
        "verdict": (
            "packs improve jargon term-acc without SOVA WER worsen; "
            "product default stays opt-in unless operators flip wiring"
            if promote
            else "keep packs opt-in — no promote"
        ),
        "product_change": False,
        "product_change_reason": (
            "Design keeps expanded packs opt-in (--asr-glossary-file / env); "
            "measurement documents effect without flipping product default."
        ),
    }
    (OUT / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (OUT / "explain-sample.json").write_text(
        json.dumps(explain_rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (OUT / "suggest.json").write_text(
        json.dumps([s.to_dict() for s in suggestions], ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
