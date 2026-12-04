# Портативная сборка Windows (M4 / ADR-0004)

## Раскладка zip

```text
jazz-scribe/
  jazz-scribe.cmd          # основной лаунчер (без admin / без Bypass)
  jazz-scribe.ps1          # опционально
  README.txt               # 5 шагов
  runtime/python/          # embeddable CPython + site-packages
  runtime/node/            # portable Node
  runtime/browser/         # bundled Chromium (Playwright), если собран без -SkipBrowser
  bridge/                  # SaluteJazz JS-мост
  models/manifest.json     # веса качаются отдельно
  meetings/  logs/
```

Сборка: `pwsh ./scripts/package-windows.ps1` на `windows-latest` → `dist/jazz-scribe-<ver>-win-x64.zip`.

## Команды лаунчера

```bat
jazz-scribe.cmd --self-check
jazz-scribe.cmd --fetch-models --profile balanced
jazz-scribe.cmd simulate --asr mock --asr-profile fast
jazz-scribe.cmd serve-ingest --asr auto --asr-profile balanced
```

Session PATH только внутри `.cmd` (не machine PATH, не HKLM).

## Профили скорости ASR

| Profile | Назначение |
|---------|------------|
| `fast` | Меньшая модель / запас по RTF при перегрузке |
| `balanced` | Default |
| `quality` | Лучший WER в CPU-бюджете |

Подсказка даунгрейда при лаге очереди сегментов: `jazz_scribe.asr.profiles.suggest_profile_downgrade`. Логируйте смену профиля; не молча теряйте качество без записи в `events.jsonl` (follow-up pipeline hook).

## Устойчивость / reconnect

1. **Ingest TCP** (`serve-ingest`): при обрыве моста уже сброшенные строки `transcript.jsonl` / `transcript.md` сохраняются в `meetings/<id>/`. Перезапустите bridge с тем же `--meeting-id`.
2. **Bridge → Python**: клиент должен повторять connect к `127.0.0.1:8765` с backoff (см. `bridge/`); не пересоздавайте meeting folder без нужды.
3. **Живая комната**: при kick/lobby — повторный join через SDK после восстановления сети; секреты комнаты только из env/Secrets.
4. **ASR OOM / exception**: сегмент логируется как ошибка; предыдущие flushed lines не откатываются.
5. **Офлайн после fetch**: `--self-check` и `simulate --asr mock` не требуют сети; реальные движки нуждаются в весах в `models/` или кэше движка.

## Чистая учётка (чеклист)

См. [`docs/research/windows-packaging.md`](../research/windows-packaging.md) §7: non-admin, `ExecutionPolicy=Restricted`, нет Python/Node в machine PATH, нет UAC при `--self-check`.
