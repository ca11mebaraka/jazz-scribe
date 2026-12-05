#!/usr/bin/env python3
"""SOVA channel-robustness + cheap-lever + long-concat measurement.

Protocol (SAV-72 night wave):
  * curves on stratified SOVA subset n>=80 (dev)
  * cheap levers tuned only on worst-dev conditions; sealed slice confirms
  * long concat >=20 min (loop clips) for joint/chunk stability + RSS drift
  * product defaults unchanged unless sealed gain >= 0.5 pp WER and clean
    regression is 0

Writes docs/verification/sova-asr-hillclimb-2026-12-05/robustness/.
"""

from __future__ import annotations

import argparse
import json
import resource
import time
import wave
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.asr.factory import GatedAsrEngine
from jazz_scribe.asr.polish import PolishOptions, polish_asr_text
from jazz_scribe.audio_path import (
    DegradationSpec,
    SoftPreprocessOptions,
    degrade_pcm,
    soft_preprocess_pcm,
)
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.selftest.corpus import load_corpus
from jazz_scribe.selftest.scorer import (
    HypothesisUtterance,
    ReferenceUtterance,
    score_transcript,
)
from jazz_scribe.selftest.scorer import cer as cer_fn
from jazz_scribe.selftest.scorer import wer as wer_fn
from jazz_scribe.vad import EnergyVad

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "verification" / "sova-asr-hillclimb-2026-12-05" / "robustness"

# Promote gate: sealed absolute WER improvement must be at least this.
MIN_PROMOTE_PP = 0.005


def _rss_mb() -> float:
    # Linux ru_maxrss is KiB; macOS is bytes — cloud agents are Linux.
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def _channel_conditions() -> list[tuple[str, DegradationSpec]]:
    """Requested channel set (+ clean baseline)."""
    return [
        ("clean", DegradationSpec(skip_final_normalize=True)),
        ("white_snr20", DegradationSpec(snr_db=20.0, noise_color="white", seed=11)),
        ("white_snr10", DegradationSpec(snr_db=10.0, noise_color="white", seed=12)),
        ("pink_snr20", DegradationSpec(snr_db=20.0, noise_color="pink", seed=21)),
        ("pink_snr10", DegradationSpec(snr_db=10.0, noise_color="pink", seed=22)),
        ("reverb_rt04", DegradationSpec(reverb_rt60_s=0.4, seed=31)),
        ("reverb_rt07", DegradationSpec(reverb_rt60_s=0.7, seed=32)),
        ("telephony_8k", DegradationSpec(telephony_8k=True, seed=41)),
        ("opus_24k", DegradationSpec(opus_bitrate_kbps=24, seed=52)),
        ("opus_16k", DegradationSpec(opus_bitrate_kbps=16, seed=53)),
    ]


def _split_sova(*, n_dev: int, n_sealed: int) -> tuple[list[Any], list[Any]]:
    corpus = load_corpus("sova_rudevices")
    utts = [u for u in corpus.utterances if u.audio_wav and u.audio_wav.is_file()]
    if not utts:
        raise SystemExit("sova_rudevices has no on-disk WAVs — run evals fetch-corpus sova")
    # Even spacing → stable stratified pick; sealed = complement of first pass.
    n_total = min(len(utts), n_dev + n_sealed)
    step = len(utts) / float(n_total)
    idxs = sorted({min(len(utts) - 1, int(i * step)) for i in range(n_total)})
    while len(idxs) < n_total:
        for i in range(len(utts)):
            if i not in idxs:
                idxs.append(i)
            if len(idxs) >= n_total:
                break
    picked = [utts[i] for i in idxs[:n_total]]
    # Deterministic half/half by id sort after stratified pick.
    picked_sorted = sorted(picked, key=lambda u: u.id)
    mid = min(n_dev, len(picked_sorted))
    dev = picked_sorted[:mid]
    sealed = picked_sorted[mid : mid + n_sealed]
    if len(dev) < n_dev:
        raise SystemExit(f"need n_dev>={n_dev}, got {len(dev)}")
    return dev, sealed


def _engine(name: str, *, vad_rms: float | None = None):
    if name == "gigaam":
        cfg = AsrConfig(
            engine="gigaam", profile="balanced", model="v2_rnnt", language="ru", vad="energy"
        )
        eng = build_asr_engine(cfg)
    elif name == "faster_whisper":
        cfg = AsrConfig(
            engine="faster_whisper",
            profile="balanced",
            model="medium",
            language="ru",
            vad="energy",
        )
        eng = build_asr_engine(cfg)
    else:
        raise ValueError(name)
    if vad_rms is not None:
        inner = getattr(eng, "_inner", eng)
        eng = GatedAsrEngine(inner, EnergyVad(rms_threshold=float(vad_rms), min_speech_ms=200))
    return eng


def _transcribe_pcm(engine, pcm: bytes, rate: int, polish: PolishOptions) -> str:
    seg = AudioSegment(
        participant_id="speaker_a",
        seq_start=0,
        seq_end=max(0, len(pcm) // 2 - 1),
        sample_rate=rate,
        pcm16_le=pcm,
    )
    raw = engine.transcribe(seg)
    return polish_asr_text(raw or "", options=polish)


def _score(utts: list[Any], hyps: list[str]) -> dict[str, Any]:
    refs = [ReferenceUtterance(id=u.id, text=u.text, speaker=u.speaker) for u in utts]
    hyp_rows = [
        HypothesisUtterance(text=h, participant_id=u.speaker, participant_name=None)
        for u, h in zip(utts, hyps, strict=True)
    ]
    result = score_transcript(refs, hyp_rows, speaker_map={u.speaker: u.speaker for u in utts})
    empty = sum(1 for h in hyps if not str(h or "").strip())
    return {
        "wer": result.wer,
        "cer": result.cer,
        "n": len(utts),
        "empty_hyp": empty,
        "utterances": [
            {
                "ref_id": s.ref_id,
                "ref_text": s.ref_text,
                "hyp_text": s.hyp_text,
                "wer": s.wer,
                "cer": s.cer,
                "aligned": s.aligned,
            }
            for s in result.utterances
        ],
    }


def run_condition(
    *,
    engine_name: str,
    condition: str,
    spec: DegradationSpec,
    utts: list[Any],
    polish: PolishOptions,
    preprocess: SoftPreprocessOptions | None = None,
    vad_rms: float | None = None,
    split: str = "dev",
) -> dict[str, Any]:
    engine = _engine(engine_name, vad_rms=vad_rms)
    hyps: list[str] = []
    t0 = time.perf_counter()
    rss0 = _rss_mb()
    for i, u in enumerate(utts):
        with wave.open(str(u.audio_wav), "rb") as wf:
            pcm = wf.readframes(wf.getnframes())
            rate = wf.getframerate()
        deg_spec = replace(spec, seed=int(spec.seed) + i)
        pcm2, rate2 = degrade_pcm(pcm, rate, deg_spec)
        if preprocess is not None:
            pcm2 = soft_preprocess_pcm(pcm2, rate2, preprocess)
        hyps.append(_transcribe_pcm(engine, pcm2, rate2, polish))
    scored = _score(utts, hyps)
    scored.update(
        {
            "engine": engine_name,
            "condition": condition,
            "split": split,
            "wall_s": round(time.perf_counter() - t0, 2),
            "rss_mb_start": round(rss0, 1),
            "rss_mb_peak": round(_rss_mb(), 1),
            "preprocess": asdict(preprocess) if preprocess else None,
            "vad_rms": vad_rms,
            "degrade": {
                k: getattr(spec, k)
                for k in (
                    "snr_db",
                    "noise_color",
                    "reverb_rt60_s",
                    "telephony_8k",
                    "opus_bitrate_kbps",
                    "hard_clip_threshold",
                    "gain",
                    "skip_final_normalize",
                )
            },
        }
    )
    return scored


def run_long_concat(
    *,
    engine_name: str,
    utts: list[Any],
    polish: PolishOptions,
    pause_ms: int = 400,
    target_s: float = 20 * 60,
) -> dict[str, Any]:
    """Loop SOVA clips with pauses until audio length >= target_s (~20 min)."""
    engine = _engine(engine_name)
    rate = 16_000
    pause = b"\x00\x00" * int(rate * pause_ms / 1000.0)
    pcm_parts: list[bytes] = []
    clip_meta: list[dict[str, Any]] = []
    duration_s = 0.0
    loop = 0
    # Per unique clip hyp once (first occurrence) for boundary probe vs long hyp.
    first_pass_hyps: dict[str, str] = {}
    rss_samples: list[dict[str, float]] = [{"t_s": 0.0, "rss_mb": _rss_mb()}]
    t0 = time.perf_counter()

    while duration_s < target_s:
        loop += 1
        for u in utts:
            with wave.open(str(u.audio_wav), "rb") as wf:
                pcm = wf.readframes(wf.getnframes())
                rate = wf.getframerate()
                clip_s = wf.getnframes() / float(rate)
            if u.id not in first_pass_hyps:
                first_pass_hyps[u.id] = _transcribe_pcm(engine, pcm, rate, polish)
            pcm_parts.append(pcm)
            pcm_parts.append(pause)
            duration_s += clip_s + pause_ms / 1000.0
            clip_meta.append({"id": u.id, "loop": loop, "dur_s": round(clip_s, 3)})
            if duration_s >= target_s:
                break
        rss_samples.append({"t_s": round(duration_s, 1), "rss_mb": round(_rss_mb(), 1)})

    long_pcm = b"".join(pcm_parts[:-1] if pcm_parts else b"")
    # Chunked long decode: feed as one AudioSegment (engine internal chunking).
    long_hyp = _transcribe_pcm(engine, long_pcm, rate, polish)
    rss_samples.append({"t_s": round(duration_s, 1), "rss_mb": round(_rss_mb(), 1)})

    # Reference: repeat texts matching loop schedule.
    ref_parts: list[str] = []
    for m in clip_meta:
        u = next(x for x in utts if x.id == m["id"])
        ref_parts.append(u.text)
    joined_ref = " ".join(ref_parts)
    long_wer = wer_fn(joined_ref, long_hyp)
    long_cer = cer_fn(joined_ref, long_hyp)

    # Boundary: clip tokens from first-pass hyp should mostly appear in long hyp.
    long_toks = set(long_hyp.lower().split())
    missing_boundary: list[dict[str, Any]] = []
    for uid, h in first_pass_hyps.items():
        toks = [t for t in h.lower().split() if len(t) > 3]
        if not toks:
            continue
        hit = sum(1 for t in toks if t in long_toks) / len(toks)
        if hit < 0.5:
            missing_boundary.append({"ref_id": uid, "clip_hyp": h, "token_hit": round(hit, 3)})

    per_clip_hyps = [first_pass_hyps[u.id] for u in utts if u.id in first_pass_hyps]
    per_clip_utts = [u for u in utts if u.id in first_pass_hyps]
    per_clip = _score(per_clip_utts, per_clip_hyps) if per_clip_utts else {"wer": None, "cer": None}

    rss0 = float(rss_samples[0]["rss_mb"])
    rss_peak = max(float(s["rss_mb"]) for s in rss_samples)
    return {
        "engine": engine_name,
        "n_unique_clips": len(first_pass_hyps),
        "n_concat_slots": len(clip_meta),
        "loops": loop,
        "pause_ms": pause_ms,
        "target_s": target_s,
        "duration_s": round(duration_s, 2),
        "per_clip_wer": per_clip.get("wer"),
        "per_clip_cer": per_clip.get("cer"),
        "long_wer": long_wer,
        "long_cer": long_cer,
        "delta_wer_long_minus_clips": (
            None
            if per_clip.get("wer") is None
            else round(float(long_wer) - float(per_clip["wer"]), 4)
        ),
        "boundary_low_hit": missing_boundary[:20],
        "boundary_low_hit_n": len(missing_boundary),
        "rss_mb_start": round(rss0, 1),
        "rss_mb_peak": round(rss_peak, 1),
        "rss_delta_mb": round(rss_peak - rss0, 1),
        "rss_samples": rss_samples,
        "wall_s": round(time.perf_counter() - t0, 2),
        "long_hyp_chars": len(long_hyp),
        "joined_ref_chars": len(joined_ref),
    }


def _cheap_levers() -> list[tuple[str, SoftPreprocessOptions | None, float | None]]:
    """1–2 cheap levers + close variants for honest negative results."""
    return [
        ("agc_normalize", SoftPreprocessOptions(agc=True), None),
        ("highpass80", SoftPreprocessOptions(high_pass_hz=80.0), None),
        ("preemph_097", SoftPreprocessOptions(pre_emphasis=0.97), None),
        ("vad_rms_006", None, 0.006),
        ("vad_rms_015", None, 0.015),
    ]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-dev", type=int, default=80)
    ap.add_argument("--n-sealed", type=int, default=80)
    ap.add_argument("--engines", default="gigaam")
    ap.add_argument("--skip-levers", action="store_true")
    ap.add_argument("--skip-long", action="store_true")
    ap.add_argument("--long-target-s", type=float, default=20 * 60)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)

    dev, sealed = _split_sova(n_dev=args.n_dev, n_sealed=args.n_sealed)
    polish = PolishOptions()
    engines = [e.strip() for e in args.engines.split(",") if e.strip()]

    splits = {
        "dev_ids": [u.id for u in dev],
        "sealed_ids": [u.id for u in sealed],
        "n_dev": len(dev),
        "n_sealed": len(sealed),
    }
    (out / "splits.json").write_text(
        json.dumps(splits, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    rows: list[dict[str, Any]] = []
    for eng in engines:
        for cond, spec in _channel_conditions():
            print(f"== {eng} / {cond} (dev n={len(dev)})", flush=True)
            row = run_condition(
                engine_name=eng,
                condition=cond,
                spec=spec,
                utts=dev,
                polish=polish,
                split="dev",
            )
            row_slim = {k: v for k, v in row.items() if k != "utterances"}
            rows.append(row_slim)
            # Keep per-condition sidecars lean (full hyps available by re-run).
            (out / f"{eng}_{cond}_dev.json").write_text(
                json.dumps(row_slim, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            print(
                f"   WER={row_slim['wer']:.4f} CER={row_slim.get('cer')} "
                f"empty={row_slim['empty_hyp']} wall={row_slim['wall_s']}s",
                flush=True,
            )

    (out / "curves.json").write_text(
        json.dumps({"splits": splits, "rows": rows}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    lever_rows: list[dict[str, Any]] = []
    if not args.skip_levers and "gigaam" in engines:
        giga = [r for r in rows if r["engine"] == "gigaam" and r["condition"] != "clean"]
        giga_sorted = sorted(giga, key=lambda r: float(r["wer"] or 1.0), reverse=True)
        worst = giga_sorted[:2]
        clean_base = next(r for r in rows if r["engine"] == "gigaam" and r["condition"] == "clean")
        cond_map = {c: s for c, s in _channel_conditions()}
        # Search only on DEV; never peek sealed until shortlist.
        candidates: list[dict[str, Any]] = []
        for w in worst:
            cond = w["condition"]
            spec = cond_map[cond]
            for lever_name, pre, vad in _cheap_levers():
                print(f"== lever {lever_name} on {cond} [dev]", flush=True)
                row = run_condition(
                    engine_name="gigaam",
                    condition=cond,
                    spec=spec,
                    utts=dev,
                    polish=polish,
                    preprocess=pre,
                    vad_rms=vad,
                    split="dev",
                )
                clean = run_condition(
                    engine_name="gigaam",
                    condition="clean",
                    spec=cond_map["clean"],
                    utts=dev,
                    polish=polish,
                    preprocess=pre,
                    vad_rms=vad,
                    split="dev",
                )
                delta_worst = float(row["wer"]) - float(w["wer"])
                delta_clean = float(clean["wer"]) - float(clean_base["wer"])
                slim = {
                    "lever": lever_name,
                    "condition": cond,
                    "split": "dev",
                    "wer": row["wer"],
                    "cer": row.get("cer"),
                    "baseline_wer": w["wer"],
                    "clean_wer": clean["wer"],
                    "clean_baseline_wer": clean_base["wer"],
                    "delta_worst": round(delta_worst, 4),
                    "delta_clean": round(delta_clean, 4),
                    "dev_pass": delta_worst <= -MIN_PROMOTE_PP and delta_clean <= 1e-9,
                }
                lever_rows.append(slim)
                candidates.append({**slim, "preprocess": pre, "vad_rms": vad})
                print(f"   {slim}", flush=True)

        # Sealed confirmation for at most 2 best DEV-pass levers (or best deltas if none).
        shortlist = [c for c in candidates if c["dev_pass"]]
        if not shortlist:
            shortlist = sorted(candidates, key=lambda c: float(c["delta_worst"]))[:2]
        else:
            shortlist = sorted(shortlist, key=lambda c: float(c["delta_worst"]))[:2]

        sealed_rows: list[dict[str, Any]] = []
        if sealed:
            for c in shortlist:
                cond = c["condition"]
                spec = cond_map[cond]
                print(f"== sealed confirm {c['lever']} on {cond}", flush=True)
                base = run_condition(
                    engine_name="gigaam",
                    condition=cond,
                    spec=spec,
                    utts=sealed,
                    polish=polish,
                    split="sealed",
                )
                trial = run_condition(
                    engine_name="gigaam",
                    condition=cond,
                    spec=spec,
                    utts=sealed,
                    polish=polish,
                    preprocess=c["preprocess"],
                    vad_rms=c["vad_rms"],
                    split="sealed",
                )
                clean_base_s = run_condition(
                    engine_name="gigaam",
                    condition="clean",
                    spec=cond_map["clean"],
                    utts=sealed,
                    polish=polish,
                    split="sealed",
                )
                clean_trial = run_condition(
                    engine_name="gigaam",
                    condition="clean",
                    spec=cond_map["clean"],
                    utts=sealed,
                    polish=polish,
                    preprocess=c["preprocess"],
                    vad_rms=c["vad_rms"],
                    split="sealed",
                )
                d_worst = float(trial["wer"]) - float(base["wer"])
                d_clean = float(clean_trial["wer"]) - float(clean_base_s["wer"])
                promote = d_worst <= -MIN_PROMOTE_PP and d_clean <= 1e-9
                sealed_rows.append(
                    {
                        "lever": c["lever"],
                        "condition": cond,
                        "baseline_wer": base["wer"],
                        "trial_wer": trial["wer"],
                        "delta_worst": round(d_worst, 4),
                        "clean_baseline_wer": clean_base_s["wer"],
                        "clean_trial_wer": clean_trial["wer"],
                        "delta_clean": round(d_clean, 4),
                        "promote": promote,
                        "note": (
                            "promote"
                            if promote
                            else "no product change (<0.5pp or clean regression)"
                        ),
                    }
                )
                print(f"   sealed {sealed_rows[-1]}", flush=True)
        (out / "levers.json").write_text(
            json.dumps(
                {"dev": lever_rows, "sealed": sealed_rows, "min_promote_pp": MIN_PROMOTE_PP},
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    long_rows = []
    if not args.skip_long:
        for eng in engines:
            print(f"== long concat {eng} target={args.long_target_s}s", flush=True)
            long_rows.append(
                run_long_concat(
                    engine_name=eng,
                    utts=dev,
                    polish=polish,
                    target_s=float(args.long_target_s),
                )
            )
            print(
                json.dumps(
                    {k: long_rows[-1][k] for k in long_rows[-1] if k != "rss_samples"},
                    ensure_ascii=False,
                ),
                flush=True,
            )
        (out / "long_concat.json").write_text(
            json.dumps(long_rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    print(json.dumps({"n_curve_rows": len(rows), "n_lever_dev": len(lever_rows)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
