"""CLI entrypoints for fixture / simulator / protocol / ingest / packaging runs."""

from __future__ import annotations

import argparse
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

from jazz_scribe import __version__
from jazz_scribe.asr import AsrConfig, build_asr_engine
from jazz_scribe.cli_suggest import TOP_LEVEL_COMMANDS, suggest_commands
from jazz_scribe.errors_ru import (
    EXIT_ERROR,
    EXIT_OK,
    EXIT_USAGE,
    asr_deps_error,
    cli_unexpected,
    cli_unknown_command,
    cli_usage,
    emit_cli_error,
    evals_fetch_failed,
    evals_unknown_command,
    evals_unsupported_corpus,
    protocol_write_skipped,
    purge_needs_filter,
    purge_needs_yes,
)
from jazz_scribe.ingest_server import serve_ingest
from jazz_scribe.live import _install_stop_signals, _restore_stop_signals
from jazz_scribe.llm import ProtocolBuilder, default_config, render_protocol_md
from jazz_scribe.llm.config import LlmConfig
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.models_fetch import (
    default_manifest_path,
    fetch_models,
    load_manifest,
    profile_size_hint,
)
from jazz_scribe.pipeline import MeetingPipeline, run_fixture_lines
from jazz_scribe.retention import list_meetings, purge_meetings
from jazz_scribe.self_check import format_report, resolve_app_home, run_self_check
from jazz_scribe.simulator import (
    build_demo_meeting_lines,
    iter_fixture_file,
    run_contention_emulation,
    run_load_simulation,
    run_long_meeting_emulation,
    run_resilience_load,
    run_stress_simulation,
)


def _ensure_utf8_stdio() -> None:
    """Avoid Windows cp1252 crashes on help text (→, ≤, –) outside jazz-scribe.cmd."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception as exc:  # noqa: BLE001 — best-effort on exotic streams
                sys.stderr.write(
                    f"jazz-scribe: utf-8 stdio reconfigure skipped ({type(exc).__name__})\n"
                )


def _add_asr_args(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--asr",
        choices=[
            "mock",
            "gigaam",
            "faster_whisper",
            "auto",
            "language_router",
            "mixed",
            "none",
        ],
        default="mock",
        help="ASR engine (CI default: mock; none = record-only; language_router/mixed = RU+EN)",
    )
    p.add_argument(
        "--asr-profile",
        choices=["fast", "balanced", "quality"],
        default="balanced",
        help="Speed/quality profile (ADR-0002); see jazz_scribe.asr.profiles",
    )
    p.add_argument(
        "--asr-model",
        default=None,
        help="Explicit Whisper/GigaAM model id (skips RAM auto-fallback)",
    )
    p.add_argument(
        "--asr-low-memory",
        action="store_true",
        default=False,
        help="Prefer smaller Whisper models (turbo->medium, medium->small)",
    )
    p.add_argument("--vad", choices=["energy", "silero"], default="energy")
    p.add_argument("--asr-language", default="ru", help="ASR language code (default: ru)")
    p.add_argument(
        "--asr-glossary",
        action="append",
        default=[],
        help="Term for ASR initial_prompt glossary (repeatable)",
    )
    p.add_argument(
        "--asr-initial-prompt",
        default=None,
        help="Optional custom initial_prompt for ASR decode",
    )
    p.add_argument(
        "--no-asr-polish",
        action="store_true",
        default=False,
        help="Disable post-ASR number/glossary polish (raw transcript text only)",
    )
    p.add_argument(
        "--asr-glossary-file",
        type=Path,
        default=None,
        help=(
            "TOML/JSON glossary map, rich pack, manifest.toml, or config/glossaries/ "
            "directory (extends defaults; see docs/design/jargon-sets-ru.md)"
        ),
    )
    p.add_argument(
        "--glossary-file",
        type=Path,
        default=None,
        help=(
            "Alias for --asr-glossary-file; also reads "
            "JAZZ_SCRIBE_GLOSSARY_FILE / JAZZ_GLOSSARY_FILE"
        ),
    )
    p.add_argument(
        "--participants",
        action="append",
        default=[],
        help=(
            "Meeting participant name for dynamic glossary "
            "(repeatable; Name|alias or comma-separated)"
        ),
    )
    p.add_argument(
        "--participants-file",
        type=Path,
        default=None,
        help="participants.json or text list for dynamic name glossary",
    )
    p.add_argument(
        "--asr-glossary-fuzzy",
        action="store_true",
        default=False,
        help=(
            "Opt-in fuzzy/post-Levenshtein glossary fixes for pack entries with "
            "fuzzy=true (default off; GigaAM has no hotwords)"
        ),
    )


def _resolved_glossary_path(args: argparse.Namespace) -> Path | None:
    from jazz_scribe.asr.glossary_resolve import resolve_cli_glossary_path

    return resolve_cli_glossary_path(
        glossary_file=getattr(args, "glossary_file", None),
        asr_glossary_file=getattr(args, "asr_glossary_file", None),
    )


def _participants_pack_from_args(args: argparse.Namespace):
    from jazz_scribe.asr.glossary_names import (
        load_participants_file,
        parse_participants_arg,
        participants_to_pack,
    )

    people = parse_participants_arg(getattr(args, "participants", None))
    path = getattr(args, "participants_file", None)
    if path is not None:
        people.extend(load_participants_file(Path(path)))
    if not people:
        return None
    return participants_to_pack(people)


def _asr_config_from_args(args: argparse.Namespace) -> AsrConfig:
    gloss = _resolved_glossary_path(args)
    return AsrConfig(
        engine=args.asr,
        profile=args.asr_profile,
        model=args.asr_model,
        vad=args.vad,
        language=args.asr_language,
        glossary=list(args.asr_glossary or []),
        initial_prompt=args.asr_initial_prompt,
        low_memory=bool(getattr(args, "asr_low_memory", False)),
        polish=not bool(getattr(args, "no_asr_polish", False)),
        polish_glossary_path=str(gloss) if gloss else None,
    )


def _polish_from_asr_config(
    cfg: AsrConfig,
    *,
    fuzzy: bool = False,
    args: argparse.Namespace | None = None,
):
    from jazz_scribe.asr.polish import PolishOptions, default_polish_options

    path = Path(cfg.polish_glossary_path) if cfg.polish_glossary_path else None
    participants_pack = _participants_pack_from_args(args) if args is not None else None
    project_dir = None
    meeting_dir = None
    if args is not None:
        meeting_dir = getattr(args, "meeting_dir", None) or getattr(args, "out_dir", None)
        app_home = getattr(args, "app_home", None)
        if app_home is not None:
            project_dir = Path(app_home)
    opts = default_polish_options(
        enabled=bool(cfg.polish),
        glossary_path=path,
        fuzzy=fuzzy,
        project_dir=Path(project_dir) if project_dir else None,
        meeting_dir=Path(meeting_dir) if meeting_dir else None,
        participants_pack=participants_pack,
    )
    # Preserve granular number/glossary toggles from AsrConfig.
    return PolishOptions(
        enabled=opts.enabled,
        numbers=bool(cfg.polish_numbers),
        glossary=bool(cfg.polish_glossary),
        term_map=opts.term_map,
        fuzzy=opts.fuzzy,
        fuzzy_max_distance=opts.fuzzy_max_distance,
        fuzzy_min_token_len=opts.fuzzy_min_token_len,
        glossary_pack=opts.glossary_pack,
    )


def _normalize_argv(argv: list[str] | None) -> list[str]:
    """Map jazz-scribe.cmd style flags to subcommands."""
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        return args
    if args[0] == "--self-check":
        return ["self-check", *args[1:]]
    if args[0] == "--doctor":
        # Full environment doctor (not the slim self-check smoke).
        return ["doctor", *args[1:]]
    if args[0] == "--preflight":
        return ["preflight", *args[1:]]
    if args[0] == "--fetch-models":
        return ["fetch-models", *args[1:]]
    return args


def _shell_completion_script(shell: str) -> str:
    """Minimal bash/zsh completion listing top-level commands."""
    cmds = " ".join(TOP_LEVEL_COMMANDS)
    if shell == "zsh":
        return (
            "#compdef jazz-scribe\n"
            f"_jazz_scribe_cmds=({cmds})\n"
            "_arguments '1:command:($_jazz_scribe_cmds)' '*::arg:->args'\n"
        )
    # bash
    return (
        "_jazz_scribe_completion() {\n"
        f"  local cmds=\"{cmds}\"\n"
        "  COMPREPLY=( $(compgen -W \"$cmds\" -- \"${COMP_WORDS[COMP_CWORD]}\") )\n"
        "}\n"
        "complete -F _jazz_scribe_completion jazz-scribe\n"
        "complete -F _jazz_scribe_completion jazz-scribe.cmd\n"
    )


def _maybe_unknown_command(argv: list[str]) -> int | None:
    """If first token looks like a mistyped subcommand, print did-you-mean and exit 2."""
    if not argv:
        return None
    head = argv[0]
    if head.startswith("-"):
        return None
    if head in TOP_LEVEL_COMMANDS:
        return None
    # Nested help / known argparse will handle flags; only bare unknown verbs.
    suggestions = suggest_commands(head)
    emit_cli_error(cli_unknown_command(head, suggestions=suggestions))
    return EXIT_USAGE


def _extract_debug_flag(argv: list[str]) -> tuple[list[str], bool]:
    """Allow ``--debug`` anywhere; strip it before argparse."""
    debug = False
    out: list[str] = []
    for a in argv:
        if a == "--debug":
            debug = True
            continue
        out.append(a)
    return out, debug


def _apply_catalog_help(parser: argparse.ArgumentParser, lang: str, command: str = "") -> None:
    """Replace argparse help/description strings from cli-options.yaml for one language."""
    try:
        from jazz_scribe.cli_catalog import load_catalog
    except Exception:  # noqa: BLE001 — help still works with baked-in strings
        return
    try:
        cat = load_catalog()
    except Exception:  # noqa: BLE001
        return

    if command == "":
        parser.description = cat.tool_help(lang)
    else:
        rec = cat.commands.get(command)
        if rec is not None:
            parser.description = rec.help_text(lang)

    skip_dest = {"help", "cmd", "meetings_cmd", "evals_cmd", "glossary_cmd", "llm_cmd"}
    for action in parser._actions:  # noqa: SLF001 — intentional help rewrite
        if isinstance(action, argparse._SubParsersAction):  # noqa: SLF001
            continue
        if isinstance(action, argparse._HelpAction):  # noqa: SLF001
            action.help = (
                "показать эту справку и выйти"
                if lang == "ru"
                else "show this help message and exit"
            )
            continue
        if action.option_strings:
            longs = [o for o in action.option_strings if o.startswith("--")]
            flag = longs[0] if longs else action.option_strings[0]
        else:
            if action.dest in skip_dest:
                continue
            flag = action.dest
        opt = cat.find_option(command, flag) if flag else None
        if opt is None and flag:
            opt = cat.find_option("", flag)
        if opt is not None:
            action.help = opt.help_text(lang)

    for action in parser._actions:  # noqa: SLF001
        if not isinstance(action, argparse._SubParsersAction):  # noqa: SLF001
            continue
        for name, sub in action.choices.items():
            child_cmd = f"{command} {name}".strip()
            rec = cat.commands.get(child_cmd)
            if rec is not None and hasattr(action, "_choices_actions"):
                for ca in action._choices_actions:  # noqa: SLF001
                    if ca.dest == name:
                        ca.help = rec.help_text(lang)
            _apply_catalog_help(sub, lang, child_cmd)


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8_stdio()
    argv = _normalize_argv(argv)
    from jazz_scribe.cli_catalog import (
        extract_explain_flag,
        extract_lang_flag,
        resolve_lang,
    )

    argv, lang_token = extract_lang_flag(argv)
    argv, explain = extract_explain_flag(argv)
    lang = resolve_lang(lang_token)
    if explain:
        # Handled inside main() so the console_scripts entry point stays on
        # jazz_scribe.cli:main — changing it rewrites the launcher exe and would
        # register as runtime drift in the logic-package fingerprint gate.
        from jazz_scribe.cli_catalog import render_explain

        text, code = render_explain(argv, lang=lang)
        if code == EXIT_OK and text:
            sys.stdout.write(text if text.endswith("\n") else text + "\n")
        return code
    argv, debug = _extract_debug_flag(argv)
    try:
        from jazz_scribe.logging_setup import configure_logging

        configure_logging(level="DEBUG" if debug else None)
    except Exception as exc:  # noqa: BLE001 — logging must never block CLI
        sys.stderr.write(f"jazz-scribe: logging setup skipped ({type(exc).__name__}: {exc})\n")
    try:
        return _main_impl(argv, debug=debug, lang=lang)
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return EXIT_OK
        if isinstance(code, int):
            return code
        return EXIT_ERROR
    except Exception as exc:  # noqa: BLE001 — CLI boundary: RU message, optional traceback
        emit_cli_error(cli_unexpected(exc), debug=debug, exc=exc)
        return EXIT_ERROR


class _CatalogHelpFormatter(argparse.RawDescriptionHelpFormatter):
    """Translate argparse section titles when --lang=ru (stdlib defaults are English)."""

    def __init__(self, *args, lang: str = "ru", **kwargs):
        self._js_lang = lang
        super().__init__(*args, **kwargs)

    def start_section(self, heading):  # noqa: ANN001 — argparse API
        if self._js_lang == "ru" and heading:
            heading = {
                "positional arguments": "позиционные аргументы",
                "options": "опции",
                "optional arguments": "опции",
            }.get(heading, heading)
        super().start_section(heading)


def _main_impl(argv: list[str], *, debug: bool = False, lang: str = "ru") -> int:
    early = _maybe_unknown_command(argv)
    if early is not None:
        return early

    def _fmt(prog: str) -> argparse.HelpFormatter:
        return _CatalogHelpFormatter(prog, lang=lang)

    parser = argparse.ArgumentParser(
        prog="jazz-scribe",
        formatter_class=_fmt,
        description=(
            "jazz-scribe: транскрипт и протокол встреч SaluteJazz (CPU). "
            "Лайв: «live» (не join). Памятка оператора: docs/live-operator-runbook-ru.md"
        ),
    )
    parser.add_argument("--version", action="version", version=f"jazz-scribe {__version__}")
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Показать traceback при неожиданных ошибках (по умолчанию скрыт)",
    )
    parser.add_argument(
        "--lang",
        choices=["ru", "en", "auto"],
        default="ru",
        help="Язык справки/--explain: ru, en или auto (JAZZ_LANG / LANG)",
    )
    parser.add_argument(
        "--explain",
        action="store_true",
        help="Пояснить инструмент, команду или перечисленные опции (без побочных эффектов)",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    sc = sub.add_parser("self-check", help="Дымовая проверка portable install (M4)")
    sc.add_argument("--app-home", type=Path, default=None)

    doc = sub.add_parser(
        "doctor",
        help="Полная диагностика окружения (версия, extras, диск, ffmpeg, секреты)",
    )
    doc.add_argument("--app-home", type=Path, default=None)
    doc.add_argument(
        "--json",
        action="store_true",
        help="Машиночитаемый JSON на stdout (секреты только set/missing)",
    )
    doc.add_argument(
        "--no-network",
        action="store_true",
        help="Не проверять egress (offline CI)",
    )
    doc.add_argument(
        "--min-free-mb",
        type=float,
        default=512.0,
        help="Порог свободного места (МБ) для FAIL (default 512)",
    )

    pre = sub.add_parser(
        "preflight",
        help=(
            "Перед live: диск/RAM/модели/TLS/ASR RTF (секреты только set/missing). "
            "Код 1 = есть FAIL — чините до входа в комнату"
        ),
    )
    pre.add_argument("--app-home", type=Path, default=None)
    pre.add_argument(
        "--url",
        default=None,
        help="URL комнаты или сервера SaluteJazz (только DNS/TLS; ключи не отправляются)",
    )
    pre.add_argument(
        "--json",
        action="store_true",
        help="JSON-отчёт в stdout (секреты только present/missing, без значений)",
    )
    pre.add_argument(
        "--no-network",
        action="store_true",
        help="Пропустить DNS/TLS SaluteJazz (offline / CI)",
    )
    pre.add_argument(
        "--no-asr-probe",
        action="store_true",
        help="Не гонять ~3 с синтетики через ASR (быстрее, без оценки RTF)",
    )
    pre.add_argument(
        "--hours",
        type=float,
        default=3.0,
        help="Целевые часы mono WAV 16 кГц для оценки диска (default 3)",
    )
    _add_asr_args(pre)

    comp = sub.add_parser("completion", help="Скрипт автодополнения shell (bash/zsh)")
    comp.add_argument("shell", choices=["bash", "zsh"], help="Тип shell")

    fm = sub.add_parser("fetch-models", help="Скачать профиль моделей в models/")
    fm.add_argument(
        "--profile",
        choices=["smoke", "fast", "balanced", "quality"],
        default="balanced",
    )
    fm.add_argument("--models-dir", type=Path, default=None)
    fm.add_argument("--manifest", type=Path, default=None)
    fm.add_argument("--app-home", type=Path, default=None)

    sim = sub.add_parser("simulate", help="Run built-in room simulator into meetings/")
    sim.add_argument("--meetings-root", type=Path, default=Path("meetings"))
    sim.add_argument("--meeting-id", default="sim-demo")
    sim.add_argument("--window-seconds", type=float, default=1.0)
    sim.add_argument(
        "--protocol",
        choices=["none", "openai_compatible", "skip"],
        default="none",
        help=(
            "После simulate: none=локальный extractive protocol.md (default); "
            "openai_compatible=LLM; skip=не писать protocol"
        ),
    )
    _add_asr_args(sim)

    fix = sub.add_parser("replay", help="Replay IPC jsonl fixture file")
    fix.add_argument("fixture", type=Path)
    fix.add_argument("--meetings-root", type=Path, default=Path("meetings"))
    fix.add_argument("--meeting-id", default="replay")
    fix.add_argument("--window-seconds", type=float, default=1.0)
    _add_asr_args(fix)

    proto = sub.add_parser(
        "protocol",
        help=(
            "Собрать protocol.md из папки встречи (путь или --meeting-id). "
            "Default provider=none = локальный extractive; облако только с --allow-cloud"
        ),
    )
    proto.add_argument(
        "meeting",
        nargs="?",
        type=Path,
        default=None,
        help="Путь к meetings/<id>/ (пример: meetings\\2026-12-07_10-00-00_room)",
    )
    proto.add_argument("--meetings-root", type=Path, default=Path("meetings"))
    proto.add_argument(
        "--meeting-id",
        default=None,
        help="Id встречи под --meetings-root (если не указан путь)",
    )
    proto.add_argument(
        "--provider",
        choices=["none", "openai_compatible", "ollama", "hybrid", "gigachat"],
        default="none",
        help="none=extractive без LLM (default); облако требует --allow-cloud",
    )
    proto.add_argument(
        "--allow-cloud",
        action="store_true",
        default=False,
        help="Явно разрешить облачный LLM (иначе отказ, код 2)",
    )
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
    ingest.add_argument(
        "--window-seconds",
        type=float,
        default=20.0,
        help="Max utterance length for VAD segmenter (default 20s)",
    )
    _add_asr_args(ingest)

    load = sub.add_parser("load-sim", help="N-speaker load simulation with RTF proxy metrics (M5)")
    load.add_argument("--meetings-root", type=Path, default=Path("meetings"))
    load.add_argument("--meeting-id", default="load-sim")
    load.add_argument("--speakers", type=int, default=4)
    load.add_argument("--rounds", type=int, default=5)
    load.add_argument("--window-seconds", type=float, default=1.0)
    load.add_argument("--chunk-seconds", type=float, default=0.5)
    load.add_argument(
        "--measure-ram",
        action="store_true",
        help="Record peak RSS (MiB) during the simulation",
    )
    load.add_argument(
        "--async-asr",
        action="store_true",
        help="Use async ASR backlog queue (closer to live)",
    )
    _add_asr_args(load)

    stress = sub.add_parser(
        "stress-sim",
        help="Long synthetic meeting stress (no SaluteJazz): RAM peak, lag, overflow",
    )
    stress.add_argument("--meetings-root", type=Path, default=Path("meetings"))
    stress.add_argument("--meeting-id", default="stress-sim")
    stress.add_argument("--speakers", type=int, default=3)
    stress.add_argument(
        "--duration-minutes",
        type=float,
        default=5.0,
        help="Synthetic duration proxy (CI uses small values; night QA may use 30-120)",
    )
    stress.add_argument("--window-seconds", type=float, default=1.0)
    stress.add_argument("--chunk-seconds", type=float, default=0.5)
    stress.add_argument(
        "--max-queued-audio-seconds",
        type=float,
        default=60.0,
        help="Soft ASR backlog cap; oldest segments drop on overflow",
    )
    _add_asr_args(stress)

    longm = sub.add_parser(
        "long-meeting-sim",
        help="Accelerated 2–3h meeting emulator (RAM/lag/artifact growth; optional GigaAM)",
    )
    longm.add_argument("--meetings-root", type=Path, default=Path("meetings"))
    longm.add_argument("--meeting-id", default="long-meeting-sim")
    longm.add_argument("--speakers", type=int, default=3)
    longm.add_argument(
        "--meeting-minutes",
        type=float,
        default=150.0,
        help="Synthetic wall span (minutes); PCM is sparse via --audio-budget-minutes",
    )
    longm.add_argument(
        "--audio-budget-minutes",
        type=float,
        default=8.0,
        help="Actual PCM minutes generated (accelerated load)",
    )
    longm.add_argument(
        "--long-utterance-seconds",
        type=float,
        default=30.0,
        help="Continuous utterance length to exercise >25s GigaAM stitch",
    )
    longm.add_argument("--window-seconds", type=float, default=20.0)
    longm.add_argument("--chunk-seconds", type=float, default=0.5)
    longm.add_argument("--max-queued-audio-seconds", type=float, default=300.0)
    longm.add_argument(
        "--sync-asr",
        action="store_true",
        help="Disable async backlog (default is async like live)",
    )
    longm.add_argument(
        "--resume",
        action="store_true",
        help="Append into existing meeting folder (do not wipe)",
    )
    longm.add_argument(
        "--cpu-contention-threads",
        type=int,
        default=0,
        help="Busy CPU threads during run (simulate Chromium/LLM competition)",
    )
    _add_asr_args(longm)

    contend = sub.add_parser(
        "contention-sim",
        help="4-track ASR under CPU contention (+ optional RU+EN language router)",
    )
    contend.add_argument("--meetings-root", type=Path, default=Path("meetings"))
    contend.add_argument("--meeting-id", default="contention-sim")
    contend.add_argument("--speakers", type=int, default=4)
    contend.add_argument("--rounds", type=int, default=8)
    contend.add_argument("--window-seconds", type=float, default=1.0)
    contend.add_argument("--chunk-seconds", type=float, default=0.5)
    contend.add_argument("--max-queued-audio-seconds", type=float, default=120.0)
    contend.add_argument(
        "--cpu-contention-threads",
        type=int,
        default=8,
        help="Busy threads (default 8 ≈ Chromium + LLM competition)",
    )
    contend.add_argument(
        "--mixed-language",
        action="store_true",
        help="RU+EN speakers; use with --asr language_router or --language mixed",
    )
    contend.add_argument(
        "--sync-asr",
        action="store_true",
        help="Disable async backlog",
    )
    _add_asr_args(contend)

    resil = sub.add_parser(
        "resilience-load",
        help="30+ speakers, churn, silence→speech, noise, reconnect flap (no SaluteJazz)",
    )
    resil.add_argument("--meetings-root", type=Path, default=Path("meetings"))
    resil.add_argument("--meeting-id", default="resilience-load")
    resil.add_argument("--speakers", type=int, default=32)
    resil.add_argument("--window-seconds", type=float, default=1.0)
    resil.add_argument("--max-queued-audio-seconds", type=float, default=120.0)
    resil.add_argument(
        "--silence-minutes",
        type=float,
        default=0.5,
        help="Accelerated silence span marker (use 30 for true 30+ min idle)",
    )
    resil.add_argument(
        "--sync-asr",
        action="store_true",
        help="Disable async backlog",
    )
    _add_asr_args(resil)

    chaos = sub.add_parser(
        "chaos-soak",
        help="Seeded chaos injection on one accelerated meeting (mock only; invariants)",
    )
    chaos.add_argument("--meetings-root", type=Path, default=Path("meetings"))
    chaos.add_argument("--meeting-id", default=None)
    chaos.add_argument("--seed", type=int, default=1, help="RNG seed (fixed for reproducibility)")
    chaos.add_argument(
        "--hours",
        type=float,
        default=3.0,
        help="Simulated meeting wall hours (PCM sparse via --audio-budget-minutes)",
    )
    chaos.add_argument("--speakers", type=int, default=4)
    chaos.add_argument(
        "--audio-budget-minutes",
        type=float,
        default=None,
        help="Actual PCM minutes (default ≈0.5 × hours; small for --ci-short)",
    )
    chaos.add_argument("--window-seconds", type=float, default=0.5)
    chaos.add_argument("--max-queued-audio-seconds", type=float, default=2.0)
    chaos.add_argument(
        "--ci-short",
        action="store_true",
        help="Tiny budget for nightly CI (still injects all chaos kinds)",
    )
    chaos.add_argument(
        "--matrix",
        action="store_true",
        help="Run DEFAULT_SEEDS (10) or --seeds list and print aggregate",
    )
    chaos.add_argument(
        "--seeds",
        default=None,
        help="Comma-separated seeds for --matrix (default: 1,2,3,5,8,13,21,34,55,89)",
    )

    meetings = sub.add_parser("meetings", help="List / purge local meeting folders (retention)")
    meetings_sub = meetings.add_subparsers(dest="meetings_cmd", required=True)
    m_list = meetings_sub.add_parser("list", help="List meetings under meetings-root")
    m_list.add_argument("--meetings-root", type=Path, default=Path("meetings"))
    m_purge = meetings_sub.add_parser("purge", help="Delete meetings by id and/or age")
    m_purge.add_argument("--meetings-root", type=Path, default=Path("meetings"))
    m_purge.add_argument("--older-than-days", type=float, default=None)
    m_purge.add_argument("--meeting-id", action="append", default=[])
    m_purge.add_argument("--dry-run", action="store_true")
    m_purge.add_argument(
        "--yes",
        action="store_true",
        help="Required for destructive purge (unless --dry-run)",
    )

    st = sub.add_parser(
        "selftest",
        help=(
            "Самотест: offline scorer (без комнаты) или live dual-join "
            "(нужен JAZZ_SDK_KEY; значение ключа не печатается)"
        ),
    )
    st.add_argument(
        "--mode",
        choices=["offline", "live"],
        default="offline",
        help="offline = без комнаты (CI); live = createRoom speaker+scribe",
    )
    st.add_argument("--corpus", default="smoke_ru")
    st.add_argument("--fixtures-dir", type=Path, default=None)
    st.add_argument(
        "--mp3-dir",
        type=Path,
        default=None,
        help=(
            "Папка с аудио (.mp3/.wav/…) вместо корпуса; "
            "перекрывает JAZZ_SELFTEST_MP3_DIR; relative → JAZZ_SCRIBE_HOME"
        ),
    )
    st.add_argument("--out-dir", type=Path, default=None)
    st.add_argument(
        "--hyp-jsonl",
        type=Path,
        default=None,
        help="Готовый transcript.jsonl для чистого скоринга (без ASR)",
    )
    st.add_argument(
        "--perfect-hyp",
        action="store_true",
        help="Сверить корпус сам с собой (CI smoke scorer/thresholds)",
    )
    st.add_argument(
        "--baseline",
        type=Path,
        default=None,
        help="Предыдущий selftest-report.json для сравнения",
    )
    st.add_argument(
        "--tts",
        default=None,
        choices=["silence", "fixture", "espeak-ng", "espeak", "piper"],
        help="TTS: offline default silence; live default fixture (WAV в пакете)",
    )
    st.add_argument("--require-audio", action="store_true", default=False)
    st.add_argument("--app-home", type=Path, default=None)
    st.add_argument(
        "--timeout",
        type=float,
        default=None,
        help="Таймаут live dual-join, сек (или env JAZZ_SELFTEST_DUAL_JOIN_TIMEOUT_S)",
    )
    st.add_argument(
        "--room-url",
        default=None,
        help=(
            "Invite URL комнаты на этот запуск (только --mode live; "
            "токен ?psw=***; перекрывает .env; нигде не сохраняется)"
        ),
    )
    st.add_argument(
        "--no-ask-url",
        action="store_true",
        help="Не спрашивать URL конференции (только --mode live)",
    )
    _add_asr_args(st)

    ev = sub.add_parser(
        "evals",
        help="Autonomous ASR eval loop (offline corpora <= tier; see docs/design)",
    )
    ev_sub = ev.add_subparsers(dest="evals_cmd", required=True)
    ev_loop = ev_sub.add_parser(
        "loop",
        help="Run offline eval across corpora up to target_tier; write history/report",
    )
    ev_loop.add_argument(
        "--smoke",
        action="store_true",
        help="CI-fast: golden tier-0 only (perfect-hyp)",
    )
    ev_loop.add_argument(
        "--max-tier",
        type=int,
        default=None,
        help="Override evals/state.json target_tier",
    )
    ev_loop.add_argument("--fixtures-dir", type=Path, default=None)
    ev_loop.add_argument(
        "--evals-dir",
        type=Path,
        default=None,
        help="Eval artifacts root (default: repo evals/)",
    )
    ev_loop.add_argument("--out-dir", type=Path, default=None)
    ev_loop.add_argument(
        "--no-perfect-hyp",
        action="store_true",
        help="Use real ASR on fixture WAVs instead of perfect-hyp (needs --asr)",
    )
    _add_asr_args(ev_loop)
    ev_loop.add_argument(
        "--include-live",
        action="store_true",
        help="Attempt live smoke when JAZZ_SDK_KEY present (else skip)",
    )
    ev_loop.add_argument(
        "--jev",
        action="store_true",
        help=(
            "Opt-in TypeSafe Jev protocol judge on synthetic goldens "
            "(TYPESAFE_API_KEY; skipped if unset)"
        ),
    )
    ev_loop.add_argument(
        "--no-update-state",
        action="store_true",
        help="Do not rewrite evals/state.json last_run_id",
    )
    ev_loop.add_argument(
        "--analyze",
        action="store_true",
        help="After run: baseline/history diff, worst corpora, promote/rollback",
    )
    ev_loop.add_argument(
        "--baseline",
        type=Path,
        default=None,
        help="Optional selftest-report.json baseline for regression diff",
    )
    ev_status = ev_sub.add_parser(
        "status",
        help="Show evals/state.json (target_tier, streak, last_run)",
    )
    ev_status.add_argument("--evals-dir", type=Path, default=None)
    ev_dash = ev_sub.add_parser(
        "dashboard",
        help="Build static HTML/Markdown eval dashboard from history/reports",
    )
    ev_dash.add_argument(
        "--evals-dir",
        type=Path,
        default=None,
        help="Eval artifacts root (default: repo evals/)",
    )
    ev_dash.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Output directory (default: <evals-dir>/dashboard)",
    )
    ev_dash.add_argument(
        "--limit",
        type=int,
        default=50,
        help="Max history runs to include (default: 50)",
    )
    ev_dash.add_argument(
        "--baseline",
        type=Path,
        default=None,
        help="Optional baseline path (reserved; regressions use history window)",
    )
    ev_dash.add_argument(
        "--wer-tol",
        type=float,
        default=0.05,
        help="Mean WER regression tolerance vs previous same mode (default: 0.05)",
    )
    ev_dash.add_argument(
        "--measured-only",
        action="store_true",
        help="Include only metric_quality=measured runs (default: show synthetic with badges)",
    )
    ev_fetch = ev_sub.add_parser(
        "fetch-corpus",
        help=(
            "Download external eval corpus audio into app-home cache "
            "(e.g. sova / sova_rudevices); audio is not committed"
        ),
    )
    ev_fetch.add_argument(
        "name",
        help="Corpus alias: sova | sova_rudevices",
    )
    ev_fetch.add_argument(
        "--force",
        action="store_true",
        help="Re-download / re-materialize even when cache matches manifest",
    )
    ev_fetch.add_argument(
        "--write-repo-artifacts",
        action="store_true",
        help="Bootstrap/overwrite evals/corpora/*/manifest.json + fixtures JSON (dev)",
    )
    ev_fetch.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Selection seed when bootstrapping a new manifest (default: 20261205)",
    )
    ev_fetch.add_argument(
        "--n",
        type=int,
        default=None,
        help="Subset size when bootstrapping (default: 80)",
    )
    ev_fetch.add_argument("--app-home", type=Path, default=None)
    ev_hc = ev_sub.add_parser(
        "hillclimb",
        help="One-lever offline hillclimb; writes PR body draft (no auto-merge)",
    )
    ev_hc.add_argument(
        "--lever",
        default="glossary_hotwords",
        choices=["glossary_hotwords", "yo_to_ye"],
        help="Single lever to sweep",
    )
    ev_hc.add_argument("--max-tier", type=int, default=1)
    ev_hc.add_argument("--fixtures-dir", type=Path, default=None)
    ev_hc.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Write hillclimb.json + hillclimb-pr.md",
    )
    ev_hc.add_argument(
        "--min-improvement",
        type=float,
        default=0.01,
        help="Min noisy-WER drop to accept winner",
    )

    dj = sub.add_parser(
        "selftest-dual-join",
        help="Selftest #73: createRoom + speaker/scribe contexts (needs JAZZ_SDK_KEY)",
    )
    dj.add_argument("--app-home", type=Path, default=None)
    dj.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Write scrubbed dual-join.json (default meetings/selftest-dual-join-<ts>)",
    )
    dj.add_argument(
        "--timeout",
        type=float,
        default=None,
        help="Dual-join wall timeout seconds (env JAZZ_SELFTEST_DUAL_JOIN_TIMEOUT_S)",
    )

    gloss = sub.add_parser(
        "glossary",
        help="Local jargon/glossary tools (suggest candidates; no network)",
    )
    gloss_sub = gloss.add_subparsers(dest="glossary_cmd", required=True)
    g_suggest = gloss_sub.add_parser(
        "suggest",
        help="Suggest project glossary candidates from local transcripts/protocols",
    )
    g_suggest.add_argument(
        "paths",
        nargs="+",
        type=Path,
        help="Files or directories (txt/md/json/jsonl) to scan locally",
    )
    g_suggest.add_argument(
        "--asr-glossary-file",
        type=Path,
        default=None,
        help="Existing glossary/manifest to exclude known terms",
    )
    g_suggest.add_argument("--min-count", type=int, default=2)
    g_suggest.add_argument("--max-candidates", type=int, default=50)
    g_suggest.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Output format (default: text table)",
    )
    g_suggest.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Write suggestions to file (default: stdout)",
    )
    g_explain = gloss_sub.add_parser(
        "explain",
        help="Show which glossary/number rules fire on sample text",
    )
    g_explain.add_argument("text", nargs="+", help="Sample transcript text to explain")
    g_explain.add_argument(
        "--asr-glossary-file",
        type=Path,
        default=None,
        help="Glossary/manifest to apply",
    )
    g_explain.add_argument(
        "--glossary-file",
        type=Path,
        default=None,
        help="Alias for --asr-glossary-file",
    )
    g_explain.add_argument(
        "--asr-glossary-fuzzy",
        action="store_true",
        default=False,
        help="Include fuzzy pack stage",
    )
    g_explain.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
    )

    llm = sub.add_parser(
        "llm",
        help=(
            "Portable Ollama (install/serve/stop/status/pull) и подсказки по GigaChat; "
            "дефолт protocol по-прежнему none"
        ),
    )
    llm_sub = llm.add_subparsers(dest="llm_cmd", required=True)
    llm_install = llm_sub.add_parser(
        "ollama-install",
        help="Скачать Ollama по packaging/ollama.manifest.json (HTTPS+sha256, no admin)",
    )
    llm_install.add_argument("--app-home", type=Path, default=None)
    llm_install.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="Путь к ollama.manifest.json (default: packaging/)",
    )
    llm_serve = llm_sub.add_parser(
        "ollama-serve",
        help="Запустить Ollama на 127.0.0.1:11434 (models/ollama)",
    )
    llm_serve.add_argument("--app-home", type=Path, default=None)
    llm_serve.add_argument(
        "--wait-seconds",
        type=float,
        default=45.0,
        help="Сколько ждать GET /api/tags после старта",
    )
    llm_stop = llm_sub.add_parser(
        "ollama-stop",
        help="Остановить наш ollama-serve по PID (чужой на порту не трогаем)",
    )
    llm_stop.add_argument("--app-home", type=Path, default=None)
    llm_status = llm_sub.add_parser(
        "ollama-status",
        help="Статус serve / моделей (без секретов)",
    )
    llm_status.add_argument("--app-home", type=Path, default=None)
    llm_pull = llm_sub.add_parser(
        "pull",
        help="Скачать модель через POST /api/pull (нужен ollama-serve)",
    )
    llm_pull.add_argument(
        "--model",
        default="qwen2.5:1.5b-instruct-q4_K_M",
        help="Имя модели Ollama (default: qwen2.5:1.5b-instruct-q4_K_M)",
    )
    llm_pull.add_argument("--app-home", type=Path, default=None)
    llm_pull.add_argument(
        "--base-url",
        default=None,
        help="Override Ollama base URL (default: http://127.0.0.1:11434)",
    )

    live = sub.add_parser(
        "live",
        help=(
            "Вход в комнату: ingest + SaluteJazz bridge (.env; Ctrl+C -> protocol.md). "
            "Алиаса join нет — используйте live"
        ),
    )
    live.add_argument("--app-home", type=Path, default=None)
    live.add_argument(
        "--meeting-id",
        default=None,
        help=(
            "Папка встречи (default: YYYY-MM-DD_HH-MM-SS_<room>). "
            "Тот же id после обрыва — допишет transcript, не сотрёт"
        ),
    )
    live.add_argument("--host", default="127.0.0.1")
    live.add_argument("--port", type=int, default=8765)
    live.add_argument(
        "--window-seconds",
        type=float,
        default=20.0,
        help="Макс. длина реплики для VAD-сегментации, сек (default 20)",
    )
    live.add_argument(
        "--mock",
        action="store_true",
        help="Bridge --mock без секретов комнаты (CI / офлайн-дым)",
    )
    live.add_argument(
        "--room-url",
        default=None,
        help=(
            "Invite URL комнаты на этот запуск (содержит токен ?psw=***; "
            "перекрывает .env; нигде не сохраняется)"
        ),
    )
    live.add_argument(
        "--no-ask-url",
        action="store_true",
        help="Не спрашивать URL конференции интерактивно",
    )
    live.add_argument(
        "--headed",
        action="store_true",
        help="Показать окно Chromium (отладка; по умолчанию headless)",
    )
    from jazz_scribe.live import parse_cli_max_queued_audio_seconds

    live.add_argument(
        "--max-queued-audio-seconds",
        type=parse_cli_max_queued_audio_seconds,
        default=None,
        help=(
            "Лимит backlog PCM в очереди ASR, сек (default 300, must be > 0; "
            "переполнение — drop oldest → lost_audio_seconds). "
            "Env: JAZZ_MAX_QUEUED_AUDIO_SECONDS"
        ),
    )
    live.add_argument(
        "--chromium-low-memory",
        action="store_true",
        default=False,
        help=(
            "Opt-in: снизить RSS Chromium (renderer limit / disable extensions). "
            "Default off. Env: JAZZ_CHROMIUM_LOW_MEMORY=1"
        ),
    )
    live.add_argument(
        "--trust-system-ca",
        action="store_true",
        default=False,
        help=(
            "Доверять хранилищу сертификатов Windows при TLS (Chromium download и "
            "bridge). Нужно за корпоративным прокси/DLP с собственным корнем: "
            "иначе SELF_SIGNED_CERT_IN_CHAIN"
        ),
    )
    live.add_argument(
        "--protocol-provider",
        choices=["none", "openai_compatible", "ollama", "hybrid", "gigachat"],
        default="none",
        help="Сборщик протокола после Ctrl+C (default: none = extractive)",
    )
    _add_asr_args(live)
    # Product default for live is real ASR, not CI mock.
    # auto: RU → GigaAM if installed, else Whisper; non-RU → Whisper first.
    live.set_defaults(asr="auto")

    _apply_catalog_help(parser, lang)
    args = parser.parse_args(argv)
    return _dispatch_command(args, debug=debug)

def _cmd_self_check(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``self-check`` CLI command."""
    result = run_self_check(app_home=args.app_home)
    print(format_report(result))
    return EXIT_OK if result.ok else EXIT_ERROR


def _cmd_doctor(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``doctor`` CLI command."""
    from jazz_scribe.doctor import format_doctor_json, format_doctor_text, run_doctor

    report = run_doctor(
        app_home=args.app_home,
        network=not bool(args.no_network),
        min_free_mb=float(args.min_free_mb),
    )
    if args.json:
        print(format_doctor_json(report), end="")
    else:
        print(format_doctor_text(report))
    return EXIT_OK if report.ok else EXIT_ERROR


def _cmd_preflight(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``preflight`` CLI command."""
    from jazz_scribe.dotenv_util import load_dotenv
    from jazz_scribe.preflight import (
        format_preflight_json,
        format_preflight_text,
        run_preflight,
    )
    from jazz_scribe.self_check import resolve_app_home

    # Same as live: app-home/.env feeds env_* checks (values are never printed).
    load_dotenv(resolve_app_home(args.app_home) / ".env")
    asr_cfg = _asr_config_from_args(args)
    report = run_preflight(
        app_home=args.app_home,
        url=getattr(args, "url", None),
        asr=asr_cfg,
        network=not bool(args.no_network),
        probe_asr=not bool(args.no_asr_probe),
        hours_target=float(args.hours),
    )
    if args.json:
        print(format_preflight_json(report), end="")
    else:
        print(format_preflight_text(report))
    return EXIT_OK if report.ok else EXIT_ERROR


def _cmd_completion(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``completion`` CLI command."""
    script = _shell_completion_script(args.shell)
    print(script, end="" if script.endswith("\n") else "\n")
    return EXIT_OK


def _cmd_fetch_models(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``fetch-models`` CLI command."""
    home = resolve_app_home(args.app_home)
    from jazz_scribe.asr_deps import ensure_faster_whisper, looks_like_portable_home

    # Manifest/metadata fetch works without wheels; portable must have (or
    # auto-install) ASR deps so the next live run is not a surprise ImportError.
    portable = looks_like_portable_home(home)
    try:
        ver = ensure_faster_whisper(auto_install=portable)
        print(f"ASR Python deps OK (faster-whisper {ver})", flush=True)
    except Exception as exc:  # noqa: BLE001
        if portable:
            emit_cli_error(asr_deps_error(exc), debug=debug, exc=exc)
            return EXIT_USAGE
        print(f"Предупреждение ASR: {exc}", flush=True)
    models_dir = args.models_dir or (home / "models")
    manifest = args.manifest or default_manifest_path(home)
    paths = fetch_models(
        profile=args.profile,
        models_dir=models_dir,
        manifest_path=manifest,
    )
    try:
        hint = profile_size_hint(load_manifest(manifest), args.profile)
    except (OSError, ValueError, TypeError):
        hint = ""
    if paths:
        for path in paths:
            print(f"Fetched {path}")
    else:
        extra = f" ({hint})" if hint else ""
        print(
            f"Profile {args.profile!r}{extra}: no remote weights in manifest "
            f"(copied metadata to {models_dir}). Place offline packs under models/ "
            "or let faster-whisper download on first use into "
            f"{models_dir / 'faster-whisper'}. "
            "Whisper fallback: balanced~medium, quality~large-v3-turbo; "
            "RU auto prefers GigaAM v2_rnnt (~449 MiB download) when installed. "
            "use --asr-low-memory on smaller machines."
        )
    return 0


def _cmd_simulate_replay(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``simulate/replay`` CLI command."""
    asr = build_asr_engine(_asr_config_from_args(args))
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


def _cmd_load_sim(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``load-sim`` CLI command."""
    asr = build_asr_engine(_asr_config_from_args(args))
    metrics = run_load_simulation(
        meetings_root=args.meetings_root,
        meeting_id=args.meeting_id,
        asr=asr,
        speakers=args.speakers,
        rounds=args.rounds,
        window_seconds=args.window_seconds,
        chunk_seconds=args.chunk_seconds,
        asr_profile=args.asr_profile,
        async_asr=bool(getattr(args, "async_asr", False)),
        measure_ram=bool(getattr(args, "measure_ram", False)),
    )
    print(metrics)
    return 0


def _cmd_stress_sim(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``stress-sim`` CLI command."""
    asr = build_asr_engine(_asr_config_from_args(args))
    metrics = run_stress_simulation(
        meetings_root=args.meetings_root,
        meeting_id=args.meeting_id,
        asr=asr,
        speakers=args.speakers,
        duration_minutes=args.duration_minutes,
        window_seconds=args.window_seconds,
        chunk_seconds=args.chunk_seconds,
        asr_profile=args.asr_profile,
        max_queued_audio_seconds=args.max_queued_audio_seconds,
    )
    print(metrics)
    return 0


def _cmd_long_meeting_sim(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``long-meeting-sim`` CLI command."""
    asr = build_asr_engine(_asr_config_from_args(args))
    metrics = run_long_meeting_emulation(
        meetings_root=args.meetings_root,
        meeting_id=args.meeting_id,
        asr=asr,
        speakers=args.speakers,
        meeting_minutes=args.meeting_minutes,
        audio_budget_minutes=args.audio_budget_minutes,
        long_utterance_seconds=args.long_utterance_seconds,
        window_seconds=args.window_seconds,
        chunk_seconds=args.chunk_seconds,
        asr_profile=args.asr_profile,
        max_queued_audio_seconds=args.max_queued_audio_seconds,
        async_asr=not bool(getattr(args, "sync_asr", False)),
        resume=bool(getattr(args, "resume", False)),
        cpu_contention_threads=int(getattr(args, "cpu_contention_threads", 0) or 0),
    )
    print(metrics)
    return 0


def _cmd_contention_sim(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``contention-sim`` CLI command."""
    from jazz_scribe.asr.factory import build_language_router

    cfg = _asr_config_from_args(args)
    mixed = bool(getattr(args, "mixed_language", False))
    if mixed or cfg.engine in {"language_router", "mixed"}:
        # --asr mock + --mixed-language → mock sides (CI). Real engines otherwise.
        prefer_mock = cfg.engine == "mock"
        asr = build_language_router(cfg, prefer_mock=prefer_mock)
    else:
        asr = build_asr_engine(cfg)
    metrics = run_contention_emulation(
        meetings_root=args.meetings_root,
        meeting_id=args.meeting_id,
        asr=asr,
        speakers=args.speakers,
        rounds=args.rounds,
        window_seconds=args.window_seconds,
        chunk_seconds=args.chunk_seconds,
        asr_profile=args.asr_profile,
        max_queued_audio_seconds=args.max_queued_audio_seconds,
        async_asr=not bool(getattr(args, "sync_asr", False)),
        cpu_contention_threads=int(getattr(args, "cpu_contention_threads", 8) or 0),
        mixed_language=bool(getattr(args, "mixed_language", False)),
    )
    print(metrics)
    return 0


def _cmd_resilience_load(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``resilience-load`` CLI command."""
    asr = build_asr_engine(_asr_config_from_args(args))
    metrics = run_resilience_load(
        meetings_root=args.meetings_root,
        meeting_id=args.meeting_id,
        asr=asr,
        speakers=args.speakers,
        window_seconds=args.window_seconds,
        asr_profile=args.asr_profile,
        async_asr=not bool(getattr(args, "sync_asr", False)),
        max_queued_audio_seconds=args.max_queued_audio_seconds,
        silence_minutes=float(getattr(args, "silence_minutes", 0.5) or 0.5),
    )
    print(metrics)
    return 0


def _cmd_chaos_soak(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``chaos-soak`` CLI command (mock-only)."""
    from jazz_scribe.chaos_soak import DEFAULT_SEEDS, run_chaos_soak, run_seed_matrix

    kwargs = {
        "meetings_root": args.meetings_root,
        "speakers": int(args.speakers),
        "hours": float(args.hours),
        "audio_budget_minutes": getattr(args, "audio_budget_minutes", None),
        "window_seconds": float(args.window_seconds),
        "max_queued_audio_seconds": float(args.max_queued_audio_seconds),
        "ci_short": bool(getattr(args, "ci_short", False)),
    }
    if bool(getattr(args, "matrix", False)):
        raw = getattr(args, "seeds", None)
        if raw:
            seeds = tuple(int(x.strip()) for x in str(raw).split(",") if x.strip())
        else:
            seeds = DEFAULT_SEEDS
        summary = run_seed_matrix(seeds=seeds, **kwargs)
        print(summary)
        return 0 if summary.get("ok") else 1
    report = run_chaos_soak(
        meeting_id=getattr(args, "meeting_id", None),
        seed=int(args.seed),
        **kwargs,
    )
    # Keep console readable: drop full chaos_log.
    printable = {k: v for k, v in report.items() if k != "chaos_log"}
    print(printable)
    return 0 if report.get("ok") else 1


def _cmd_meetings(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``meetings`` CLI command."""
    if args.meetings_cmd == "list":
        from jazz_scribe.session_id import read_latest_pointer

        latest = read_latest_pointer(args.meetings_root)
        if latest:
            print(f"LATEST\t{latest}")
        for info in list_meetings(args.meetings_root):
            mark = "\t[latest]" if latest and info.meeting_id == latest else ""
            print(
                f"{info.meeting_id}\tage_days={info.age_days:.1f}\t"
                f"size_bytes={info.size_bytes}\t{info.path}{mark}"
            )
        return 0
    if not args.dry_run and not args.yes:
        emit_cli_error(purge_needs_yes())
        return EXIT_USAGE
    if args.older_than_days is None and not args.meeting_id:
        emit_cli_error(purge_needs_filter())
        return EXIT_USAGE
    from jazz_scribe.session_id import read_latest_pointer, write_latest_pointer

    latest_before = read_latest_pointer(args.meetings_root)
    removed = purge_meetings(
        args.meetings_root,
        older_than_days=args.older_than_days,
        meeting_ids=args.meeting_id or None,
        dry_run=args.dry_run,
    )
    if not args.dry_run and latest_before and latest_before in removed:
        remaining = list_meetings(args.meetings_root)
        if remaining:
            # Point LATEST at the newest remaining folder by mtime (list is name-sorted).
            newest = max(remaining, key=lambda m: m.path.stat().st_mtime)
            write_latest_pointer(args.meetings_root, newest.meeting_id)
        else:
            ptr = args.meetings_root / "LATEST"
            if ptr.is_file():
                ptr.unlink(missing_ok=True)
    prefix = "Would remove" if args.dry_run else "Removed"
    print(f"{prefix}: {', '.join(removed) if removed else '(none)'}")
    return 0


def _cmd_serve_ingest(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``serve-ingest`` CLI command."""
    asr = build_asr_engine(_asr_config_from_args(args))
    store = MeetingStore(args.meetings_root, args.meeting_id)
    store.write_meta(
        {
            "source": "ingest",
            "app_version": __version__,
            "asr": args.asr,
            "asr_profile": args.asr_profile,
        }
    )
    from jazz_scribe.scribe_commands import ChatCommandsConfig

    pipeline = MeetingPipeline(
        store,
        asr,
        window_seconds=args.window_seconds,
        asr_profile=args.asr_profile,
        segment_mode="vad",
        async_asr=True,
        chat_commands=ChatCommandsConfig.resolve(),
        polish=_polish_from_asr_config(
            _asr_config_from_args(args),
            fuzzy=bool(getattr(args, "asr_glossary_fuzzy", False)),
            args=args,
        ),
    )
    try:
        server, _thread = serve_ingest(pipeline.handle_line, host=args.host, port=args.port)
    except OSError as exc:
        from jazz_scribe.errors_ru import is_addr_in_use, port_in_use

        if not is_addr_in_use(exc):
            raise
        pipeline.finish()
        emit_cli_error(port_in_use(args.port, exc), debug=debug, exc=exc)
        return EXIT_USAGE
    print(
        f"Ingest listening on {args.host}:{args.port} -> {store.path} (asr={args.asr})",
        flush=True,
    )
    # Match live.py: SIGINT/SIGTERM → finish + protocol (systemd/docker stop).
    stop_flag = threading.Event()
    prev_handlers = _install_stop_signals(stop_flag)
    try:
        while not stop_flag.is_set():
            try:
                time.sleep(0.4)
            except KeyboardInterrupt:
                print("\nCtrl+C — корректное завершение ingest...", flush=True)
                stop_flag.set()
    finally:
        _restore_stop_signals(*prev_handlers)
        pipeline.finish()
        server.shutdown()
        try:
            _write_protocol(
                store,
                provider="none",
                allow_cloud=False,
                base_url="http://127.0.0.1:11434/v1",
                model="local-model",
                prompts_dir=None,
            )
            print(f"Wrote protocol to {store.protocol_md_path}", flush=True)
        except Exception as exc:  # noqa: BLE001 — best-effort after live ingest
            emit_cli_error(protocol_write_skipped(exc), debug=debug, exc=exc)
        print("Ingest остановлен", flush=True)
    return 0


def _cmd_selftest(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``selftest`` CLI command."""
    from jazz_scribe.dotenv_util import load_dotenv
    from jazz_scribe.self_check import resolve_app_home
    from jazz_scribe.selftest.mp3_dir import resolve_mp3_dir_setting
    from jazz_scribe.selftest.offline import run_offline_eval

    app_home = getattr(args, "app_home", None)
    # Honor .env JAZZ_SELFTEST_MP3_DIR before resolve (live also reloads .env).
    load_dotenv(resolve_app_home(app_home) / ".env")
    mp3_dir = resolve_mp3_dir_setting(
        getattr(args, "mp3_dir", None),
        app_home=app_home,
    )

    if args.mode == "live":
        from jazz_scribe.selftest.live import run_live_selftest

        out_dir = args.out_dir or Path("meetings") / f"selftest-live-{int(time.time())}"
        live_tts = args.tts or "fixture"
        # Product default matches `live`: auto (RU → GigaAM if installed, else Whisper).
        # Do not remap auto→faster_whisper — that hid GigaAM in 0.1.20 reports.
        live_asr = getattr(args, "asr", "auto") or "auto"
        if live_asr == "mock":
            live_asr = "auto"
        print(
            f"Selftest live ASR request={live_asr} profile={args.asr_profile}"
            + (f" mp3_dir={mp3_dir}" if mp3_dir else ""),
            flush=True,
        )
        report, code = run_live_selftest(
            corpus_id=args.corpus,
            fixtures_dir=args.fixtures_dir,
            asr_profile=args.asr_profile,
            out_dir=out_dir,
            app_home=app_home,
            score_text=True,
            tts_provider_name=live_tts,
            asr_engine_name=live_asr,
            timeout_s=getattr(args, "timeout", None),
            room_url=getattr(args, "room_url", None),
            no_ask_url=bool(getattr(args, "no_ask_url", False)),
            mp3_dir=mp3_dir,
        )
        print(f"Selftest report: {out_dir / 'selftest-report.json'}", flush=True)
        stages = (report.metrics or {}).get("stage_timings_ms") or {}
        print(
            f"pass={report.pass_} wer={report.metrics.get('wer')} "
            f"rms={report.metrics.get('remote_max_rms')} "
            f"wall_ms={stages.get('total_wall_ms')} failed={report.failed_checks}",
            flush=True,
        )
        return code
    out_dir = args.out_dir or Path("meetings") / f"selftest-offline-{int(time.time())}"
    # Default: pure text score of corpus vs itself (CI-safe, no models).
    # wav→ASR only when --asr is not the placeholder and not --perfect-hyp/--hyp-jsonl.
    # mp3-dir always needs real ASR (not perfect-hyp corpus path).
    use_asr = (
        mp3_dir is not None
        or (
            not args.perfect_hyp
            and args.hyp_jsonl is None
            and getattr(args, "asr", "mock") != "mock"
        )
    )
    if mp3_dir is not None and getattr(args, "asr", "mock") == "mock":
        # Prefer tiny whisper path when operator forgot --asr; still fail clearly
        # inside run_offline_mp3_dir if engine cannot build — keep mock → no engine
        # so the RU infra message explains the need for --asr.
        use_asr = False
    asr_cfg = _asr_config_from_args(args)
    asr_engine = build_asr_engine(asr_cfg) if use_asr else None
    report, code = run_offline_eval(
        corpus_id=args.corpus,
        fixtures_dir=args.fixtures_dir,
        asr=asr_engine,
        asr_profile=args.asr_profile,
        asr_engine_name=(
            args.asr if asr_engine else ("fixture" if args.hyp_jsonl else "perfect")
        ),
        tts_provider_name=args.tts or "silence",
        out_dir=out_dir,
        hyp_jsonl=args.hyp_jsonl,
        use_perfect_hyp=bool(args.perfect_hyp)
        or (asr_engine is None and args.hyp_jsonl is None and mp3_dir is None),
        baseline_path=args.baseline,
        require_audio=bool(args.require_audio),
        polish=_polish_from_asr_config(
            asr_cfg,
            fuzzy=bool(getattr(args, "asr_glossary_fuzzy", False)),
            args=args,
        ),
        mp3_dir=mp3_dir,
        app_home=app_home,
    )
    print(f"Selftest report: {out_dir / 'selftest-report.json'}", flush=True)
    print(
        f"pass={report.pass_} wer={report.metrics.get('wer')} "
        f"cer={report.metrics.get('cer')} failed={report.failed_checks}",
        flush=True,
    )
    return code


def _evals_status(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``evals status``."""
    from jazz_scribe.selftest.evals_loop import EvalsState, default_evals_dir

    ed = args.evals_dir or default_evals_dir()
    st = EvalsState.load(ed / "state.json")
    print(
        f"evals status dir={ed} target_tier={st.target_tier} "
        f"streak={st.streak_pass}/{st.promote_after_n} "
        f"profile={st.asr_profile} last_run={st.last_run_id}",
        flush=True,
    )
    return 0


def _evals_dashboard(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``evals dashboard`` — static HTML/MD viewer for history."""
    from jazz_scribe.selftest.evals_dashboard import generate_dashboard

    try:
        model, html_path, md_path = generate_dashboard(
            evals_dir=args.evals_dir,
            out_dir=args.out_dir,
            limit=int(args.limit),
            wer_tol=float(args.wer_tol),
            measured_only=bool(args.measured_only),
            include_synthetic=not bool(args.measured_only),
        )
    except ValueError as exc:
        print(f"evals dashboard error: {exc}", file=sys.stderr)
        return EXIT_USAGE if "escapes" in str(exc) else 2
    except OSError as exc:
        print(f"evals dashboard IO error: {exc}", file=sys.stderr)
        return 2
    n = len(model.get("runs") or [])
    honesty = model.get("honesty") or {}
    print(
        f"evals dashboard runs={n} "
        f"measured={honesty.get('measured_run_count')} "
        f"synthetic={honesty.get('synthetic_run_count')} "
        f"skipped_lines={model.get('skipped_lines')} "
        f"html={html_path} md={md_path}",
        flush=True,
    )
    return 0


def _evals_fetch_corpus(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``evals fetch-corpus``."""
    from jazz_scribe.selftest.external_corpora import (
        fetch_sova_corpus,
        resolve_sova_alias,
    )

    try:
        spec = resolve_sova_alias(args.name)
    except KeyError as exc:
        emit_cli_error(
            cli_usage(str(exc), hint="Укажите sova или sova_rudevices."),
            debug=debug,
            exc=exc,
        )
        return EXIT_USAGE
    if spec.corpus_id != "sova_rudevices":
        emit_cli_error(evals_unsupported_corpus(spec.corpus_id))
        return EXIT_USAGE
    try:
        result = fetch_sova_corpus(
            app_home=args.app_home,
            seed=args.seed,
            n=args.n,
            force=bool(args.force),
            write_repo_artifacts=bool(args.write_repo_artifacts),
        )
    except Exception as exc:  # noqa: BLE001 — surface network/deps clearly
        emit_cli_error(evals_fetch_failed(exc), debug=debug, exc=exc)
        return EXIT_USAGE
    print(
        f"evals fetch-corpus {result.corpus_id} status={result.status} "
        f"n_audio={result.n_audio} cache={result.cache_dir}",
        flush=True,
    )
    if result.note:
        print(f"  note: {result.note}", flush=True)
    if result.manifest_path:
        print(f"  manifest: {result.manifest_path}", flush=True)
    if result.fixture_path:
        print(f"  fixture: {result.fixture_path}", flush=True)
    return 0

def _evals_hillclimb(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``evals hillclimb``."""
    from jazz_scribe.selftest.evals_hillclimb import run_hillclimb

    out = args.out_dir or Path("evals") / "runs" / "hillclimb-last"
    hc = run_hillclimb(
        lever_name=args.lever,
        max_tier=int(args.max_tier),
        fixtures_dir=args.fixtures_dir,
        min_improvement=float(args.min_improvement),
        out_dir=out,
    )
    print(
        f"hillclimb lever={hc.lever} winner={hc.winner_value} "
        f"significant={hc.significant} improvement={hc.improvement} "
        f"out={out}",
        flush=True,
    )
    if hc.touches_customer_default:
        print(
            "note: winner would touch customer defaults — PR must flag explicitly",
            flush=True,
        )
    return 0 if hc.golden_ok else 1

def _evals_loop(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``evals loop``."""
    from jazz_scribe.selftest.evals_loop import run_evals_loop

    use_perfect = not bool(getattr(args, "no_perfect_hyp", False))
    if bool(args.smoke):
        use_perfect = True
    asr_engine = None
    asr_name = None
    if not use_perfect:
        from jazz_scribe.asr_deps import ensure_faster_whisper

        asr_name = getattr(args, "asr", "faster_whisper") or "faster_whisper"
        if asr_name in {"mock", "auto", "perfect"}:
            asr_name = "faster_whisper"
        if asr_name == "faster_whisper":
            ensure_faster_whisper()
        asr_cfg = _asr_config_from_args(args)
        asr_engine = build_asr_engine(asr_cfg)
    else:
        asr_cfg = _asr_config_from_args(args)
    result, code, analysis = run_evals_loop(
        evals_dir=args.evals_dir,
        fixtures_dir=args.fixtures_dir,
        max_tier=args.max_tier,
        smoke=bool(args.smoke),
        perfect_hyp=use_perfect,
        asr=asr_engine,
        asr_engine_name=asr_name,
        asr_profile=args.asr_profile,
        include_live=bool(args.include_live),
        include_jev=bool(args.jev),
        out_dir=args.out_dir,
        update_state=not bool(args.no_update_state),
        analyze=bool(args.analyze),
        baseline_path=args.baseline,
        polish=_polish_from_asr_config(
            asr_cfg,
            fuzzy=bool(getattr(args, "asr_glossary_fuzzy", False)),
            args=args,
        ),
    )
    print(
        f"evals loop run_id={result.run_id} pass={result.pass_} "
        f"tier={result.target_tier} corpora={len(result.corpora)} "
        f"report={result.report_path}",
        flush=True,
    )
    for c in result.corpora:
        print(
            f"  {c.corpus_id} tier={c.tier} wer={c.wer} cer={c.cer} pass={c.pass_}",
            flush=True,
        )
    if result.jev is not None:
        jev = result.jev
        if jev.get("skipped"):
            print(f"  jev skipped: {jev.get('skip_reason')}", flush=True)
        else:
            print(
                f"  jev pass={jev.get('pass')} model={jev.get('model')} "
                f"cases={len(jev.get('cases') or [])}",
                flush=True,
            )
    if analysis:
        print(
            f"analysis ok={analysis.get('ok')} "
            f"event={analysis.get('promote_event')} "
            f"regressions={analysis.get('regressions')}",
            flush=True,
        )
    return code

def _cmd_evals(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``evals`` CLI command."""
    sub_name = getattr(args, "evals_cmd", None)
    sub = _EVALS_HANDLERS.get(sub_name) if isinstance(sub_name, str) else None
    if sub is None:
        emit_cli_error(evals_unknown_command(args.evals_cmd))
        return EXIT_USAGE
    return sub(args, debug=debug)

_EVALS_HANDLERS: dict[str, Callable[..., int]] = {
    "status": _evals_status,
    "fetch-corpus": _evals_fetch_corpus,
    "hillclimb": _evals_hillclimb,
    "loop": _evals_loop,
    "dashboard": _evals_dashboard,
}

def _cmd_glossary(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``glossary`` CLI command."""
    if args.glossary_cmd == "suggest":
        from jazz_scribe.asr.glossary_suggest import (
            format_suggestions_json,
            format_suggestions_text,
            suggest_glossary_candidates,
        )

        cands = suggest_glossary_candidates(
            list(args.paths),
            glossary_path=args.asr_glossary_file,
            min_count=int(args.min_count),
            max_candidates=int(args.max_candidates),
        )
        body = (
            format_suggestions_json(cands)
            if args.format == "json"
            else format_suggestions_text(cands)
        )
        if args.out is not None:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(body, encoding="utf-8")
            print(f"Wrote {len(cands)} suggestions to {args.out}", flush=True)
        else:
            print(body, end="" if body.endswith("\n") else "\n")
        return EXIT_OK
    if args.glossary_cmd == "explain":
        from jazz_scribe.asr.glossary_explain import (
            explain_polish,
            format_explain_json,
            format_explain_text,
        )
        from jazz_scribe.asr.glossary_resolve import resolve_cli_glossary_path

        sample = " ".join(args.text)
        gloss = resolve_cli_glossary_path(
            glossary_file=getattr(args, "glossary_file", None),
            asr_glossary_file=getattr(args, "asr_glossary_file", None),
        )
        try:
            final, hits = explain_polish(
                sample,
                glossary_path=gloss,
                fuzzy=bool(getattr(args, "asr_glossary_fuzzy", False)),
            )
        except Exception as exc:  # noqa: BLE001 — user-facing explain path
            emit_cli_error(
                cli_usage(str(exc), hint="Проверьте --glossary-file и формат TOML/JSON.")
            )
            return EXIT_USAGE
        body = (
            format_explain_json(sample, final, hits)
            if args.format == "json"
            else format_explain_text(sample, final, hits)
        )
        print(body, end="" if body.endswith("\n") else "\n")
        return EXIT_OK
    return EXIT_USAGE


def _cmd_llm(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``llm`` portable Ollama / pull commands."""
    from jazz_scribe.llm.ollama_runtime import (
        format_status_text,
        install_ollama,
        pull_model,
        serve_ollama,
        status_ollama,
        stop_ollama,
    )

    cmd = getattr(args, "llm_cmd", None)
    app_home = getattr(args, "app_home", None)
    try:
        if cmd == "ollama-install":
            paths = install_ollama(
                app_home=app_home,
                manifest_path=getattr(args, "manifest", None),
            )
            print(
                f"Ollama установлен в {paths.runtime_dir}\n"
                f"bin={paths.bin_path}\n"
                f"models_dir={paths.models_dir}\n"
                f"state={paths.install_state.read_text(encoding='utf-8').strip()}",
                flush=True,
            )
            return EXIT_OK
        if cmd == "ollama-serve":
            st = serve_ollama(
                app_home=app_home,
                wait_s=float(getattr(args, "wait_seconds", 45.0)),
            )
            print(format_status_text(st), flush=True)
            return EXIT_OK if st.running else EXIT_ERROR
        if cmd == "ollama-stop":
            st = stop_ollama(app_home=app_home)
            print(format_status_text(st), flush=True)
            return EXIT_OK
        if cmd == "ollama-status":
            st = status_ollama(app_home=app_home)
            print(format_status_text(st), flush=True)
            return EXIT_OK if st.running else EXIT_ERROR
        if cmd == "pull":
            model = str(getattr(args, "model", "") or "qwen2.5:1.5b-instruct-q4_K_M")

            def _progress(line: str) -> None:
                print(line, flush=True)

            receipt = pull_model(
                model,
                app_home=app_home,
                base_url=getattr(args, "base_url", None),
                on_progress=_progress,
            )
            print(
                f"pull ok model={receipt.get('model')} digest={receipt.get('digest')}",
                flush=True,
            )
            return EXIT_OK
    except ValueError as exc:
        emit_cli_error(cli_usage(str(exc)), debug=debug, exc=exc)
        return EXIT_USAGE
    except FileNotFoundError as exc:
        emit_cli_error(cli_usage(str(exc)), debug=debug, exc=exc)
        return EXIT_USAGE
    except Exception as exc:  # noqa: BLE001 — CLI boundary
        emit_cli_error(cli_unexpected(exc), debug=debug, exc=exc)
        return EXIT_ERROR
    emit_cli_error(cli_usage(f"неизвестная llm-команда: {cmd}"))
    return EXIT_USAGE


def _cmd_selftest_dual_join(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``selftest-dual-join`` CLI command."""
    import json

    from jazz_scribe.selftest.dual_join import run_dual_join

    out_dir = args.out_dir or Path("meetings") / f"selftest-dual-join-{int(time.time())}"
    out_dir.mkdir(parents=True, exist_ok=True)
    result = run_dual_join(
        app_home=args.app_home,
        timeout_s=getattr(args, "timeout", None),
        artifacts_dir=out_dir,
    )
    (out_dir / "dual-join.json").write_text(
        json.dumps(result.raw, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"dual-join ok={result.ok} room_created={result.room_created} "
        f"participants={result.roster_names} report={out_dir / 'dual-join.json'}",
        flush=True,
    )
    return result.exit_code


def _cmd_live(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``live`` CLI command."""
    from jazz_scribe.live import run_live

    def _proto(store: MeetingStore, *, provider: str) -> None:
        _write_protocol(
            store,
            provider=provider,
            allow_cloud=False,
            base_url="http://127.0.0.1:11434/v1",
            model="local-model",
            prompts_dir=None,
        )

    asr_cfg = _asr_config_from_args(args)
    return run_live(
        asr_config=asr_cfg,
        meeting_id=args.meeting_id,
        host=args.host,
        port=args.port,
        window_seconds=args.window_seconds,
        app_home=args.app_home,
        mock=bool(args.mock),
        headed=bool(args.headed),
        protocol_provider=args.protocol_provider,
        trust_system_ca=bool(getattr(args, "trust_system_ca", False)),
        room_url=getattr(args, "room_url", None),
        no_ask_url=bool(getattr(args, "no_ask_url", False)),
        max_queued_audio_seconds=getattr(args, "max_queued_audio_seconds", None),
        chromium_low_memory=bool(getattr(args, "chromium_low_memory", False)),
        write_protocol_fn=_proto,
        polish=_polish_from_asr_config(
            asr_cfg,
            fuzzy=bool(getattr(args, "asr_glossary_fuzzy", False)),
            args=args,
        ),
    )


def _cmd_protocol(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Handle ``protocol`` CLI command."""
    from jazz_scribe.win_path import ArtifactPathError

    try:
        store = _meeting_store_from_protocol_args(args)
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_USAGE
    except ArtifactPathError as exc:
        emit_cli_error(exc.ru)
        return EXIT_USAGE
    try:
        _write_protocol(
            store,
            provider=args.provider,
            allow_cloud=args.allow_cloud,
            base_url=args.base_url,
            model=args.model,
            prompts_dir=args.prompts_dir,
        )
    except ValueError as exc:
        # allow_cloud refusals vs a missing cloud key (allow_cloud already on).
        message = str(exc)
        if "requires env" in message:
            hint = (
                "Ключ облачного LLM не задан. Проверьте переменную окружения "
                "и --base-url. Локальный протокол: --provider none."
            )
        elif "allow_cloud" in message:
            hint = (
                "Облако выключено по умолчанию. "
                "Для явного облачного LLM добавьте --allow-cloud. "
                "Локальный протокол: --provider none."
            )
        else:
            hint = "Проверьте --provider и --base-url. Локальный протокол: --provider none."
        emit_cli_error(cli_usage(message, hint=hint), debug=debug)
        return EXIT_USAGE
    print(f"Wrote protocol to {store.protocol_md_path}")
    return EXIT_OK


def _dispatch_command(args: argparse.Namespace, *, debug: bool = False) -> int:
    """Route parsed CLI args to command handlers."""
    handler = _COMMAND_HANDLERS.get(args.cmd)
    if handler is None:
        suggestions = suggest_commands(str(args.cmd), choices=TOP_LEVEL_COMMANDS)
        emit_cli_error(
            cli_unknown_command(str(args.cmd), suggestions=suggestions),
            debug=debug,
        )
        return EXIT_USAGE
    return handler(args, debug=debug)

_COMMAND_HANDLERS: dict[str, Callable[..., int]] = {
    "self-check": _cmd_self_check,
    "doctor": _cmd_doctor,
    "preflight": _cmd_preflight,
    "completion": _cmd_completion,
    "fetch-models": _cmd_fetch_models,
    "simulate": _cmd_simulate_replay,
    "replay": _cmd_simulate_replay,
    "load-sim": _cmd_load_sim,
    "stress-sim": _cmd_stress_sim,
    "long-meeting-sim": _cmd_long_meeting_sim,
    "contention-sim": _cmd_contention_sim,
    "resilience-load": _cmd_resilience_load,
    "chaos-soak": _cmd_chaos_soak,
    "meetings": _cmd_meetings,
    "serve-ingest": _cmd_serve_ingest,
    "selftest": _cmd_selftest,
    "evals": _cmd_evals,
    "glossary": _cmd_glossary,
    "llm": _cmd_llm,
    "selftest-dual-join": _cmd_selftest_dual_join,
    "live": _cmd_live,
    "protocol": _cmd_protocol,
}

def _meeting_store_from_protocol_args(args: argparse.Namespace) -> MeetingStore:
    """Resolve ``protocol`` target from path and/or ``--meeting-id``."""
    from jazz_scribe.win_path import ensure_artifact_path

    meeting_path = getattr(args, "meeting", None)
    if meeting_path is not None:
        path = ensure_artifact_path(Path(meeting_path).expanduser().resolve())
        if path.is_dir():
            return MeetingStore(path.parent, path.name)
        # Allow bare id as positional when folder exists under meetings-root.
        candidate = Path(args.meetings_root).expanduser() / Path(meeting_path).name
        if candidate.is_dir():
            return MeetingStore(candidate.parent, candidate.name)
        raise FileNotFoundError(
            f"protocol: папка встречи не найдена: {meeting_path}\n"
            "→ укажите существующий путь meetings/<id>/ "
            "или --meeting-id ID --meetings-root …\n"
            "→ список: jazz-scribe meetings list"
        )
    mid = getattr(args, "meeting_id", None)
    if not mid:
        raise FileNotFoundError(
            "protocol: нужен путь к папке встречи или --meeting-id\n"
            "→ пример: jazz-scribe protocol meetings/sim-demo\n"
            "→ или: jazz-scribe protocol --meeting-id sim-demo\n"
            "→ пустой transcript → почти пустой protocol; сначала проверьте звук"
        )
    return MeetingStore(args.meetings_root, str(mid))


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
    # Manual notes are local-only: attach after LLM/extractive (never as LLM input).
    from jazz_scribe.manual_notes import attach_manual_notes_to_protocol_meta

    notes = store.read_manual_notes()
    protocol.meta = attach_manual_notes_to_protocol_meta(protocol.meta, notes)
    store.write_protocol(protocol.to_dict(), render_protocol_md(protocol))


if __name__ == "__main__":
    raise SystemExit(main())
