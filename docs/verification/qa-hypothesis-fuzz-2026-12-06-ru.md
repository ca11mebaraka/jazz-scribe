# QA: Hypothesis / property-based fuzz (2026-12-06)

## Scope

Ночной QA core/CLI: фаззинг и property-тесты без раздувания CI. `hypothesis>=6.100` уже в dev-зависимостях.

Бюджеты: `max_examples≈20–35`, `deadline=200–250ms` на кейс.

## Покрытие

Новый модуль: [`tests/test_fuzz_properties_round10.py`](../../tests/test_fuzz_properties_round10.py) (дополняет round5 / polish / dotenv fuzz).

| Цель | Инварианты |
|------|------------|
| `settings` TOML | битый/случайный файл → `_read_toml` / `resolve_str` без исключений |
| glossary | soft: никогда не падает; hard: `GlossaryValidationError` с RU-текстом |
| sessions `events.jsonl` / meta | битые байты → пустые/частичные структуры; structured append → round-trip |
| protocol JSON | valid → `parse_protocol` ↔ `to_dict` round-trip; invalid → только `ProtocolValidationError` |
| имена/пути | `sanitize_slug` / `sanitize_meeting_folder_name` / `sanitize_meeting_title`: идемпотентность, без Win-forbidden |
| polish / WER normalize | `polish_asr_text` и `normalize_text` идемпотентны |

## Найденные баги / фиксы

1. **`empty_protocol` не round-trip’ился** через `parse_protocol` (пустое `summary`). Исправлено: `summary="Нет резюме"`.
2. **Сообщения `ProtocolValidationError`** были на EN; переведены на RU (`протокол должен быть объектом`, `отсутствует/пустое поле: …`). Обновлены unit-матчи.

## Прочее

Существующие suites без изменений: `test_parsers_fuzz_round5.py`, `test_asr_polish_hypothesis.py`, `test_dotenv_fuzz.py`, `test_llm_schema_edges.py`.
