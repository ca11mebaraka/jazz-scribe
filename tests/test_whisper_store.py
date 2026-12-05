from __future__ import annotations

from pathlib import Path

import pytest

from jazz_scribe.asr.whisper_store import (
    apply_hf_token_alias,
    ensure_whisper_model_dir,
    hf_auth_token,
    missing_model_files,
    model_dir_is_complete,
    model_local_dir,
    resolve_hf_repo_id,
)


def _write_complete_pack(model_dir: Path) -> None:
    model_dir.mkdir(parents=True, exist_ok=True)
    (model_dir / "model.bin").write_bytes(b"fake-weights")
    (model_dir / "config.json").write_text("{}", encoding="utf-8")
    (model_dir / "tokenizer.json").write_text("{}", encoding="utf-8")
    (model_dir / "vocabulary.txt").write_text("a\n", encoding="utf-8")


def test_resolve_hf_repo_id_turbo() -> None:
    assert (
        resolve_hf_repo_id("large-v3-turbo")
        == "mobiuslabsgmbh/faster-whisper-large-v3-turbo"
    )
    assert resolve_hf_repo_id("Systran/faster-whisper-small") == (
        "Systran/faster-whisper-small"
    )


def test_missing_model_files_detects_incomplete(tmp_path: Path) -> None:
    model_dir = tmp_path / "large-v3-turbo"
    model_dir.mkdir()
    (model_dir / "config.json").write_text("{}", encoding="utf-8")
    missing = missing_model_files(model_dir)
    assert "model.bin" in missing
    assert "tokenizer.json" in missing
    assert "vocabulary.*" in missing
    assert model_dir_is_complete(model_dir) is False


def test_complete_pack_passes(tmp_path: Path) -> None:
    model_dir = tmp_path / "small"
    _write_complete_pack(model_dir)
    assert missing_model_files(model_dir) == []
    assert model_dir_is_complete(model_dir) is True


def test_hf_api_key_alias(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.setenv("HF_API_KEY", "secret-from-alias")
    apply_hf_token_alias()
    assert hf_auth_token() == "secret-from-alias"
    assert os_environ_token() == "secret-from-alias"


def os_environ_token() -> str:
    import os

    return os.environ["HF_TOKEN"]


def test_ensure_redownloads_incomplete_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    root = tmp_path / "faster-whisper"
    model_dir = model_local_dir(root, "small")
    model_dir.mkdir(parents=True)
    (model_dir / "config.json").write_text("{}", encoding="utf-8")
    # Incomplete: no model.bin

    calls: list[tuple] = []

    def fake_snapshot(repo_id: str, local_dir: Path, *, token: str | None) -> str:
        calls.append((repo_id, str(local_dir), token))
        _write_complete_pack(Path(local_dir))
        return str(local_dir)

    monkeypatch.setattr(
        "jazz_scribe.asr.whisper_store._snapshot_download",
        fake_snapshot,
    )
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.delenv("HF_API_KEY", raising=False)

    out = ensure_whisper_model_dir("small", root)
    assert out == model_dir
    assert model_dir_is_complete(out)
    assert calls and calls[0][0] == "Systran/faster-whisper-small"
    text = capsys.readouterr().out
    assert "incomplete" in text
    assert "re-downloading" in text


def test_ensure_uses_complete_local_without_download(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "faster-whisper"
    model_dir = model_local_dir(root, "small")
    _write_complete_pack(model_dir)

    def boom(*_a, **_k):
        raise AssertionError("should not download")

    monkeypatch.setattr("jazz_scribe.asr.whisper_store._snapshot_download", boom)
    assert ensure_whisper_model_dir("small", root) == model_dir


def test_engine_loads_from_ensured_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sys
    from types import SimpleNamespace

    from jazz_scribe.asr import AsrConfig

    class FakeModel:
        def __init__(self, path, **kwargs) -> None:
            self.path = path
            self.kwargs = kwargs

        def transcribe(self, *args, **kwargs):
            return iter([]), None

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeModel))
    monkeypatch.setenv("JAZZ_SCRIBE_HOME", str(tmp_path))
    monkeypatch.setenv("JAZZ_AVAILABLE_RAM_MB", "16000")
    monkeypatch.delenv("JAZZ_WHISPER_DOWNLOAD_ROOT", raising=False)

    ensured = tmp_path / "models" / "faster-whisper" / "large-v3-turbo"
    _write_complete_pack(ensured)

    monkeypatch.setattr(
        "jazz_scribe.asr.faster_whisper_engine.ensure_whisper_model_dir",
        lambda model, root, **kw: ensured,
    )

    from jazz_scribe.asr.faster_whisper_engine import FasterWhisperEngine

    engine = FasterWhisperEngine(
        AsrConfig(engine="faster_whisper", profile="balanced", model="large-v3-turbo")
    )
    assert engine.model_path == str(ensured)
    assert engine._whisper.path == str(ensured)
