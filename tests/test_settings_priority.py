"""Priority matrix for settings SSoT: CLI > env > toml > default."""

from __future__ import annotations

from pathlib import Path

import pytest

from jazz_scribe.settings import (
    discover_toml_path,
    log_level,
    resolve_bool,
    resolve_str,
)


def _write_toml(path: Path, body: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("cli", "env_val", "toml_val", "expected", "source"),
    [
        ("cli-val", "env-val", "toml-val", "cli-val", "cli"),
        (None, "env-val", "toml-val", "env-val", "env"),
        (None, None, "toml-val", "toml-val", "toml"),
        (None, None, None, "default-val", "default"),
        (None, "", "toml-val", "toml-val", "toml"),  # blank env ignored
    ],
)
def test_resolve_str_priority_matrix(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    cli: str | None,
    env_val: str | None,
    toml_val: str | None,
    expected: str,
    source: str,
) -> None:
    monkeypatch.chdir(tmp_path)
    environ: dict[str, str] = {}
    if env_val is not None:
        environ["JAZZ_TEST_KEY"] = env_val
    toml_data = None
    if toml_val is not None:
        cfg = _write_toml(
            tmp_path / "config" / "jazz-scribe.toml",
            f'[demo]\nvalue = "{toml_val}"\n',
        )
        assert cfg.is_file()
        toml_data = {"demo": {"value": toml_val}}
    got = resolve_str(
        "demo_value",
        default="default-val",
        cli=cli,
        env_key="JAZZ_TEST_KEY",
        toml_path=("demo", "value"),
        app_home=tmp_path,
        environ=environ,
        toml_data=toml_data,
    )
    assert got.value == expected
    assert got.source == source


@pytest.mark.parametrize(
    ("cli", "env_val", "expected", "source"),
    [
        (True, "0", True, "cli"),
        (False, "1", False, "cli"),
        (None, "1", True, "env"),
        (None, "false", False, "env"),
        (None, None, True, "default"),
    ],
)
def test_resolve_bool_priority(
    monkeypatch: pytest.MonkeyPatch,
    cli: bool | None,
    env_val: str | None,
    expected: bool,
    source: str,
) -> None:
    environ: dict[str, str] = {}
    if env_val is not None:
        environ["JAZZ_FLAG"] = env_val
    got = resolve_bool(
        "flag",
        default=True,
        cli=cli,
        env_key="JAZZ_FLAG",
        environ=environ,
    )
    assert got.value is expected
    assert got.source == source


def test_discover_toml_respects_jazz_scribe_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    custom = _write_toml(tmp_path / "custom.toml", '[logging]\nlevel = "DEBUG"\n')
    monkeypatch.chdir(tmp_path)
    found = discover_toml_path(
        app_home=tmp_path,
        environ={"JAZZ_SCRIBE_CONFIG": str(custom)},
    )
    assert found == custom


def test_log_level_cli_beats_env_and_toml(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_toml(tmp_path / "config" / "jazz-scribe.toml", '[logging]\nlevel = "WARNING"\n')
    monkeypatch.chdir(tmp_path)
    got = log_level(
        cli="ERROR",
        environ={"JAZZ_LOG_LEVEL": "DEBUG"},
        app_home=tmp_path,
    )
    assert got.value == "ERROR"
    assert got.source == "cli"
    got_env = log_level(environ={"JAZZ_LOG_LEVEL": "DEBUG"}, app_home=tmp_path)
    assert got_env.value == "DEBUG"
    assert got_env.source == "env"
    got_toml = log_level(environ={}, app_home=tmp_path)
    assert got_toml.value == "WARNING"
    assert got_toml.source == "toml"
