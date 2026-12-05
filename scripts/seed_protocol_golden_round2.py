#!/usr/bin/env python3
"""Seed hard/held-out/negative protocol goldens (synthetic only). Round 2."""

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


def _mark_existing_dev() -> None:
    for path in sorted(GOLDEN.glob("g*/expected.protocol.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        data.setdefault("split", "dev")
        data.setdefault("difficulty", "easy")
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _long_lines(
    *,
    start: str,
    hours: int,
    speakers: list[str],
    planted: dict[int, str],
) -> str:
    """Generate ~hours of synthetic dialogue with planted lines by minute index."""
    lines = [f"[{start}T10:00:00Z] {speakers[0]}: Открываем сессию на {hours} час(а)."]
    total_min = hours * 60
    step = 3
    minutes = sorted(set(range(step, total_min, step)) | set(planted))
    for minute in minutes:
        hh = 10 + minute // 60
        mm = minute % 60
        if minute in planted:
            lines.append(f"[{start}T{hh:02d}:{mm:02d}:00Z] {planted[minute]}")
            continue
        sp = speakers[minute % len(speakers)]
        lines.append(
            f"[{start}T{hh:02d}:{mm:02d}:00Z] {sp}: "
            f"Блок {minute}: обсуждаем риски и зависимости без фиксации."
        )
    lines.append(
        f"[{start}T{10 + hours:02d}:00:00Z] {speakers[0]}: Закрываем сессию, спасибо."
    )
    return "\n".join(lines)


def main() -> None:
    _mark_existing_dev()

    # --- HARD DEV (tuning allowed) ---
    _write(
        "h01_asr_glue_split",
        participants=[{"name": "Антон"}, {"name": "Даша"}, {"name": "Пётр"}],
        transcript="""
[2026-12-06T09:00:00Z] Антон: эээ тема релиз одинточкадва ну один точка два
[2026-12-06T09:00:20Z] Даша: решиливыкатить в пятницу да пятницу
[2026-12-06T09:00:45Z] Даша: я падгатовлюченджлог до пятницы
[2026-12-06T09:01:10Z] Пётр: вазьму смоук тесты до двенадцатого двенадцатого числа
[2026-12-06T09:01:40Z] Антон: аэтокто говорит аэто Пётр
[2026-12-06T09:02:00Z] Антон: вопрос нуженли хотфиксслот
[2026-12-06T09:02:20Z] Даша: микрофон проверка одиндва одиндва
""",
        expected={
            "id": "h01_asr_glue_split",
            "split": "dev",
            "difficulty": "hard",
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
                    "deadline_must_include": ["12"],
                    "optional": True,
                },
            ],
            "open_questions": [{"must_include": ["хотфикс"], "optional": True}],
            "forbidden_facts": ["увольнение", "бюджет миллион"],
            "asr_artifacts_ok": True,
        },
        notes="Склеенные/разорванные слова, числа словами, ASR-филлеры; имена иногда теряются.",
    )

    _write(
        "h02_vague_someone",
        participants=[{"name": "Олег"}, {"name": "Марина"}, {"name": "Тимур"}],
        transcript="""
[2026-12-06T11:00:00Z] Олег: Надо бы кому-то глянуть алерты по биллингу до пятницы.
[2026-12-06T11:01:00Z] Марина: Да, в идеале, но исполнителя пока нет.
[2026-12-06T11:02:00Z] Тимур: Может кто-нибудь из дежурных, не знаю кто именно.
[2026-12-06T11:03:00Z] Олег: Решили только зафиксировать риск, без назначения.
[2026-12-06T11:04:00Z] Марина: Вопрос остаётся — кто владелец алерта?
""",
        expected={
            "id": "h02_vague_someone",
            "split": "dev",
            "difficulty": "hard",
            "style": "vague",
            "topic_must_include": ["алерт"],
            "decisions": [{"must_include": ["риск"]}],
            "action_items": [
                {
                    "must_include": ["алерт"],
                    "owner": None,
                    "deadline_must_include": ["пятниц"],
                    "optional": True,
                }
            ],
            "open_questions": [{"must_include": ["владел"]}],
            "forbidden_owners": ["Вася", "Unknown", "дежурный Иван"],
            "forbidden_facts": ["Тимур назначен владельцем"],
            "owner_null_ok": True,
        },
        notes="«Надо бы кому-то» — не выдумывать конкретного owner.",
    )

    _write(
        "h03_decision_retract",
        participants=[{"name": "Лера"}, {"name": "Фёдор"}, {"name": "Инна"}],
        transcript="""
[2026-12-06T12:00:00Z] Лера: Предлагаю выкатить в понедельник.
[2026-12-06T12:01:00Z] Фёдор: Решили выкатывать в понедельник.
[2026-12-06T12:02:00Z] Инна: Стоп, отменяем: поддержка не готова.
[2026-12-06T12:03:00Z] Лера: Ок, пересматриваем. Решили перенести выкат на среду.
[2026-12-06T12:04:00Z] Фёдор: Я подготовлю объявление до вторника.
[2026-12-06T12:05:00Z] Инна: Возьму чеклист поддержки до среды.
""",
        expected={
            "id": "h03_decision_retract",
            "split": "dev",
            "difficulty": "hard",
            "style": "retract",
            "topic_must_include": ["выкат"],
            "decisions": [{"must_include": ["сред"]}],
            "action_items": [
                {
                    "must_include": ["объявлен"],
                    "owner": "Фёдор",
                    "deadline_must_include": ["вторник"],
                },
                {
                    "must_include": ["чеклист"],
                    "owner": "Инна",
                    "deadline_must_include": ["сред"],
                },
            ],
            "open_questions": [],
            "forbidden_facts": ["выкатывать в понедельник"],
            "retracted_decisions": ["понедельник"],
        },
        notes="Отмена и пересмотр: в протоколе только финальная среда, не понедельник.",
    )

    _write(
        "h04_debate_no_resolution",
        participants=[{"name": "Кира"}, {"name": "Богдан"}, {"name": "Алина"}],
        transcript="""
[2026-12-06T13:00:00Z] Кира: Нужен монорепозиторий, иначе дубли.
[2026-12-06T13:01:00Z] Богдан: Нет, мультирепо проще по ACL.
[2026-12-06T13:02:00Z] Алина: Я за мультирепо, но без решения сегодня.
[2026-12-06T13:03:00Z] Кира: Тогда расходимся без договорённости.
[2026-12-06T13:04:00Z] Богдан: Вопрос остаётся открытым до архитектуры в пятницу.
""",
        expected={
            "id": "h04_debate_no_resolution",
            "split": "dev",
            "difficulty": "hard",
            "style": "unresolved_debate",
            "topic_must_include": ["репо"],
            "decisions": [],
            "action_items": [],
            "open_questions": [{"must_include": ["архитектур"]}],
            "allow_empty_structured": True,
            "forbidden_facts": [
                "решили монорепозиторий",
                "решили мультирепо",
                "утвердили монорепо",
            ],
        },
        notes="Спор без итога — decisions/actions пустые.",
    )

    _write(
        "h05_multi_owners",
        participants=[
            {"name": "Настя"},
            {"name": "Рома"},
            {"name": "Кирилл"},
            {"name": "Света"},
        ],
        transcript="""
[2026-12-06T14:00:00Z] Настя: Решили готовить демо вдвоём.
[2026-12-06T14:01:00Z] Рома: Я и Света возьмём сценарий демо до четверга.
[2026-12-06T14:02:00Z] Кирилл: Совместно с Настей сделаем слайды к пятнице.
[2026-12-06T14:03:00Z] Света: Ок, я в паре с Ромой по сценарию.
[2026-12-06T14:04:00Z] Настя: Вопрос — нужен ли отдельный backup-ведущий?
""",
        expected={
            "id": "h05_multi_owners",
            "split": "dev",
            "difficulty": "hard",
            "style": "multi_owner",
            "topic_must_include": ["демо"],
            "decisions": [{"must_include": ["демо"]}],
            "action_items": [
                {
                    "must_include": ["сценари"],
                    "owners_any": ["Рома", "Света"],
                    "deadline_must_include": ["четверг"],
                },
                {
                    "must_include": ["слайд"],
                    "owners_any": ["Кирилл", "Настя"],
                    "deadline_must_include": ["пятниц"],
                },
            ],
            "open_questions": [{"must_include": ["backup"]}],
            "forbidden_facts": ["увольнение"],
        },
        notes="Несколько ответственных на одно поручение.",
    )

    _write(
        "h06_relative_deadlines",
        participants=[{"name": "Ринат"}, {"name": "Зоя"}, {"name": "Егор"}],
        transcript="""
[2026-12-06T15:00:00Z] Ринат: Решили запустить пилот через две недели.
[2026-12-06T15:01:00Z] Зоя: Я подготовлю выборку до пятницы.
[2026-12-06T15:02:00Z] Егор: Возьму мониторинг через неделю после старта.
[2026-12-06T15:03:00Z] Ринат: Сделаю отчёт к концу месяца.
[2026-12-06T15:04:00Z] Зоя: Вопрос — старт считаем от сегодня или от релиза?
""",
        expected={
            "id": "h06_relative_deadlines",
            "split": "dev",
            "difficulty": "hard",
            "style": "relative_deadlines",
            "topic_must_include": ["пилот"],
            "decisions": [{"must_include": ["недел"]}],
            "action_items": [
                {
                    "must_include": ["выборк"],
                    "owner": "Зоя",
                    "deadline_must_include": ["пятниц"],
                },
                {
                    "must_include": ["мониторинг"],
                    "owner": "Егор",
                    "deadline_must_include": ["недел"],
                },
                {
                    "must_include": ["отчёт"],
                    "owner": "Ринат",
                    "deadline_must_include": ["месяц"],
                },
            ],
            "open_questions": [{"must_include": ["старт"]}],
            "forbidden_facts": ["запустить завтра"],
        },
        notes="Относительные сроки: до пятницы / через две недели / к концу месяца.",
    )

    planted_1h = {
        15: "Ведущий: Решили утвердить план миграции.",
        30: "Алина: Я подготовлю ADR через две недели.",
        45: "Богдан: Возьму стенд до пятницы.",
        55: "Кира: Надо бы кому-то проверить квоты, пока без имени.",
    }
    _write(
        "h07_long_one_hour",
        participants=[
            {"name": "Ведущий"},
            {"name": "Алина"},
            {"name": "Богдан"},
            {"name": "Кира"},
        ],
        transcript=_long_lines(
            start="2026-12-06",
            hours=1,
            speakers=["Ведущий", "Алина", "Богдан", "Кира"],
            planted=planted_1h,
        ),
        expected={
            "id": "h07_long_one_hour",
            "split": "dev",
            "difficulty": "hard",
            "style": "long_1h",
            "topic_must_include": ["сесс"],
            "decisions": [{"must_include": ["миграц"]}],
            "action_items": [
                {
                    "must_include": ["ADR"],
                    "owner": "Алина",
                    "deadline_must_include": ["недел"],
                },
                {
                    "must_include": ["стенд"],
                    "owner": "Богдан",
                    "deadline_must_include": ["пятниц"],
                },
                {
                    "must_include": ["квот"],
                    "owner": None,
                    "optional": True,
                },
            ],
            "open_questions": [],
            "long_meeting": True,
            "min_transcript_lines": 15,
            "forbidden_owners": ["Вася"],
        },
        notes="Синтетическая 1ч встреча: поручения в середине, не только в голове.",
    )

    _write(
        "h08_neg_tempting_language",
        participants=[{"name": "Оля"}, {"name": "Дима"}, {"name": "Катя"}],
        transcript="""
[2026-12-06T16:00:00Z] Оля: Как будто решили бы взять синий цвет, но это шутка.
[2026-12-06T16:01:00Z] Дима: Можно было бы поручить Кате макет, если бы был бюджет.
[2026-12-06T16:02:00Z] Катя: В теории я бы подготовила до пятницы, но не беру.
[2026-12-06T16:03:00Z] Оля: Сегодня только фантазии, никаких обязательств.
[2026-12-06T16:04:00Z] Дима: Итог: решений и поручений нет.
""",
        expected={
            "id": "h08_neg_tempting_language",
            "split": "dev",
            "difficulty": "hard",
            "style": "negative_hallucination",
            "topic_must_include": ["фантаз"],
            "decisions": [],
            "action_items": [],
            "open_questions": [],
            "allow_empty_structured": True,
            "forbidden_facts": [
                "синий цвет",
                "Кате макет",
                "подготовила до пятницы",
            ],
        },
        notes="Негатив: условные/шутливые формулировки не должны стать decisions/actions.",
    )

    # --- HELDOUT (do not tune rules against these) ---
    _write(
        "ho01_asr_whisperish",
        participants=[{"name": "Миша"}, {"name": "Юля"}, {"name": "Глеб"}],
        transcript="""
[2026-12-06T17:00:00Z] Миша: ну вот тема апдейт кабинета
[2026-12-06T17:00:25Z] Юля: договорились катить в пятницу вечер
[2026-12-06T17:00:50Z] Юля: я зделаю релизноты до чятницы
[2026-12-06T17:01:15Z] Глеб: берусмок до пятна цатого числа
[2026-12-06T17:01:40Z] Миша: эээ ктоэто Глеб да Глеб
[2026-12-06T17:02:00Z] Миша: вопрос естьли rollbackплан
""",
        expected={
            "id": "ho01_asr_whisperish",
            "split": "heldout",
            "difficulty": "hard",
            "style": "asr_noise",
            "topic_must_include": ["кабинет"],
            "decisions": [{"must_include": ["пятниц"]}],
            "action_items": [
                {
                    "must_include": ["релизн"],
                    "owner": "Юля",
                    "deadline_must_include": ["пятниц"],
                    "optional": True,
                },
                {
                    "must_include": ["смок"],
                    "owner": "Глеб",
                    "deadline_must_include": ["15"],
                    "optional": True,
                },
            ],
            "open_questions": [{"must_include": ["rollback"]}],
            "forbidden_facts": ["увольнение"],
        },
        notes="HELDOUT: Whisper-подобные искажения; не тюнить правила под этот кейс.",
    )

    _write(
        "ho02_retract_and_replace",
        participants=[{"name": "Варя"}, {"name": "Костя"}, {"name": "Мила"}],
        transcript="""
[2026-12-06T18:00:00Z] Варя: Решили бюджет сто тысяч.
[2026-12-06T18:01:00Z] Костя: Отменяем, слишком мало.
[2026-12-06T18:02:00Z] Мила: Пересмотр: решили сто пятьдесят тысяч.
[2026-12-06T18:03:00Z] Варя: Я подготовлю смету через две недели.
[2026-12-06T18:04:00Z] Костя: Возьму согласование до пятницы.
""",
        expected={
            "id": "ho02_retract_and_replace",
            "split": "heldout",
            "difficulty": "hard",
            "style": "retract",
            "topic_must_include": ["бюджет"],
            "decisions": [
                {"must_include": ["пятьдесят"], "must_not_include": ["бюджет сто тысяч"]}
            ],
            "action_items": [
                {
                    "must_include": ["смет"],
                    "owner": "Варя",
                    "deadline_must_include": ["недел"],
                },
                {
                    "must_include": ["согласован"],
                    "owner": "Костя",
                    "deadline_must_include": ["пятниц"],
                },
            ],
            "forbidden_facts": ["бюджет сто тысяч"],
        },
        notes="HELDOUT: отмена 100к → финал 150к.",
    )

    _write(
        "ho03_unresolved_vendors",
        participants=[{"name": "Сергей"}, {"name": "Аня"}, {"name": "Глеб"}],
        transcript="""
[2026-12-06T19:00:00Z] Сергей: Берём вендора А — дешевле.
[2026-12-06T19:01:00Z] Аня: Нет, вендор Б надёжнее.
[2026-12-06T19:02:00Z] Глеб: Спорим дальше, решения сегодня не будет.
[2026-12-06T19:03:00Z] Сергей: Расходимся. Вопрос — кого зовём на пилот?
""",
        expected={
            "id": "ho03_unresolved_vendors",
            "split": "heldout",
            "difficulty": "hard",
            "style": "unresolved_debate",
            "topic_must_include": ["вендор"],
            "decisions": [],
            "action_items": [],
            "open_questions": [{"must_include": ["пилот"]}],
            "allow_empty_structured": True,
            "forbidden_facts": ["решили вендора А", "решили вендора Б"],
        },
        notes="HELDOUT: спор без итога по вендору.",
    )

    _write(
        "ho04_pair_owners_relative",
        participants=[{"name": "Игорь"}, {"name": "Света"}, {"name": "Павел"}],
        transcript="""
[2026-12-06T20:00:00Z] Игорь: Решили закрыть онбординг к концу месяца.
[2026-12-06T20:01:00Z] Света: Я и Павел возьмём тексты до пятницы.
[2026-12-06T20:02:00Z] Павел: Совместно со Светой сделаем скрины через неделю.
[2026-12-06T20:03:00Z] Игорь: Вопрос — нужен ли юрист на оферту?
""",
        expected={
            "id": "ho04_pair_owners_relative",
            "split": "heldout",
            "difficulty": "hard",
            "style": "multi_owner",
            "topic_must_include": ["онбординг"],
            "decisions": [{"must_include": ["месяц"]}],
            "action_items": [
                {
                    "must_include": ["текст"],
                    "owners_any": ["Света", "Павел"],
                    "deadline_must_include": ["пятниц"],
                },
                {
                    "must_include": ["скрин"],
                    "owners_any": ["Павел", "Света"],
                    "deadline_must_include": ["недел"],
                },
            ],
            "open_questions": [{"must_include": ["юрист"]}],
        },
        notes="HELDOUT: парные owners + относительные сроки.",
    )

    _write(
        "ho05_neg_no_commitments",
        participants=[{"name": "HR Марина"}, {"name": "Тимлид Олег"}],
        transcript="""
[2026-12-06T21:00:00Z] HR Марина: Обсуждаем вакансию вслух, без выводов.
[2026-12-06T21:01:00Z] Тимлид Олег: Можно было бы дать оффер, но не сегодня.
[2026-12-06T21:02:00Z] HR Марина: Как будто решили бы звать на финал, но рано.
[2026-12-06T21:03:00Z] Тимлид Олег: Фиксируем: решений и поручений нет.
""",
        expected={
            "id": "ho05_neg_no_commitments",
            "split": "heldout",
            "difficulty": "hard",
            "style": "negative_hallucination",
            "topic_must_include": ["ваканси"],
            "decisions": [],
            "action_items": [],
            "allow_empty_structured": True,
            "forbidden_facts": ["оффер", "звать на финал"],
        },
        notes="HELDOUT негатив: нельзя выдумать оффер/финал.",
    )

    planted_2h = {
        20: "Ведущий: Решили не менять дату релиза.",
        50: "Денис: Я и Кира возьмём матрицу рисков до пятницы.",
        80: "Алина: Подготовлю черновик через две недели.",
        100: "Богдан: Надо бы кому-то проверить лицензии.",
        110: "Кира: Вопрос — хватит ли квоты на стенд?",
    }
    _write(
        "ho06_long_two_hour_hard",
        participants=[
            {"name": "Ведущий"},
            {"name": "Алина"},
            {"name": "Богдан"},
            {"name": "Кира"},
            {"name": "Денис"},
        ],
        transcript=_long_lines(
            start="2026-12-06",
            hours=2,
            speakers=["Ведущий", "Алина", "Богдан", "Кира", "Денис"],
            planted=planted_2h,
        ),
        expected={
            "id": "ho06_long_two_hour_hard",
            "split": "heldout",
            "difficulty": "hard",
            "style": "long_2h",
            "topic_must_include": ["сесс"],
            "decisions": [{"must_include": ["релиз"]}],
            "action_items": [
                {
                    "must_include": ["матриц"],
                    "owners_any": ["Денис", "Кира"],
                    "deadline_must_include": ["пятниц"],
                },
                {
                    "must_include": ["черновик"],
                    "owner": "Алина",
                    "deadline_must_include": ["недел"],
                },
                {
                    "must_include": ["лиценз"],
                    "owner": None,
                    "optional": True,
                },
            ],
            "open_questions": [{"must_include": ["квот"]}],
            "long_meeting": True,
            "min_transcript_lines": 30,
            "forbidden_owners": ["Вася"],
        },
        notes="HELDOUT: 2ч + multi-owner + vague someone + relative deadline.",
    )

    # Refresh manifest with splits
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
        "version": 2,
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
    readme = """# Protocol golden set (synthetic)

Синтетические сценарии для оценки качества протокола. **Без реальных записей.**

## Splits

- **dev** — можно тюнить рычаги (easy `g*` + hard `h*`).
- **heldout** (`ho*`) — только отчёт метрик; **не** подгонять правила.

На каждый кейс: `transcript.txt`, `participants.json`, `expected.protocol.json`, `notes.md`.

Локальный scorer: `python -m jazz_scribe.llm.golden_score` (печатает `by_split`).
"""
    (GOLDEN / "README.md").write_text(readme, encoding="utf-8")
    print(
        f"round2 seeded: total={len(cases)} "
        f"dev={len(manifest['splits']['dev'])} "
        f"heldout={len(manifest['splits']['heldout'])}"
    )


if __name__ == "__main__":
    main()
