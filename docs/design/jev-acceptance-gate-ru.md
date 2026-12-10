# Design: обязательный Jev-гейт приёмки релиза

Дата: 2026-12-10 (Europe/Moscow).  
Статус: **accepted by owner** — Jev обязателен для приёмки релиза (не opt-in).  
Опора: [`jev-testing-ru.md`](jev-testing-ru.md), ADR [`0010-jev-protocol-judge.md`](../adr/0010-jev-protocol-judge.md), задача #26 / SAV-127.

## 1. Решение

Приёмка релиза **не считается выполненной** без зелёного Jev acceptance gate. Nightly / обычный CI остаются без обязательного Jev; nightly `--jev` по-прежнему best-effort (skip без ключа).

## 2. Когда срабатывает workflow

Файл: `.github/workflows/jev-acceptance.yml`.

| Событие | Условие |
|---------|---------|
| `pull_request` | PR считается **релизным** (см. §3) |
| `push` тегов | ref совпадает с `v*` (например `v0.1.33`) |

Вне этих условий job не стартует (не тратит Selectel-квоту на обычные feature PR).

## 3. Что считать PR релиза

PR релиза, если выполняется **хотя бы одно**:

1. Заголовок начинается с `release:` (Conventional Commits, без учёта регистра).  
2. Head-ветка начинается с `release/`.  
3. На PR есть label `release` или `release-gate`.

Примеры заголовков: `release: версия 0.1.33 — …`.  
Не-релизные PR с `feat:` / `fix:` гейт не гоняют.

## 4. Поведение job

1. Checkout + Python 3.12 + `pip install -e ".[dev]"` (как CI smoke evals).  
2. **Жёсткая проверка секрета:** если `TYPESAFE_API_KEY` пуст — `exit 1` с явным сообщением (не `skip`, не `continue-on-error`).  
3. Команда: `python -m jazz_scribe evals loop --jev --no-update-state`.  
4. После прогона: если `jev-judge.json` отсутствует / `skipped=true` / `pass=false` — job красный.  
5. Артефакт: `evals/runs/**/jev-judge.json` (+ краткий summary в лог).

Канал: Selectel `POST …/aig/v1/decisions`. Фикстуры: только `evals/jev/*.json` (синтетика). Пин модели в `config/evals.toml` **не меняем**.

## 5. Required check / branch protection

Из репозитория нельзя назначить required status check — это настройка владельца в GitHub:

**Settings → Branches → Branch protection rule for `main` → Require status checks →** добавить check name джобы workflow (**`Jev acceptance`** / имя job из Actions).

До включения required-флага workflow всё равно публикует check на релизных PR и тегах `v*`; красный гейт блокирует приёмку по регламенту QA даже если merge технически возможен.

## 6. Откат

| Уровень | Действие |
|---------|----------|
| Временный | Убрать check из branch protection (владелец); workflow можно оставить |
| Код | В PR: удалить/отключить `on.pull_request` filter или поставить `if: false` на job; nightly не трогать |
| Полный | Revert коммита с workflow + вернуть формулировки «opt-in» только после явного решения владельца |

Откат **не** ослабляет nightly skip-без-ключа и не меняет privacy (синтетика only).

## 7. Связь с чеклистом и QA

- `scripts/release_checklist.py` → пункт `jev-acceptance-gate`.  
- Регламент: [`../runbook/qa-agent-release-acceptance-ru.md`](../runbook/qa-agent-release-acceptance-ru.md).  
- Шаблон отчёта: [`../runbook/templates/release-acceptance-report-ru.md`](../runbook/templates/release-acceptance-report-ru.md).
