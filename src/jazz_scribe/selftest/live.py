"""Live selftest orchestrator: dual-join path C → metrics → report (#76/#77)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jazz_scribe import __version__
from jazz_scribe.selftest.corpus import load_corpus
from jazz_scribe.selftest.dual_join import DualJoinResult, run_dual_join
from jazz_scribe.selftest.metrics import metrics_from_dual_join
from jazz_scribe.selftest.offline import (
    perfect_hypotheses_from_corpus,
    refs_from_corpus,
    speaker_map_from_corpus,
)
from jazz_scribe.selftest.report import new_report, write_report_json, write_report_md
from jazz_scribe.selftest.roles import SCRIBE_DISPLAY_NAME, SPEAKER_DISPLAY_NAME
from jazz_scribe.selftest.scorer import score_transcript
from jazz_scribe.selftest.thresholds import default_config_path, evaluate_thresholds, thresholds_for


def _utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_live_selftest(
    *,
    corpus_id: str = "smoke_ru",
    fixtures_dir: Path | None = None,
    asr_profile: str = "balanced",
    out_dir: Path,
    app_home: Path | None = None,
    score_text: bool = False,
) -> tuple[Any, int]:
    """
    Live room selftest via dual-join harness (path C).

    Full per-utterance ASR scoring against room transcript is optional
    (``score_text`` uses perfect-hyp as a structural smoke when no transcript yet).
    Primary live gates: roster disclosure, remote_max_rms, audio_loss_ratio.

    Exit: 0 pass, 1 threshold fail, 2 infra/secrets.
    """
    started = _utc_now()
    out_dir.mkdir(parents=True, exist_ok=True)

    # Ensure portable Chromium like `jazz-scribe live` (Windows no-admin).
    try:
        from jazz_scribe.live import ensure_chromium, resolve_live_paths

        ensure_chromium(resolve_live_paths(app_home))
    except Exception as exc:  # noqa: BLE001 — surface as infra fail below
        report = new_report(
            started_at=started,
            ended_at=_utc_now(),
            mode="live",
            room_created=False,
            participants=[SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME],
            corpus=corpus_id,
            asr_profile=asr_profile,
            asr_engine="live-room",
            tts_provider="MediaStreamDestination",
            pass_=False,
            failed_checks=[f"infra: chromium setup failed: {exc}"],
            app_version=__version__,
            notes=["live selftest; secrets only via env/.env"],
        )
        report.metrics = {}
        write_report_json(report, out_dir / "selftest-report.json")
        write_report_md(report, out_dir / "selftest-report.md")
        return report, 2

    dj: DualJoinResult = run_dual_join(app_home=app_home)
    if dj.exit_code == 2 and not dj.ok:
        report = new_report(
            started_at=started,
            ended_at=_utc_now(),
            mode="live",
            room_created=False,
            participants=[SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME],
            corpus=corpus_id,
            asr_profile=asr_profile,
            asr_engine="live-room",
            tts_provider="path-C-tone-or-wav",
            pass_=False,
            failed_checks=["infra: dual-join unavailable (secrets or script)"],
            app_version=__version__,
            notes=["live selftest; secrets only via env/.env"],
        )
        report.metrics = {}
        write_report_json(report, out_dir / "selftest-report.json")
        write_report_md(report, out_dir / "selftest-report.md")
        (out_dir / "dual-join.json").write_text(
            json.dumps(dj.raw, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return report, 2

    audio_metrics = metrics_from_dual_join(dj.raw if isinstance(dj.raw, dict) else {})
    metrics: dict[str, Any] = {
        "wer": None,
        "cer": None,
        "attribution_accuracy": None,
        **audio_metrics,
    }

    failed: list[str] = []
    if not dj.ok:
        failed.append("dual-join roster/disclosure failed")
    thr = thresholds_for(asr_profile, config_path=default_config_path())
    # Live audio gates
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

    if score_text:
        try:
            corpus = load_corpus(corpus_id, fixtures_dir=fixtures_dir)
            score = score_transcript(
                refs_from_corpus(corpus),
                perfect_hypotheses_from_corpus(corpus),
                speaker_map=speaker_map_from_corpus(corpus),
            )
            metrics["wer"] = round(score.wer, 6)
            metrics["cer"] = round(score.cer, 6)
            metrics["attribution_accuracy"] = round(score.attribution_accuracy, 6)
        except FileNotFoundError as exc:
            failed.append(f"corpus: {exc}")

    # Deduplicate failed checks
    failed = list(dict.fromkeys(failed))
    report = new_report(
        started_at=started,
        ended_at=_utc_now(),
        mode="live",
        room_created=dj.room_created,
        participants=dj.roster_names
        or [SPEAKER_DISPLAY_NAME, SCRIBE_DISPLAY_NAME],
        corpus=corpus_id,
        asr_profile=asr_profile,
        asr_engine="live-room",
        tts_provider="MediaStreamDestination",
        metrics=metrics,
        utterances=[],
        pass_=not failed,
        failed_checks=failed,
        app_version=__version__,
        notes=[
            "live dual-join path C (setUserAudioInput); ASR transcript WER is offline/CI",
            "latency from remote first-energy vs capturer attach (spike metric)",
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
