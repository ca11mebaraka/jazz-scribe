"""On-demand external ASR corpora (SOVA RuDevices and similar).

Audio lives under the app-home cache (never committed). The repo keeps only a
selection manifest (ids + sha256) and a thin fixtures JSON for refs/tiers/tags.
"""

from __future__ import annotations

import hashlib
import io
import json
import random
import re
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jazz_scribe.paths import resolve_app_home

SOVA_HF_REPO = "bond005/sova_rudevices"
SOVA_CORPUS_ID = "sova_rudevices"
SOVA_LICENSE = "CC-BY-4.0"
SOVA_DEFAULT_SEED = 20261205
# Core 80 matches the original seed sample; +80 stratified hard clips → 160.
SOVA_CORE_N = 80
SOVA_DEFAULT_N = 160
SOVA_MIN_DUR_S = 1.0
SOVA_MAX_DUR_S = 6.0
SOVA_LONG_MAX_DUR_S = 10.0
SOVA_MIN_WORDS = 2
SOVA_MAX_WORDS = 18
SOVA_LONG_MAX_WORDS = 40
# Expansion quotas (sum = SOVA_DEFAULT_N - SOVA_CORE_N).
SOVA_STRATA_QUOTAS: dict[str, int] = {
    "numbers": 20,
    "fast": 20,
    "noisy": 20,
    "long": 20,
}
# Energy CV above this ≈ upper-decile "busy"/noisy amplitude (measured on test-00000).
SOVA_NOISY_CV_MIN = 1.82
SOVA_FAST_WPS_MIN = 3.2
# First test parquet only (~2.9k rows) — deterministic + smaller download than full test.
SOVA_TEST_PARQUET = "data/test-00000-of-00002-e3baf0fee2116c5f.parquet"
SOVA_SPLIT = "test"
SOVA_TIER = 5
SOVA_TAGS = ("real", "sova", "rudevices", "conversational", "external")

_SPACE_RE = re.compile(r"\s+")
_NUMBER_RE = re.compile(
    r"\d|"
    r"\b(?:"
    r"ноль|один|одна|одно|два|две|три|четыре|пять|шесть|семь|восемь|девять|"
    r"десять|одиннадцать|двенадцать|тринадцать|четырнадцать|пятнадцать|"
    r"шестнадцать|семнадцать|восемнадцать|девятнадцать|"
    r"двадцать|тридцать|сорок|пятьдесят|шестьдесят|семьдесят|восемьдесят|"
    r"девяносто|сто|двести|триста|четыреста|пятьсот|шестьсот|семьсот|"
    r"восемьсот|девятьсот|тысяч[аиу]?"
    r")\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ExternalCorpusSpec:
    corpus_id: str
    hf_repo: str
    license: str
    tier: int
    tags: tuple[str, ...]
    seed: int
    n: int
    parquet_file: str
    split: str


SOVA_SPEC = ExternalCorpusSpec(
    corpus_id=SOVA_CORPUS_ID,
    hf_repo=SOVA_HF_REPO,
    license=SOVA_LICENSE,
    tier=SOVA_TIER,
    tags=SOVA_TAGS,
    seed=SOVA_DEFAULT_SEED,
    n=SOVA_DEFAULT_N,
    parquet_file=SOVA_TEST_PARQUET,
    split=SOVA_SPLIT,
)

EXTERNAL_CORPORA: dict[str, ExternalCorpusSpec] = {
    "sova": SOVA_SPEC,
    SOVA_CORPUS_ID: SOVA_SPEC,
}


def corpora_cache_root(app_home: Path | None = None) -> Path:
    root = resolve_app_home(app_home) / "corpora"
    root.mkdir(parents=True, exist_ok=True)
    return root


def corpus_cache_dir(corpus_id: str, app_home: Path | None = None) -> Path:
    path = corpora_cache_root(app_home) / corpus_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def external_audio_path_for(
    corpus_id: str,
    utterance_id: str,
    *,
    app_home: Path | None = None,
) -> Path | None:
    """Expected WAV path for a known external corpus utterance (may not exist yet)."""
    if corpus_id not in {s.corpus_id for s in EXTERNAL_CORPORA.values()}:
        return None
    return corpus_cache_dir(corpus_id, app_home) / "audio" / f"{utterance_id}.wav"


def default_manifest_path(repo_root: Path | None = None) -> Path:
    root = repo_root or Path(__file__).resolve().parents[3]
    return root / "evals" / "corpora" / SOVA_CORPUS_ID / "manifest.json"


def default_fixture_path(repo_root: Path | None = None) -> Path:
    root = repo_root or Path(__file__).resolve().parents[3]
    packaged = Path(__file__).resolve().parent / "fixtures" / f"{SOVA_CORPUS_ID}.json"
    if packaged.parent.is_dir():
        return packaged
    return root / "src" / "jazz_scribe" / "selftest" / "fixtures" / f"{SOVA_CORPUS_ID}.json"


def light_normalize_ref(text: str) -> str:
    """Collapse whitespace for stored refs; scoring still runs full normalize_text."""
    s = (text or "").replace("\u00a0", " ").strip()
    return _SPACE_RE.sub(" ", s)


def _wav_duration_s(wav_bytes: bytes) -> float:
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        if rate <= 0:
            return 0.0
        return float(frames) / float(rate)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _utterance_id(split: str, row_index: int) -> str:
    return f"sova_{split}_{row_index:05d}"


def _word_count(text: str) -> int:
    return len(light_normalize_ref(text).split())


def text_has_numbers(text: str) -> bool:
    """True when ref contains digits or common RU number/date words."""
    return bool(_NUMBER_RE.search(light_normalize_ref(text).casefold()))


def _pcm_energy_cv(wav_bytes: bytes) -> float:
    """Coefficient of variation of |PCM| amplitude (noise / dynamic speech proxy)."""
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            if wf.getsampwidth() != 2 or wf.getnchannels() < 1:
                return 0.0
            frames = wf.readframes(wf.getnframes())
    except Exception:  # noqa: BLE001 — corrupt row
        return 0.0
    if len(frames) < 4:
        return 0.0
    # Subsample int16 abs values (~200 probes) without numpy.
    step = max(2, (len(frames) // 2) // 200 * 2)
    vals: list[int] = []
    for i in range(0, len(frames) - 1, step):
        sample = int.from_bytes(frames[i : i + 2], "little", signed=True)
        vals.append(abs(sample))
    if not vals:
        return 0.0
    mean = sum(vals) / len(vals)
    if mean < 1.0:
        return 0.0
    var = sum((v - mean) ** 2 for v in vals) / len(vals)
    return (var**0.5) / mean


def _candidate_ok(
    text: str,
    duration_s: float,
    *,
    max_dur_s: float = SOVA_MAX_DUR_S,
    max_words: int = SOVA_MAX_WORDS,
) -> bool:
    if duration_s < SOVA_MIN_DUR_S or duration_s > max_dur_s:
        return False
    words = _word_count(text)
    if words < SOVA_MIN_WORDS or words > max_words:
        return False
    # Skip near-empty / single filler tokens after normalize.
    norm = light_normalize_ref(text)
    if len(norm) < 4:
        return False
    return True


def _entry_strata_tags(
    *,
    text: str,
    duration_s: float,
    energy_cv: float,
    core: bool,
) -> list[str]:
    tags = list(SOVA_TAGS)
    if core:
        tags.append("core")
    words = _word_count(text)
    wps = (words / duration_s) if duration_s > 0 else 0.0
    if text_has_numbers(text):
        tags.append("numbers")
    if wps >= SOVA_FAST_WPS_MIN:
        tags.append("fast")
    if energy_cv >= SOVA_NOISY_CV_MIN:
        tags.append("noisy")
    if duration_s > SOVA_MAX_DUR_S:
        tags.append("long")
    return tags


def load_manifest(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_fixture_from_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    entries = list(manifest.get("entries") or [])
    utterances = [
        {
            "id": str(e["id"]),
            "speaker": "speaker_a",
            "text": str(e["text"]),
            "pause_ms_after": 200,
            "tags": list(e.get("tags") or manifest.get("tags") or []),
            "tier": int(manifest.get("tier") or SOVA_TIER),
        }
        for e in entries
    ]
    n = len(utterances)
    core_n = int(manifest.get("core_n") or SOVA_CORE_N)
    return {
        "id": SOVA_CORPUS_ID,
        "language": "ru",
        "description": (
            "SOVA RuDevices — детерминированное стратифицированное подмножество "
            f"реальной русской речи (HF {SOVA_HF_REPO}, {SOVA_LICENSE}; "
            f"core={core_n}, n={n}); аудио в app-home cache, не в git"
        ),
        "tier": int(manifest.get("tier") or SOVA_TIER),
        "golden": False,
        "tags": list(manifest.get("tags") or list(SOVA_TAGS)),
        "max_wer": float(manifest.get("max_wer") or 0.55),
        "max_cer": float(manifest.get("max_cer") or 0.35),
        "speakers": {
            "speaker_a": {
                "display_name": "Диктор (SOVA)",
                "role": "speaker",
            }
        },
        "source": {
            "dataset": SOVA_HF_REPO,
            "license": SOVA_LICENSE,
            "split": manifest.get("split") or SOVA_SPLIT,
            "seed": manifest.get("seed"),
            "n": n,
            "core_n": core_n,
            "schema": manifest.get("schema"),
            "attribution": "SOVA.ai / Zubarev, Moskalets; redistributed subset under CC BY 4.0",
            "identity_restriction": "Do not attempt to identify speakers",
        },
        "utterances": utterances,
    }


def verify_cache_against_manifest(
    manifest: dict[str, Any],
    *,
    app_home: Path | None = None,
) -> tuple[list[str], list[str]]:
    """Return (ok_ids, missing_or_mismatch_ids)."""
    ok: list[str] = []
    bad: list[str] = []
    for entry in manifest.get("entries") or []:
        uid = str(entry["id"])
        path = external_audio_path_for(SOVA_CORPUS_ID, uid, app_home=app_home)
        assert path is not None
        if not path.is_file():
            bad.append(uid)
            continue
        digest = _sha256_bytes(path.read_bytes())
        if digest.lower() != str(entry.get("sha256_wav") or "").lower():
            bad.append(uid)
            continue
        ok.append(uid)
    return ok, bad


def _iter_parquet_rows(parquet_path: Path) -> Any:
    import pyarrow.parquet as pq

    pf = pq.ParquetFile(parquet_path)
    row_index = 0
    for batch in pf.iter_batches(batch_size=64, columns=["audio", "transcription"]):
        data = batch.to_pydict()
        n = len(data["transcription"])
        for i in range(n):
            audio = data["audio"][i]
            text = data["transcription"][i]
            wav_bytes = audio.get("bytes") if isinstance(audio, dict) else None
            yield row_index, wav_bytes, text
            row_index += 1


def _build_sova_candidate(
    row_index: int,
    wav_bytes: bytes,
    text: str,
    *,
    duration_s: float,
    energy_cv: float,
    core: bool = False,
) -> dict[str, Any]:
    ref = light_normalize_ref(str(text or ""))
    return {
        "id": _utterance_id(SOVA_SPLIT, row_index),
        "split": SOVA_SPLIT,
        "row_index": row_index,
        "text": ref,
        "duration_s": round(duration_s, 3),
        "sha256_wav": _sha256_bytes(wav_bytes),
        "wav_bytes": wav_bytes,
        "energy_cv": round(energy_cv, 4),
        "tags": _entry_strata_tags(
            text=ref,
            duration_s=duration_s,
            energy_cv=energy_cv,
            core=core,
        ),
    }


def select_sova_entries(
    parquet_path: Path,
    *,
    seed: int = SOVA_DEFAULT_SEED,
    n: int = SOVA_DEFAULT_N,
    core_n: int = SOVA_CORE_N,
    strata_quotas: dict[str, int] | None = None,
) -> list[dict[str, Any]]:
    """Deterministic stratified selection from one test parquet.

    * Core ``core_n`` clips use the original short-utterance filters and the
      same ``Random(seed).sample`` draw as the v1 80-clip subset (continuity).
    * Remaining slots are filled from hard strata (numbers / fast / noisy /
      long) with deterministic per-stratum RNG streams. Audio stays out of git.
    """
    quotas = dict(strata_quotas if strata_quotas is not None else SOVA_STRATA_QUOTAS)
    if n < core_n:
        raise ValueError(f"n={n} must be >= core_n={core_n}")
    expansion_n = n - core_n
    if expansion_n and sum(quotas.values()) != expansion_n:
        # Scale quotas proportionally when caller overrides n.
        total_q = sum(quotas.values()) or 1
        scaled = {k: int(expansion_n * v / total_q) for k, v in quotas.items()}
        # Fix rounding drift on the largest bucket.
        drift = expansion_n - sum(scaled.values())
        if drift and scaled:
            top = max(scaled, key=scaled.get)
            scaled[top] += drift
        quotas = scaled

    core_pool: list[dict[str, Any]] = []
    long_pool: list[dict[str, Any]] = []
    for row_index, wav_bytes, text in _iter_parquet_rows(parquet_path):
        if not wav_bytes or not isinstance(wav_bytes, (bytes, bytearray)):
            continue
        raw = bytes(wav_bytes)
        try:
            duration_s = _wav_duration_s(raw)
        except Exception:  # noqa: BLE001 — skip corrupt rows
            continue
        ref = light_normalize_ref(str(text or ""))
        energy_cv = _pcm_energy_cv(raw)
        if _candidate_ok(ref, duration_s):
            core_pool.append(
                _build_sova_candidate(
                    row_index,
                    raw,
                    ref,
                    duration_s=duration_s,
                    energy_cv=energy_cv,
                    core=False,
                )
            )
        elif _candidate_ok(
            ref,
            duration_s,
            max_dur_s=SOVA_LONG_MAX_DUR_S,
            max_words=SOVA_LONG_MAX_WORDS,
        ):
            long_pool.append(
                _build_sova_candidate(
                    row_index,
                    raw,
                    ref,
                    duration_s=duration_s,
                    energy_cv=energy_cv,
                    core=False,
                )
            )

    rng = random.Random(int(seed))
    if len(core_pool) < core_n:
        raise RuntimeError(
            f"SOVA core pool too small: {len(core_pool)} candidates < core_n={core_n} "
            f"(seed={seed}, duration {SOVA_MIN_DUR_S}-{SOVA_MAX_DUR_S}s)"
        )
    core_chosen = rng.sample(core_pool, core_n)
    for entry in core_chosen:
        entry["tags"] = _entry_strata_tags(
            text=str(entry["text"]),
            duration_s=float(entry["duration_s"]),
            energy_cv=float(entry.get("energy_cv") or 0.0),
            core=True,
        )
    chosen_ids = {int(e["row_index"]) for e in core_chosen}

    def _available(pool: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [e for e in pool if int(e["row_index"]) not in chosen_ids]

    strata_pools: dict[str, list[dict[str, Any]]] = {
        "numbers": [
            e
            for e in _available(core_pool)
            if "numbers" in e["tags"] or text_has_numbers(str(e["text"]))
        ],
        "fast": [
            e
            for e in _available(core_pool)
            if (
                _word_count(str(e["text"])) / max(float(e["duration_s"]), 1e-6)
                >= SOVA_FAST_WPS_MIN
            )
        ],
        "noisy": [
            e
            for e in _available(core_pool)
            if float(e.get("energy_cv") or 0.0) >= SOVA_NOISY_CV_MIN
        ],
        "long": _available(long_pool),
    }

    expansion: list[dict[str, Any]] = []
    for stratum, quota in quotas.items():
        if quota <= 0:
            continue
        pool = [
            e
            for e in strata_pools.get(stratum, [])
            if int(e["row_index"]) not in chosen_ids
        ]
        # Independent stream per stratum for stable draws when quotas change.
        s_rng = random.Random(int(seed) + 17 * (1 + sum(ord(c) for c in stratum)))
        take = min(quota, len(pool))
        if take:
            picked = s_rng.sample(pool, take)
            for entry in picked:
                tags = list(entry.get("tags") or list(SOVA_TAGS))
                if "core" in tags:
                    tags = [t for t in tags if t != "core"]
                if stratum not in tags:
                    tags.append(stratum)
                if "expansion" not in tags:
                    tags.append("expansion")
                entry = dict(entry)
                entry["tags"] = tags
                expansion.append(entry)
                chosen_ids.add(int(entry["row_index"]))

    # Backfill remaining slots from unused core-eligible rows (spread row_index).
    need = expansion_n - len(expansion)
    if need > 0:
        leftover = sorted(
            _available(core_pool) + _available(long_pool),
            key=lambda e: int(e["row_index"]),
        )
        fill_rng = random.Random(int(seed) + 991)
        take = min(need, len(leftover))
        if take < need:
            raise RuntimeError(
                f"SOVA expansion pool too small: need {need} more, have {take} "
                f"(seed={seed}, n={n})"
            )
        for entry in fill_rng.sample(leftover, take):
            tags = [t for t in (entry.get("tags") or list(SOVA_TAGS)) if t != "core"]
            if "expansion" not in tags:
                tags.append("expansion")
            entry = dict(entry)
            entry["tags"] = tags
            expansion.append(entry)
            chosen_ids.add(int(entry["row_index"]))

    chosen = list(core_chosen) + expansion
    if len(chosen) != n:
        raise RuntimeError(f"SOVA selection size mismatch: got {len(chosen)}, want {n}")
    chosen.sort(key=lambda e: int(e["row_index"]))
    return chosen


def download_sova_parquet(*, cache_dir: Path | None = None) -> Path:
    from huggingface_hub import hf_hub_download

    kwargs: dict[str, Any] = {
        "repo_id": SOVA_HF_REPO,
        "filename": SOVA_TEST_PARQUET,
        "repo_type": "dataset",
    }
    if cache_dir is not None:
        kwargs["cache_dir"] = str(cache_dir)
    return Path(hf_hub_download(**kwargs))


def materialize_selection(
    entries: list[dict[str, Any]],
    *,
    app_home: Path | None = None,
) -> list[Path]:
    audio_dir = corpus_cache_dir(SOVA_CORPUS_ID, app_home) / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for entry in entries:
        uid = str(entry["id"])
        out = audio_dir / f"{uid}.wav"
        data = entry.get("wav_bytes")
        if data is None:
            raise ValueError(f"missing wav_bytes for {uid}")
        out.write_bytes(bytes(data))
        written.append(out)
    return written


def materialize_from_manifest(
    manifest: dict[str, Any],
    parquet_path: Path,
    *,
    app_home: Path | None = None,
) -> list[Path]:
    """Fetch only rows listed in the committed manifest from the parquet."""
    wanted = {
        int(e["row_index"]): e for e in (manifest.get("entries") or []) if "row_index" in e
    }
    if not wanted:
        raise ValueError("manifest has no entries with row_index")
    found: dict[int, bytes] = {}
    for row_index, wav_bytes, _text in _iter_parquet_rows(parquet_path):
        if row_index in wanted and wav_bytes:
            found[row_index] = bytes(wav_bytes)
            if len(found) == len(wanted):
                break
    missing = sorted(set(wanted) - set(found))
    if missing:
        raise RuntimeError(f"SOVA parquet missing row_index entries: {missing[:10]}")
    audio_dir = corpus_cache_dir(SOVA_CORPUS_ID, app_home) / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for row_index, entry in sorted(wanted.items()):
        uid = str(entry["id"])
        data = found[row_index]
        digest = _sha256_bytes(data)
        expected = str(entry.get("sha256_wav") or "").lower()
        if expected and digest != expected:
            raise ValueError(f"sha256 mismatch for {uid}: got {digest}, expected {expected}")
        out = audio_dir / f"{uid}.wav"
        out.write_bytes(data)
        written.append(out)
    return written


def build_manifest_payload(
    entries: list[dict[str, Any]],
    *,
    seed: int,
    parquet_file: str = SOVA_TEST_PARQUET,
    core_n: int = SOVA_CORE_N,
    strata_quotas: dict[str, int] | None = None,
) -> dict[str, Any]:
    slim = []
    for e in entries:
        row: dict[str, Any] = {
            "id": e["id"],
            "split": e["split"],
            "row_index": e["row_index"],
            "text": e["text"],
            "duration_s": e["duration_s"],
            "sha256_wav": e["sha256_wav"],
            "tags": list(e.get("tags") or list(SOVA_TAGS)),
        }
        if e.get("energy_cv") is not None:
            row["energy_cv"] = e["energy_cv"]
        slim.append(row)
    total_dur = sum(float(e["duration_s"]) for e in slim)
    quotas = dict(strata_quotas if strata_quotas is not None else SOVA_STRATA_QUOTAS)
    return {
        "schema": 2,
        "corpus_id": SOVA_CORPUS_ID,
        "dataset": SOVA_HF_REPO,
        "license": SOVA_LICENSE,
        "split": SOVA_SPLIT,
        "parquet_file": parquet_file,
        "seed": int(seed),
        "n": len(slim),
        "core_n": int(core_n),
        "tier": SOVA_TIER,
        "tags": list(SOVA_TAGS),
        "max_wer": 0.55,
        "max_cer": 0.35,
        "selection": {
            "min_duration_s": SOVA_MIN_DUR_S,
            "max_duration_s": SOVA_MAX_DUR_S,
            "long_max_duration_s": SOVA_LONG_MAX_DUR_S,
            "min_words": SOVA_MIN_WORDS,
            "max_words": SOVA_MAX_WORDS,
            "long_max_words": SOVA_LONG_MAX_WORDS,
            "core_n": int(core_n),
            "strata_quotas": quotas,
            "fast_wps_min": SOVA_FAST_WPS_MIN,
            "noisy_cv_min": SOVA_NOISY_CV_MIN,
            "note": (
                "core_n clips match the original short-utterance seed sample; "
                "remaining slots are stratified (numbers/fast/noisy/long). "
                "RuDevices has no speaker ids — diversity is via spread row_index."
            ),
        },
        "total_duration_s": round(total_dur, 3),
        "notes": [
            "Audio is cached under JAZZ_SCRIBE_HOME/corpora/sova_rudevices/; not committed.",
            "CC BY 4.0: attribute SOVA.ai; do not attempt to identify speakers.",
            "Tier 5 = real conversational RU speech (above synthetic T0–T2).",
            "schema 2: n=160 stratified expansion; original 80 tagged core.",
        ],
        "entries": slim,
    }


@dataclass
class FetchCorpusResult:
    corpus_id: str
    status: str
    cache_dir: str
    n_audio: int
    missing: list[str]
    manifest_path: str | None
    fixture_path: str | None
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "corpus_id": self.corpus_id,
            "status": self.status,
            "cache_dir": self.cache_dir,
            "n_audio": self.n_audio,
            "missing": self.missing,
            "manifest_path": self.manifest_path,
            "fixture_path": self.fixture_path,
            "note": self.note,
        }


def fetch_sova_corpus(
    *,
    repo_root: Path | None = None,
    app_home: Path | None = None,
    seed: int | None = None,
    n: int | None = None,
    force: bool = False,
    write_repo_artifacts: bool = False,
    hf_cache_dir: Path | None = None,
) -> FetchCorpusResult:
    """Download/materialize SOVA subset into app-home cache.

    If a committed manifest exists, materialize exactly those rows (verify sha256).
    Otherwise select a new subset (dev/bootstrap) and optionally write repo artifacts.
    """
    root = repo_root or Path(__file__).resolve().parents[3]
    manifest_path = default_manifest_path(root)
    fixture_path = default_fixture_path(root)
    cache = corpus_cache_dir(SOVA_CORPUS_ID, app_home)

    if manifest_path.is_file() and not force:
        manifest = load_manifest(manifest_path)
        ok, bad = verify_cache_against_manifest(manifest, app_home=app_home)
        if not bad and ok:
            # Ensure fixture JSON exists locally for loaders that use packaged fixtures.
            if not fixture_path.is_file() and write_repo_artifacts:
                write_json(fixture_path, build_fixture_from_manifest(manifest))
            return FetchCorpusResult(
                corpus_id=SOVA_CORPUS_ID,
                status="cache_hit",
                cache_dir=str(cache),
                n_audio=len(ok),
                missing=[],
                manifest_path=str(manifest_path),
                fixture_path=str(fixture_path) if fixture_path.is_file() else None,
                note="audio cache matches manifest",
            )
        parquet = download_sova_parquet(cache_dir=hf_cache_dir)
        written = materialize_from_manifest(manifest, parquet, app_home=app_home)
        if write_repo_artifacts or not fixture_path.is_file():
            # Refresh fixture from manifest when bootstrapping; skip overwrite by default.
            if write_repo_artifacts:
                write_json(fixture_path, build_fixture_from_manifest(manifest))
        return FetchCorpusResult(
            corpus_id=SOVA_CORPUS_ID,
            status="fetched",
            cache_dir=str(cache),
            n_audio=len(written),
            missing=[],
            manifest_path=str(manifest_path),
            fixture_path=str(fixture_path) if fixture_path.is_file() else None,
            note=f"materialized {len(written)} wavs from parquet (was missing={len(bad)})",
        )

    # Bootstrap path: no committed manifest yet (or force reselect).
    parquet = download_sova_parquet(cache_dir=hf_cache_dir)
    entries = select_sova_entries(
        parquet,
        seed=int(seed if seed is not None else SOVA_DEFAULT_SEED),
        n=int(n if n is not None else SOVA_DEFAULT_N),
    )
    materialize_selection(entries, app_home=app_home)
    manifest = build_manifest_payload(
        entries,
        seed=int(seed if seed is not None else SOVA_DEFAULT_SEED),
    )
    if write_repo_artifacts:
        write_json(manifest_path, manifest)
        write_json(fixture_path, build_fixture_from_manifest(manifest))
    else:
        # Still write a cache-local copy of the fixture for local evals.
        local_fix = cache / f"{SOVA_CORPUS_ID}.json"
        write_json(local_fix, build_fixture_from_manifest(manifest))
    return FetchCorpusResult(
        corpus_id=SOVA_CORPUS_ID,
        status="bootstrapped" if write_repo_artifacts else "fetched_ephemeral",
        cache_dir=str(cache),
        n_audio=len(entries),
        missing=[],
        manifest_path=str(manifest_path) if write_repo_artifacts else None,
        fixture_path=(
            str(fixture_path)
            if write_repo_artifacts
            else str(cache / f"{SOVA_CORPUS_ID}.json")
        ),
        note=(
            "wrote repo manifest+fixture"
            if write_repo_artifacts
            else "no repo manifest; wrote cache-local fixture only"
        ),
    )


def resolve_sova_alias(name: str) -> ExternalCorpusSpec:
    key = (name or "").strip().lower()
    if key not in EXTERNAL_CORPORA:
        known = ", ".join(sorted(set(EXTERNAL_CORPORA)))
        raise KeyError(f"unknown external corpus {name!r}; known: {known}")
    return EXTERNAL_CORPORA[key]
