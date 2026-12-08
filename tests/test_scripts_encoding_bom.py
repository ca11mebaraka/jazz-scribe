"""Static encoding guards for scripts/*.ps1 and scripts/*.cmd (bytes on disk).

Windows PowerShell 5.1 reads UTF-8 .ps1 without BOM as the system ANSI code page
(CP1251 on RU). Non-ASCII bytes then corrupt tokens (em dash / smart quotes) and
break parsing. cmd.exe treats a leading UTF-8 BOM as part of the first line and
breaks `@echo off`; UTF-8 without BOM is also unsafe under OEM code pages.
Therefore: non-ASCII .ps1 must start with EF BB BF; .cmd must be ASCII-only.
"""

from __future__ import annotations

from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"
UTF8_BOM = b"\xef\xbb\xbf"


def _script_paths(suffix: str) -> list[Path]:
    return sorted(SCRIPTS.glob(f"*{suffix}"))


def file_has_utf8_bom(data: bytes) -> bool:
    return data.startswith(UTF8_BOM)


def body_has_non_ascii(data: bytes) -> bool:
    body = data[len(UTF8_BOM) :] if file_has_utf8_bom(data) else data
    return any(b > 127 for b in body)


def _display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(REPO))
    except ValueError:
        return str(path)


def assert_ps1_encoding(path: Path, data: bytes | None = None) -> None:
    """Raise AssertionError if a .ps1 with non-ASCII lacks UTF-8 BOM."""
    raw = path.read_bytes() if data is None else data
    if not body_has_non_ascii(raw):
        return
    assert file_has_utf8_bom(raw), (
        f"{_display_path(path)} has non-ASCII bytes but no UTF-8 BOM "
        f"(EF BB BF). Windows PowerShell 5.1 will mis-parse it as ANSI."
    )


def assert_cmd_encoding(path: Path, data: bytes | None = None) -> None:
    """Raise AssertionError if a .cmd is not ASCII-only."""
    raw = path.read_bytes() if data is None else data
    assert not file_has_utf8_bom(raw), (
        f"{_display_path(path)} must not start with UTF-8 BOM "
        f"(breaks @echo off under cmd.exe)."
    )
    assert not any(b > 127 for b in raw), (
        f"{_display_path(path)} must be ASCII-only "
        f"(cmd.exe OEM/ANSI; UTF-8 Cyrillic is unsafe without a reliable code page)."
    )


def test_all_scripts_ps1_non_ascii_have_utf8_bom() -> None:
    paths = _script_paths(".ps1")
    assert paths, "expected scripts/*.ps1"
    for path in paths:
        assert_ps1_encoding(path)


def test_all_scripts_cmd_are_ascii_only() -> None:
    paths = _script_paths(".cmd")
    assert paths, "expected scripts/*.cmd"
    for path in paths:
        assert_cmd_encoding(path)


def test_bom_guard_fails_without_bom_and_passes_with_bom(tmp_path: Path) -> None:
    """Negative + positive: strip BOM from a real non-ASCII .ps1 → fail; restore → pass."""
    src = SCRIPTS / "update-jazz-scribe.ps1"
    raw = src.read_bytes()
    assert file_has_utf8_bom(raw), "fixture update-jazz-scribe.ps1 must have BOM on main"
    assert body_has_non_ascii(raw), "fixture must contain non-ASCII"

    stripped = raw[len(UTF8_BOM) :]
    bad = tmp_path / "no-bom.ps1"
    bad.write_bytes(stripped)
    with pytest.raises(AssertionError, match="no UTF-8 BOM"):
        assert_ps1_encoding(bad)

    good = tmp_path / "with-bom.ps1"
    good.write_bytes(UTF8_BOM + stripped)
    assert_ps1_encoding(good)


def test_cmd_guard_fails_on_non_ascii(tmp_path: Path) -> None:
    bad = tmp_path / "bad.cmd"
    bad.write_bytes(b"@echo off\r\necho \xd0\x9d\xd0\xb5\xd1\x82\r\n")
    with pytest.raises(AssertionError, match="ASCII-only"):
        assert_cmd_encoding(bad)
    good = tmp_path / "good.cmd"
    good.write_bytes(b"@echo off\r\necho missing file\r\n")
    assert_cmd_encoding(good)
