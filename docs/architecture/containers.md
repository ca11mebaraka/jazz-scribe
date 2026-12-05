# C2 — Containers

**Статус:** поставлено (v0.1.21). Мост: **Node ≥20 + Playwright Chromium** + бандл SaluteJazz Web SDK (не Electron как продуктовый выбор).

```mermaid
C4Container
    title jazz-scribe — Containers (shipped)

    Person(user, "Пользователь", "Windows 10/11, no admin")

    System_Boundary(js, "jazz-scribe (portable folder / app home)") {
        Container(bridge, "Jazz Bridge", "Node + Chromium + Web SDK", "Join, roster/chat, per-participant PCM → IPC")
        Container(pipeline, "Python Pipeline", "Python ≥3.11", "Ingest, VAD, ASR, polish, transcript, LLM, selftest/evals")
        ContainerDb(store, "Meeting Store", "Local FS", "meetings/<id>/ artifacts")
        ContainerDb(models, "Models & corpora", "Local FS", "models/, corpora/sova_rudevices/")
        Container(config, "Config & secrets", "env / .env / toml", "Комната, ASR/LLM, chat ACL")
    }

    System_Ext(sj, "SaluteJazz")
    System_Ext(llm, "LLM provider(s)")

    Rel(user, config, "Редактирует локально")
    Rel(user, pipeline, "jazz-scribe.cmd / CLI")
    Rel(pipeline, bridge, "spawn node; TCP duplex")
    Rel(bridge, sj, "WebRTC / SDK")
    Rel(bridge, pipeline, "TCP newline-JSON IPC v1.1")
    Rel(pipeline, store, "Incremental writes")
    Rel(pipeline, models, "Weights / SOVA cache")
    Rel(pipeline, llm, "Protocol (optional)")
    Rel(pipeline, config, "Reads settings")
    Rel(bridge, config, "Room / display name")
```

## Замечания

- Оба контейнера в одной портативной папке; updater сохраняет `models/`, `meetings/`, `logs/`, `runtime/browser`, `.env`.
- Веса ASR не в slim zip; GigaAM deps в portable с v0.1.21+.
- Stdio framing того же envelope возможен; **продуктовый** канал live — TCP `:8765`.
