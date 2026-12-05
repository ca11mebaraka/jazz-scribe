#!/usr/bin/env python3
"""Measure GigaAM longform chunking on concatenated SOVA WAVs (>25 s).

Builds deterministic concats from the expanded SOVA cache (core-first),
transcribes with configurable chunk/overlap, scores WER/CER/RTF/RSS.
"""

from __future__ import annotations

import argparse
import json
import resource
import time
import wave
from pathlib import Path
from typing import Any

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.asr.polish import PolishOptions, polish_asr_text
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.selftest.external_corpora import (
    SOVA_CORPUS_ID,
    default_manifest_path,
    external_audio_path_for,
    load_manifest,
)
from jazz_scribe.selftest.scorer import cer, wer

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "verification" / "sova-asr-hillclimb-2026-12-05" / "longform"


def _rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def _concat_wavs(paths: list[Path], out_path: Path) -> float:
    if not paths:
        raise ValueError("no wav paths to concat")
    with wave.open(str(paths[0]), "rb") as first:
        rate = first.getframerate()
        assert first.getnchannels() == 1 and first.getsampwidth() == 2
    frames = 0
    with wave.open(str(out_path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        for p in paths:
            with wave.open(str(p), "rb") as wf:
                assert wf.getnchannels() == 1 and wf.getsampwidth() == 2
                assert wf.getframerate() == rate
                data = wf.readframes(wf.getnframes())
                out.writeframes(data)
                frames += len(data) // 2
    return frames / float(rate)


def _build_concat(
    *,
    target_s: float,
    label: str,
    out_dir: Path,
) -> tuple[Path, str, float, list[str]]:
    manifest = load_manifest(default_manifest_path(ROOT))
    # Prefer core short clips first for continuity with prior longform runs.
    entries = sorted(manifest["entries"], key=lambda e: int(e["row_index"]))
    core = [e for e in entries if "core" in (e.get("tags") or [])]
    rest = [e for e in entries if "core" not in (e.get("tags") or [])]
    ordered = core + rest
    paths: list[Path] = []
    texts: list[str] = []
    ids: list[str] = []
    dur = 0.0
    for e in ordered:
        p = external_audio_path_for(SOVA_CORPUS_ID, str(e["id"]))
        assert p is not None and p.is_file(), f"missing audio {e['id']}"
        paths.append(p)
        texts.append(str(e["text"]))
        ids.append(str(e["id"]))
        dur += float(e["duration_s"])
        if dur >= target_s:
            break
    out_dir.mkdir(parents=True, exist_ok=True)
    wav_path = out_dir / f"concat-{label}.wav"
    actual = _concat_wavs(paths, wav_path)
    ref = " ".join(texts)
    meta = {
        "label": label,
        "target_s": target_s,
        "actual_s": round(actual, 3),
        "n_clips": len(ids),
        "ids": ids,
        "ref": ref,
        "wav": str(wav_path),
    }
    (out_dir / f"concat-{label}.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return wav_path, ref, actual, ids


def _transcribe_file(cfg: AsrConfig, wav_path: Path, polish: PolishOptions) -> tuple[str, float]:
    engine = build_asr_engine(cfg)
    with wave.open(str(wav_path), "rb") as wf:
        pcm = wf.readframes(wf.getnframes())
        rate = wf.getframerate()
    seg = AudioSegment(
        participant_id="speaker_a",
        seq_start=0,
        seq_end=max(0, len(pcm) // 2 - 1),
        sample_rate=rate,
        pcm16_le=pcm,
    )
    t0 = time.perf_counter()
    raw = engine.transcribe(seg)
    asr_s = time.perf_counter() - t0
    text = polish_asr_text(raw, options=polish)
    return text, asr_s


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--targets", default="60,120", help="Comma-separated target seconds")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    polish = PolishOptions(enabled=True)

    configs: list[tuple[str, AsrConfig]] = [
        (
            "gigaam-chunk20-overlap0",
            AsrConfig(
                engine="gigaam",
                model="v2_rnnt",
                vad="energy",
                gigaam_chunk_s=20.0,
                gigaam_chunk_overlap_s=0.0,
            ),
        ),
        (
            "gigaam-chunk25-overlap2",
            AsrConfig(
                engine="gigaam",
                model="v2_rnnt",
                vad="energy",
                gigaam_chunk_s=25.0,
                gigaam_chunk_overlap_s=2.0,
            ),
        ),
        (
            "gigaam-chunk25-overlap5",
            AsrConfig(
                engine="gigaam",
                model="v2_rnnt",
                vad="energy",
                gigaam_chunk_s=25.0,
                gigaam_chunk_overlap_s=5.0,
            ),
        ),
        (
            "gigaam-v2-ctc-chunk20",
            AsrConfig(
                engine="gigaam",
                model="v2_ctc",
                vad="energy",
                gigaam_chunk_s=20.0,
                gigaam_chunk_overlap_s=0.0,
            ),
        ),
    ]

    rows: list[dict[str, Any]] = []
    for target in [float(x) for x in args.targets.split(",") if x.strip()]:
        label = f"{int(target)}s"
        wav_path, ref, actual, ids = _build_concat(target_s=target, label=label, out_dir=OUT)
        for name, cfg in configs:
            rss0 = _rss_mb()
            hyp, asr_s = _transcribe_file(cfg, wav_path, polish)
            row = {
                "name": f"long-{label}-{name}",
                "target_s": target,
                "audio_seconds": round(actual, 3),
                "n_clips": len(ids),
                "engine": cfg.engine,
                "model": cfg.model,
                "gigaam_chunk_s": cfg.gigaam_chunk_s,
                "gigaam_chunk_overlap_s": cfg.gigaam_chunk_overlap_s,
                "wer": round(wer(ref, hyp), 4),
                "cer": round(cer(ref, hyp), 4),
                "rtf": round(asr_s / actual, 4) if actual else None,
                "asr_seconds": round(asr_s, 3),
                "peak_rss_mb": round(_rss_mb(), 1),
                "rss_delta_mb": round(_rss_mb() - rss0, 1),
                "hyp": hyp,
                "ref_head": ref[:200],
            }
            rows.append(row)
            (OUT / f"{row['name']}.json").write_text(
                json.dumps(row, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            print(
                f"[{row['name']}] WER={row['wer']} CER={row['cer']} RTF={row['rtf']} "
                f"RSS={row['peak_rss_mb']}",
                flush=True,
            )

    summary = {
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "rows": rows,
    }
    (OUT / "long-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Wrote {OUT / 'long-summary.json'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
