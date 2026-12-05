"""Generate WAV fixtures for a selftest corpus (local TTS)."""

from __future__ import annotations

import argparse
from pathlib import Path

from jazz_scribe.selftest.corpus import default_fixtures_dir, load_corpus
from jazz_scribe.selftest.tts import build_tts_provider


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate selftest WAV fixtures")
    parser.add_argument("--corpus", default="smoke_ru")
    parser.add_argument(
        "--provider",
        default="espeak-ng",
        choices=["espeak-ng", "espeak", "piper", "silence", "fixture"],
    )
    parser.add_argument("--fixtures-dir", type=Path, default=None)
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--piper-model", type=Path, default=None)
    args = parser.parse_args(argv)

    fixtures = args.fixtures_dir or default_fixtures_dir()
    corpus = load_corpus(args.corpus, fixtures_dir=fixtures)
    out = args.out_dir or (fixtures / "audio" / corpus.id)
    provider = build_tts_provider(
        args.provider,
        out_dir=out,
        corpus_id=corpus.id,
        audio_root=fixtures / "audio",
        piper_model=args.piper_model,
    )
    for utt in corpus.utterances:
        path = provider.synthesize(utt.text, utterance_id=utt.id)
        print(f"{utt.id}\t{path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
