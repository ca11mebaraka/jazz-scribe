from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

from jazz_scribe.asr import AsrConfig
from jazz_scribe.asr_deps import (
    PORTABLE_PIP_HINT,
    faster_whisper_status,
    gigaam_status,
    looks_like_portable_home,
    portable_gigaam_hint,
    portable_install_hint,
)
from jazz_scribe.self_check import run_self_check


def test_portable_hint_mentions_runtime_pip() -> None:
    hint = portable_install_hint()
    assert "faster-whisper" in hint
    assert PORTABLE_PIP_HINT in hint


def test_portable_gigaam_hint_mentions_cpu_torch() -> None:
    hint = portable_gigaam_hint()
    assert "gigaam" in hint
    assert "449" in hint
    assert "pytorch.org/whl/cpu" in hint


def test_looks_like_portable_home(tmp_path: Path) -> None:
    assert looks_like_portable_home(tmp_path) is False
    py = tmp_path / "runtime" / "python"
    py.mkdir(parents=True)
    (py / "python.exe").write_text("", encoding="utf-8")
    assert looks_like_portable_home(tmp_path) is True


def test_self_check_fails_portable_without_whisper(tmp_path: Path) -> None:
    home = tmp_path / "app"
    (home / "bridge").mkdir(parents=True)
    (home / "bridge" / "package.json").write_text("{}", encoding="utf-8")
    (home / "runtime" / "python").mkdir(parents=True)
    (home / "runtime" / "python" / "python.exe").write_text("", encoding="utf-8")
    (home / "models").mkdir()
    (home / "models" / "manifest.json").write_text(
        '{"version":1,"profiles":{"smoke":[]}}',
        encoding="utf-8",
    )
    ok, _ = faster_whisper_status()
    ga_ok, _ = gigaam_status()
    result = run_self_check(app_home=home)
    if ok:
        # Environment already has faster-whisper (optional local install).
        # Minimal portable stub still fails on missing Node/bridge live assets —
        # only assert the ASR check, not overall self-check PASS.
        assert any("asr-whisper" in c for c in result.checks)
        assert not any("faster-whisper missing" in f for f in result.failures)
    else:
        assert result.ok is False
        assert any("faster-whisper missing" in f for f in result.failures)
    if ga_ok:
        assert any("asr-gigaam" in c for c in result.checks)
        assert not any(
            ("gigaam missing" in f or "gigaam unusable" in f) for f in result.failures
        )
    else:
        assert result.ok is False
        assert any(
            ("gigaam missing" in f or "gigaam unusable" in f) for f in result.failures
        )


def test_self_check_allows_missing_gigaam_via_env(
    tmp_path: Path, monkeypatch
) -> None:
    home = tmp_path / "app"
    (home / "bridge").mkdir(parents=True)
    (home / "bridge" / "package.json").write_text("{}", encoding="utf-8")
    (home / "runtime" / "python").mkdir(parents=True)
    (home / "runtime" / "python" / "python.exe").write_text("", encoding="utf-8")
    (home / "models").mkdir()
    (home / "models" / "manifest.json").write_text(
        '{"version":1,"profiles":{"smoke":[]}}',
        encoding="utf-8",
    )
    monkeypatch.setenv("JAZZ_SCRIBE_ALLOW_MISSING_GIGAAM", "1")
    monkeypatch.setattr(
        "jazz_scribe.asr_deps.gigaam_status",
        lambda *a, **k: (False, "No module named 'gigaam'"),
    )
    monkeypatch.setattr(
        "jazz_scribe.asr_deps.faster_whisper_status",
        lambda *a, **k: (True, "1.0.0"),
    )
    result = run_self_check(app_home=home)
    assert not any(
            ("gigaam missing" in f or "gigaam unusable" in f) for f in result.failures
        )
    assert any("gigaam not installed" in w for w in result.warnings)


def test_engine_announces_local_model_path(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    class FakeModel:
        def __init__(self, *args, **kwargs) -> None:
            self.args = args
            self.kwargs = kwargs

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeModel))
    monkeypatch.setenv("JAZZ_SCRIBE_HOME", str(tmp_path))
    monkeypatch.delenv("JAZZ_WHISPER_DOWNLOAD_ROOT", raising=False)
    monkeypatch.setenv("JAZZ_AVAILABLE_RAM_MB", "16000")
    local = tmp_path / "models" / "faster-whisper" / "tiny"
    local.mkdir(parents=True)
    monkeypatch.setattr(
        "jazz_scribe.asr.faster_whisper_engine.ensure_whisper_model_dir",
        lambda model, root, **kw: local,
    )

    from jazz_scribe.asr.faster_whisper_engine import FasterWhisperEngine

    engine = FasterWhisperEngine(
        AsrConfig(engine="faster_whisper", profile="fast", model="tiny")
    )
    expected_root = tmp_path / "models" / "faster-whisper"
    assert Path(engine.download_root) == expected_root
    assert engine.model_path == str(local)
    out = capsys.readouterr().out
    assert "preparing Whisper model" in out
    assert str(expected_root) in out
    assert "loading WhisperModel from" in out
    assert "ready" in out


def test_fetch_models_soft_warns_without_whisper_in_source_tree(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    from jazz_scribe.cli import main

    monkeypatch.setattr(
        "jazz_scribe.asr_deps.faster_whisper_status",
        lambda: (False, "No module named 'faster_whisper'"),
    )
    monkeypatch.setattr("jazz_scribe.asr_deps.looks_like_portable_home", lambda _home: False)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        '{"version":1,"profiles":{"smoke":[]}}',
        encoding="utf-8",
    )
    code = main(
        [
            "fetch-models",
            "--app-home",
            str(tmp_path),
            "--models-dir",
            str(tmp_path / "models"),
            "--manifest",
            str(manifest),
            "--profile",
            "smoke",
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "Предупреждение ASR" in out or "ASR dependency warning" in out


def test_fetch_models_fails_on_portable_without_whisper(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    from jazz_scribe.cli import main

    py = tmp_path / "runtime" / "python"
    py.mkdir(parents=True)
    (py / "python.exe").write_text("", encoding="utf-8")
    monkeypatch.setattr(
        "jazz_scribe.asr_deps.faster_whisper_status",
        lambda: (False, "No module named 'faster_whisper'"),
    )
    monkeypatch.setattr(
        "jazz_scribe.asr_deps.subprocess.run",
        lambda *_a, **_k: type("R", (), {"returncode": 1})(),
    )
    code = main(["fetch-models", "--app-home", str(tmp_path), "--profile", "smoke"])
    assert code == 2
    captured = capsys.readouterr()
    assert "asr_deps" in captured.err or "ASR dependency error" in captured.out


def test_live_checks_asr_before_secrets(tmp_path: Path, monkeypatch, capsys) -> None:
    for key in (
        "JAZZ_SDK_KEY",
        "JAZZ_SDK_KEY_FILE",
        "JAZZ_ROOM_ID",
        "JAZZ_CONFERENCE_ID",
        "JAZZ_ROOM_URL",
        "JAZZ_ROOM_PASSWORD",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(
        "jazz_scribe.asr_deps.ensure_faster_whisper",
        lambda auto_install=False: "9.9.9-test",
    )
    # Skip disk/version preflight so we exercise ASR→secrets ordering only.
    monkeypatch.setenv("JAZZ_SKIP_PREFLIGHT", "1")
    from jazz_scribe.live import run_live

    code = run_live(
        asr_config=AsrConfig(engine="faster_whisper", profile="balanced"),
        app_home=tmp_path,
        mock=False,
    )
    assert code == 2
    out = capsys.readouterr().out
    assert "ASR dependency OK: faster-whisper 9.9.9-test" in out
    assert "Не заданы обязательные секреты" in out or "JAZZ_SDK_KEY" in out
    secret_marker = (
        "Не заданы обязательные секреты"
        if "Не заданы обязательные секреты" in out
        else "JAZZ_SDK_KEY"
    )
    assert out.index("ASR dependency OK") < out.index(secret_marker)
