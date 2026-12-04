# LLM итоги протокола (локально) — Implementation Plan

> **For agentic workers:** execute task-by-task with TDD. Issue: #23. ADR-0003.

**Goal:** Сделать генерацию протокола (summary, решения, поручения с owner/deadline) рабочей через LLM на CPU, проверенной на реальном ASR-транскрипте и синтетическом длинном русском.

**Architecture:** Усилить существующий `ProtocolBuilder` + OpenAI-compatible провайдер: улучшенные RU-промпты, строгая JSON-валидация, repair→extractive fallback, тайминги в `meta`, рекомендованная компактная модель (Qwen2.5 instruct q4), документация портативной настройки Ollama/llama.cpp. GigaChat — опциональный облачный путь, в CI только моки.

**Tech Stack:** Python 3.12, stdlib HTTP client, Ollama/llama.cpp OpenAI-compatible, pytest.

## Global Constraints

- Windows portable / no-admin; secrets only via env names
- Default local-first: `openai_compatible` loopback or `none`; `allow_cloud=false`
- Never commit secrets; never log API keys
- One PR ↔ #23 (`Closes #23`)
- Russian prompts and protocol language

---

### Task 1: Stricter schema validation + repair path tests

**Files:**
- Modify: `src/jazz_scribe/llm/schema.py`
- Modify: `src/jazz_scribe/llm/builder.py`
- Test: `tests/test_llm_protocol.py`, `tests/test_llm_schema.py`

- [ ] Fail on empty required strings when mode is LLM (not extractive)
- [ ] Normalize open_questions object→string
- [ ] On validation failure after repair → extractive with warning
- [ ] Unit tests for invalid JSON / missing fields / repair success

### Task 2: Russian prompts + recommended model defaults

**Files:**
- Modify: `src/jazz_scribe/prompts/ru/*.txt` and root `prompts/ru/*.txt`
- Modify: `src/jazz_scribe/llm/config.py` (default model id)
- Test: prompt content smoke / builder uses package prompts

### Task 3: Timing meta + CLI flags

**Files:**
- Modify: `builder.py`, `cli.py`
- Test: `meta.elapsed_ms` present

### Task 4: Golden synthetic long RU + live ASR fixture harness

**Files:**
- Create: `testdata/protocol/golden/g01_standup/*`, `g03_long_ru/*`
- Create: `tests/test_llm_golden_extractive.py`
- Create: `tests/test_llm_live_fixture.py` (extractive always; optional live LLM if `JAZZ_LLM_LIVE=1`)
- Docs verification report under `docs/verification/`

### Task 5: GigaChat mock tests + docs runbook

**Files:**
- Modify: `tests/test_llm_protocol.py` (GigaChat via mock HTTP)
- Create: `docs/runbook/llm-local.md`
- Update: `docs/config/README.md`, `CHANGELOG.md`, `docs/backlog.md`

### Task 6: Live local model smoke (agent VM)

- Install portable Ollama or llama.cpp in user profile
- Pull `qwen2.5:1.5b-instruct` (or 3b if RAM allows)
- Run protocol on live ASR transcript + golden; record wall time
- Write `docs/verification/llm-protocol-report-2026-12-05.md`
