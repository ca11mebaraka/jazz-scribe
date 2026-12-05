"""Versioned selftest corpora (Russian reference utterances, no PII)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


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


@dataclass(frozen=True)
class Corpus:
    id: str
    language: str
    description: str
    speakers: dict[str, SpeakerInfo]
    utterances: list[Utterance]
    path: Path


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
            )
        )
    return Corpus(
        id=str(raw.get("id") or corpus_id),
        language=str(raw.get("language") or "ru"),
        description=str(raw.get("description") or ""),
        speakers=speakers,
        utterances=utterances,
        path=path,
    )
