# Портативная сборка Windows (M4 / ADR-0004)

## Раскладка zip

```text
jazz-scribe.cmd            # основной лаунчер (без admin / без Bypass)
jazz-scribe.ps1            # опционально
README.txt                 # 5 шагов
runtime/python/            # embeddable CPython + site-packages
runtime/node/              # portable Node
runtime/browser/           # bundled Chromium (Playwright), если собран без -SkipBrowser
bridge/                    # SaluteJazz JS-мост
models/manifest.json       # веса качаются отдельно
meetings/  logs/
```

Сборка: `pwsh ./scripts/package-windows.ps1` на `windows-latest` → `dist/jazz-scribe-<ver>-win-x64.zip`.

## Команды лаунчера

```bat
jazz-scribe.cmd --self-check
jazz-scribe.cmd --fetch-models --profile balanced
jazz-scribe.cmd live --asr faster_whisper --asr-profile balanced
jazz-scribe.cmd simulate --asr mock --asr-profile fast
jazz-scribe.cmd serve-ingest --asr auto --asr-profile balanced
```

`live` читает `.env`, стартует ingest+bridge, пишет лог в `logs\bridge-<meeting-id>.log`, по Ctrl+C — `protocol.md`.

Session PATH только внутри `.cmd` (не machine PATH, не HKLM).

## Профили скорости ASR

| Profile | Модель (FW) | Назначение | RAM / диск (ориентир) |
|---------|-------------|------------|------------------------|
| `fast` | `small` int8 | запас по RTF / слабый CPU | ~1.5 ГБ / ~0.5 ГБ |
| `balanced` | `large-v3-turbo` int8 | default | ~5 ГБ / ~1.7 ГБ |
| `quality` | `large-v3-turbo` int8 | лучший WER в CPU-бюджете | ~5 ГБ / ~1.7 ГБ |

Slim `jazz-scribe-*-win-x64.zip` **без весов** (десятки–сотни МБ runtime). После `--fetch-models --profile balanced` каталог `models/` вырастает примерно на 1.7 ГБ. При нехватке RAM: автооткат или `--asr-low-memory`.

Подсказка даунгрейда при лаге очереди сегментов: `jazz_scribe.asr.profiles.suggest_profile_downgrade`. Логируйте смену профиля; не молча теряйте качество без записи в `events.jsonl` (follow-up pipeline hook).

## Устойчивость / reconnect

1. **Ingest TCP** (`serve-ingest`): при обрыве моста уже сброшенные строки `transcript.jsonl` / `transcript.md` сохраняются в `meetings/<id>/`. Перезапустите bridge с тем же `--meeting-id`.
2. **Bridge → Python**: `connectTcpWithRetry` (экспоненциальный backoff, `--connect-attempts`); при успехе после retry шлёт событие `bridge_reconnected` в journal.
3. **Живая комната**: при kick/lobby — повторный join через SDK после восстановления сети; секреты комнаты только из env/Secrets.
4. **ASR lag**: `MeetingPipeline.note_queue_lag` → `asr_profile_changed` в `events.jsonl` (quality→balanced→fast).
5. **ASR OOM / exception**: предыдущие flushed lines не откатываются.
6. **Офлайн после fetch**: `--self-check` и `simulate --asr mock` не требуют сети; реальные движки нуждаются в весах в `models/` или кэше движка.
7. **Retention**: `jazz-scribe meetings list|purge` — см. privacy.md.
8. **Нагрузка**: `jazz-scribe load-sim --speakers 6 --rounds 8 --asr mock` пишет метрики (`rtf_proxy`) в `run_meta.json`.

## Чистая учётка (чеклист)

См. [`docs/research/windows-packaging.md`](../research/windows-packaging.md) §7: non-admin, `ExecutionPolicy=Restricted`, нет Python/Node в machine PATH, нет UAC при `--self-check`.
