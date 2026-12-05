# Протокол наборов: dev / validation / test / probe

Дата: 2026-12-06 (Europe/Moscow). Round 6.

## Зачем

После Round 5 probe (pp*) перестал быть слепым: на нём поднимали deadline_acc.
Нужно явно развести роли, иначе «1.00 на probe» снова врёт про обобщение.

## Роли

| Role | Содержимое | Когда смотреть | Можно ли тюнить правила |
|---|---|---|---|
| **dev** | `g*`, `h*`, `adv*`, burned `np*` (v2) | всегда при разработке | да |
| **validation** | `pp*` | выбор порогов / CI floors (**published**) | нет подгонки под кейсы; только пороги |
| **test** | `ho*` | **только перед релизом** | нет; frozen baseline |
| **probe** | `n3*` (v3) | один замер после sealed-фраз (**honest**) | **нет в том же раунде** |

## Процедура нового probe

1. Написать ≥30 перефразов сроков/исполнителей *до* просмотра правил (sealed bank).
2. Собрать фикстуры и expected по человеческому смыслу.
3. Один прогон метрик; цифры зафиксировать как есть.
4. Разобрать ошибки в отчёте; правки рычагов — только в следующем раунде и на **dev**, не подгоняя expected probe.

## CI

Gates (`suite_metrics.DEFAULT_FLOORS`): `dev_easy`, `dev_hard`, `validation`, adversarial FP=0.
`test` — baseline в артефакте, без fail-gate до релиза.
`probe` — отчёт only.

## Артефакты

- Manifest v6: `testdata/protocol/golden/manifest.json` (`roles` + `frozen` на test)
- Sealed phrases: `protocol-probe-v2-phrases-sealed-2026-12-06.md`
- One-shot: `protocol-probe-v2-oneshot-2026-12-06.json`
