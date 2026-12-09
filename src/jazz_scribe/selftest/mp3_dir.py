"""Selftest from a user folder of audio files (no corpus / TTS).

Env: ``JAZZ_SELFTEST_MP3_DIR``. CLI: ``--mp3-dir`` (wins over env).
Relative paths resolve against ``JAZZ_SCRIBE_HOME`` / app home.
"""

from __future__ import annotations

import os
import re
import struct
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from jazz_scribe.selftest.roles import SPEAKER_DISPLAY_NAME

# Product set: .mp3 required in the allow-list; others are optional formats.
AUDIO_EXTENSIONS = frozenset({".mp3", ".wav", ".m4a", ".ogg", ".flac", ".opus"})
ENV_MP3_DIR = "JAZZ_SELFTEST_MP3_DIR"

# Upper-bound bitrate floor for unknown codecs (bits/s): larger duration → safer timeout.
_UNKNOWN_BITRATE_FLOOR = 32_000

_NAT_SPLIT = re.compile(r"(\d+)")


class Mp3DirError(Exception):
    """Operator-facing Russian error (no traceback unless --debug)."""

    def __init__(self, message: str, *, hint: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint

    def format(self) -> str:
        if self.hint:
            return f"{self.message}\n  → {self.hint}"
        return self.message


@dataclass(frozen=True)
class Mp3Item:
    """One playlist entry from the user folder."""

    id: str
    path: Path
    speaker: str
    display_name: str
    duration_s: float
    pause_ms_after: int = 300
    ref_text: str | None = None  # optional sidecar .txt


@dataclass(frozen=True)
class Mp3Playlist:
    dir: Path
    items: tuple[Mp3Item, ...]

    @property
    def id(self) -> str:
        return f"mp3_dir:{self.dir.name}"

    def total_duration_s(self) -> float:
        return sum(i.duration_s for i in self.items) + sum(
            max(0, i.pause_ms_after) / 1000.0 for i in self.items
        )


def natural_sort_key(name: str) -> tuple:
    """Ordinal natural sort: ``2.mp3`` before ``10.mp3`` (not locale)."""
    parts = _NAT_SPLIT.split(name)
    key: list = []
    for part in parts:
        if not part:
            continue
        if part.isdigit():
            key.append((0, int(part)))
        else:
            key.append((1, part.casefold()))
    return tuple(key)


def resolve_mp3_dir_setting(
    cli_path: Path | str | None = None,
    *,
    env: dict[str, str] | None = None,
    app_home: Path | None = None,
) -> Path | None:
    """Return resolved directory or None when unset (corpus mode).

    Priority: CLI ``cli_path`` > env ``JAZZ_SELFTEST_MP3_DIR``.
    Relative paths: under app home / ``JAZZ_SCRIBE_HOME``.
    Does not check existence (call ``load_mp3_playlist`` for that).
    """
    raw: str | None = None
    if cli_path is not None and str(cli_path).strip():
        raw = str(cli_path).strip()
    else:
        environ = env if env is not None else os.environ
        raw = (environ.get(ENV_MP3_DIR) or "").strip() or None
    if not raw:
        return None
    return _resolve_user_dir(raw, app_home=app_home)


def _resolve_user_dir(raw: str, *, app_home: Path | None) -> Path:
    from jazz_scribe.self_check import resolve_app_home

    home = resolve_app_home(app_home)
    p = Path(raw)
    # Expand user (~) but keep relative against install root.
    if raw.startswith("~"):
        p = Path(os.path.expanduser(raw))
    if not p.is_absolute():
        p = home / p
    # Resolve symlinks; path traversal in the string collapses here.
    try:
        return p.resolve(strict=False)
    except OSError as exc:
        raise Mp3DirError(
            f"Не удалось разрешить путь папки самотеста: {raw}",
            hint=str(exc),
        ) from None


def _is_direct_child(directory: Path, candidate: Path) -> bool:
    """Reject path traversal / symlink escape outside ``directory``."""
    try:
        dir_r = directory.resolve()
        file_r = candidate.resolve()
    except OSError:
        return False
    try:
        return file_r.parent == dir_r and file_r.is_file()
    except OSError:
        return False


def list_audio_files(directory: Path) -> list[Path]:
    """Direct children with allowed extensions, natural-sorted by name."""
    if not directory.exists():
        raise Mp3DirError(
            f"Папка самотеста не найдена: {directory}",
            hint="Проверьте JAZZ_SELFTEST_MP3_DIR / --mp3-dir и права доступа.",
        )
    if not directory.is_dir():
        raise Mp3DirError(
            f"Путь самотеста не является папкой: {directory}",
            hint="Укажите каталог с аудиофайлами, не файл.",
        )
    found: list[Path] = []
    try:
        children = list(directory.iterdir())
    except OSError as exc:
        raise Mp3DirError(
            f"Не удалось прочитать папку самотеста: {directory}",
            hint=str(exc),
        ) from None
    for child in children:
        if not child.is_file() and not child.is_symlink():
            continue
        if child.suffix.lower() not in AUDIO_EXTENSIONS:
            continue
        if not _is_direct_child(directory, child):
            continue
        found.append(child.resolve())
    found.sort(key=lambda p: natural_sort_key(p.name))
    if not found:
        raise Mp3DirError(
            f"Папка самотеста пуста: {directory}",
            hint=(
                "Положите файлы .mp3 / .wav / .m4a / .ogg / .flac / .opus "
                "прямо в эту папку (без вложенных каталогов)."
            ),
        )
    return found


def sidecar_ref_text(audio_path: Path) -> str | None:
    """Optional ``stem.txt`` next to the audio file (UTF-8)."""
    txt = audio_path.with_suffix(".txt")
    if not _is_direct_child(audio_path.parent, txt):
        return None
    if not txt.is_file():
        return None
    try:
        text = txt.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return text or None


def estimate_audio_duration_seconds(path: Path) -> float:
    """Best-effort duration without new dependencies.

    WAV via stdlib wave; MP3 via Xing/Info/VBRI or CBR; FLAC STREAMINFO;
    else size / 32kbps upper bound (safe for live timeout).
    """
    suffix = path.suffix.lower()
    try:
        if suffix == ".wav":
            return _wav_duration(path)
        if suffix == ".mp3":
            return _mp3_duration(path)
        if suffix == ".flac":
            return _flac_duration(path)
    except Exception:  # noqa: BLE001 — fall through to size bound
        pass
    # Optional ffmpeg probe when already on PATH (not a product dependency).
    probed = _ffmpeg_duration(path)
    if probed is not None and probed > 0:
        return probed
    return _size_upper_bound_seconds(path)


def _wav_duration(path: Path) -> float:
    from jazz_scribe.selftest.tts import wav_duration_seconds

    return float(wav_duration_seconds(path))


def _size_upper_bound_seconds(path: Path) -> float:
    try:
        size = path.stat().st_size
    except OSError:
        return 60.0
    # Conservative: assume low bitrate → longer estimate → safer timeout.
    return max(1.0, (size * 8.0) / float(_UNKNOWN_BITRATE_FLOOR))


def _ffmpeg_duration(path: Path) -> float | None:
    import json
    import shutil
    import subprocess

    if not shutil.which("ffprobe") and not shutil.which("ffmpeg"):
        return None
    exe = shutil.which("ffprobe") or shutil.which("ffmpeg")
    if not exe:
        return None
    # ffprobe JSON; ffmpeg -i parses stderr Duration= as fallback.
    if Path(exe).name.lower().startswith("ffprobe"):
        try:
            proc = subprocess.run(
                [
                    exe,
                    "-v",
                    "quiet",
                    "-print_format",
                    "json",
                    "-show_format",
                    str(path),
                ],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        if proc.returncode != 0 or not proc.stdout.strip():
            return None
        try:
            data = json.loads(proc.stdout)
            dur = float((data.get("format") or {}).get("duration") or 0)
            return dur if dur > 0 else None
        except (json.JSONDecodeError, TypeError, ValueError):
            return None
    return None


def _skip_id3v2(data: bytes) -> int:
    if len(data) < 10 or data[0:3] != b"ID3":
        return 0
    # synchsafe size
    size = (
        ((data[6] & 0x7F) << 21)
        | ((data[7] & 0x7F) << 14)
        | ((data[8] & 0x7F) << 7)
        | (data[9] & 0x7F)
    )
    return 10 + size


def _mp3_frame_header_ok(h: int) -> bool:
    if (h >> 21) & 0x7FF != 0x7FF:
        return False
    version = (h >> 19) & 0x3
    layer = (h >> 17) & 0x3
    bitrate_idx = (h >> 12) & 0xF
    sr_idx = (h >> 10) & 0x3
    if version == 1 or layer == 0 or bitrate_idx in (0, 15) or sr_idx == 3:
        return False
    return True


_BITRATE_V1_L3 = [
    0,
    32,
    40,
    48,
    56,
    64,
    80,
    96,
    112,
    128,
    160,
    192,
    224,
    256,
    320,
    0,
]
_BITRATE_V2_L3 = [
    0,
    8,
    16,
    24,
    32,
    40,
    48,
    56,
    64,
    80,
    96,
    112,
    128,
    144,
    160,
    0,
]
_SR_V1 = [44100, 48000, 32000]
_SR_V2 = [22050, 24000, 16000]
_SR_V25 = [11025, 12000, 8000]


def _mpeg_params(h: int) -> tuple[int, int, int, int] | None:
    """Return (bitrate_bps, sample_rate, samples_per_frame, frame_length) or None."""
    if not _mp3_frame_header_ok(h):
        return None
    version = (h >> 19) & 0x3  # 3=v1, 2=v2, 0=v2.5
    layer = (h >> 17) & 0x3  # 1=layer3
    bitrate_idx = (h >> 12) & 0xF
    sr_idx = (h >> 10) & 0x3
    padding = (h >> 9) & 0x1
    if layer != 1:  # only Layer III
        return None
    if version == 3:
        br = _BITRATE_V1_L3[bitrate_idx] * 1000
        sr = _SR_V1[sr_idx]
        spf = 1152
    elif version == 2:
        br = _BITRATE_V2_L3[bitrate_idx] * 1000
        sr = _SR_V2[sr_idx]
        spf = 576
    else:  # version == 0 → MPEG2.5
        br = _BITRATE_V2_L3[bitrate_idx] * 1000
        sr = _SR_V25[sr_idx]
        spf = 576
    if br <= 0 or sr <= 0:
        return None
    # Frame length in bytes (Layer III).
    if version == 3:
        fl = (144 * br) // sr + padding
    else:
        fl = (72 * br) // sr + padding
    if fl < 1:
        return None
    return br, sr, spf, fl


def _mp3_duration(path: Path) -> float:
    data = path.read_bytes()
    if len(data) < 4:
        return _size_upper_bound_seconds(path)
    off = _skip_id3v2(data)
    # Find first frame.
    i = off
    first: tuple[int, int, int, int] | None = None
    while i + 4 <= len(data):
        if data[i] != 0xFF or (data[i + 1] & 0xE0) != 0xE0:
            i += 1
            continue
        h = struct.unpack_from(">I", data, i)[0]
        params = _mpeg_params(h)
        if params is None:
            i += 1
            continue
        first = params
        break
    if first is None:
        return _size_upper_bound_seconds(path)
    br, sr, spf, _fl = first
    hdr = struct.unpack_from(">I", data, i)[0]
    version = (hdr >> 19) & 0x3
    channel = (hdr >> 6) & 0x3
    if version == 3:  # MPEG1
        side = 17 if channel == 3 else 32
    else:
        side = 9 if channel == 3 else 17
    xing_off = i + 4 + side
    if xing_off + 12 <= len(data):
        tag = data[xing_off : xing_off + 4]
        if tag in (b"Xing", b"Info"):
            flags = struct.unpack_from(">I", data, xing_off + 4)[0]
            pos = xing_off + 8
            if flags & 0x1 and pos + 4 <= len(data):
                frames = struct.unpack_from(">I", data, pos)[0]
                if frames > 0:
                    return float(frames * spf) / float(sr)
    # VBRI
    vbri_off = i + 4 + 32
    if vbri_off + 16 <= len(data) and data[vbri_off : vbri_off + 4] == b"VBRI":
        frames = struct.unpack_from(">I", data, vbri_off + 14)[0]
        if frames > 0:
            return float(frames * spf) / float(sr)
    # CBR fallback from first-frame bitrate + audio payload size.
    audio_bytes = max(0, len(data) - i)
    return max(0.05, (audio_bytes * 8.0) / float(br))


def _flac_duration(path: Path) -> float:
    data = path.read_bytes()[:1024]
    if len(data) < 42 or data[0:4] != b"fLaC":
        return _size_upper_bound_seconds(path)
    # STREAMINFO is first metadata block typically.
    # byte 4: last(1)+type(7); next 3 bytes length
    block = data[4:]
    if len(block) < 38:
        return _size_upper_bound_seconds(path)
    btype = block[0] & 0x7F
    length = (block[1] << 16) | (block[2] << 8) | block[3]
    if btype != 0 or length < 34:
        return _size_upper_bound_seconds(path)
    info = block[4 : 4 + length]
    # sample rate 20 bits at offset 10; total samples 36 bits at offset 13
    sr = (info[10] << 12) | (info[11] << 4) | ((info[12] & 0xF0) >> 4)
    total = (
        ((info[13] & 0x0F) << 32)
        | (info[14] << 24)
        | (info[15] << 16)
        | (info[16] << 8)
        | info[17]
    )
    if sr <= 0 or total <= 0:
        return _size_upper_bound_seconds(path)
    return float(total) / float(sr)


def load_mp3_playlist(
    directory: Path,
    *,
    pause_ms_after: int = 300,
) -> Mp3Playlist:
    """Scan folder → deterministic playlist with durations and optional refs."""
    files = list_audio_files(directory)
    items: list[Mp3Item] = []
    for path in files:
        dur = estimate_audio_duration_seconds(path)
        if dur <= 0:
            dur = _size_upper_bound_seconds(path)
        stem = path.stem
        items.append(
            Mp3Item(
                id=stem,
                path=path,
                speaker="speaker_a",
                display_name=SPEAKER_DISPLAY_NAME,
                duration_s=float(dur),
                pause_ms_after=int(pause_ms_after),
                ref_text=sidecar_ref_text(path),
            )
        )
    return Mp3Playlist(dir=directory.resolve(), items=tuple(items))


def estimate_mp3_playlist_ms(playlist: Mp3Playlist, *, prime_ms: int = 2500) -> int:
    """Wall-ish playlist length for live timeout (incl. prime silence)."""
    total = int(prime_ms)
    for item in playlist.items:
        total += int(round(item.duration_s * 1000.0))
        total += max(0, int(item.pause_ms_after))
    return total


def ensure_wav_for_asr(src: Path, *, out_dir: Path) -> Path:
    """Return a mono PCM16 WAV path for ASR.

    ``.wav`` used as-is (caller may still resample via engine). Other formats
    decode order: **PyAV** (portable ships ``av``) → ``ffmpeg`` in PATH →
    Russian ``Mp3DirError``. Lazy ``import av`` — no new dependencies.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    if src.suffix.lower() == ".wav":
        return src
    dst = out_dir / f"{src.stem}.asr.wav"
    pyav_err = _decode_to_wav_pyav(src, dst)
    if pyav_err is None and dst.is_file() and dst.stat().st_size > 44:
        return dst
    ffmpeg_err = _decode_to_wav_ffmpeg(src, dst)
    if ffmpeg_err is None and dst.is_file() and dst.stat().st_size > 44:
        return dst
    # Prefer the more specific failure message; both missing → no decoder.
    details: list[str] = []
    if pyav_err:
        details.append(f"PyAV: {pyav_err}")
    if ffmpeg_err:
        details.append(f"ffmpeg: {ffmpeg_err}")
    detail = "; ".join(details) if details else "нет PyAV и ffmpeg"
    raise Mp3DirError(
        f"MP3 не декодирован ({src.name}): нет PyAV/ffmpeg",
        hint=(
            f"{detail}. Portable zip 0.1.31+ включает PyAV (пакет av). "
            "Иначе положите .wav или добавьте ffmpeg в PATH. "
            "Live-публикация в комнату декодирует через Chromium отдельно."
        ),
    )


def _decode_to_wav_pyav(src: Path, dst: Path) -> str | None:
    """Decode any container audio → mono 16 kHz PCM16 WAV via PyAV.

    Returns ``None`` on success, else a short Russian/technical reason.
    """
    try:
        import av  # lazy: optional at import time; present in portable freeze
    except ImportError:
        return "модуль av не установлен"
    except Exception as exc:  # noqa: BLE001 — native DLL load failures
        return f"не удалось импортировать av ({type(exc).__name__}: {exc})"

    try:
        from jazz_scribe.audio_io import write_pcm16_wav

        chunks: list[bytes] = []
        with av.open(str(src)) as container:
            if not container.streams.audio:
                return "нет аудиопотока"
            stream = container.streams.audio[0]
            resampler = av.AudioResampler(format="s16", layout="mono", rate=16_000)
            for frame in container.decode(stream):
                for out in resampler.resample(frame):
                    chunks.append(bytes(out.planes[0]))
            for out in resampler.resample(None):
                chunks.append(bytes(out.planes[0]))
        pcm = b"".join(chunks)
        if len(pcm) < 2:
            return "пустой PCM после декодирования"
        write_pcm16_wav(dst, pcm, 16_000)
        return None
    except Exception as exc:  # noqa: BLE001 — corrupt file / codec gaps
        return f"{type(exc).__name__}: {exc}"


def _decode_to_wav_ffmpeg(src: Path, dst: Path) -> str | None:
    """Fallback decode via ffmpeg CLI. Returns None on success."""
    import shutil
    import subprocess

    if not shutil.which("ffmpeg"):
        return "не найден в PATH"
    try:
        proc = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(src),
                "-ac",
                "1",
                "-ar",
                "16000",
                "-sample_fmt",
                "s16",
                str(dst),
            ],
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return str(exc)
    if proc.returncode != 0 or not dst.is_file():
        err = (proc.stderr or proc.stdout or "").strip().splitlines()
        tail = err[-1] if err else "ffmpeg failed"
        return tail[:200]
    return None


def playlist_manifest(playlist: Mp3Playlist) -> list[dict]:
    """Stable dict rows for tests / report (no secrets)."""
    return [
        {
            "id": it.id,
            "file": it.path.name,
            "duration_s": round(it.duration_s, 3),
            "speaker": it.display_name,
            "has_ref": bool(it.ref_text),
        }
        for it in playlist.items
    ]


def iter_extension_names(names: Iterable[str]) -> list[str]:
    """Helper for tests: filter+sort names as the scanner would."""
    paths = [Path(n) for n in names if Path(n).suffix.lower() in AUDIO_EXTENSIONS]
    paths.sort(key=lambda p: natural_sort_key(p.name))
    return [p.name for p in paths]
