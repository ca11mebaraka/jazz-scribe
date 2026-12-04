"""Synthetic RU CPU ASR benchmark for profile tuning."""

from __future__ import annotations

import argparse
import json
import resource
import subprocess
import time
import wave
from pathlib import Path

import numpy as np


def _wer(ref: str, hyp: str) -> float:
    r = ref.lower().split()
    h = hyp.lower().split()
    d = [[0] * (len(h) + 1) for _ in range(len(r) + 1)]
    for i in range(len(r) + 1):
        d[i][0] = i
    for j in range(len(h) + 1):
        d[0][j] = j
    for i in range(1, len(r) + 1):
        for j in range(1, len(h) + 1):
            cost = 0 if r[i - 1] == h[j - 1] else 1
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost)
    return d[-1][-1] / max(1, len(r))


def _duration_s(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def _synth_dataset(audio_dir: Path) -> list[tuple[Path, str]]:
    phrases = [
        "добрый день коллеги начинаем встречу",
        "сегодня обсуждаем сроки поставки и бюджет проекта",
        "пожалуйста зафиксируйте решение по релизу",
        "нужно проверить интеграцию с салют джаз",
        "следующий шаг подготовить протокол и отправить команде",
        "вопросы по качеству распознавания русской речи",
    ]
    audio_dir.mkdir(parents=True, exist_ok=True)
    items: list[tuple[Path, str]] = []
    for idx, text in enumerate(phrases, 1):
        wav = audio_dir / f"{idx:02d}.wav"
        wav16 = audio_dir / f"{idx:02d}-16k.wav"
        subprocess.run(["espeak-ng", "-v", "ru", "-s", "150", text, "-w", str(wav)], check=True)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(wav),
                "-ac",
                "1",
                "-ar",
                "16000",
                str(wav16),
            ],
            check=True,
        )
        items.append((wav16, text))
    return items


def _pcm_f32(path: Path) -> np.ndarray:
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-i",
            str(path),
            "-f",
            "s16le",
            "-acodec",
            "pcm_s16le",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-",
        ]
    )
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def run_benchmark(work_dir: Path) -> dict[str, object]:
    from faster_whisper import WhisperModel

    dataset = _synth_dataset(work_dir / "audio")
    results: list[dict[str, object]] = []
    for model_name, beam in (("small", 1), ("medium", 3), ("large-v3-turbo", 3)):
        t0 = time.perf_counter()
        rss0 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        model = WhisperModel(
            model_name,
            device="cpu",
            compute_type="int8",
            download_root=str(work_dir / "models" / "faster-whisper"),
        )
        load_s = time.perf_counter() - t0
        preds: list[tuple[str, str, float]] = []
        total_audio = 0.0
        infer_s = 0.0
        for audio_path, ref in dataset:
            audio = _pcm_f32(audio_path)
            duration = _duration_s(audio_path)
            total_audio += duration
            t_inf = time.perf_counter()
            segments, _ = model.transcribe(
                audio,
                language="ru",
                vad_filter=True,
                beam_size=beam,
                condition_on_previous_text=False,
                initial_prompt=(
                    "Это расшифровка русской встречи Jazz Scribe. "
                    "Термины: СалютДжаз, протоколист."
                ),
            )
            infer_s += time.perf_counter() - t_inf
            hyp = " ".join(s.text.strip() for s in segments if s.text and s.text.strip()).strip()
            preds.append((ref, hyp, duration))
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        results.append(
            {
                "engine": "faster_whisper",
                "model": model_name,
                "compute_type": "int8",
                "load_s": round(load_s, 3),
                "wer": round(sum(_wer(r, h) for r, h, _ in preds) / len(preds), 4),
                "rtf": round(infer_s / max(0.001, total_audio), 4),
                "audio_s": round(total_audio, 3),
                "infer_s": round(infer_s, 3),
                "peak_rss_mb": round(rss / 1024, 1),
                "rss_delta_mb": round((rss - rss0) / 1024, 1),
                "samples": [{"ref": r, "hyp": h, "duration_s": d} for r, h, d in preds],
            }
        )

    giga_result: dict[str, object] = {
        "engine": "onnx_asr",
        "model": "gigaam-v3-e2e-rnnt",
        "quantization": "int8",
    }
    try:
        import onnx_asr

        t0 = time.perf_counter()
        rss0 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        model = onnx_asr.load_model(
            "gigaam-v3-e2e-rnnt",
            quantization="int8",
            path=str(work_dir / "models" / "onnx-asr"),
        )
        giga_result["load_s"] = round(time.perf_counter() - t0, 3)
        preds = []
        total_audio = 0.0
        infer_s = 0.0
        for audio_path, ref in dataset:
            duration = _duration_s(audio_path)
            total_audio += duration
            t_inf = time.perf_counter()
            out = model.recognize(str(audio_path))
            infer_s += time.perf_counter() - t_inf
            if isinstance(out, dict):
                hyp = str((out or {}).get("text", "")).strip()
            else:
                hyp = str(out).strip()
            preds.append((ref, hyp, duration))
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        giga_result.update(
            {
                "wer": round(sum(_wer(r, h) for r, h, _ in preds) / len(preds), 4),
                "rtf": round(infer_s / max(0.001, total_audio), 4),
                "audio_s": round(total_audio, 3),
                "infer_s": round(infer_s, 3),
                "peak_rss_mb": round(rss / 1024, 1),
                "rss_delta_mb": round((rss - rss0) / 1024, 1),
                "samples": [{"ref": r, "hyp": h, "duration_s": d} for r, h, d in preds],
            }
        )
    except Exception as exc:  # pragma: no cover - environment-dependent
        giga_result["error"] = str(exc)
    results.append(giga_result)
    return {"results": results}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--work-dir", type=Path, default=Path("/tmp/ru-asr-bench"))
    parser.add_argument("--out", type=Path, default=Path("/tmp/ru-asr-bench/results.json"))
    args = parser.parse_args()
    payload = run_benchmark(args.work_dir)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
