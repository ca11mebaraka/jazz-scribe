"""Bidirectional drift: argparse ↔ docs/cli-options.yaml ↔ generated markdown."""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
DOCS_YAML = REPO / "docs" / "cli-options.yaml"
PKG_YAML = REPO / "src" / "jazz_scribe" / "cli_options.yaml"
CLI_PY = REPO / "src" / "jazz_scribe" / "cli.py"


def _lit(n: ast.AST):
    if n is None:
        return None
    if isinstance(n, ast.Constant):
        return n.value
    if isinstance(n, ast.List):
        return [_lit(x) for x in n.elts]
    try:
        return ast.unparse(n)
    except Exception:
        return None


def argparse_inventory() -> tuple[list[dict], list[dict], list[str]]:
    """Return (asr_opts, options, asr_applies) mirroring scripts/_bootstrap…"""
    tree = ast.parse(CLI_PY.read_text(encoding="utf-8"))
    bindings: dict[str, str] = {}
    options: list[dict] = []
    asr_opts: list[dict] = []
    asr_applies: list[str] = []

    class V(ast.NodeVisitor):
        def __init__(self) -> None:
            self.func: str | None = None

        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            prev = self.func
            self.func = node.name
            for stmt in node.body:
                self.visit_stmt(stmt)
            self.func = prev

        def visit_stmt(self, stmt: ast.stmt) -> None:
            if isinstance(stmt, ast.Assign):
                self.handle_assign(stmt)
            elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                self.handle_call(stmt.value)
            elif isinstance(stmt, ast.FunctionDef):
                self.visit_FunctionDef(stmt)
            else:
                for _name, field in ast.iter_fields(stmt):
                    if isinstance(field, list):
                        for item in field:
                            if isinstance(item, ast.stmt):
                                self.visit_stmt(item)
                            elif isinstance(item, ast.ExceptHandler):
                                for s in item.body:
                                    self.visit_stmt(s)
                    elif isinstance(field, ast.stmt):
                        self.visit_stmt(field)

        def handle_assign(self, node: ast.Assign) -> None:
            if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
                return
            var = node.targets[0].id
            val = node.value
            if (
                isinstance(val, ast.Call)
                and isinstance(val.func, ast.Attribute)
                and val.func.attr == "add_parser"
            ):
                name = _lit(val.args[0]) if val.args else None
                rid = val.func.value.id if isinstance(val.func.value, ast.Name) else ""
                if rid == "sub":
                    path = str(name)
                elif rid == "meetings_sub":
                    path = f"meetings {name}"
                elif rid == "ev_sub":
                    path = f"evals {name}"
                elif rid == "gloss_sub":
                    path = f"glossary {name}"
                elif rid == "llm_sub":
                    path = f"llm {name}"
                else:
                    path = str(name)
                bindings[var] = path

        def handle_call(self, node: ast.Call) -> None:
            if isinstance(node.func, ast.Name) and node.func.id == "_add_asr_args" and node.args:
                if isinstance(node.args[0], ast.Name):
                    asr_applies.append(bindings.get(node.args[0].id, node.args[0].id))
                return
            if isinstance(node.func, ast.Attribute) and node.func.attr == "add_argument":
                owner = node.func.value
                owner_name = owner.id if isinstance(owner, ast.Name) else None
                args = [_lit(a) for a in node.args]
                flags = [a for a in args if isinstance(a, str) and a.startswith("-")]
                positionals = [a for a in args if isinstance(a, str) and not a.startswith("-")]
                flag = flags[0] if flags else (positionals[0] if positionals else None)
                entry = {"flag": flag, "flags": flags, "positionals": positionals}
                if self.func == "_add_asr_args":
                    asr_opts.append(entry)
                else:
                    entry["command"] = "" if owner_name == "parser" else bindings.get(
                        owner_name or "", owner_name or "?"
                    )
                    options.append(entry)

    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in ("_add_asr_args", "_main_impl"):
            V().visit_FunctionDef(node)
    return asr_opts, options, asr_applies


def _catalog():
    from jazz_scribe.cli_catalog import clear_catalog_cache, load_catalog

    os.environ["JAZZ_CLI_OPTIONS_YAML"] = str(DOCS_YAML)
    clear_catalog_cache()
    return load_catalog()


def test_docs_and_package_yaml_identical() -> None:
    assert DOCS_YAML.is_file()
    assert PKG_YAML.is_file()
    assert DOCS_YAML.read_text(encoding="utf-8") == PKG_YAML.read_text(encoding="utf-8")


def test_option_counts_match_argparse() -> None:
    asr_opts, options, applies = argparse_inventory()
    argparse_n = len(asr_opts) + len(options)
    cat = _catalog()
    yaml_n = len(cat.options)
    # Historical baseline was 171 before --lang/--explain; both sides must agree.
    assert argparse_n == yaml_n, (
        f"argparse add_argument={argparse_n} yaml options={yaml_n} "
        f"(asr={len(asr_opts)} other={len(options)}; applies={applies})"
    )
    # main tip after #215/#223 brought llm ollama-* (189); dashboard adds 6 opts → 195.
    assert argparse_n == 195
    assert set(applies) == set(cat.asr_applies_to)


def test_every_argparse_option_in_yaml() -> None:
    asr_opts, options, applies = argparse_inventory()
    cat = _catalog()
    idx = cat.option_index()
    missing: list[str] = []
    for o in options:
        key = (o["command"], o["flag"])
        if key not in idx:
            missing.append(f"{key}")
    for o in asr_opts:
        for cmd in applies:
            key = (cmd, o["flag"])
            if key not in idx:
                missing.append(f"{key}")
    assert missing == [], f"argparse options missing from yaml: {missing[:20]}"


def test_every_yaml_option_in_argparse() -> None:
    asr_opts, options, applies = argparse_inventory()
    argparse_keys: set[tuple[str, str]] = set()
    for o in options:
        argparse_keys.add((o["command"], o["flag"]))
    for o in asr_opts:
        for cmd in applies:
            argparse_keys.add((cmd, o["flag"]))
    cat = _catalog()
    extra = sorted(
        f"{cmd} {flag}"
        for (cmd, flag), _opt in cat.option_index().items()
        if (cmd, flag) not in argparse_keys
    )
    assert extra == [], f"yaml options absent from argparse: {extra[:20]}"


def test_texts_nonempty() -> None:
    cat = _catalog()
    assert cat.tool_ru and cat.tool_en and cat.tool_explain_ru and cat.tool_explain_en
    for rec in cat.commands.values():
        assert rec.ru and rec.en and rec.explain_ru and rec.explain_en, rec.command
    for opt in cat.options:
        assert opt.ru and opt.en and opt.explain_ru and opt.explain_en, (
            opt.command,
            opt.flag,
        )


def test_generated_markdown_check_clean() -> None:
    proc = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "gen_cli_docs.py"), "--check"],
        cwd=REPO,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_explain_tool_and_option_smoke() -> None:
    from jazz_scribe.cli import main

    assert main(["--explain"]) == 0
    assert main(["--lang", "en", "--explain"]) == 0
    assert main(["live", "--explain", "--asr-profile"]) == 0
    assert main(["live", "--explain", "--not-a-real-flag"]) == 2


def test_help_language_not_mixed() -> None:
    import io
    from contextlib import redirect_stderr, redirect_stdout

    from jazz_scribe.cli import main

    def capture(argv: list[str]) -> str:
        buf = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            try:
                main(argv)
            except SystemExit:
                pass
        return buf.getvalue() + err.getvalue()

    en = capture(["--lang", "en", "--help"])
    ru = capture(["--lang", "ru", "--help"])
    assert "SaluteJazz meeting transcription" in en or "meeting transcription" in en
    assert "транскрипт" in ru or "встреч" in ru
    # EN help should not contain Cyrillic letters in description block
    cyr = re.compile(r"[А-Яа-яЁё]")
    # Allow no cyrillic in EN root help body
    assert not cyr.search(en.split("positional arguments")[0]), en[:500]
    # RU should contain cyrillic
    assert cyr.search(ru)


def test_fake_yaml_option_fails_drift(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Negative: inventing a yaml-only option must fail argparse↔yaml check."""
    from jazz_scribe import cli_options_yaml as yaml
    from jazz_scribe.cli_catalog import clear_catalog_cache, load_catalog

    text = DOCS_YAML.read_text(encoding="utf-8")
    data = yaml.load(text)
    data["root_options"].append(
        {
            "flag": "--definitely-not-a-real-flag",
            "positional": False,
            "takes_value": False,
            "ru": "выдумка",
            "en": "fabricated",
            "explain_ru": "нет",
            "explain_en": "nope",
        }
    )
    fake = tmp_path / "cli-options.yaml"
    fake.write_text(yaml.dump(data), encoding="utf-8")
    monkeypatch.setenv("JAZZ_CLI_OPTIONS_YAML", str(fake))
    clear_catalog_cache()
    cat = load_catalog()
    asr_opts, options, applies = argparse_inventory()
    argparse_keys = {(o["command"], o["flag"]) for o in options}
    for o in asr_opts:
        for cmd in applies:
            argparse_keys.add((cmd, o["flag"]))
    extras = [
        (cmd, flag)
        for (cmd, flag) in cat.option_index()
        if (cmd, flag) not in argparse_keys
    ]
    assert ("", "--definitely-not-a-real-flag") in extras


def test_launcher_cmd_mentions_explain_and_passthrough() -> None:
    cmd = (REPO / "jazz-scribe.cmd").read_text(encoding="utf-8", errors="replace")
    assert "--explain" in cmd
    assert "--lang" in cmd
    # Must not early-exit on --explain (only --self-check/--fetch-models/--help)
    assert 'if /I "%~1"=="--explain"' not in cmd
    assert "%*" in cmd


def test_package_data_lists_cli_options_yaml() -> None:
    text = (REPO / "pyproject.toml").read_text(encoding="utf-8")
    assert "cli_options.yaml" in text
