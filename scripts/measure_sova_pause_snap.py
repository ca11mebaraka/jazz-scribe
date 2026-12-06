#!/usr/bin/env python3
"""Measure GigaAM pause-snap longform chunking vs fixed 20/0.

Gates (promote only if both hold):
  * sealed SOVA WER (n=80) ≤ 0.052
  * long-form gap (looped concat) shrinks vs default chunk20/ov0

Writes docs/verification/sova-asr-hillclimb-2026-12-05/pause-snap/.
"""

from __future__ import annotations

import argparse
import json
import time
import wave
from pathlib import Path
from typing import Any

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.asr.polish import PolishOptions, polish_asr_text
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.selftest.corpus import load_corpus
from jazz_scribe.selftest.scorer import cer as cer_fn
from jazz_scribe.selftest.scorer import wer as wer_fn

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "verification" / "sova-asr-hillclimb-2026-12-05" / "pause-snap"
SEALED_PIN = 0.052
PAUSE_MS = 400


def _split_sova(*, n_dev: int, n_sealed: int) -> tuple[list[Any], list[Any]]:
    corpus = load_corpus("sova_rudevices")
    utts = [u for u in corpus.utterances if u.audio_wav and u.audio_wav.is_file()]
    n_total = min(len(utts), n_dev + n_sealed)
    step = len(utts) / float(n_total)
    idxs = sorted({min(len(utts) - 1, int(i * step)) for i in range(n_total)})
    picked = [utts[i] for i in idxs]
    picked_sorted = sorted(picked, key=lambda u: u.id)[:n_total]
    mid = min(n_dev, len(picked_sorted))
    return picked_sorted[:mid], picked_sorted[mid : mid + n_sealed]


def _engine(*, chunk_s: float, overlap_s: float, pause_snap_s: float = 0.0):
    cfg = AsrConfig(
        engine="gigaam",
        profile="balanced",
        model="v2_rnnt",
        language="ru",
        vad="energy",
        gigaam_chunk_s=chunk_s,
        gigaam_chunk_overlap_s=overlap_s,
        gigaam_chunk_pause_snap_s=pause_snap_s,
    )
    return build_asr_engine(cfg)


def _transcribe(engine, pcm: bytes, rate: int, polish: PolishOptions) -> str:
    seg = AudioSegment(
        participant_id="speaker_a",
        seq_start=0,
        seq_end=max(0, len(pcm) // 2 - 1),
        sample_rate=rate,
        pcm16_le=pcm,
    )
    return polish_asr_text(engine.transcribe(seg) or "", options=polish)


def _eval_clips(engine, utts: list[Any], polish: PolishOptions) -> dict[str, Any]:
    refs: list[str] = []
    hyps: list[str] = []
    empty = 0
    t0 = time.perf_counter()
    for u in utts:
        with wave.open(str(u.audio_wav), "rb") as wf:
            pcm = wf.readframes(wf.getnframes())
            rate = wf.getframerate()
        hyp = _transcribe(engine, pcm, rate, polish)
        refs.append(u.text)
        hyps.append(hyp)
        if not hyp.strip():
            empty += 1
    ref = " ".join(refs)
    hyp = " ".join(hyps)
    return {
        "n": len(utts),
        "wer": wer_fn(ref, hyp),
        "cer": cer_fn(ref, hyp),
        "empty_hyp": empty,
        "wall_s": round(time.perf_counter() - t0, 2),
    }


def build_looped_concat(
    utts: list[Any], *, target_s: float, pause_ms: int = PAUSE_MS
) -> tuple[bytes, int, str]:
    pause = b"\x00\x00" * int(16_000 * pause_ms / 1000.0)
    parts: list[bytes] = []
    refs: list[str] = []
    rate = 16_000
    t = 0.0
    while t < target_s:
        for u in utts:
            with wave.open(str(u.audio_wav), "rb") as wf:
                pcm = wf.readframes(wf.getnframes())
                rate = wf.getframerate()
                dur = wf.getnframes() / float(rate)
            parts.append(pcm)
            refs.append(u.text)
            t += dur
            parts.append(pause)
            t += pause_ms / 1000.0
            if t >= target_s:
                break
    pcm_out = b"".join(parts[:-1] if parts else b"")
    return pcm_out, rate, " ".join(refs)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-dev", type=int, default=80)
    ap.add_argument("--n-sealed", type=int, default=80)
    ap.add_argument("--target-s", type=float, default=300.0)
    ap.add_argument("--confirm-s", type=float, default=1200.0)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--skip-confirm", action="store_true")
    ap.add_argument("--skip-sealed", action="store_true")
    args = ap.parse_args()
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)

    polish = PolishOptions()
    dev, sealed = _split_sova(n_dev=args.n_dev, n_sealed=args.n_sealed)
    print(f"dev={len(dev)} sealed={len(sealed)}", flush=True)

    candidates = [
        ("chunk20_ov0", 20.0, 0.0, 0.0),
        ("chunk20_ov0_snap075", 20.0, 0.0, 0.75),
        ("chunk20_ov0_snap15", 20.0, 0.0, 1.5),
        ("chunk20_ov05_snap1", 20.0, 0.5, 1.0),
        ("chunk20_ov1_snap075", 20.0, 1.0, 0.75),
    ]

    # --- Sealed short clips (must stay ≤ pin) ---
    sealed_rows: list[dict[str, Any]] = []
    if not args.skip_sealed and sealed:
        for name, cs, ov, snap in candidates:
            # Short clips ignore longform knobs; still measure default + one snap
            # to confirm no accidental regression in factory/config wiring.
            if name not in {"chunk20_ov0", "chunk20_ov0_snap075"}:
                continue
            print(f"== sealed {name}", flush=True)
            eng = _engine(chunk_s=cs, overlap_s=ov, pause_snap_s=snap)
            row = _eval_clips(eng, sealed, polish)
            row.update(
                {
                    "name": name,
                    "chunk_s": cs,
                    "overlap_s": ov,
                    "pause_snap_s": snap,
                    "split": "sealed",
                    "pass_pin": float(row["wer"]) <= SEALED_PIN,
                }
            )
            sealed_rows.append(row)
            print(
                f"   WER={row['wer']:.5f} CER={row['cer']:.5f} "
                f"pass_pin={row['pass_pin']} wall={row['wall_s']}s",
                flush=True,
            )

    # --- Long concat on DEV schedule (same pick as long-gap) ---
    pcm, rate, joined_ref = build_looped_concat(dev, target_s=float(args.target_s))
    duration_s = (len(pcm) // 2) / float(rate)
    print(f"concat duration={duration_s:.1f}s n_dev={len(dev)}", flush=True)

    # Per-clip joined baseline for gap.
    eng0 = _engine(chunk_s=20.0, overlap_s=0.0, pause_snap_s=0.0)
    clip_hyps = []
    for u in dev:
        with wave.open(str(u.audio_wav), "rb") as wf:
            cpcm = wf.readframes(wf.getnframes())
            crate = wf.getframerate()
        clip_hyps.append(_transcribe(eng0, cpcm, crate, polish))
    # Rebuild joined hyp matching loop schedule used in concat.
    by_id = {u.id: h for u, h in zip(dev, clip_hyps, strict=True)}
    # Approximate: one loop of unique hyps is enough for gap denom when target≈300s
    # covers ~1 pass; for fairness re-join by replaying schedule.
    t = 0.0
    joined_parts: list[str] = []
    while t < float(args.target_s):
        for u in dev:
            with wave.open(str(u.audio_wav), "rb") as wf:
                dur = wf.getnframes() / float(wf.getframerate())
            joined_parts.append(by_id[u.id])
            t += dur + PAUSE_MS / 1000.0
            if t >= float(args.target_s):
                break
    per_clip_joined = " ".join(joined_parts)
    per_clip_wer = wer_fn(joined_ref, per_clip_joined)
    per_clip_cer = cer_fn(joined_ref, per_clip_joined)

    long_rows: list[dict[str, Any]] = []
    for name, cs, ov, snap in candidates:
        print(f"== long {name}", flush=True)
        eng = _engine(chunk_s=cs, overlap_s=ov, pause_snap_s=snap)
        t0 = time.perf_counter()
        hyp = _transcribe(eng, pcm, rate, polish)
        row = {
            "name": name,
            "chunk_s": cs,
            "overlap_s": ov,
            "pause_snap_s": snap,
            "wer": wer_fn(joined_ref, hyp),
            "cer": cer_fn(joined_ref, hyp),
            "wall_s": round(time.perf_counter() - t0, 2),
            "hyp_chars": len(hyp),
            "duration_s": round(duration_s, 2),
        }
        row["gap_vs_per_clip"] = round(float(row["wer"]) - float(per_clip_wer), 4)
        long_rows.append(row)
        print(
            f"   WER={row['wer']:.4f} gap={row['gap_vs_per_clip']:+.4f} "
            f"wall={row['wall_s']}s",
            flush=True,
        )

    base = next(r for r in long_rows if r["name"] == "chunk20_ov0")
    # Best among pause-snap / overlap candidates only (not the baseline itself).
    alts = [r for r in long_rows if r["name"] != "chunk20_ov0"]
    best = min(alts, key=lambda r: float(r["wer"])) if alts else base
    gap_shrunk = float(best["gap_vs_per_clip"]) < float(base["gap_vs_per_clip"])
    sealed_ok = True
    sealed_wer = None
    if sealed_rows:
        # Use snap candidate sealed if present, else baseline.
        snap_sealed = next(
            (r for r in sealed_rows if r["name"] == best["name"]),
            next((r for r in sealed_rows if r["name"] == "chunk20_ov0"), None),
        )
        if snap_sealed is None:
            sealed_ok = False
        else:
            sealed_wer = float(snap_sealed["wer"])
            sealed_ok = sealed_wer <= SEALED_PIN

    promote = bool(gap_shrunk and sealed_ok and float(best["wer"]) < float(base["wer"]))

    confirm: dict[str, Any] | None = None
    if promote and not args.skip_confirm:
        print(f"== confirm {best['name']} at {args.confirm_s}s", flush=True)
        pcm2, rate2, ref2 = build_looped_concat(dev, target_s=float(args.confirm_s))
        h_base = _transcribe(_engine(chunk_s=20.0, overlap_s=0.0), pcm2, rate2, polish)
        h_best = _transcribe(
            _engine(
                chunk_s=float(best["chunk_s"]),
                overlap_s=float(best["overlap_s"]),
                pause_snap_s=float(best["pause_snap_s"]),
            ),
            pcm2,
            rate2,
            polish,
        )
        w_base = wer_fn(ref2, h_base)
        w_best = wer_fn(ref2, h_best)
        confirm = {
            "target_s": args.confirm_s,
            "duration_s": (len(pcm2) // 2) / float(rate2),
            "chunk20_ov0_wer": w_base,
            f"{best['name']}_wer": w_best,
            "delta": round(w_best - w_base, 4),
            "promote": w_best < w_base,
        }
        print(f"   confirm={confirm}", flush=True)
        if not confirm["promote"]:
            promote = False

    report = {
        "sealed_pin": SEALED_PIN,
        "n_dev": len(dev),
        "n_sealed": len(sealed),
        "duration_s": round(duration_s, 2),
        "per_clip_joined_wer": per_clip_wer,
        "per_clip_joined_cer": per_clip_cer,
        "sealed": sealed_rows,
        "long_sweep": long_rows,
        "baseline_long": base,
        "best_alt": best,
        "gap_shrunk": gap_shrunk,
        "sealed_ok": sealed_ok,
        "sealed_wer": sealed_wer,
        "promote": promote,
        "confirm": confirm,
        "verdict": (
            f"PROMOTE {best['name']}: long WER {best['wer']:.4f} "
            f"(base {base['wer']:.4f}), sealed {sealed_wer}"
            if promote
            else (
                f"NO PROMOTE — best alt {best['name']} WER={best['wer']:.4f} "
                f"vs base {base['wer']:.4f}; gap_shrunk={gap_shrunk}; "
                f"sealed_ok={sealed_ok} sealed_wer={sealed_wer}"
            )
        ),
    }
    (out / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
