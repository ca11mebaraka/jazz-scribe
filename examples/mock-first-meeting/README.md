# Пример: первая mock-встреча без комнаты SaluteJazz

Сценарий новичка на **0.1.21+** (версия пакета не меняется этим примером): установка из исходников или portable zip → `doctor` → `simulate --asr mock` → артефакты → `protocol` → (опционально) `meetings list`.

Сеть и `JAZZ_SDK_KEY` **не нужны**.

## Из исходников (Linux/macOS/CI)

```bash
# из корня репозитория
python -m pip install -e ".[dev]"
./examples/mock-first-meeting/run.sh
```

## Portable Windows (без admin)

```bat
REM из каталога с jazz-scribe.cmd
examples\mock-first-meeting\run.cmd
```

Скрипт пишет встречу в `examples/mock-first-meeting/out/meetings/mock-first/` (каталог `out/` в `.gitignore`).

## Ожидаемые артефакты

См. [`expected-artifacts.txt`](expected-artifacts.txt). Минимум:

- `transcript.jsonl` / `transcript.md` — расшифровка
- `participants.json`, `events.jsonl`
- `protocol.json` / `protocol.md` — extractive протокол (`--provider none`)
- `run_meta.json`

## Команды вручную

```bat
jazz-scribe.cmd doctor --no-network
jazz-scribe.cmd simulate --asr mock --meeting-id mock-first --meetings-root examples\mock-first-meeting\out\meetings
jazz-scribe.cmd protocol examples\mock-first-meeting\out\meetings\mock-first
jazz-scribe.cmd meetings list --meetings-root examples\mock-first-meeting\out\meetings
```

Заметки:

- `simulate --protocol none` (default) **пишет** локальный extractive `protocol.md`; `skip` — не писать.
- `protocol` принимает **путь** к папке встречи или `--meeting-id`.
- Обновление portable: `scripts\update-jazz-scribe.cmd` (см. `docs/runbook/update-windows-ru.md`), затем снова `doctor` / этот пример.
