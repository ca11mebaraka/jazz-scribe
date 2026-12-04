"""CLI entrypoints for fixture / simulator / protocol / ingest runs."""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from jazz_scribe import __version__
from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.ingest_server import serve_ingest
from jazz_scribe.llm import ProtocolBuilder, default_config, render_protocol_md
from jazz_scribe.llm.config import LlmConfig
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline, run_fixture_lines
from jazz_scribe.simulator import build_demo_meeting_lines, iter_fixture_file


def _add_asr_args(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--asr",
        choices=["mock", "gigaam", "faster_whisper", "auto"],
        default="mock",
        help="ASR engine (CI default: mock)",
    )
    p.add_argument(
        "--asr-profile",
        choices=["fast", "balanced", "quality"],
        default="balanced",
    )
    p.add_argument("--vad", choices=["energy", "silero"], default="energy")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jazz-scribe", description="jazz-scribe meeting pipeline")
    parser.add_argument("--version", action="version", version=f"jazz-scribe {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sim = sub.add_parser("simulate", help="Run built-in room simulator into meetings/")
    sim.add_argument("--meetings-root", type=Path, default=Path("meetings"))
    sim.add_argument("--meeting-id", default="sim-demo")
    sim.add_argument("--window-seconds", type=float, default=1.0)
    sim.add_argument(
        "--protocol",
        choices=["none", "openai_compatible", "skip"],
        default="none",
        help="Build protocol after simulate (default: none/extractive)",
    )
    _add_asr_args(sim)

    fix = sub.add_parser("replay", help="Replay IPC jsonl fixture file")
    fix.add_argument("fixture", type=Path)
    fix.add_argument("--meetings-root", type=Path, default=Path("meetings"))
    fix.add_argument("--meeting-id", default="replay")
    fix.add_argument("--window-seconds", type=float, default=1.0)
    _add_asr_args(fix)

    proto = sub.add_parser("protocol", help="Build protocol.md from an existing meeting folder")
    proto.add_argument("--meetings-root", type=Path, default=Path("meetings"))
    proto.add_argument("--meeting-id", required=True)
    proto.add_argument(
        "--provider",
        choices=["none", "openai_compatible", "gigachat"],
        default="none",
    )
    proto.add_argument("--allow-cloud", action="store_true", default=False)
    proto.add_argument("--base-url", default="http://127.0.0.1:11434/v1")
    proto.add_argument("--model", default="local-model")
    proto.add_argument("--prompts-dir", type=Path, default=None)

    ingest = sub.add_parser(
        "serve-ingest",
        help="TCP IPC ingest server for the JS bridge (default 127.0.0.1:8765)",
    )
    ingest.add_argument("--host", default="127.0.0.1")
    ingest.add_argument("--port", type=int, default=8765)
    ingest.add_argument("--meetings-root", type=Path, default=Path("meetings"))
    ingest.add_argument("--meeting-id", default="live")
    ingest.add_argument("--window-seconds", type=float, default=2.0)
    _add_asr_args(ingest)

    args = parser.parse_args(argv)

    if args.cmd in {"simulate", "replay"}:
        asr = build_asr_engine(
            AsrConfig(engine=args.asr, profile=args.asr_profile, vad=args.vad)
        )
        if args.cmd == "simulate":
            lines = build_demo_meeting_lines()
            store = run_fixture_lines(
                lines,
                meetings_root=args.meetings_root,
                meeting_id=args.meeting_id,
                asr=asr,
                window_seconds=args.window_seconds,
                meta={
                    "source": "simulator",
                    "app_version": __version__,
                    "asr": args.asr,
                },
            )
            if args.protocol != "skip":
                _write_protocol(
                    store,
                    provider=args.protocol,
                    allow_cloud=False,
                    base_url="http://127.0.0.1:11434/v1",
                    model="local-model",
                    prompts_dir=None,
                )
        else:
            lines = list(iter_fixture_file(str(args.fixture)))
            store = run_fixture_lines(
                lines,
                meetings_root=args.meetings_root,
                meeting_id=args.meeting_id,
                asr=asr,
                window_seconds=args.window_seconds,
                meta={
                    "source": "replay",
                    "fixture": str(args.fixture),
                    "app_version": __version__,
                    "asr": args.asr,
                },
            )
        print(f"Wrote meeting artifacts to {store.path}")
        return 0

    if args.cmd == "serve-ingest":
        asr = build_asr_engine(
            AsrConfig(engine=args.asr, profile=args.asr_profile, vad=args.vad)
        )
        store = MeetingStore(args.meetings_root, args.meeting_id)
        store.write_meta(
            {
                "source": "ingest",
                "app_version": __version__,
                "asr": args.asr,
                "asr_profile": args.asr_profile,
            }
        )
        pipeline = MeetingPipeline(store, asr, window_seconds=args.window_seconds)
        server, _thread = serve_ingest(
            pipeline.handle_line, host=args.host, port=args.port
        )
        print(
            f"Ingest listening on {args.host}:{args.port} → {store.path} (asr={args.asr})",
            flush=True,
        )
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pipeline.finish()
            server.shutdown()
            print("Ingest stopped", flush=True)
        return 0

    store = MeetingStore(args.meetings_root, args.meeting_id)
    _write_protocol(
        store,
        provider=args.provider,
        allow_cloud=args.allow_cloud,
        base_url=args.base_url,
        model=args.model,
        prompts_dir=args.prompts_dir,
    )
    print(f"Wrote protocol to {store.protocol_md_path}")
    return 0


def _write_protocol(
    store: MeetingStore,
    *,
    provider: str,
    allow_cloud: bool,
    base_url: str,
    model: str,
    prompts_dir: Path | None,
) -> None:
    cfg = LlmConfig(
        provider=provider,
        allow_cloud=allow_cloud,
        base_url=base_url,
        model=model,
        prompts_dir=prompts_dir or Path("prompts/ru"),
    )
    if provider == "none":
        cfg = default_config(provider="none")
    else:
        cfg.validate()
    builder = ProtocolBuilder(cfg)
    protocol = builder.build(
        transcript_lines=store.read_transcript_lines(),
        participants=store.read_participants_raw(),
    )
    store.write_protocol(protocol.to_dict(), render_protocol_md(protocol))


if __name__ == "__main__":
    raise SystemExit(main())
