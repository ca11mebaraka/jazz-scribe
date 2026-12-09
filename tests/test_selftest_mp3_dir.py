"""Selftest MP3/user-audio folder: playlist, duration, errors, offline path."""

from __future__ import annotations

import json
import math
import wave
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from jazz_scribe.selftest.mp3_dir import (
    Mp3DirError,
    Mp3Item,
    Mp3Playlist,
    ensure_wav_for_asr,
    estimate_audio_duration_seconds,
    iter_extension_names,
    list_audio_files,
    load_mp3_playlist,
    natural_sort_key,
    playlist_manifest,
    resolve_mp3_dir_setting,
)
from jazz_scribe.selftest.offline import run_offline_mp3_dir
from jazz_scribe.selftest.roles import SPEAKER_DISPLAY_NAME


def _write_tone_wav(path: Path, *, seconds: float = 1.0, rate: int = 16000) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(rate * seconds)
    amp = 4000
    frames = b"".join(
        int(amp if (i // 40) % 2 == 0 else -amp).to_bytes(2, "little", signed=True)
        for i in range(n)
    )
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(frames)
    return path


def _write_tone_mp3_via_pyav(path: Path, *, seconds: float = 0.5, rate: int = 16000) -> Path:
    """Real MP3 via PyAV (portable ships ``av``); no ffmpeg / numpy required."""
    import array

    av = pytest.importorskip("av")
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(rate * seconds)
    samples = [int(8000 * math.sin(2 * math.pi * 440 * i / rate)) for i in range(n)]
    # Pad to multiple of codec frame size (avoid tiny trailing encodes).
    while len(samples) % 1024:
        samples.append(0)
    container = av.open(str(path), "w")
    stream = container.add_stream("mp3", rate=rate)
    stream.layout = "mono"
    for i in range(0, len(samples), 1024):
        chunk = samples[i : i + 1024]
        frame = av.AudioFrame(format="s16", layout="mono", samples=len(chunk))
        frame.sample_rate = rate
        frame.planes[0].update(array.array("h", chunk).tobytes())
        for packet in stream.encode(frame):
            container.mux(packet)
    for packet in stream.encode(None):
        container.mux(packet)
    container.close()
    assert path.is_file() and path.stat().st_size > 100
    return path


def test_natural_sort_orders_1_2_10() -> None:
    names = ["10.mp3", "2.mp3", "1.mp3", "readme.txt"]
    assert iter_extension_names(names) == ["1.mp3", "2.mp3", "10.mp3"]
    assert natural_sort_key("2.mp3") < natural_sort_key("10.mp3")
    assert sorted(["10.mp3", "2.mp3", "1.mp3"]) == ["1.mp3", "10.mp3", "2.mp3"]


def test_playlist_manifest_order(tmp_path: Path) -> None:
    for name in ("10.mp3", "2.mp3", "1.mp3"):
        # Minimal non-empty files; duration uses size upper-bound for fake mp3.
        (tmp_path / name).write_bytes(b"\xff\xfb\x90\x00" + b"\x00" * 8000)
    pl = load_mp3_playlist(tmp_path)
    assert [i.path.name for i in pl.items] == ["1.mp3", "2.mp3", "10.mp3"]
    man = playlist_manifest(pl)
    assert [r["file"] for r in man] == ["1.mp3", "2.mp3", "10.mp3"]
    assert all(r["speaker"] == SPEAKER_DISPLAY_NAME for r in man)


def test_missing_dir_russian_error(tmp_path: Path) -> None:
    missing = tmp_path / "nope"
    with pytest.raises(Mp3DirError) as ei:
        list_audio_files(missing)
    assert "не найдена" in ei.value.message
    assert str(missing) in ei.value.message


def test_empty_dir_russian_error(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")
    with pytest.raises(Mp3DirError) as ei:
        list_audio_files(tmp_path)
    assert "пуста" in ei.value.message


def test_env_unset_returns_none(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("JAZZ_SELFTEST_MP3_DIR", raising=False)
    assert resolve_mp3_dir_setting(None, env={}, app_home=tmp_path) is None


def test_cli_overrides_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    env_dir = tmp_path / "env"
    cli_dir = tmp_path / "cli"
    env_dir.mkdir()
    cli_dir.mkdir()
    monkeypatch.setenv("JAZZ_SCRIBE_HOME", str(tmp_path))
    got = resolve_mp3_dir_setting(
        cli_dir,
        env={"JAZZ_SELFTEST_MP3_DIR": str(env_dir)},
        app_home=tmp_path,
    )
    assert got == cli_dir.resolve()


def test_relative_path_from_home(tmp_path: Path) -> None:
    rel = Path("music") / "selftest"
    (tmp_path / rel).mkdir(parents=True)
    got = resolve_mp3_dir_setting(
        rel,
        env={},
        app_home=tmp_path,
    )
    assert got == (tmp_path / rel).resolve()


def test_symlink_escape_rejected(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    secret = outside / "leak.mp3"
    secret.write_bytes(b"\xff\xfb\x90\x00" + b"\x00" * 100)
    inside = tmp_path / "inside"
    inside.mkdir()
    link = inside / "leak.mp3"
    try:
        link.symlink_to(secret)
    except OSError:
        pytest.skip("symlinks not available")
    with pytest.raises(Mp3DirError) as ei:
        list_audio_files(inside)
    assert "пуста" in ei.value.message


def test_wav_duration_within_5_percent(tmp_path: Path) -> None:
    wav = _write_tone_wav(tmp_path / "t.wav", seconds=2.0)
    est = estimate_audio_duration_seconds(wav)
    assert abs(est - 2.0) / 2.0 <= 0.05


def test_mp3_cbr_duration_within_5_percent(tmp_path: Path) -> None:
    """Synthetic CBR-ish MP3 frame stream; estimate from bitrate×size."""
    # MPEG1 Layer3 128kbps 44100 mono frame header 0xFFFB90xx
    # frame length = 144*128000/44100 = 417 (+padding)
    hdr = bytes([0xFF, 0xFB, 0x90, 0xC4])
    frame_len = 417
    # ~1.0s → 44100/1152 ≈ 38.28 frames
    n_frames = 38
    payload = (hdr + b"\x00" * (frame_len - 4)) * n_frames
    path = tmp_path / "tone.mp3"
    path.write_bytes(payload)
    est = estimate_audio_duration_seconds(path)
    expected = n_frames * 1152 / 44100.0
    # CBR size estimate should be close to frame-count duration.
    assert abs(est - expected) / expected <= 0.05


def test_offline_mp3_dir_with_mock_asr(tmp_path: Path) -> None:
    d = tmp_path / "audio"
    d.mkdir()
    _write_tone_wav(d / "a.wav", seconds=0.4)
    _write_tone_wav(d / "b.wav", seconds=0.4)
    (d / "a.txt").write_text("привет мир", encoding="utf-8")

    asr = MagicMock()
    asr.transcribe.side_effect = lambda seg: "привет мир"  # noqa: ARG005

    out = tmp_path / "out"
    report, code = run_offline_mp3_dir(
        mp3_dir=d,
        asr=asr,
        asr_profile="balanced",
        asr_engine_name="mock",
        out_dir=out,
    )
    assert code == 0
    assert report.pass_
    assert report.metrics.get("wer") is not None  # sidecar on a.wav
    # b.wav has no sidecar — per-row without wer; top-level averaged only over scored
    rows = {u["file"]: u for u in report.utterances}
    assert "wer" in rows["a.wav"]
    assert "wer" not in rows["b.wav"]
    assert rows["a.wav"]["hyp_text"]
    assert rows["b.wav"]["hyp_text"]
    assert report.metrics.get("rtf") is not None
    man = json.loads((out / "mp3-playlist.json").read_text(encoding="utf-8"))
    assert [x["file"] for x in man] == ["a.wav", "b.wav"]


def test_offline_mp3_dir_no_invented_wer(tmp_path: Path) -> None:
    d = tmp_path / "audio"
    d.mkdir()
    _write_tone_wav(d / "only.wav", seconds=0.3)
    asr = MagicMock()
    asr.transcribe.return_value = "раз два"
    report, code = run_offline_mp3_dir(
        mp3_dir=d,
        asr=asr,
        asr_profile="balanced",
        asr_engine_name="mock",
        out_dir=tmp_path / "out2",
    )
    assert code == 0
    assert report.metrics.get("wer") is None
    assert report.metrics.get("cer") is None
    assert "wer" not in report.utterances[0]


def test_offline_missing_dir_exit_2(tmp_path: Path) -> None:
    report, code = run_offline_mp3_dir(
        mp3_dir=tmp_path / "missing",
        asr=MagicMock(),
        asr_profile="balanced",
        asr_engine_name="mock",
        out_dir=tmp_path / "out",
    )
    assert code == 2
    assert report.pass_ is False
    assert any("не найдена" in x or "infra" in x for x in report.failed_checks)


def test_resolve_absolute_path_as_is(tmp_path: Path) -> None:
    target = tmp_path / "abs_audio"
    target.mkdir()
    got = resolve_mp3_dir_setting(target, env={}, app_home=tmp_path / "other_home")
    assert got == target.resolve()


def test_ensure_wav_uses_pyav_without_ffmpeg(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import shutil

    monkeypatch.setattr(shutil, "which", lambda _name: None)
    mp3 = _write_tone_mp3_via_pyav(tmp_path / "speech.mp3", seconds=0.4)
    out = ensure_wav_for_asr(mp3, out_dir=tmp_path / "wavs")
    assert out.is_file()
    assert out.suffix.lower() == ".wav"
    assert out.stat().st_size > 44


def test_offline_real_mp3_via_pyav_no_ffmpeg(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import shutil

    monkeypatch.setattr(shutil, "which", lambda _name: None)
    d = tmp_path / "audio"
    d.mkdir()
    _write_tone_mp3_via_pyav(d / "1.mp3", seconds=0.35)
    _write_tone_mp3_via_pyav(d / "2.mp3", seconds=0.35)
    asr = MagicMock()
    asr.transcribe.return_value = "распознанный текст"
    report, code = run_offline_mp3_dir(
        mp3_dir=d,
        asr=asr,
        asr_profile="balanced",
        asr_engine_name="mock",
        out_dir=tmp_path / "out",
    )
    assert code == 0
    assert report.pass_
    assert all((u.get("hyp_text") or "").strip() for u in report.utterances)
    assert all(not u.get("error") for u in report.utterances)
    assert asr.transcribe.call_count == 2


def test_ensure_wav_russian_error_without_pyav_and_ffmpeg(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import jazz_scribe.selftest.mp3_dir as md

    monkeypatch.setattr(md, "_decode_to_wav_pyav", lambda *_a, **_k: "модуль av не установлен")
    monkeypatch.setattr(md, "_decode_to_wav_ffmpeg", lambda *_a, **_k: "не найден в PATH")
    mp3 = tmp_path / "x.mp3"
    mp3.write_bytes(b"\xff\xfb\x90\x00" + b"\x00" * 200)
    with pytest.raises(Mp3DirError) as ei:
        ensure_wav_for_asr(mp3, out_dir=tmp_path / "out")
    assert "не декодирован" in ei.value.message or "PyAV" in ei.value.message
    assert "ffmpeg" in ei.value.message.lower() or "ffmpeg" in ei.value.hint.lower()


def test_offline_reports_decode_error_per_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import jazz_scribe.selftest.mp3_dir as md

    d = tmp_path / "audio"
    d.mkdir()
    (d / "bad.mp3").write_bytes(b"\xff\xfb\x90\x00" + b"\x00" * 200)

    def _boom(src: Path, *, out_dir: Path) -> Path:  # noqa: ARG001
        raise Mp3DirError(
            f"MP3 не декодирован ({src.name}): нет PyAV/ffmpeg",
            hint="модуль av не установлен; ffmpeg: не найден в PATH",
        )

    monkeypatch.setattr(md, "ensure_wav_for_asr", _boom)
    report, code = run_offline_mp3_dir(
        mp3_dir=d,
        asr=MagicMock(),
        asr_profile="balanced",
        asr_engine_name="mock",
        out_dir=tmp_path / "out",
    )
    assert code == 2
    assert report.pass_ is False
    assert report.utterances
    row = report.utterances[0]
    assert row.get("hyp_text") == ""
    assert row.get("error")
    assert "не декодирован" in row["error"]
    assert any("infra:" in x for x in report.failed_checks)


def test_live_hypotheses_records_decode_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import jazz_scribe.selftest.mp3_dir as md
    from jazz_scribe.selftest import live as live_mod

    item = Mp3Item(
        id="1",
        path=tmp_path / "1.mp3",
        speaker="speaker_a",
        display_name=SPEAKER_DISPLAY_NAME,
        duration_s=1.0,
    )
    (tmp_path / "1.mp3").write_bytes(b"x")
    playlist = Mp3Playlist(dir=tmp_path, items=(item,))
    capture = tmp_path / "cap.wav"
    _write_tone_wav(capture, seconds=0.2)

    def _boom(src: Path, *, out_dir: Path) -> Path:  # noqa: ARG001
        raise Mp3DirError(
            f"MP3 не декодирован ({src.name}): нет PyAV/ffmpeg",
            hint="нет декодера",
        )

    # hypotheses_from_mp3_capture imports ensure_wav_for_asr from mp3_dir.
    monkeypatch.setattr(md, "ensure_wav_for_asr", _boom)

    rows, _full = live_mod.hypotheses_from_mp3_capture(
        playlist=playlist,
        capture_wav=capture,
        markers=[],
        asr=MagicMock(transcribe=MagicMock(return_value="")),
        out_dir=tmp_path / "out",
    )
    assert len(rows) == 1
    assert rows[0].get("hyp_text") == ""
    assert rows[0].get("error")
    assert "не декодирован" in rows[0]["error"]
    assert rows[0].get("note")
