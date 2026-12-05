# ASR + SaluteJazz bridge

## ASR (ADR-0002)

| Engine | Install | When |
|--------|---------|------|
| `mock` | (built-in) | CI / offline |
| `gigaam` | `pip install "jazz-scribe[asr-gigaam]"` | Explicit RU engine (`v2_rnnt` / `v2_ctc`) |
| `faster_whisper` | `pip install "jazz-scribe[asr-whisper]"` | Portable / multilingual / EN |
| `auto` | (default for `live`) | **RU** → GigaAM if installed, else Whisper; **non-RU** → Whisper first |

Profiles: `--asr-profile fast|balanced|quality` (см. `jazz_scribe.asr.profiles`; при лаге очереди — `suggest_profile_downgrade`). VAD: `--vad energy` (default) or `silero` (`JAZZ_SILERO=1` enables hub model).

Default profile mapping (SOVA real-speech + #22/#27):

- GigaAM: `fast` → `v2_ctc`; `balanced`/`quality` → `v2_rnnt` (~450 MiB download, ~2 GB RSS)
- Whisper: `fast` → `small` int8; `balanced`/`quality` → `large-v3-turbo` int8 (~5 GB RAM)
- RAM shortfall or `--asr-low-memory` → Whisper fallback `medium` then `small`
- Explicit override: `--asr-model v2_rnnt|medium|small|large-v3-turbo|…`

Decode safety defaults (Whisper path):

- `language=ru`
- `initial_prompt` with meeting context + glossary terms
- **Post-ASR polish (default ON):** number/date phrases → digits; term glossary (`Salute Jazz`→`СалютДжаз`, …). Raw ASR kept as `raw_text` in `transcript.jsonl`. Disable: `--no-asr-polish`. Custom map: `--asr-glossary-file config/asr_glossary.toml`.
- `condition_on_previous_text=False`
- turbo: stricter `no_speech_threshold` / `compression_ratio_threshold`, higher `min_speech_ms`, `min_chunk_s`, Silero `vad_parameters`
- post-filter: expanded subtitle blocklist + repetition detector (turbo short chunks)

```bat
python -m jazz_scribe simulate --asr mock
python -m jazz_scribe serve-ingest --asr auto --asr-profile balanced --asr-language ru --asr-glossary "СалютДжаз" --asr-glossary "протоколист" --port 8765
python -m jazz_scribe serve-ingest --asr faster_whisper --asr-profile balanced --asr-low-memory
```

Models download into cache / `models/` (gitignored). Slim portable zip stays small; `--fetch-models --profile balanced` records ~1.7 GB disk / ~5 GB RAM hints. Never commit weights.

## Bridge

See [`bridge/README.md`](../../bridge/README.md).

1. `python -m jazz_scribe serve-ingest --meeting-id live1 --asr mock`
2. `cd bridge && npm install && npm run mock -- --port 8765`
3. Live: set Secrets (`JAZZ_SDK_KEY`, `JAZZ_ROOM_ID`, `JAZZ_ROOM_PASSWORD`) then `node src/index.mjs --port 8765`

`--status-only` prints env **presence** (and `JAZZ_SDK_KEY` length only).

## Live room request

When the bridge is ready for a real join, ask the customer to put **test room id + password** into Cursor Secrets (not chat). Tracked as issue #4.
