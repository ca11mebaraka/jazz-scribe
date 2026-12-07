"""Windows MAX_PATH: prefix artifact paths, or tell the operator to shorten them."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from jazz_scribe.audio_io import StreamingWavWriter
from jazz_scribe.errors_ru import path_too_long
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.win_path import ArtifactPathError, ensure_artifact_path


def test_non_windows_path_is_unchanged(tmp_path: Path) -> None:
    long = tmp_path / ("д" * 300)
    assert ensure_artifact_path(long, platform="posix") == long


def test_short_windows_path_is_unchanged(tmp_path: Path) -> None:
    short = tmp_path / "meetings" / "сессия"
    got = ensure_artifact_path(short, platform="nt", absolute=r"C:\jazz-scribe\meetings\сессия")
    assert got == short


def test_long_drive_path_gets_extended_prefix() -> None:
    absolute = "C:\\jazz\\" + ("д" * 250)
    got = ensure_artifact_path(Path("ignored"), platform="nt", absolute=absolute)
    assert str(got).startswith("\\\\?\\C:\\")
    assert "д" * 40 in str(got)
    assert "\\\\?\\UNC\\" not in str(got)


def test_long_unc_path_gets_unc_prefix() -> None:
    absolute = "\\\\server\\share\\" + ("д" * 250)
    got = ensure_artifact_path(Path("ignored"), platform="nt", absolute=absolute)
    assert str(got).startswith("\\\\?\\UNC\\server\\share\\")


def test_short_extended_prefix_from_resolve_is_removed() -> None:
    """Windows resolve() adds \\\\?\\ even under MAX_PATH. Keep the normal path."""
    path = Path("\\\\?\\C:\\jazz\\already")
    got = ensure_artifact_path(path, platform="nt")
    assert os.fspath(got) == "C:\\jazz\\already"


def test_long_extended_path_is_kept() -> None:
    logical = "C:\\jazz\\" + ("д" * 250)
    path = Path("\\\\?\\" + logical)
    got = ensure_artifact_path(path, platform="nt")
    assert os.fspath(got).startswith("\\\\?\\C:\\")
    assert "д" * 40 in os.fspath(got)


def test_short_absolute_with_prefix_keeps_the_caller_path(tmp_path: Path) -> None:
    got = ensure_artifact_path(
        tmp_path,
        platform="nt",
        absolute="\\\\?\\C:\\Users\\runneradmin\\AppData\\Local\\Temp\\pytest",
    )
    assert got == tmp_path


def test_unusable_long_path_names_a_short_folder() -> None:
    absolute = "not-a-drive\\" + ("д" * 250)
    with pytest.raises(ArtifactPathError) as ei:
        ensure_artifact_path(Path("ignored"), platform="nt", absolute=absolute)
    text = ei.value.ru.format()
    assert ei.value.ru.code == "path_too_long"
    assert "C:\\jazz-scribe" in text
    assert path_too_long(absolute).code == "path_too_long"


def test_extended_limit_is_an_operator_error() -> None:
    absolute = "C:\\" + ("д" * 40_000)
    with pytest.raises(ArtifactPathError) as ei:
        ensure_artifact_path(Path("ignored"), platform="nt", absolute=absolute)
    assert "длинн" in ei.value.ru.message.casefold() or "Путь" in ei.value.ru.message


def test_meeting_store_refuses_before_creating_the_folder(
    tmp_path: Path, monkeypatch
) -> None:
    def boom(path: Path, **_kwargs: object) -> Path:
        raise ArtifactPathError(str(path))

    monkeypatch.setattr("jazz_scribe.meeting_store.ensure_artifact_path", boom)
    with pytest.raises(ArtifactPathError):
        MeetingStore(tmp_path, "не-создавать")
    assert not (tmp_path / "не-создавать").exists()


def test_wav_writer_asks_for_an_extended_path(tmp_path: Path, monkeypatch) -> None:
    seen: list[Path] = []

    def track(path: Path, **_kwargs: object) -> Path:
        seen.append(Path(path))
        return Path(path)

    monkeypatch.setattr("jazz_scribe.audio_io.ensure_artifact_path", track)
    dest = tmp_path / "анна.wav"
    writer = StreamingWavWriter(dest, 16_000)
    writer.write_pcm(b"\x00\x01" * 8)
    writer.close()
    assert seen and seen[0] == dest
    assert dest.is_file()
