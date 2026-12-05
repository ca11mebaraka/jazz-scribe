"""Versioned selftest corpora (Russian reference utterances, no PII)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class SpeakerInfo:
    display_name: str
    role: str = "speaker"


@dataclass(frozen=True)
class Utterance:
    id: str
    speaker: str
    text: str
    pause_ms_after: int = 300
    audio_wav: Path | None = None
    # Eval-loop metadata (optional; defaults keep older fixtures valid).
    tier: int | None = None
    tags: tuple[str, ...] = ()
    max_wer: float | None = None
    max_cer: float | None = None


@dataclass(frozen=True)
class Corpus:
    id: str
    language: str
    description: str
    speakers: dict[str, SpeakerInfo]
    utterances: list[Utterance]
    path: Path
    tier: int = 0
    tags: tuple[str, ...] = ()
    max_wer: float | None = None
    max_cer: float | None = None
    golden: bool = False


def default_fixtures_dir() -> Path:
    """Resolve corpus fixtures for checkout, portable zip, or editable install.

    Order: ``JAZZ_SELFTEST_FIXTURES`` → ``$JAZZ_SCRIBE_HOME/selftest/fixtures`` →
    packaged ``jazz_scribe/selftest/fixtures`` → repo ``tests/fixtures/selftest``.
    """
    import os

    env = os.environ.get("JAZZ_SELFTEST_FIXTURES", "").strip()
    if env:
        return Path(env)
    home = os.environ.get("JAZZ_SCRIBE_HOME", "").strip()
    if home:
        under_home = Path(home) / "selftest" / "fixtures"
        if (under_home / "smoke_ru.json").is_file():
            return under_home
    packaged = Path(__file__).resolve().parent / "fixtures"
    if (packaged / "smoke_ru.json").is_file():
        return packaged
    repo_root = Path(__file__).resolve().parents[3]
    return repo_root / "tests" / "fixtures" / "selftest"


def _as_tags(raw: Any) -> tuple[str, ...]:
    if raw is None:
        return ()
    if isinstance(raw, str):
        parts = [p.strip() for p in raw.split(",")]
        return tuple(p for p in parts if p)
    if isinstance(raw, (list, tuple)):
        return tuple(str(x).strip() for x in raw if str(x).strip())
    return ()


def _as_optional_float(raw: Any) -> float | None:
    if raw is None or raw == "":
        return None
    return float(raw)


def _as_optional_int(raw: Any) -> int | None:
    if raw is None or raw == "":
        return None
    return int(raw)


def load_corpus(corpus_id: str, *, fixtures_dir: Path | None = None) -> Corpus:
    root = fixtures_dir or default_fixtures_dir()
    path = root / f"{corpus_id}.json"
    if not path.is_file():
        raise FileNotFoundError(f"selftest corpus not found: {path}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    speakers = {
        key: SpeakerInfo(
            display_name=str(val.get("display_name") or key),
            role=str(val.get("role") or "speaker"),
        )
        for key, val in dict(raw.get("speakers") or {}).items()
    }
    corpus_tier = int(raw.get("tier") if raw.get("tier") is not None else 0)
    corpus_tags = _as_tags(raw.get("tags"))
    corpus_max_wer = _as_optional_float(raw.get("max_wer"))
    corpus_max_cer = _as_optional_float(raw.get("max_cer"))
    golden = bool(raw.get("golden") or False)

    audio_dir = root / "audio" / str(raw.get("id") or corpus_id)
    utterances: list[Utterance] = []
    for item in list(raw.get("utterances") or []):
        uid = str(item["id"])
        wav_name = item.get("audio_wav")
        wav_path: Path | None = None
        if wav_name:
            candidate = Path(str(wav_name))
            wav_path = candidate if candidate.is_absolute() else (root / candidate)
        else:
            candidate = audio_dir / f"{uid}.wav"
            if candidate.is_file():
                wav_path = candidate
        if wav_path is None or not wav_path.is_file():
            # External corpora (SOVA, …): expected path under app-home cache.
            try:
                from jazz_scribe.selftest.external_corpora import external_audio_path_for

                ext = external_audio_path_for(str(raw.get("id") or corpus_id), uid)
            except Exception:  # noqa: BLE001 — keep corpus load resilient
                ext = None
            if ext is not None:
                # Keep path even if missing so offline ASR can fail with fetch hint
                # instead of silently synthesizing TTS for real-speech refs.
                wav_path = ext
        utt_tier = _as_optional_int(item.get("tier"))
        utterances.append(
            Utterance(
                id=uid,
                speaker=str(item["speaker"]),
                text=str(item["text"]),
                pause_ms_after=(
                    int(item["pause_ms_after"])
                    if "pause_ms_after" in item and item["pause_ms_after"] is not None
                    else 300
                ),
                audio_wav=wav_path,
                tier=utt_tier if utt_tier is not None else corpus_tier,
                tags=_as_tags(item.get("tags")) or corpus_tags,
                max_wer=_as_optional_float(item.get("max_wer")),
                max_cer=_as_optional_float(item.get("max_cer")),
            )
        )
    return Corpus(
        id=str(raw.get("id") or corpus_id),
        language=str(raw.get("language") or "ru"),
        description=str(raw.get("description") or ""),
        speakers=speakers,
        utterances=utterances,
        path=path,
        tier=corpus_tier,
        tags=corpus_tags,
        max_wer=corpus_max_wer,
        max_cer=corpus_max_cer,
        golden=golden,
    )


def list_corpus_ids(*, fixtures_dir: Path | None = None) -> list[str]:
    """Sorted corpus ids (``*.json`` basenames except README)."""
    root = fixtures_dir or default_fixtures_dir()
    if not root.is_dir():
        return []
    return sorted(p.stem for p in root.glob("*.json") if p.is_file())


def load_corpora_up_to_tier(
    max_tier: int,
    *,
    fixtures_dir: Path | None = None,
) -> list[Corpus]:
    """Load all corpora whose corpus-level ``tier`` is ≤ ``max_tier``."""
    out: list[Corpus] = []
    for cid in list_corpus_ids(fixtures_dir=fixtures_dir):
        corpus = load_corpus(cid, fixtures_dir=fixtures_dir)
        if corpus.tier <= int(max_tier):
            out.append(corpus)
    return out


def effective_utterance_thresholds(
    corpus: Corpus,
    utterance: Utterance,
    *,
    fallback_max_wer: float = 0.35,
    fallback_max_cer: float = 0.20,
    use_evals_config: bool = True,
) -> tuple[float, float]:
    """Resolve WER/CER caps: utterance → corpus → tier defaults / fallback."""
    if use_evals_config:
        try:
            from jazz_scribe.selftest.evals_config import (
                load_evals_config,
                thresholds_for_corpus_utterance,
            )

            return thresholds_for_corpus_utterance(
                corpus.tier,
                utterance_max_wer=utterance.max_wer,
                utterance_max_cer=utterance.max_cer,
                corpus_max_wer=corpus.max_wer,
                corpus_max_cer=corpus.max_cer,
                config=load_evals_config(),
            )
        except Exception:  # noqa: BLE001 — keep offline path resilient
            pass
    wer = (
        utterance.max_wer
        if utterance.max_wer is not None
        else corpus.max_wer
        if corpus.max_wer is not None
        else fallback_max_wer
    )
    cer = (
        utterance.max_cer
        if utterance.max_cer is not None
        else corpus.max_cer
        if corpus.max_cer is not None
        else fallback_max_cer
    )
    return float(wer), float(cer)


def corpus_tag_index(corpus: Corpus) -> dict[str, list[str]]:
    """Map tag → utterance ids (corpus tags applied when utterance has none already merged)."""
    index: dict[str, list[str]] = {}
    for utt in corpus.utterances:
        for tag in utt.tags:
            index.setdefault(tag, []).append(utt.id)
    return index
