#!/usr/bin/env python3
"""Spike bench: GigaAM v2 / v3 / v4 on synthetic selftest fixtures (task #46).

Measures WER/CER, RTF, CPU-seconds per audio-minute at 1 and 4 threads, and
peak process RSS. Product defaults are not changed; this script is research-only.

Usage (from repo root)::

    PYTHONPATH=src python3 scripts/spike_gigaam_v2_v3_v4_bench.py \\
      --out docs/research/_spike_gigaam_raw.json

Candidates that cannot load (missing weights, network, deps) are recorded as
``status=BLOCKED`` with an explicit reason — never estimated.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import resource
import sys
import time
import traceback
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

DEFAULT_CORPORA = (
    "smoke_ru",
    "meeting_ru",
    "multi_speaker_ru",
    "fast_speech_ru",
    "hard_terms_ru",
    "interruptions_ru",
    "noise_ru",
)

# Product v2 baselines + spike candidates from task brief.
DEFAULT_CANDIDATES = (
    "v2_rnnt",
    "v2_ctc",
    "v3_rnnt",
    "v3_e2e_rnnt",
    "v4_rnnt",
    "v4_ctc",
)

THREAD_COUNTS = (1, 4)


@dataclass
class UtteranceResult:
    corpus_id: str
    utterance_id: str
    ref: str
    hyp: str
    wer: float
    cer: float
    audio_s: float
    asr_s: float


@dataclass
class CandidateRun:
    model_id: str
    threads: int
    status: str  # OK | BLOCKED | SKIPPED
    reason: str | None = None
    mean_wer: float | None = None
    mean_cer: float | None = None
    rtf: float | None = None
    cpu_s_per_audio_min: float | None = None
    peak_rss_mb: float | None = None
    audio_s: float | None = None
    wall_s: float | None = None
    cpu_user_s: float | None = None
    cpu_sys_s: float | None = None
    utterances: int = 0
    corpora_used: list[str] = field(default_factory=list)
    corpora_skipped: list[dict[str, str]] = field(default_factory=list)
    package: dict[str, Any] = field(default_factory=dict)


def _utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _cpu_times() -> tuple[float, float]:
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return float(usage.ru_utime), float(usage.ru_stime)


def _peak_rss_mb() -> float | None:
    """High-water RSS in MiB (ru_maxrss: KiB on Linux, bytes on Darwin)."""
    try:
        rss = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        if sys.platform == "darwin":
            return round(rss / (1024.0 * 1024.0), 1)
        return round(rss / 1024.0, 1)
    except Exception:  # noqa: BLE001
        return None


def _wav_duration_s(path: Path) -> float:
    import wave

    with wave.open(str(path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate() or 1
        return float(frames) / float(rate)


def _env_snapshot() -> dict[str, Any]:
    info: dict[str, Any] = {
        "timestamp": _utc_now(),
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "machine": platform.machine(),
        "processor": platform.processor() or None,
        "cpu_count_logical": os.cpu_count(),
    }
    try:
        from jazz_scribe.cpuinfo import physical_cpu_count

        info["cpu_count_physical"] = int(physical_cpu_count())
    except Exception as exc:  # noqa: BLE001
        info["cpu_count_physical"] = None
        info["cpu_count_physical_error"] = f"{type(exc).__name__}: {exc}"
    try:
        import torch

        info["torch"] = getattr(torch, "__version__", "installed")
    except Exception as exc:  # noqa: BLE001
        info["torch"] = None
        info["torch_error"] = f"{type(exc).__name__}: {exc}"
    try:
        import gigaam

        info["gigaam"] = getattr(gigaam, "__version__", "installed-no-version")
        names = getattr(gigaam, "_MODEL_NAMES", None)
        if names is not None:
            info["gigaam_model_names"] = list(names)
    except Exception as exc:  # noqa: BLE001
        info["gigaam"] = None
        info["gigaam_error"] = f"{type(exc).__name__}: {exc}"
    try:
        import onnxruntime as ort

        info["onnxruntime"] = getattr(ort, "__version__", "installed")
    except Exception as exc:  # noqa: BLE001 — missing module or NumPy ABI mismatch
        info["onnxruntime"] = None
        info["onnxruntime_error"] = f"{type(exc).__name__}: {exc}"
    try:
        import transformers

        info["transformers"] = getattr(transformers, "__version__", "installed")
    except Exception as exc:  # noqa: BLE001
        info["transformers"] = None
        info["transformers_error"] = f"{type(exc).__name__}: {exc}"
    try:
        import numpy as np

        info["numpy"] = getattr(np, "__version__", "installed")
    except Exception as exc:  # noqa: BLE001
        info["numpy"] = None
        info["numpy_error"] = f"{type(exc).__name__}: {exc}"
    # /proc/cpuinfo model name (Linux)
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("model name"):
                    info["cpu_model"] = line.split(":", 1)[1].strip()
                    break
    except OSError:
        pass
    return info


def _probe_gigaam_py_support(model_id: str) -> tuple[bool, str | None]:
    """Return (supported_by_installed_gigaam, reason_if_not)."""
    try:
        import gigaam
    except ImportError as exc:
        return False, f"gigaam ImportError: {exc}"
    names = list(getattr(gigaam, "_MODEL_NAMES", []) or [])
    aliases = {"ctc": "v2_ctc", "rnnt": "v2_rnnt", "ssl": "v2_ssl"}
    resolved = aliases.get(model_id, model_id)
    if resolved in names or model_id in names:
        return True, None
    return (
        False,
        f"model '{model_id}' not in installed gigaam._MODEL_NAMES={names!r} "
        f"(PyPI gigaam==0.1.0 is v2-only; v3/v4 need git/HF backends)",
    )


def _hf_repo_revision(model_id: str) -> tuple[str, str] | None:
    """Map spike ids to Hugging Face (repo, revision) when not in PyPI gigaam."""
    mapping = {
        "v3_rnnt": ("ai-sage/GigaAM-v3", "rnnt"),
        "v3_e2e_rnnt": ("ai-sage/GigaAM-v3", "e2e_rnnt"),
        "v3_ctc": ("ai-sage/GigaAM-v3", "ctc"),
        "v4_rnnt": ("ai-sage/GigaAM-v4", "rnnt"),
        "v4_ctc": ("ai-sage/GigaAM-v4", "ctc"),
    }
    return mapping.get(model_id)


class _HfGigaAMEngine:
    """Minimal ASR wrapper for HF AutoModel GigaAM v3/v4 (spike only)."""

    name = "gigaam_hf"

    def __init__(self, model_id: str, threads: int) -> None:
        from transformers import AutoModel

        mapped = _hf_repo_revision(model_id)
        if mapped is None:
            raise ValueError(f"no HF mapping for {model_id}")
        repo, revision = mapped
        os.environ.setdefault("OMP_NUM_THREADS", str(threads))
        os.environ.setdefault("MKL_NUM_THREADS", str(threads))
        try:
            import torch

            torch.set_num_threads(max(1, int(threads)))
        except Exception:  # noqa: BLE001
            pass
        self._model = AutoModel.from_pretrained(
            repo,
            revision=revision,
            trust_remote_code=True,
        )
        self._model_id = model_id

    def transcribe(self, segment) -> str:  # noqa: ANN001 — AsrEngine duck-type
        import tempfile
        import wave

        # HF examples take a path; write a temp wav from PCM.
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            path = tmp.name
        try:
            with wave.open(path, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(int(segment.sample_rate))
                wf.writeframes(segment.pcm16_le)
            out = self._model.transcribe(path)
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass
        if isinstance(out, str):
            return out
        if isinstance(out, dict):
            # v4 dual-head: prefer raw for WER vs synthetic refs (no punct).
            raw = out.get("raw")
            if raw is not None and hasattr(raw, "text"):
                return str(raw.text or "")
            e2e = out.get("e2e")
            if e2e is not None and hasattr(e2e, "text"):
                return str(e2e.text or "")
            if "text" in out:
                return str(out.get("text") or "")
        if hasattr(out, "text"):
            return str(out.text or "")
        return str(out or "")


def _load_engine(model_id: str, threads: int):
    """Load product GigaAMEngine or HF spike wrapper."""
    supported, _reason = _probe_gigaam_py_support(model_id)
    if supported:
        from jazz_scribe.asr.config import AsrConfig
        from jazz_scribe.asr.gigaam_engine import GigaAMEngine

        os.environ["JAZZ_ASR_CPU_THREADS"] = str(int(threads))
        cfg = AsrConfig(engine="gigaam", profile="balanced", model=model_id, language="ru")
        return GigaAMEngine(cfg)
    if _hf_repo_revision(model_id) is not None:
        return _HfGigaAMEngine(model_id, threads)
    raise RuntimeError(f"no loader for model {model_id}")


def _collect_fixture_items(
    corpus_ids: list[str],
) -> tuple[list[tuple[str, Any, Path]], list[dict[str, str]]]:
    from jazz_scribe.selftest.corpus import load_corpus

    items: list[tuple[str, Any, Path]] = []
    skipped: list[dict[str, str]] = []
    for cid in corpus_ids:
        try:
            corpus = load_corpus(cid)
        except FileNotFoundError as exc:
            skipped.append({"corpus_id": cid, "reason": f"missing json: {exc}"})
            continue
        n_wav = 0
        for utt in corpus.utterances:
            if utt.audio_wav is None or not Path(utt.audio_wav).is_file():
                continue
            items.append((cid, utt, Path(utt.audio_wav)))
            n_wav += 1
        if n_wav == 0:
            skipped.append(
                {
                    "corpus_id": cid,
                    "reason": "no audio/*.wav under selftest fixtures (JSON-only)",
                }
            )
    return items, skipped


def _run_candidate(
    model_id: str,
    threads: int,
    items: list[tuple[str, Any, Path]],
    corpora_skipped: list[dict[str, str]],
) -> CandidateRun:
    from jazz_scribe.selftest.offline import transcribe_utterance_wav
    from jazz_scribe.selftest.scorer import cer, wer

    supported, reason = _probe_gigaam_py_support(model_id)
    pkg: dict[str, Any] = {}
    try:
        import gigaam

        pkg["gigaam"] = getattr(gigaam, "__version__", "installed-no-version")
        pkg["gigaam_model_names"] = list(getattr(gigaam, "_MODEL_NAMES", []) or [])
    except Exception as exc:  # noqa: BLE001
        pkg["gigaam_error"] = f"{type(exc).__name__}: {exc}"
    try:
        import transformers

        pkg["transformers"] = getattr(transformers, "__version__", "installed")
    except Exception as exc:  # noqa: BLE001
        pkg["transformers_error"] = f"{type(exc).__name__}: {exc}"

    hf_map = _hf_repo_revision(model_id)
    if not supported and hf_map is None:
        return CandidateRun(
            model_id=model_id,
            threads=threads,
            status="BLOCKED",
            reason=reason,
            corpora_skipped=list(corpora_skipped),
            package=pkg,
        )
    if not supported and hf_map is not None and "transformers_error" in pkg:
        return CandidateRun(
            model_id=model_id,
            threads=threads,
            status="BLOCKED",
            reason=(
                f"{reason}; HF fallback needs transformers "
                f"(recommended transformers==4.57.1 + torch==2.8.0 per "
                f"ai-sage/GigaAM-v3 docs) — {pkg['transformers_error']}"
            ),
            corpora_skipped=list(corpora_skipped),
            package=pkg,
        )

    if not items:
        return CandidateRun(
            model_id=model_id,
            threads=threads,
            status="SKIPPED",
            reason="no fixture WAV files available",
            corpora_skipped=list(corpora_skipped),
            package=pkg,
        )

    try:
        engine = _load_engine(model_id, threads)
    except Exception as exc:  # noqa: BLE001 — weight/network/deps failures
        detail = f"{type(exc).__name__}: {exc}"
        return CandidateRun(
            model_id=model_id,
            threads=threads,
            status="BLOCKED",
            reason=f"load_model failed: {detail}",
            corpora_skipped=list(corpora_skipped),
            package=pkg,
        )

    utt_rows: list[UtteranceResult] = []
    audio_total = 0.0
    wall0 = time.perf_counter()
    cpu_u0, cpu_s0 = _cpu_times()
    rss_before = _peak_rss_mb()
    corpora_used: set[str] = set()

    try:
        for corpus_id, utt, wav in items:
            corpora_used.add(corpus_id)
            audio_s = _wav_duration_s(wav)
            t0 = time.perf_counter()
            hyp = transcribe_utterance_wav(engine, utt, wav)
            t1 = time.perf_counter()
            hyp_text = (hyp.text or "").strip()
            utt_rows.append(
                UtteranceResult(
                    corpus_id=corpus_id,
                    utterance_id=utt.id,
                    ref=utt.text,
                    hyp=hyp_text,
                    wer=float(wer(utt.text, hyp_text)),
                    cer=float(cer(utt.text, hyp_text)),
                    audio_s=audio_s,
                    asr_s=t1 - t0,
                )
            )
            audio_total += audio_s
    except Exception as exc:  # noqa: BLE001
        tb = traceback.format_exc(limit=4)
        return CandidateRun(
            model_id=model_id,
            threads=threads,
            status="BLOCKED",
            reason=f"transcribe failed: {type(exc).__name__}: {exc}\n{tb}",
            corpora_skipped=list(corpora_skipped),
            package=pkg,
        )

    wall1 = time.perf_counter()
    cpu_u1, cpu_s1 = _cpu_times()
    rss_after = _peak_rss_mb()
    wall_s = wall1 - wall0
    cpu_user = max(0.0, cpu_u1 - cpu_u0)
    cpu_sys = max(0.0, cpu_s1 - cpu_s0)
    asr_sum = sum(r.asr_s for r in utt_rows)
    mean_wer = sum(r.wer for r in utt_rows) / len(utt_rows) if utt_rows else None
    mean_cer = sum(r.cer for r in utt_rows) / len(utt_rows) if utt_rows else None
    rtf = (asr_sum / audio_total) if audio_total > 0 else None
    cpu_per_min = None
    if audio_total > 0:
        cpu_per_min = (cpu_user + cpu_sys) / (audio_total / 60.0)

    peak = rss_after
    if rss_before is not None and rss_after is not None:
        peak = max(rss_before, rss_after)

    return CandidateRun(
        model_id=model_id,
        threads=threads,
        status="OK",
        reason=None,
        mean_wer=round(mean_wer, 6) if mean_wer is not None else None,
        mean_cer=round(mean_cer, 6) if mean_cer is not None else None,
        rtf=round(rtf, 4) if rtf is not None else None,
        cpu_s_per_audio_min=round(cpu_per_min, 3) if cpu_per_min is not None else None,
        peak_rss_mb=peak,
        audio_s=round(audio_total, 3),
        wall_s=round(wall_s, 3),
        cpu_user_s=round(cpu_user, 3),
        cpu_sys_s=round(cpu_sys, 3),
        utterances=len(utt_rows),
        corpora_used=sorted(corpora_used),
        corpora_skipped=list(corpora_skipped),
        package=pkg,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--corpora",
        nargs="+",
        default=list(DEFAULT_CORPORA),
        help="Corpus ids under selftest/fixtures (default: synthetic set from brief)",
    )
    parser.add_argument(
        "--models",
        nargs="+",
        default=list(DEFAULT_CANDIDATES),
        help="Model ids to attempt (unsupported → BLOCKED)",
    )
    parser.add_argument(
        "--threads",
        nargs="+",
        type=int,
        default=list(THREAD_COUNTS),
        help="CPU thread caps via JAZZ_ASR_CPU_THREADS (default: 1 4)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Write full JSON report to this path",
    )
    parser.add_argument(
        "--models-only",
        nargs="+",
        default=None,
        help="Optional subset override (alias of --models)",
    )
    args = parser.parse_args(argv)
    models = list(args.models_only or args.models)

    items, skipped = _collect_fixture_items(list(args.corpora))
    env = _env_snapshot()
    runs: list[CandidateRun] = []

    print(f"spike_gigaam_bench: fixtures with wav={len(items)} skipped_corpora={len(skipped)}")
    env_brief = {k: env[k] for k in ("cpu_model", "python", "torch", "gigaam") if k in env}
    print(f"env: {json.dumps(env_brief)}")

    for model_id in models:
        for threads in args.threads:
            print(f"== {model_id} threads={threads}", flush=True)
            run = _run_candidate(model_id, int(threads), items, skipped)
            runs.append(run)
            if run.status == "OK":
                print(
                    f"   OK wer={run.mean_wer} cer={run.mean_cer} rtf={run.rtf} "
                    f"cpu_s/min={run.cpu_s_per_audio_min} peak_rss_mb={run.peak_rss_mb}",
                    flush=True,
                )
            else:
                print(f"   {run.status}: {run.reason}", flush=True)

    report = {
        "schema": "jazz-scribe.spike.gigaam-v2-v3-v4.v1",
        "generated_at": _utc_now(),
        "environment": env,
        "corpora_requested": list(args.corpora),
        "fixture_utt_count": len(items),
        "runs": [asdict(r) for r in runs],
    }
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
