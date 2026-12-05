# Architecture Decision Records (MADR)

Формат: [MADR](https://adr.github.io/madr/). Файлы: `NNNN-short-title.md`.  
Статусы: `proposed` → `accepted` | `rejected` | `superseded by NNNN`.

Значимые решения — **новым** ADR; accepted не переписываются.

## Index

| ID | Title | Status |
|----|-------|--------|
| [0000](0000-template.md) | Template | — |
| [0001](0001-salutejazz-connection.md) | SaluteJazz join / per-participant audio (Web SDK); `JAZZ_SDK_KEY` | proposed |
| [0002](0002-asr-on-cpu.md) | Default CPU ASR (GigaAM-v3 + Silero; whisper fallback) | proposed |
| [0003](0003-llm-provider-layer.md) | LLM provider abstraction + protocol JSON (local default; cloud optional) | **accepted** |
| [0004](0004-windows-portable-packaging.md) | No-admin portable Windows packaging | **accepted** |
| [0005](0005-implementation-language.md) | Python pipeline + JS/Chromium bridge | **accepted** |
| [0006](0006-ipc-v1.1-control-channel.md) | IPC v1.1 duplex control channel (chat / scribe) | **accepted** |

## Notes

- Live join / PCM: **pending** тестовой комнаты; прототипы SDK — на новых агентах с `JAZZ_SDK_KEY` в окружении.
- Ключ Studio: только env / gitignored file; ротация при утечке — [runbook](../runbook/README.md).
