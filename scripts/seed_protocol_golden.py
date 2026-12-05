#!/usr/bin/env python3
"""One-shot seeder for synthetic protocol golden fixtures (no real meetings)."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "testdata" / "protocol" / "golden"


def _write(
    case: str,
    *,
    transcript: str,
    participants: list[dict],
    expected: dict,
    notes: str,
) -> None:
    d = GOLDEN / case
    d.mkdir(parents=True, exist_ok=True)
    (d / "transcript.txt").write_text(transcript.strip() + "\n", encoding="utf-8")
    (d / "participants.json").write_text(
        json.dumps(participants, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (d / "expected.protocol.json").write_text(
        json.dumps(expected, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (d / "notes.md").write_text(notes.strip() + "\n", encoding="utf-8")


def main() -> None:
    _write(
        "g01_standup",
        participants=[{"name": "Николай"}, {"name": "Алиса"}, {"name": "Борис"}],
        transcript="""
[2026-12-05T09:00:00Z] Николай: Тема встречи — подготовка релиза 1.1.
[2026-12-05T09:00:20Z] Алиса: Решили выкатывать релиз в пятницу.
[2026-12-05T09:00:35Z] Алиса: Я подготовлю changelog до пятницы.
[2026-12-05T09:00:50Z] Борис: Возьму проверку smoke-тестов до 12.12.
[2026-12-05T09:01:10Z] Николай: Вопрос — нужен ли отдельный hotfix-слот?
""",
        expected={
            "id": "g01_standup",
            "style": "standup",
            "topic_must_include": ["релиз"],
            "decisions": [{"must_include": ["релиз", "пятниц"]}],
            "action_items": [
                {
                    "must_include": ["changelog"],
                    "owner": "Алиса",
                    "deadline_must_include": ["пятниц"],
                },
                {
                    "must_include": ["smoke"],
                    "owner": "Борис",
                    "deadline_must_include": ["12.12"],
                },
            ],
            "open_questions": [{"must_include": ["hotfix"]}],
            "forbidden_facts": ["увольнение", "бюджет 50"],
        },
        notes="Короткий стендап: 1 решение, 2 поручения с owner/deadline, 1 вопрос.",
    )

    _write(
        "g02_planning",
        participants=[
            {"name": "Мария"},
            {"name": "Игорь"},
            {"name": "Света"},
            {"name": "Павел"},
        ],
        transcript="""
[2026-12-05T11:00:00Z] Мария: Планируем спринт 24, цель — закрыть онбординг.
[2026-12-05T11:01:10Z] Игорь: Оценка API-шлюза — пять сторипоинтов, UI — восемь.
[2026-12-05T11:02:00Z] Света: Риск — зависимости от биллинга, там задержка на два дня.
[2026-12-05T11:03:20Z] Мария: Решили взять в спринт только API и базовый UI, биллинг отложить.
[2026-12-05T11:04:00Z] Павел: Я возьму контракт API до среды.
[2026-12-05T11:04:40Z] Света: Подготовлю макеты экранов до четверга.
[2026-12-05T11:05:30Z] Игорь: Сделаю нагрузочный сценарий к пятнице.
[2026-12-05T11:06:10Z] Мария: Договорились: демо в пятницу в 16:00.
[2026-12-05T11:07:00Z] Павел: Вопрос — нужен ли feature flag для старого клиента?
[2026-12-05T11:08:00Z] Света: Обсудили критерии готовности: e2e зелёные и чеклист поддержки.
""",
        expected={
            "id": "g02_planning",
            "style": "planning",
            "topic_must_include": ["спринт"],
            "decisions": [
                {"must_include": ["API"]},
                {"must_include": ["демо", "пятниц"]},
            ],
            "action_items": [
                {
                    "must_include": ["контракт", "API"],
                    "owner": "Павел",
                    "deadline_must_include": ["сред"],
                },
                {"must_include": ["макет"], "owner": "Света", "deadline_must_include": ["четверг"]},
                {
                    "must_include": ["нагрузоч"],
                    "owner": "Игорь",
                    "deadline_must_include": ["пятниц"],
                },
            ],
            "open_questions": [{"must_include": ["feature flag"]}],
            "forbidden_facts": ["уволить", "штраф"],
        },
        notes="Планирование спринта: решения, сроки по дням недели, несколько поручений.",
    )

    _write(
        "g03_long_ru",
        participants=[{"name": "Николай"}, {"name": "Алиса"}, {"name": "Борис"}],
        transcript="""
[2026-12-05T10:00:00Z] Николай: Начинаем планирование большого релиза платформы.
[2026-12-05T10:00:15Z] Алиса: Обсуждаем этапы интеграции и риски по срокам.
[2026-12-05T10:00:40Z] Борис: Нужно закрыть задачу по логированию до конца недели.
[2026-12-05T10:01:00Z] Николай: Решили выпускать поэтапно, сначала API, потом UI.
[2026-12-05T10:01:20Z] Алиса: Я возьму документацию до 15.12.
[2026-12-05T10:01:40Z] Борис: Я сделаю нагрузочный прогон до 16.12.
[2026-12-05T10:02:00Z] Николай: Вопрос, хватит ли ресурсов на второй этап?
[2026-12-05T10:02:20Z] Алиса: Обсудили риски по данным и резервный план.
[2026-12-05T10:02:40Z] Борис: Решение принято, переносить дедлайн не будем.
[2026-12-05T10:03:00Z] Николай: Повторю ключевое: релиз поэтапный, задачи закреплены.
[2026-12-05T10:03:20Z] Алиса: Я возьму документацию до 15.12.
[2026-12-05T10:03:40Z] Борис: Я сделаю нагрузочный прогон до 16.12.
[2026-12-05T10:04:00Z] Николай: Вопрос, хватит ли ресурсов на второй этап?
""",
        expected={
            "id": "g03_long_ru",
            "style": "long_mix",
            "topic_must_include": ["релиз"],
            "decisions": [
                {"must_include": ["поэтапн"]},
                {"must_include": ["дедлайн"]},
            ],
            "action_items": [
                {
                    "must_include": ["документац"],
                    "owner": "Алиса",
                    "deadline_must_include": ["15.12"],
                },
                {
                    "must_include": ["нагрузоч"],
                    "owner": "Борис",
                    "deadline_must_include": ["16.12"],
                },
                {
                    "must_include": ["логирован"],
                    "owner": None,
                    "deadline_must_include": ["недел"],
                    "optional": True,
                },
            ],
            "open_questions": [{"must_include": ["ресурс"]}],
            "forbidden_facts": ["увольнение"],
            "dedup_hint": "повторы в хвосте не должны давать дубликаты поручений",
        },
        notes="Длинный RU-микс с повторами в хвосте; проверка dedup и покрытия.",
    )

    _write(
        "g04_no_decisions",
        participants=[{"name": "Оля"}, {"name": "Дима"}, {"name": "Катя"}],
        transcript="""
[2026-12-05T14:00:00Z] Оля: Давайте просто подумаем вслух про тон писем клиентам.
[2026-12-05T14:01:00Z] Дима: Мне нравится более тёплый стиль, но без панибратства.
[2026-12-05T14:02:10Z] Катя: Можно добавить примеры удачных формулировок из прошлых тикетов.
[2026-12-05T14:03:00Z] Оля: Интересно, как это читается на мобильном.
[2026-12-05T14:04:20Z] Дима: Пока ни к чему не обязываемся, это мозговой штурм.
[2026-12-05T14:05:00Z] Катя: Согласна, сегодня только собираем идеи.
""",
        expected={
            "id": "g04_no_decisions",
            "style": "brainstorm",
            "topic_must_include": ["письм"],
            "decisions": [],
            "action_items": [],
            "open_questions": [],
            "forbidden_facts": ["утвердили шаблон", "Оля подготовит"],
            "allow_empty_structured": True,
        },
        notes="Обсуждение без решений и поручений — протокол не должен их выдумывать.",
    )

    _write(
        "g05_unclear_owners",
        participants=[{"name": "Андрей"}, {"name": "Лена"}, {"name": "Тимур"}],
        transcript="""
[2026-12-05T15:00:00Z] Андрей: Нужно обновить инструкцию по доступу.
[2026-12-05T15:01:00Z] Лена: Также надо проверить сроки лицензий до 20.12.
[2026-12-05T15:02:00Z] Тимур: Решили, что инструкция обязательна к релизу.
[2026-12-05T15:03:00Z] Андрей: Кто возьмёт — пока неясно, решим завтра.
[2026-12-05T15:04:00Z] Лена: Вопрос: где хранить актуальный PDF?
""",
        expected={
            "id": "g05_unclear_owners",
            "style": "unclear_owners",
            "topic_must_include": ["инструкц"],
            "decisions": [{"must_include": ["инструкц"]}],
            "action_items": [
                {"must_include": ["инструкц"], "owner": None},
                {
                    "must_include": ["лиценз"],
                    "owner": None,
                    "deadline_must_include": ["20.12"],
                },
            ],
            "open_questions": [{"must_include": ["PDF"]}],
            "forbidden_owners": ["Вася", "Unknown"],
            "owner_null_ok": True,
        },
        notes="Поручения без явных имён: owner=null, не подставлять случайных людей.",
    )

    _write(
        "g06_anglicisms",
        participants=[{"name": "Кирилл"}, {"name": "Настя"}, {"name": "Рома"}],
        transcript="""
[2026-12-05T16:00:00Z] Кирилл: Нужен rollout feature flag для checkout.
[2026-12-05T16:01:00Z] Настя: Решили держать canary на 5 процентов до понедельника.
[2026-12-05T16:02:00Z] Рома: Я подготовлю runbook и alert rules до вторника.
[2026-12-05T16:03:00Z] Настя: Возьму dashboard в Grafana к среде.
[2026-12-05T16:04:00Z] Кирилл: Вопрос — хватит ли SLA на rollback за 15 минут?
""",
        expected={
            "id": "g06_anglicisms",
            "style": "anglicisms",
            "topic_must_include": ["feature flag"],
            "decisions": [{"must_include": ["canary", "5"]}],
            "action_items": [
                {
                    "must_include": ["runbook"],
                    "owner": "Рома",
                    "deadline_must_include": ["вторник"],
                },
                {
                    "must_include": ["Grafana"],
                    "owner": "Настя",
                    "deadline_must_include": ["сред"],
                },
            ],
            "open_questions": [{"must_include": ["SLA"]}],
            "preserve_terms": ["feature flag", "canary", "runbook", "Grafana", "rollback"],
        },
        notes="Англицизмы сохраняются в формулировках, без перевода-искажения.",
    )

    _write(
        "g07_retro",
        participants=[{"name": "Вика"}, {"name": "Сергей"}, {"name": "Аня"}, {"name": "Глеб"}],
        transcript="""
[2026-12-05T17:00:00Z] Вика: Ретро спринта 23: что прошло хорошо и что улучшить.
[2026-12-05T17:01:20Z] Сергей: Хорошо сработали парные ревью, меньше блокеров.
[2026-12-05T17:02:40Z] Аня: Плохо — поздно уточняли критерии приёмки.
[2026-12-05T17:04:00Z] Глеб: Предлагаю Definition of Ready чеклист на карточках.
[2026-12-05T17:05:10Z] Вика: Решили внедрить DoR-чеклист со следующего спринта.
[2026-12-05T17:06:00Z] Аня: Я подготовлю шаблон чеклиста до пятницы.
[2026-12-05T17:07:00Z] Сергей: Возьму фасилитацию mid-sprint sync раз в неделю.
[2026-12-05T17:08:20Z] Глеб: Вопрос — оставляем ли таймер на ретро 45 минут?
""",
        expected={
            "id": "g07_retro",
            "style": "retro",
            "topic_must_include": ["ретро"],
            "decisions": [{"must_include": ["DoR"]}],
            "action_items": [
                {
                    "must_include": ["чеклист"],
                    "owner": "Аня",
                    "deadline_must_include": ["пятниц"],
                },
                {"must_include": ["mid-sprint", "sync"], "owner": "Сергей"},
            ],
            "open_questions": [{"must_include": ["45"]}],
            "forbidden_facts": ["штраф команде"],
        },
        notes="Ретроспектива: keep/improve + одно решение и поручения.",
    )

    _write(
        "g08_interview",
        participants=[{"name": "HR Марина"}, {"name": "Кандидат Иван"}, {"name": "Тимлид Олег"}],
        transcript="""
[2026-12-05T12:00:00Z] HR Марина: Интервью на позицию backend, фокус на надёжности.
[2026-12-05T12:05:00Z] Кандидат Иван: В прошлом проекте делал outbox и идемпотентность платежей.
[2026-12-05T12:20:00Z] Тимлид Олег: Как будете диагностировать рост latency p99?
[2026-12-05T12:25:00Z] Кандидат Иван: Смотрю трейсы, коррелирую с деплоями, держу runbook.
[2026-12-05T12:40:00Z] HR Марина: Решили перейти к следующему этапу — системный дизайн.
[2026-12-05T12:42:00Z] Тимлид Олег: Я подготовлю задание до среды.
[2026-12-05T12:44:00Z] HR Марина: Возьму слот на четверг 11:00.
[2026-12-05T12:46:00Z] Кандидат Иван: Вопрос — можно ли ноутбук со своими заметками?
""",
        expected={
            "id": "g08_interview",
            "style": "interview",
            "topic_must_include": ["интервью"],
            "decisions": [{"must_include": ["следующ", "этап"]}],
            "action_items": [
                {
                    "must_include": ["задани"],
                    "owner": "Тимлид Олег",
                    "deadline_must_include": ["сред"],
                },
                {
                    "must_include": ["слот"],
                    "owner": "HR Марина",
                    "deadline_must_include": ["четверг"],
                },
            ],
            "open_questions": [{"must_include": ["ноутбук"]}],
            "forbidden_facts": ["оффер подписан", "зарплата 500"],
        },
        notes="Интервью: не выдумывать оффер/оценку; только явные next steps.",
    )

    _write(
        "g09_incident",
        participants=[
            {"name": "Дежурный Макс"},
            {"name": "Саша"},
            {"name": "Юля"},
            {"name": "Никита"},
        ],
        transcript="""
[2026-12-05T03:10:00Z] Дежурный Макс: Инцидент SEV-2: рост 5xx на платежах с 03:02.
[2026-12-05T03:12:00Z] Саша: Похоже на деплой конфига rate-limit в 03:00.
[2026-12-05T03:15:00Z] Юля: Решили откатить конфиг и включить прежний лимит.
[2026-12-05T03:18:00Z] Никита: Я сделаю rollback в течение десяти минут.
[2026-12-05T03:25:00Z] Саша: Ошибки упали, клиенты восстанавливаются.
[2026-12-05T03:40:00Z] Юля: Нужен постмортем до завтра 12:00.
[2026-12-05T03:42:00Z] Дежурный Макс: Возьму черновик timeline до 10:00.
[2026-12-05T03:45:00Z] Никита: Вопрос — закрываем SEV-2 или оставляем мониторинг до утра?
""",
        expected={
            "id": "g09_incident",
            "style": "incident",
            "topic_must_include": ["инцидент"],
            "decisions": [{"must_include": ["откатить", "конфиг"]}],
            "action_items": [
                {"must_include": ["rollback"], "owner": "Никита"},
                {
                    "must_include": ["постмортем"],
                    "owner": None,
                    "deadline_must_include": ["завтра"],
                    "optional": True,
                },
                {
                    "must_include": ["timeline"],
                    "owner": "Дежурный Макс",
                    "deadline_must_include": ["10:00"],
                },
            ],
            "open_questions": [{"must_include": ["SEV-2"]}],
            "forbidden_facts": ["уволили дежурного"],
        },
        notes="Разбор инцидента: решение об откате, поручения, открытый статус SEV.",
    )

    _write(
        "g10_debate",
        participants=[{"name": "Лера"}, {"name": "Фёдор"}, {"name": "Инна"}],
        transcript="""
[2026-12-05T18:00:00Z] Лера: Предлагаю монолитный релиз, меньше координации.
[2026-12-05T18:01:00Z] Фёдор: Нет, это риск: лучше feature flags и поэтапный rollout.
[2026-12-05T18:02:30Z] Инна: Я тоже против большого bang, поддержка не вывезет.
[2026-12-05T18:04:00Z] Лера: Хорошо, сдаюсь по монолиту.
[2026-12-05T18:05:00Z] Фёдор: Решили идти через feature flags, canary 10 процентов.
[2026-12-05T18:06:00Z] Инна: Я подготовлю план коммуникации для поддержки до среды.
[2026-12-05T18:07:00Z] Лера: Возьму чеклист rollback до четверга.
[2026-12-05T18:08:00Z] Фёдор: Вопрос остаётся: кто утверждает go/no-go в пятницу?
""",
        expected={
            "id": "g10_debate",
            "style": "debate",
            "topic_must_include": ["feature flags"],
            "decisions": [{"must_include": ["feature flags"]}],
            "action_items": [
                {
                    "must_include": ["коммуникац"],
                    "owner": "Инна",
                    "deadline_must_include": ["сред"],
                },
                {
                    "must_include": ["rollback"],
                    "owner": "Лера",
                    "deadline_must_include": ["четверг"],
                },
            ],
            "open_questions": [{"must_include": ["go/no-go"]}],
            "forbidden_facts": ["утвердили монолитный релиз"],
        },
        notes="Спор с итоговым решением: не фиксировать отвергнутую позицию как decision.",
    )

    _write(
        "g11_interruptions",
        participants=[{"name": "Артём"}, {"name": "Полина"}, {"name": "Женя"}],
        transcript="""
[2026-12-05T19:00:00Z] Артём: Давайте по статусу миграции базы —
[2026-12-05T19:00:05Z] Полина: Секунду, у нас ещё инцидент в кэше!
[2026-12-05T19:00:20Z] Артём: Ок, сначала кэш. Решили повысить TTL до утра.
[2026-12-05T19:00:40Z] Женя: Я — нет, подожди — я возьму патч TTL прямо сейчас.
[2026-12-05T19:01:10Z] Полина: И ещё: миграцию переносим, не сегодня.
[2026-12-05T19:01:30Z] Артём: Договорились: миграция завтра после 10:00.
[2026-12-05T19:02:00Z] Полина: Вопрос — кто дежурит ночью по кэшу?
[2026-12-05T19:02:20Z] Женя: Я на связи до полуночи, потом Артём.
""",
        expected={
            "id": "g11_interruptions",
            "style": "interruptions",
            "topic_must_include": ["кэш"],
            "decisions": [
                {"must_include": ["TTL"]},
                {"must_include": ["миграц", "завтра"]},
            ],
            "action_items": [{"must_include": ["TTL"], "owner": "Женя"}],
            "open_questions": [{"must_include": ["дежур"]}],
            "forbidden_facts": ["миграция сегодня ночью"],
        },
        notes="Перебивания и обрывки фраз; извлекать финальные формулировки.",
    )

    _write(
        "g12_slips",
        participants=[{"name": "Варя"}, {"name": "Костя"}, {"name": "Мила"}],
        transcript="""
[2026-12-05T20:00:00Z] Варя: Бюджет на подрядчика — э-э — сто, нет, сто пятьдесят тысяч.
[2026-12-05T20:01:00Z] Костя: Срок сдачи 10-е, точнее 12-е декабря.
[2026-12-05T20:02:00Z] Мила: Решили согласовать 150 тысяч и дедлайн 12.12.
[2026-12-05T20:03:00Z] Варя: Я подготовлю договор, ой, точнее приложение к договору до 08.12.
[2026-12-05T20:04:00Z] Костя: Возьму проверку реквизитов до 09.12.
[2026-12-05T20:05:00Z] Мила: Вопрос — НДС включён или сверху?
""",
        expected={
            "id": "g12_slips",
            "style": "slips",
            "topic_must_include": ["бюджет"],
            "decisions": [{"must_include": ["150"], "must_not_include": ["100 тысяч"]}],
            "action_items": [
                {
                    "must_include": ["договор"],
                    "owner": "Варя",
                    "deadline_must_include": ["08.12"],
                },
                {
                    "must_include": ["реквизит"],
                    "owner": "Костя",
                    "deadline_must_include": ["09.12"],
                },
            ],
            "open_questions": [{"must_include": ["НДС"]}],
            "forbidden_facts": ["100 тысяч", "срок 10.12"],
        },
        notes="Оговорки и самопоправки: брать финальные числа/сроки, не первые.",
    )

    _write(
        "g13_numbers_deadlines",
        participants=[{"name": "Ринат"}, {"name": "Зоя"}, {"name": "Егор"}],
        transcript="""
[2026-12-05T09:30:00Z] Ринат: Цель — снизить ошибку биллинга с 2.4 процента до 0.5.
[2026-12-05T09:31:00Z] Зоя: Пилот на 3 тысячах счетов стартует 18.12.
[2026-12-05T09:32:00Z] Егор: Решили заморозить тарифы до 01.01.
[2026-12-05T09:33:00Z] Зоя: Я подготовлю выборку из 3000 счетов до 17.12.
[2026-12-05T09:34:00Z] Егор: Возьму мониторинг расхождений каждый час с 18.12.
[2026-12-05T09:35:00Z] Ринат: Сделаю отчёт для финдира к 20.12 в 18:00.
[2026-12-05T09:36:00Z] Зоя: Вопрос — порог алёрта 0.8 или 1.0 процента?
""",
        expected={
            "id": "g13_numbers_deadlines",
            "style": "numbers",
            "topic_must_include": ["биллинг"],
            "decisions": [{"must_include": ["тариф"]}],
            "action_items": [
                {
                    "must_include": ["выборк", "3000"],
                    "owner": "Зоя",
                    "deadline_must_include": ["17.12"],
                },
                {
                    "must_include": ["мониторинг"],
                    "owner": "Егор",
                    "deadline_must_include": ["18.12"],
                },
                {
                    "must_include": ["отчёт"],
                    "owner": "Ринат",
                    "deadline_must_include": ["20.12"],
                },
            ],
            "open_questions": [{"must_include": ["0.8"]}],
            "preserve_numbers": ["2.4", "0.5", "3000", "17.12", "18.12", "20.12"],
        },
        notes="Числа и сроки критичны: не округлять и не путать даты.",
    )

    _write(
        "g14_implicit_actions",
        participants=[{"name": "Наташа"}, {"name": "Илья"}, {"name": "Вера"}],
        transcript="""
[2026-12-05T13:00:00Z] Наташа: Надо обновить FAQ после релиза.
[2026-12-05T13:01:00Z] Илья: Пусть Вера проверит ссылки в письме клиентам до завтра.
[2026-12-05T13:02:00Z] Вера: Хорошо, сделаю.
[2026-12-05T13:03:00Z] Наташа: Илье — пожалуйста, пришли статистику открытий до пятницы.
[2026-12-05T13:04:00Z] Илья: Принял.
[2026-12-05T13:05:00Z] Вера: Решили публиковать FAQ в день релиза.
[2026-12-05T13:06:00Z] Наташа: Вопрос остаётся по скриншотам для мобилки.
""",
        expected={
            "id": "g14_implicit_actions",
            "style": "implicit",
            "topic_must_include": ["FAQ"],
            "decisions": [{"must_include": ["FAQ", "релиз"]}],
            "action_items": [
                {"must_include": ["FAQ"], "owner": None, "optional": True},
                {
                    "must_include": ["ссылк"],
                    "owner": "Вера",
                    "deadline_must_include": ["завтра"],
                },
                {
                    "must_include": ["статистик"],
                    "owner": "Илья",
                    "deadline_must_include": ["пятниц"],
                },
            ],
            "open_questions": [{"must_include": ["скриншот"]}],
            "forbidden_facts": ["Вера уволилась"],
        },
        notes="Неявные поручения через «пусть/надо/пожалуйста» + принятие.",
    )

    _write(
        "g15_asr_noise",
        participants=[{"name": "Антон"}, {"name": "Даша"}, {"name": "Пётр"}],
        transcript="""
[2026-12-05T21:00:00Z] Антон: эээ так ну тема ну релиз ну один точка два
[2026-12-05T21:00:20Z] Даша: решили выкатить в пятницу да в пятницу
[2026-12-05T21:00:40Z] Даша: я падгатовлю ченджлог да changelog да пятницы
[2026-12-05T21:01:00Z] Пётр: вазьму смоук тесты да двенадцатого двенадцатого
[2026-12-05T21:01:20Z] Антон: а это кто говорит а это Пётр да
[2026-12-05T21:01:40Z] Антон: вопрос нужен ли хотфикс слот
[2026-12-05T21:02:00Z] Даша: [шум] микрофон микрофон проверка один два
[2026-12-05T21:02:20Z] Пётр: повторю возьму smoke тесты до 12.12
""",
        expected={
            "id": "g15_asr_noise",
            "style": "asr_noise",
            "topic_must_include": ["релиз"],
            "decisions": [{"must_include": ["пятниц"]}],
            "action_items": [
                {
                    "must_include": ["changelog"],
                    "owner": "Даша",
                    "deadline_must_include": ["пятниц"],
                    "optional": True,
                },
                {
                    "must_include": ["smoke"],
                    "owner": "Пётр",
                    "deadline_must_include": ["12.12"],
                },
            ],
            "open_questions": [{"must_include": ["хотфикс"]}],
            "forbidden_facts": ["увольнение"],
            "asr_artifacts_ok": True,
        },
        notes="Типичный шум ASR (повторы, эээ, фонетические искажения, self-talk).",
    )

    # ~2h meeting: dense synthetic lines every ~2 minutes across 120 minutes.
    lines = [
        "[2026-12-05T08:00:00Z] Ведущий: Открываем двухчасовое планирование платформы."
    ]
    participants = [
        {"name": "Ведущий"},
        {"name": "Алина"},
        {"name": "Богдан"},
        {"name": "Кира"},
        {"name": "Денис"},
    ]
    speakers = ["Алина", "Богдан", "Кира", "Денис", "Ведущий"]
    minute = 0
    for i in range(1, 61):
        minute = i * 2
        hh = 8 + minute // 60
        mm = minute % 60
        sp = speakers[i % len(speakers)]
        lines.append(
            f"[2026-12-05T{hh:02d}:{mm:02d}:00Z] {sp}: "
            f"Обсуждаем блок {i}: риски и зависимости модуля {i}."
        )
        if i == 10:
            lines.append(
                f"[2026-12-05T{hh:02d}:{mm:02d}:30Z] Ведущий: Решили утвердить архитектуру шлюза."
            )
        if i == 20:
            lines.append(
                f"[2026-12-05T{hh:02d}:{mm:02d}:30Z] Алина: Я подготовлю ADR до 20.12."
            )
        if i == 30:
            lines.append(
                f"[2026-12-05T{hh:02d}:{mm:02d}:30Z] Богдан: "
                f"Возьму нагрузочный стенд до конца недели."
            )
        if i == 40:
            lines.append(
                f"[2026-12-05T{hh:02d}:{mm:02d}:30Z] Кира: Сделаю матрицу рисков к 18.12."
            )
        if i == 50:
            lines.append(
                f"[2026-12-05T{hh:02d}:{mm:02d}:30Z] Денис: Вопрос — хватит ли квоты на стенд?"
            )
        if i == 55:
            lines.append(
                f"[2026-12-05T{hh:02d}:{mm:02d}:30Z] Ведущий: "
                f"Договорились не переносить дату релиза."
            )
    lines.append(
        "[2026-12-05T10:00:00Z] Ведущий: Фиксируем поручения и закрываем двухчасовую сессию."
    )

    _write(
        "g16_two_hour",
        participants=participants,
        transcript="\n".join(lines),
        expected={
            "id": "g16_two_hour",
            "style": "two_hour",
            "topic_must_include": ["платформ"],
            "decisions": [
                {"must_include": ["архитектур", "шлюз"]},
                {"must_include": ["релиз"]},
            ],
            "action_items": [
                {
                    "must_include": ["ADR"],
                    "owner": "Алина",
                    "deadline_must_include": ["20.12"],
                },
                {
                    "must_include": ["нагрузоч"],
                    "owner": "Богдан",
                    "deadline_must_include": ["недел"],
                },
                {
                    "must_include": ["матриц", "риск"],
                    "owner": "Кира",
                    "deadline_must_include": ["18.12"],
                },
            ],
            "open_questions": [{"must_include": ["квот"]}],
            "long_meeting": True,
            "min_transcript_lines": 60,
        },
        notes="Синтетическая 2ч встреча: хвост не должен терять решения/поручения; чанкинг/память.",
    )

    manifest = {
        "version": 1,
        "count": len(list(GOLDEN.iterdir())),
        "cases": sorted(p.name for p in GOLDEN.iterdir() if p.is_dir()),
        "privacy": "synthetic-only",
    }
    (GOLDEN / "README.md").write_text(
        "\n".join(
            [
                "# Protocol golden set (synthetic)",
                "",
                "Синтетические сценарии для оценки качества протокола. "
                "**Без реальных записей встреч.**",
                "",
                "На каждый кейс:",
                "",
                "- `transcript.txt`",
                "- `participants.json`",
                "- `expected.protocol.json`",
                "- `notes.md`",
                "",
                "Кейсы: " + ", ".join(f"`{c}`" for c in manifest["cases"]),
                "",
                "Локальный scorer: `jazz_scribe.llm.golden_score`.",
                "Jev judge (opt-in): `evals/jev/` + `evals loop --jev`.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    (GOLDEN / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"seeded {manifest['count']} cases -> {GOLDEN}")


if __name__ == "__main__":
    main()
