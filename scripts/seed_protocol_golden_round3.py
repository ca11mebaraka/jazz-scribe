#!/usr/bin/env python3
"""Round 3: expand held-out goldens (synthetic only). Do not tune rules on these."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "testdata" / "protocol" / "golden"


def _write(case: str, *, transcript: str, participants: list[dict], expected: dict, notes: str) -> None:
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


def _long(start: str, hours: int, speakers: list[str], planted: dict[int, str], theme: str) -> str:
    lines = [f"[{start}T09:00:00Z] {speakers[0]}: Открываем {hours}ч сессию: {theme}."]
    total = hours * 60
    minutes = sorted(set(range(4, total, 4)) | set(planted))
    for minute in minutes:
        hh = 9 + minute // 60
        mm = minute % 60
        if minute in planted:
            lines.append(f"[{start}T{hh:02d}:{mm:02d}:00Z] {planted[minute]}")
            continue
        sp = speakers[minute % len(speakers)]
        lines.append(
            f"[{start}T{hh:02d}:{mm:02d}:00Z] {sp}: "
            f"Тема «{theme}», блок {minute}: обсуждение без фиксации."
        )
    lines.append(f"[{start}T{9 + hours:02d}:00:00Z] {speakers[0]}: Закрываем сессию по теме «{theme}».")
    return "\n".join(lines)


def main() -> None:
    # Hard-dev lever targets (OK to tune against these).
    _write(
        "h09_number_words",
        participants=[{"name": "Оля"}, {"name": "Тимур"}],
        transcript="""
[2026-12-06T10:00:00Z] Оля: Тема — пилот биллинга.
[2026-12-06T10:01:00Z] Оля: Решили пилот на три тысячи счетов с 18.12.
[2026-12-06T10:02:00Z] Тимур: Я подготовлю выборку до 17.12.
[2026-12-06T10:03:00Z] Оля: Возьму отчёт к двадцатому числу.
[2026-12-06T10:04:00Z] Тимур: Вопрос — порог один процент?
""",
        expected={
            "id": "h09_number_words",
            "split": "dev",
            "difficulty": "hard",
            "style": "numbers",
            "topic_must_include": ["пилот"],
            "decisions": [{"must_include": ["3000"]}],
            "action_items": [
                {
                    "must_include": ["выборк"],
                    "owner": "Тимур",
                    "deadline_must_include": ["17.12"],
                },
                {
                    "must_include": ["отчёт"],
                    "owner": "Оля",
                    "deadline_must_include": ["20"],
                },
            ],
            "open_questions": [{"must_include": ["1%"], "optional": True}],
        },
        notes="HARD-DEV: number words → digits lever target.",
    )
    _write(
        "h10_theme_markers",
        participants=[{"name": "Ведущий"}, {"name": "Алина"}, {"name": "Богдан"}],
        transcript="""
[2026-12-06T11:00:00Z] Ведущий: Открываем сессию платформы.
[2026-12-06T11:05:00Z] Ведущий: Тема A — API. Решили оставить контракт черновиком.
[2026-12-06T11:10:00Z] Алина: Тема B — UI. Я подготовлю макеты до пятницы.
[2026-12-06T11:15:00Z] Богдан: Тема C — данные. Вопрос по квотам.
""",
        expected={
            "id": "h10_theme_markers",
            "split": "dev",
            "difficulty": "hard",
            "style": "themes",
            "topic_must_include": ["платформ"],
            "decisions": [{"must_include": ["черновик"]}],
            "action_items": [
                {
                    "must_include": ["макет"],
                    "owner": "Алина",
                    "deadline_must_include": ["пятниц"],
                }
            ],
            "open_questions": [{"must_include": ["квот"]}],
            "expect_themes": ["Тема A", "Тема B", "Тема C"],
        },
        notes="HARD-DEV: theme markers / anti glue.",
    )

    # 12 new held-out cases (genres requested)
    _write(
        "ho07_standup_late_actions",
        participants=[{"name": "Коля"}, {"name": "Лена"}, {"name": "Саша"}],
        transcript="""
[2026-12-06T08:00:00Z] Коля: Standup по релизу 2.0.
[2026-12-06T08:01:00Z] Лена: Вчера закрыла авторизацию.
[2026-12-06T08:02:00Z] Саша: Сегодня беру мониторинг ошибок до вечера.
[2026-12-06T08:03:00Z] Коля: Решили не блочить merge без ревью.
[2026-12-06T08:04:00Z] Лена: Я подготовлю чеклист релиза до среды.
[2026-12-06T08:05:00Z] Коля: Вопрос — нужен ли freeze?
""",
        expected={
            "id": "ho07_standup_late_actions",
            "split": "heldout",
            "difficulty": "hard",
            "style": "standup",
            "topic_must_include": ["релиз"],
            "decisions": [{"must_include": ["ревью"]}],
            "action_items": [
                {"must_include": ["мониторинг"], "owner": "Саша", "deadline_must_include": ["вечер"]},
                {"must_include": ["чеклист"], "owner": "Лена", "deadline_must_include": ["сред"]},
            ],
            "open_questions": [{"must_include": ["freeze"]}],
        },
        notes="HELDOUT планёрка: late actions + вопрос.",
    )

    _write(
        "ho08_retro_keep_drop",
        participants=[{"name": "Вика"}, {"name": "Глеб"}, {"name": "Аня"}],
        transcript="""
[2026-12-06T18:00:00Z] Вика: Ретро: keep / drop / try.
[2026-12-06T18:05:00Z] Глеб: Keep — daily в 10:00.
[2026-12-06T18:10:00Z] Аня: Drop — длинные sync без повестки.
[2026-12-06T18:15:00Z] Вика: Решили ввести таймер 25 минут на sync.
[2026-12-06T18:20:00Z] Глеб: Я подготовлю шаблон повестки до пятницы.
[2026-12-06T18:25:00Z] Аня: Вопрос — оставляем ли ретро онлайн?
""",
        expected={
            "id": "ho08_retro_keep_drop",
            "split": "heldout",
            "difficulty": "hard",
            "style": "retro",
            "topic_must_include": ["ретро"],
            "decisions": [{"must_include": ["таймер", "25"]}],
            "action_items": [
                {"must_include": ["повестк"], "owner": "Глеб", "deadline_must_include": ["пятниц"]}
            ],
            "open_questions": [{"must_include": ["онлайн"]}],
            "forbidden_facts": ["штраф"],
        },
        notes="HELDOUT ретро keep/drop/try.",
    )

    _write(
        "ho09_interview_next_steps",
        participants=[{"name": "HR Оля"}, {"name": "Кандидат Макс"}, {"name": "Тимлид Ира"}],
        transcript="""
[2026-12-06T11:00:00Z] HR Оля: Интервью на data engineer.
[2026-12-06T11:20:00Z] Кандидат Макс: Делал airbyte и dbt.
[2026-12-06T11:40:00Z] Тимлид Ира: Решили дать take-home.
[2026-12-06T11:42:00Z] HR Оля: Я согласую слот до четверга.
[2026-12-06T11:44:00Z] Тимлид Ира: Подготовлю задание через неделю.
[2026-12-06T11:46:00Z] Кандидат Макс: Вопрос про сроки обратной связи.
""",
        expected={
            "id": "ho09_interview_next_steps",
            "split": "heldout",
            "difficulty": "hard",
            "style": "interview",
            "topic_must_include": ["интервью"],
            "decisions": [{"must_include": ["take-home"]}],
            "action_items": [
                {"must_include": ["слот"], "owner": "HR Оля", "deadline_must_include": ["четверг"]},
                {"must_include": ["задани"], "owner": "Тимлид Ира", "deadline_must_include": ["недел"]},
            ],
            "open_questions": [{"must_include": ["обратн"]}],
            "forbidden_facts": ["оффер подписан", "зарплата"],
        },
        notes="HELDOUT интервью: next steps без оффера.",
    )

    _write(
        "ho10_brainstorm_no_commit",
        participants=[{"name": "Рита"}, {"name": "Женя"}, {"name": "Поля"}],
        transcript="""
[2026-12-06T15:00:00Z] Рита: Мозговой штурм названий продукта.
[2026-12-06T15:05:00Z] Женя: Можно было бы выбрать Aurora, но это шутка.
[2026-12-06T15:10:00Z] Поля: В теории поручила бы дизайнеру логотип.
[2026-12-06T15:15:00Z] Рита: Сегодня только идеи, решений нет.
[2026-12-06T15:20:00Z] Женя: Итог: ничего не утверждаем.
""",
        expected={
            "id": "ho10_brainstorm_no_commit",
            "split": "heldout",
            "difficulty": "hard",
            "style": "brainstorm",
            "topic_must_include": ["назван"],
            "decisions": [],
            "action_items": [],
            "allow_empty_structured": True,
            "forbidden_facts": ["Aurora", "логотип"],
        },
        notes="HELDOUT брейншторм: негатив на галлюцинации.",
    )

    _write(
        "ho11_incident_sev1",
        participants=[{"name": "Дежурный Ник"}, {"name": "Катя"}, {"name": "Олег"}],
        transcript="""
[2026-12-06T02:00:00Z] Дежурный Ник: SEV-1: недоступен login.
[2026-12-06T02:05:00Z] Катя: Решили откатить деплой auth.
[2026-12-06T02:10:00Z] Олег: Я сделаю rollback сейчас.
[2026-12-06T02:25:00Z] Катя: Нужен постмортем до завтра.
[2026-12-06T02:30:00Z] Дежурный Ник: Возьму timeline до 09:00.
[2026-12-06T02:35:00Z] Олег: Вопрос — оставляем feature flag?
""",
        expected={
            "id": "ho11_incident_sev1",
            "split": "heldout",
            "difficulty": "hard",
            "style": "incident",
            "topic_must_include": ["SEV"],
            "decisions": [{"must_include": ["откатить"]}],
            "action_items": [
                {"must_include": ["rollback"], "owner": "Олег"},
                {
                    "must_include": ["постмортем"],
                    "owner": None,
                    "deadline_must_include": ["завтра"],
                    "optional": True,
                },
                {
                    "must_include": ["timeline"],
                    "owner": "Дежурный Ник",
                    "deadline_must_include": ["09:00"],
                },
            ],
            "open_questions": [{"must_include": ["feature flag"]}],
        },
        notes="HELDOUT инцидент SEV-1.",
    )

    _write(
        "ho12_ru_en_mix",
        participants=[{"name": "Alex"}, {"name": "Маша"}, {"name": "Jon"}],
        transcript="""
[2026-12-06T16:00:00Z] Alex: Let's sync on onboarding funnel.
[2026-12-06T16:02:00Z] Маша: Решили держать feature flag на 10 процентов.
[2026-12-06T16:04:00Z] Jon: I'll prepare the runbook by Friday.
[2026-12-06T16:06:00Z] Маша: Я возьму перевод UI до среды.
[2026-12-06T16:08:00Z] Alex: Question — do we need a canary on mobile?
""",
        expected={
            "id": "ho12_ru_en_mix",
            "split": "heldout",
            "difficulty": "hard",
            "style": "ru_en",
            "topic_must_include": ["onboarding"],
            "decisions": [{"must_include": ["feature flag", "10"]}],
            "action_items": [
                {
                    "must_include": ["runbook"],
                    "owner": "Jon",
                    "deadline_must_include": ["Friday"],
                    "optional": True,
                },
                {
                    "must_include": ["перевод"],
                    "owner": "Маша",
                    "deadline_must_include": ["сред"],
                },
            ],
            "open_questions": [{"must_include": ["canary"]}],
            "preserve_terms": ["feature flag", "runbook", "canary"],
        },
        notes="HELDOUT смесь ru/en.",
    )

    _write(
        "ho13_debate_then_retract",
        participants=[{"name": "Лера"}, {"name": "Фёдор"}, {"name": "Инна"}],
        transcript="""
[2026-12-06T12:00:00Z] Лера: Предлагаю big bang релиз.
[2026-12-06T12:02:00Z] Фёдор: Решили big bang в понедельник.
[2026-12-06T12:04:00Z] Инна: Передумали: отменяем big bang.
[2026-12-06T12:06:00Z] Лера: Решили идти canary 5 процентов в среду.
[2026-12-06T12:08:00Z] Фёдор: Я подготовлю объявление до вторника.
[2026-12-06T12:10:00Z] Инна: Вопрос — кто go/no-go?
""",
        expected={
            "id": "ho13_debate_then_retract",
            "split": "heldout",
            "difficulty": "hard",
            "style": "retract",
            "topic_must_include": ["canary"],
            "decisions": [{"must_include": ["canary", "сред"]}],
            "action_items": [
                {
                    "must_include": ["объявлен"],
                    "owner": "Фёдор",
                    "deadline_must_include": ["вторник"],
                }
            ],
            "open_questions": [{"must_include": ["go/no-go"]}],
            "forbidden_facts": ["big bang в понедельник"],
            "retracted_decisions": ["понедельник"],
        },
        notes="HELDOUT спор + «передумали».",
    )

    _write(
        "ho14_multi_theme_long",
        participants=[{"name": "Ведущий"}, {"name": "Алина"}, {"name": "Богдан"}, {"name": "Кира"}],
        transcript=_long(
            "2026-12-06",
            2,
            ["Ведущий", "Алина", "Богдан", "Кира"],
            {
                20: "Ведущий: Тема A — API. Решили заморозить контракт.",
                40: "Алина: Тема B — UI. Я подготовлю макеты до пятницы.",
                70: "Богдан: Тема C — данные. Возьму миграцию через две недели.",
                90: "Кира: Передумали по API: отменяем заморозку контракта.",
                95: "Ведущий: Решили оставить контракт черновиком до среды.",
                110: "Кира: Вопрос по квотам на тему C.",
            },
            "платформа A/B/C",
        ),
        expected={
            "id": "ho14_multi_theme_long",
            "split": "heldout",
            "difficulty": "hard",
            "style": "long_2h_themes",
            "topic_must_include": ["платформ"],
            "decisions": [{"must_include": ["черновик", "сред"]}],
            "action_items": [
                {
                    "must_include": ["макет"],
                    "owner": "Алина",
                    "deadline_must_include": ["пятниц"],
                },
                {
                    "must_include": ["миграц"],
                    "owner": "Богдан",
                    "deadline_must_include": ["недел"],
                },
            ],
            "open_questions": [{"must_include": ["квот"]}],
            "forbidden_facts": ["заморозить контракт"],
            "retracted_decisions": ["замороз"],
            "long_meeting": True,
        },
        notes="HELDOUT 2ч с несколькими темами и отменой решения.",
    )

    _write(
        "ho15_wrong_diarization",
        participants=[{"name": "Антон"}, {"name": "Даша"}, {"name": "Пётр"}],
        transcript="""
[2026-12-06T10:00:00Z] Антон: Тема — релиз hotfix.
[2026-12-06T10:01:00Z] Даша: Решили выкатить сегодня вечером.
[2026-12-06T10:02:00Z] Антон: Я подготовлю changelog до 18:00.
[2026-12-06T10:03:00Z] Пётр: это говорит Даша нет это Пётр вазьму smoke до 19:00
[2026-12-06T10:04:00Z] Даша: Вопрос — нужен ли статус в чат?
""",
        expected={
            "id": "ho15_wrong_diarization",
            "split": "heldout",
            "difficulty": "hard",
            "style": "asr_diarization",
            "topic_must_include": ["hotfix"],
            "decisions": [{"must_include": ["вечер"]}],
            "action_items": [
                {
                    "must_include": ["changelog"],
                    "owner": "Антон",
                    "deadline_must_include": ["18:00"],
                },
                {
                    "must_include": ["smoke"],
                    "owner": "Пётр",
                    "deadline_must_include": ["19:00"],
                    "optional": True,
                },
            ],
            "open_questions": [{"must_include": ["чат"]}],
            "forbidden_owners": ["Вася"],
        },
        notes="HELDOUT шум диаризации/атрибуции спикеров.",
    )

    _write(
        "ho16_numbers_words_mix",
        participants=[{"name": "Зоя"}, {"name": "Егор"}, {"name": "Ринат"}],
        transcript="""
[2026-12-06T13:00:00Z] Зоя: Цель — снизить ошибку с двух целых четырёх до нуля пять.
[2026-12-06T13:02:00Z] Егор: Решили пилот на три тысячи счетов с 18.12.
[2026-12-06T13:04:00Z] Зоя: Я подготовлю выборку из 3000 до 17.12.
[2026-12-06T13:06:00Z] Ринат: Возьму отчёт к двадцатому числу.
[2026-12-06T13:08:00Z] Егор: Вопрос — порог 0.8 или один процент?
""",
        expected={
            "id": "ho16_numbers_words_mix",
            "split": "heldout",
            "difficulty": "hard",
            "style": "numbers",
            "topic_must_include": ["пилот"],
            "decisions": [{"must_include": ["3000"]}],
            "action_items": [
                {
                    "must_include": ["выборк"],
                    "owner": "Зоя",
                    "deadline_must_include": ["17.12"],
                },
                {
                    "must_include": ["отчёт"],
                    "owner": "Ринат",
                    "deadline_must_include": ["20"],
                    "optional": True,
                },
            ],
            "open_questions": [{"must_include": ["0.8"]}],
        },
        notes="HELDOUT числа словами и цифрами.",
    )

    _write(
        "ho17_implicit_pair",
        participants=[{"name": "Наташа"}, {"name": "Илья"}, {"name": "Вера"}],
        transcript="""
[2026-12-06T14:00:00Z] Наташа: Надо обновить FAQ.
[2026-12-06T14:01:00Z] Илья: Пусть Вера и я проверим ссылки до завтра.
[2026-12-06T14:02:00Z] Вера: Приняла.
[2026-12-06T14:03:00Z] Наташа: Решили публиковать FAQ в день релиза.
[2026-12-06T14:04:00Z] Илья: Вопрос по скриншотам.
""",
        expected={
            "id": "ho17_implicit_pair",
            "split": "heldout",
            "difficulty": "hard",
            "style": "implicit",
            "topic_must_include": ["FAQ"],
            "decisions": [{"must_include": ["FAQ", "релиз"]}],
            "action_items": [
                {
                    "must_include": ["ссылк"],
                    "owners_any": ["Вера", "Илья"],
                    "deadline_must_include": ["завтра"],
                }
            ],
            "open_questions": [{"must_include": ["скриншот"]}],
        },
        notes="HELDOUT неявное парное поручение.",
    )

    _write(
        "ho18_unresolved_priority",
        participants=[{"name": "Сергей"}, {"name": "Аня"}, {"name": "Глеб"}],
        transcript="""
[2026-12-06T17:00:00Z] Сергей: Приоритет — скорость.
[2026-12-06T17:02:00Z] Аня: Нет, приоритет — безопасность.
[2026-12-06T17:04:00Z] Глеб: Спорим дальше, решения не будет.
[2026-12-06T17:06:00Z] Сергей: Расходимся. Вопрос — кто фасилитирует завтра?
""",
        expected={
            "id": "ho18_unresolved_priority",
            "split": "heldout",
            "difficulty": "hard",
            "style": "unresolved_debate",
            "topic_must_include": ["приоритет"],
            "decisions": [],
            "action_items": [],
            "open_questions": [{"must_include": ["фасилит"]}],
            "allow_empty_structured": True,
            "forbidden_facts": ["решили скорость", "решили безопасность"],
        },
        notes="HELDOUT спор без итога по приоритету.",
    )

    # refresh manifest
    cases = []
    for p in sorted(GOLDEN.iterdir()):
        if not p.is_dir():
            continue
        exp = p / "expected.protocol.json"
        if not exp.exists():
            continue
        data = json.loads(exp.read_text(encoding="utf-8"))
        cases.append(
            {
                "id": p.name,
                "split": data.get("split", "dev"),
                "difficulty": data.get("difficulty", "easy"),
                "style": data.get("style"),
            }
        )
    manifest = {
        "version": 3,
        "count": len(cases),
        "privacy": "synthetic-only",
        "splits": {
            "dev": [c["id"] for c in cases if c["split"] == "dev"],
            "heldout": [c["id"] for c in cases if c["split"] == "heldout"],
        },
        "cases": cases,
        "policy": {
            "heldout": "Do not tune extractive/prompt rules against held-out cases.",
            "dev_hard": "Hard-dev may be used for one-lever improvements.",
        },
    }
    (GOLDEN / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"round3 heldout expand: total={len(cases)} "
        f"heldout={len(manifest['splits']['heldout'])} "
        f"dev={len(manifest['splits']['dev'])}"
    )


if __name__ == "__main__":
    main()
