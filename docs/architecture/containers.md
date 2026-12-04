# C2 — Containers

**Status:** proposed (pending ADR). Кандидаты моста: Node/Electron **или** Chromium + страница-обёртка с SaluteJazz Web SDK.

```mermaid
C4Container
    title jazz-scribe — Containers (proposed)

    Person(user, "Пользователь", "Windows 10/11, no admin")

    System_Boundary(js, "jazz-scribe (portable folder)") {
        Container(bridge, "Jazz Bridge", "Node/Electron or Chromium + Web SDK", "Вход в комнату, события участников, захват per-participant MediaStreamTrack → PCM")
        Container(pipeline, "Python Pipeline", "Python ≥3.11", "VAD, сегментация, ASR CPU, transcript writer, LLM protocol, meeting store")
        ContainerDb(store, "Meeting Store", "Local filesystem", "meetings/<id>/: participants, events, transcript, protocol")
        Container(config, "Config & secrets", "files + env", "Комната, имя бота, ASR/LLM профили; секреты вне git")
    }

    System_Ext(sj, "SaluteJazz")
    System_Ext(llm, "LLM provider(s)")

    Rel(user, config, "Редактирует локально")
    Rel(user, bridge, "Запускает .cmd / UI")
    Rel(user, pipeline, "Запускает / мониторит")
    Rel(bridge, sj, "WebRTC / SDK")
    Rel(bridge, pipeline, "Local WS or stdio: PCM + participant events")
    Rel(pipeline, store, "Incremental writes")
    Rel(pipeline, llm, "Protocol generation (optional)")
    Rel(pipeline, config, "Reads settings")
    Rel(bridge, config, "Reads room URL / display name")
```

## Замечания

- Оба контейнера упаковываются в одну портативную папку пользователя.
- Модели ASR/LLM-веса — каталог `models/` (в `.gitignore`).
- Пока ADR не приняты, это рабочая гипотеза архитектора, не контракт реализации.
