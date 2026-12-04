"""CLI entrypoints for fixture / simulator runs."""

from __future__ import annotations

import argparse
from pathlib import Path

from jazz_scribe import __version__
from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.pipeline import run_fixture_lines
from jazz_scribe.simulator import build_demo_meeting_lines, iter_fixture_file


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jazz-scribe", description="jazz-scribe meeting pipeline")
    parser.add_argument("--version", action="version", version=f"jazz-scribe {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sim = sub.add_parser("simulate", help="Run built-in room simulator into meetings/")
    sim.add_argument("--meetings-root", type=Path, default=Path("meetings"))
    sim.add_argument("--meeting-id", default="sim-demo")
    sim.add_argument("--window-seconds", type=float, default=1.0)

    fix = sub.add_parser("replay", help="Replay IPC jsonl fixture file")
    fix.add_argument("fixture", type=Path)
    fix.add_argument("--meetings-root", type=Path, default=Path("meetings"))
    fix.add_argument("--meeting-id", default="replay")
    fix.add_argument("--window-seconds", type=float, default=1.0)

    args = parser.parse_args(argv)
    asr = MockAsrEngine()
    if args.cmd == "simulate":
        lines = build_demo_meeting_lines()
        store = run_fixture_lines(
            lines,
            meetings_root=args.meetings_root,
            meeting_id=args.meeting_id,
            asr=asr,
            window_seconds=args.window_seconds,
            meta={"source": "simulator", "app_version": __version__},
        )
    else:
        lines = list(iter_fixture_file(str(args.fixture)))
        store = run_fixture_lines(
            lines,
            meetings_root=args.meetings_root,
            meeting_id=args.meeting_id,
            asr=asr,
            window_seconds=args.window_seconds,
            meta={"source": "replay", "fixture": str(args.fixture), "app_version": __version__},
        )
    print(f"Wrote meeting artifacts to {store.path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
