# Полевой smoke: portable Ollama + GigaChat (T12 / T13) — шаблон

Дата заполнения: ____-__-__ (Europe/Moscow).  
Машина: Windows ____ / PowerShell ____.  
Сборка / commit: ________.  
**Не gate CI.** Реальный Ollama / GigaChat в этой среде агента **не** проверялись.

## T12 — Ollama portable (обязательный field)

| Шаг | Команда / действие | Ожидание | Факт |
|-----|-------------------|----------|------|
| 0 | Заполнить `packaging/ollama.manifest.json` (version/url/sha256) на машине с сетью | `pin_status=filled`, sha256 hex 64 | |
| 1 | `jazz-scribe.cmd llm ollama-install --app-home <HOME>` | `INSTALL_STATE=ok`, есть `runtime\ollama\ollama.exe` | |
| 2 | `jazz-scribe.cmd llm ollama-serve --app-home <HOME>` | `running=True`, loopback `127.0.0.1:11434` | |
| 3 | `jazz-scribe.cmd llm pull --model qwen2.5:1.5b-instruct-q4_K_M` | прогресс %, `PULL_RECEIPT.json` | |
| 4 | `jazz-scribe.cmd protocol … --provider hybrid --base-url http://127.0.0.1:11434 --model …` | protocol.md без секретов | |
| 5 | `jazz-scribe.cmd llm ollama-stop` | наш PID остановлен; чужой Ollama не убит | |

Примечания / логи (без ключей):

```
```

## T13 — GigaChat optional (только у заказчика)

| Шаг | Действие | Ожидание | Факт |
|-----|----------|----------|------|
| 1 | `JAZZ_LLM_API_KEY` только в `.env` / Cursor Secrets | значение **не** в git/логах | |
| 2 | `protocol --provider gigachat --allow-cloud --base-url https://<gateway>/v1 --model <id>` | успех или явная ошибка gateway | |
| 3 | Без `--allow-cloud` | exit 2 / allow_cloud | |

v1 = OpenAI-compatible gateway (нативный Sber OAuth — follow-up).

## Вердикт

- T12: pass / fail / skipped  
- T13: pass / fail / skipped  
