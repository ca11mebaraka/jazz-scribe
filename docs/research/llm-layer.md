# Spike 3. LLM-слой для протокола встречи (jazz-scribe)

Дата: 2024-12-04.  
Роль: LLM/NLP-инженер.  
Статус: research complete → ADR `docs/adr/0003-llm-provider-layer.md`.  
Код продукта не пишем; только контракты, схемы, стратегия и план оценки.

## 1. Краткий вывод (рекомендация)

**Принять единый Python-интерфейс `LLMProvider`** с тремя реализациями:

| Режим | Назначение | Когда включать |
|---|---|---|
| `openai_compatible` | Любой OpenAI-compatible `/v1/chat/completions` (Ollama, llama.cpp server, LM Studio, vLLM, облачные совместимые) | **Рекомендуемый дефолт для локального CPU** |
| `gigachat` (и расширяемый `russian_cloud`) | GigaChat API (частично OpenAI-совместим; свой OAuth / `response_format`) | По решению заказчика о допустимости внешних API |
| `none` | Без LLM: транскрипт + extractive summary | Offline, политика запрета API, или fallback при ошибке |

**Промпты на русском**, вывод — **валидируемый JSON** по схеме `MeetingProtocol`, затем рендер в `protocol.md`.  
Для длинных встреч — **иерархическая суммаризация** (чанки → частичные протоколы → merge).  
Секреты только из **env / защищённого хранилища пользователя**, никогда из репозитория.

**Блокер политики:** разрешены ли внешние облачные LLM (GigaChat и др.) для текста встреч — **решение заказчика**. До ответа дефолт: `openai_compatible` → localhost **или** `none`.

## 2. Целевой артефакт протокола

После встречи пайплайн строит объект и файлы:

- `protocol.json` — каноническая структура (ниже);
- `protocol.md` — человекочитаемый рендер из JSON;
- опционально `.docx` / `.html` (вне scope M1).

Обязательные секции (из ТЗ):

1. Тема (`topic`)
2. Участники (`participants`)
3. Краткое резюме (`summary`)
4. Ключевые обсуждения (`key_discussions`)
5. Решения (`decisions`)
6. Договорённости / action items (`action_items`: кто / что / срок)
7. Открытые вопросы (`open_questions`)

## 3. JSON Schema протокола

Каноническая схема (draft 2020-12-совместимая по смыслу; в коде — Pydantic v2 / jsonschema):

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://jazz-scribe.local/schemas/meeting-protocol.v1.json",
  "title": "MeetingProtocol",
  "type": "object",
  "additionalProperties": false,
  "required": [
    "schema_version",
    "language",
    "topic",
    "participants",
    "summary",
    "key_discussions",
    "decisions",
    "action_items",
    "open_questions",
    "meta"
  ],
  "properties": {
    "schema_version": { "type": "string", "const": "1.0" },
    "language": { "type": "string", "enum": ["ru"], "default": "ru" },
    "topic": {
      "type": "string",
      "description": "Тема встречи одной фразой; если не названа явно — краткая формулировка по содержанию"
    },
    "participants": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": ["name"],
        "properties": {
          "name": { "type": "string" },
          "role": { "type": ["string", "null"] },
          "joined_at": { "type": ["string", "null"], "format": "date-time" },
          "left_at": { "type": ["string", "null"], "format": "date-time" }
        }
      }
    },
    "summary": {
      "type": "string",
      "description": "Краткое резюме 3–8 предложений на русском"
    },
    "key_discussions": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": ["title", "points"],
        "properties": {
          "title": { "type": "string" },
          "points": {
            "type": "array",
            "items": { "type": "string" },
            "minItems": 1
          }
        }
      }
    },
    "decisions": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": ["text"],
        "properties": {
          "text": { "type": "string" },
          "decided_by": { "type": ["string", "null"] },
          "rationale": { "type": ["string", "null"] }
        }
      }
    },
    "action_items": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": ["what", "owner", "deadline", "status"],
        "properties": {
          "what": { "type": "string" },
          "owner": {
            "type": ["string", "null"],
            "description": "Имя ответственного; null если не назван"
          },
          "deadline": {
            "type": ["string", "null"],
            "description": "Срок как сказано (дата/«к пятнице»/null)"
          },
          "status": {
            "type": "string",
            "enum": ["open", "done", "unclear"]
          }
        }
      }
    },
    "open_questions": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": ["question"],
        "properties": {
          "question": { "type": "string" },
          "raised_by": { "type": ["string", "null"] },
          "context": { "type": ["string", "null"] }
        }
      }
    },
    "meta": {
      "type": "object",
      "additionalProperties": false,
      "required": ["provider", "model", "mode", "generated_at"],
      "properties": {
        "provider": { "type": "string" },
        "model": { "type": ["string", "null"] },
        "mode": {
          "type": "string",
          "enum": ["full", "hierarchical_partial", "hierarchical_merge", "extractive"]
        },
        "generated_at": { "type": "string", "format": "date-time" },
        "chunk_id": { "type": ["string", "null"] },
        "source_span": {
          "type": ["object", "null"],
          "properties": {
            "start_ts": { "type": "string" },
            "end_ts": { "type": "string" }
          }
        },
        "warnings": {
          "type": "array",
          "items": { "type": "string" }
        }
      }
    }
  }
}
```

Правила извлечения (заложить в system prompt):

- Не выдумывать факты, имена, сроки; при сомнении — `null` / `status: unclear` / `open_questions`.
- Action item без ответственного: `owner: null`, не подставлять «команду».
- Язык полей — русский (кроме имён собственных и технических идентификаторов).

## 4. Интерфейс провайдера (sketch)

```python
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Protocol, runtime_checkable


class ProviderKind(str, Enum):
    OPENAI_COMPATIBLE = "openai_compatible"
    GIGACHAT = "gigachat"
    NONE = "none"


@dataclass(frozen=True)
class ChatMessage:
    role: str  # system | user | assistant
    content: str


@dataclass(frozen=True)
class CompletionRequest:
    messages: list[ChatMessage]
    temperature: float = 0.2
    max_tokens: int | None = 4096
    # JSON Schema object for MeetingProtocol (or partial)
    response_schema: Mapping[str, Any] | None = None
    # Soft budget for local CPU models (chars ≈ tokens*~2 for RU)
    max_input_chars: int | None = None


@dataclass(frozen=True)
class CompletionResult:
    text: str
    model: str | None
    usage: Mapping[str, int] = field(default_factory=dict)
    raw: Mapping[str, Any] | None = None


@runtime_checkable
class LLMProvider(Protocol):
    kind: ProviderKind

    def complete(self, request: CompletionRequest) -> CompletionResult:
        """Blocking chat completion. Must not log secrets or full prompts with PII to shared logs by default."""
        ...

    def healthcheck(self) -> bool:
        ...


class BaseLLMProvider(ABC):
    """Optional ABC for shared retries / JSON repair hooks."""

    kind: ProviderKind

    @abstractmethod
    def complete(self, request: CompletionRequest) -> CompletionResult: ...

    def healthcheck(self) -> bool:
        try:
            r = self.complete(
                CompletionRequest(
                    messages=[ChatMessage(role="user", content="ping")],
                    max_tokens=8,
                    temperature=0,
                )
            )
            return bool(r.text)
        except Exception:
            return False


class OpenAICompatibleProvider(BaseLLMProvider):
    """HTTP POST {base_url}/chat/completions; Authorization: Bearer $API_KEY if set."""
    kind = ProviderKind.OPENAI_COMPATIBLE
    # base_url, model, api_key_env, timeout, verify_ssl from config


class GigaChatProvider(BaseLLMProvider):
    """Native GigaChat client or OpenAI SDK with base_url=https://api.giga.chat/v1.
    Auth: short-lived access token from credentials in env (GIGACHAT_CREDENTIALS / scope).
    Prefer response_format=json_schema when available; else instruct + parse.
    """
    kind = ProviderKind.GIGACHAT


class NoLLMProvider(BaseLLMProvider):
    """Does not call a model. ProtocolBuilder uses ExtractiveSummarizer instead.
    complete() raises NotImplementedError — orchestrator must branch on kind==NONE.
    """
    kind = ProviderKind.NONE

    def complete(self, request: CompletionRequest) -> CompletionResult:
        raise RuntimeError("NoLLMProvider does not support complete(); use extractive path")

    def healthcheck(self) -> bool:
        return True


def build_provider(cfg: Mapping[str, Any]) -> LLMProvider:
    """Factory from user config. Secrets resolved via os.environ[cfg['api_key_env']]."""
    ...
```

Конфигурация (черновик ключей, не секреты):

```yaml
llm:
  provider: openai_compatible   # openai_compatible | gigachat | none
  model: qwen2.5:7b-instruct
  base_url: http://127.0.0.1:11434/v1
  api_key_env: JAZZ_SCRIBE_LLM_API_KEY   # имя переменной, не значение
  temperature: 0.2
  max_tokens: 4096
  context_limit_tokens: 4096             # жёсткий лимит для локального CPU
  context_limit_chars: 12000             # запасной лимит, если токенизатор недоступен
  timeout_sec: 120
  prompts_dir: prompts/ru                # файлы шаблонов
  allow_cloud: false                     # пока заказчик не разрешил — false
```

Секреты:

| Переменная (пример) | Назначение |
|---|---|
| `JAZZ_SCRIBE_LLM_API_KEY` | Bearer для OpenAI-compatible |
| `GIGACHAT_CREDENTIALS` | Authorization key GigaChat |
| `GIGACHAT_SCOPE` | `GIGACHAT_API_PERS` / `B2B` / `CORP` |

Значения не коммитить, не писать в `transcript.*` / `protocol.*` meta, не печатать в issue/CI логах. В meta протокола — только `provider`, `model`, `mode`.

## 5. Шаблоны промптов (русский)

Подход: **файловые шаблоны** (Jinja2 или `str.format_map`) в `prompts/ru/`, без хардкода длинных строк в Python. Версионируются в репозитории (без секретов).

Файлы:

| Файл | Роль |
|---|---|
| `system_protocol.txt` | Роль протоколиста, правила анти-галлюцинаций, требование JSON |
| `user_protocol_chunk.txt` | Один фрагмент транскрипта + метаданные участников |
| `user_protocol_merge.txt` | Слияние N частичных JSON-протоколов |
| `user_topic_only.txt` | (опц.) уточнение темы, если пустая |

Пример `system_protocol.txt` (сокращённо):

```text
Ты — протоколист деловых встреч. Язык ответа: русский.
По транскрипту сформируй структурированный протокол строго в JSON по переданной схеме.
Правила:
- Используй только факты из транскрипта и списка участников.
- Не выдумывай решения, сроки и ответственных.
- Если срок или ответственный не названы явно — ставь null.
- Формулируй кратко и нейтрально.
- Верни только JSON-объект, без Markdown и пояснений.
```

Пример `user_protocol_chunk.txt`:

```text
Метаданные встречи:
- Дата/время начала: {{ meeting_started_at }}
- Участники: {{ participants_csv }}

Фрагмент транскрипта ({{ span_start }} – {{ span_end }}):
{{ transcript_chunk }}

Верни JSON протокола для ЭТОГО фрагмента (mode=hierarchical_partial).
Пустые массивы допустимы, если в фрагменте нет решений/задач.
```

Параметры температуры/max_tokens — из конфига; шаблон подставляет только контент.

**Structured output:**

1. Если провайдер поддерживает `response_format.json_schema` (OpenAI-совместимые с поддержкой; GigaChat — да по доке) — передавать схему.
2. Иначе: system + «только JSON» + пост-валидация jsonschema/Pydantic.
3. При ошибке парсинга: один retry с сообщением «исправь JSON под схему» + truncated invalid payload; затем fallback к extractive + `meta.warnings`.

## 6. Чанкинг и иерархическая суммаризация

### Зачем

Локальные CPU-модели (7B Q4 и меньше) часто ограничены **2k–8k** токенами. Часовая встреча с 5+ участниками легко даёт 15–40k токенов транскрипта.

### Алгоритм

```
transcript.jsonl (хронологическая лента)
        │
        ▼
 1. Chunker: режет по лимиту контекста
    - budget = context_limit_tokens * safety (0.6–0.7) − system − schema − response reserve
    - границы: по времени (N минут) И/ИЛИ по числу символов, с перекрытием ~5–10%
    - не рвать реплику посередине
        │
        ▼
 2. Для каждого чанка: LLM → MeetingProtocol (mode=hierarchical_partial)
        │
        ▼
 3. Если чанков 1: это финальный протокол (mode=full)
    Если чанков >1: Merge
        - батчами (например ≤6 частичных JSON в один merge-вызов)
        - рекурсивно, пока не останется один
        - merge-промпт: дедуп решений/задач, объединение обсуждений, единая тема/summary
        │
        ▼
 4. Validate → protocol.json → render protocol.md
```

**Оценки бюджета (ориентир, калибровать на golden):**

| `context_limit_tokens` | Целевой размер чанка (символы RU) | Типичная длительность чанка |
|---|---|---|
| 2048 | 2.5–4k | ~5–10 мин речи |
| 4096 | 6–10k | ~10–20 мин |
| 8192 | 12–18k | ~20–40 мин |

Overlap: последние ~30–60 с предыдущего чанка в следующий, чтобы не терять action items на границе.

**Порядок merge:** хронологический; при конфликте формулировок предпочитать более конкретную (с owner/deadline); дубликаты action items сливать по нормализованному `what`+`owner`.

## 7. Режим без LLM (extractive fallback)

Триггеры: `provider: none`, `allow_cloud: false` и нет локального endpoint, ошибка LLM после retry, healthcheck fail.

`ExtractiveSummarizer`:

1. **Тема:** первая непустая строка заголовка из событий / эвристика по частым noun-фразам в первых N репликах; иначе «Встреча {date}».
2. **Участники:** из `participants.json` as-is.
3. **Summary:** lead sentences — первые 1–2 содержательные реплики + 3–5 предложений с наибольшим LexRank/TextRank (или простой TF‑IDF) по абзацам; без генерации.
4. **Key discussions:** группировка реплик в окна по 5–10 мин; заголовок = топ-keywords окна; points = top-scoring utterances (цитаты усечённые).
5. **Decisions / action items:** regex + словари маркеров RU:
   - решения: `(решили|принято|договорились|утвердили)\b`
   - задачи: `(возьм[уёт]|сдела[ею]|нужно|надо|к сроку|до \d|дедлайн|ответственн)`
   - owner: имя участника в той же / соседней реплике или обращение
   - deadline: даты, «до пятницы», «к концу недели»
6. **Open questions:** реплики с `?` и маркерами `(не ясно|вопрос|уточнить)`.

`meta.mode = extractive`, `meta.warnings` включает `"llm_unavailable"` / `"provider_none"`.  
Качество ниже абстрактивного — приемлемо как гарантированный offline-выход и для CI без ключей.

## 8. План оценки качества

### Golden-набор

Каталог `testdata/protocol/golden/` (синтетика + обезличенные сценарии, **без** реальных конфиденциальных встреч):

| ID | Сценарий | Длина | Особенности |
|---|---|---|---|
| `g01_standup` | короткий стендап | ~5 мин | 3 action items с owner |
| `g02_planning` | планирование спринта | ~25 мин | решения + сроки |
| `g03_long_mix` | длинная встреча | ~60+ мин | проверка hierarchical |
| `g04_no_decisions` | обсуждение без решений | ~10 мин | пустые decisions/actions |
| `g05_unclear_owners` | задачи без имён | ~10 мин | owner=null, не hallucinate |
| `g06_anglicisms` | RU + англицизмы | ~10 мин | термины сохраняются |

На каждый: `transcript.jsonl`, `participants.json`, `expected.protocol.json` (ручная разметка), `notes.md` (что критично).

### Метрики

| Метрика | Как считать | Порог M3 (черновик) |
|---|---|---|
| JSON validity | schema validate | 100% на golden |
| Field coverage | непустые required при наличии в expected | ≥ 0.9 |
| Action item F1 | нормализованный match `what` (token Jaccard ≥ 0.5) + owner exact/null | F1 ≥ 0.7 на g01–g02 |
| Decision recall | покрытие expected.decisions | ≥ 0.7 |
| Hallucination rate | entities в output ∉ transcript∪participants | ≤ 5% на размеченном subset |
| Latency | wall time protocol gen | облако ≤ 5 мин / 1ч встречи; локаль — зафиксировать baseline |
| Extractive smoke | `none` всегда даёт валидный protocol.json | 100% |

### Процесс

1. Зафиксировать промпт+схему v1 и прогнать golden на 1 облачной (если разрешат) и 1 локальной модели.
2. Регрессия в CI: schema + extractive path без сети; LLM-eval — optional job / nightly с секретами.
3. При смене промпта или модели — не понижать F1 action items на g01/g02 без ADR/changelog note.

## 9. Политика облачных API (нужно решение заказчика)

**Статус: awaiting customer decision.**

Вопросы Николаю Мелихову:

1. Разрешена ли отправка текста транскрипта во **внешние** LLM API (GigaChat, иные российские/зарубежные)?
2. Если да — whitelist провайдеров (только GigaChat? любой OpenAI-compatible cloud?).
3. Требования к обработке ПДн / корпоративный контур (on-prem GigaChat vs публичный API).
4. Допустим ли дефолт «только localhost / none» до явного opt-in `allow_cloud: true`?

**Рекомендация инженера до ответа:** `allow_cloud: false` в дефолтном конфиге; реализации `gigachat` и remote `base_url` остаются в коде, но включаются только после явного флага и заполненных env. Документировать в `privacy.md`.

## 10. Риски и открытые вопросы

| Риск | Митигация |
|---|---|
| Малые CPU-модели ломают JSON | schema mode / repair retry / extractive fallback |
| Потеря action items на границе чанков | overlap + merge dedup |
| Утечка секретов в логах | redaction; логировать только provider/model/latency/token counts |
| GigaChat auth / SSL / scope | отдельный provider; healthcheck при старте M3 |
| Расхождение partial→merge | golden `g03_long_mix`; метрики на merge output |
| Нет токенизатора для локальной модели | лимит в символах + консервативный коэффициент |

Открытые технические вопросы (не блокируют ADR proposed):

- Нужен ли отдельный провайдер YandexGPT / GigaChat-only vs generic `russian_cloud` plugin entrypoint — **оставить extension point**, реализовать GigaChat первым.
- Нужен ли streaming для UX прогресса протокола — отложить после M3.
- Точный дефолтный локальный model id — выбрать после smoke на целевом CPU (согласовать с ASR/packaging).

## 11. Связь с вехами

| Веха | Что делать |
|---|---|
| M1 | Этот spike + ADR 0003 (proposed) |
| M3 | Реализация providers, prompts, ProtocolBuilder, extractive, golden smoke |
| M4 | Latency/quality на 1–2 ч встречах, тюнинг chunk budgets |
| M5 | Документация конфигов, privacy, runbook переключения провайдера |

## 12. Рекомендация для ADR

Принять **proposed ADR 0003**: абстракция `LLMProvider` с `openai_compatible` | `gigachat` | `none`; русские шаблоны; JSON Schema `MeetingProtocol` v1; hierarchical summarization с context limits; extractive fallback; secrets via env; cloud usage gated by customer policy (`allow_cloud`).
