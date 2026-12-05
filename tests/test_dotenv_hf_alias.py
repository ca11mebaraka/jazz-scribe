from __future__ import annotations

from pathlib import Path

from jazz_scribe.dotenv_util import load_dotenv


def test_load_dotenv_maps_hf_api_key_to_token(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.delenv("HF_API_KEY", raising=False)
    env = tmp_path / ".env"
    env.write_text("HF_API_KEY=from-env-file\n", encoding="utf-8")
    keys = load_dotenv(env)
    assert "HF_API_KEY" in keys
    assert "HF_TOKEN" in keys
    import os

    assert os.environ["HF_TOKEN"] == "from-env-file"
