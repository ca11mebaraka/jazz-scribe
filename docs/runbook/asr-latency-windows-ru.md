# Runbook: замер ASR latency на Windows (задача #33 / issue #55)

Цель: матрица `fast`/`balanced` × polish on/off × chunk/window с честными
L1–L5 в `report.json` (schema 1). **Без прав администратора.**

## Что нельзя выдавать за живое

| `run_kind` | Можно в field-таблицу #55? |
|------------|----------------------------|
| `ci_mock` | **Нет** (`measured=false`) |
| `fixture_offline` | Только калибровка, если без `--field` на Windows |
| `long_sim` / `live_mock` | Синтетика / mock bridge — не «живая комната» |
| `live_room` | Да (опционально до ответа владельца по Q2) |

В этой среде агента **нет** Windows PowerShell 5.1 и **нет** ноута владельца —
цифры field здесь не получить.

## Подготовка (portable)

1. Распаковать zip вне Program Files.
2. `jazz-scribe.cmd fetch-models --profile balanced` (и `fast` при необходимости).
3. `jazz-scribe.cmd preflight --asr auto --asr-profile balanced`.
4. Закрыть лишний софт; отметить DLP в `host.dlp_present` вручную при необходимости.
5. **Не** пинить OMP/affinity по умолчанию (опция `--threads N`).

## Калибровка fixtures (без секретов)

```bat
scripts\measure-asr-latency-windows.cmd --run-kind fixture_offline --field ^
  --out-dir docs\verification\windows-asr-latency-YYYY-MM-DD
```

Флаг `--field` имеет смысл только на реальном Windows laptop владельца
(`measured=yes`). На Linux/CI не ставьте `--field`.

Быстрый CI/smoke (mock):

```bat
scripts\measure-asr-latency-windows.cmd --run-kind ci_mock --max-segments 4 ^
  --out-dir %TEMP%\asr-lat-ci
```

## Матрица по умолчанию

- профили: `fast`, `balanced`
- polish: on / off
- `gigaam_chunk_s`: 10, 20, 25 при `window=20`
- дополнительно balanced polish on при `window` 8 и 30

Фильтры: `--profiles`, `--polish on|off|both`, `--windows`, `--gigaam-chunks`.

## live_room (опционально)

1. Секреты только в `.env` (не в report).
2. `jazz-scribe.cmd live --asr auto --asr-profile balanced` на 5–10 мин.
3. Сверить `meetings\<id>\run_meta.json` (schema 2 mirror) и `asr_chunk` поля
   `asr_only_ms` / `polish_ms` / `utterance_e2e_ms`.
4. Дописать ячейку в `report.json` вручную или повторным прогоном harness.

По допущению до ответа владельца **live_room не обязателен** для merge harness PR;
закрытие **issue #55** — только когда в verification лежат **измеренные** field-цифры.

## Артефакты

```text
docs/verification/windows-asr-latency-<YYYY-MM-DD>/
  report.json
  report.md
```

Схема и определения: `docs/design/asr-latency-windows-task33-ru.md`.
Процедура (legacy): `docs/verification/windows-asr-latency-procedure-ru.md`.
