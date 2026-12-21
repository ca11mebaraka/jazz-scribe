# Портативная сборка Windows (M4 / ADR-0004)

Текущая версия пакета: **0.1.37**. Файл `VERSION` в zip совпадает с ней.

## Раскладка zip

```text
jazz-scribe.cmd            # основной лаунчер (без admin / без Bypass)
jazz-scribe.ps1            # опционально
VERSION                    # версия сборки (для update-скрипта)
scripts/update-jazz-scribe.cmd  # обновление с GitHub Releases
README.txt                 # 5 шагов
runtime/python/            # embeddable CPython + site-packages
runtime/node/              # portable Node
runtime/browser/           # bundled Chromium (Playwright), если собран без -SkipBrowser
bridge/                    # SaluteJazz JS-мост
models/manifest.json       # веса качаются отдельно
config/asr_glossary.toml   # плоская карта (opt-in; full-update сохраняет правки)
config/glossaries/         # builtin packs + manifest (opt-in; обновляются из zip)
config/jazz-scribe.toml.example
config/selftest.toml
docs/cli-options-ru.md     # полные таблицы CLI (как в README.txt)
docs/cli-options-en.md
examples/mock-first-meeting/
meetings/  logs/
```

Default polish остаётся **встроенным** в код (без файлов). Packs подключаются явно:
`--asr-glossary-file config\glossaries\manifest.toml` (см. user-guide).  
Gate: `packaging/required-portable-paths.toml` + `scripts/verify_release_zip.py`.  
`evals/` и `config/evals.toml` — **repo-only** (не в zip).

Сборка: `pwsh ./scripts/package-windows.ps1` на `windows-latest` → `dist/jazz-scribe-<ver>-win-x64.zip`.

## Команды лаунчера

```bat
jazz-scribe.cmd doctor
jazz-scribe.cmd --self-check
jazz-scribe.cmd preflight --url https://salutejazz.ru
jazz-scribe.cmd --fetch-models --profile balanced
jazz-scribe.cmd simulate --asr mock --meeting-id first-mock
jazz-scribe.cmd protocol meetings\first-mock
jazz-scribe.cmd live
jazz-scribe.cmd selftest --mode live
jazz-scribe.cmd serve-ingest --asr auto --asr-profile balanced
```

`doctor` — полная диагностика; `--self-check` / `self-check` — узкий smoke portable-раскладки.  
`preflight` — перед live: читает `.env` (секреты не печатает), Node/bridge, часы WAV, RAM, модели, TLS к SaluteJazz (без паролей), сон Windows, RTF probe; без SDK-ключа — FAIL `env_sdk` (на `live --mock` — WARN).  
`simulate --protocol none` (default) пишет extractive `protocol.md`; `skip` — не писать. Пересборка: `protocol <путь>` или `--meeting-id`.  
`live` и live selftest по умолчанию `asr=auto` (RU → GigaAM `v2_rnnt` / `v2_ctc` по профилю). Читает `.env`, стартует ingest+bridge, пишет лог в `logs\bridge-<meeting-id>.log`, по Ctrl+C — `protocol.md`.

Новичок offline: [`examples/mock-first-meeting/`](../../examples/mock-first-meeting/).

Session PATH только внутри `.cmd` (не machine PATH, не HKLM).

## Профили скорости ASR

| Profile | GigaAM (RU auto) | Whisper fallback | Назначение | RAM / диск (ориентир) |
|---------|------------------|------------------|------------|------------------------|
| `fast` | `v2_ctc` | `small` int8 | запас по RTF / слабый CPU | ~1.5–2 ГБ / ~0.5 ГБ |
| `balanced` | `v2_rnnt` | `medium` int8 | default | ~2–3 ГБ / ~0.45 ГБ (GigaAM) |
| `quality` | `v2_rnnt` | `large-v3-turbo` | opt-in Whisper turbo | до ~5 ГБ / ~1.7 ГБ |

Portable zip **включает** Python-пакеты Whisper + GigaAM (CPU torch), но **без весов**. Первый RU `live`/`selftest --mode live` скачивает GigaAM ≈449 МиБ. Если GigaAM недоступен — консоль пишет fallback на Whisper. При нехватке RAM на Whisper-пути: `--asr-low-memory`.

Подсказка даунгрейда при лаге очереди сегментов: `jazz_scribe.asr.profiles.suggest_profile_downgrade`. Логируйте смену профиля; не молча теряйте качество без записи в `events.jsonl` (follow-up pipeline hook).

## Устойчивость / reconnect

1. **Ingest TCP** (`serve-ingest`): при обрыве моста уже сброшенные строки `transcript.jsonl` / `transcript.md` сохраняются в `meetings/<id>/`. Перезапустите bridge с тем же `--meeting-id`.
2. **Bridge → Python**: `connectTcpWithRetry` (экспоненциальный backoff, `--connect-attempts`); при успехе после retry шлёт событие `bridge_reconnected` в journal.
3. **Живая комната**: при kick/lobby — повторный join через SDK после восстановления сети; секреты комнаты только из env/Secrets. Повторный вход того же человека (в т.ч. новый `participant_id` за несколько секунд **до** `participant_left` старого) склеивается в roster по `identity`/`userId` или нормализованному имени; локальный бот записи в список участников протокола не входит. Без стабильного identity два разных гостя с одинаковым отображаемым именем теоретически могут склеиться, если join одного пересёк leave другого не больше чем на 60 с.
4. **ASR lag**: `MeetingPipeline.note_queue_lag` → `asr_profile_changed` в `events.jsonl` (quality→balanced→fast) с реальным `detail.model` (Whisper→`small`; GigaAM→`v2_ctc`).
5. **ASR OOM / exception**: предыдущие flushed lines не откатываются.
6. **Офлайн после fetch**: `--self-check` и `simulate --asr mock` не требуют сети; реальные движки нуждаются в весах в `models/` или кэше движка.
7. **Retention**: `jazz-scribe meetings list|purge` — см. privacy.md.
8. **Нагрузка**: `jazz-scribe load-sim --speakers 6 --rounds 8 --asr mock` пишет метрики (`rtf_proxy`) в `run_meta.json`.

## Обновление с GitHub Releases

```bat
scripts\update-jazz-scribe.cmd
scripts\update-jazz-scribe.cmd -InstallDir "%USERPROFILE%\Apps\jazz-scribe" -DryRun
```

Скрипт сохраняет `models/`, `meetings/`, `logs/`, `runtime/browser`, `runtime/ollama`, `.env`, а также пользовательский `config\asr_glossary.toml` (builtin packs в `config\glossaries\` обновляются из zip); на full-канале удаляет orphan-файлы под `runtime\python` и др. managed-корнями по эталону zip (чтобы обновление поверх не смешивало site-packages). Поддерживает докачку больших zip (GigaAM). Полное описание: [`update-windows-ru.md`](update-windows-ru.md). Каналы full/logic (`-Mode auto|full|logic`): [`release-channels-ru.md`](release-channels-ru.md).

Если на **0.1.22–0.1.29** updater не стартует (ошибка про `}` / mojibake): распакуйте полный zip **0.1.31** поверх установки — [`update-from-0.1.27-bom-ru.md`](update-from-0.1.27-bom-ru.md).

## Чистая учётка (чеклист)

См. [`docs/research/windows-packaging.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.37/docs/research/windows-packaging.md) §7: non-admin, `ExecutionPolicy=Restricted`, нет Python/Node в machine PATH, нет UAC при `--self-check`.
