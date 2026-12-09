"""Offline selftest: corpus → (optional ASR) → scorer → report (no SaluteJazz room)."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jazz_scribe import __version__
from jazz_scribe.asr.base import AsrEngine
from jazz_scribe.asr.polish import PolishOptions, polish_asr_text
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.selftest.compare import compare_reports, load_report
from jazz_scribe.selftest.corpus import Corpus, Utterance, load_corpus
from jazz_scribe.selftest.report import (
    SelftestReport,
    new_report,
    write_report_json,
    write_report_md,
)
from jazz_scribe.selftest.scorer import (
    HypothesisUtterance,
    ReferenceUtterance,
    ScoreResult,
    score_transcript,
)
from jazz_scribe.selftest.thresholds import (
    default_config_path,
    evaluate_thresholds,
    thresholds_for,
)
from jazz_scribe.selftest.tts import build_tts_provider, wav_duration_seconds, wav_max_rms


def _utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _default_thresholds_path() -> Path:
    return default_config_path()


def refs_from_corpus(corpus: Corpus) -> list[ReferenceUtterance]:
    return [ReferenceUtterance(id=u.id, speaker=u.speaker, text=u.text) for u in corpus.utterances]


def speaker_map_from_corpus(corpus: Corpus) -> dict[str, str]:
    return {k: v.display_name for k, v in corpus.speakers.items()}


def load_hypotheses_jsonl(path: Path) -> list[HypothesisUtterance]:
    hyps: list[HypothesisUtterance] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        row = json.loads(line)
        hyps.append(
            HypothesisUtterance(
                text=str(row.get("text") or ""),
                participant_id=row.get("participant_id"),
                participant_name=row.get("participant_name"),
                t_asr_first=row.get("t_asr_first"),
                t_asr_final=row.get("t_asr_final"),
            )
        )
    return hyps


def perfect_hypotheses_from_corpus(corpus: Corpus) -> list[HypothesisUtterance]:
    """CI fixture: hyp == ref with expected display names (scores WER=0)."""
    smap = speaker_map_from_corpus(corpus)
    return [
        HypothesisUtterance(
            text=u.text,
            participant_id=u.speaker,
            participant_name=smap.get(u.speaker, u.speaker),
        )
        for u in corpus.utterances
    ]


def _read_pcm16(path: Path) -> tuple[bytes, int]:
    from jazz_scribe.audio_io import read_pcm16_wav, warn_unusual_sample_rate

    pcm, rate = read_pcm16_wav(path)
    warn = warn_unusual_sample_rate(rate, path=str(path))
    if warn:
        print(f"selftest offline: {warn}", flush=True)
    return pcm, rate


def transcribe_utterance_wav(
    asr: AsrEngine,
    utt: Utterance,
    wav_path: Path,
) -> HypothesisUtterance:
    pcm, rate = _read_pcm16(wav_path)
    t0 = datetime.now(UTC).timestamp()
    segment = AudioSegment(
        participant_id=utt.speaker,
        seq_start=0,
        seq_end=0,
        sample_rate=rate,
        pcm16_le=pcm,
    )
    text = asr.transcribe(segment).strip()
    t1 = datetime.now(UTC).timestamp()
    return HypothesisUtterance(
        text=text,
        participant_id=utt.speaker,
        participant_name=None,
        t_asr_first=t0,
        t_asr_final=t1,
    )


def run_offline_eval(
    *,
    corpus_id: str = "smoke_ru",
    fixtures_dir: Path | None = None,
    asr: AsrEngine | None = None,
    asr_profile: str = "balanced",
    asr_engine_name: str = "mock",
    tts_provider_name: str = "silence",
    out_dir: Path,
    hypotheses: list[HypothesisUtterance] | None = None,
    hyp_jsonl: Path | None = None,
    use_perfect_hyp: bool = False,
    baseline_path: Path | None = None,
    require_audio: bool = False,
    polish: PolishOptions | None = None,
    mp3_dir: Path | None = None,
    app_home: Path | None = None,
) -> tuple[SelftestReport, int]:
    """
    Run offline selftest.

    Exit codes: 0 pass, 1 threshold fail, 2 infra error.

    When ``mp3_dir`` is set (or resolved from env by the CLI), runs a
    transcription pass over user audio instead of the corpus/TTS path.
    """
    started = _utc_now()
    out_dir.mkdir(parents=True, exist_ok=True)
    if mp3_dir is not None:
        return run_offline_mp3_dir(
            mp3_dir=mp3_dir,
            asr=asr,
            asr_profile=asr_profile,
            asr_engine_name=asr_engine_name,
            out_dir=out_dir,
            polish=polish,
            app_home=app_home,
            started_at=started,
        )
    try:
        corpus = load_corpus(corpus_id, fixtures_dir=fixtures_dir)
    except FileNotFoundError as exc:
        report = new_report(
            started_at=started,
            ended_at=_utc_now(),
            mode="offline",
            corpus=corpus_id,
            asr_profile=asr_profile,
            asr_engine=asr_engine_name,
            tts_provider=tts_provider_name,
            pass_=False,
            failed_checks=[f"infra: {exc}"],
            app_version=__version__,
        )
        write_report_json(report, out_dir / "selftest-report.json")
        write_report_md(report, out_dir / "selftest-report.md")
        return report, 2

    smap = speaker_map_from_corpus(corpus)
    refs = refs_from_corpus(corpus)

    audio_loss_ratio = 0.0
    remote_max_rms: float | None = None
    latency_samples: list[float] = []
    audio_seconds = 0.0
    asr_seconds = 0.0

    if hypotheses is None and hyp_jsonl is not None:
        hypotheses = load_hypotheses_jsonl(hyp_jsonl)
    elif hypotheses is None and use_perfect_hyp:
        hypotheses = perfect_hypotheses_from_corpus(corpus)
    elif hypotheses is None and asr is not None:
        try:
            tts = build_tts_provider(
                tts_provider_name,
                out_dir=out_dir / "tts",
                corpus_id=corpus.id,
                audio_root=(fixtures_dir or corpus.path.parent) / "audio",
            )
            hypotheses = []
            lost = 0
            total = 0
            for utt in corpus.utterances:
                wav = utt.audio_wav
                if wav is not None and not wav.is_file():
                    # Explicit external/cached path expected — do not TTS-synthesize real refs.
                    raise FileNotFoundError(
                        f"missing corpus audio for {corpus.id}/{utt.id}: {wav}. "
                        f"Run: jazz-scribe evals fetch-corpus {corpus.id}"
                    )
                if wav is None or not wav.is_file():
                    wav = tts.synthesize(utt.text, utterance_id=utt.id)
                total += 1
                # Always measure the WAV actually fed to ASR. CLI defaults
                # ``--tts silence`` for offline smoke, but SOVA/external corpora
                # still use on-disk speech — keying remote_max_rms off the TTS
                # *name* zeroed the gate (QA SOVA80: remote_max_rms=0 on both
                # v0.1.21 and main) even when ASR heard real audio. Silence TTS
                # synthesizes near-zero WAVs, so the metric stays ~0 naturally.
                rms = wav_max_rms(wav)
                remote_max_rms = rms if remote_max_rms is None else max(remote_max_rms, rms)
                if rms <= 1e-6:
                    lost += 1
                hyp = transcribe_utterance_wav(asr, utt, wav)
                polished = polish_asr_text(
                    hyp.text,
                    options=polish if polish is not None else PolishOptions(enabled=True),
                )
                # Fill expected display name for attribution when ASR path used.
                # ``text`` is polished; raw ASR kept only in product transcript rows.
                hyp = HypothesisUtterance(
                    text=polished,
                    participant_id=hyp.participant_id,
                    participant_name=smap.get(utt.speaker, utt.speaker),
                    t_asr_first=hyp.t_asr_first,
                    t_asr_final=hyp.t_asr_final,
                )
                if hyp.t_asr_first is not None and hyp.t_asr_final is not None:
                    dt = float(hyp.t_asr_final - hyp.t_asr_first)
                    latency_samples.append(dt * 1000.0)
                    asr_seconds += dt
                audio_seconds += float(wav_duration_seconds(wav) or 0.0)
                hypotheses.append(hyp)
            audio_loss_ratio = (lost / total) if total else 0.0
        except (FileNotFoundError, Exception) as exc:
            from jazz_scribe.audio_io import AudioIoError

            if not isinstance(exc, (FileNotFoundError, AudioIoError)):
                raise
            detail = exc.format() if isinstance(exc, AudioIoError) else str(exc)
            notes = [exc.hint] if isinstance(exc, AudioIoError) else []
            report = new_report(
                started_at=started,
                ended_at=_utc_now(),
                mode="offline",
                corpus=corpus_id,
                asr_profile=asr_profile,
                asr_engine=asr_engine_name,
                tts_provider=tts_provider_name,
                pass_=False,
                failed_checks=[f"infra: {detail}"],
                notes=notes,
                app_version=__version__,
            )
            write_report_json(report, out_dir / "selftest-report.json")
            write_report_md(report, out_dir / "selftest-report.md")
            return report, 2
    elif hypotheses is None:
        hypotheses = perfect_hypotheses_from_corpus(corpus)

    score: ScoreResult = score_transcript(refs, hypotheses, speaker_map=smap)
    latency = _percentile_summary(latency_samples)
    metrics: dict[str, Any] = {
        "wer": round(score.wer, 6),
        "cer": round(score.cer, 6),
        "attribution_accuracy": round(score.attribution_accuracy, 6),
        "word_attribution_accuracy": round(score.word_attribution_accuracy, 6),
        "speaker_confusion_count": score.speaker_confusion_count,
        "latency_to_final_ms": latency,
        "audio_loss_ratio": round(audio_loss_ratio, 6),
        "remote_max_rms": (None if remote_max_rms is None else round(float(remote_max_rms), 6)),
    }
    if audio_seconds > 0 and asr_seconds > 0:
        metrics["rtf"] = round(asr_seconds / audio_seconds, 4)
        metrics["audio_seconds"] = round(audio_seconds, 3)
        metrics["asr_seconds"] = round(asr_seconds, 3)
    try:
        import resource

        # Linux: ru_maxrss is KiB; macOS: bytes. Detect via platform.
        import sys

        rss = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        if sys.platform == "darwin":
            metrics["peak_rss_mb"] = round(rss / (1024.0 * 1024.0), 1)
        else:
            metrics["peak_rss_mb"] = round(rss / 1024.0, 1)
    except Exception as exc:  # noqa: BLE001 — optional resource module / platform
        import logging

        logging.getLogger("jazz_scribe.selftest").debug(
            "peak_rss probe skipped: %s: %s", type(exc).__name__, exc
        )
        metrics["peak_rss_mb"] = None
    # Pure text scoring: audio gates N/A unless caller forces --require-audio with ASR.
    measured_audio = remote_max_rms is not None
    thr_profile = asr_profile
    if corpus_id.startswith("meeting"):
        thr_profile = "meeting"
    elif corpus_id.startswith("smoke") and asr_profile == "balanced":
        thr_profile = "smoke"
    thresholds = thresholds_for(
        thr_profile,
        config_path=_default_thresholds_path(),
    )
    failed = evaluate_thresholds(
        metrics,
        thresholds,
        require_audio=require_audio and measured_audio,
    )

    report = new_report(
        started_at=started,
        ended_at=_utc_now(),
        mode="offline",
        room_created=False,
        participants=[s.display_name for s in corpus.speakers.values()],
        corpus=corpus.id,
        asr_profile=asr_profile,
        asr_engine=asr_engine_name,
        tts_provider=tts_provider_name if asr is not None else "n/a",
        metrics=metrics,
        utterances=[asdict(u) for u in score.utterances],
        pass_=not failed,
        failed_checks=failed,
        app_version=__version__,
        notes=["offline eval; no SaluteJazz room"],
    )
    if baseline_path and baseline_path.is_file():
        report.baseline_compare = compare_reports(report.to_dict(), load_report(baseline_path))
        if not report.baseline_compare.get("ok", True):
            report.pass_ = False
            report.failed_checks = list(report.failed_checks) + [
                f"baseline:{x}" for x in report.baseline_compare.get("regressions") or []
            ]

    write_report_json(report, out_dir / "selftest-report.json")
    write_report_md(report, out_dir / "selftest-report.md")
    return report, (0 if report.pass_ else 1)


def _percentile_summary(samples: list[float]) -> dict[str, float | None]:
    if not samples:
        return {"p50": None, "p95": None}
    ordered = sorted(samples)

    def pct(p: float) -> float:
        if len(ordered) == 1:
            return ordered[0]
        idx = min(len(ordered) - 1, max(0, int(round((p / 100.0) * (len(ordered) - 1)))))
        return ordered[idx]

    return {"p50": round(pct(50), 2), "p95": round(pct(95), 2)}


def run_offline_mp3_dir(
    *,
    mp3_dir: Path,
    asr: AsrEngine | None,
    asr_profile: str,
    asr_engine_name: str,
    out_dir: Path,
    polish: PolishOptions | None = None,
    app_home: Path | None = None,
    started_at: str | None = None,
) -> tuple[SelftestReport, int]:
    """Transcribe user audio folder offline (no room, no TTS corpus).

    WER/CER only when a sidecar ``.txt`` reference exists for that file.
    Top-level wer/cer stay unset (null) unless every file has a reference
    and we aggregate — still we only fill per-file fields when refs exist.
    """
    import time

    from jazz_scribe.selftest.mp3_dir import (
        Mp3DirError,
        ensure_wav_for_asr,
        load_mp3_playlist,
        playlist_manifest,
    )
    from jazz_scribe.selftest.roles import SCRIBE_DISPLAY_NAME, SPEAKER_DISPLAY_NAME
    from jazz_scribe.selftest.scorer import cer as cer_fn
    from jazz_scribe.selftest.scorer import wer as wer_fn

    del app_home  # resolved by caller; kept for API symmetry with live
    started = started_at or _utc_now()
    wall0 = time.perf_counter()
    out_dir.mkdir(parents=True, exist_ok=True)
    wav_cache = out_dir / "mp3_asr_wav"

    try:
        playlist = load_mp3_playlist(mp3_dir)
    except Mp3DirError as exc:
        print(f"selftest offline mp3-dir: {exc.format()}", flush=True)
        report = new_report(
            started_at=started,
            ended_at=_utc_now(),
            mode="offline",
            corpus=f"mp3_dir:{mp3_dir}",
            asr_profile=asr_profile,
            asr_engine=asr_engine_name,
            tts_provider="n/a",
            pass_=False,
            failed_checks=[f"infra: {exc.message}"],
            notes=[exc.hint] if exc.hint else [],
            app_version=__version__,
            participants=[SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME],
        )
        write_report_json(report, out_dir / "selftest-report.json")
        write_report_md(report, out_dir / "selftest-report.md")
        return report, 2

    (out_dir / "mp3-playlist.json").write_text(
        json.dumps(playlist_manifest(playlist), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    if asr is None:
        # Mock/perfect path: empty hypotheses unless perfect is requested —
        # for mp3-dir we require a real ASR engine for a meaningful pass.
        note = (
            "Для --mp3-dir нужен ASR (--asr whisper|gigaam|auto), "
            "не mock/perfect-hyp."
        )
        print(f"selftest offline mp3-dir: {note}", flush=True)
        report = new_report(
            started_at=started,
            ended_at=_utc_now(),
            mode="offline",
            corpus=playlist.id,
            asr_profile=asr_profile,
            asr_engine=asr_engine_name,
            tts_provider="n/a",
            metrics={
                "wer": None,
                "cer": None,
                "audio_seconds": round(playlist.total_duration_s(), 3),
                "files": playlist_manifest(playlist),
            },
            utterances=[],
            pass_=False,
            failed_checks=[f"infra: {note}"],
            app_version=__version__,
            participants=[SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME],
            notes=["offline mp3-dir transcription; no corpus TTS"],
        )
        write_report_json(report, out_dir / "selftest-report.json")
        write_report_md(report, out_dir / "selftest-report.md")
        return report, 2

    from jazz_scribe.selftest.corpus import Utterance

    utterance_rows: list[dict[str, Any]] = []
    audio_seconds = 0.0
    asr_seconds = 0.0
    failed: list[str] = []
    notes_extra: list[str] = []
    any_text = False
    scored_wers: list[float] = []
    scored_cers: list[float] = []

    for item in playlist.items:
        text = ""
        err_msg: str | None = None
        wav = None
        dur = float(item.duration_s)
        try:
            wav = ensure_wav_for_asr(item.path, out_dir=wav_cache)
            utt = Utterance(
                id=item.id,
                speaker=item.speaker,
                text=item.ref_text or "",
            )
            t0 = time.perf_counter()
            hyp = transcribe_utterance_wav(asr, utt, wav)
            asr_dt = time.perf_counter() - t0
            asr_seconds += asr_dt
            text = polish_asr_text(
                hyp.text,
                options=polish if polish is not None else PolishOptions(enabled=True),
            ).strip()
            if text:
                any_text = True
            try:
                dur = float(wav_duration_seconds(wav) or dur)
            except Exception:  # noqa: BLE001
                pass
        except Mp3DirError as exc:
            print(f"selftest offline mp3-dir: {exc.format()}", flush=True)
            err_msg = exc.message
            if exc.hint:
                err_msg = f"{exc.message} ({exc.hint})"
            failed.append(f"infra: {exc.message}")
            notes_extra.append(err_msg)
        except Exception as exc:  # noqa: BLE001
            err_msg = f"{type(exc).__name__}: {exc}"
            failed.append(f"asr: {exc}")
            notes_extra.append(err_msg)
        if wav is not None:
            audio_seconds += dur
        else:
            audio_seconds += float(item.duration_s)
        row: dict[str, Any] = {
            "ref_id": item.id,
            "file": item.path.name,
            "duration_s": round(dur if wav is not None else float(item.duration_s), 3),
            "hyp_text": text,
            "participant_name": SPEAKER_DISPLAY_NAME,
        }
        if err_msg:
            row["error"] = err_msg
            row["note"] = err_msg
        if item.ref_text and not err_msg:
            row["ref_text"] = item.ref_text
            w = wer_fn(item.ref_text, text)
            c = cer_fn(item.ref_text, text)
            row["wer"] = round(w, 6)
            row["cer"] = round(c, 6)
            scored_wers.append(w)
            scored_cers.append(c)
        elif item.ref_text:
            row["ref_text"] = item.ref_text
        # No invented wer/cer keys when no sidecar / decode failed.
        utterance_rows.append(row)

    wall_ms = int(round((time.perf_counter() - wall0) * 1000))
    metrics: dict[str, Any] = {
        # Unset (null) — never fake 0 without a reference.
        "wer": (round(sum(scored_wers) / len(scored_wers), 6) if scored_wers else None),
        "cer": (round(sum(scored_cers) / len(scored_cers), 6) if scored_cers else None),
        "attribution_accuracy": None,
        "audio_seconds": round(audio_seconds, 3),
        "asr_seconds": round(asr_seconds, 3),
        "total_wall_ms": wall_ms,
        "playlist_audio_ms": int(round(audio_seconds * 1000)),
        "files": playlist_manifest(playlist),
        "stage_timings_ms": {"asr_ms": int(round(asr_seconds * 1000)), "total_wall_ms": wall_ms},
    }
    if audio_seconds > 0 and asr_seconds > 0:
        # RTF = processing / audio (wall ASR time over audio duration).
        metrics["rtf"] = round(asr_seconds / audio_seconds, 4)

    if not any_text and not failed:
        failed.append("asr: пустой распознанный текст по всем файлам")

    report = new_report(
        started_at=started,
        ended_at=_utc_now(),
        mode="offline",
        room_created=False,
        participants=[SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME],
        corpus=playlist.id,
        asr_profile=asr_profile,
        asr_engine=asr_engine_name,
        tts_provider="n/a",
        metrics=metrics,
        utterances=utterance_rows,
        pass_=not failed and any_text,
        failed_checks=failed,
        app_version=__version__,
        notes=[
            "offline mp3-dir transcription; no corpus TTS",
            "WER/CER only when sidecar .txt exists next to the audio file",
            "Decode: PyAV first, ffmpeg PATH fallback",
            f"dir={playlist.dir}",
            *notes_extra,
        ],
    )
    write_report_json(report, out_dir / "selftest-report.json")
    write_report_md(report, out_dir / "selftest-report.md")
    if report.pass_:
        code = 0
    elif any(f.startswith("infra:") for f in failed):
        code = 2
    else:
        code = 1
    return report, code
