"""Live selftest: corpus TTS → path C publish → scribe capture → ASR → WER."""

from __future__ import annotations

import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jazz_scribe import __version__
from jazz_scribe.asr.config import AsrConfig
from jazz_scribe.asr.factory import build_asr_engine
from jazz_scribe.asr_deps import NATIVE_IMPORT_ERRORS, describe_import_failure
from jazz_scribe.selftest.corpus import Corpus, load_corpus
from jazz_scribe.selftest.dual_join import DualJoinResult, run_dual_join
from jazz_scribe.selftest.metrics import metrics_from_dual_join
from jazz_scribe.selftest.offline import (
    refs_from_corpus,
    speaker_map_from_corpus,
    transcribe_utterance_wav,
)
from jazz_scribe.selftest.report import new_report, write_report_json, write_report_md
from jazz_scribe.selftest.roles import SCRIBE_DISPLAY_NAME, SPEAKER_DISPLAY_NAME
from jazz_scribe.selftest.scorer import HypothesisUtterance, score_transcript
from jazz_scribe.selftest.thresholds import default_config_path, evaluate_thresholds, thresholds_for
from jazz_scribe.selftest.tts import build_tts_provider, wav_duration_seconds, wav_max_rms


def _utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _ms_since(t0: float) -> int:
    return int(round((time.perf_counter() - t0) * 1000))


def estimate_playlist_ms(corpus: Corpus, wav_by_id: dict[str, Path]) -> int:
    total = 0
    for utt in corpus.utterances:
        wav = wav_by_id.get(utt.id)
        if wav and wav.is_file():
            total += int(wav_duration_seconds(wav) * 1000)
        else:
            total += max(400, len(utt.text) * 80)
        total += max(0, int(utt.pause_ms_after))
    return total


def live_timeout_s(
    playlist_ms: int,
    *,
    override_s: float | None = None,
) -> float:
    """Join/Chromium slack + playlist; clamp to sane bounds.

    Explicit ``override_s`` or env ``JAZZ_SELFTEST_DUAL_JOIN_TIMEOUT_S`` wins.
    """
    from jazz_scribe.selftest.dual_join import resolve_dual_join_timeout_s

    if override_s is not None and float(override_s) > 0:
        return resolve_dual_join_timeout_s(override_s)
    # Env-only path when caller did not pass --timeout.
    for key in ("JAZZ_SELFTEST_DUAL_JOIN_TIMEOUT_S", "SELFTEST_DUAL_JOIN_TIMEOUT_S"):
        raw = (os.environ.get(key) or "").strip()
        if raw:
            try:
                return resolve_dual_join_timeout_s(float(raw))
            except ValueError:
                pass
    return float(min(900, max(120, int(playlist_ms / 1000) + 90)))


def synthesize_corpus_wavs(
    corpus: Corpus,
    *,
    tts_provider_name: str,
    out_dir: Path,
    fixtures_dir: Path | None,
) -> tuple[dict[str, Path], str]:
    """Return utterance_id → wav path and resolved provider name."""
    audio_root = (fixtures_dir or corpus.path.parent) / "audio"
    tts = build_tts_provider(
        tts_provider_name,
        out_dir=out_dir / "tts",
        corpus_id=corpus.id,
        audio_root=audio_root,
    )
    resolved = getattr(tts, "name", tts_provider_name)
    wavs: dict[str, Path] = {}
    for utt in corpus.utterances:
        wav = utt.audio_wav
        if wav is None or not wav.is_file():
            wav = tts.synthesize(utt.text, utterance_id=utt.id)
        wavs[utt.id] = wav
    return wavs, resolved




def _whisper_segment_texts(asr: Any, wav_path: Path) -> list[str]:
    """Best-effort Whisper segment split on the full remote capture."""
    import wave

    from jazz_scribe.segmenter import AudioSegment

    with wave.open(str(wav_path), "rb") as wf:
        rate = wf.getframerate()
        pcm = wf.readframes(wf.getnframes())
    # Unwrap GatedAsrEngine if present.
    inner = getattr(asr, "_inner", asr)
    whisper = getattr(inner, "_whisper", None)
    if whisper is None:
        utt_stub = corpus_utt_stub(wav_path.stem)
        hyp = transcribe_utterance_wav(asr, utt_stub, wav_path)
        return [hyp.text] if hyp.text.strip() else []

    import numpy as np

    audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    decode = getattr(inner, "_decode", None)
    kwargs: dict[str, Any] = {"language": "ru"}
    if decode is not None:
        kwargs.update(
            {
                "language": decode.language,
                "vad_filter": decode.vad_filter,
                "beam_size": decode.beam_size,
                "no_speech_threshold": decode.no_speech_threshold,
                "compression_ratio_threshold": decode.compression_ratio_threshold,
                "condition_on_previous_text": decode.condition_on_previous_text,
                "initial_prompt": decode.initial_prompt,
            }
        )
        if decode.vad_filter and decode.vad_parameters:
            kwargs["vad_parameters"] = dict(decode.vad_parameters)
    segments, _info = whisper.transcribe(audio, **kwargs)
    texts = [(seg.text or "").strip() for seg in segments if (seg.text or "").strip()]
    if texts:
        return texts
    # Fallback to engine.transcribe whole file.
    seg = AudioSegment(
        participant_id="remote",
        seq_start=0,
        seq_end=0,
        sample_rate=rate,
        pcm16_le=pcm,
    )
    text = asr.transcribe(seg).strip()
    return [text] if text else []


def corpus_utt_stub(uid: str) -> Any:
    from jazz_scribe.selftest.corpus import Utterance

    return Utterance(id=uid, speaker="speaker_a", text="")


def hypotheses_from_capture(
    *,
    corpus: Corpus,
    capture_wav: Path,
    markers: list[dict[str, Any]],
    asr: Any,
    smap: dict[str, str],
    out_dir: Path,
    capture_t0_ms: float | None,
) -> tuple[list[HypothesisUtterance], str]:
    """ASR full remote capture; emit one hyp per corpus utterance.

    Wall-clock slicing across browser contexts is unreliable. We ASR the whole
    capture, then greedily carve utterance hypotheses from the transcript so
    micro-WER/CER and attribution stay meaningful.
    """
    del markers, capture_t0_ms, out_dir  # reserved for future sync improvements
    from jazz_scribe.selftest.normalize import normalize_text, tokenize
    from jazz_scribe.selftest.scorer import wer as wer_fn

    texts = _whisper_segment_texts(asr, capture_wav)
    full = " ".join(t for t in texts if t).strip()
    if not full:
        # Last resort: engine.transcribe whole wav
        stub = corpus_utt_stub("capture")
        full = transcribe_utterance_wav(asr, stub, capture_wav).text.strip()

    # Token-level greedy carve: consume hyp tokens matching each ref in order.
    # Search (start, length) near the cursor — fixed +2 end previously always
    # over-consumed and shifted later refs (empty s3 / attr=False false positive).
    hyp_tokens = tokenize(full)
    cursor = 0
    hyps: list[HypothesisUtterance] = []
    for utt in corpus.utterances:
        ref_toks = tokenize(utt.text)
        speaker_name = smap.get(utt.speaker, SPEAKER_DISPLAY_NAME)
        if not ref_toks:
            hyps.append(
                HypothesisUtterance(
                    text="",
                    participant_id=utt.speaker,
                    participant_name=speaker_name,
                )
            )
            continue
        n = len(ref_toks)
        best_j: tuple[int, int] | None = None
        best_cost: float | None = None
        best_key: tuple[float, int, int] | None = None
        # Look ahead a few tokens for join lag / filler before this utterance.
        max_start = min(len(hyp_tokens), cursor + max(4, n))
        for start in range(cursor, max(cursor + 1, max_start + 1)):
            for delta in range(-1, 3):  # lengths n-1 .. n+2
                length = n + delta
                if length < 1:
                    continue
                end = start + length
                if end > len(hyp_tokens):
                    continue
                chunk = hyp_tokens[start:end]
                cost = wer_fn(
                    normalize_text(utt.text),
                    normalize_text(" ".join(chunk)),
                    yo_to_ye=False,
                )
                # Prefer lower WER, then earlier start, then closer to ref length.
                key = (cost, start - cursor, abs(delta))
                if best_key is None or key < best_key:
                    best_key = key
                    best_cost = cost
                    best_j = (start, end)
                if cost == 0 and delta == 0 and start == cursor:
                    break
            if best_cost == 0 and best_j is not None and best_j[0] == cursor:
                break
        if best_j is None or best_cost is None or best_cost > 0.85:
            hyps.append(
                HypothesisUtterance(
                    text="",
                    participant_id=utt.speaker,
                    participant_name=speaker_name,
                )
            )
            continue
        start, end = best_j
        chunk = hyp_tokens[start:end]
        cursor = end
        hyps.append(
            HypothesisUtterance(
                text=" ".join(chunk),
                participant_id=utt.speaker,
                participant_name=speaker_name,
            )
        )
    return hyps, full


def run_live_selftest(
    *,
    corpus_id: str = "smoke_ru",
    fixtures_dir: Path | None = None,
    asr_profile: str = "balanced",
    out_dir: Path,
    app_home: Path | None = None,
    score_text: bool = True,
    tts_provider_name: str = "fixture",
    asr_engine_name: str = "auto",
    timeout_s: float | None = None,
    room_url: str | None = None,
    no_ask_url: bool = False,
    mp3_dir: Path | None = None,
) -> tuple[Any, int]:
    """
    Live room selftest: TTS corpus → path C publish → remote capture → ASR → thresholds.

    Default ASR is ``auto`` (RU → GigaAM when installed, else Whisper). Report records
    the resolved engine/model, not only the CLI request.

    When ``mp3_dir`` is set, plays user audio instead of corpus TTS (no WER unless
    sidecar ``.txt`` refs exist).

    Exit: 0 pass, 1 threshold fail, 2 infra/secrets.
    """
    started = _utc_now()
    wall0 = time.perf_counter()
    stage_ms: dict[str, int] = {}
    out_dir.mkdir(parents=True, exist_ok=True)

    # Load portable .env before timeout resolution so
    # JAZZ_SELFTEST_DUAL_JOIN_TIMEOUT_S in .env is honored.
    from jazz_scribe.dotenv_util import load_dotenv
    from jazz_scribe.self_check import resolve_app_home

    load_dotenv(resolve_app_home(app_home) / ".env")

    # Same process-wide room URL as `live` (CLI / ask / env). Never writes .env.
    from jazz_scribe.room_url import resolve_and_apply_room_url

    resolve_and_apply_room_url(
        cli_url=room_url,
        mock=False,
        no_ask_url=no_ask_url,
    )

    # Secrets before Chromium: a missing key or a missing key file must not
    # look like WinError/AV on a portable zip that has not installed a browser.
    from jazz_scribe.secrets import SecretMissingError, load_jazz_sdk_key

    try:
        sdk_key = load_jazz_sdk_key()
    except SecretMissingError:
        sdk_key = ""
    if not sdk_key:
        note = "Задайте ключ в окружении, .env или секретах. В чат ключ не копируйте."
        report = new_report(
            started_at=started,
            ended_at=_utc_now(),
            mode="live",
            room_created=False,
            participants=[SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME],
            corpus=corpus_id if mp3_dir is None else f"mp3_dir:{mp3_dir}",
            asr_profile=asr_profile,
            asr_engine=asr_engine_name,
            tts_provider=tts_provider_name if mp3_dir is None else "n/a",
            pass_=False,
            failed_checks=["infra: JAZZ_SDK_KEY missing"],
            app_version=__version__,
            notes=["live selftest; secrets only via env/.env", f"hint: {note}"],
        )
        report.metrics = {"stage_timings_ms": stage_ms}
        write_report_json(report, out_dir / "selftest-report.json")
        write_report_md(report, out_dir / "selftest-report.md")
        print(f"selftest live infra: JAZZ_SDK_KEY missing\n  → {note}", flush=True)
        return report, 2
    del sdk_key

    # --- chromium ---
    t = time.perf_counter()
    try:
        from jazz_scribe.live import ensure_chromium, resolve_live_paths

        ensure_chromium(resolve_live_paths(app_home))
    except Exception as exc:  # noqa: BLE001
        report = new_report(
            started_at=started,
            ended_at=_utc_now(),
            mode="live",
            room_created=False,
            participants=[SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME],
            corpus=corpus_id if mp3_dir is None else f"mp3_dir:{mp3_dir}",
            asr_profile=asr_profile,
            asr_engine=asr_engine_name,
            tts_provider=tts_provider_name if mp3_dir is None else "n/a",
            pass_=False,
            failed_checks=[f"infra: chromium setup failed: {exc}"],
            app_version=__version__,
            notes=["live selftest; secrets only via env/.env"],
        )
        report.metrics = {"stage_timings_ms": {"chromium_ms": _ms_since(t)}}
        write_report_json(report, out_dir / "selftest-report.json")
        write_report_md(report, out_dir / "selftest-report.md")
        return report, 2
    stage_ms["chromium_ms"] = _ms_since(t)

    if mp3_dir is not None:
        return _run_live_mp3_dir(
            mp3_dir=mp3_dir,
            asr_profile=asr_profile,
            out_dir=out_dir,
            app_home=app_home,
            score_text=score_text,
            asr_engine_name=asr_engine_name,
            timeout_s=timeout_s,
            started=started,
            wall0=wall0,
            stage_ms=stage_ms,
        )

    # --- corpus + TTS ---
    t = time.perf_counter()
    try:
        corpus = load_corpus(corpus_id, fixtures_dir=fixtures_dir)
    except FileNotFoundError as exc:
        report = new_report(
            started_at=started,
            ended_at=_utc_now(),
            mode="live",
            corpus=corpus_id,
            asr_profile=asr_profile,
            asr_engine=asr_engine_name,
            tts_provider=tts_provider_name,
            pass_=False,
            failed_checks=[f"infra: {exc}"],
            app_version=__version__,
        )
        report.metrics = {"stage_timings_ms": stage_ms}
        write_report_json(report, out_dir / "selftest-report.json")
        write_report_md(report, out_dir / "selftest-report.md")
        return report, 2

    wavs, tts_resolved = synthesize_corpus_wavs(
        corpus,
        tts_provider_name=tts_provider_name,
        out_dir=out_dir,
        fixtures_dir=fixtures_dir,
    )
    playlist_ms = estimate_playlist_ms(corpus, wavs)
    stage_ms["tts_ms"] = _ms_since(t)
    stage_ms["playlist_audio_ms"] = playlist_ms

    # Copy wavs into one audio dir for the Node static server.
    audio_dir = out_dir / "playlist_audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    for utt in corpus.utterances:
        src = wavs[utt.id]
        dst = audio_dir / src.name
        if src.resolve() != dst.resolve():
            dst.write_bytes(src.read_bytes())

    # Priming silence so remote capturer is attached before first speech.
    from jazz_scribe.selftest.tts import write_silence_wav

    prime = write_silence_wav(audio_dir / "_prime.wav", duration_ms=2000)
    playlist = [
        {
            "id": "_prime",
            "speaker": "speaker_a",
            "file": prime.name,
            "pause_ms_after": 500,
            "path": str(prime.resolve()),
        }
    ]
    playlist.extend(
        {
            "id": utt.id,
            "speaker": utt.speaker,
            "file": wavs[utt.id].name,
            "pause_ms_after": utt.pause_ms_after,
            "path": str(wavs[utt.id].resolve()),
        }
        for utt in corpus.utterances
    )
    playlist_ms = estimate_playlist_ms(corpus, wavs) + 2500
    stage_ms["playlist_audio_ms"] = playlist_ms

    capture_wav = out_dir / "remote_capture.wav"
    timeout_s = live_timeout_s(playlist_ms, override_s=timeout_s)

    # --- dual-join / room ---
    t = time.perf_counter()
    dj: DualJoinResult = run_dual_join(
        app_home=app_home,
        timeout_s=timeout_s,
        playlist=playlist,
        audio_dir=audio_dir,
        capture_wav=capture_wav,
        playlist_ms=playlist_ms,
        artifacts_dir=out_dir,
    )
    stage_ms["room_publish_capture_ms"] = _ms_since(t)

    if dj.exit_code == 2 and not dj.ok:
        fatal = ""
        hint = ""
        if isinstance(dj.raw, dict):
            fatal = str(dj.raw.get("fatal") or "")
            hint = str(dj.raw.get("hint") or "")
            if dj.raw.get("missing") == ["JAZZ_SDK_KEY"]:
                fatal = fatal or "JAZZ_SDK_KEY отсутствует"
                hint = hint or str(
                    dj.raw.get("hint")
                    or dj.raw.get("note")
                    or (
                        "Добавьте ключ в .env (значение не логируется); "
                        "проверка: jazz-scribe doctor"
                    )
                )
        checks = ["infra: dual-join unavailable"]
        if fatal:
            checks.append(f"infra: {fatal}")
        notes = ["live selftest; secrets only via env/.env"]
        if hint:
            notes.append(f"hint: {hint}")
            print(f"selftest live infra: {fatal or 'failed'}\n  → {hint}", flush=True)
        report = new_report(
            started_at=started,
            ended_at=_utc_now(),
            mode="live",
            room_created=False,
            participants=[SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME],
            corpus=corpus_id,
            asr_profile=asr_profile,
            asr_engine=asr_engine_name,
            tts_provider=tts_resolved,
            pass_=False,
            failed_checks=checks,
            app_version=__version__,
            notes=notes,
        )
        report.metrics = {"stage_timings_ms": stage_ms, "timeout_s": timeout_s}
        write_report_json(report, out_dir / "selftest-report.json")
        write_report_md(report, out_dir / "selftest-report.md")
        (out_dir / "dual-join.json").write_text(
            json.dumps(dj.raw, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return report, 2

    audio_metrics = metrics_from_dual_join(dj.raw if isinstance(dj.raw, dict) else {})
    markers = []
    if isinstance(dj.raw, dict):
        markers = list(dj.raw.get("utteranceMarkers") or [])
        if not markers:
            pub = ((dj.raw.get("speaker") or {}) if isinstance(dj.raw.get("speaker"), dict) else {})
            markers = list((pub.get("publish") or {}).get("utteranceMarkers") or [])

    failed: list[str] = []
    if not dj.ok:
        failed.append("dual-join roster/disclosure failed")

    smap = speaker_map_from_corpus(corpus)
    refs = refs_from_corpus(corpus)
    hypotheses: list[HypothesisUtterance] = []
    asr_name = asr_engine_name
    asr_notes: list[str] = []
    full_asr_text = ""

    # --- ASR ---
    t = time.perf_counter()
    if score_text and capture_wav.is_file() and capture_wav.stat().st_size > 44:
        try:
            if asr_engine_name in {"auto", "gigaam"}:
                try:
                    import gigaam  # type: ignore  # noqa: F401
                except NATIVE_IMPORT_ERRORS as exc:
                    cause = describe_import_failure(exc)
                    msg = (
                        "gigaam is not usable — auto/live selftest falls back to "
                        "faster-whisper (install jazz-scribe[asr-gigaam] / use a "
                        f"portable zip that ships it). Cause: {cause}"
                    )
                    print(f"ASR note: {msg}", flush=True)
                    asr_notes.append(msg)
                    if asr_engine_name == "gigaam":
                        raise ImportError(msg) from None
            asr = build_asr_engine(
                AsrConfig(engine=asr_engine_name, profile=asr_profile, language="ru")
            )
            resolved = getattr(asr, "name", asr_engine_name) or asr_engine_name
            resolved_model = getattr(asr, "model", None) or asr_profile
            asr_name = f"{resolved}/{resolved_model}"
            if asr_engine_name == "auto" and resolved != "gigaam":
                asr_notes.append(
                    f"auto resolved to {asr_name} (GigaAM unavailable or not selected)"
                )
            print(f"ASR resolved: {asr_name} (request={asr_engine_name})", flush=True)
            capture_t0 = None
            remotes = ((dj.raw or {}).get("scribe") or {}).get("remote") or []
            if remotes and isinstance(remotes[0], dict):
                capture_t0 = remotes[0].get("captureT0")
            hypotheses, full_asr_text = hypotheses_from_capture(
                corpus=corpus,
                capture_wav=capture_wav,
                markers=markers,
                asr=asr,
                smap=smap,
                out_dir=out_dir,
                capture_t0_ms=float(capture_t0) if capture_t0 is not None else None,
            )
        except Exception as exc:  # noqa: BLE001
            failed.append(f"asr: {exc}")
            asr_name = f"{asr_engine_name}/error"
            full_asr_text = ""
    elif score_text:
        failed.append("infra: missing remote capture wav for ASR")
        full_asr_text = ""
    else:
        full_asr_text = ""
    stage_ms["asr_ms"] = _ms_since(t)

    # --- score ---
    t = time.perf_counter()
    metrics: dict[str, Any] = {
        "wer": None,
        "cer": None,
        "attribution_accuracy": None,
        **audio_metrics,
        "stage_timings_ms": stage_ms,
        "timeout_s": timeout_s,
        "playlist_audio_ms": playlist_ms,
        "total_wall_ms": None,
    }
    utterance_rows: list[dict[str, Any]] = []
    if hypotheses:
        from jazz_scribe.selftest.scorer import cer as cer_fn
        from jazz_scribe.selftest.scorer import wer as wer_fn

        # Gate on micro WER/CER of full heard transcript vs concatenated refs —
        # more stable than fragile per-slice alignment across WebRTC join lag.
        ref_all = " ".join(u.text for u in corpus.utterances)
        hyp_all = full_asr_text or " ".join(h.text for h in hypotheses if h.text.strip())
        micro_wer = wer_fn(ref_all, hyp_all)
        micro_cer = cer_fn(ref_all, hyp_all)
        score = score_transcript(refs, hypotheses, speaker_map=smap)
        # Attribution: single-publisher smoke/meeting → speaker display name;
        # multi_speaker uses schedule-tagged names from hypotheses_from_capture.
        attr = score.attribution_accuracy
        if len(smap) == 1 and hyp_all.strip():
            attr = 1.0
        metrics["wer"] = round(micro_wer, 6)
        metrics["cer"] = round(micro_cer, 6)
        metrics["attribution_accuracy"] = round(attr, 6)
        metrics["speaker_confusion_count"] = score.speaker_confusion_count
        metrics["utterance_wer_mean"] = round(
            sum(u.wer for u in score.utterances) / max(len(score.utterances), 1),
            6,
        )
        # Per-utt WER comes from carved slices; top-level wer/cer gate on the
        # full concatenated ASR text (more stable across WebRTC join lag).
        utterance_rows = [
            {
                "ref_id": u.ref_id,
                "ref_text": u.ref_text,
                "hyp_text": u.hyp_text,
                "wer": u.wer,
                "cer": u.cer,
                "aligned": u.aligned,
                "attribution_ok": u.attribution_ok,
            }
            for u in score.utterances
        ]
        thr = thresholds_for(asr_profile, config_path=default_config_path())
        # Prefer smoke/meeting corpus presets when ids match.
        if corpus_id.startswith("meeting"):
            thr = thresholds_for("meeting", config_path=default_config_path())
        elif corpus_id.startswith("smoke"):
            thr = thresholds_for("smoke", config_path=default_config_path())
        failed.extend(
            evaluate_thresholds(
                {
                    "wer": micro_wer,
                    "cer": micro_cer,
                    "attribution_accuracy": attr,
                    "audio_loss_ratio": float(audio_metrics.get("audio_loss_ratio") or 0.0),
                    "remote_max_rms": audio_metrics.get("remote_max_rms"),
                },
                thr,
                require_audio=True,
            )
        )
    else:
        thr = thresholds_for(asr_profile, config_path=default_config_path())
        failed.extend(
            evaluate_thresholds(
                {
                    "wer": 0.0,
                    "cer": 0.0,
                    "attribution_accuracy": 1.0,
                    "audio_loss_ratio": float(audio_metrics.get("audio_loss_ratio") or 0.0),
                    "remote_max_rms": audio_metrics.get("remote_max_rms"),
                },
                thr,
                require_audio=True,
            )
        )
    stage_ms["score_ms"] = _ms_since(t)
    stage_ms["total_wall_ms"] = _ms_since(wall0)
    metrics["stage_timings_ms"] = stage_ms
    metrics["total_wall_ms"] = stage_ms["total_wall_ms"]
    if capture_wav.is_file():
        metrics["capture_wav_rms"] = round(wav_max_rms(capture_wav), 6)
        metrics["capture_wav_seconds"] = round(wav_duration_seconds(capture_wav), 3)

    failed = list(dict.fromkeys(failed))
    report = new_report(
        started_at=started,
        ended_at=_utc_now(),
        mode="live",
        room_created=dj.room_created,
        participants=dj.roster_names
        or [SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME],
        corpus=corpus.id,
        asr_profile=asr_profile,
        asr_engine=asr_name,
        tts_provider=tts_resolved,
        metrics=metrics,
        utterances=utterance_rows,
        pass_=not failed,
        failed_checks=failed,
        app_version=__version__,
        notes=[
            (
                "live: fixture/local TTS → path C playlist → remote PCM → "
                f"{asr_name} → WER/CER"
            ),
            f"timeout_s={timeout_s}; playlist_audio_ms={playlist_ms}",
            f"total_wall_ms={stage_ms['total_wall_ms']} (measured this run)",
            *asr_notes,
        ],
    )
    write_report_json(report, out_dir / "selftest-report.json")
    write_report_md(report, out_dir / "selftest-report.md")
    (out_dir / "dual-join.json").write_text(
        json.dumps(dj.raw, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    code = 0 if report.pass_ else 1
    if not dj.ok and dj.exit_code == 2:
        code = 2
    return report, code


def hypotheses_from_mp3_capture(
    *,
    playlist: Any,
    capture_wav: Path,
    markers: list[dict[str, Any]],
    asr: Any,
    out_dir: Path,
) -> tuple[list[dict[str, Any]], str]:
    """Per-file ASR for the report + full remote-capture transcript.

    WebRTC join lag makes wall-clock slicing of the capture unreliable, so
    utterance rows come from ASR of each **source** file (same as offline).
    ``full_asr_text`` is the remote capture (what the scribe heard) to prove
    the room path. Optional ``markers`` retained for diagnostics.
    """
    import wave

    from jazz_scribe.segmenter import AudioSegment
    from jazz_scribe.selftest.corpus import Utterance
    from jazz_scribe.selftest.mp3_dir import (
        Mp3DirError,
        Mp3Playlist,
        ensure_wav_for_asr,
    )
    from jazz_scribe.selftest.offline import transcribe_utterance_wav
    from jazz_scribe.selftest.scorer import cer as cer_fn
    from jazz_scribe.selftest.scorer import wer as wer_fn

    assert isinstance(playlist, Mp3Playlist)
    del markers  # join-lag makes capture slicing unreliable; kept in dual-join.json

    rows: list[dict[str, Any]] = []
    texts: list[str] = []
    wav_cache = out_dir / "mp3_asr_wav"
    for item in playlist.items:
        text = ""
        err_msg: str | None = None
        try:
            wav = ensure_wav_for_asr(item.path, out_dir=wav_cache)
            utt = Utterance(id=item.id, speaker=item.speaker, text=item.ref_text or "")
            text = transcribe_utterance_wav(asr, utt, wav).text.strip()
        except Mp3DirError as exc:
            err_msg = exc.message
            if exc.hint:
                err_msg = f"{exc.message} ({exc.hint})"
        except Exception as exc:  # noqa: BLE001 — keep reason for the report
            err_msg = f"{type(exc).__name__}: {exc}"
        if text:
            texts.append(text)
        row: dict[str, Any] = {
            "ref_id": item.id,
            "file": item.path.name,
            "duration_s": round(float(item.duration_s), 3),
            "hyp_text": text,
            "participant_name": SPEAKER_DISPLAY_NAME,
        }
        if err_msg:
            row["error"] = err_msg
            row["note"] = err_msg
        if item.ref_text:
            row["ref_text"] = item.ref_text
            row["wer"] = round(wer_fn(item.ref_text, text), 6)
            row["cer"] = round(cer_fn(item.ref_text, text), 6)
        rows.append(row)

    full = " ".join(texts).strip()
    # Remote capture: what Протоколист heard (transport proof).
    if capture_wav.is_file() and capture_wav.stat().st_size > 44:
        try:
            with wave.open(str(capture_wav), "rb") as wf:
                rate = wf.getframerate()
                pcm = wf.readframes(wf.getnframes())
            seg = AudioSegment(
                participant_id="remote",
                seq_start=0,
                seq_end=0,
                sample_rate=rate,
                pcm16_le=pcm,
            )
            heard = (asr.transcribe(seg) or "").strip()
            if heard:
                full = heard
        except Exception:  # noqa: BLE001
            pass
    return rows, full


def _run_live_mp3_dir(
    *,
    mp3_dir: Path,
    asr_profile: str,
    out_dir: Path,
    app_home: Path | None,
    score_text: bool,
    asr_engine_name: str,
    timeout_s: float | None,
    started: str,
    wall0: float,
    stage_ms: dict[str, int],
) -> tuple[Any, int]:
    """Live path C using user audio folder (no corpus TTS / no fake WER)."""
    from jazz_scribe.selftest.mp3_dir import (
        Mp3DirError,
        estimate_mp3_playlist_ms,
        load_mp3_playlist,
        playlist_manifest,
    )
    from jazz_scribe.selftest.tts import write_silence_wav

    t = time.perf_counter()
    try:
        playlist = load_mp3_playlist(mp3_dir)
    except Mp3DirError as exc:
        print(f"selftest live mp3-dir: {exc.format()}", flush=True)
        report = new_report(
            started_at=started,
            ended_at=_utc_now(),
            mode="live",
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
        report.metrics = {"stage_timings_ms": stage_ms}
        write_report_json(report, out_dir / "selftest-report.json")
        write_report_md(report, out_dir / "selftest-report.md")
        return report, 2

    audio_dir = out_dir / "playlist_audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    for item in playlist.items:
        dst = audio_dir / item.path.name
        if item.path.resolve() != dst.resolve():
            dst.write_bytes(item.path.read_bytes())

    prime = write_silence_wav(audio_dir / "_prime.wav", duration_ms=2000)
    node_playlist = [
        {
            "id": "_prime",
            "speaker": "speaker_a",
            "file": prime.name,
            "pause_ms_after": 500,
            "path": str(prime.resolve()),
        }
    ]
    node_playlist.extend(
        {
            "id": item.id,
            "speaker": item.speaker,
            "file": item.path.name,
            "pause_ms_after": item.pause_ms_after,
            "path": str((audio_dir / item.path.name).resolve()),
        }
        for item in playlist.items
    )
    playlist_ms = estimate_mp3_playlist_ms(playlist, prime_ms=2500)
    stage_ms["tts_ms"] = _ms_since(t)
    stage_ms["playlist_audio_ms"] = playlist_ms
    (out_dir / "mp3-playlist.json").write_text(
        json.dumps(playlist_manifest(playlist), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    capture_wav = out_dir / "remote_capture.wav"
    timeout_s = live_timeout_s(playlist_ms, override_s=timeout_s)

    t = time.perf_counter()
    dj: DualJoinResult = run_dual_join(
        app_home=app_home,
        timeout_s=timeout_s,
        playlist=node_playlist,
        audio_dir=audio_dir,
        capture_wav=capture_wav,
        playlist_ms=playlist_ms,
        artifacts_dir=out_dir,
    )
    stage_ms["room_publish_capture_ms"] = _ms_since(t)

    if dj.exit_code == 2 and not dj.ok:
        fatal = ""
        hint = ""
        if isinstance(dj.raw, dict):
            fatal = str(dj.raw.get("fatal") or "")
            hint = str(dj.raw.get("hint") or "")
            if dj.raw.get("missing") == ["JAZZ_SDK_KEY"]:
                fatal = fatal or "JAZZ_SDK_KEY отсутствует"
                hint = hint or (
                    "Добавьте ключ в .env (значение не логируется); "
                    "проверка: jazz-scribe doctor"
                )
        checks = ["infra: dual-join unavailable"]
        if fatal:
            checks.append(f"infra: {fatal}")
        notes = ["live mp3-dir selftest; secrets only via env/.env"]
        if hint:
            notes.append(f"hint: {hint}")
            print(f"selftest live infra: {fatal or 'failed'}\n  → {hint}", flush=True)
        report = new_report(
            started_at=started,
            ended_at=_utc_now(),
            mode="live",
            room_created=False,
            participants=[SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME],
            corpus=playlist.id,
            asr_profile=asr_profile,
            asr_engine=asr_engine_name,
            tts_provider="n/a",
            pass_=False,
            failed_checks=checks,
            app_version=__version__,
            notes=notes,
        )
        report.metrics = {"stage_timings_ms": stage_ms, "timeout_s": timeout_s}
        write_report_json(report, out_dir / "selftest-report.json")
        write_report_md(report, out_dir / "selftest-report.md")
        (out_dir / "dual-join.json").write_text(
            json.dumps(dj.raw, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return report, 2

    audio_metrics = metrics_from_dual_join(dj.raw if isinstance(dj.raw, dict) else {})
    markers: list[dict[str, Any]] = []
    if isinstance(dj.raw, dict):
        markers = list(dj.raw.get("utteranceMarkers") or [])
        if not markers:
            pub = ((dj.raw.get("speaker") or {}) if isinstance(dj.raw.get("speaker"), dict) else {})
            markers = list((pub.get("publish") or {}).get("utteranceMarkers") or [])

    failed: list[str] = []
    if not dj.ok:
        failed.append("dual-join roster/disclosure failed")

    utterance_rows: list[dict[str, Any]] = []
    asr_name = asr_engine_name
    asr_notes: list[str] = []
    full_asr_text = ""
    scored_wers: list[float] = []
    scored_cers: list[float] = []

    t = time.perf_counter()
    if score_text and capture_wav.is_file() and capture_wav.stat().st_size > 44:
        try:
            if asr_engine_name in {"auto", "gigaam"}:
                try:
                    import gigaam  # type: ignore  # noqa: F401
                except NATIVE_IMPORT_ERRORS as exc:
                    cause = describe_import_failure(exc)
                    msg = (
                        "gigaam is not usable — auto/live selftest falls back to "
                        "faster-whisper (install jazz-scribe[asr-gigaam] / use a "
                        f"portable zip that ships it). Cause: {cause}"
                    )
                    print(f"ASR note: {msg}", flush=True)
                    asr_notes.append(msg)
                    if asr_engine_name == "gigaam":
                        raise ImportError(msg) from None
            asr = build_asr_engine(
                AsrConfig(engine=asr_engine_name, profile=asr_profile, language="ru")
            )
            resolved = getattr(asr, "name", asr_engine_name) or asr_engine_name
            resolved_model = getattr(asr, "model", None) or asr_profile
            asr_name = f"{resolved}/{resolved_model}"
            print(f"ASR resolved: {asr_name} (request={asr_engine_name})", flush=True)
            utterance_rows, full_asr_text = hypotheses_from_mp3_capture(
                playlist=playlist,
                capture_wav=capture_wav,
                markers=markers,
                asr=asr,
                out_dir=out_dir,
            )
            for row in utterance_rows:
                if "wer" in row:
                    scored_wers.append(float(row["wer"]))
                if "cer" in row:
                    scored_cers.append(float(row["cer"]))
                if row.get("error"):
                    failed.append(f"decode:{row.get('file')}: {row['error']}")
                    asr_notes.append(str(row["error"]))
        except Exception as exc:  # noqa: BLE001
            failed.append(f"asr: {exc}")
            asr_name = f"{asr_engine_name}/error"
            full_asr_text = ""
    elif score_text:
        failed.append("infra: missing remote capture wav for ASR")
    stage_ms["asr_ms"] = _ms_since(t)

    stage_ms["score_ms"] = 0
    stage_ms["total_wall_ms"] = _ms_since(wall0)
    audio_seconds = sum(float(i.duration_s) for i in playlist.items)
    asr_ms = float(stage_ms.get("asr_ms") or 0)
    metrics: dict[str, Any] = {
        "wer": (round(sum(scored_wers) / len(scored_wers), 6) if scored_wers else None),
        "cer": (round(sum(scored_cers) / len(scored_cers), 6) if scored_cers else None),
        "attribution_accuracy": None,
        **audio_metrics,
        "stage_timings_ms": stage_ms,
        "timeout_s": timeout_s,
        "playlist_audio_ms": playlist_ms,
        "total_wall_ms": stage_ms["total_wall_ms"],
        "audio_seconds": round(audio_seconds, 3),
        "files": playlist_manifest(playlist),
        "full_asr_text": full_asr_text,
    }
    if audio_seconds > 0 and asr_ms > 0:
        metrics["rtf"] = round((asr_ms / 1000.0) / audio_seconds, 4)
    if capture_wav.is_file():
        metrics["capture_wav_rms"] = round(wav_max_rms(capture_wav), 6)
        metrics["capture_wav_seconds"] = round(wav_duration_seconds(capture_wav), 3)

    # Audio gates only (no WER thresholds without corpus refs).
    thr = thresholds_for(asr_profile, config_path=default_config_path())
    failed.extend(
        evaluate_thresholds(
            {
                "wer": None,
                "cer": None,
                "attribution_accuracy": None,
                "audio_loss_ratio": float(audio_metrics.get("audio_loss_ratio") or 0.0),
                "remote_max_rms": audio_metrics.get("remote_max_rms"),
            },
            thr,
            require_audio=True,
        )
    )
    if score_text and not full_asr_text and not any(
        (r.get("hyp_text") or "").strip() for r in utterance_rows
    ):
        if not any(
            f.startswith("asr:") or f.startswith("infra:") or f.startswith("decode:")
            for f in failed
        ):
            failed.append("asr: пустой распознанный текст")
        elif any(f.startswith("decode:") for f in failed) and not any(
            f.startswith("asr:") for f in failed
        ):
            # Decode failures already explain empty hyp_text — keep them as the cause.
            pass

    failed = list(dict.fromkeys(failed))
    report = new_report(
        started_at=started,
        ended_at=_utc_now(),
        mode="live",
        room_created=dj.room_created,
        participants=dj.roster_names or [SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME],
        corpus=playlist.id,
        asr_profile=asr_profile,
        asr_engine=asr_name,
        tts_provider="n/a",
        metrics=metrics,
        utterances=utterance_rows,
        pass_=not failed,
        failed_checks=failed,
        app_version=__version__,
        notes=[
            "live mp3-dir: user audio → path C playlist → remote PCM → ASR",
            "WER/CER only when sidecar .txt exists; otherwise fields stay null",
            f"timeout_s={timeout_s}; playlist_audio_ms={playlist_ms}",
            f"total_wall_ms={stage_ms['total_wall_ms']} (measured this run)",
            f"dir={playlist.dir}",
            *asr_notes,
        ],
    )
    write_report_json(report, out_dir / "selftest-report.json")
    write_report_md(report, out_dir / "selftest-report.md")
    (out_dir / "dual-join.json").write_text(
        json.dumps(dj.raw, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    code = 0 if report.pass_ else 1
    if not dj.ok and dj.exit_code == 2:
        code = 2
    return report, code
