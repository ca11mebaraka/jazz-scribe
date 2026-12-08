"""Light CLI entry: --explain without importing heavy jazz_scribe.cli deps."""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    # Normalize launcher-style aliases early (same as cli._normalize_argv) without
    # importing cli.py.
    if args:
        if args[0] == "--self-check":
            args = ["self-check", *args[1:]]
        elif args[0] == "--doctor":
            args = ["doctor", *args[1:]]
        elif args[0] == "--preflight":
            args = ["preflight", *args[1:]]
        elif args[0] == "--fetch-models":
            args = ["fetch-models", *args[1:]]

    if "--explain" in args:
        from jazz_scribe.cli_catalog import run_explain

        return run_explain(args)

    from jazz_scribe.cli import main as cli_main

    return cli_main(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
