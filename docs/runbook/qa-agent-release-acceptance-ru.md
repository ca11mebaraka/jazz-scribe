# Регламент QA-агента: приёмка релиза (Jev обязателен)

Дата: 2026-12-10 (Europe/Moscow).  
Роль: постоянный специалист «QA протокола и Jev».  
Дизайн гейта: [`../design/jev-acceptance-gate-ru.md`](https://github.com/ca11mebaraka/jazz-scribe/blob/v0.1.38/docs/design/jev-acceptance-gate-ru.md).  
Шаблон отчёта: [`templates/release-acceptance-report-ru.md`](templates/release-acceptance-report-ru.md).

## 1. Обязательность

Решение владельца (2026-12-10): **Jev (TypeSafe protocol judge) — обязательная часть приёмки каждого релиза**, не opt-in.  
Приёмка без зелёного check **Jev acceptance** на голове релизного PR (и/или на теге `v*`) **не считается выполненной**.

Nightly (`evals-nightly.yml`) по-прежнему best-effort: `--jev` при наличии ключа, skip без ключа — **не** заменяет релизный гейт.

## 2. Перед мержем релизного PR

1. Убедиться, что PR — релизный (`release:` / `release/*` / label `release`).  
2. Дождаться зелёного **Jev acceptance** на HEAD PR.  
3. Заполнить отчёт по шаблону; таблица Jev golden-кейсов — **обязательна**.  
4. `python scripts/release_checklist.py` (без `--skip-network` перед тегом) — пункты `jev-acceptance-gate`, **`glossary-in-zip`**, **`portable-docs-paths`**, **`docs-version-refs`**, **`docs-local-links`**, **`docs-todo-fixme`**.  
5. Portable zip: в артефакте есть `config/glossaries/` + `config/asr_glossary.toml`; `python scripts/verify_release_zip.py <zip> --expect-version …` без missing `config/` и без HARD fail по `packaging/required-portable-paths.toml`.  
6. Сверить: **каждый путь из пользовательских portable-доков есть в full zip** (или явно repo-only) — README.txt, `user-guide-ru.md`, `portable-windows.md` vs layout / verify / `required-portable-paths.toml`.  
7. **Документация (блокирующая приёмка):** корневой README — сначала продуктовый блок для пользователя, затем техника; `docs/runbook/**` / CLI options / backlog актуальны; `CHANGELOG.md` и `docs/release-notes/vX.Y.Z-ru.md` заполнены по фактическим PR. Без этого релиз **не** принимать.  
8. Не менять пин модели Jev и не слать реальные транскрипты встреч в Jev.

## 3. Таблица Jev в отчёте приёмки (обязательно)

По **каждому** кейсу из `evals/jev/*.json`:

| case_id | status (pass/fail/uncertain/error) | latency_ms | model |
|---------|--------------------------------------|------------|-------|
| … | … | … | … |

Дополнительно одной строкой: **latency p95** (из `jev-judge.json` → `latency.p95_ms`) и факт `within_tolerance`.

Источник: артефакт Actions `jev-acceptance-*` / локальный `evals/runs/**/jev-judge.json`. Секрет не печатать (только present/length при необходимости).

## 4. Закрытие issues (правило владельца с 2026-12-10)

- Issue закрывает **исполнитель сразу при мерже PR**, с комментарием со ссылкой на PR или релиз.  
- `[DONE]` в заголовке вместо закрытия — **запрещено**.  
- Служебные probe-issues — только по поручению владельца; закрывать сразу.  
- Без прав на close (ранее 403) — не выдумывать закрытие; доложить координатору списком.

## 5. Что писать, если не проверено

Явно отдельной строкой: что не проверено (нет Windows PS 5.1 локально, секрет недоступен в fork PR, required check ещё не включён владельцем в branch protection, и т.д.). Не выдавать непроверенное за проверенное.
