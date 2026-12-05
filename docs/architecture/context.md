# C1 — System context

**Статус:** поставлено (v0.1.21). Полный снимок: [`README.md`](README.md).

```mermaid
C4Context
    title jazz-scribe — System Context (shipped)

    Person(host, "Организатор / пользователь", "Windows 10/11 без админ-прав; локальные секреты")
    Person(participants, "Участники встречи", "Видят бота; речь транскрибируется подорожно")

    System(jazz_scribe, "jazz-scribe", "Бот-протоколист: SaluteJazz join, per-participant ASR CPU, LLM-протокол")

    System_Ext(salutejazz, "SaluteJazz", "ВКС: комната, участники, медиа")
    System_Ext(llm_remote, "LLM API (опционально)", "GigaChat / OpenAI-совместимый remote при allow_cloud")
    System_Ext(llm_local, "Локальный LLM (опционально)", "Ollama / llama.cpp / LM Studio")
    System_Ext(hf, "Model downloads", "GigaAM / Hugging Face Whisper weights")
    System_Ext(jev, "Selectel AIG Jev", "Opt-in protocol judge /decisions")

    Rel(host, jazz_scribe, "Конфиг, комната, запуск")
    Rel(jazz_scribe, salutejazz, "Guest join + PCM/events")
    Rel(participants, salutejazz, "Участвуют во встрече")
    Rel(jazz_scribe, llm_remote, "Протокол при allow_cloud")
    Rel(jazz_scribe, llm_local, "Протокол на loopback")
    Rel(jazz_scribe, hf, "Первый download весов")
    Rel(jazz_scribe, jev, "evals loop --jev")
    Rel(jazz_scribe, host, "meetings/, logs/, models/")
```

## Границы

- Внутри: bridge/Chromium, ASR, polish, protocol, selftest/evals, локальные артефакты.
- Снаружи: SaluteJazz, опциональные LLM, загрузки весов, opt-in Jev.
- Секреты и записи не покидают машину, кроме явного облачного LLM / Jev.
