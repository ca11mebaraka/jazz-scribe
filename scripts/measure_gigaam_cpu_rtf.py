#!/usr/bin/env python3
"""Measure GigaAM CPU RTF under thread caps (weak-machine profile).

Usage (from repo root)::

    PYTHONPATH=src python3 scripts/measure_gigaam_cpu_rtf.py --threads 1,2,4
    taskset -c 0-1 PYTHONPATH=src python3 scripts/measure_gigaam_cpu_rtf.py --threads 2

Writes JSON report to --out (default stdout + optional path).
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path


def _pin_threads(n: int) -> None:
    n = max(1, int(n))
    os.environ["OMP_NUM_THREADS"] = str(n)
    os.environ["MKL_NUM_THREADS"] = str(n)
    os.environ["OPENBLAS_NUM_THREADS"] = str(n)
    os.environ["NUMEXPR_NUM_THREADS"] = str(n)
    try:
        import torch

        torch.set_num_threads(n)
        if hasattr(torch, "set_num_interop_threads"):
            try:
                torch.set_num_interop_threads(max(1, min(n, 2)))
            except RuntimeError:
                # Already set in-process — ignore on re-run.
                pass
    except Exception:  # noqa: BLE001
        pass


def _load_wav(path: Path) -> tuple[bytes, int]:
    import wave

    with wave.open(str(path), "rb") as wf:
        rate = wf.getframerate()
        nch = wf.getnchannels()
        sw = wf.getsampwidth()
        frames = wf.readframes(wf.getnframes())
    if sw != 2:
        raise SystemExit(f"need 16-bit PCM: {path}")
    if nch == 1:
        return frames, rate
    # Downmix stereo → mono int16
    import array

    samples = array.array("h")
    samples.frombytes(frames)
    mono = array.array("h")
    for i in range(0, len(samples), nch):
        mono.append(int(sum(samples[i : i + nch]) / nch))
    return mono.tobytes(), rate


def _measure_one(
    *,
    model: str,
    wav: Path,
    threads: int,
    repeats: int,
    warmup: bool,
) -> dict:
    _pin_threads(threads)
    from jazz_scribe.asr.config import AsrConfig
    from jazz_scribe.asr.gigaam_engine import GigaAMEngine
    from jazz_scribe.asr.runtime_memory import rss_mb
    from jazz_scribe.segmenter import AudioSegment

    pcm, rate = _load_wav(wav)
    audio_s = (len(pcm) // 2) / float(rate)
    rss0 = rss_mb()
    engine = GigaAMEngine(AsrConfig(engine="gigaam", model=model, language="ru"))
    # Apply thread affinity to engine attribute for run_meta parity.
    engine.cpu_threads = threads  # type: ignore[attr-defined]
    seg = AudioSegment("bench", 0, 1, rate, pcm)
    if warmup:
        engine.transcribe(seg)
    samples: list[float] = []
    texts: list[str] = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        text = engine.transcribe(seg)
        elapsed = time.perf_counter() - t0
        samples.append(elapsed / max(audio_s, 1e-6))
        texts.append((text or "")[:80])
    rss1 = rss_mb()
    return {
        "threads": threads,
        "model": model,
        "wav": str(wav),
        "audio_s": round(audio_s, 3),
        "repeats": repeats,
        "rtf_samples": [round(x, 4) for x in samples],
        "rtf_median": round(statistics.median(samples), 4),
        "rtf_mean": round(statistics.mean(samples), 4),
        "rtf_min": round(min(samples), 4),
        "rtf_max": round(max(samples), 4),
        "rss_before_mb": round(rss0, 1) if rss0 is not None else None,
        "rss_after_mb": round(rss1, 1) if rss1 is not None else None,
        "omp_num_threads": os.environ.get("OMP_NUM_THREADS"),
        "sample_text": texts[-1] if texts else "",
    }


def _queue_sim_rtf(*, target_rtf: float, speakers: int, minutes: float) -> dict:
    """Mock ASR sleeping audio_s * target_rtf; observe defer/lag/overflow."""
    from jazz_scribe.audio_path import tone_pcm
    from jazz_scribe.meeting_store import MeetingStore
    from jazz_scribe.pipeline import MeetingPipeline
    from jazz_scribe.segmenter import AudioSegment
    from jazz_scribe.transport import encode_message, encode_pcm_frame
    import shutil
    import tempfile
    from pathlib import Path as P

    class SlowAsr:
        name = "mock"
        model = f"rtf-{target_rtf}"
        cpu_threads = 1

        def set_profile(self, profile: str) -> None:  # noqa: ARG002
            return None

        def transcribe(self, segment: AudioSegment) -> str:
            audio_s = len(segment.pcm16_le) / 2 / max(segment.sample_rate, 1)
            time.sleep(max(0.0, audio_s * float(target_rtf)))
            return "медленно"

    root = P(tempfile.mkdtemp(prefix="weak-queue-"))
    try:
        store = MeetingStore(root, "queue-rtf")
        pipe = MeetingPipeline(
            store,
            SlowAsr(),  # type: ignore[arg-type]
            window_seconds=0.5,
            asr_profile="balanced",
            async_asr=True,
            auto_defer_asr=True,
            max_queued_audio_seconds=8.0,
            segment_mode="fixed",
            names={f"p{i}": f"S{i}" for i in range(speakers)},
        )
        store.write_meta({"source": "weak-queue-sim", "target_rtf": target_rtf})
        ts = "2026-12-06T04:30:00Z"
        pipe.handle_line(
            encode_message(
                "event",
                {"ts": ts, "type": "meeting_started", "detail": {"rtf": target_rtf}},
            )
        )
        for i in range(speakers):
            pipe.handle_line(
                encode_message(
                    "event",
                    {
                        "ts": ts,
                        "type": "participant_joined",
                        "participant_id": f"p{i}",
                        "participant_name": f"S{i}",
                    },
                )
            )
        chunk_s = 0.5
        n = max(12, int((minutes * 60.0) / chunk_s))
        seq = 0
        for tick in range(n):
            for spk in range(speakers):
                pipe.handle_line(
                    encode_pcm_frame(
                        participant_id=f"p{spk}",
                        seq=seq,
                        sample_rate=16_000,
                        pcm16_le=tone_pcm(16_000, chunk_s, amp=0.2),
                    )
                )
                seq += 1
            # Pace roughly real-time so lag accumulates from slow ASR, not enqueue burst.
            time.sleep(chunk_s * 0.15)
        pipe.finish()
        snap = pipe.metrics_snapshot()
        events = store.read_events()
        types = [e.get("type") for e in events]
        return {
            "target_rtf": target_rtf,
            "speakers": speakers,
            "sim_minutes": minutes,
            "median_rtf": snap.get("median_rtf"),
            "max_queue_lag_seconds": snap.get("max_queue_lag_seconds"),
            "overflow_drop_count": snap.get("overflow_drop_count"),
            "lost_audio_seconds": snap.get("lost_audio_seconds"),
            "asr_mode": snap.get("asr_mode"),
            "asr_chunks": snap.get("asr_chunks"),
            "deferred": "asr_mode_changed" in types
            or any(
                e.get("type") == "asr_mode_changed"
                or (e.get("detail") or {}).get("asr_mode") == "deferred"
                for e in events
            ),
            "overflow_events": sum(1 for t in types if t == "asr_queue_overflow"),
            "lag_alerts": sum(
                1
                for e in events
                if e.get("type") == "scribe_state"
                and "lag" in json.dumps(e.get("detail") or {})
            ),
            "recording_state": pipe.recording_state,
        }
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--threads", default="1,2,4", help="Comma-separated thread counts")
    p.add_argument("--model", default="v2_rnnt", choices=("v2_rnnt", "v2_ctc"))
    p.add_argument(
        "--wav",
        type=Path,
        default=Path("src/jazz_scribe/selftest/fixtures/audio/meeting_ru/m2.wav"),
    )
    p.add_argument("--repeats", type=int, default=2)
    p.add_argument("--no-warmup", action="store_true")
    p.add_argument("--queue-speakers", type=int, default=3)
    p.add_argument("--queue-rtf", type=float, default=1.0)
    p.add_argument("--queue-minutes", type=float, default=0.35)
    p.add_argument("--skip-queue", action="store_true")
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args(argv)

    repo = Path(__file__).resolve().parents[1]
    wav = args.wav if args.wav.is_absolute() else repo / args.wav
    if not wav.is_file():
        print(f"wav missing: {wav}", file=sys.stderr)
        return 2

    thread_list = [int(x.strip()) for x in str(args.threads).split(",") if x.strip()]
    results = []
    for n in thread_list:
        # Fresh interpreter recommended; in-process still useful for local matrix.
        print(f"[measure] GigaAM {args.model} threads={n} wav={wav.name}", flush=True)
        row = _measure_one(
            model=args.model,
            wav=wav,
            threads=n,
            repeats=max(1, args.repeats),
            warmup=not args.no_warmup,
        )
        print(
            f"  → median RTF={row['rtf_median']} "
            f"(min={row['rtf_min']} max={row['rtf_max']}) "
            f"rss={row['rss_after_mb']} MiB",
            flush=True,
        )
        results.append(row)

    queue = None
    if not args.skip_queue:
        print(
            f"[measure] queue sim speakers={args.queue_speakers} "
            f"target_rtf={args.queue_rtf}",
            flush=True,
        )
        queue = _queue_sim_rtf(
            target_rtf=args.queue_rtf,
            speakers=args.queue_speakers,
            minutes=args.queue_minutes,
        )
        print(
            f"  → mode={queue.get('asr_mode')} lag={queue.get('max_queue_lag_seconds')} "
            f"overflow={queue.get('overflow_drop_count')} "
            f"median_rtf={queue.get('median_rtf')}",
            flush=True,
        )

    report = {
        "host": {
            "cpu_count": os.cpu_count(),
            "omp_default": os.environ.get("OMP_NUM_THREADS"),
        },
        "gigaam_rtf": results,
        "queue_sim": queue,
        "preflight_rtf_warn": 0.7,
        "profile_targets": {"fast": 0.35, "balanced": 0.6, "quality": 0.9},
        "lag_downgrade_seconds": 8.0,
    }
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
        print(f"[measure] wrote {args.out}", flush=True)
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
