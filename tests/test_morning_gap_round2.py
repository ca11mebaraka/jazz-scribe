"""Second-round gaps for the 7 Dec conferences.

Empty and corrupt wavs, silence, the 25 s longform boundary, a LATEST
pointer conflict, a stale Whisper cache, a broken config, a profile
change after leave, and two sessions on a Cyrillic path.
"""

from __future__ import annotations

import struct
import subprocess
import sys
import threading
import urllib.error
import wave
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from jazz_scribe.asr.config import AsrConfig
from jazz_scribe.asr.factory import build_asr_engine
from jazz_scribe.asr.gigaam_engine import (
    _LONGFORM_SAMPLES,
    GigaAMEngine,
    load_wav_for_gigaam,
    plan_longform_windows,
    read_wav_pcm16_mono,
)
from jazz_scribe.asr.glossary_packs import GlossaryValidationError, load_pack_file
from jazz_scribe.asr.language_router import LanguageRoutingAsrEngine
from jazz_scribe.asr.mock import MockAsrEngine
from jazz_scribe.asr.whisper_store import (
    _clear_legacy_hf_cache_stubs,
    ensure_whisper_model_dir,
    missing_model_files,
    model_local_dir,
    resolve_hf_repo_id,
)
from jazz_scribe.llm.providers.http_util import post_json
from jazz_scribe.meeting_store import MeetingStore
from jazz_scribe.pipeline import MeetingPipeline
from jazz_scribe.segmenter import AudioSegment
from jazz_scribe.session_id import (
    read_latest_pointer,
    resolve_meeting_id,
    sanitize_meeting_folder_name,
    write_latest_pointer,
)
from jazz_scribe.settings import _read_toml, log_level
from jazz_scribe.types import TranscriptSegment


class _FakeTensor:
    def __init__(self, values: list[float], dtype: object) -> None:
        self.values = list(values)
        self.dtype = dtype

    def clone(self) -> _FakeTensor:
        return _FakeTensor(self.values, self.dtype)

    def to(self, dtype: object = None, **_kwargs: object) -> _FakeTensor:
        return _FakeTensor(self.values, dtype)

    def __truediv__(self, other: float) -> _FakeTensor:
        return _FakeTensor([v / other for v in self.values], "float32")

    def __len__(self) -> int:
        return len(self.values)


class _FakeTorch:
    int16 = "int16"
    float32 = "float32"

    @staticmethod
    def tensor(data: object, dtype: object = None) -> _FakeTensor:
        return _FakeTensor([int(x) for x in data], dtype)  # type: ignore[arg-type]

    @staticmethod
    def empty(n: int, dtype: object = None) -> _FakeTensor:
        return _FakeTensor([0] * int(n), dtype)


def _forbid_audio_bins(monkeypatch: pytest.MonkeyPatch) -> None:
    def blocked(*_a: object, **_k: object) -> None:
        raise AssertionError("ffmpeg/sox must not run")

    for name in ("run", "Popen", "call", "check_call", "check_output"):
        monkeypatch.setattr(subprocess, name, blocked)


def _write_pcm(path: Path, pcm: bytes, rate: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm)


def _segment(text: str, pid: str) -> TranscriptSegment:
    return TranscriptSegment(
        ts_start="2026-12-07T07:00:00Z",
        ts_end="2026-12-07T07:00:01Z",
        participant_id=pid,
        participant_name="Анна",
        text=text,
        engine="mock",
        model="gap",
    )


def _write_pack(model_dir: Path, *, model_bin: bytes = b"fake-weights") -> None:
    model_dir.mkdir(parents=True, exist_ok=True)
    (model_dir / "model.bin").write_bytes(model_bin)
    (model_dir / "config.json").write_text("{}", encoding="utf-8")
    (model_dir / "tokenizer.json").write_text("{}", encoding="utf-8")
    (model_dir / "vocabulary.txt").write_text("а\n", encoding="utf-8")


def test_empty_and_corrupt_wav_do_not_spawn_ffmpeg(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _forbid_audio_bins(monkeypatch)
    folder = tmp_path / "Документы Jazz"
    empty = folder / "пусто.wav"
    empty.parent.mkdir()
    empty.write_bytes(b"")
    with pytest.raises(OSError):
        read_wav_pcm16_mono(str(empty))

    junk = folder / "битый.wav"
    junk.write_bytes(b"RIFF not really a wave")
    with pytest.raises(OSError):
        read_wav_pcm16_mono(str(junk))


def test_silence_and_header_only_wav(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _forbid_audio_bins(monkeypatch)
    monkeypatch.setitem(sys.modules, "torch", _FakeTorch())
    path = tmp_path / "тишина.wav"
    pcm = struct.pack("<h", 0) * 160
    _write_pcm(path, pcm, 16000)
    got, rate = read_wav_pcm16_mono(str(path))
    assert rate == 16000
    assert got == pcm
    tensor = load_wav_for_gigaam(str(path))
    assert tensor.values == [0.0] * 160

    header_only = tmp_path / "ноль.wav"
    _write_pcm(header_only, b"", 16000)
    raw, rate = read_wav_pcm16_mono(str(header_only))
    assert rate == 16000
    assert raw == b""
    empty_tensor = load_wav_for_gigaam(str(header_only))
    assert empty_tensor.values == []


def test_longform_boundary_is_exclusive(monkeypatch: pytest.MonkeyPatch) -> None:
    """Exactly 25 s stays one window; one extra sample is chunked."""
    monkeypatch.setitem(sys.modules, "torch", _FakeTorch())
    calls: list[int] = []

    def transcribe(path: str) -> str:
        wav = load_wav_for_gigaam(path)
        calls.append(len(wav.values))
        return "да"

    eng = GigaAMEngine.__new__(GigaAMEngine)
    eng._model = MagicMock()
    eng._model.transcribe.side_effect = transcribe
    eng._chunk_s = 20.0
    eng._overlap_s = 0.5
    eng._pause_snap_s = 0.0

    from jazz_scribe.segmenter import AudioSegment

    one = struct.pack("<h", 1000) * _LONGFORM_SAMPLES
    eng.transcribe(
        AudioSegment("p", 0, 1, 16000, one),
    )
    assert calls == [_LONGFORM_SAMPLES]
    calls.clear()
    over = struct.pack("<h", 1000) * (_LONGFORM_SAMPLES + 1)
    eng.transcribe(AudioSegment("p", 0, 1, 16000, over))
    assert len(calls) >= 2
    assert all(n <= _LONGFORM_SAMPLES for n in calls)


def test_three_hour_plan_never_exceeds_gigaam_window() -> None:
    rate = 16_000
    n_samples = 3 * 3600 * rate
    windows = plan_longform_windows(
        n_samples,
        rate,
        chunk_s=20.0,
        overlap_s=0.5,
        pause_snap_s=0.0,
    )
    assert len(windows) > 500
    assert windows[0][0] == 0
    assert windows[-1][1] == n_samples
    assert all(end > start for start, end in windows)
    pairs = zip(windows, windows[1:], strict=False)
    assert all(nxt[0] <= prev[1] for prev, nxt in pairs)
    assert all(end - start <= _LONGFORM_SAMPLES for start, end in windows)


def test_latest_empty_whitespace_and_directory_conflict(tmp_path: Path) -> None:
    root = tmp_path / "Документы Jazz"
    root.mkdir()
    assert read_latest_pointer(root) is None
    (root / "LATEST").write_text("   \n", encoding="utf-8")
    assert read_latest_pointer(root) is None

    occupied = root / "LATEST"
    occupied.unlink()
    occupied.mkdir()
    (occupied / "заметка.txt").write_text("не стирать", encoding="utf-8")
    # Linux: IsADirectoryError. Windows: PermissionError. Either way the
    # directory and the file inside it must stay.
    with pytest.raises((IsADirectoryError, PermissionError)):
        write_latest_pointer(root, "сессия")
    assert (occupied / "заметка.txt").read_text(encoding="utf-8") == "не стирать"


def test_latest_last_writer_wins_and_cyrillic_id(tmp_path: Path) -> None:
    root = tmp_path / "meetings"
    write_latest_pointer(root, "первая")
    write_latest_pointer(root, "вторая сессия")
    assert read_latest_pointer(root) == "вторая сессия"

    ids = ("сессия-а", "сессия-б")
    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def _write(mid: str) -> None:
        try:
            barrier.wait()
            write_latest_pointer(root, mid)
        except BaseException as exc:  # noqa: BLE001 — surface the thread failure
            errors.append(exc)

    threads = [threading.Thread(target=_write, args=(mid,)) for mid in ids]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    got = read_latest_pointer(root)
    assert got in ids
    assert "\n" not in (got or "")

    name = sanitize_meeting_folder_name("  Встреча 1/черновик  ")
    assert name == "Встреча 1-черновик"
    assert resolve_meeting_id("Встреча 1") == "Встреча 1"
    assert sanitize_meeting_folder_name("CON") == "meeting"


def test_stale_whisper_cache_and_zero_byte_weights(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "Документы Jazz" / "models"
    repo = resolve_hf_repo_id("small")
    stub = root / ("models--" + repo.replace("/", "--"))
    (stub / "snapshots").mkdir(parents=True)
    (stub / "snapshots" / "model.bin").write_bytes(b"weights")
    _clear_legacy_hf_cache_stubs(root, repo)
    assert (stub / "snapshots" / "model.bin").read_bytes() == b"weights"
    (stub / "snapshots" / "model.bin").write_bytes(b"")
    _clear_legacy_hf_cache_stubs(root, repo)
    assert not stub.exists()

    model_dir = model_local_dir(root, "small")
    _write_pack(model_dir, model_bin=b"")
    assert "model.bin" in missing_model_files(model_dir)
    dead = root / ("models--" + repo.replace("/", "--")) / "snapshots" / "dead"
    dead.mkdir(parents=True)
    (dead / "config.json").write_text("{}", encoding="utf-8")

    def fake_snapshot(repo_id: str, local_dir: Path, *, token: str | None) -> str:
        assert repo_id == repo
        assert token == "hf-canary-do-not-print"
        _write_pack(Path(local_dir))
        return str(local_dir)

    monkeypatch.setattr(
        "jazz_scribe.asr.whisper_store._snapshot_download",
        fake_snapshot,
    )
    monkeypatch.setenv("HF_TOKEN", "hf-canary-do-not-print")
    monkeypatch.delenv("HF_API_KEY", raising=False)
    out = ensure_whisper_model_dir("small", root)
    text = capsys.readouterr().out
    assert out == model_dir
    assert not dead.exists()
    assert (model_dir / "model.bin").stat().st_size > 0
    assert "hf-canary-do-not-print" not in text
    assert "incomplete" in text


def test_whisper_download_failure_hides_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("jazz_scribe.asr.whisper_store.time.sleep", lambda *_a, **_k: None)

    def boom(*_a: object, **_k: object) -> str:
        raise RuntimeError("auth rejected hf-canary-do-not-print")

    monkeypatch.setattr("jazz_scribe.asr.whisper_store._snapshot_download", boom)
    monkeypatch.setenv("HF_TOKEN", "hf-canary-do-not-print")
    with pytest.raises(RuntimeError, match="auth rejected") as caught:
        ensure_whisper_model_dir("small", tmp_path / "cache")
    captured = capsys.readouterr()
    blob = captured.out + captured.err + str(caught.value)
    assert "hf-canary-do-not-print" not in blob
    assert "***" in blob
    assert caught.value.__cause__ is None


def test_broken_toml_on_cyrillic_path_falls_back(tmp_path: Path) -> None:
    home = tmp_path / "Документы Jazz"
    cfg = home / "config"
    cfg.mkdir(parents=True)
    broken = cfg / "jazz-scribe.toml"
    broken.write_bytes("logging = 'DEBUG'\n".encode("utf-16"))
    assert _read_toml(broken) == {}
    got = log_level(app_home=home, environ={})
    assert got.value == "INFO"
    assert got.source == "default"

    broken.write_text("[logging]\nlevel = \"DEBUG\"\n", encoding="utf-8")
    got = log_level(app_home=home, environ={})
    assert got.value == "DEBUG"
    assert got.source == "toml"


def test_toml_non_dict_is_ignored(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "jazz-scribe.toml"
    path.write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(
        "jazz_scribe.settings.tomllib.loads",
        lambda _text: ["not", "a", "table"],
    )
    assert _read_toml(path) == {}


def test_no_profile_switch_after_leave(tmp_path: Path) -> None:
    store = MeetingStore(tmp_path, "после-выхода")
    asr = build_asr_engine(AsrConfig(engine="mock", profile="quality"))
    pipe = MeetingPipeline(
        store,
        asr,
        window_seconds=1.0,
        asr_profile="quality",
        async_asr=False,
        lag_downgrade_seconds=0.0,
    )
    pipe.recording_state = "left"
    pipe.note_queue_lag(25.0)
    assert pipe.asr_profile == "quality"
    events = store.events_path.read_text(encoding="utf-8") if store.events_path.exists() else ""
    assert "asr_profile_changed" not in events


def test_reopen_after_crash_keeps_lines(tmp_path: Path) -> None:
    root = tmp_path / "Документы Jazz"
    first = MeetingStore(root, "сессия А")
    first.append_transcript_segment(_segment("до падения", "a"))
    # New process: same folder, corrupt line in the middle, then another line.
    raw = first.transcript_jsonl_path.read_text(encoding="utf-8")
    first.transcript_jsonl_path.write_text(raw + "{truncated\n", encoding="utf-8")
    second = MeetingStore(root, "сессия А")
    second.append_transcript_segment(_segment("после падения", "a"))
    texts = [row.get("text") for row in second.read_transcript_segments()]
    assert texts == ["до падения", "после падения"]


def test_parallel_sessions_do_not_share_transcript(tmp_path: Path) -> None:
    root = tmp_path / "Документы Jazz"
    left = MeetingStore(root, "сессия А")
    right = MeetingStore(root, "сессия Б")
    left.append_transcript_segment(_segment("только а", "a"))
    right.append_transcript_segment(_segment("только б", "b"))
    left_text = left.transcript_jsonl_path.read_text(encoding="utf-8")
    right_text = right.transcript_jsonl_path.read_text(encoding="utf-8")
    assert "только а" in left_text and "только б" not in left_text
    assert "только б" in right_text and "только а" not in right_text
    assert left.path != right.path


class _HttpBody:
    def __init__(self, raw: bytes, status: int = 200) -> None:
        self._raw = raw
        self.status = status

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> _HttpBody:
        return self

    def __exit__(self, *_exc: object) -> bool:
        return False


def test_engine_switches_mid_meeting() -> None:
    ru = MockAsrEngine(phrases={"*": ["привет"]})
    en = MockAsrEngine(phrases={"*": ["hello"]})
    ru.name = "gigaam"
    en.name = "faster_whisper"
    router = LanguageRoutingAsrEngine(ru_engine=ru, en_engine=en, default_language="ru")
    pcm = b"\x00\x01" * 800
    seg = AudioSegment("Анна", 0, 1, 16_000, pcm)
    assert router.transcribe(seg) == "привет"
    assert router.last_engine_name == "gigaam"
    router.set_participant_language("Анна", "en")
    assert router.transcribe(seg) == "hello"
    assert router.last_engine_name == "faster_whisper"
    assert router.model == "fixture-v1"


def test_llm_http_returns_after_drop(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(
        "jazz_scribe.llm.providers.http_util.time.sleep",
        lambda *_a, **_k: None,
    )
    state = {"n": 0}

    def fake(_req: object, timeout: float = 0) -> _HttpBody:
        state["n"] += 1
        if state["n"] == 1:
            raise urllib.error.URLError("network down")
        return _HttpBody(b'{"text": "ok"}')

    monkeypatch.setattr("jazz_scribe.llm.providers.http_util.urllib.request.urlopen", fake)
    caplog.set_level("INFO", logger="jazz_scribe.llm.http")
    out = post_json(
        "http://llm.local/v1",
        {"prompt": "секретный текст"},
        headers={"Authorization": "Bearer secret-canary"},
        retries=2,
        backoff_seconds=0,
        provider="ollama",
        model="m",
    )
    assert out == {"text": "ok"}
    assert state["n"] == 2
    blob = caplog.text
    assert "secret-canary" not in blob
    assert "секретный текст" not in blob
    assert "unreachable" in blob


def test_llm_http_404_is_not_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "jazz_scribe.llm.providers.http_util.time.sleep",
        lambda *_a, **_k: None,
    )
    state = {"n": 0}

    def fake(_req: object, timeout: float = 0) -> _HttpBody:
        state["n"] += 1
        raise urllib.error.HTTPError("http://llm.local/missing", 404, "no", hdrs=None, fp=None)

    monkeypatch.setattr("jazz_scribe.llm.providers.http_util.urllib.request.urlopen", fake)
    with pytest.raises(RuntimeError, match="LLM HTTP 404"):
        post_json("http://llm.local/missing", {"a": 1}, retries=4, backoff_seconds=0)
    assert state["n"] == 1


def test_broken_glossary_on_cyrillic_path(tmp_path: Path) -> None:
    path = tmp_path / "Документы Jazz" / "глоссарий команды.toml"
    path.parent.mkdir(parents=True)
    path.write_bytes("[glossary]\n".encode("utf-16"))
    soft = load_pack_file(path, soft=True)
    assert soft.entries == []
    with pytest.raises(GlossaryValidationError, match="не удалось прочитать"):
        load_pack_file(path, soft=False)
    path.write_text('[glossary]\n"джига" = "GigaAM"\n', encoding="utf-8")
    pack = load_pack_file(path, soft=False)
    assert any(e.canon == "GigaAM" for e in pack.entries)
