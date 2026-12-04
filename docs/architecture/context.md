# C1 — System context

**Status:** proposed (pending ADR)

```mermaid
C4Context
    title jazz-scribe — System Context (proposed)

    Person(host, "Организатор / пользователь", "Запускает бота на Windows без админ-прав; хранит секреты локально")
    Person(participants, "Участники встречи", "Видят бота в комнате; их речь транскрибируется")

    System(jazz_scribe, "jazz-scribe", "Бот-протоколист: join SaluteJazz, per-participant ASR (CPU), протокол через настраиваемый LLM")

    System_Ext(salutejazz, "SaluteJazz", "ВКС: комната, участники, медиапотоки")
    System_Ext(llm_remote, "LLM API (опционально)", "OpenAI-совместимый endpoint / GigaChat / др.")
    System_Ext(llm_local, "Локальный LLM (опционально)", "Ollama / llama.cpp / LM Studio на машине пользователя")

    Rel(host, jazz_scribe, "Конфиг, ссылка/пароль комнаты, запуск")
    Rel(jazz_scribe, salutejazz, "Гостевой вход как видимый участник; аудио и события")
    Rel(participants, salutejazz, "Участвуют во встрече")
    Rel(jazz_scribe, llm_remote, "Запрос протокола (если выбран облачный провайдер)")
    Rel(jazz_scribe, llm_local, "Запрос протокола (если выбран локальный провайдер)")
    Rel(jazz_scribe, host, "Папка meetings/: транскрипт, протокол, журналы")
```

## Границы

- Внутри системы: join/bridge, ASR, формирование протокола, локальные артефакты.
- Снаружи: SaluteJazz, опциональные LLM, пользователь и участники.
- Секреты и записи встреч не покидают машину пользователя, кроме явного вызова внешнего LLM API (настраивается).
