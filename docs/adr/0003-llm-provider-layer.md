---
status: accepted
date: 2026-12-04
accepted: 2026-12-04
deciders:
  - LLM/NLP engineer (author)
  - Architect (review)
  - Customer — cloud API policy (decided 2026-12-04); M3 implementation
consulted:
  - Coordinator
  - Privacy/security reviewer
---

# ADR 0003: LLM provider layer for meeting protocols

## Context and Problem Statement

jazz-scribe must produce a structured meeting protocol after a SaluteJazz call: topic, participants, summary, key discussions, decisions, action items (who / what / deadline), and open questions. The product requires:

- Configurable LLM backends: (a) any OpenAI-compatible endpoint including local Ollama / llama.cpp / LM Studio; (b) GigaChat and/or other Russian cloud APIs; (c) a no-LLM mode (transcript + extractive summary only).
- Russian-language prompts and default output language.
- Structured JSON suitable for rendering to `protocol.md`.
- Hierarchical summarization for long meetings under tight context windows on local CPU models.
- Secrets never stored in the repository.

We need an architectural decision for the provider abstraction, prompt/JSON contracts, chunking strategy, fallback behavior, evaluation approach, and cloud-data policy before M3 implementation.

Research basis: [docs/research/llm-layer.md](../research/llm-layer.md).

## Decision Drivers

- Windows 10/11 portable install, CPU-first, no admin rights.
- Operator must switch providers via config without code changes.
- Privacy: meeting text may be sensitive; external APIs need an explicit customer decision.
- Local small models: unreliable free-form prose → need schema validation and repair.
- Offline / CI / policy-denied environments must still produce a usable protocol artifact.
- Extensibility for additional Russian cloud providers without rewriting the pipeline.

## Considered Options

### Option A — Hard-code a single vendor SDK (e.g. only GigaChat or only OpenAI)

- Pros: fastest first demo if one API is guaranteed.
- Cons: violates multi-provider requirement; blocks local-only deployments; couples prompts to one client.

### Option B — Unified `LLMProvider` protocol + factory (`openai_compatible` / `gigachat` / `none`) with file-based Russian prompts, JSON Schema output, hierarchical chunk→merge, extractive fallback

- Pros: matches product constraints; local-first friendly; testable without network; clear extension point for more clouds.
- Cons: more interface surface; merge logic and eval set needed in M3.

### Option C — LangChain / LlamaIndex as the primary abstraction from day one

- Pros: rich ecosystem.
- Cons: heavy dependency for a portable CPU app; version churn; still need custom protocol schema, extractive path, and Windows packaging discipline. Can revisit later as an optional adapter, not the core contract.

## Decision Outcome

**Chosen option: B.**

Adopt a thin jazz-scribe-owned provider layer and protocol pipeline as specified below. Status of this ADR: **accepted** (implemented in M3); cloud-policy blocker below is **resolved**.

### Consequences

#### Positive

- One orchestration path (`ProtocolBuilder`) for all backends.
- Local OpenAI-compatible servers work with the same prompts as cloud.
- Guaranteed offline artifact via `none` / extractive fallback.
- Schema-first output enables stable `protocol.md` rendering and golden tests.

#### Negative

- Must maintain prompt templates and merge logic ourselves.
- GigaChat quirks (OAuth token TTL, `response_format` differences, SSL) need a dedicated adapter.
- Hierarchical merge can dilute nuance if chunk budgets are wrong — mitigated by golden eval and overlap.

#### Neutral

- Additional Russian clouds (e.g. YandexGPT) are not implemented in M3; extension point reserved.
- Exact default local model id deferred to CPU smoke tests with packaging/ASR peers.

## Customer decision (cloud API policy) — 2026-12-04

**Решение заказчика:** облачные LLM **разрешены** через API, но **приоритет у локальных** решений.

Defaults (обязательны для конфига и docs):

| Setting | Default | Notes |
|---------|---------|-------|
| `llm.provider` | **`none`** без endpoint; при живом loopback рекомендовать **`hybrid`** (см. [ADR 0012](0012-protocol-default-rules-vs-hybrid.md)) | Не облако |
| `llm.allow_cloud` | `false` | Облако только явным opt-in |
| Cloud providers (`gigachat`, remote OpenAI-compatible) | optional | Включаются конфигом + env credentials при `allow_cloud: true` |

- Код/CI дефолт: `provider=none` (`LlmConfig`). При наличии локального endpoint оператор включает `hybrid` (не auto-cloud).
- Облако — **опциональный** провайдер, не default и не единственный путь.
- Режим `none` (extractive) остаётся first-class для offline / CI / отказа от LLM.  
  Уточнение дефолта Round 9: **[ADR 0012](0012-protocol-default-rules-vs-hybrid.md)**.
- Передача текста встречи во внешний API допускается только после явного выбора облачного провайдера пользователем; зафиксировать в `privacy.md` / config.

## Design

### Provider interface

Python `Protocol` / ABC with factory `build_provider(config)`:

| `provider` | Behavior |
|---|---|
| `openai_compatible` | `POST {base_url}/chat/completions`; optional Bearer from env name in config |
| `gigachat` | GigaChat credentials from env; prefer native/`json_schema` structured output; OpenAI-compatible base URL allowed where documented |
| `none` | No remote calls; orchestrator uses extractive summarizer |

Shared request/response DTOs: `ChatMessage`, `CompletionRequest` (includes optional JSON Schema), `CompletionResult`. Providers must not log API keys or full PII prompts by default.

Sketch and config keys: see research spike §§4–5.

### Prompts

- Russian templates under a configurable `prompts_dir` (default `prompts/ru/`).
- System prompt defines protocolista role, anti-hallucination rules, JSON-only contract.
- Separate user templates for chunk protocol and hierarchical merge.
- Temperature, max tokens, context limits come from config, not from templates.

### JSON protocol contract

Canonical `MeetingProtocol` schema version `1.0` with fields:

`topic`, `participants`, `summary`, `key_discussions`, `decisions`, `action_items` (`what`, `owner`, `deadline`, `status`), `open_questions`, `meta`.

Full schema: research spike §3. Validated with Pydantic/jsonschema before writing `protocol.json` / rendering `protocol.md`.

### Chunking and hierarchy

1. Estimate input budget from `context_limit_tokens` (and/or `context_limit_chars`) with safety margin for system prompt, schema, and completion.
2. Split chronological transcript on utterance boundaries with small time overlap.
3. Run protocol extraction per chunk (`meta.mode = hierarchical_partial`).
4. Recursively merge partial JSON protocols (`hierarchical_merge`) until one document remains (`full` when single-chunk).
5. On parse failure: one repair retry; then degrade to extractive and record `meta.warnings`.

### No-LLM fallback

`ExtractiveSummarizer` builds a schema-valid protocol from participants + transcript using lead/centroid sentences, time-window discussion grouping, and Russian regex/marker rules for decisions, action items, and questions. Used for `provider: none` and as failure fallback.

### Secrets

- Config stores **environment variable names**, never secret values.
- Examples: `JAZZ_SCRIBE_LLM_API_KEY`, `GIGACHAT_CREDENTIALS`, `GIGACHAT_SCOPE`.
- Forbidden in git, CI logs, issues, and meeting output files.

### Quality evaluation

- Golden transcripts under `testdata/protocol/golden/` (synthetic / anonymized).
- Metrics: JSON validity, action-item F1, decision recall, hallucination rate, latency budgets.
- CI: schema + extractive always; live LLM jobs optional/nightly when secrets exist.

Detail: research spike §8.

## Compliance / Privacy Notes

- Bot presence and recording notice remain product requirements (out of scope of provider internals but binding for deployment docs).
- Enabling cloud providers transfers meeting content to a third party — require customer approval and documentation in `privacy.md` before recommending cloud defaults.
- Local-only mode must remain a first-class path for regulated environments.

## Pros and Cons of the Options

### Option A — Single vendor

- Good, if only one API will ever be allowed.
- Bad, because it fails local CPU and no-LLM requirements.
- Bad, because provider lock-in blocks M3 acceptance criteria (“switch by config”).

### Option B — Thin multi-provider layer (chosen)

- Good, covers all mandated backends and offline mode.
- Good, keeps portable dependency footprint small.
- Bad, requires in-house merge/eval work (accepted for M3).

### Option C — Framework-first (LangChain et al.)

- Good, faster experimentation with many integrations.
- Bad, packaging/weight/version risk on locked-down Windows CPU installs.
- Bad, still needs the same schema, prompts, and extractive path.

## More Information

- Research spike: [docs/research/llm-layer.md](../research/llm-layer.md)
- Product process / constraints: project kickoff (LLM configurable providers, Russian default, hierarchical summary, secrets policy)
- Related upcoming ADRs: ASR model choice; packaging/runtime — do not override this provider contract
- GigaChat public docs (structured output / OpenAI compatibility) inform the `gigachat` adapter; verify against current vendor docs at implementation time

## Confirmation

| Checkpoint | Owner | Done when |
|---|---|---|
| Architect review of interface + schema | Architect | Comments addressed; status → accepted |
| Customer cloud API policy | Customer / Coordinator | **Done 2026-12-04:** cloud allowed; local default; cloud optional via `allow_cloud` |
| M3 implementation + golden smoke | LLM/NLP + QA | Providers switch by config; local default; `none` works offline |
