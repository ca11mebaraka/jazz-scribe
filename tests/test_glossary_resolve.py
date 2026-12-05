"""Layered project/user/meeting glossary.toml resolution + validation."""

from __future__ import annotations

from pathlib import Path

import pytest

from jazz_scribe.asr.glossary_packs import LAYER_ORDER, GlossaryValidationError
from jazz_scribe.asr.glossary_resolve import resolve_layered_glossary


def test_layer_order_includes_user() -> None:
    assert LAYER_ORDER == ("builtin", "user", "project", "meeting")


def test_project_overrides_user(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    user_dir = tmp_path / "xdg"
    user_dir.mkdir()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(user_dir))
    user_g = user_dir / "jazz-scribe" / "glossary.toml"
    user_g.parent.mkdir(parents=True)
    user_g.write_text(
        '[pack]\nname="u"\nlayer="user"\n\n'
        '[[entries]]\ncanon="UserCanon"\nvariants=["sharedterm"]\n',
        encoding="utf-8",
    )
    project = tmp_path / "proj"
    project.mkdir()
    (project / "glossary.toml").write_text(
        '[pack]\nname="p"\nlayer="project"\n\n'
        '[[entries]]\ncanon="ProjectCanon"\nvariants=["sharedterm"]\n',
        encoding="utf-8",
    )
    result = resolve_layered_glossary(project_dir=project, include_user=True, strict=True)
    m = result.pack.exact_map()
    assert m["sharedterm"] == "ProjectCanon"
    assert any(s.startswith("project:") for s in result.sources)
    assert any(s.startswith("user:") for s in result.sources)


def test_meeting_overrides_project(tmp_path: Path) -> None:
    project = tmp_path / "proj"
    meeting = tmp_path / "meet"
    project.mkdir()
    meeting.mkdir()
    (project / "glossary.toml").write_text(
        '[[entries]]\ncanon="P"\nvariants=["tok"]\n',
        encoding="utf-8",
    )
    (meeting / "glossary.toml").write_text(
        '[[entries]]\ncanon="M"\nvariants=["tok"]\n',
        encoding="utf-8",
    )
    result = resolve_layered_glossary(
        project_dir=project, meeting_dir=meeting, include_user=False, strict=True
    )
    assert result.pack.exact_map()["tok"] == "M"


def test_strict_conflict_within_file(tmp_path: Path) -> None:
    path = tmp_path / "glossary.toml"
    path.write_text(
        '[[entries]]\ncanon="A"\nvariants=["x"]\n\n'
        '[[entries]]\ncanon="B"\nvariants=["x"]\n',
        encoding="utf-8",
    )
    with pytest.raises(GlossaryValidationError, match="конфликт"):
        resolve_layered_glossary(explicit_path=path, include_user=False, strict=True)


def test_invalid_toml_message(tmp_path: Path) -> None:
    path = tmp_path / "glossary.toml"
    path.write_text("[[entries]\ncanon=", encoding="utf-8")
    with pytest.raises(GlossaryValidationError, match="невалидный TOML"):
        resolve_layered_glossary(explicit_path=path, include_user=False, strict=True)
