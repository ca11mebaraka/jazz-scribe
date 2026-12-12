# Live join verification (#4)

Для **нового** cloud-агента / VM, куда уже проброшены Cursor Secrets. Секреты, добавленные после старта старой VM, в её env **не появятся** — не проверяйте join на старом раннере.

## Секреты (только env; значения не печатать)

| Env | Нужен |
|-----|--------|
| `JAZZ_SDK_KEY` | да |
| `JAZZ_ROOM_ID` / `JAZZ_CONFERENCE_ID` **или** `JAZZ_ROOM_URL` | да |
| `JAZZ_ROOM_PASSWORD` | да, если нет `?psw=` в URL (сырой пароль **или** значение `psw`) |
| `JAZZ_ROOM_URL` | опционально: полный invite (`/calls/<id>?psw=…`); bridge сам декодирует `psw` |
| `JAZZ_SERVER_URL` | опционально (`https://salutejazz.ru`) |
| `JAZZ_BOT_NAME` | опционально |
| `JAZZ_BRIDGE_DWELL_MS` | опционально (по умолчанию 900000 = 15 мин) |

Проверка наличия (длина ключа только):

```bat
node bridge/src/index.mjs --status-only
```

Ожидание: JSON с флагами presence; у `JAZZ_SDK_KEY` — только `present: true` и `length` (не value). Если room/password missing — **стоп**, попросить заказчика добавить Secrets (не в чат).

## Команды (два терминала)

Терминал A — ingest (mock для smoke; faster-whisper для реального ASR):

```bat
python -m pip install -e ".[dev,asr-whisper]"
set JAZZ_SCRIBE_HOME=%LOCALAPPDATA%\jazz-scribe
REM weights: %JAZZ_SCRIBE_HOME%\models\faster-whisper (no admin)
python -m jazz_scribe serve-ingest --meeting-id live-asr-1 --asr faster_whisper --asr-profile fast --port 8765
```

Mock smoke:

```bat
python -m jazz_scribe serve-ingest --meeting-id live-accept-1 --asr mock --port 8765
```

Терминал B — bridge (после `npm install` в `bridge/`; Chromium для Playwright при live):

```bat
cd bridge
npm install
npx playwright install chromium
node src/index.mjs --port 8765
```

Опционально headed: `node src/index.mjs --port 8765 --headed`.

> Headless OK for PCM: bridge **must** ignore Playwright `--mute-audio` (default in `browser_launch.mjs`). Otherwise `pcm_stats.maxRms` stays 0 and ASR/VAD drops everything (#16).

## Ожидаемый результат

1. Бот виден в комнате под disclosure-именем (default «Протоколист (запись)»).
2. В `meetings/live-accept-1/`:
   - `events.jsonl` — `meeting_started` / join-leave при действиях участников
   - `participants.json` — ≥1 участник (лучше 2+)
   - `transcript.jsonl` / `transcript.md` — раздельные реплики по `participant_id` при речи
3. Секреты **не** попали в stdout/логи/артефакты встречи.
4. После остановки (Ctrl+C ingest): flushed transcript на диске сохранён.

Мок без комнаты (регрессия моста, не #4):

```bat
REM A: serve-ingest как выше
REM B:
cd bridge && npm run mock -- --port 8765
```

## Что зафиксировать в отчёте issue #4

- Дата/время (Europe/Moscow), ветка/commit SHA
- Результат `--status-only` (presence only)
- Успех/фейл join; симптомы (lobby, auth, WebRTC, PCM silence)
- Пути артефактов `meetings/<id>/` + краткий перечень файлов (без содержимого с ПДн)
- ASR mode (`mock` / real) и был ли headed browser
- **Не** вставлять room id/password/SDK key

Чеклист также: [`docs/testing.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.35/docs/testing.md) § Live acceptance.
