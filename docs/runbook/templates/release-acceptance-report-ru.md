# Шаблон: отчёт приёмки релиза

Скопируйте в `docs/verification/release-acceptance-<ver>-ru.md` (или store `internal/…`) и заполните.  
Регламент: [`../qa-agent-release-acceptance-ru.md`](../qa-agent-release-acceptance-ru.md).

## Мета

| Поле | Значение |
|------|----------|
| Версия / кандидат | |
| Релизный PR | |
| HEAD SHA | |
| Дата (Europe/Moscow) | |
| Исполнитель (agent / человек) | |

## Чек-листы

- [ ] CI зелёный на HEAD (ссылка на run)
- [ ] **Jev acceptance** зелёный на HEAD (ссылка на run) — **обязательно**
- [ ] `scripts/release_checklist.py` PASS (вставить вывод или JSON)
- [ ] Portable / Release dry-run (если в scope)
- [ ] **В zip есть `config/glossaries` (+ `config/asr_glossary.toml`); проверено `verify_release_zip`**
- [ ] **Каждый путь из пользовательских portable-доков есть в full zip** (или явно помечен repo-only): README.txt + `docs/runbook/user-guide-ru.md` + `portable-windows.md` ↔ layout / `verify_release_zip.py` / `packaging/required-portable-paths.toml`
- [ ] Issues закрыты исполнителем при мерже (не `[DONE]` в заголовке)

## Jev golden-кейсы (обязательная таблица)

Источник: `jev-judge.json` из run **Jev acceptance**.

| case_id | status | latency_ms | model |
|---------|--------|------------|-------|
| protocol_… | pass / fail / uncertain / error | | |

Сводка:

- model (resolved):  
- latency p95_ms:  
- within_tolerance:  
- overall pass:  

## Не проверено (обязательная секция)

- …

## Ссылки

- PR:  
- Jev acceptance run:  
- CI run:  
- Релиз / тег (после публикации):  
