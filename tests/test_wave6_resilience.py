"""Wave 6: long-sim gates, deferred stitch, glossary/participants, live selftest meta."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe import __version__
from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.asr.polish import polish_asr_text
from jazz_scribe.cli import _asr_config_from_args, _polish_from_asr_config
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.simulator import run_long_meeting_emulation
from jazz_scribe.transport import encode_message, encode_pcm_frame

REPO = Path(__file__).resolve().parents[1]
SOVA_BASELINE = REPO / "evals" / "baselines" / "sova-rudevices-real-speech.json"
# Soft ceiling vs published GigaAM particle-polish baseline (~0.086); mock/CI gate.
SOVA_GIGAAM_WER_CEILING = 0.12


def _pcm(seconds: float = 0.4, rate: int = 16000) -> bytes:
    return b"\x00\x40" * int(rate * seconds)


class _SeqPhraseAsr(MockAsrEngine):
    """Unique phrase per segment so stitch gaps/dupes are detectable."""

    def __init__(self) -> None:
        super().__init__()
        self.calls = 0

    def transcribe(self, segment: AudioSegment) -> str:
        self.calls += 1
        return f"фраза-{self.calls}-seq{segment.seq_start}"


def test_long_meeting_150m_mock_regression_gates(tmp_path: Path) -> None:
    asr = build_asr_engine(AsrConfig(engine="mock", profile="fast"))
    metrics = run_long_meeting_emulation(
        meetings_root=tmp_path,
        meeting_id="wave6-long",
        asr=asr,
        speakers=3,
        meeting_minutes=150.0,
        audio_budget_minutes=2.0,
        long_utterance_seconds=30.0,
        window_seconds=20.0,
        chunk_seconds=0.5,
        max_queued_audio_seconds=300.0,
        async_asr=True,
        asr_profile="fast",
    )
    assert metrics["meeting_minutes"] == 150.0
    assert int(metrics["asr_chunks"] or 0) >= 1
    assert int(metrics["asr_errors"] or 0) == 0
    assert int(metrics["overflow_drop_count"] or 0) == 0
    assert float(metrics["lost_audio_seconds"] or 0.0) == 0.0
    assert float(metrics["max_queue_lag_seconds"] or 0.0) < 30.0
    # Plateau after warmup: second half must not keep climbing hard.
    plateau = metrics.get("rss_plateau_delta_mb")
    if plateau is not None:
        assert float(plateau) < 64.0
    # Normal mock load must stay in live ASR (no accidental defer).
    assert metrics.get("asr_mode") in {None, "live"}
    assert int(metrics.get("asr_timeouts") or 0) == 0


def test_sova_baseline_wer_ceiling_documented() -> None:
    data = json.loads(SOVA_BASELINE.read_text(encoding="utf-8"))
    run = data["runs"]["gigaam_v2_rnnt_particle_polish"]
    wer = float(run["wer"])
    assert wer < SOVA_GIGAAM_WER_CEILING
    assert run["engine"] == "gigaam"
    assert "v2_rnnt" in str(run["model"])
    # Regression anchor: published particle polish must beat pre-particle.
    pre = float(data["runs"]["gigaam_v2_rnnt_pre_particle"]["wer"])
    assert wer <= pre + 1e-9


def test_sova_like_polish_does_not_regress_particle_wer() -> None:
    # Tiny SOVA-like subset (hyphen particles) — polish must not worsen token WER.
    from jazz_scribe.selftest.scorer import wer

    refs = [
        "чуть-чуть позже",
        "всё-таки решили",
        "из-за сети",
    ]
    raw = [
        "чуть чуть позже",
        "всё таки решили",
        "из за сети",
    ]
    polished = [polish_asr_text(t) for t in raw]
    raw_wer = sum(wer(r, h) for r, h in zip(refs, raw, strict=True)) / len(refs)
    pol_wer = sum(wer(r, h) for r, h in zip(refs, polished, strict=True)) / len(refs)
    assert pol_wer <= raw_wer
    assert pol_wer < 0.35


def test_deferred_catchup_stitches_without_gaps_or_dupes(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "defer-e2e")
    asr = _SeqPhraseAsr()
    pipe = MeetingPipeline(
        store,
        asr,
        window_seconds=0.25,
        async_asr=False,
        auto_defer_asr=False,
        names={"alice": "Алиса"},
    )
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": "t0",
                "type": "participant_joined",
                "participant_id": "alice",
                "participant_name": "Алиса",
            },
        )
    )
    # Live phase: two windows.
    for i in range(2):
        pipe.handle_line(
            encode_pcm_frame(
                participant_id="alice",
                seq=i,
                sample_rate=16000,
                pcm16_le=_pcm(0.3),
            )
        )
    live_chunks = pipe._segment_count
    assert live_chunks >= 1
    live_texts = [
        json.loads(line)["text"]
        for line in store.transcript_jsonl_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    pipe.enter_deferred_asr(reason="test_overload")
    assert pipe.asr_mode == "deferred"
    # Deferred phase: more PCM while recording continues (pcm capture conceptually on).
    for i in range(2, 6):
        pipe.handle_line(
            encode_pcm_frame(
                participant_id="alice",
                seq=i,
                sample_rate=16000,
                pcm16_le=_pcm(0.3),
            )
        )
    assert pipe._segment_count == live_chunks  # no live ASR while deferred
    assert len(pipe._deferred_segments) >= 1

    pipe.finish()
    rows = [
        json.loads(line)
        for line in store.transcript_jsonl_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    texts = [r["text"] for r in rows]
    assert len(texts) >= len(live_texts) + 1
    # No duplicate consecutive identical lines after stitch.
    for a, b in zip(texts, texts[1:], strict=False):
        assert a != b
    # Catch-up phrases appear and are unique.
    catchup = [t for t in texts if t not in live_texts]
    assert catchup
    assert len(catchup) == len(set(catchup))
    assert all(t.startswith("фраза-") for t in texts)


def test_live_cli_accepts_glossary_and_participants(tmp_path: Path) -> None:
    from argparse import Namespace

    gloss = tmp_path / "g.json"
    gloss.write_text(
        json.dumps({"салют джаз": "СалютДжаз"}, ensure_ascii=False),
        encoding="utf-8",
    )
    args = Namespace(
        asr="mock",
        asr_profile="balanced",
        asr_model=None,
        vad="energy",
        asr_language="ru",
        asr_glossary=[],
        asr_initial_prompt=None,
        no_asr_polish=False,
        asr_low_memory=False,
        asr_glossary_file=None,
        glossary_file=gloss,
        participants=["Иван Петров"],
        participants_file=None,
        asr_glossary_fuzzy=False,
        app_home=None,
        meeting_dir=None,
        out_dir=None,
    )
    cfg = _asr_config_from_args(args)
    assert cfg.polish_glossary_path == str(gloss)
    polish = _polish_from_asr_config(cfg, fuzzy=False, args=args)
    assert polish.enabled
    text = polish_asr_text("салют джаз", options=polish)
    assert "СалютДжаз" in text
    keys = " ".join((polish.term_map or {}).keys()).casefold()
    assert "иван" in keys or "петров" in keys


def test_dynamic_participant_join_updates_polish_without_breaking_asr(
    tmp_path: Path,
) -> None:
    store = MeetingStore(tmp_path, "roster-dyn")
    gloss = tmp_path / "base.json"
    gloss.write_text(json.dumps({"салют джаз": "СалютДжаз"}, ensure_ascii=False), encoding="utf-8")
    from jazz_scribe.asr.polish import default_polish_options

    polish = default_polish_options(glossary_path=gloss, participants_pack=None)
    pipe = MeetingPipeline(
        store,
        build_asr_engine(AsrConfig(engine="mock")),
        window_seconds=0.3,
        polish=polish,
        auto_defer_asr=False,
    )
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": "t0",
                "type": "participant_joined",
                "participant_id": "p1",
                "participant_name": "Иван Петров",
            },
        )
    )
    # Mid-meeting new speaker.
    pipe.handle_line(
        encode_message(
            "event",
            {
                "ts": "t1",
                "type": "participant_joined",
                "participant_id": "p2",
                "participant_name": "Мария Сидорова",
            },
        )
    )
    keys = " ".join((pipe.polish.term_map or {}).keys()).casefold()
    assert "иван" in keys or "петров" in keys
    assert "мария" in keys or "сидоров" in keys
    # ASR still works after roster growth.
    pipe.handle_line(
        encode_pcm_frame(
            participant_id="p2", seq=0, sample_rate=16000, pcm16_le=_pcm(0.4)
        )
    )
    pipe.finish()
    assert pipe.recording_state == "left"
    assert int(pipe.metrics_snapshot()["asr_errors"]) == 0


def test_cli_live_help_lists_glossary_and_participants() -> None:
    # Smoke: flags exist on live subcommand (RU help needs UTF-8 on Windows CI).
    import os
    import subprocess
    import sys

    env = os.environ.copy()
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    proc = subprocess.run(
        [sys.executable, "-m", "jazz_scribe", "live", "--help"],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    assert proc.returncode == 0
    out = proc.stdout or ""
    assert "--glossary-file" in out
    assert "--participants" in out
    assert __version__
