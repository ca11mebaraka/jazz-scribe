#!/usr/bin/env python3
"""Diagnose SOVA long-concat WER gap vs per-clip (+chunk / VAD / joint edits).

Builds a looped SOVA concat with known pause joints, then:
  * per-clip WER vs long-file WER (default chunk 20/0)
  * chunk/overlap sweep: 15/1, 20/0, 20/2, 30/0
  * VAD energy segmentation of the long stream vs fixed chunks
  * token edit ops (del/ins/sub) classified near vs far from joints

Writes docs/verification/sova-asr-hillclimb-2026-12-05/long-gap/.
"""

from __future__ import annotations

import argparse
import array
import json
import math
import time
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.asr.gigaam_engine import GigaAMEngine, stitch_chunk_texts
from jazz_scribe.asr.polish import PolishOptions, polish_asr_text
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.selftest.corpus import load_corpus
from jazz_scribe.selftest.normalize import tokenize
from jazz_scribe.selftest.scorer import cer as cer_fn
from jazz_scribe.selftest.scorer import wer as wer_fn

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "verification" / "sova-asr-hillclimb-2026-12-05" / "long-gap"
MIN_PROMOTE_PP = 0.005


@dataclass(frozen=True)
class Joint:
    t_s: float
    after_id: str
    loop: int


@dataclass(frozen=True)
class EditOp:
    op: str  # eq | sub | del | ins
    ref_i: int
    hyp_i: int
    ref_tok: str | None
    hyp_tok: str | None


def _pick_dev(n: int) -> list[Any]:
    corpus = load_corpus("sova_rudevices")
    utts = [u for u in corpus.utterances if u.audio_wav and u.audio_wav.is_file()]
    step = len(utts) / float(min(n, len(utts)))
    idxs = sorted({min(len(utts) - 1, int(i * step)) for i in range(min(n, len(utts)))})
    picked = [utts[i] for i in idxs]
    return sorted(picked, key=lambda u: u.id)[:n]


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


def _ungated_engine(
    *, chunk_s: float, overlap_s: float, pause_snap_s: float = 0.0
) -> GigaAMEngine:
    """Direct GigaAM (no outer EnergyVad) for already-cut speech spans."""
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
    return GigaAMEngine(cfg)


def _transcribe(engine, pcm: bytes, rate: int, polish: PolishOptions) -> str:
    seg = AudioSegment(
        participant_id="speaker_a",
        seq_start=0,
        seq_end=max(0, len(pcm) // 2 - 1),
        sample_rate=rate,
        pcm16_le=pcm,
    )
    return polish_asr_text(engine.transcribe(seg) or "", options=polish)


def align_ops(ref_toks: list[str], hyp_toks: list[str]) -> list[EditOp]:
    """Backtrace Levenshtein into eq/sub/del/ins ops."""
    n, m = len(ref_toks), len(hyp_toks)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        dp[i][0] = i
    for j in range(1, m + 1):
        dp[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cost = 0 if ref_toks[i - 1] == hyp_toks[j - 1] else 1
            dp[i][j] = min(
                dp[i - 1][j] + 1,
                dp[i][j - 1] + 1,
                dp[i - 1][j - 1] + cost,
            )
    ops: list[EditOp] = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and ref_toks[i - 1] == hyp_toks[j - 1] and dp[i][j] == dp[i - 1][j - 1]:
            ops.append(EditOp("eq", i - 1, j - 1, ref_toks[i - 1], hyp_toks[j - 1]))
            i, j = i - 1, j - 1
        elif (
            i > 0
            and j > 0
            and dp[i][j] == dp[i - 1][j - 1] + 1
            and ref_toks[i - 1] != hyp_toks[j - 1]
        ):
            ops.append(EditOp("sub", i - 1, j - 1, ref_toks[i - 1], hyp_toks[j - 1]))
            i, j = i - 1, j - 1
        elif i > 0 and dp[i][j] == dp[i - 1][j] + 1:
            ops.append(EditOp("del", i - 1, j, ref_toks[i - 1], None))
            i -= 1
        else:
            ops.append(EditOp("ins", i, j - 1, None, hyp_toks[j - 1]))
            j -= 1
    ops.reverse()
    return ops


def _frame_rms(pcm: bytes, rate: int, frame_ms: float = 30.0) -> list[float]:
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) - (len(pcm) % 2)])
    frame = max(1, int(rate * frame_ms / 1000.0))
    out: list[float] = []
    for i in range(0, len(samples), frame):
        chunk = samples[i : i + frame]
        if not chunk:
            continue
        acc = sum((s / 32768.0) ** 2 for s in chunk)
        out.append(math.sqrt(acc / len(chunk)))
    return out


def vad_speech_spans(
    pcm: bytes,
    rate: int,
    *,
    rms_threshold: float = 0.01,
    min_speech_ms: int = 200,
    pad_ms: int = 80,
) -> list[tuple[int, int]]:
    """Return (start_sample, end_sample) speech spans via frame energy."""
    frame_ms = 30.0
    rms = _frame_rms(pcm, rate, frame_ms=frame_ms)
    frame = max(1, int(rate * frame_ms / 1000.0))
    min_frames = max(1, int(min_speech_ms / frame_ms))
    pad = int(rate * pad_ms / 1000.0)
    spans: list[tuple[int, int]] = []
    i = 0
    n = len(rms)
    while i < n:
        if rms[i] < rms_threshold:
            i += 1
            continue
        j = i
        while j < n and rms[j] >= rms_threshold:
            j += 1
        if j - i >= min_frames:
            start = max(0, i * frame - pad)
            end = min(len(pcm) // 2, j * frame + pad)
            spans.append((start, end))
        i = j
    return spans


def build_looped_concat(
    utts: list[Any],
    *,
    target_s: float,
    pause_ms: int = 400,
) -> tuple[bytes, int, str, list[Joint], list[dict[str, Any]]]:
    rate = 16_000
    pause = b"\x00\x00" * int(rate * pause_ms / 1000.0)
    parts: list[bytes] = []
    refs: list[str] = []
    joints: list[Joint] = []
    meta: list[dict[str, Any]] = []
    t = 0.0
    loop = 0
    while t < target_s:
        loop += 1
        for u in utts:
            with wave.open(str(u.audio_wav), "rb") as wf:
                pcm = wf.readframes(wf.getnframes())
                rate = wf.getframerate()
                dur = wf.getnframes() / float(rate)
            parts.append(pcm)
            refs.append(u.text)
            meta.append({"id": u.id, "loop": loop, "t0": round(t, 3), "dur": round(dur, 3)})
            t += dur
            parts.append(pause)
            joints.append(Joint(t_s=t, after_id=u.id, loop=loop))
            t += pause_ms / 1000.0
            if t >= target_s:
                break
    pcm_out = b"".join(parts[:-1] if parts else b"")
    return pcm_out, rate, " ".join(refs), joints, meta


def _ref_token_times(meta: list[dict[str, Any]], utts: list[Any]) -> list[float]:
    """Approximate mid-time of each reference token from clip schedule."""
    by_id = {u.id: u for u in utts}
    times: list[float] = []
    for m in meta:
        u = by_id[m["id"]]
        toks = tokenize(u.text)
        if not toks:
            continue
        # Spread tokens evenly across clip duration.
        for k, _tok in enumerate(toks):
            frac = (k + 0.5) / len(toks)
            times.append(float(m["t0"]) + frac * float(m["dur"]))
    return times


def classify_edits_near_joints(
    ops: list[EditOp],
    ref_times: list[float],
    joints: list[Joint],
    *,
    window_s: float = 0.75,
) -> dict[str, Any]:
    joint_ts = [j.t_s for j in joints]
    counts = {"del": 0, "ins": 0, "sub": 0, "eq": 0}
    near = {"del": 0, "ins": 0, "sub": 0}
    far = {"del": 0, "ins": 0, "sub": 0}
    near_examples: list[dict[str, Any]] = []
    for op in ops:
        counts[op.op] = counts.get(op.op, 0) + 1
        if op.op == "eq":
            continue
        # Position: use ref index for del/sub; hyp-adjacent for ins via nearby ref.
        if op.op == "ins":
            ri = min(max(op.ref_i, 0), max(0, len(ref_times) - 1))
        else:
            ri = op.ref_i
        t = ref_times[ri] if 0 <= ri < len(ref_times) else None
        is_near = False
        if t is not None and joint_ts:
            is_near = min(abs(t - jt) for jt in joint_ts) <= window_s
        bucket = near if is_near else far
        bucket[op.op] = bucket.get(op.op, 0) + 1
        if is_near and len(near_examples) < 24:
            near_examples.append(
                {
                    "op": op.op,
                    "t_s": round(t, 3) if t is not None else None,
                    "ref": op.ref_tok,
                    "hyp": op.hyp_tok,
                }
            )
    err_total = counts["del"] + counts["ins"] + counts["sub"]
    near_total = near["del"] + near["ins"] + near["sub"]
    return {
        "counts": counts,
        "near_joint": near,
        "far_joint": far,
        "near_joint_share": (near_total / err_total) if err_total else 0.0,
        "window_s": window_s,
        "near_examples": near_examples,
    }


def run_vad_path(pcm: bytes, rate: int, polish: PolishOptions) -> dict[str, Any]:
    """Energy-VAD cut long stream into spans; ASR each; stitch texts."""
    engine = _ungated_engine(chunk_s=20.0, overlap_s=0.0)
    spans = vad_speech_spans(pcm, rate)
    t0 = time.perf_counter()
    parts: list[str] = []
    for start, end in spans:
        chunk = pcm[start * 2 : end * 2]
        if len(chunk) < rate:  # <0.5s
            continue
        # Short spans use single-shot; long spans still chunk internally.
        text = _transcribe(engine, chunk, rate, polish)
        if text:
            parts.append(text)
    hyp = stitch_chunk_texts(parts)
    return {
        "mode": "vad_spans",
        "n_spans": len(spans),
        "n_nonempty": len(parts),
        "hyp": hyp,
        "wall_s": round(time.perf_counter() - t0, 2),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-dev", type=int, default=80)
    ap.add_argument("--target-s", type=float, default=300.0, help="Long-concat target seconds")
    ap.add_argument("--confirm-s", type=float, default=600.0, help="Confirm winner length")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--skip-confirm", action="store_true")
    args = ap.parse_args()
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)

    utts = _pick_dev(args.n_dev)
    polish = PolishOptions()
    pcm, rate, joined_ref, joints, meta = build_looped_concat(utts, target_s=float(args.target_s))
    duration_s = (len(pcm) // 2) / float(rate)
    print(f"concat duration={duration_s:.1f}s joints={len(joints)} n_dev={len(utts)}", flush=True)

    # Per-clip baseline (unique first-pass).
    eng0 = _engine(chunk_s=20.0, overlap_s=0.0)
    clip_hyps: list[str] = []
    for u in utts:
        with wave.open(str(u.audio_wav), "rb") as wf:
            cpcm = wf.readframes(wf.getnframes())
            crate = wf.getframerate()
        clip_hyps.append(_transcribe(eng0, cpcm, crate, polish))
    # Build per-clip joined hyp matching meta schedule.
    by_id_hyp = {u.id: h for u, h in zip(utts, clip_hyps, strict=True)}
    per_clip_joined = " ".join(by_id_hyp[m["id"]] for m in meta)
    per_clip_wer = wer_fn(joined_ref, per_clip_joined)
    per_clip_cer = cer_fn(joined_ref, per_clip_joined)
    # Also micro-WER on unique clips (report parity with prior).
    unique_ref = " ".join(u.text for u in utts)
    unique_hyp = " ".join(clip_hyps)
    unique_wer = wer_fn(unique_ref, unique_hyp)

    configs = [
        ("chunk15_ov1", 15.0, 1.0, 0.0),
        ("chunk20_ov0", 20.0, 0.0, 0.0),
        ("chunk20_ov2", 20.0, 2.0, 0.0),
        ("chunk30_ov0", 30.0, 0.0, 0.0),
        # Pause-snap candidates (VAD quiet-frame cuts near nominal boundary).
        ("chunk20_ov0_snap075", 20.0, 0.0, 0.75),
        ("chunk20_ov0_snap15", 20.0, 0.0, 1.5),
        ("chunk20_ov1_snap075", 20.0, 1.0, 0.75),
        ("chunk20_ov05_snap1", 20.0, 0.5, 1.0),
    ]
    sweep: list[dict[str, Any]] = []
    hyps: dict[str, str] = {}
    for name, cs, ov, snap in configs:
        print(f"== {name}", flush=True)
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
        }
        sweep.append(row)
        hyps[name] = hyp
        print(f"   WER={row['wer']:.4f} CER={row['cer']:.4f} wall={row['wall_s']}s", flush=True)

    print("== vad_spans", flush=True)
    vad_row = run_vad_path(pcm, rate, polish)
    vad_row["wer"] = wer_fn(joined_ref, vad_row["hyp"])
    vad_row["cer"] = cer_fn(joined_ref, vad_row["hyp"])
    print(
        f"   spans={vad_row['n_spans']} WER={vad_row['wer']:.4f} wall={vad_row['wall_s']}s",
        flush=True,
    )

    # Joint edit analysis on default 20/0 long hyp vs joined ref.
    ref_toks = tokenize(joined_ref)
    hyp_toks = tokenize(hyps["chunk20_ov0"])
    ops = align_ops(ref_toks, hyp_toks)
    ref_times = _ref_token_times(meta, utts)
    joint_stats = classify_edits_near_joints(ops, ref_times, joints)

    # Boundary token-hit vs per-clip (same as robustness probe).
    long_toks = set(hyp_toks)
    low_hit = []
    for u, h in zip(utts, clip_hyps, strict=True):
        toks = [t for t in tokenize(h) if len(t) > 3]
        if not toks:
            continue
        hit = sum(1 for t in toks if t in long_toks) / len(toks)
        if hit < 0.5:
            low_hit.append({"id": u.id, "hit": round(hit, 3), "clip_hyp": h})

    base_long = next(r for r in sweep if r["name"] == "chunk20_ov0")
    best = min(sweep, key=lambda r: float(r["wer"]))
    delta_vs_base = float(best["wer"]) - float(base_long["wer"])
    promote_candidate = best["name"] != "chunk20_ov0" and delta_vs_base <= -MIN_PROMOTE_PP

    confirm: dict[str, Any] | None = None
    if promote_candidate and not args.skip_confirm:
        print(
            f"== confirm {best['name']} vs chunk20_ov0 at {args.confirm_s}s",
            flush=True,
        )
        pcm2, rate2, ref2, _j2, _m2 = build_looped_concat(utts, target_s=float(args.confirm_s))
        b_cs, b_ov, b_snap = next(c[1:] for c in configs if c[0] == best["name"])
        h_base = _transcribe(_engine(chunk_s=20.0, overlap_s=0.0), pcm2, rate2, polish)
        h_best = _transcribe(
            _engine(chunk_s=b_cs, overlap_s=b_ov, pause_snap_s=b_snap),
            pcm2,
            rate2,
            polish,
        )
        confirm = {
            "target_s": args.confirm_s,
            "duration_s": (len(pcm2) // 2) / float(rate2),
            "chunk20_ov0_wer": wer_fn(ref2, h_base),
            f"{best['name']}_wer": wer_fn(ref2, h_best),
            "delta": round(wer_fn(ref2, h_best) - wer_fn(ref2, h_base), 4),
            "promote": (wer_fn(ref2, h_best) - wer_fn(ref2, h_base)) <= -MIN_PROMOTE_PP,
        }
        print(f"   confirm={confirm}", flush=True)

    report = {
        "duration_s": round(duration_s, 2),
        "n_dev": len(utts),
        "n_joints": len(joints),
        "pause_ms": 400,
        "unique_clip_wer": unique_wer,
        "per_clip_joined_wer": per_clip_wer,
        "per_clip_joined_cer": per_clip_cer,
        "long_default_wer": base_long["wer"],
        "delta_long_minus_per_clip_joined": round(float(base_long["wer"]) - float(per_clip_wer), 4),
        "chunk_sweep": sweep,
        "vad_spans": {k: v for k, v in vad_row.items() if k != "hyp"},
        "vad_vs_chunk20_delta": round(float(vad_row["wer"]) - float(base_long["wer"]), 4),
        "joint_edits": joint_stats,
        "boundary_low_hit_n": len(low_hit),
        "boundary_low_hit": low_hit[:12],
        "best_chunk": best,
        "promote_candidate": promote_candidate,
        "confirm": confirm,
        "verdict": (
            f"promote {best['name']}"
            if confirm and confirm.get("promote")
            else (
                "no product change — chunk alternatives do not clear 0.5pp on confirm"
                if promote_candidate
                else "no product change — default chunk20/ov0 best or <0.5pp"
            )
        ),
    }
    (out / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    # Keep hyp sidecars lean
    (out / "hyps_meta.json").write_text(
        json.dumps(
            {
                "ref_chars": len(joined_ref),
                "hyp_chars": {k: len(v) for k, v in hyps.items()},
                "vad_hyp_chars": len(vad_row["hyp"]),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    summary = {k: report[k] for k in report if k != "joint_edits"}
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print("joint_edits", json.dumps(joint_stats, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
