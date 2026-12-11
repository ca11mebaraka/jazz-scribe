"""CLI options catalog: load yaml SSOT, resolve --lang, render --explain / help texts."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from jazz_scribe import cli_options_yaml as yaml
from jazz_scribe.errors_ru import EXIT_OK, EXIT_USAGE, RuError, cli_usage, emit_cli_error

LANGS = ("ru", "en")
DEFAULT_LANG = "ru"


@dataclass(frozen=True, slots=True)
class OptionRecord:
    command: str  # "" for root; "live"; "evals loop"; "__asr__" for shared block before expand
    flag: str  # --asr or positional name
    positional: bool
    takes_value: bool
    choices: list[str] | None
    default: Any
    ru: str
    en: str
    explain_ru: str
    explain_en: str
    applies_to: tuple[str, ...] = ()

    def help_text(self, lang: str) -> str:
        return self.en if lang == "en" else self.ru

    def explain_text(self, lang: str) -> str:
        return self.explain_en if lang == "en" else self.explain_ru


@dataclass(frozen=True, slots=True)
class CommandRecord:
    command: str
    ru: str
    en: str
    explain_ru: str
    explain_en: str

    def help_text(self, lang: str) -> str:
        return self.en if lang == "en" else self.ru

    def explain_text(self, lang: str) -> str:
        return self.explain_en if lang == "en" else self.explain_ru


@dataclass(frozen=True, slots=True)
class Catalog:
    tool_ru: str
    tool_en: str
    tool_explain_ru: str
    tool_explain_en: str
    commands: dict[str, CommandRecord]
    options: list[OptionRecord]  # unexpanded (ASR once)
    asr_applies_to: tuple[str, ...]

    def tool_help(self, lang: str) -> str:
        return self.tool_en if lang == "en" else self.tool_ru

    def tool_explain(self, lang: str) -> str:
        return self.tool_explain_en if lang == "en" else self.tool_explain_ru

    def expanded_options(self) -> list[OptionRecord]:
        out: list[OptionRecord] = []
        for opt in self.options:
            if opt.command == "__asr__":
                for cmd in self.asr_applies_to:
                    out.append(
                        OptionRecord(
                            command=cmd,
                            flag=opt.flag,
                            positional=opt.positional,
                            takes_value=opt.takes_value,
                            choices=opt.choices,
                            default=opt.default,
                            ru=opt.ru,
                            en=opt.en,
                            explain_ru=opt.explain_ru,
                            explain_en=opt.explain_en,
                            applies_to=(),
                        )
                    )
            else:
                out.append(opt)
        return out

    def option_index(self) -> dict[tuple[str, str], OptionRecord]:
        idx: dict[tuple[str, str], OptionRecord] = {}
        for opt in self.expanded_options():
            idx[(opt.command, opt.flag)] = opt
        return idx

    def find_option(self, command: str, flag: str) -> OptionRecord | None:
        idx = self.option_index()
        hit = idx.get((command, flag))
        if hit is not None:
            return hit
        # Root flags
        if command:
            hit = idx.get(("", flag))
            if hit is not None:
                return hit
        return None


def resolve_lang(explicit: str | None) -> str:
    """Return 'ru' or 'en'. Default ru. auto → JAZZ_LANG → LANG/LC_ALL → ru."""
    raw = (explicit or DEFAULT_LANG).strip().lower()
    if raw in LANGS:
        return raw
    if raw != "auto":
        return DEFAULT_LANG
    for key in ("JAZZ_LANG", "LANG", "LC_ALL"):
        val = (os.environ.get(key) or "").strip()
        if not val:
            continue
        low = val.lower().replace("-", "_")
        if low.startswith("ru") or ".ru" in low or low == "russian":
            return "ru"
        if low.startswith("en") or ".en" in low or low == "english" or low.startswith("c."):
            # C/POSIX → fall through; en_US → en
            if low.startswith("en"):
                return "en"
        if low.startswith("en"):
            return "en"
    # LANG=C or empty → ru (product default)
    for key in ("LANG", "LC_ALL"):
        val = (os.environ.get(key) or "").strip().lower()
        if val.startswith("en"):
            return "en"
    return DEFAULT_LANG


def extract_lang_flag(argv: list[str]) -> tuple[list[str], str | None]:
    """Allow ``--lang`` anywhere; strip ``--lang VAL`` or ``--lang=VAL``."""
    out: list[str] = []
    lang: str | None = None
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--lang" and i + 1 < len(argv):
            lang = argv[i + 1]
            i += 2
            continue
        if a.startswith("--lang="):
            lang = a.split("=", 1)[1]
            i += 1
            continue
        out.append(a)
        i += 1
    return out, lang


def extract_explain_flag(argv: list[str]) -> tuple[list[str], bool]:
    """Allow ``--explain`` anywhere; strip before argparse."""
    explain = False
    out: list[str] = []
    for a in argv:
        if a == "--explain":
            explain = True
            continue
        out.append(a)
    return out, explain


def catalog_paths() -> list[Path]:
    """Search order for cli-options.yaml."""
    paths: list[Path] = []
    env = os.environ.get("JAZZ_CLI_OPTIONS_YAML")
    if env:
        paths.append(Path(env))
    here = Path(__file__).resolve().parent
    paths.append(here / "cli_options.yaml")
    # Editable / repo checkout: docs/cli-options.yaml (…/src/jazz_scribe → repo root)
    repo_docs = here.parents[2] / "docs" / "cli-options.yaml"
    paths.append(repo_docs)
    return paths


@lru_cache(maxsize=1)
def load_catalog() -> Catalog:
    last_err: Exception | None = None
    for path in catalog_paths():
        try:
            if not path.is_file():
                continue
            data = yaml.load(path.read_text(encoding="utf-8"))
            return _catalog_from_data(data)
        except Exception as exc:  # noqa: BLE001 — try next path
            last_err = exc
            continue
    raise FileNotFoundError(
        "cli-options.yaml not found in package or docs/; "
        f"last error: {last_err}"
    )


def clear_catalog_cache() -> None:
    load_catalog.cache_clear()


def _as_str(v: Any) -> str:
    if v is None:
        return ""
    return str(v).strip()


def _opt_from_dict(
    command: str,
    raw: dict[str, Any],
    *,
    applies_to: tuple[str, ...] = (),
) -> OptionRecord:
    flag = _as_str(raw.get("flag") or raw.get("name"))
    positional = bool(raw.get("positional", False)) or not flag.startswith("-")
    if not flag.startswith("-") and "flag" in raw:
        positional = bool(raw.get("positional", True))
    action = raw.get("action")
    takes_value = raw.get("takes_value")
    if takes_value is None:
        if action in {"store_true", "store_false", "version"}:
            takes_value = False
        elif positional:
            takes_value = True
        else:
            takes_value = action not in {"store_true", "store_false"}
    choices = raw.get("choices")
    if choices is not None:
        choices = [str(c) for c in choices]
    return OptionRecord(
        command=command,
        flag=flag,
        positional=bool(positional and not flag.startswith("-")),
        takes_value=bool(takes_value),
        choices=choices,
        default=raw.get("default"),
        ru=_as_str(raw.get("ru")),
        en=_as_str(raw.get("en")),
        explain_ru=_as_str(raw.get("explain_ru")),
        explain_en=_as_str(raw.get("explain_en")),
        applies_to=applies_to,
    )


def _catalog_from_data(data: dict[str, Any]) -> Catalog:
    tool = data.get("tool") or {}
    asr = data.get("asr_common") or {}
    applies = tuple(str(x) for x in (asr.get("applies_to") or []))
    options: list[OptionRecord] = []
    for raw in asr.get("options") or []:
        options.append(_opt_from_dict("__asr__", raw, applies_to=applies))
    # root options
    for raw in data.get("root_options") or []:
        options.append(_opt_from_dict("", raw))
    commands: dict[str, CommandRecord] = {}
    for raw in data.get("commands") or []:
        cmd = _as_str(raw.get("command"))
        commands[cmd] = CommandRecord(
            command=cmd,
            ru=_as_str(raw.get("ru")),
            en=_as_str(raw.get("en")),
            explain_ru=_as_str(raw.get("explain_ru")),
            explain_en=_as_str(raw.get("explain_en")),
        )
        cmd_opts = raw.get("options") or []
        if not isinstance(cmd_opts, list):
            cmd_opts = []
        for opt in cmd_opts:
            if not isinstance(opt, dict):
                continue
            options.append(_opt_from_dict(cmd, opt))
    return Catalog(
        tool_ru=_as_str(tool.get("ru")),
        tool_en=_as_str(tool.get("en")),
        tool_explain_ru=_as_str(tool.get("explain_ru")),
        tool_explain_en=_as_str(tool.get("explain_en")),
        commands=commands,
        options=options,
        asr_applies_to=applies,
    )


_FLAG_RE = re.compile(r"^--?[a-zA-Z0-9][a-zA-Z0-9_-]*$")


def _split_command_and_flags(argv: list[str]) -> tuple[str, list[str]]:
    """From argv with --explain/--lang already stripped: command path + option tokens."""
    if not argv:
        return "", []
    # Top-level aliases like --self-check already normalized by cli.
    tokens = list(argv)
    cmd_parts: list[str] = []
    i = 0
    nested_parents = {"meetings", "evals", "glossary", "llm"}
    while i < len(tokens):
        t = tokens[i]
        if t.startswith("-"):
            break
        cmd_parts.append(t)
        i += 1
        if len(cmd_parts) == 1 and cmd_parts[0] not in nested_parents:
            break
        if len(cmd_parts) >= 2:
            break
    command = " ".join(cmd_parts)
    flags: list[str] = []
    while i < len(tokens):
        t = tokens[i]
        if t.startswith("-"):
            # strip --foo=bar → --foo
            flag = t.split("=", 1)[0]
            flags.append(flag)
            if (
                not t.startswith("-")  # pragma: no cover
                or "=" in t
                or flag in {"-h", "--help", "--version", "--debug", "--explain"}
            ):
                i += 1
                continue
            # skip value token if next doesn't look like a flag/command
            if i + 1 < len(tokens) and not tokens[i + 1].startswith("-"):
                # Could be positional after options — for explain we only care about flags named
                nxt = tokens[i + 1]
                # If nxt looks like a known flag value (not a nested command), skip it
                if not _FLAG_RE.match(nxt):
                    i += 2
                    continue
            i += 1
            continue
        # bare word after command — treat as positional name only if looks like option key request
        i += 1
    return command, flags


def render_explain(argv: list[str], *, lang: str) -> tuple[str, int]:
    """Return (text, exit_code). Unknown option → exit 2 via caller printing RuError."""
    cat = load_catalog()
    command, flags = _split_command_and_flags(argv)
    # Filter meta flags that may remain
    meta = {"-h", "--help", "--version", "--debug", "--explain", "--lang"}
    flags = [f for f in flags if f not in meta]

    if not command and not flags:
        return cat.tool_explain(lang).rstrip() + "\n", EXIT_OK

    if command and command not in cat.commands and command not in {
        c.split()[0] for c in cat.commands
    }:
        # unknown command — still allow if it's a known top-level from catalog keys
        if command not in cat.commands:
            err = cli_usage(
                f"Неизвестная команда для --explain: {command!r}."
                if lang == "ru"
                else f"Unknown command for --explain: {command!r}.",
                hint="См. jazz-scribe --help." if lang == "ru" else "See jazz-scribe --help.",
            )
            # Keep errors_ru language (RU) for operator errors per product rule —
            # assignment: errors stay RU. Use errors_ru always.
            err = cli_usage(
                f"Неизвестная команда для --explain: {command!r}.",
                hint="См. jazz-scribe --help / docs/cli-options-ru.md.",
            )
            emit_cli_error(err)
            return "", EXIT_USAGE

    parts: list[str] = []
    if command and not flags:
        rec = cat.commands.get(command)
        if rec is None:
            err = cli_usage(
                f"Неизвестная команда для --explain: {command!r}.",
                hint="См. jazz-scribe --help / docs/cli-options-ru.md.",
            )
            emit_cli_error(err)
            return "", EXIT_USAGE
        parts.append(rec.explain_text(lang).rstrip())
        return "\n".join(parts).rstrip() + "\n", EXIT_OK

    if flags:
        # Explain listed options in the context of command (may be empty → root/asr)
        unknown: list[str] = []
        for fl in flags:
            opt = None
            if command:
                opt = cat.find_option(command, fl)
            if opt is None:
                opt = cat.find_option("", fl)
            if opt is None and command:
                # try ASR shared lookup via expanded
                opt = cat.find_option(command, fl)
            if opt is None:
                # search any command for this flag to give better error? No — unknown
                unknown.append(fl)
                continue
            header = f"{fl}" if not command else f"{command}: {fl}"
            body = opt.explain_text(lang).rstrip()
            parts.append(f"## {header}\n{body}")
        if unknown:
            err = explain_unknown_option(unknown[0], command=command or None)
            emit_cli_error(err)
            return "", EXIT_USAGE
        return "\n\n".join(parts).rstrip() + "\n", EXIT_OK

    return cat.tool_explain(lang).rstrip() + "\n", EXIT_OK


def explain_unknown_option(flag: str, *, command: str | None = None) -> RuError:
    where = f" для команды {command}" if command else ""
    return RuError(
        code="cli_explain_unknown",
        message=f"Неизвестная опция для --explain{where}: {flag!r}.",
        hint="Проверьте написание флага (jazz-scribe <cmd> --help) или docs/cli-options-ru.md.",
    )


def run_explain(argv: list[str] | None = None) -> int:
    """Light entry for --explain (no heavy cli imports required by caller)."""
    import sys

    args = list(sys.argv[1:] if argv is None else argv)
    args, lang_token = extract_lang_flag(args)
    args, explain = extract_explain_flag(args)
    if not explain:
        return EXIT_USAGE
    lang = resolve_lang(lang_token)
    text, code = render_explain(args, lang=lang)
    if code == EXIT_OK and text:
        sys.stdout.write(text)
        if not text.endswith("\n"):
            sys.stdout.write("\n")
    return code
