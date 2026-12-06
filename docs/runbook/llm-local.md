# Runbook: локальные LLM для протокола (CPU, portable)

Цель: запуск `jazz-scribe protocol` через локальный OpenAI-compatible endpoint без админ-прав.

## 1) Рекомендуемая компактная модель

- Базовый профиль: `qwen2.5:1.5b-instruct` (Ollama, CPU).
- Для более качественной сводки при достаточной RAM: `qwen2.5:3b-instruct`.
- По умолчанию в `LlmConfig.model`: `qwen2.5:1.5b-instruct-q4_K_M` (portable-local-first).

## 2) Ollama (localhost:11434)

Linux/macOS:

```bash
ollama serve
ollama pull qwen2.5:1.5b-instruct
```

Windows (portable ZIP без админ-прав):

1. Распаковать Ollama в каталог пользователя.
2. Запустить локальный сервер Ollama.
3. Загрузить модель `qwen2.5:1.5b-instruct`.

## 3) llama.cpp (альтернатива)

Поддерживается любой OpenAI-compatible endpoint. Пример:

```bash
llama-server -m ./models/qwen2.5-1.5b-instruct-q4_k_m.gguf --host 127.0.0.1 --port 11434
```

В `jazz-scribe` указать:

- `--provider openai_compatible`
- `--base-url http://127.0.0.1:11434/v1`
- `--model <id модели, который ждёт endpoint>`

## 4) Запуск генерации протокола

```bash
python -m jazz_scribe protocol \
  --meetings-root docs/verification/live-asr-whisper-2026-12-05 \
  --meeting-id live-asr-whisper-1 \
  --provider openai_compatible \
  --base-url http://127.0.0.1:11434/v1 \
  --model qwen2.5:1.5b-instruct
```

## 5) Политика cloud-провайдеров

- По умолчанию: `allow_cloud=false`.
- GigaChat и удалённые endpoint'ы включаются только явным opt-in.
- Секреты только через env/Cursor Secrets (не в repo, не в чат).

## 6) Провайдеры (Round 8)

| `--provider` | Куда стучится | Когда |
|---|---|---|
| `none` | extractive only | **дефолт продукта/CI** |
| `ollama` | `POST /api/chat` | локальный Ollama |
| `openai_compatible` | `POST /v1/chat/completions` | Ollama/llama.cpp OpenAI-compat |
| `hybrid` | rules → LLM verify | локальный verify/normalize (CLI `--provider hybrid`) |
| `hybrid_v2` | rules decisions + LLM actions | Round 10; через `LlmConfig` / `eval_protocol_llm.py` (пока не в CLI choices) |

Cloud: только `--allow-cloud` + non-loopback URL + env `JAZZ_LLM_API_KEY`.

## 7) Дефолт (Round 9 / ADR 0012)

| Ситуация | `llm.provider` |
|---|---|
| Нет endpoint / CI / offline | **`none`** (extractive) — продуктовый дефолт |
| Локальный Ollama / llama.cpp на loopback | рекомендовать **`hybrid`** |
| Облако / remote URL | только `allow_cloud=true` + ключ — **никогда** по умолчанию |

Полный LLM (`openai_compatible` / `ollama` без hybrid) на Qwen2.5-1.5B поднимает action_f1 на probe, но **ломает decision_recall** — не дефолт.

Честные цифры Round 9: [`protocol-llm-hybrid-round9-2026-12-06.json`](../verification/protocol-llm-hybrid-round9-2026-12-06.json), ADR [`0012`](../adr/0012-protocol-default-rules-vs-hybrid.md).

## 8) Утренний eval (Ollama или llama.cpp)

Тот же набор метрик (`published` / `honest` / floors).

### 8.1 Ollama

```bash
ollama serve
ollama pull qwen2.5:1.5b-instruct-q4_K_M   # или qwen2.5:3b-instruct-q4_K_M при ≥8 GiB free

python scripts/eval_protocol_llm.py --provider none --split all
python scripts/eval_protocol_llm.py --provider ollama \
  --model qwen2.5:1.5b-instruct-q4_K_M --split probe
python scripts/eval_protocol_llm.py --provider hybrid \
  --model qwen2.5:1.5b-instruct-q4_K_M --split probe \
  --out docs/verification/protocol-llm-morning-eval.json
```

### 8.2 llama.cpp (OpenAI-compat), как в Round 9 на ВМ

```bash
# веса НЕ в git — положить вне репо, напр. /tmp/jazz-llm-models/
pip install 'llama-cpp-python[server]'
python -m llama_cpp.server \
  --model /tmp/jazz-llm-models/qwen2.5-1.5b-instruct-q4_k_m.gguf \
  --host 127.0.0.1 --port 11434 --n_ctx 4096 --n_threads 4 --chat_format chatml

python scripts/eval_protocol_llm.py --provider openai_compatible \
  --base-url http://127.0.0.1:11434/v1 \
  --model qwen2.5-1.5b-instruct-q4_k_m --split probe
python scripts/eval_protocol_llm.py --provider hybrid \
  --base-url http://127.0.0.1:11434/v1 \
  --model qwen2.5-1.5b-instruct-q4_k_m --split probe
```

**Ожидание на CPU (1.5B Q4):** ~20–30 s/вызов; probe (12) ~4–5 мин; validation (10) ~4–5 мин; полный `dev` (60) ~20–25 мин на режим. RSS сервера ~3.5–4 GiB.

Логи HTTP: status/bytes/elapsed — без текста встречи.

## 9) Диагностика

- `LLM unreachable`: проверить, что endpoint поднят и доступен по loopback.
- `llm_failed:ProtocolValidationError`: модель вернула невалидный JSON, сработал fallback на extractive.
- Проверить `meta.elapsed_ms` в `protocol.json` для оценки времени генерации.
