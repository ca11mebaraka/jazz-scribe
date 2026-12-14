#!/usr/bin/env python3
"""ASR Stage 1 Technical Spike bench (issue #251).

Research-only. Does **not** change product ASR defaults (GigaAM v2).

Measures (synthetic selftest fixtures only):
  C0  production-like v2_rnnt (PyPI gigaam / GigaAMEngine)
  C1  GigaAM v4 official ``to_onnx`` FP32 + ORT (``gigaam.onnx_utils.infer_onnx``)
  C2a community INT8 via ``onnx_asr`` (istupakov/gigaam-v4-onnx) — comparison
  C2b experimental ORT dynamic-INT8 of *official* encoder (not an official recipe)
  C3  C2a + Silero VAD ONNX (``onnx_asr.load_vad('silero')``)
  C4  community CTC INT8 if loadable

Also:
  * official ``to_onnx`` export probe (FP32; INT8 recipe = SKIPPED)
  * cold start + peak RSS in a **fresh subprocess**
  * Silero lexical crosstalk / word-cut proxy on synthetic overlays

Usage (repo root)::

    # Prefer git GigaAM on PYTHONPATH for official export / infer_onnx
    set PYTHONPATH=src;C:\\path\\to\\GigaAM   # Windows
    export PYTHONPATH=src:/path/to/GigaAM     # Linux/macOS

    python scripts/spike_asr_stage1_bench.py --out docs/research/asr-stage1-spike-raw.json

Windows owner launcher: ``scripts/run-asr-stage1-spike.ps1`` / ``.cmd``.

Candidates that cannot load are recorded as SKIPPED/BLOCKED with an explicit
reason — never estimated.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import traceback
import wave
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

DEFAULT_CORPORA = (
    "smoke_ru",
    "meeting_ru",
    "multi_speaker_ru",
    "fast_speech_ru",
    "hard_terms_ru",
    "interruptions_ru",
    "noise_ru",
)

INTRA_OPS_DEFAULT = (2, 4, 8)
SCHEMA = "jazz-scribe.asr-stage1-spike.v1"


@dataclass
class RunResult:
    config_id: str
    intra_op: int | None
    status: str  # OK | BLOCKED | SKIPPED | NOT_RUN
    reason: str | None = None
    mean_wer: float | None = None
    mean_cer: float | None = None
    rtf: float | None = None
    cpu_s_per_audio_min: float | None = None
    peak_rss_mb: float | None = None
    audio_s: float | None = None
    wall_s: float | None = None
    cold_start_s: float | None = None
    first_segment_latency_s: float | None = None
    utterances: int = 0
    vad_empty_segments: int = 0
    vad_trimmed_fraction_mean: float | None = None
    packages: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    provenance: str | None = None


def _utc() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _wav_dur(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return float(wf.getnframes()) / float(wf.getframerate() or 1)


def _peak_rss_mb() -> float | None:
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD),
                    ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            GetCurrentProcess = ctypes.windll.kernel32.GetCurrentProcess
            GetProcessMemoryInfo = ctypes.windll.psapi.GetProcessMemoryInfo
            counters = PROCESS_MEMORY_COUNTERS()
            counters.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
            if not GetProcessMemoryInfo(GetCurrentProcess(), ctypes.byref(counters), counters.cb):
                return None
            return round(float(counters.PeakWorkingSetSize) / (1024.0 * 1024.0), 1)
        import resource

        rss = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        if sys.platform == "darwin":
            return round(rss / (1024.0 * 1024.0), 1)
        return round(rss / 1024.0, 1)
    except Exception:  # noqa: BLE001
        return None


def _cpu() -> tuple[float, float]:
    try:
        import resource

        u = resource.getrusage(resource.RUSAGE_SELF)
        return float(u.ru_utime), float(u.ru_stime)
    except Exception:  # noqa: BLE001
        # Windows: fall back to process time via time.process_time as user-ish
        t = time.process_time()
        return float(t), 0.0


def _env() -> dict[str, Any]:
    info: dict[str, Any] = {
        "timestamp": _utc(),
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "machine": platform.machine(),
        "cpu_count_logical": os.cpu_count(),
        "windows_ps51": (
            "available" if sys.platform == "win32" else "NOT RUN — Cloud Agent / non-Windows host"
        ),
    }
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("model name"):
                    info["cpu_model"] = line.split(":", 1)[1].strip()
                    break
    except OSError:
        info["cpu_model"] = platform.processor() or None
    for mod in (
        "torch",
        "gigaam",
        "onnxruntime",
        "onnx_asr",
        "numpy",
        "soundfile",
    ):
        try:
            m = __import__(mod)
            info[mod] = getattr(m, "__version__", "installed-no-version")
        except Exception as exc:  # noqa: BLE001
            info[mod] = None
            info[f"{mod}_error"] = f"{type(exc).__name__}: {exc}"
    try:
        import gigaam

        info["gigaam_model_names"] = list(getattr(gigaam, "_MODEL_NAMES", []) or [])
        info["gigaam_file"] = getattr(gigaam, "__file__", None)
    except Exception:  # noqa: BLE001
        pass
    try:
        import onnxruntime as ort

        info["ort_providers"] = ort.get_available_providers()
    except Exception as exc:  # noqa: BLE001
        info["ort_providers_error"] = f"{type(exc).__name__}: {exc}"
    try:
        import subprocess as sp

        sha = sp.check_output(
            ["git", "rev-parse", "HEAD"], cwd=str(REPO_ROOT), text=True
        ).strip()
        branch = sp.check_output(
            ["git", "branch", "--show-current"], cwd=str(REPO_ROOT), text=True
        ).strip()
        info["repo_git_sha"] = sha
        info["repo_branch"] = branch
    except Exception as exc:  # noqa: BLE001
        info["repo_git_error"] = f"{type(exc).__name__}: {exc}"
    return info


def _sess_options(intra_op: int):
    import onnxruntime as ort

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = int(intra_op)
    opts.inter_op_num_threads = 1
    opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    return opts


def _score_batch(hyps: list[tuple[str, str, float, float]]) -> dict[str, float | None]:
    from jazz_scribe.selftest.normalize import normalize_text
    from jazz_scribe.selftest.scorer import cer, wer

    if not hyps:
        return {"mean_wer": None, "mean_cer": None, "rtf": None, "audio_s": 0.0, "asr_s": 0.0}
    wers = [wer(normalize_text(r), normalize_text(h)) for r, h, _, _ in hyps]
    cers = [cer(normalize_text(r), normalize_text(h)) for r, h, _, _ in hyps]
    audio = sum(a for _, _, a, _ in hyps)
    asr = sum(s for _, _, _, s in hyps)
    return {
        "mean_wer": round(sum(wers) / len(wers), 6),
        "mean_cer": round(sum(cers) / len(cers), 6),
        "rtf": round(asr / audio, 4) if audio > 0 else None,
        "audio_s": round(audio, 3),
        "asr_s": round(asr, 3),
    }


def _collect_items(
    corpora: tuple[str, ...] | list[str],
) -> tuple[list[tuple[str, Any, Path]], list[dict[str, str]]]:
    from jazz_scribe.selftest.corpus import load_corpus

    items: list[tuple[str, Any, Path]] = []
    skipped: list[dict[str, str]] = []
    for cid in corpora:
        try:
            corpus = load_corpus(cid)
        except FileNotFoundError as exc:
            skipped.append({"corpus_id": cid, "reason": str(exc)})
            continue
        n = 0
        for utt in corpus.utterances:
            if utt.audio_wav and Path(utt.audio_wav).is_file():
                items.append((cid, utt, Path(utt.audio_wav)))
                n += 1
        if n == 0:
            skipped.append({"corpus_id": cid, "reason": "no wav fixtures under fixtures/audio/"})
    return items, skipped


def _hyp_from_official(result: Any) -> str:
    if isinstance(result, dict):
        for key in ("e2e", "raw", "text"):
            val = result.get(key)
            if isinstance(val, list) and val:
                return str(val[0] or "").strip()
            if isinstance(val, str):
                return val.strip()
    return str(result or "").strip()


def _hyp_onnx_asr(model: Any, wav: Path) -> str:
    out = model.recognize(str(wav))
    if hasattr(out, "__iter__") and not isinstance(out, (str, dict, bytes)):
        parts: list[str] = []
        try:
            for item in out:
                if isinstance(item, str):
                    parts.append(item.strip())
                elif isinstance(item, dict):
                    parts.append(str(item.get("text") or "").strip())
                elif hasattr(item, "text"):
                    parts.append(str(item.text or "").strip())
            return " ".join(p for p in parts if p).strip()
        except TypeError:
            pass
    if isinstance(out, str):
        return out.strip()
    if isinstance(out, dict):
        return str(out.get("text") or out.get("raw") or "").strip()
    if hasattr(out, "text"):
        return str(out.text or "").strip()
    return str(out or "").strip()


# ---------------------------------------------------------------------------
# Official export
# ---------------------------------------------------------------------------


def export_official_fp32(onnx_dir: Path, model_id: str = "v4_rnnt") -> dict[str, Any]:
    """Run salute-developers/GigaAM ``Model.to_onnx`` (FP32)."""
    out: dict[str, Any] = {
        "status": "SKIPPED",
        "model_id": model_id,
        "dir": str(onnx_dir),
        "reason": None,
        "files": [],
        "sha256": {},
        "size_bytes": {},
        "export_wall_s": None,
        "dtype": "float32",
        "notes": [
            "Official to_onnx exports FP32 graphs (encoder + advance for RNNT).",
            "No official INT8 quantization recipe in salute-developers/GigaAM.",
        ],
    }
    try:
        import gigaam
        import torch
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"import failed: {type(exc).__name__}: {exc}"
        return out

    names = list(getattr(gigaam, "_MODEL_NAMES", []) or [])
    if model_id not in names:
        out["reason"] = (
            f"gigaam lacks {model_id!r} in _MODEL_NAMES={names!r}; "
            "need git+https://github.com/salute-developers/GigaAM on PYTHONPATH "
            "(PyPI gigaam==0.1.0 only has v1/v2)."
        )
        return out

    onnx_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    try:
        # fp16_encoder=False avoids CUDA-only half path on CPU hosts.
        model = gigaam.load_model(model_id, fp16_encoder=False)
        model.to_onnx(str(onnx_dir), dtype=torch.float32)
    except TypeError:
        try:
            model = gigaam.load_model(model_id)
            model.to_onnx(str(onnx_dir))
        except Exception as exc:  # noqa: BLE001
            out["reason"] = f"to_onnx failed: {type(exc).__name__}: {exc}"
            return out
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"to_onnx failed: {type(exc).__name__}: {exc}"
        return out
    out["export_wall_s"] = round(time.perf_counter() - t0, 3)

    files = sorted(onnx_dir.iterdir())
    out["files"] = [p.name for p in files if p.is_file()]
    for p in files:
        if p.is_file() and p.suffix in {".onnx", ".yaml", ".model"}:
            out["sha256"][p.name] = _sha256(p)
            out["size_bytes"][p.name] = p.stat().st_size
    if not any(n.endswith(".onnx") for n in out["files"]):
        out["reason"] = "to_onnx returned without .onnx files"
        return out
    out["status"] = "OK"
    out["reason"] = None
    return out


def derive_experimental_int8(fp32_dir: Path, int8_dir: Path) -> dict[str, Any]:
    """ORT dynamic quantize of official encoder — **not** an official Sber recipe."""
    out: dict[str, Any] = {
        "status": "SKIPPED",
        "reason": None,
        "dir": str(int8_dir),
        "provenance": (
            "experimental: onnxruntime.quantization.quantize_dynamic QUInt8 on "
            "official v4_rnnt_encoder.onnx; advance/tokenizers copied FP32"
        ),
        "trust": "UNTRUSTED — not official INT8; for ΔWER research only",
        "files": [],
        "sha256": {},
        "size_bytes": {},
    }
    enc = fp32_dir / "v4_rnnt_encoder.onnx"
    if not enc.is_file():
        out["reason"] = f"missing official encoder at {enc}"
        return out
    try:
        from onnxruntime.quantization import QuantType, quantize_dynamic
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"onnxruntime.quantization import: {type(exc).__name__}: {exc}"
        return out

    if int8_dir.exists():
        shutil.rmtree(int8_dir)
    int8_dir.mkdir(parents=True, exist_ok=True)
    for p in fp32_dir.iterdir():
        if p.is_file() and not (p.name.endswith(".onnx") and "encoder" in p.name):
            shutil.copy2(p, int8_dir / p.name)
    try:
        quantize_dynamic(
            str(enc),
            str(int8_dir / "v4_rnnt_encoder.onnx"),
            weight_type=QuantType.QUInt8,
        )
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"quantize_dynamic failed: {type(exc).__name__}: {exc}"
        return out

    for p in int8_dir.iterdir():
        if p.is_file():
            out["files"].append(p.name)
            if p.suffix in {".onnx", ".yaml", ".model"}:
                out["sha256"][p.name] = _sha256(p)
                out["size_bytes"][p.name] = p.stat().st_size
    out["status"] = "OK"
    return out


def official_int8_recipe_status() -> dict[str, Any]:
    return {
        "status": "SKIPPED",
        "reason": (
            "salute-developers/GigaAM Model.to_onnx / export_onnx accept torch.float32 "
            "(and float16 for CUDA encoder paths) only; repository has no official "
            "INT8 / QDQ export or calibration recipe for v4_rnnt as of the cloned tip."
        ),
        "official_fp32": "available via to_onnx",
        "community_int8": "istupakov/gigaam-v4-onnx quantization=int8 via onnx_asr (MIT card; not Sber)",
        "experimental_ort_dynamic": (
            "optional --derive-int8 path; labeled UNTRUSTED in raw JSON"
        ),
    }


# ---------------------------------------------------------------------------
# ASR runners
# ---------------------------------------------------------------------------


def _purge_gigaam_modules() -> None:
    """Drop cached gigaam imports so PyPI 0.1.0 can load for C0 after git GigaAM."""
    for key in list(sys.modules):
        if key == "gigaam" or key.startswith("gigaam."):
            del sys.modules[key]


def run_prod(items: list[tuple[str, Any, Path]], intra_op: int) -> RunResult:
    cfg_id = f"C0_prod_v2_rnnt_torch_intra{intra_op}"
    # Product engine expects PyPI gigaam==0.1.0, not git salute-developers/GigaAM.
    removed: list[str] = []
    for p in list(sys.path):
        if p and ("GigaAM" in Path(p).parts or Path(p).name == "GigaAM"):
            sys.path.remove(p)
            removed.append(p)
    _purge_gigaam_modules()
    try:
        try:
            from jazz_scribe.asr.config import AsrConfig
            from jazz_scribe.asr.gigaam_engine import GigaAMEngine
            from jazz_scribe.selftest.offline import transcribe_utterance_wav
        except Exception as exc:  # noqa: BLE001
            return RunResult(cfg_id, intra_op, "BLOCKED", reason=f"import: {exc}")

        os.environ["JAZZ_ASR_CPU_THREADS"] = str(intra_op)
        t_cold0 = time.perf_counter()
        try:
            engine = GigaAMEngine(
                AsrConfig(engine="gigaam", profile="balanced", model="v2_rnnt", language="ru")
            )
        except Exception as exc:  # noqa: BLE001
            return RunResult(
                cfg_id, intra_op, "BLOCKED", reason=f"load: {type(exc).__name__}: {exc}"
            )
        cold = time.perf_counter() - t_cold0

        rows: list[tuple[str, str, float, float]] = []
        first_lat: float | None = None
        wall0 = time.perf_counter()
        cpu0 = _cpu()
        try:
            for _cid, utt, wav in items:
                audio_s = _wav_dur(wav)
                t0 = time.perf_counter()
                hyp = transcribe_utterance_wav(engine, utt, wav)
                dt = time.perf_counter() - t0
                if first_lat is None:
                    first_lat = dt
                rows.append((utt.text, (hyp.text or "").strip(), audio_s, dt))
        except Exception as exc:  # noqa: BLE001
            return RunResult(
                cfg_id,
                intra_op,
                "BLOCKED",
                reason=f"transcribe: {type(exc).__name__}: {exc}",
                cold_start_s=round(cold, 3),
            )
        wall = time.perf_counter() - wall0
        cpu1 = _cpu()
        metrics = _score_batch(rows)
        cpu_s = max(0.0, (cpu1[0] - cpu0[0]) + (cpu1[1] - cpu0[1]))
        audio = float(metrics["audio_s"] or 0.0)
        return RunResult(
            config_id=cfg_id,
            intra_op=intra_op,
            status="OK",
            mean_wer=metrics["mean_wer"],  # type: ignore[arg-type]
            mean_cer=metrics["mean_cer"],  # type: ignore[arg-type]
            rtf=metrics["rtf"],  # type: ignore[arg-type]
            cpu_s_per_audio_min=round(cpu_s / (audio / 60.0), 3) if audio > 0 else None,
            peak_rss_mb=_peak_rss_mb(),
            audio_s=metrics["audio_s"],  # type: ignore[arg-type]
            wall_s=round(wall, 3),
            cold_start_s=round(cold, 3),
            first_segment_latency_s=round(first_lat, 3) if first_lat is not None else None,
            utterances=len(rows),
            packages={"backend": "gigaam PyTorch GigaAMEngine", "model": "v2_rnnt"},
            provenance="production AS-IS baseline (not migration)",
            notes=[
                "product default path; balanced profile; PyPI gigaam isolated from git GigaAM"
            ],
        )
    finally:
        for p in reversed(removed):
            if p not in sys.path:
                sys.path.insert(0, p)
        _purge_gigaam_modules()


def run_official_onnx(
    *,
    config_id: str,
    onnx_dir: Path,
    model_id: str,
    intra_op: int,
    items: list[tuple[str, Any, Path]],
    provenance: str,
    notes: list[str] | None = None,
) -> RunResult:
    try:
        from gigaam.onnx_utils import infer_onnx, load_onnx
    except Exception as exc:  # noqa: BLE001
        return RunResult(
            config_id,
            intra_op,
            "BLOCKED",
            reason=(
                f"gigaam.onnx_utils import failed: {type(exc).__name__}: {exc}. "
                "Need git GigaAM on PYTHONPATH."
            ),
        )
    if not onnx_dir.is_dir():
        return RunResult(
            config_id, intra_op, "SKIPPED", reason=f"onnx_dir missing: {onnx_dir}"
        )

    os.environ.setdefault("OMP_NUM_THREADS", str(intra_op))
    os.environ.setdefault("ORT_INTRA_OP_NUM_THREADS", str(intra_op))
    t_cold0 = time.perf_counter()
    try:
        sessions, cfg = load_onnx(str(onnx_dir), model_id)
    except Exception as exc:  # noqa: BLE001
        return RunResult(
            config_id,
            intra_op,
            "BLOCKED",
            reason=f"load_onnx: {type(exc).__name__}: {exc}",
        )
    cold = time.perf_counter() - t_cold0

    rows: list[tuple[str, str, float, float]] = []
    first_lat: float | None = None
    wall0 = time.perf_counter()
    cpu0 = _cpu()
    try:
        for _cid, utt, wav in items:
            audio_s = _wav_dur(wav)
            t0 = time.perf_counter()
            result = infer_onnx([str(wav)], cfg, sessions)
            hyp = _hyp_from_official(result)
            dt = time.perf_counter() - t0
            if first_lat is None:
                first_lat = dt
            rows.append((utt.text, hyp, audio_s, dt))
    except Exception as exc:  # noqa: BLE001
        return RunResult(
            config_id,
            intra_op,
            "BLOCKED",
            reason=f"infer_onnx: {type(exc).__name__}: {exc}",
            cold_start_s=round(cold, 3),
        )
    wall = time.perf_counter() - wall0
    cpu1 = _cpu()
    metrics = _score_batch(rows)
    cpu_s = max(0.0, (cpu1[0] - cpu0[0]) + (cpu1[1] - cpu0[1]))
    audio = float(metrics["audio_s"] or 0.0)
    return RunResult(
        config_id=config_id,
        intra_op=intra_op,
        status="OK",
        mean_wer=metrics["mean_wer"],  # type: ignore[arg-type]
        mean_cer=metrics["mean_cer"],  # type: ignore[arg-type]
        rtf=metrics["rtf"],  # type: ignore[arg-type]
        cpu_s_per_audio_min=round(cpu_s / (audio / 60.0), 3) if audio > 0 else None,
        peak_rss_mb=_peak_rss_mb(),
        audio_s=metrics["audio_s"],  # type: ignore[arg-type]
        wall_s=round(wall, 3),
        cold_start_s=round(cold, 3),
        first_segment_latency_s=round(first_lat, 3) if first_lat is not None else None,
        utterances=len(rows),
        packages={
            "backend": "gigaam.onnx_utils.load_onnx+infer_onnx + ORT",
            "model": model_id,
            "onnx_dir": str(onnx_dir),
            "intra_op_env": intra_op,
        },
        provenance=provenance,
        notes=list(notes or []),
    )


def run_onnx_asr(
    *,
    config_id: str,
    model_name: str,
    quantization: str | None,
    intra_op: int,
    items: list[tuple[str, Any, Path]],
    use_silero_vad: bool,
) -> RunResult:
    try:
        import onnx_asr
    except Exception as exc:  # noqa: BLE001
        return RunResult(config_id, intra_op, "BLOCKED", reason=f"onnx_asr import: {exc}")

    opts = _sess_options(intra_op)
    t_cold0 = time.perf_counter()
    try:
        model = onnx_asr.load_model(
            model_name,
            quantization=quantization,
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )
        vad = None
        if use_silero_vad:
            vad = onnx_asr.load_vad(
                "silero",
                sess_options=opts,
                providers=["CPUExecutionProvider"],
            )
            model = model.with_vad(vad)
    except Exception as exc:  # noqa: BLE001
        return RunResult(
            config_id,
            intra_op,
            "BLOCKED",
            reason=f"load_model/vad: {type(exc).__name__}: {exc}",
        )
    cold = time.perf_counter() - t_cold0

    rows: list[tuple[str, str, float, float]] = []
    first_lat: float | None = None
    vad_empty = 0
    trim_fracs: list[float] = []
    wall0 = time.perf_counter()
    cpu0 = _cpu()
    try:
        for _cid, utt, wav in items:
            audio_s = _wav_dur(wav)
            t0 = time.perf_counter()
            if vad is not None:
                try:
                    segs = list(vad.segment(str(wav)))
                    speech_s = 0.0
                    for pair in segs:
                        if isinstance(pair, tuple) and len(pair) == 2:
                            if isinstance(pair[0], (int, float)) and isinstance(
                                pair[1], (int, float)
                            ):
                                s, e = float(pair[0]), float(pair[1])
                            elif isinstance(pair[1], tuple) and len(pair[1]) == 2:
                                s, e = float(pair[1][0]), float(pair[1][1])
                            else:
                                continue
                            speech_s += max(0.0, e - s)
                    if audio_s > 0:
                        trim_fracs.append(max(0.0, 1.0 - (speech_s / audio_s)))
                    if not segs:
                        vad_empty += 1
                        dt = time.perf_counter() - t0
                        if first_lat is None:
                            first_lat = dt
                        rows.append((utt.text, "", audio_s, dt))
                        continue
                except Exception:  # noqa: BLE001
                    pass
            hyp = _hyp_onnx_asr(model, wav)
            dt = time.perf_counter() - t0
            if first_lat is None:
                first_lat = dt
            rows.append((utt.text, hyp, audio_s, dt))
    except Exception as exc:  # noqa: BLE001
        return RunResult(
            config_id,
            intra_op,
            "BLOCKED",
            reason=f"recognize: {type(exc).__name__}: {exc}",
            cold_start_s=round(cold, 3),
        )
    wall = time.perf_counter() - wall0
    cpu1 = _cpu()
    metrics = _score_batch(rows)
    cpu_s = max(0.0, (cpu1[0] - cpu0[0]) + (cpu1[1] - cpu0[1]))
    audio = float(metrics["audio_s"] or 0.0)
    notes = [
        "ONNX via onnx_asr hub (default istupakov/gigaam-v4-onnx)",
        "INT8 = community pre-quantized — not official Sber to_onnx",
    ]
    if use_silero_vad:
        notes.append(
            "Silero via model.with_vad; vad_trimmed_fraction_mean = 1 - speech/audio"
        )
    return RunResult(
        config_id=config_id,
        intra_op=intra_op,
        status="OK",
        mean_wer=metrics["mean_wer"],  # type: ignore[arg-type]
        mean_cer=metrics["mean_cer"],  # type: ignore[arg-type]
        rtf=metrics["rtf"],  # type: ignore[arg-type]
        cpu_s_per_audio_min=round(cpu_s / (audio / 60.0), 3) if audio > 0 else None,
        peak_rss_mb=_peak_rss_mb(),
        audio_s=metrics["audio_s"],  # type: ignore[arg-type]
        wall_s=round(wall, 3),
        cold_start_s=round(cold, 3),
        first_segment_latency_s=round(first_lat, 3) if first_lat is not None else None,
        utterances=len(rows),
        vad_empty_segments=vad_empty,
        vad_trimmed_fraction_mean=(
            round(sum(trim_fracs) / len(trim_fracs), 4) if trim_fracs else None
        ),
        packages={
            "backend": "onnx_asr+onnxruntime CPUExecutionProvider",
            "model": model_name,
            "quantization": quantization or "fp32",
            "silero_vad": use_silero_vad,
        },
        provenance="community HF istupakov/gigaam-v4-onnx",
        notes=notes,
    )


# ---------------------------------------------------------------------------
# Cold-process RSS worker (invoked as __main__ --worker-*)
# ---------------------------------------------------------------------------


def _worker_dispatch(argv: list[str]) -> int:
    """Fresh-process cold start / RSS measurement; prints one JSON object."""
    parser = argparse.ArgumentParser(prog="stage1-worker")
    parser.add_argument("--worker-kind", required=True)
    parser.add_argument("--intra-op", type=int, default=4)
    parser.add_argument("--onnx-dir", type=Path, default=None)
    parser.add_argument("--model-id", default="v4_rnnt")
    parser.add_argument("--onnx-asr-model", default="gigaam-v4-e2e-rnnt")
    parser.add_argument("--quantization", default=None)
    parser.add_argument("--silero", action="store_true")
    parser.add_argument("--max-utt", type=int, default=8)
    args = parser.parse_args(argv)

    items, _ = _collect_items(DEFAULT_CORPORA)
    sample = items[: max(1, args.max_utt)]
    quant = None if args.quantization in (None, "", "None", "none") else args.quantization

    if args.worker_kind == "prod":
        r = run_prod(sample, args.intra_op)
    elif args.worker_kind == "official":
        if args.onnx_dir is None:
            print(json.dumps({"status": "SKIPPED", "reason": "--onnx-dir required"}))
            return 0
        r = run_official_onnx(
            config_id="iso_official",
            onnx_dir=args.onnx_dir,
            model_id=args.model_id,
            intra_op=args.intra_op,
            items=sample,
            provenance="worker",
        )
    elif args.worker_kind == "onnx_asr":
        r = run_onnx_asr(
            config_id="iso_onnx_asr",
            model_name=args.onnx_asr_model,
            quantization=quant,
            intra_op=args.intra_op,
            items=sample,
            use_silero_vad=bool(args.silero),
        )
    else:
        print(json.dumps({"status": "SKIPPED", "reason": f"unknown kind {args.worker_kind}"}))
        return 0

    print(
        json.dumps(
            {
                "status": r.status,
                "reason": r.reason,
                "config_id": r.config_id,
                "peak_rss_mb": r.peak_rss_mb,
                "cold_start_s": r.cold_start_s,
                "mean_wer": r.mean_wer,
                "rtf": r.rtf,
                "utterances": r.utterances,
            },
            ensure_ascii=False,
        )
    )
    return 0


def run_isolated(
    *,
    kind: str,
    intra_op: int,
    onnx_dir: Path | None = None,
    model_id: str = "v4_rnnt",
    onnx_asr_model: str = "gigaam-v4-e2e-rnnt",
    quantization: str | None = None,
    silero: bool = False,
    max_utt: int = 8,
    gigaam_src: Path | None = None,
) -> dict[str, Any]:
    env = os.environ.copy()
    py_path = [str(SRC)]
    # Prod baseline must see PyPI gigaam only; official workers need git GigaAM.
    if kind != "prod" and gigaam_src and gigaam_src.is_dir():
        py_path.insert(0, str(gigaam_src.resolve()))
    existing = env.get("PYTHONPATH", "")
    # Strip any GigaAM clone from inherited PYTHONPATH for prod workers.
    if kind == "prod" and existing:
        kept = [
            p
            for p in existing.split(os.pathsep)
            if p and "GigaAM" not in Path(p).parts and Path(p).name != "GigaAM"
        ]
        existing = os.pathsep.join(kept)
    env["PYTHONPATH"] = os.pathsep.join(py_path + ([existing] if existing else []))

    cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--worker-kind",
        kind,
        "--intra-op",
        str(intra_op),
        "--max-utt",
        str(max_utt),
    ]
    if onnx_dir is not None:
        cmd.extend(["--onnx-dir", str(onnx_dir)])
    cmd.extend(["--model-id", model_id])
    cmd.extend(["--onnx-asr-model", onnx_asr_model])
    if quantization:
        cmd.extend(["--quantization", quantization])
    if silero:
        cmd.append("--silero")

    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            env=env,
            cwd=str(REPO_ROOT),
            timeout=1800,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "status": "BLOCKED",
            "reason": "isolated worker timeout 1800s",
            "wall_s": round(time.perf_counter() - t0, 3),
        }
    wall = time.perf_counter() - t0
    line = ""
    for raw in reversed(proc.stdout.splitlines()):
        raw = raw.strip()
        if raw.startswith("{") and raw.endswith("}"):
            line = raw
            break
    if not line:
        return {
            "status": "BLOCKED",
            "reason": f"no JSON from worker rc={proc.returncode}; stderr={proc.stderr[-800:]}",
            "wall_s": round(wall, 3),
        }
    try:
        payload = json.loads(line)
    except json.JSONDecodeError as exc:
        return {
            "status": "BLOCKED",
            "reason": f"JSON decode: {exc}; line={line[:200]}",
            "wall_s": round(wall, 3),
        }
    payload["isolated_wall_s"] = round(wall, 3)
    payload["worker_rc"] = proc.returncode
    return payload


# ---------------------------------------------------------------------------
# Silero crosstalk on synthetic overlays
# ---------------------------------------------------------------------------


def _read_pcm16(path: Path) -> tuple[bytes, int]:
    with wave.open(str(path), "rb") as wf:
        assert wf.getsampwidth() == 2
        assert wf.getnchannels() == 1
        rate = wf.getframerate()
        return wf.readframes(wf.getnframes()), rate


def _write_pcm16(path: Path, pcm: bytes, rate: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm)


def _mix_overlap(
    a: bytes, b: bytes, rate: int, overlap_ms: int = 400, gap_ms: int = 80
) -> bytes:
    """A then overlapping B (crosstalk proxy); mono int16 little-endian."""
    import array

    aa = array.array("h")
    aa.frombytes(a)
    bb = array.array("h")
    bb.frombytes(b)
    overlap = int(rate * overlap_ms / 1000)
    gap = int(rate * gap_ms / 1000)
    start_b = max(0, len(aa) - overlap)
    total = max(len(aa), start_b + gap + len(bb))
    out = array.array("h", [0] * total)
    for i, sample in enumerate(aa):
        out[i] = sample
    for i, sample in enumerate(bb):
        idx = start_b + gap + i
        if idx >= total:
            break
        mixed = int(out[idx]) + int(sample)
        if mixed > 32767:
            mixed = 32767
        elif mixed < -32768:
            mixed = -32768
        out[idx] = mixed
    return out.tobytes()


def _add_noise(pcm: bytes, snr_db: float = 10.0) -> bytes:
    import array
    import math
    import random

    samples = array.array("h")
    samples.frombytes(pcm)
    if not samples:
        return pcm
    power = sum(float(s) * float(s) for s in samples) / len(samples)
    if power <= 0:
        return pcm
    noise_power = power / (10 ** (snr_db / 10.0))
    sigma = math.sqrt(noise_power)
    out = array.array("h")
    rng = random.Random(42)
    for s in samples:
        n = int(rng.gauss(0.0, sigma))
        v = int(s) + n
        if v > 32767:
            v = 32767
        elif v < -32768:
            v = -32768
        out.append(v)
    return out.tobytes()


def _tokens(text: str) -> list[str]:
    from jazz_scribe.selftest.normalize import normalize_text

    return [t for t in normalize_text(text).split() if t]


def _lexical_cuts(ref_words: list[str], full_hyp: str, vad_hyp: str) -> dict[str, Any]:
    full_toks = set(_tokens(full_hyp))
    vad_toks = set(_tokens(vad_hyp))
    # Words present in non-VAD hyp but missing after VAD path → cut/drop proxy
    dropped_from_full = sorted(full_toks - vad_toks)
    # Ref words missing only in VAD path (present in full)
    ref_set = set(ref_words)
    missing_vad_only = sorted((ref_set & full_toks) - vad_toks)
    return {
        "ref_word_count": len(ref_words),
        "full_hyp_words": len(full_toks),
        "vad_hyp_words": len(vad_toks),
        "dropped_vs_full": dropped_from_full,
        "dropped_vs_full_count": len(dropped_from_full),
        "ref_missing_vad_only": missing_vad_only,
        "ref_missing_vad_only_count": len(missing_vad_only),
    }


def build_synthetic_overlays(cache_dir: Path, items: list[tuple[str, Any, Path]]) -> list[dict[str, Any]]:
    """Build overlap + noise overlays from existing fixture WAVs (no real audio)."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    # Prefer short smoke_ru clips
    smoke = [(c, u, p) for c, u, p in items if c == "smoke_ru"]
    if len(smoke) < 2:
        smoke = items[:4]
    overlays: list[dict[str, Any]] = []
    pairs = [
        (0, 1, "overlap_ab"),
        (1, 2, "overlap_bc"),
        (0, 2, "overlap_ac"),
    ]
    for i, j, tag in pairs:
        if i >= len(smoke) or j >= len(smoke):
            continue
        _, ua, pa = smoke[i]
        _, ub, pb = smoke[j]
        try:
            pcm_a, rate_a = _read_pcm16(pa)
            pcm_b, rate_b = _read_pcm16(pb)
        except Exception as exc:  # noqa: BLE001
            overlays.append({"id": tag, "status": "SKIPPED", "reason": str(exc)})
            continue
        if rate_a != rate_b:
            overlays.append(
                {
                    "id": tag,
                    "status": "SKIPPED",
                    "reason": f"sample rate mismatch {rate_a} vs {rate_b}",
                }
            )
            continue
        mixed = _mix_overlap(pcm_a, pcm_b, rate_a)
        noisy = _add_noise(mixed, snr_db=12.0)
        out_path = cache_dir / f"synth_{tag}.wav"
        noise_path = cache_dir / f"synth_{tag}_noise.wav"
        _write_pcm16(out_path, mixed, rate_a)
        _write_pcm16(noise_path, noisy, rate_a)
        ref = f"{ua.text} {ub.text}"
        overlays.append(
            {
                "id": tag,
                "status": "OK",
                "wav": str(out_path),
                "wav_noise": str(noise_path),
                "ref": ref,
                "source_a": str(pa),
                "source_b": str(pb),
                "rate": rate_a,
                "duration_s": round(len(mixed) / 2 / rate_a, 3),
            }
        )
    # Standalone noise on single utterance (proxy for noise_ru missing wav)
    if smoke:
        _, u0, p0 = smoke[0]
        pcm, rate = _read_pcm16(p0)
        noisy = _add_noise(pcm, snr_db=8.0)
        npath = cache_dir / "synth_single_noise.wav"
        _write_pcm16(npath, noisy, rate)
        overlays.append(
            {
                "id": "single_noise",
                "status": "OK",
                "wav": str(npath),
                "wav_noise": str(npath),
                "ref": u0.text,
                "source_a": str(p0),
                "source_b": None,
                "rate": rate,
                "duration_s": round(len(noisy) / 2 / rate, 3),
            }
        )
    return overlays


def run_silero_crosstalk(
    overlays: list[dict[str, Any]],
    *,
    intra_op: int = 4,
) -> dict[str, Any]:
    """Lexical cut / crosstalk proxy: full-file vs Silero-segmented ASR."""
    report: dict[str, Any] = {
        "status": "SKIPPED",
        "reason": None,
        "method": (
            "Compare onnx_asr gigaam-v4-e2e-rnnt int8 hyp on full WAV vs "
            "model.with_vad(silero); count tokens dropped vs full hyp and "
            "ref words lost only on VAD path. Overlays are synthetic mixes "
            "of selftest fixture WAVs (no real meetings)."
        ),
        "cases": [],
    }
    ok_overlays = [o for o in overlays if o.get("status") == "OK" and o.get("wav")]
    if not ok_overlays:
        report["reason"] = "no synthetic overlays available"
        return report
    try:
        import onnx_asr
    except Exception as exc:  # noqa: BLE001
        report["reason"] = f"onnx_asr import: {exc}"
        return report

    opts = _sess_options(intra_op)
    try:
        base = onnx_asr.load_model(
            "gigaam-v4-e2e-rnnt",
            quantization="int8",
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )
        vad = onnx_asr.load_vad(
            "silero", sess_options=opts, providers=["CPUExecutionProvider"]
        )
        with_vad = base.with_vad(vad)
    except Exception as exc:  # noqa: BLE001
        report["status"] = "BLOCKED"
        report["reason"] = f"load: {type(exc).__name__}: {exc}"
        return report

    cases: list[dict[str, Any]] = []
    for ov in ok_overlays:
        for key in ("wav", "wav_noise"):
            path = ov.get(key)
            if not path or not Path(path).is_file():
                continue
            case_id = f"{ov['id']}:{Path(path).name}"
            try:
                segs = list(vad.segment(str(path)))
            except Exception as exc:  # noqa: BLE001
                cases.append(
                    {"id": case_id, "status": "BLOCKED", "reason": f"vad.segment: {exc}"}
                )
                continue
            try:
                hyp_full = _hyp_onnx_asr(base, Path(path))
                hyp_vad = _hyp_onnx_asr(with_vad, Path(path))
            except Exception as exc:  # noqa: BLE001
                cases.append(
                    {
                        "id": case_id,
                        "status": "BLOCKED",
                        "reason": f"recognize: {type(exc).__name__}: {exc}",
                    }
                )
                continue
            cuts = _lexical_cuts(_tokens(str(ov.get("ref") or "")), hyp_full, hyp_vad)
            speech_s = 0.0
            for pair in segs:
                if isinstance(pair, tuple) and len(pair) == 2:
                    if isinstance(pair[0], (int, float)) and isinstance(pair[1], (int, float)):
                        speech_s += max(0.0, float(pair[1]) - float(pair[0]))
                    elif isinstance(pair[1], tuple) and len(pair[1]) == 2:
                        speech_s += max(0.0, float(pair[1][1]) - float(pair[1][0]))
            dur = float(ov.get("duration_s") or _wav_dur(Path(path)))
            cases.append(
                {
                    "id": case_id,
                    "status": "OK",
                    "wav": path,
                    "ref": ov.get("ref"),
                    "hyp_full": hyp_full,
                    "hyp_vad": hyp_vad,
                    "vad_segments": len(segs),
                    "vad_speech_s": round(speech_s, 3),
                    "vad_trim_fraction": round(max(0.0, 1.0 - speech_s / dur), 4)
                    if dur > 0
                    else None,
                    "lexical": cuts,
                }
            )

    report["cases"] = cases
    ok_cases = [c for c in cases if c.get("status") == "OK"]
    if not ok_cases:
        report["status"] = "BLOCKED"
        report["reason"] = "all crosstalk cases failed"
        return report
    report["status"] = "OK"
    report["summary"] = {
        "cases_ok": len(ok_cases),
        "mean_dropped_vs_full": round(
            sum(c["lexical"]["dropped_vs_full_count"] for c in ok_cases) / len(ok_cases), 3
        ),
        "mean_ref_missing_vad_only": round(
            sum(c["lexical"]["ref_missing_vad_only_count"] for c in ok_cases) / len(ok_cases),
            3,
        ),
        "mean_vad_trim_fraction": round(
            sum(float(c["vad_trim_fraction"] or 0.0) for c in ok_cases) / len(ok_cases), 4
        ),
        "total_vad_empty": sum(1 for c in ok_cases if c.get("vad_segments") == 0),
    }
    return report


# ---------------------------------------------------------------------------
# Gates
# ---------------------------------------------------------------------------


def compute_gates(runs: list[dict[str, Any]]) -> dict[str, Any]:
    def find(prefix: str, intra: int | None = 4) -> dict[str, Any] | None:
        for r in runs:
            if r.get("status") != "OK":
                continue
            cid = str(r.get("config_id") or "")
            if not cid.startswith(prefix):
                continue
            if intra is None or r.get("intra_op") == intra:
                return r
        return None

    c1 = find("C1_official_fp32")
    c2a = find("C2a_community_int8")
    c2b = find("C2b_experimental_official_int8")
    gates: dict[str, Any] = {}

    def dwer(a: dict[str, Any] | None, b: dict[str, Any] | None, name: str) -> None:
        if not a or not b or a.get("mean_wer") is None or b.get("mean_wer") is None:
            gates[name] = {
                "status": "SKIPPED",
                "reason": "missing OK runs for pair",
            }
            return
        delta_pp = (float(b["mean_wer"]) - float(a["mean_wer"])) * 100.0
        gates[name] = {
            "status": "PASS" if delta_pp <= 0.5 else "FAIL",
            "delta_wer_pp": round(delta_pp, 3),
            "wer_fp32": a["mean_wer"],
            "wer_int8": b["mean_wer"],
            "threshold_pp": 0.5,
            "fp32_config": a.get("config_id"),
            "int8_config": b.get("config_id"),
        }

    # Primary gate from plan: INT8−FP32; report both community and experimental
    dwer(c1, c2a, "delta_wer_community_int8_minus_official_fp32")
    dwer(c1, c2b, "delta_wer_experimental_ort_int8_minus_official_fp32")
    # Community FP32 via onnx_asr if present
    c1_comm = find("C1b_community_fp32")
    dwer(c1_comm, c2a, "delta_wer_community_int8_minus_community_fp32")
    return gates


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # Worker mode: early dispatch (args start with --worker-kind)
    if any(a == "--worker-kind" or a.startswith("--worker-kind=") for a in argv):
        return _worker_dispatch(argv)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=REPO_ROOT / "docs" / "research" / "asr-stage1-spike-raw.json",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=REPO_ROOT / ".cache" / "asr_stage1",
        help="Writable cache for ONNX export + synthetic overlays (gitignored)",
    )
    parser.add_argument(
        "--gigaam-src",
        type=Path,
        default=None,
        help="Path to cloned salute-developers/GigaAM (added to PYTHONPATH)",
    )
    parser.add_argument("--onnx-dir", type=Path, default=None)
    parser.add_argument("--int8-dir", type=Path, default=None)
    parser.add_argument("--export", action="store_true", help="Force official to_onnx export")
    parser.add_argument(
        "--derive-int8",
        action="store_true",
        help="ORT dynamic INT8 from official encoder (experimental/UNTRUSTED)",
    )
    parser.add_argument("--intra-ops", nargs="+", type=int, default=list(INTRA_OPS_DEFAULT))
    parser.add_argument("--skip-prod", action="store_true")
    parser.add_argument("--skip-community", action="store_true")
    parser.add_argument("--skip-crosstalk", action="store_true")
    parser.add_argument("--skip-isolated", action="store_true")
    parser.add_argument("--max-utt", type=int, default=0, help="0 = all fixture wavs")
    parser.add_argument("--model-id", default="v4_rnnt")
    args = parser.parse_args(argv)

    if args.gigaam_src and args.gigaam_src.is_dir():
        p = str(args.gigaam_src.resolve())
        if p not in sys.path:
            sys.path.insert(0, p)

    cache = args.cache_dir
    cache.mkdir(parents=True, exist_ok=True)
    onnx_dir = args.onnx_dir or (cache / "official_fp32")
    int8_dir = args.int8_dir or (cache / "experimental_ort_int8")

    items, corpora_skipped = _collect_items(DEFAULT_CORPORA)
    if args.max_utt > 0:
        items = items[: args.max_utt]

    payload: dict[str, Any] = {
        "schema": SCHEMA,
        "generated_at": _utc(),
        "issue": 251,
        "environment": _env(),
        "privacy": "synthetic selftest fixtures only; no real transcripts",
        "product_default_unchanged": True,
        "corpora": list(DEFAULT_CORPORA),
        "fixture_utt_count": len(items),
        "corpora_skipped": corpora_skipped,
        "official_int8_recipe": official_int8_recipe_status(),
        "official_export": None,
        "experimental_int8": None,
        "runs": [],
        "isolated_rss": [],
        "silero_crosstalk": None,
        "gates": {},
        "windows_owner": {
            "status": "NOT RUN on this host" if sys.platform != "win32" else "host is Windows",
            "launcher": [
                "scripts/run-asr-stage1-spike.ps1",
                "scripts/run-asr-stage1-spike.cmd",
            ],
            "needs": [
                "Windows 10/11 x64, ~16 GB RAM, no admin",
                "Python 3.11+ with venv",
                "git clone https://github.com/salute-developers/GigaAM",
                "pip: torch (CPU), onnxruntime, onnx_asr, soundfile, omegaconf, hydra-core, "
                "sentencepiece, tqdm, numpy<2 preferred for portable ABI",
                "pip install -e .[asr-gigaam] from jazz-scribe for C0 baseline",
                "Set PYTHONPATH=src;<GigaAM_clone>",
                "Network once for HF weights (community INT8 / Silero) and GigaAM checkpoints",
                "Run: .\\scripts\\run-asr-stage1-spike.ps1 -GigaamSrc C:\\src\\GigaAM",
            ],
        },
    }

    # --- Official export ---
    need_export = args.export or not (onnx_dir / f"{args.model_id}_encoder.onnx").is_file()
    if need_export:
        print(f"[export] official to_onnx → {onnx_dir}", flush=True)
        payload["official_export"] = export_official_fp32(onnx_dir, args.model_id)
    else:
        files = sorted(p.name for p in onnx_dir.iterdir() if p.is_file())
        payload["official_export"] = {
            "status": "OK",
            "model_id": args.model_id,
            "dir": str(onnx_dir),
            "files": files,
            "sha256": {
                p.name: _sha256(p)
                for p in onnx_dir.iterdir()
                if p.is_file() and p.suffix in {".onnx", ".yaml", ".model"}
            },
            "size_bytes": {
                p.name: p.stat().st_size
                for p in onnx_dir.iterdir()
                if p.is_file() and p.suffix in {".onnx", ".yaml", ".model"}
            },
            "notes": ["reused existing onnx_dir (pass --export to force redo)"],
            "reason": None,
        }
    print(f"[export] status={payload['official_export'].get('status')}", flush=True)

    if args.derive_int8 and payload["official_export"].get("status") == "OK":
        print(f"[int8] experimental ORT dynamic → {int8_dir}", flush=True)
        payload["experimental_int8"] = derive_experimental_int8(onnx_dir, int8_dir)
    elif args.derive_int8:
        payload["experimental_int8"] = {
            "status": "SKIPPED",
            "reason": "official FP32 export not OK; cannot derive INT8",
        }
    else:
        # Auto-derive if FP32 present (research spike default)
        if payload["official_export"].get("status") == "OK":
            print(f"[int8] experimental ORT dynamic → {int8_dir}", flush=True)
            payload["experimental_int8"] = derive_experimental_int8(onnx_dir, int8_dir)
        else:
            payload["experimental_int8"] = {
                "status": "SKIPPED",
                "reason": "no official FP32 export",
            }

    runs: list[RunResult] = []
    primary_intra = 4 if 4 in args.intra_ops else args.intra_ops[0]

    # Isolated cold RSS FIRST — before in-process matrix so cgroup/ru_maxrss
    # high-water from large FP32 loads cannot pollute worker readings.
    if not args.skip_isolated:
        iso_targets: list[dict[str, Any]] = [
            {"label": "C0_prod", "kind": "prod", "quant": None, "silero": False},
            {
                "label": "C1_official_fp32",
                "kind": "official",
                "quant": None,
                "silero": False,
                "onnx_dir": onnx_dir if payload["official_export"].get("status") == "OK" else None,
            },
            {
                "label": "C2b_experimental_int8",
                "kind": "official",
                "quant": None,
                "silero": False,
                "onnx_dir": int8_dir
                if payload.get("experimental_int8", {}).get("status") == "OK"
                else None,
            },
            {
                "label": "C1b_community_fp32",
                "kind": "onnx_asr",
                "quant": None,
                "silero": False,
                "model": "gigaam-v4-e2e-rnnt",
            },
            {
                "label": "C2a_community_int8",
                "kind": "onnx_asr",
                "quant": "int8",
                "silero": False,
                "model": "gigaam-v4-e2e-rnnt",
            },
            {
                "label": "C3_community_int8_silero",
                "kind": "onnx_asr",
                "quant": "int8",
                "silero": True,
                "model": "gigaam-v4-e2e-rnnt",
            },
        ]
        for t in iso_targets:
            if t["kind"] == "official" and t.get("onnx_dir") is None:
                payload["isolated_rss"].append(
                    {
                        "label": t["label"],
                        "status": "SKIPPED",
                        "reason": "onnx_dir unavailable",
                    }
                )
                continue
            print(f"[iso] {t['label']} intra={primary_intra}", flush=True)
            payload["isolated_rss"].append(
                {
                    "label": t["label"],
                    **run_isolated(
                        kind=t["kind"],
                        intra_op=primary_intra,
                        onnx_dir=t.get("onnx_dir"),
                        onnx_asr_model=t.get("model", "gigaam-v4-e2e-rnnt"),
                        quantization=t.get("quant"),
                        silero=bool(t.get("silero")),
                        max_utt=min(8, len(items) or 8),
                        gigaam_src=args.gigaam_src,
                    ),
                }
            )
        payload["isolated_rss_note"] = (
            "Cold-process peak RSS / cold_start_s from fresh subprocesses run "
            "before the in-process WER matrix. Prefer these over in-matrix peak_rss_mb."
        )

    # C0 prod — once at primary intra (in-process RSS is cumulative — see isolated_rss)
    if not args.skip_prod:
        print(f"[C0] prod v2_rnnt intra={primary_intra}", flush=True)
        runs.append(run_prod(items, primary_intra))

    # C1 official FP32 — matrix
    if payload["official_export"].get("status") == "OK":
        for intra in args.intra_ops:
            print(f"[C1] official FP32 intra={intra}", flush=True)
            runs.append(
                run_official_onnx(
                    config_id=f"C1_official_fp32_intra{intra}",
                    onnx_dir=onnx_dir,
                    model_id=args.model_id,
                    intra_op=intra,
                    items=items,
                    provenance="official salute-developers/GigaAM to_onnx FP32",
                    notes=["trusted FP32 export path"],
                )
            )
    else:
        runs.append(
            RunResult(
                config_id="C1_official_fp32",
                intra_op=None,
                status="SKIPPED",
                reason=payload["official_export"].get("reason"),
            )
        )

    # C2b experimental official INT8
    if payload.get("experimental_int8", {}).get("status") == "OK":
        for intra in args.intra_ops:
            print(f"[C2b] experimental official-derived INT8 intra={intra}", flush=True)
            runs.append(
                run_official_onnx(
                    config_id=f"C2b_experimental_official_int8_intra{intra}",
                    onnx_dir=int8_dir,
                    model_id=args.model_id,
                    intra_op=intra,
                    items=items,
                    provenance=payload["experimental_int8"]["provenance"],
                    notes=[
                        payload["experimental_int8"]["trust"],
                        "NOT an official Sber INT8 recipe",
                    ],
                )
            )
    else:
        runs.append(
            RunResult(
                config_id="C2b_experimental_official_int8",
                intra_op=None,
                status="SKIPPED",
                reason=(payload.get("experimental_int8") or {}).get("reason")
                or "derive-int8 not available",
            )
        )

    if not args.skip_community:
        community_matrix = [
            ("C1b_community_fp32", "gigaam-v4-e2e-rnnt", None, False),
            ("C2a_community_int8", "gigaam-v4-e2e-rnnt", "int8", False),
            ("C3_community_int8_silero", "gigaam-v4-e2e-rnnt", "int8", True),
            ("C4_community_ctc_int8", "gigaam-v4-e2e-ctc", "int8", False),
        ]
        for prefix, model_name, quant, silero in community_matrix:
            for intra in args.intra_ops:
                print(f"[{prefix}] intra={intra}", flush=True)
                runs.append(
                    run_onnx_asr(
                        config_id=f"{prefix}_intra{intra}",
                        model_name=model_name,
                        quantization=quant,
                        intra_op=intra,
                        items=items,
                        use_silero_vad=silero,
                    )
                )

    run_dicts = [asdict(r) for r in runs]
    payload["runs"] = run_dicts
    payload["gates"] = compute_gates(run_dicts)

    # Silero crosstalk
    if not args.skip_crosstalk:
        print("[vad] building synthetic overlays + Silero crosstalk", flush=True)
        overlays = build_synthetic_overlays(cache / "synth_overlays", items)
        payload["silero_crosstalk"] = {
            "overlays": overlays,
            "measurement": run_silero_crosstalk(overlays, intra_op=primary_intra),
        }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[done] wrote {args.out}", flush=True)

    # Console gate summary
    for name, g in payload["gates"].items():
        print(f"  gate {name}: {g.get('status')} {g}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
