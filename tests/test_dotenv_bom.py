"""Regression: UTF-8 BOM must not poison .env keys (common on Windows editors)."""

from __future__ import annotations

import os
from pathlib import Path

from jazz_scribe.dotenv_util import load_dotenv


def test_utf8_bom_prefix_stripped(tmp_path: Path, monkeypatch) -> None:
    env = tmp_path / ".env"
    env.write_bytes(b"\xef\xbb\xbfJAZZ_BOM_KEY=bom-ok\n# comment\n")
    monkeypatch.delenv("JAZZ_BOM_KEY", raising=False)
    loaded = load_dotenv(env, override=True)
    assert "JAZZ_BOM_KEY" in loaded
    assert "\ufeffJAZZ_BOM_KEY" not in loaded
    assert os.environ["JAZZ_BOM_KEY"] == "bom-ok"
