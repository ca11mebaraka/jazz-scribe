"""Local glossary suggest — no network."""

from __future__ import annotations

from pathlib import Path

from jazz_scribe.asr.glossary_suggest import (
    format_suggestions_json,
    suggest_glossary_candidates,
)
from jazz_scribe.cli import main as cli_main


def test_suggest_finds_repeating_latin_and_mixed(tmp_path: Path) -> None:
    doc = tmp_path / "meeting.txt"
    doc.write_text(
        "Сегодня подняли Temporal и отдельно Temporal в staging. "
        "Ещё раз про NeoBoard и NeoBoard на виндовс. "
        # Kubernetes is already in DEFAULT glossary → must be excluded.
        "Kubernetes Kubernetes не кандидат. "
        "Обычные слова просто просто просто не кандидаты если стоп.\n",
        encoding="utf-8",
    )
    cands = suggest_glossary_candidates([doc], min_count=2, max_candidates=20)
    tokens = {c.token.casefold() for c in cands}
    assert "temporal" in tokens
    assert "neoboard" in tokens
    assert "kubernetes" not in tokens
    assert "просто" not in tokens


def test_suggest_cli_json(tmp_path: Path, capsys) -> None:
    doc = tmp_path / "t.txt"
    doc.write_text(
        "Подключаем NeoCrm NeoCrm и отдельно FeatureX FeatureX на стенде.\n",
        encoding="utf-8",
    )
    out = tmp_path / "out.json"
    code = cli_main(
        [
            "glossary",
            "suggest",
            str(doc),
            "--format",
            "json",
            "--out",
            str(out),
            "--min-count",
            "2",
        ]
    )
    assert code == 0
    body = out.read_text(encoding="utf-8")
    assert '"schema": 1' in body
    assert "neocrm" in body.casefold() or "featurex" in body.casefold()
    assert "candidates" in format_suggestions_json(
        suggest_glossary_candidates([doc], min_count=2)
    )
